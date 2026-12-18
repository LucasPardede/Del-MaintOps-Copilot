"""
Konstruksi antarmuka Gradio (`gr.Blocks`) satu kolom modern terpusat
dengan `gr.Sidebar` Inspektur di kanan dan dukungan mode `--admin`.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import gradio as gr

from ui.handlers import (
    _make_header,
    _pack,
    handle_build_index,
    handle_chat_submit,
    handle_clear_context,
    handle_clear_conversation,
    handle_option_select,
    handle_refresh_health,
    handle_reset_ops_db,
    handle_stop,
    new_session_state,
)
from ui.renderers import (
    default_tool_states,
    render_context_chips_html,
    render_sources_html,
    render_thought_traces_html,
    render_tools_status_html,
)
from ui.runtime import AppRuntime

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_AVATAR_PATH = str(_ASSETS_DIR / "assistant_avatar.svg")

OFFICIAL_EXAMPLES: List[List[str]] = [
    [
        "Layar presentasi di Kelas 711 mati total saat dosen mengajar. Apa prosedur penanganannya dan berapa target SLA-nya?"
    ],
    [
        "Tolong cek status tiket TK-020 saat ini dan apakah masih ada stok Proyektor Portabel Cadangan?"
    ],
    [
        "Di Labkom 725 ada korsleting panel server saat praktikum. Jelaskan aturan K3 dan teknisi yang berwenang, buat tiketnya, dan hitung estimasi rute dari Posko Teknisi."
    ],
    [
        "Tugaskan teknisi Roy (TECH-02) untuk menangani tiket TK-020 dengan status Assigned."
    ],
    [
        "harga tiket pesawat Jakarta ke Medan"
    ],
]

INTENT_CARDS: List[Dict[str, str]] = [
    {
        "display_text": "🔧 Lapor kerusakan\nLaporkan fasilitas rusak dengan panduan langkah demi langkah",
        "text": "Saya ingin melaporkan kerusakan fasilitas di FITE.",
    },
    {
        "display_text": "🎫 Cek status tiket\nLacak progres tiket aktif, teknisi, dan target SLA",
        "text": "Cek status tiket TK-",
    },
    {
        "display_text": "📘 Tanya SOP & K3\nCari prosedur resmi perbaikan, aturan keselamatan, dan SLA",
        "text": "Apa prosedur penanganan proyektor mati total dan berapa target SLA-nya?",
    },
    {
        "display_text": "🧭 Rute & jadwal teknisi\nHitung jalur tercepat dan optimalkan jadwal penugasan teknisi",
        "text": "Hitung rute dari Posko Teknisi ke Labkom 725 dan jadwalkan teknisi untuk semua tiket aktif.",
    },
]

_HERO_PLACEHOLDER = (
    "<div class='del-hero'>"
    "<div class='del-hero-badge' aria-hidden='true'>🛠</div>"
    "<h2>Halo! Ada kendala fasilitas di FITE?</h2>"
    "<p>Laporkan kerusakan, cek progres tiket, atau tanyakan prosedur SOP &amp; K3 dengan rujukan terverifikasi.</p>"
    "</div>"
)


def build_demo(runtime: AppRuntime) -> gr.Blocks:
    """Membangun komponen `gr.Blocks` satu kolom modern beserta Sidebar Inspektur."""
    health = runtime.check_health()
    init_tools = default_tool_states()
    admin_visible = bool(getattr(runtime, "admin_mode", False))

    with gr.Blocks(
        title="Del-MaintOps Copilot — Asisten Fasilitas FITE IT Del",
        analytics_enabled=False,
    ) as demo:
        session_state = gr.State(new_session_state)
        settings_open_state = gr.State(False)
        examples_open_state = gr.State(False)

        # ==================== HEADER TIPIS (~56px) ====================
        with gr.Row(elem_id="del-topbar"):
            header_html = gr.HTML(
                value=_make_header(runtime, health),
                elem_id="del-header",
                container=False,
            )
            with gr.Row(elem_classes=["del-topbar-actions"]):
                clear_btn = gr.Button(
                    "Baru",
                    size="sm",
                    elem_id="del-clear-btn",
                    elem_classes=["del-hdr-btn"],
                )
                settings_btn = gr.Button(
                    "⚙",
                    size="sm",
                    elem_id="del-settings-btn",
                    elem_classes=["del-hdr-btn", "del-hdr-icon-only"],
                )
                gr.HTML(
                    "<div style='display:inline-flex;gap:6px;align-items:center;'>"
                    "<button type='button' id='del-inspector-btn' class='del-hdr-btn' "
                    "aria-label='Buka atau tutup Inspektur'>🔍 <span class='del-btn-lbl'>Inspektur</span></button>"
                    "<button type='button' id='del-theme-btn' class='del-hdr-btn del-hdr-icon-only' "
                    "aria-label='Ganti tema terang atau gelap'>☾</button>"
                    "</div>",
                    container=False,
                )

        # Popover pengaturan (tersembunyi secara default)
        with gr.Column(visible=False, elem_id="del-settings-popover") as settings_popover:
            confirm_toggle = gr.Checkbox(
                value=True,
                label="Minta konfirmasi sebelum aksi yang mengubah data (buat/perbarui tiket)",
                elem_id="del-confirm-toggle",
            )

        # ==================== AREA CHAT UTAMA (SATU KOLOM) ====================
        with gr.Column(elem_id="del-chat-shell"):
            chatbot = gr.Chatbot(
                value=[],
                show_label=False,
                container=False,
                elem_id="del-chatbot",
                layout="bubble",
                autoscroll=True,
                group_consecutive_messages=True,
                buttons=["copy", "copy_all"],
                avatar_images=(None, _AVATAR_PATH),
                placeholder=_HERO_PLACEHOLDER,
                examples=INTENT_CARDS,
            )

            status_html = gr.HTML(
                value="",
                elem_id="del-context-chips",
                container=False,
            )
            clear_ctx_btn = gr.Button(
                "Kosongkan konteks",
                elem_id="del-clear-ctx-hidden-btn",
                elem_classes=["del-hidden-trigger"],
            )

            with gr.Column(elem_id="del-input-dock"):
                user_input = gr.Textbox(
                    show_label=False,
                    container=False,
                    placeholder="Ceritakan masalahnya atau tanyakan SOP FITE...",
                    lines=1,
                    max_lines=6,
                    submit_btn=True,
                    stop_btn=True,
                    elem_id="del-user-input",
                )
                gr.HTML(
                    "<div class='del-input-meta'>"
                    "<span>Enter untuk kirim · Shift+Enter baris baru</span>"
                    "<span id='del-char-counter'></span>"
                    "</div>",
                    container=False,
                )

            with gr.Row(elem_classes=["del-below-input-row"]):
                examples_toggle_btn = gr.Button(
                    "Contoh skenario ▾",
                    size="sm",
                    elem_id="del-examples-toggle-btn",
                    elem_classes=["del-examples-toggle"],
                )
                gr.HTML(
                    "<p class='del-disclaimer'>Copilot bisa keliru. Periksa sitasi sebelum bertindak.</p>",
                    container=False,
                )

            with gr.Column(visible=False, elem_id="del-examples-drawer") as examples_drawer:
                example_btns: List[Tuple[gr.Button, str]] = []
                for idx, (ex_text,) in enumerate(OFFICIAL_EXAMPLES, start=1):
                    short_lbl = ex_text if len(ex_text) <= 84 else ex_text[:81] + "..."
                    btn = gr.Button(
                        f"{idx}. {short_lbl}",
                        size="sm",
                        elem_id=f"del-official-ex-{idx}",
                        elem_classes=["del-example-item-btn"],
                    )
                    example_btns.append((btn, ex_text))

        # ==================== SIDEBAR INSPEKTUR (DEFAULT TERTUTUP) ====================
        with gr.Sidebar(
            label="Inspektur",
            position="right",
            open=False,
            width=420,
            elem_id="del-inspector-sidebar",
        ):
            gr.HTML(
                "<div class='del-sidebar-hdr'>"
                "<strong style='font-size:0.95rem;'>Inspektur Transparansi</strong>"
                "<button type='button' id='del-sidebar-close-btn' class='del-hdr-btn del-hdr-icon-only' "
                "aria-label='Tutup Inspektur'>×</button>"
                "</div>",
                container=False,
            )
            with gr.Tabs(elem_id="inspector-tabs", overflow_behavior="wrap"):
                with gr.Tab("Proses", id="tab-trace"):
                    trace_html = gr.HTML(
                        value=render_thought_traces_html([]),
                        elem_id="del-trace-panel",
                    )

                with gr.Tab("Sumber", id="tab-sources"):
                    sources_html = gr.HTML(
                        value=render_sources_html([]),
                        elem_id="del-sources-panel",
                    )

                with gr.Tab("Sistem", id="tab-status"):
                    with gr.Row():
                        refresh_btn = gr.Button(
                            "Periksa ulang",
                            variant="secondary",
                            size="sm",
                            elem_id="del-refresh-btn",
                        )
                        build_idx_btn = gr.Button(
                            "Bangun Indeks SOP",
                            variant="secondary",
                            size="sm",
                            visible=admin_visible,
                            elem_id="del-build-idx-btn",
                        )
                        reset_db_btn = gr.Button(
                            "Reset Data Tiket",
                            variant="secondary",
                            size="sm",
                            visible=admin_visible,
                            elem_id="del-reset-db-btn",
                        )
                    tools_html = gr.HTML(
                        value=render_tools_status_html(init_tools, health),
                        elem_id="del-tools-panel",
                    )

        # ==================== EVENT WIRING (KONTRAK 8-ELEMEN) ====================
        chat_fn = functools.partial(handle_chat_submit, runtime=runtime)
        clear_fn = functools.partial(handle_clear_conversation, runtime=runtime)
        refresh_fn = functools.partial(handle_refresh_health, runtime=runtime)
        build_idx_fn = functools.partial(handle_build_index, runtime=runtime)
        reset_db_fn = functools.partial(handle_reset_ops_db, runtime=runtime)

        chat_outputs: List[Any] = [
            chatbot,
            user_input,
            status_html,
            trace_html,
            sources_html,
            tools_html,
            header_html,
            session_state,
        ]

        submit_ev = user_input.submit(
            fn=chat_fn,
            inputs=[user_input, confirm_toggle, session_state],
            outputs=chat_outputs,
            show_progress="hidden",
        )

        async def handle_intent_card(
            evt: gr.SelectData,
            confirm_enabled: bool,
            state: Optional[Dict[str, Any]],
        ) -> AsyncIterator[Tuple[Any, ...]]:
            raw_idx = evt.index
            idx = raw_idx[0] if isinstance(raw_idx, (list, tuple)) else int(raw_idx)
            cur_state = dict(state or new_session_state())
            # Kartu 2 ("Cek status tiket"): isi awalan lalu fokus ke kotak ketik
            if idx == 1:
                h = runtime.check_health()
                yield _pack(
                    list(cur_state.get("chatbot_messages") or []),
                    "Cek status tiket TK-",
                    render_context_chips_html(cur_state.get("last_context")),
                    render_thought_traces_html(cur_state.get("turn_traces") or []),
                    render_sources_html(cur_state.get("turn_traces") or []),
                    render_tools_status_html(
                        cur_state.get("tool_states") or default_tool_states(), h
                    ),
                    _make_header(runtime, h),
                    cur_state,
                )
                return

            prompt = (
                INTENT_CARDS[idx]["text"]
                if 0 <= idx < len(INTENT_CARDS)
                else str(evt.value or "")
            )
            async for out in handle_chat_submit(prompt, confirm_enabled, cur_state, runtime):
                yield out

        card_ev = chatbot.example_select(
            fn=handle_intent_card,
            inputs=[confirm_toggle, session_state],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        card_ev.then(
            fn=None,
            inputs=None,
            outputs=None,
            js=(
                "() => { "
                "const ta = document.querySelector('#del-user-input textarea'); "
                "if (ta && ta.value.startsWith('Cek status tiket TK-')) ta.focus(); "
                "}"
            ),
        )

        ex_evs = []
        for btn, ex_text in example_btns:
            ev = btn.click(
                fn=lambda cur_text=ex_text: (cur_text, gr.update(visible=False), False),
                inputs=[],
                outputs=[user_input, examples_drawer, examples_open_state],
                queue=False,
                show_progress="hidden",
            ).then(
                fn=chat_fn,
                inputs=[user_input, confirm_toggle, session_state],
                outputs=chat_outputs,
                show_progress="hidden",
            )
            ex_evs.append(ev)

        all_stream_evs = [submit_ev, card_ev, *ex_evs]

        user_input.stop(
            fn=handle_stop,
            inputs=[session_state],
            outputs=None,
            cancels=all_stream_evs,
            queue=False,
            show_progress="hidden",
        )
        chatbot.option_select(
            fn=handle_option_select,
            inputs=[session_state],
            outputs=None,
            queue=False,
            show_progress="hidden",
        )
        clear_btn.click(
            fn=clear_fn,
            inputs=[session_state],
            outputs=chat_outputs,
            cancels=all_stream_evs,
            queue=False,
            show_progress="hidden",
        )
        clear_ctx_btn.click(
            fn=handle_clear_context,
            inputs=[session_state],
            outputs=[status_html, session_state],
            queue=False,
            show_progress="hidden",
        )
        settings_btn.click(
            fn=lambda is_open: (gr.update(visible=not is_open), not is_open),
            inputs=[settings_open_state],
            outputs=[settings_popover, settings_open_state],
            queue=False,
            show_progress="hidden",
        )
        examples_toggle_btn.click(
            fn=lambda is_open: (gr.update(visible=not is_open), not is_open),
            inputs=[examples_open_state],
            outputs=[examples_drawer, examples_open_state],
            queue=False,
            show_progress="hidden",
        )
        refresh_btn.click(
            fn=refresh_fn,
            inputs=[session_state],
            outputs=[tools_html, header_html],
            queue=False,
            show_progress="hidden",
        )
        demo.load(
            fn=refresh_fn,
            inputs=[session_state],
            outputs=[tools_html, header_html],
            queue=False,
            show_progress="hidden",
        )
        build_idx_btn.click(
            fn=build_idx_fn,
            inputs=[session_state],
            outputs=[tools_html, header_html],
            show_progress="minimal",
        )
        reset_db_btn.click(
            fn=reset_db_fn,
            inputs=[session_state],
            outputs=[tools_html, header_html],
            queue=False,
            show_progress="hidden",
        )

    demo.queue(default_concurrency_limit=4, max_size=24)
    return demo
