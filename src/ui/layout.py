"""
Konstruksi antarmuka Gradio (`gr.Blocks`) satu kolom modern terpusat
dengan Sidebar Inspektur, formulir Lapor Cepat, drawer Tiket, mode Peran,
ekspor Markdown, feedback/retry/undo, dan gating mode `--admin`.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import gradio as gr

from mcp_server import FACILITY_SPECS, FITE_UNIFIED_GRAPH, VALID_STATUSES
from ui.handlers import (
    _make_header,
    _pack,
    format_quick_report_message,
    handle_build_index,
    handle_chat_submit,
    handle_clear_context,
    handle_clear_conversation,
    handle_export_markdown,
    handle_feedback,
    handle_option_select,
    handle_refresh_health,
    handle_reset_ops_db,
    handle_retry,
    handle_stop,
    handle_undo,
    load_tickets_dataframe,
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

_LOCATIONS_CHOICES = sorted(FITE_UNIFIED_GRAPH.keys())
_FACILITIES_CHOICES = sorted(FACILITY_SPECS.keys())
_STATUS_FILTER_CHOICES = ["Semua", *VALID_STATUSES]
_LOC_FILTER_CHOICES = ["Semua", *_LOCATIONS_CHOICES]
_VALID_ROLES = ("Pelapor", "Teknisi", "Admin")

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
    """Membangun komponen `gr.Blocks` satu kolom modern beserta seluruh kontrol interaksi."""
    health = runtime.check_health()
    init_tools = default_tool_states()
    admin_visible = bool(getattr(runtime, "admin_mode", False))

    with gr.Blocks(
        title="Del-MaintOps Copilot — Asisten Fasilitas FITE IT Del",
        analytics_enabled=False,
    ) as demo:
        session_state = gr.State(new_session_state)
        browser_prefs = gr.BrowserState(
            {"role": "Pelapor", "recent_queries": []},
            storage_key="del_maintops_prefs_v1",
        )
        settings_open_state = gr.State(False)
        examples_open_state = gr.State(False)
        quick_open_state = gr.State(False)
        tickets_open_state = gr.State(False)

        followup_nonce = gr.Number(
            value=0,
            precision=0,
            elem_id="del-followup-nonce",
            elem_classes=["del-hidden-trigger"],
            container=False,
        )

        # ==================== HEADER TIPIS (~56px) ====================
        with gr.Row(elem_id="del-topbar"):
            header_html = gr.HTML(
                value=_make_header(runtime, health),
                elem_id="del-header",
                container=False,
            )
            role_selector = gr.Radio(
                choices=list(_VALID_ROLES),
                value="Pelapor",
                show_label=False,
                container=False,
                elem_id="del-role-selector",
                elem_classes=["del-role-pills"],
            )
            with gr.Row(elem_classes=["del-topbar-actions"]):
                tickets_btn = gr.Button(
                    "Tiket",
                    size="sm",
                    elem_id="del-tickets-btn",
                    elem_classes=["del-hdr-btn"],
                )
                export_btn = gr.DownloadButton(
                    "Ekspor",
                    value=None,
                    size="sm",
                    elem_id="del-export-btn",
                    elem_classes=["del-hdr-btn"],
                )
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
            gr.HTML(
                "<p class='del-muted-sm' style='margin:4px 0 0 0;'>"
                "Catatan: Pemilih peran (Pelapor / Teknisi / Admin) hanya menyesuaikan bahasa dan saran langkah lanjut, bukan hak akses."
                "</p>",
                container=False,
            )

        # Drawer Daftar Tiket read-only (Fase 4)
        with gr.Column(visible=False, elem_id="del-tickets-drawer") as tickets_drawer:
            with gr.Row():
                gr.HTML("<strong>Daftar Tiket Operasional (Read-Only)</strong>", container=False)
                tickets_close_btn = gr.Button("Tutup", size="sm", elem_id="del-tickets-close-btn")
            with gr.Row():
                ticket_status_filter = gr.Dropdown(
                    choices=_STATUS_FILTER_CHOICES,
                    value="Semua",
                    label="Status",
                    elem_id="del-ticket-filter-status",
                )
                ticket_loc_filter = gr.Dropdown(
                    choices=_LOC_FILTER_CHOICES,
                    value="Semua",
                    label="Lokasi",
                    elem_id="del-ticket-filter-loc",
                )
            tickets_df = gr.Dataframe(
                value=[],
                headers=["ID", "Lokasi", "Fasilitas", "Urgensi", "Status", "Teknisi", "SLA"],
                datatype=["str", "str", "str", "str", "str", "str", "str"],
                type="array",
                interactive=False,
                wrap=True,
                elem_id="del-tickets-df",
            )
            with gr.Row():
                selected_ticket_dd = gr.Dropdown(
                    choices=[],
                    value=None,
                    label="Pilih tiket untuk ditanyakan",
                    elem_id="del-ticket-pick-dd",
                )
                ask_ticket_btn = gr.Button(
                    "Tanyakan ke Copilot",
                    variant="primary",
                    size="sm",
                    elem_id="del-ask-ticket-btn",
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
                sanitize_html=True,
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

            # Formulir Lapor Cepat (tersembunyi secara default)
            with gr.Column(visible=False, elem_id="del-quick-report-box") as quick_report_box:
                gr.HTML("<strong>Formulir Lapor Kerusakan Cepat</strong>", container=False)
                with gr.Row():
                    qr_location = gr.Dropdown(
                        choices=_LOCATIONS_CHOICES,
                        value="Kelas 711" if "Kelas 711" in _LOCATIONS_CHOICES else _LOCATIONS_CHOICES[0],
                        label="Lokasi FITE",
                        elem_id="del-qr-loc",
                    )
                    qr_facility = gr.Dropdown(
                        choices=_FACILITIES_CHOICES,
                        value="Proyektor" if "Proyektor" in _FACILITIES_CHOICES else _FACILITIES_CHOICES[0],
                        label="Fasilitas / Perangkat",
                        elem_id="del-qr-fac",
                    )
                qr_symptoms = gr.Textbox(
                    label="Gejala / Keluhan",
                    placeholder="Contoh: Lampu proyektor berkedip lalu mati total saat kuliah.",
                    lines=2,
                    elem_id="del-qr-desc",
                )
                with gr.Row():
                    qr_practicum = gr.Checkbox(
                        value=False,
                        label="Sedang ada kuliah/praktikum",
                        elem_id="del-qr-prac",
                    )
                    qr_hazard = gr.Checkbox(
                        value=False,
                        label="Ada bahaya keselamatan (listrik/korsleting/asap)",
                        elem_id="del-qr-haz",
                    )
                with gr.Row():
                    qr_submit_btn = gr.Button(
                        "Kirim Laporan",
                        variant="primary",
                        size="sm",
                        elem_id="del-qr-submit",
                    )
                    qr_cancel_btn = gr.Button(
                        "Batal",
                        variant="secondary",
                        size="sm",
                        elem_id="del-qr-cancel",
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
                with gr.Row(elem_classes=["del-below-actions"]):
                    examples_toggle_btn = gr.Button(
                        "Contoh skenario ▾",
                        size="sm",
                        elem_id="del-examples-toggle-btn",
                        elem_classes=["del-examples-toggle"],
                    )
                    quick_report_toggle_btn = gr.Button(
                        "Lapor cepat",
                        size="sm",
                        elem_id="del-quick-report-toggle-btn",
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
        async def chat_fn(
            msg: str,
            confirm_enabled: bool,
            state: Optional[Dict[str, Any]],
            role_mode: str = "Pelapor",
        ) -> AsyncIterator[Tuple[Any, ...]]:
            async for out in handle_chat_submit(
                msg, confirm_enabled, state, runtime, role_mode=role_mode
            ):
                yield out

        async def retry_fn(
            evt: gr.RetryData,
            confirm_enabled: bool,
            state: Optional[Dict[str, Any]],
            role_mode: str = "Pelapor",
        ) -> AsyncIterator[Tuple[Any, ...]]:
            async for out in handle_retry(
                evt, confirm_enabled, state, runtime, role_mode=role_mode
            ):
                yield out

        def undo_fn(
            evt: gr.UndoData,
            state: Optional[Dict[str, Any]],
        ) -> Tuple[Any, ...]:
            return handle_undo(evt, state, runtime)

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

        def _sync_browser_prefs(
            role: str,
            state: Optional[Dict[str, Any]],
            prefs: Optional[Dict[str, Any]],
        ) -> Dict[str, Any]:
            cur = dict(prefs or {})
            cur["role"] = role if role in _VALID_ROLES else "Pelapor"
            traces = list((state or {}).get("turn_traces") or [])
            cur["recent_queries"] = [str(t.get("query", ""))[:80] for t in traces[-3:] if t.get("query")]
            return cur

        submit_ev = user_input.submit(
            fn=chat_fn,
            inputs=[user_input, confirm_toggle, session_state, role_selector],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        submit_ev.then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
            queue=False,
            show_progress="hidden",
        ).then(
            fn=_sync_browser_prefs,
            inputs=[role_selector, session_state, browser_prefs],
            outputs=[browser_prefs],
            queue=False,
            show_progress="hidden",
        )

        followup_ev = followup_nonce.change(
            fn=chat_fn,
            inputs=[user_input, confirm_toggle, session_state, role_selector],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        followup_ev.then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
            queue=False,
            show_progress="hidden",
        )

        async def handle_intent_card(
            evt: gr.SelectData,
            confirm_enabled: bool,
            state: Optional[Dict[str, Any]],
            role_mode: str,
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
            async for out in handle_chat_submit(
                prompt, confirm_enabled, cur_state, runtime, role_mode=role_mode
            ):
                yield out

        card_ev = chatbot.example_select(
            fn=handle_intent_card,
            inputs=[confirm_toggle, session_state, role_selector],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        card_ev.then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
            queue=False,
            show_progress="hidden",
        ).then(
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
                inputs=[user_input, confirm_toggle, session_state, role_selector],
                outputs=chat_outputs,
                show_progress="hidden",
            )
            ev.then(
                fn=handle_export_markdown,
                inputs=[session_state],
                outputs=[export_btn],
                queue=False,
                show_progress="hidden",
            )
            ex_evs.append(ev)

        quick_submit_ev = qr_submit_btn.click(
            fn=lambda loc, fac, desc, prac, haz: (
                format_quick_report_message(loc, fac, desc, prac, haz),
                gr.update(visible=False),
                False,
            ),
            inputs=[qr_location, qr_facility, qr_symptoms, qr_practicum, qr_hazard],
            outputs=[user_input, quick_report_box, quick_open_state],
            queue=False,
            show_progress="hidden",
        ).then(
            fn=chat_fn,
            inputs=[user_input, confirm_toggle, session_state, role_selector],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        quick_submit_ev.then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
            queue=False,
            show_progress="hidden",
        )

        retry_ev = chatbot.retry(
            fn=retry_fn,
            inputs=[confirm_toggle, session_state, role_selector],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        retry_ev.then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
            queue=False,
            show_progress="hidden",
        )

        undo_ev = chatbot.undo(
            fn=undo_fn,
            inputs=[session_state],
            outputs=chat_outputs,
            queue=False,
            show_progress="hidden",
        )
        undo_ev.then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
            queue=False,
            show_progress="hidden",
        )

        chatbot.like(
            fn=handle_feedback,
            inputs=[session_state],
            outputs=None,
            queue=False,
            show_progress="hidden",
        )

        all_stream_evs = [submit_ev, followup_ev, card_ev, quick_submit_ev, retry_ev, *ex_evs]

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
            inputs=[session_state, followup_nonce],
            outputs=[user_input, followup_nonce],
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
        ).then(
            fn=handle_export_markdown,
            inputs=[session_state],
            outputs=[export_btn],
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

        # Popover & Drawers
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
        quick_report_toggle_btn.click(
            fn=lambda is_open: (gr.update(visible=not is_open), not is_open),
            inputs=[quick_open_state],
            outputs=[quick_report_box, quick_open_state],
            queue=False,
            show_progress="hidden",
        )
        qr_cancel_btn.click(
            fn=lambda: (gr.update(visible=False), False),
            inputs=[],
            outputs=[quick_report_box, quick_open_state],
            queue=False,
            show_progress="hidden",
        )

        # Panel Tiket read-only
        def _refresh_tickets_panel(st_filter: str, loc_filter: str) -> Tuple[List[List[Any]], Any]:
            rows, ids = load_tickets_dataframe(st_filter, loc_filter)
            default_id = ids[0] if ids else None
            return rows, gr.update(choices=ids, value=default_id)

        def _toggle_tickets_drawer(
            is_open: bool, st_filter: str, loc_filter: str
        ) -> Tuple[Any, bool, List[List[Any]], Any]:
            next_open = not is_open
            rows, ids = load_tickets_dataframe(st_filter, loc_filter) if next_open else ([], [])
            dd_upd = gr.update(choices=ids, value=ids[0] if ids else None) if next_open else gr.update()
            return gr.update(visible=next_open), next_open, rows, dd_upd

        tickets_btn.click(
            fn=_toggle_tickets_drawer,
            inputs=[tickets_open_state, ticket_status_filter, ticket_loc_filter],
            outputs=[tickets_drawer, tickets_open_state, tickets_df, selected_ticket_dd],
            queue=False,
            show_progress="hidden",
        )
        tickets_close_btn.click(
            fn=lambda: (gr.update(visible=False), False),
            inputs=[],
            outputs=[tickets_drawer, tickets_open_state],
            queue=False,
            show_progress="hidden",
        )
        ticket_status_filter.change(
            fn=_refresh_tickets_panel,
            inputs=[ticket_status_filter, ticket_loc_filter],
            outputs=[tickets_df, selected_ticket_dd],
            queue=False,
            show_progress="hidden",
        )
        ticket_loc_filter.change(
            fn=_refresh_tickets_panel,
            inputs=[ticket_status_filter, ticket_loc_filter],
            outputs=[tickets_df, selected_ticket_dd],
            queue=False,
            show_progress="hidden",
        )

        def _pick_ticket_row(evt: gr.SelectData, rows: List[List[Any]]) -> Any:
            r_idx = evt.index[0] if isinstance(evt.index, (list, tuple)) else int(evt.index or 0)
            if 0 <= r_idx < len(rows) and rows[r_idx]:
                return gr.update(value=str(rows[r_idx][0]))
            return gr.update()

        tickets_df.select(
            fn=_pick_ticket_row,
            inputs=[tickets_df],
            outputs=[selected_ticket_dd],
            queue=False,
            show_progress="hidden",
        )
        ask_ticket_btn.click(
            fn=lambda tid: (
                f"Cek status tiket {tid}" if tid else "Cek status semua tiket aktif",
                gr.update(visible=False),
                False,
            ),
            inputs=[selected_ticket_dd],
            outputs=[user_input, tickets_drawer, tickets_open_state],
            queue=False,
            show_progress="hidden",
        ).then(
            fn=None,
            inputs=None,
            outputs=None,
            js="() => { const ta = document.querySelector('#del-user-input textarea'); if (ta) ta.focus(); }",
        )

        role_selector.change(
            fn=_sync_browser_prefs,
            inputs=[role_selector, session_state, browser_prefs],
            outputs=[browser_prefs],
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

        def _on_app_load(
            state: Optional[Dict[str, Any]],
            prefs: Optional[Dict[str, Any]],
        ) -> Tuple[str, str, str, str]:
            t_html, h_html = refresh_fn(state)
            role_val = str((prefs or {}).get("role") or "Pelapor")
            if role_val not in _VALID_ROLES:
                role_val = "Pelapor"
            exp_path = handle_export_markdown(state)
            return t_html, h_html, role_val, exp_path

        demo.load(
            fn=_on_app_load,
            inputs=[session_state, browser_prefs],
            outputs=[tools_html, header_html, role_selector, export_btn],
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
