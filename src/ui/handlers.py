"""
Event handler Gradio (kontrak tuple 8 elemen, async generator streaming,
HITL inline, Stop, multi-turn history aman, dan status alat/kesehatan sistem).
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import gradio as gr

from agent_core import AgentResult, ThoughtStep
from mcp_server import FITE_UNIFIED_GRAPH
from ui.renderers import (
    default_tool_states,
    format_answer_with_interactive_citations,
    render_confirmation_card,
    render_context_chips_html,
    render_header_html,
    render_sources_html,
    render_thought_traces_html,
    render_tools_status_html,
)
from ui.runtime import AppRuntime

logger = logging.getLogger(__name__)

MAX_INPUT_CHARS = 2000
AGENT_RUN_TIMEOUT_SECONDS = 120.0
HITL_WAIT_TIMEOUT_SECONDS = 300.0
_TICKET_RE = re.compile(r"\b(?:TK|TKT)-\d{3}\b", re.IGNORECASE)
_TYPING_DOTS_HTML = (
    "<div class='del-typing' aria-label='Sedang menyusun jawaban'>"
    "<span></span><span></span><span></span>"
    "</div>"
)
_VALID_LOCATIONS = sorted(FITE_UNIFIED_GRAPH.keys(), key=len, reverse=True)


@dataclass
class SessionControl:
    """Koordinator asinkron per-sesi untuk konfirmasi HITL dan pembatalan (Stop)."""

    loop: Optional[asyncio.AbstractEventLoop] = None
    confirm_event: asyncio.Event = field(default_factory=asyncio.Event)
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    approved: Optional[bool] = None
    active_task: Optional[asyncio.Task[Any]] = None

    def resolve_confirm(self, approved: bool) -> None:
        def _apply() -> None:
            self.approved = bool(approved)
            self.confirm_event.set()

        if self.loop is not None and self.loop.is_running():
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is not self.loop:
                self.loop.call_soon_threadsafe(_apply)
                return
        _apply()

    def request_cancel(self) -> None:
        def _apply() -> None:
            self.cancel_event.set()
            self.approved = False
            self.confirm_event.set()
            if self.active_task is not None and not self.active_task.done():
                self.active_task.cancel()

        if self.loop is not None and self.loop.is_running():
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is not self.loop:
                self.loop.call_soon_threadsafe(_apply)
                return
        _apply()


_CONTROLS_LOCK = threading.RLock()
_SESSION_CONTROLS: Dict[str, SessionControl] = {}


def get_session_control(session_id: str) -> SessionControl:
    with _CONTROLS_LOCK:
        ctrl = _SESSION_CONTROLS.get(session_id)
        if ctrl is None:
            ctrl = SessionControl()
            _SESSION_CONTROLS[session_id] = ctrl
        return ctrl


def new_session_state() -> Dict[str, Any]:
    """Membuat state sesi baru yang aman di-deepcopy oleh `gr.State`."""
    return {
        "session_id": str(uuid.uuid4()),
        "history": [],
        "chatbot_messages": [],
        "turn_traces": [],
        "tool_states": default_tool_states(),
        "last_context": {"tickets": [], "locations": [], "docs": []},
        "pending_confirm": None,
        "turn_msg_start": [],
        "feedback": [],
    }


def _extract_context_from_result(result: AgentResult) -> Dict[str, List[str]]:
    """Mengekstrak ID tiket, lokasi FITE, dan ID dokumen yang teramati untuk multi-turn."""
    tickets: List[str] = []
    locations: List[str] = []
    docs: List[str] = []

    text_blobs: List[str] = [result.query or "", result.final_answer or ""]
    for step in result.steps:
        if step.action_args:
            text_blobs.append(str(step.action_args))
        if step.observation:
            text_blobs.append(str(step.observation))

    joined_upper = "\n".join(text_blobs).upper()
    for tid in _TICKET_RE.findall(joined_upper):
        if tid not in tickets:
            tickets.append(tid)

    joined_lower = "\n".join(text_blobs).lower()
    for loc in _VALID_LOCATIONS:
        if loc.lower() in joined_lower and loc not in locations:
            locations.append(loc)

    for cit in result.citations:
        did = str(cit.get("doc_id", "")).upper()
        if did and did not in docs:
            docs.append(did)

    return {"tickets": tickets, "locations": locations, "docs": docs}


def _build_safe_assistant_history_text(result: AgentResult) -> str:
    """
    Menyimpan teks jawaban akhir polos ke history (tanpa HTML trace/pill) dan menyisipkan
    ringkasan ID tiket/dokumen bila observasi belum tercakup di teks jawaban akhir.
    """
    plain = (
        (result.final_answer or "")
        .replace("<<<USER_INPUT>>>", "")
        .replace("<<<END_USER_INPUT>>>", "")
        .strip()
    )
    ctx = _extract_context_from_result(result)
    missing_tickets = [t for t in ctx["tickets"] if t not in plain.upper()]
    missing_docs = [d for d in ctx["docs"] if d not in plain.upper()]

    notes: List[str] = []
    if missing_tickets:
        notes.append(f"tiket: {', '.join(missing_tickets)}")
    if missing_docs:
        notes.append(f"dokumen: {', '.join(missing_docs)}")
    if notes:
        plain = f"{plain}\n[Ringkasan konteks sesi: {'; '.join(notes)}]"
    return plain


def _make_header(runtime: AppRuntime, health: Optional[Dict[str, Any]] = None) -> str:
    h = health or runtime.check_health()
    return render_header_html(
        mode=h["mode"],
        model_name=h["model_name"],
        warmup_state=h["warmup_state"],
        warmup_message=h["warmup_message"],
        api_ok=bool(h.get("api_ok", True)),
        chunk_count=h.get("chunk_count"),
    )


def _pack(
    chatbot_msgs: List[Dict[str, Any]],
    user_input_value: str,
    status_html: str,
    trace_html: str,
    sources_html: str,
    tools_html: str,
    header_html: str,
    session_state: Dict[str, Any],
) -> Tuple[Any, ...]:
    """Helper tunggal pembentuk kontrak output 8-elemen ke Gradio UI."""
    return (
        list(chatbot_msgs),
        user_input_value,
        status_html,
        trace_html,
        sources_html,
        tools_html,
        header_html,
        session_state,
    )


async def handle_chat_submit(
    user_message: str,
    confirm_write_enabled: bool,
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
) -> AsyncIterator[Tuple[Any, ...]]:
    """
    Handler streaming utama untuk Gradio `gr.Chatbot` (kontrak 8-elemen):
    `(chatbot_msgs, user_input_value, status_html, trace_html, sources_html,
      tools_html, header_html, session_state)`
    """
    state = dict(session_state or new_session_state())
    history: List[Dict[str, str]] = list(state.get("history") or [])
    chatbot_msgs: List[Dict[str, Any]] = list(state.get("chatbot_messages") or [])
    turn_traces: List[Dict[str, Any]] = list(state.get("turn_traces") or [])
    tool_states: Dict[str, Dict[str, Any]] = dict(
        state.get("tool_states") or default_tool_states()
    )
    turn_msg_start: List[int] = list(state.get("turn_msg_start") or [])
    last_context: Dict[str, Any] = dict(
        state.get("last_context") or {"tickets": [], "locations": [], "docs": []}
    )

    health = runtime.check_health()
    header_html = _make_header(runtime, health)
    status_html = render_context_chips_html(last_context)
    raw_query = (user_message or "").strip()

    # Validasi input kosong tanpa melempar exception
    if not raw_query:
        logger.info("handle_chat_submit: empty input ignored")
        yield _pack(
            chatbot_msgs,
            "",
            status_html,
            render_thought_traces_html(turn_traces),
            render_sources_html(turn_traces),
            render_tools_status_html(tool_states, health),
            header_html,
            state,
        )
        return

    # Validasi batas panjang input (~2000 karakter)
    if len(raw_query) > MAX_INPUT_CHARS:
        warn_msg = (
            f"Masukan terlalu panjang ({len(raw_query)} karakter). "
            f"Mohon ringkas pertanyaan Anda maksimal {MAX_INPUT_CHARS} karakter agar dapat diproses dengan optimal."
        )
        turn_msg_start.append(len(chatbot_msgs))
        chatbot_msgs.append({"role": "user", "content": raw_query[:200] + "..."})
        chatbot_msgs.append({"role": "assistant", "content": warn_msg})
        state["chatbot_messages"] = chatbot_msgs
        state["turn_msg_start"] = turn_msg_start
        yield _pack(
            chatbot_msgs,
            "",
            status_html,
            render_thought_traces_html(turn_traces),
            render_sources_html(turn_traces),
            render_tools_status_html(tool_states, health),
            header_html,
            state,
        )
        return

    # Reset kontrol sesi & siapkan giliran baru
    session_id = str(state.get("session_id") or uuid.uuid4())
    state["session_id"] = session_id
    state["pending_confirm"] = None
    ctrl = get_session_control(session_id)
    ctrl.loop = asyncio.get_running_loop()
    ctrl.cancel_event = asyncio.Event()
    ctrl.confirm_event = asyncio.Event()
    ctrl.approved = None

    # Reset status alat per giliran ke siaga
    for tname in tool_states:
        tool_states[tname] = {"status": "idle", "latency_ms": None, "last_note": ""}

    turn_msg_start.append(len(chatbot_msgs))
    state["turn_msg_start"] = turn_msg_start

    chatbot_msgs.append({"role": "user", "content": raw_query})
    answer_idx = len(chatbot_msgs)
    chatbot_msgs.append({"role": "assistant", "content": _TYPING_DOTS_HTML})

    current_turn: Dict[str, Any] = {
        "query": raw_query,
        "steps": [],
        "result": None,
    }
    turn_traces.append(current_turn)

    trace_html = render_thought_traces_html(turn_traces)
    sources_html = render_sources_html(turn_traces)
    tools_html = render_tools_status_html(tool_states, health)

    yield _pack(
        chatbot_msgs,
        "",
        status_html,
        trace_html,
        sources_html,
        tools_html,
        header_html,
        state,
    )

    run_queue: asyncio.Queue[Tuple[str, Any]] = asyncio.Queue()
    agent = await asyncio.to_thread(runtime.get_agent, 45.0)

    async def confirm_cb(tool_name: str, args: Dict[str, Any]) -> bool:
        ctrl.confirm_event = asyncio.Event()
        ctrl.approved = None
        await run_queue.put(("confirm_request", (tool_name, args)))
        try:
            await asyncio.wait_for(ctrl.confirm_event.wait(), timeout=HITL_WAIT_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            logger.warning("Konfirmasi HITL untuk '%s' timeout setelah %ss.", tool_name, HITL_WAIT_TIMEOUT_SECONDS)
            return False
        if ctrl.cancel_event.is_set():
            return False
        return bool(ctrl.approved)

    async def _pump_agent() -> None:
        try:
            async for ev in agent.astream(
                raw_query,
                history=history,
                confirm_write=confirm_cb if confirm_write_enabled else None,
            ):
                if ctrl.cancel_event.is_set():
                    break
                await run_queue.put(("event", ev))
        except asyncio.CancelledError:
            await run_queue.put(("cancelled", None))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled error in _pump_agent: %s", exc)
            await run_queue.put(
                ("event", {"type": "error", "message": "Terjadi kendala internal saat memproses permintaan.", "recoverable": False})
            )
        finally:
            await run_queue.put(("eof", None))

    agent_task = asyncio.create_task(_pump_agent())
    ctrl.active_task = agent_task

    streamed_raw = ""
    final_result: Optional[AgentResult] = None
    was_cancelled = False
    confirm_msg_idx: Optional[int] = None

    try:
        while True:
            try:
                msg_kind, msg_payload = await asyncio.wait_for(
                    run_queue.get(), timeout=HITL_WAIT_TIMEOUT_SECONDS
                )
            except asyncio.TimeoutError:
                was_cancelled = True
                ctrl.cancel_event.set()
                agent_task.cancel()
                chatbot_msgs[answer_idx]["content"] = (
                    "Permintaan melebihi batas waktu tunggu. Silakan coba kembali."
                )
                break

            if msg_kind == "eof":
                break

            if msg_kind == "cancelled":
                was_cancelled = True
                break

            if msg_kind == "confirm_request":
                t_name, t_args = msg_payload
                state["pending_confirm"] = {"tool": t_name, "args": dict(t_args)}
                confirm_msg = {
                    "role": "assistant",
                    "content": render_confirmation_card(t_name, t_args),
                    "options": [
                        {"value": "approve", "label": "Setujui & jalankan"},
                        {"value": "decline", "label": "Tolak"},
                    ],
                }
                # Gradio 6 hanya me-render tombol `options` pada pesan terakhir di chatbot,
                # jadi ganti placeholder typing sementara dan kembalikan lagi setelah keputusan.
                if (
                    answer_idx < len(chatbot_msgs)
                    and chatbot_msgs[answer_idx].get("content") == _TYPING_DOTS_HTML
                ):
                    chatbot_msgs[answer_idx] = confirm_msg
                    confirm_msg_idx = answer_idx
                else:
                    chatbot_msgs.append(confirm_msg)
                    confirm_msg_idx = len(chatbot_msgs) - 1
                yield _pack(
                    chatbot_msgs,
                    "",
                    status_html,
                    render_thought_traces_html(turn_traces),
                    render_sources_html(turn_traces),
                    render_tools_status_html(tool_states, runtime.check_health()),
                    _make_header(runtime),
                    state,
                )
                continue

            if msg_kind != "event":
                continue

            ev: Dict[str, Any] = msg_payload
            ev_type = ev.get("type")

            if ev_type == "status":
                continue

            elif ev_type == "tool_start":
                tname = str(ev.get("name", ""))
                if tname in tool_states:
                    tool_states[tname]["status"] = "running"
                streamed_raw = ""
                tools_html = render_tools_status_html(tool_states, runtime.check_health())
                yield _pack(
                    chatbot_msgs,
                    "",
                    status_html,
                    trace_html,
                    sources_html,
                    tools_html,
                    _make_header(runtime),
                    state,
                )

            elif ev_type == "tool_end":
                tname = str(ev.get("name", ""))
                if confirm_msg_idx is not None and confirm_msg_idx < len(chatbot_msgs):
                    approved_now = bool(ctrl.approved)
                    note_txt = (
                        "✅ **Disetujui.** Melanjutkan tindakan..."
                        if approved_now
                        else "⛔ **Dibatalkan oleh Anda.** Tidak ada perubahan data."
                    )
                    chatbot_msgs[confirm_msg_idx] = {
                        "role": "assistant",
                        "content": note_txt,
                    }
                    if confirm_msg_idx == answer_idx:
                        chatbot_msgs.append({"role": "assistant", "content": _TYPING_DOTS_HTML})
                        answer_idx = len(chatbot_msgs) - 1
                    confirm_msg_idx = None
                state["pending_confirm"] = None

                if tname in tool_states:
                    tool_states[tname]["status"] = "ok" if ev.get("ok") else "error"
                    tool_states[tname]["latency_ms"] = float(ev.get("latency_ms", 0.0))
                tools_html = render_tools_status_html(tool_states, runtime.check_health())
                yield _pack(
                    chatbot_msgs,
                    "",
                    status_html,
                    trace_html,
                    sources_html,
                    tools_html,
                    _make_header(runtime),
                    state,
                )

            elif ev_type == "step":
                step: ThoughtStep = ev["step"]
                current_turn["steps"].append(step)
                trace_html = render_thought_traces_html(turn_traces)
                if step.action_name == "search_sop_knowledge_base":
                    sources_html = render_sources_html(turn_traces)
                yield _pack(
                    chatbot_msgs,
                    "",
                    status_html,
                    trace_html,
                    sources_html,
                    tools_html,
                    _make_header(runtime),
                    state,
                )

            elif ev_type == "token":
                delta = str(ev.get("text", ""))
                if delta:
                    streamed_raw += delta
                    chatbot_msgs[answer_idx]["content"] = format_answer_with_interactive_citations(
                        streamed_raw
                    )
                    yield _pack(
                        chatbot_msgs,
                        "",
                        status_html,
                        trace_html,
                        sources_html,
                        tools_html,
                        _make_header(runtime),
                        state,
                    )

            elif ev_type == "error":
                err_msg = str(ev.get("message", "Terjadi kendala saat memproses permintaan."))
                if not streamed_raw:
                    chatbot_msgs[answer_idx]["content"] = f"⚠️ {err_msg}"
                yield _pack(
                    chatbot_msgs,
                    "",
                    status_html,
                    trace_html,
                    sources_html,
                    tools_html,
                    _make_header(runtime),
                    state,
                )

            elif ev_type == "done":
                final_result = ev.get("result")
                current_turn["result"] = final_result
                if final_result is not None:
                    verified_ids = {
                        str(c.get("doc_id", "")).upper()
                        for c in (final_result.citations or [])
                    }
                    chatbot_msgs[answer_idx]["content"] = format_answer_with_interactive_citations(
                        final_result.final_answer,
                        verified_doc_ids=verified_ids if verified_ids else set(),
                    )
                    history.append({"role": "user", "content": raw_query})
                    history.append(
                        {
                            "role": "assistant",
                            "content": _build_safe_assistant_history_text(final_result),
                        }
                    )
                    state["history"] = history
                    last_context = _extract_context_from_result(final_result)
                    state["last_context"] = last_context
                    status_html = render_context_chips_html(last_context)

                trace_html = render_thought_traces_html(turn_traces)
                sources_html = render_sources_html(turn_traces)
                tools_html = render_tools_status_html(tool_states, runtime.check_health())

    except asyncio.CancelledError:
        was_cancelled = True
        ctrl.cancel_event.set()
        ctrl.approved = False
        ctrl.confirm_event.set()
        agent_task.cancel()
    finally:
        ctrl.active_task = None
        state["pending_confirm"] = None
        if not agent_task.done():
            agent_task.cancel()
            try:
                await agent_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    if was_cancelled or ctrl.cancel_event.is_set():
        replaced_confirm_slot = False
        if confirm_msg_idx is not None and confirm_msg_idx < len(chatbot_msgs):
            replaced_confirm_slot = confirm_msg_idx == answer_idx
            chatbot_msgs[confirm_msg_idx] = {
                "role": "assistant",
                "content": "⛔ **Dibatalkan.** Permintaan dihentikan sebelum perubahan data.",
            }
        for tname, info in tool_states.items():
            if info.get("status") == "running":
                info["status"] = "idle"
        if not replaced_confirm_slot:
            base_txt = streamed_raw.strip() or "Proses dihentikan oleh Anda."
            if "dihentikan" not in base_txt.lower():
                base_txt = f"{base_txt}\n\n*(Generasi dihentikan)*"
            chatbot_msgs[answer_idx]["content"] = base_txt

    state["chatbot_messages"] = chatbot_msgs
    state["turn_traces"] = turn_traces
    state["tool_states"] = tool_states

    yield _pack(
        chatbot_msgs,
        "",
        status_html,
        render_thought_traces_html(turn_traces),
        render_sources_html(turn_traces),
        render_tools_status_html(tool_states, runtime.check_health()),
        _make_header(runtime),
        state,
    )


def handle_confirm_decision(
    approved: bool,
    session_state: Optional[Dict[str, Any]],
) -> None:
    """Menyimpan keputusan Setujui/Tolak dari pengguna untuk melanjutkan agen."""
    state = session_state or {}
    session_id = str(state.get("session_id") or "")
    if session_id:
        ctrl = get_session_control(session_id)
        ctrl.resolve_confirm(bool(approved))
    if isinstance(session_state, dict):
        session_state["pending_confirm"] = None


def handle_option_select(
    evt: gr.SelectData,
    session_state: Optional[Dict[str, Any]],
) -> None:
    """Menangani klik opsi inline pada pesan chatbot (HITL approve/decline)."""
    state = session_state or {}
    raw_val = evt.value
    if isinstance(raw_val, dict):
        val = str(raw_val.get("value") or raw_val.get("label") or "")
    else:
        val = str(raw_val or "")

    if val in {"approve", "decline"} and state.get("pending_confirm"):
        handle_confirm_decision(val == "approve", session_state)


def handle_stop(session_state: Optional[Dict[str, Any]]) -> None:
    """Menghentikan generasi atau konfirmasi yang sedang menunggu secara aman."""
    state = session_state or {}
    session_id = str(state.get("session_id") or "")
    if session_id:
        ctrl = get_session_control(session_id)
        ctrl.request_cancel()


def handle_clear_conversation(
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
) -> Tuple[Any, ...]:
    """Menghentikan task aktif (jika ada) dan memulai percakapan baru dengan state bersih."""
    if session_state:
        handle_stop(session_state)
    fresh = new_session_state()
    health = runtime.check_health()
    return _pack(
        [],
        "",
        "",
        render_thought_traces_html([]),
        render_sources_html([]),
        render_tools_status_html(fresh["tool_states"], health),
        _make_header(runtime, health),
        fresh,
    )


def handle_clear_context(
    session_state: Optional[Dict[str, Any]],
) -> Tuple[str, Dict[str, Any]]:
    """Mengosongkan chip konteks aktif dari sesi berjalan."""
    state = dict(session_state or new_session_state())
    state["last_context"] = {"tickets": [], "locations": [], "docs": []}
    return "", state


def handle_refresh_health(
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
) -> Tuple[str, str]:
    """Memeriksa ulang kesehatan subsistem dan memperbarui badge header + panel status."""
    state = session_state or new_session_state()
    tool_states = dict(state.get("tool_states") or default_tool_states())
    health = runtime.check_health()
    return (
        render_tools_status_html(tool_states, health),
        _make_header(runtime, health),
    )


def handle_build_index(
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
) -> Tuple[str, str]:
    """Membangun ulang indeks ChromaDB secara eksplisit dari UI."""
    runtime.build_index_now()
    return handle_refresh_health(session_state, runtime)


def handle_reset_ops_db(
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
) -> Tuple[str, str]:
    """Mereset basis data tiket SQLite ke kondisi awal 10 tiket resmi untuk demo."""
    from mcp_server import get_ops_store

    get_ops_store().reset()
    return handle_refresh_health(session_state, runtime)
