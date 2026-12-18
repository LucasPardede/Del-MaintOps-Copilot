"""
Event handler Gradio (kontrak tuple 8 elemen, async generator streaming,
akordeon proses dalam chat, kartu hasil terstruktur, slot-filling, follow-up,
memori konteks, HITL inline, Stop, feedback, retry/undo, ekspor, dan panel tiket).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Tuple

import gradio as gr

from agent_core import WRITE_TOOLS, AgentResult, ThoughtStep
from mcp_server import FACILITY_SPECS, FITE_UNIFIED_GRAPH
from ui.cards import render_tool_cards_from_steps
from ui.renderers import (
    default_tool_states,
    format_answer_with_interactive_citations,
    render_confirmation_card,
    render_context_chips_html,
    render_header_html,
    render_sources_html,
    render_thought_traces_html,
    render_tools_status_html,
    summarize_step_for_chat,
)
from ui.runtime import AppRuntime

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_FEEDBACK_LOG_PATH = _REPO_ROOT / "logs" / "feedback.jsonl"
_EXPORT_DIR = _REPO_ROOT / "logs" / "exports"

MAX_INPUT_CHARS = 2000
MAX_HISTORY_TURNS = 8
TOKEN_YIELD_INTERVAL_S = 0.05
AGENT_RUN_TIMEOUT_SECONDS = 120.0
HITL_WAIT_TIMEOUT_SECONDS = 300.0

_TICKET_RE = re.compile(r"\b(?:TK|TKT)-\d{3}\b", re.IGNORECASE)
_DOC_RE = re.compile(r"\b(?:SOP|KB)-\d{2}\b", re.IGNORECASE)
_TANYA_TAG_RE = re.compile(r"\[\[TANYA:(lokasi|fasilitas|dampak)\]\]", re.IGNORECASE)
_TRAILING_PARTIAL_TANYA_RE = re.compile(r"\[\[(?:T(?:A(?:N(?:Y(?:A(?::[a-zA-Z]*)?)?)?)?)?)?$", re.IGNORECASE)
_ANAPHORA_RE = re.compile(
    r"\b(?:tiket\s+(?:itu|tadi|tersebut)|ruangan\s+(?:itu|tadi|tersebut)|"
    r"ruang\s+(?:itu|tadi|tersebut)|lokasi\s+(?:itu|tadi|tersebut)|"
    r"yang\s+tadi|tadi|tersebut)\b",
    re.IGNORECASE,
)

_TYPING_DOTS_HTML = (
    "<div class='del-typing' aria-label='Sedang menyusun jawaban'>"
    "<span></span><span></span><span></span>"
    "</div>"
)

_VALID_LOCATIONS = sorted(FITE_UNIFIED_GRAPH.keys(), key=len, reverse=True)
_CANONICAL_LOCATIONS_SORTED = sorted(FITE_UNIFIED_GRAPH.keys())
_CANONICAL_FACILITIES_SORTED = sorted(FACILITY_SPECS.keys())

_PREFERRED_LOC_CHIPS = [loc for loc in ("Kelas 711", "Labkom 725", "Lab RPL", "Idea Hub") if loc in FITE_UNIFIED_GRAPH]
if len(_PREFERRED_LOC_CHIPS) < 4:
    _PREFERRED_LOC_CHIPS = _CANONICAL_LOCATIONS_SORTED[:4]

_PREFERRED_FAC_CHIPS = [fac for fac in ("Proyektor", "Mati Listrik", "PC", "WiFi") if fac in FACILITY_SPECS]
if len(_PREFERRED_FAC_CHIPS) < 4:
    _PREFERRED_FAC_CHIPS = _CANONICAL_FACILITIES_SORTED[:4]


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
        "last_user_query": "",
    }


def extract_and_strip_slot_questions(text: str) -> Tuple[str, List[str]]:
    """
    Mengekstrak penanda `[[TANYA:lokasi|fasilitas|dampak]]` secara berurutan dan
    menghapus seluruh penanda tersebut dari teks jawaban akhir.
    """
    if not text:
        return "", []
    slots: List[str] = []
    for m in _TANYA_TAG_RE.finditer(text):
        slot = m.group(1).lower()
        if slot not in slots:
            slots.append(slot)
    cleaned = _TANYA_TAG_RE.sub("", text)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, slots


def strip_slot_tags(text: str) -> str:
    """Menghapus penanda `[[TANYA:...]]` penuh maupun potongan ekor saat streaming."""
    cleaned, _ = extract_and_strip_slot_questions(text)
    cleaned = _TRAILING_PARTIAL_TANYA_RE.sub("", cleaned).rstrip()
    return cleaned


def resolve_contextual_references(
    raw_query: str,
    last_context: Optional[Dict[str, Any]],
) -> str:
    """
    Menyisipkan petunjuk `[Konteks sesi: ...]` untuk dikirim ke agen saat pesan pengguna
    mengandung rujukan implisit ('tiket itu', 'tadi', 'ruangan tersebut', dll.).
    """
    if not raw_query or not last_context:
        return raw_query
    if not _ANAPHORA_RE.search(raw_query):
        return raw_query

    tickets = list(last_context.get("tickets") or [])
    locations = list(last_context.get("locations") or [])
    docs = list(last_context.get("docs") or [])

    parts: List[str] = []
    if tickets:
        parts.append(f"tiket aktif {', '.join(tickets[:2])}")
    if locations:
        parts.append(f"lokasi {', '.join(locations[:2])}")
    if docs:
        parts.append(f"dokumen {', '.join(docs[:2])}")
    if not parts:
        return raw_query

    return f"[Konteks sesi: {'; '.join(parts)}]\n{raw_query}"


def trim_history(
    history: Sequence[Dict[str, str]],
    max_turns: int = MAX_HISTORY_TURNS,
) -> List[Dict[str, str]]:
    """
    Menyimpan maksimal `max_turns` giliran terakhir (default 8 giliran = 16 pesan) secara utuh;
    giliran yang lebih lama diringkas menjadi 1 baris konteks polos bebas HTML.
    """
    items = [
        {"role": str(m.get("role", "user")), "content": str(m.get("content", ""))}
        for m in history
    ]
    max_msgs = max(2, max_turns * 2)
    if len(items) <= max_msgs:
        return items

    older = items[:-max_msgs]
    recent = items[-max_msgs:]

    blob = "\n".join(m["content"] for m in older)
    old_tickets: List[str] = []
    for tid in _TICKET_RE.findall(blob.upper()):
        if tid not in old_tickets:
            old_tickets.append(tid)
    old_docs: List[str] = []
    for did in _DOC_RE.findall(blob.upper()):
        if did not in old_docs:
            old_docs.append(did)
    old_locs: List[str] = []
    blob_low = blob.lower()
    for loc in _VALID_LOCATIONS:
        if loc.lower() in blob_low and loc not in old_locs:
            old_locs.append(loc)

    summary_bits: List[str] = []
    if old_tickets:
        summary_bits.append(f"tiket {', '.join(old_tickets[:5])}")
    if old_locs:
        summary_bits.append(f"lokasi {', '.join(old_locs[:4])}")
    if old_docs:
        summary_bits.append(f"dokumen {', '.join(old_docs[:4])}")
    summary_detail = "; ".join(summary_bits) if summary_bits else f"{len(older) // 2} giliran operasional FITE"

    summary_msg = {
        "role": "user",
        "content": f"Sebelumnya dibahas: {summary_detail}.",
    }
    return [summary_msg] + recent


def suggest_followups(
    result: AgentResult,
    state: Optional[Dict[str, Any]] = None,
    *,
    asked_slots: Optional[Sequence[str]] = None,
    role: str = "Pelapor",
) -> List[str]:
    """
    Menghasilkan saran langkah lanjut deterministik berbasis aturan (maks 3 chip, kecuali daftar slot).
    """
    slots = list(asked_slots or [])
    if not slots and result.final_answer:
        _, slots = extract_and_strip_slot_questions(result.final_answer)

    if slots:
        primary = slots[0]
        if primary == "lokasi":
            return list(_PREFERRED_LOC_CHIPS)
        if primary == "fasilitas":
            return list(_PREFERRED_FAC_CHIPS)
        if primary == "dampak":
            return [
                "Sedang ada kuliah/praktikum",
                "Tidak ada kegiatan",
                "Ada bahaya listrik/korsleting",
            ]

    if result.rejected_ood:
        return ["Tanya SOP fasilitas", "Cek status tiket", "Lapor kerusakan"]

    # Periksa apakah terjadi galat akhir yang belum terselesaikan
    steps = list(result.steps or [])
    last_ok_by_tool: Dict[str, bool] = {}
    for st in steps:
        if st.action_name:
            obs = st.observation or {}
            last_ok_by_tool[st.action_name] = bool(obs.get("ok", not st.is_error))

    has_unresolved_error = any(not ok for ok in last_ok_by_tool.values())
    if result.terminated_reason in {"error", "max_iterations"} or has_unresolved_error:
        return ["Coba lagi"]

    # Periksa hasil tool yang sukses secara mundur agar konteks terbaru menjadi prioritas
    for st in reversed(steps):
        obs = st.observation or {}
        if not obs.get("ok"):
            continue
        data = obs.get("data") or {}
        if st.action_name == "create_maintenance_ticket" and data.get("created"):
            ticket = data.get("ticket") or {}
            loc = ticket.get("location") or "Labkom 725"
            return [
                "Cek stok perangkat cadangan",
                f"Hitung rute teknisi ke {loc}",
                "Jadwalkan semua tiket aktif",
            ][:3]

        if st.action_name in {"check_ticket_status", "create_maintenance_ticket", "update_ticket_status"}:
            tickets = data.get("tickets") or ([data["ticket"]] if data.get("ticket") else [])
            if tickets:
                t = tickets[-1]
                tid = str(t.get("ticket_id") or "").strip()
                tstatus = str(t.get("status") or "").strip()
                tloc = str(t.get("location") or "Labkom 725").strip()
                if tstatus in {"Reported", "Verified"}:
                    return [
                        "Tugaskan teknisi yang sesuai",
                        f"Hitung rute teknisi ke {tloc}",
                        "Jadwalkan semua tiket aktif",
                    ][:3]
                if tstatus in {"Assigned", "In Progress"}:
                    mark_lbl = f"Tandai tiket {tid} selesai" if tid else "Tandai tiket selesai"
                    return [mark_lbl, "Cek stok perangkat cadangan", "Lihat semua tiket aktif"][:3]

    if result.citations or any(st.action_name == "search_sop_knowledge_base" for st in steps):
        if role == "Teknisi":
            return [
                "Tiket yang ditugaskan ke saya",
                "Buat laporan kerusakan untuk ini",
                "Cek stok perangkat cadangan",
            ][:3]
        if role == "Admin":
            return [
                "Jadwalkan semua tiket aktif",
                "Cek status tiket aktif",
                "Buat laporan kerusakan untuk ini",
            ][:3]
        return [
            "Buat laporan kerusakan untuk ini",
            "Siapa teknisi yang berwenang?",
            "Cek status tiket aktif",
        ][:3]

    if role == "Teknisi":
        return ["Tiket yang ditugaskan ke saya", "Cek stok perangkat cadangan"]
    if role == "Admin":
        return ["Jadwalkan semua tiket aktif", "Cek status tiket aktif"]
    return ["Tanya SOP fasilitas", "Cek status tiket"]


def format_quick_report_message(
    location: str,
    facility: str,
    symptoms: str,
    practicum_active: bool,
    safety_hazard: bool,
) -> str:
    """Menyusun pesan terstruktur dari formulir Lapor Cepat."""
    loc = (location or "Kelas 711").strip()
    fac = (facility or "Proyektor").strip()
    desc = (symptoms or f"Gangguan {fac} di {loc}").replace("\n", " ").strip()
    prac = "ya" if practicum_active else "tidak"
    haz = "ya" if safety_hazard else "tidak"
    return (
        f"Lapor kerusakan: lokasi={loc}, fasilitas={fac}, gejala={desc}, "
        f"praktikum_aktif={prac}, bahaya_k3={haz}"
    )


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
    Menyimpan teks jawaban akhir polos ke history (tanpa HTML trace/pill dan tanpa tag `[[TANYA:...]]`)
    serta menyisipkan ringkasan ID tiket/dokumen bila observasi belum tercakup di teks jawaban.
    """
    plain = (
        strip_slot_tags(result.final_answer or "")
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
    role_mode: str = "Pelapor",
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
    state["last_user_query"] = raw_query
    ctrl = get_session_control(session_id)
    ctrl.loop = asyncio.get_running_loop()
    ctrl.cancel_event = asyncio.Event()
    ctrl.confirm_event = asyncio.Event()
    ctrl.approved = None

    for tname in tool_states:
        tool_states[tname] = {"status": "idle", "latency_ms": None, "last_note": ""}

    # Bersihkan tombol opsi dari pesan terakhir giliran sebelumnya agar tidak menumpuk
    if chatbot_msgs and isinstance(chatbot_msgs[-1], dict) and chatbot_msgs[-1].get("options"):
        cleaned_prev = dict(chatbot_msgs[-1])
        cleaned_prev.pop("options", None)
        chatbot_msgs[-1] = cleaned_prev

    turn_idx = len(turn_traces)
    turn_uid = f"turn-{turn_idx}-{uuid.uuid4().hex[:6]}"
    turn_msg_start.append(len(chatbot_msgs))
    state["turn_msg_start"] = turn_msg_start

    chatbot_msgs.append({"role": "user", "content": raw_query})
    proc_idx = len(chatbot_msgs)
    chatbot_msgs.append(
        {
            "role": "assistant",
            "content": "Memulai analisis permintaan...",
            "metadata": {
                "title": "Menelusuri permintaan...",
                "status": "pending",
                "id": turn_uid,
            },
        }
    )
    answer_idx = len(chatbot_msgs)
    chatbot_msgs.append({"role": "assistant", "content": _TYPING_DOTS_HTML})

    current_turn: Dict[str, Any] = {
        "query": raw_query,
        "steps": [],
        "result": None,
        "wrote_data": False,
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

    agent_query = resolve_contextual_references(raw_query, last_context)
    trimmed_history = trim_history(history, max_turns=MAX_HISTORY_TURNS)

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
                agent_query,
                history=trimmed_history,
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
    last_token_yield_ts = 0.0

    try:
        while True:
            try:
                msg_kind, msg_payload = await asyncio.wait_for(
                    run_queue.get(), timeout=HITL_WAIT_TIMEOUT_SECONDS
                )
            except asyncio.TimeoutError:
                was_cancelled = True
                ctrl.cancel_event.set()
                ctrl.approved = False
                ctrl.confirm_event.set()
                agent_task.cancel()
                chatbot_msgs[answer_idx] = {
                    "role": "assistant",
                    "content": "Permintaan melebihi batas waktu tunggu. Silakan coba kembali.",
                    "options": [{"value": "Coba lagi", "label": "Coba lagi"}],
                }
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
                        {"value": "edit", "label": "Ubah detail"},
                    ],
                }
                if (
                    answer_idx < len(chatbot_msgs)
                    and chatbot_msgs[answer_idx].get("content") == _TYPING_DOTS_HTML
                ):
                    chatbot_msgs[answer_idx] = confirm_msg
                    confirm_msg_idx = answer_idx
                else:
                    chatbot_msgs.append(confirm_msg)
                    confirm_msg_idx = len(chatbot_msgs) - 1
                tools_html = render_tools_status_html(tool_states, runtime.check_health())
                header_html = _make_header(runtime)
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
                    header_html,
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
                    header_html,
                    state,
                )

            elif ev_type == "step":
                step: ThoughtStep = ev["step"]
                current_turn["steps"].append(step)
                if step.action_name in WRITE_TOOLS and not step.is_error:
                    current_turn["wrote_data"] = True

                step_title, step_body = summarize_step_for_chat(step)
                step_msg = {
                    "role": "assistant",
                    "content": step_body,
                    "metadata": {
                        "title": step_title,
                        "parent_id": turn_uid,
                        "duration": round(max(0.0, float(step.latency_ms)) / 1000.0, 2),
                        "status": "done",
                    },
                }
                chatbot_msgs.insert(answer_idx, step_msg)
                answer_idx += 1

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
                    header_html,
                    state,
                )

            elif ev_type == "token":
                delta = str(ev.get("text", ""))
                if not delta:
                    continue
                streamed_raw += delta
                now = time.monotonic()
                if now - last_token_yield_ts < TOKEN_YIELD_INTERVAL_S:
                    continue
                last_token_yield_ts = now
                preview_txt = strip_slot_tags(streamed_raw) or _TYPING_DOTS_HTML
                chatbot_msgs[answer_idx]["content"] = (
                    format_answer_with_interactive_citations(preview_txt)
                    if preview_txt != _TYPING_DOTS_HTML
                    else preview_txt
                )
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

            elif ev_type == "error":
                err_msg = str(ev.get("message", "Terjadi kendala saat memproses permintaan."))
                if not streamed_raw:
                    chatbot_msgs[answer_idx] = {
                        "role": "assistant",
                        "content": f"⚠️ {err_msg}",
                        "options": [{"value": "Coba lagi", "label": "Coba lagi"}],
                    }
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

            elif ev_type == "done":
                final_result = ev.get("result")
                current_turn["result"] = final_result
                if final_result is not None:
                    n_steps = len(final_result.steps)
                    sec_total = max(0.0, float(final_result.total_latency_ms)) / 1000.0
                    proc_title = (
                        "Pemeriksaan cakupan selesai"
                        if final_result.rejected_ood
                        else (
                            f"Selesai menelusuri ({n_steps} langkah · {sec_total:.1f} dtk)"
                            if n_steps
                            else f"Selesai ({sec_total:.1f} dtk)"
                        )
                    )
                    chatbot_msgs[proc_idx] = {
                        "role": "assistant",
                        "content": f"Menjalankan {n_steps} pemeriksaan terverifikasi." if n_steps else "Pemeriksaan cepat selesai.",
                        "metadata": {
                            "title": proc_title,
                            "status": "done",
                            "id": turn_uid,
                            "duration": round(sec_total, 2),
                        },
                    }

                    clean_answer, asked_slots = extract_and_strip_slot_questions(final_result.final_answer)
                    verified_ids = {
                        str(c.get("doc_id", "")).upper()
                        for c in (final_result.citations or [])
                    }
                    formatted_text = format_answer_with_interactive_citations(
                        clean_answer,
                        verified_doc_ids=verified_ids if verified_ids else set(),
                    )
                    cards_html = render_tool_cards_from_steps(
                        final_result.steps, final_result.citations
                    )
                    full_content = f"{formatted_text}\n\n{cards_html}" if cards_html else formatted_text

                    followups = suggest_followups(
                        final_result,
                        state,
                        asked_slots=asked_slots,
                        role=role_mode,
                    )
                    ans_msg: Dict[str, Any] = {
                        "role": "assistant",
                        "content": full_content,
                    }
                    if followups:
                        ans_msg["options"] = [{"value": f, "label": f} for f in followups]
                    chatbot_msgs[answer_idx] = ans_msg

                    history.append({"role": "user", "content": raw_query})
                    history.append(
                        {
                            "role": "assistant",
                            "content": _build_safe_assistant_history_text(final_result),
                        }
                    )
                    state["history"] = trim_history(history, max_turns=MAX_HISTORY_TURNS)

                    new_ctx = _extract_context_from_result(final_result)
                    for key in ("tickets", "locations", "docs"):
                        if new_ctx.get(key):
                            merged = list(new_ctx[key])
                            for prev_item in last_context.get(key) or []:
                                if prev_item not in merged:
                                    merged.append(prev_item)
                            last_context[key] = merged[:5]
                    state["last_context"] = last_context
                    status_html = render_context_chips_html(last_context)

                trace_html = render_thought_traces_html(turn_traces)
                sources_html = render_sources_html(turn_traces)
                tools_html = render_tools_status_html(tool_states, runtime.check_health())
                header_html = _make_header(runtime)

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
        if proc_idx < len(chatbot_msgs):
            old_meta = dict(chatbot_msgs[proc_idx].get("metadata") or {})
            old_meta["status"] = "done"
            old_meta["title"] = "Dihentikan oleh pengguna"
            chatbot_msgs[proc_idx]["metadata"] = old_meta
        for tname, info in tool_states.items():
            if info.get("status") == "running":
                info["status"] = "idle"
        if not replaced_confirm_slot:
            base_txt = strip_slot_tags(streamed_raw).strip() or "Proses dihentikan oleh Anda."
            if "dihentikan" not in base_txt.lower():
                base_txt = f"{base_txt}\n\n*(Generasi dihentikan)*"
            chatbot_msgs[answer_idx] = {"role": "assistant", "content": base_txt}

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
    nonce: Optional[float] = 0,
) -> Tuple[Any, Any]:
    """
    Menangani klik opsi inline pada pesan chatbot:
    - Selama menunggu HITL: `approve`, `decline`, atau `edit` ("Ubah detail").
    - Setelah jawaban selesai: chip follow-up / slot-filling / `Coba lagi` -> memicu submit.
    """
    state = session_state or {}
    raw_val = evt.value
    if isinstance(raw_val, dict):
        val = str(raw_val.get("value") or raw_val.get("label") or "").strip()
    else:
        val = str(raw_val or "").strip()

    pending = state.get("pending_confirm")
    if pending:
        if val in {"approve", "decline"}:
            handle_confirm_decision(val == "approve", session_state)
            return gr.update(), gr.update()
        if val == "edit":
            args = pending.get("args") or {}
            loc = args.get("location") or ""
            fac = args.get("facility") or ""
            desc = args.get("issue_description") or ""
            draft_parts = [p for p in (f"lokasi={loc}" if loc else "", f"fasilitas={fac}" if fac else "", f"gejala={desc}" if desc else "") if p]
            draft = "Ubah laporan: " + (", ".join(draft_parts) if draft_parts else "")
            handle_confirm_decision(False, session_state)
            return gr.update(value=draft), gr.update()

    if not val:
        return gr.update(), gr.update()

    next_query = str(state.get("last_user_query") or "") if val.lower() == "coba lagi" else val
    if not next_query:
        return gr.update(), gr.update()

    cur_nonce = int(nonce or 0) + 1
    return gr.update(value=next_query), cur_nonce


def handle_feedback(
    evt: gr.LikeData,
    session_state: Optional[Dict[str, Any]],
) -> None:
    """Mencatat umpan balik 👍/👎 pengguna secara aman ke `logs/feedback.jsonl` tanpa PII."""
    state = session_state if isinstance(session_state, dict) else {}
    session_id = str(state.get("session_id") or "")
    idx = evt.index[0] if isinstance(evt.index, (list, tuple)) and evt.index else evt.index
    raw_val = evt.value
    if isinstance(raw_val, list):
        txt = " ".join(str(x) for x in raw_val)
    elif isinstance(raw_val, dict):
        txt = str(raw_val.get("text") or raw_val.get("content") or "")
    else:
        txt = str(raw_val or "")
    plain_excerpt = re.sub(r"<[^>]+>", " ", txt)
    plain_excerpt = re.sub(r"\s+", " ", plain_excerpt).strip()[:500]

    reason = ""
    if isinstance(evt.liked, str):
        reason = evt.liked
        liked_bool: Any = evt.liked
    else:
        liked_bool = bool(evt.liked)

    record = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "session_id": session_id,
        "msg_index": idx,
        "liked": liked_bool,
        "reason": reason,
        "answer_excerpt": plain_excerpt,
    }
    if isinstance(state.get("feedback"), list):
        state["feedback"].append(record)

    try:
        _FEEDBACK_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _FEEDBACK_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        logger.warning("Gagal menulis logs/feedback.jsonl: %s", exc)


def _locate_turn_for_msg_index(
    turn_msg_start: Sequence[int],
    msg_idx: int,
) -> Optional[int]:
    """Menemukan indeks giliran yang berisi `msg_idx` berdasarkan `turn_msg_start`."""
    if not turn_msg_start:
        return None
    target_turn: Optional[int] = None
    for t_i, start_i in enumerate(turn_msg_start):
        if start_i <= msg_idx:
            target_turn = t_i
        else:
            break
    return target_turn


def _rollback_to_turn(
    state: Dict[str, Any],
    turn_idx: int,
) -> Tuple[str, bool]:
    """Memangkas `chatbot_messages`, `turn_traces`, `history`, dan `turn_msg_start` dari `turn_idx`."""
    starts: List[int] = list(state.get("turn_msg_start") or [])
    traces: List[Dict[str, Any]] = list(state.get("turn_traces") or [])
    msgs: List[Dict[str, Any]] = list(state.get("chatbot_messages") or [])
    history: List[Dict[str, str]] = list(state.get("history") or [])

    if turn_idx < 0 or turn_idx >= len(starts):
        return "", False

    msg_cut = starts[turn_idx]
    turn_query = ""
    wrote_data = False
    if turn_idx < len(traces):
        turn_query = str(traces[turn_idx].get("query") or "")
        wrote_data = any(bool(tr.get("wrote_data")) for tr in traces[turn_idx:])

    state["chatbot_messages"] = msgs[:msg_cut]
    state["turn_traces"] = traces[:turn_idx]
    state["turn_msg_start"] = starts[:turn_idx]
    # History menyimpan 2 entri per giliran; pangkas secara proporsional dari akhir
    turns_removed = max(0, len(traces) - turn_idx)
    if turns_removed > 0 and history:
        keep_n = max(0, len(history) - turns_removed * 2)
        state["history"] = history[:keep_n]

    return turn_query, wrote_data


def handle_undo(
    evt: gr.UndoData,
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
) -> Tuple[Any, ...]:
    """Menghapus giliran terakhir (atau yang dipilih) serta memberi catatan bila giliran itu sudah mengubah data."""
    state = dict(session_state or new_session_state())
    idx = evt.index[0] if isinstance(evt.index, (list, tuple)) and evt.index else int(evt.index or 0)
    starts = list(state.get("turn_msg_start") or [])
    t_idx = _locate_turn_for_msg_index(starts, int(idx))
    if t_idx is None and starts:
        t_idx = len(starts) - 1

    undone_query = ""
    wrote_data = False
    if t_idx is not None:
        undone_query, wrote_data = _rollback_to_turn(state, t_idx)

    if wrote_data:
        state["chatbot_messages"].append(
            {
                "role": "assistant",
                "content": "ℹ️ Catatan: giliran yang dihapus sebelumnya telah membuat/mengubah data tiket di basis data; data tiket yang sudah tersimpan tetap dipertahankan.",
            }
        )

    health = runtime.check_health()
    tool_states = dict(state.get("tool_states") or default_tool_states())
    last_ctx = state.get("last_context") or {}
    return _pack(
        state["chatbot_messages"],
        undone_query,
        render_context_chips_html(last_ctx),
        render_thought_traces_html(state["turn_traces"]),
        render_sources_html(state["turn_traces"]),
        render_tools_status_html(tool_states, health),
        _make_header(runtime, health),
        state,
    )


async def handle_retry(
    evt: gr.RetryData,
    confirm_write_enabled: bool,
    session_state: Optional[Dict[str, Any]],
    runtime: AppRuntime,
    role_mode: str = "Pelapor",
) -> AsyncIterator[Tuple[Any, ...]]:
    """Mengulangi generasi jawaban dari giliran tertentu tanpa merusak catatan write yang sudah tereksekusi."""
    state = dict(session_state or new_session_state())
    idx = evt.index[0] if isinstance(evt.index, (list, tuple)) and evt.index else int(evt.index or 0)
    starts = list(state.get("turn_msg_start") or [])
    t_idx = _locate_turn_for_msg_index(starts, int(idx))
    if t_idx is None and starts:
        t_idx = len(starts) - 1

    retry_query = ""
    wrote_data = False
    if t_idx is not None:
        retry_query, wrote_data = _rollback_to_turn(state, t_idx)

    if not retry_query:
        raw_val = evt.value
        retry_query = (
            raw_val.get("text", "") if isinstance(raw_val, dict) else str(raw_val or "")
        ).strip() or str(state.get("last_user_query") or "")

    if wrote_data:
        state["chatbot_messages"].append(
            {
                "role": "assistant",
                "content": "ℹ️ Catatan: pengulangan ini dijalankan ulang sementara perubahan tiket dari percobaan sebelumnya tetap tercatat aman di sistem.",
            }
        )

    async for out in handle_chat_submit(
        retry_query, confirm_write_enabled, state, runtime, role_mode=role_mode
    ):
        yield out


def build_export_markdown(session_state: Optional[Dict[str, Any]]) -> str:
    """Menyusun isi file Markdown dari riwayat percakapan, sitasi terverifikasi, dan ID tiket."""
    state = session_state or {}
    history: List[Dict[str, str]] = list(state.get("history") or [])
    traces: List[Dict[str, Any]] = list(state.get("turn_traces") or [])
    ctx = state.get("last_context") or {}
    ts_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines: List[str] = [
        "# Ekspor Percakapan Del-MaintOps Copilot",
        "",
        f"- **Waktu Ekspor**: {ts_str}",
        f"- **ID Sesi**: `{state.get('session_id', '-')}`",
    ]
    if ctx.get("tickets"):
        lines.append(f"- **Tiket Terkait**: {', '.join(ctx['tickets'])}")
    if ctx.get("docs"):
        lines.append(f"- **Dokumen Rujukan**: {', '.join(ctx['docs'])}")
    lines.extend(["", "---", ""])

    if traces:
        for i, tr in enumerate(traces, start=1):
            lines.append(f"## Giliran {i}")
            lines.append(f"**Pengguna:** {tr.get('query', '')}")
            lines.append("")
            res: Optional[AgentResult] = tr.get("result")
            if res is not None:
                ans = strip_slot_tags(res.final_answer or "")
                lines.append(f"**Del-MaintOps Copilot:**\n\n{ans}")
                cited = [c for c in (res.citations or []) if c.get("cited_in_answer")]
                if cited:
                    c_txt = ", ".join(f"{c['doc_id']} ({c['title']})" for c in cited)
                    lines.append(f"\n*Rujukan terverifikasi:* {c_txt}")
            else:
                lines.append("**Del-MaintOps Copilot:** *(belum selesai)*")
            lines.extend(["", "---", ""])
    elif history:
        for msg in history:
            role_lbl = "Pengguna" if msg.get("role") == "user" else "Del-MaintOps Copilot"
            lines.append(f"**{role_lbl}:** {strip_slot_tags(msg.get('content', ''))}")
            lines.append("")
    else:
        lines.append("*Belum ada percakapan untuk diekspor.*")

    return "\n".join(lines)


def handle_export_markdown(session_state: Optional[Dict[str, Any]]) -> str:
    """Menulis ekspor percakapan `.md` bertimestamp dan mengembalikan path file untuk diunduh."""
    _EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"del_maintops_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    out_path = _EXPORT_DIR / fname
    out_path.write_text(build_export_markdown(session_state), encoding="utf-8")
    return str(out_path)


def _format_sla_remaining(deadline_str: str, status: str) -> str:
    """Menghitung keterangan sisa atau lewat SLA relatif terhadap waktu sekarang."""
    if status == "Resolved":
        return "Selesai"
    if not deadline_str:
        return "-"
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            dt = datetime.strptime(deadline_str.strip(), fmt)
            diff_min = int((dt - datetime.now()).total_seconds() // 60)
            if diff_min < 0:
                abs_m = abs(diff_min)
                return f"Lewat {abs_m // 60}j {abs_m % 60}m" if abs_m >= 60 else f"Lewat {abs_m} mnt"
            return f"Sisa {diff_min // 60}j {diff_min % 60}m" if diff_min >= 60 else f"Sisa {diff_min} mnt"
        except ValueError:
            continue
    return deadline_str


def load_tickets_dataframe(
    status_filter: str = "Semua",
    location_filter: str = "Semua",
) -> Tuple[List[List[Any]], List[str]]:
    """Memuat tabel tiket read-only dari `FacilityOpsStore` beserta sisa/lewat SLA."""
    from mcp_server import get_ops_store

    st_arg = None if not status_filter or status_filter == "Semua" else status_filter
    loc_arg = None if not location_filter or location_filter == "Semua" else location_filter
    tickets = get_ops_store().list_tickets(status=st_arg, location=loc_arg)
    rows: List[List[Any]] = []
    ticket_ids: List[str] = []
    for t in tickets:
        tid = str(t.get("ticket_id") or "")
        st = str(t.get("status") or "")
        ticket_ids.append(tid)
        rows.append(
            [
                tid,
                str(t.get("location") or ""),
                str(t.get("facility") or ""),
                str(t.get("urgency") or "").capitalize(),
                st,
                str(t.get("assigned_tech_id") or "-"),
                _format_sla_remaining(str(t.get("deadline") or ""), st),
            ]
        )
    return rows, ticket_ids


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
