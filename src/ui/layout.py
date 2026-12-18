"""
Konstruksi antarmuka Gradio (`gr.Blocks`) 2-kolom desktop / 1-kolom mobile
untuk Dashboard Web Del-MaintOps Copilot.
"""

from __future__ import annotations

import functools
from typing import Any, List

import gradio as gr

from ui.handlers import (
    handle_build_index,
    handle_chat_submit,
    handle_clear_conversation,
    handle_confirm_decision,
    handle_refresh_health,
    handle_reset_ops_db,
    handle_stop,
    new_session_state,
)
from ui.renderers import (
    default_tool_states,
    render_header_html,
    render_sources_html,
    render_stage_indicator,
    render_thought_traces_html,
    render_tools_status_html,
)
from ui.runtime import AppRuntime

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


def build_demo(runtime: AppRuntime) -> gr.Blocks:
    """Membangun komponen `gr.Blocks` lengkap beserta queue dan seluruh event wiring."""
    health = runtime.check_health()
    init_tools = default_tool_states()

    with gr.Blocks(
        title="Del-MaintOps Copilot — Dashboard FITE IT Del",
        analytics_enabled=False,
    ) as demo:
        session_state = gr.State(new_session_state)

        header_html = gr.HTML(
            value=render_header_html(
                mode=health["mode"],
                model_name=health["model_name"],
                warmup_state=health["warmup_state"],
                warmup_message=health["warmup_message"],
            ),
            elem_id="del-header",
        )

        with gr.Row(elem_classes=["del-main-row"]):
            # KOLOM KIRI: Dialog, Kontrol Input, Human-in-the-Loop, Contoh Skenario
            with gr.Column(scale=7, elem_classes=["del-left-col"]):
                chatbot = gr.Chatbot(
                    value=[],
                    label="Dialog Del-MaintOps Copilot",
                    elem_id="del-chatbot",
                    height=470,
                    buttons=["copy", "copy_all"],
                    placeholder=(
                        "<strong>Selamat datang di Del-MaintOps Copilot!</strong><br/>"
                        "Ajukan pertanyaan seputar SOP fasilitas FITE, status tiket kerusakan, "
                        "kualifikasi teknisi, atau rute perbaikan — atau pilih salah satu contoh di bawah."
                    ),
                )

                stage_indicator = gr.HTML(
                    value=render_stage_indicator("idle", is_running=False),
                    elem_id="del-stage-indicator",
                )

                # Panel konfirmasi Human-in-the-Loop (muncul sebelum create/update tiket)
                with gr.Group(visible=False, elem_id="del-confirm-panel") as confirm_group:
                    confirm_html = gr.HTML(value="")
                    with gr.Row():
                        approve_btn = gr.Button(
                            "Setujui & Jalankan",
                            variant="primary",
                            elem_id="del-approve-btn",
                        )
                        decline_btn = gr.Button(
                            "Tolak Aksi",
                            variant="stop",
                            elem_id="del-decline-btn",
                        )

                with gr.Row():
                    user_input = gr.Textbox(
                        label="Pertanyaan / Laporan Kerusakan",
                        placeholder="Contoh: Layar presentasi di Kelas 711 mati total saat dosen mengajar...",
                        lines=2,
                        max_lines=5,
                        scale=5,
                        elem_id="del-user-input",
                    )

                with gr.Row():
                    send_btn = gr.Button(
                        "Kirim",
                        variant="primary",
                        scale=2,
                        elem_id="del-send-btn",
                    )
                    stop_btn = gr.Button(
                        "Stop",
                        variant="stop",
                        scale=1,
                        elem_id="del-stop-btn",
                    )
                    clear_btn = gr.Button(
                        "Percakapan Baru",
                        variant="secondary",
                        scale=2,
                        elem_id="del-clear-btn",
                    )

                confirm_toggle = gr.Checkbox(
                    value=True,
                    label="Minta konfirmasi sebelum aksi yang mengubah data (buat/perbarui tiket)",
                    elem_id="del-confirm-toggle",
                )

                gr.Examples(
                    examples=OFFICIAL_EXAMPLES,
                    inputs=[user_input],
                    label="Skenario Contoh Operasional FITE IT Del",
                )

            # KOLOM KANAN: Transparansi (Jejak ReAct, Sumber Rujukan, Status MCP & Sistem)
            with gr.Column(scale=5, elem_classes=["del-right-col"]):
                with gr.Tabs(elem_id="inspector-tabs", overflow_behavior="wrap"):
                    with gr.Tab("Jejak ReAct", id="tab-trace"):
                        trace_html = gr.HTML(
                            value=render_thought_traces_html([]),
                            elem_id="del-trace-panel",
                        )

                    with gr.Tab("Sumber Rujukan", id="tab-sources"):
                        sources_html = gr.HTML(
                            value=render_sources_html([]),
                            elem_id="del-sources-panel",
                        )

                    with gr.Tab("Status Alat MCP", id="tab-status"):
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
                                elem_id="del-build-idx-btn",
                            )
                            reset_db_btn = gr.Button(
                                "Reset Data Tiket",
                                variant="secondary",
                                size="sm",
                                elem_id="del-reset-db-btn",
                            )
                        tools_html = gr.HTML(
                            value=render_tools_status_html(init_tools, health),
                            elem_id="del-tools-panel",
                        )

        chat_fn = functools.partial(handle_chat_submit, runtime=runtime)
        clear_fn = functools.partial(handle_clear_conversation, runtime=runtime)
        refresh_fn = functools.partial(handle_refresh_health, runtime=runtime)
        build_idx_fn = functools.partial(handle_build_index, runtime=runtime)
        reset_db_fn = functools.partial(handle_reset_ops_db, runtime=runtime)

        chat_outputs: List[Any] = [
            chatbot,
            user_input,
            stage_indicator,
            trace_html,
            sources_html,
            tools_html,
            confirm_group,
            confirm_html,
            header_html,
            session_state,
        ]

        submit_ev = user_input.submit(
            fn=chat_fn,
            inputs=[user_input, confirm_toggle, session_state],
            outputs=chat_outputs,
            show_progress="hidden",
        )
        send_ev = send_btn.click(
            fn=chat_fn,
            inputs=[user_input, confirm_toggle, session_state],
            outputs=chat_outputs,
            show_progress="hidden",
        )

        approve_btn.click(
            fn=lambda st: handle_confirm_decision(True, st),
            inputs=[session_state],
            outputs=[confirm_group, confirm_html],
            queue=False,
            show_progress="hidden",
        )
        decline_btn.click(
            fn=lambda st: handle_confirm_decision(False, st),
            inputs=[session_state],
            outputs=[confirm_group, confirm_html],
            queue=False,
            show_progress="hidden",
        )
        stop_btn.click(
            fn=handle_stop,
            inputs=[session_state],
            outputs=[confirm_group, confirm_html, stage_indicator],
            cancels=[submit_ev, send_ev],
            queue=False,
            show_progress="hidden",
        )
        clear_btn.click(
            fn=clear_fn,
            inputs=[session_state],
            outputs=chat_outputs,
            cancels=[submit_ev, send_ev],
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
