"""
Test Suite 15: Perombakan UI/UX & Alur Percakapan (Fase 2-4)
----------------------------------------------------------
Menguji komponen baru sesuai spesifikasi:
(a) `cards.py` untuk seluruh jenis kartu hasil + escape XSS
(b) `suggest_followups` deterministik berbasis aturan
(c) pembuangan penanda `[[TANYA:...]]` dari tampilan chat dan history
(d) slot-filling: laporan tanpa detail tidak menambah DB tiket dan menampilkan chip lokasi
(e) resolusi rujukan kontekstual & pemangkasan history > 8 giliran
(f) undo & retry tanpa merusak catatan write
(g) ekspor percakapan `.md`
(h) gating tombol `--admin` & daftar tiket read-only
(i) smoke test `create_app` dengan seluruh komponen layout baru
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import gradio as gr
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))

from agent_core import AgentResult, ThoughtStep  # noqa: E402
from app import create_app  # noqa: E402
from mcp_server import FacilityOpsStore, set_ops_store  # noqa: E402
from ui.cards import (  # noqa: E402
    render_cited_sources_strip,
    render_error_card,
    render_route_card,
    render_schedule_card,
    render_technician_equipment_card,
    render_ticket_card,
    render_tool_cards_from_steps,
)
from ui.handlers import (  # noqa: E402
    build_export_markdown,
    extract_and_strip_slot_questions,
    format_quick_report_message,
    handle_chat_submit,
    handle_confirm_decision,
    handle_retry,
    handle_undo,
    load_tickets_dataframe,
    new_session_state,
    resolve_contextual_references,
    suggest_followups,
    trim_history,
)
from ui.mock_client import MockGenAIClient  # noqa: E402
from ui.runtime import AppRuntime  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_ops_store(tmp_path):
    store = FacilityOpsStore(db_path=tmp_path / "ui15_ops.db")
    set_ops_store(store)
    yield store
    set_ops_store(None)  # type: ignore[arg-type]


class _FakeVectorStore:
    def __init__(self) -> None:
        self._collection = SimpleNamespace(count=lambda: 46)

    def search(self, query: str, k: int = 3, where=None, threshold: float = 0.35):
        q_low = query.lower()
        if "panel" in q_low or "korsleting" in q_low or "k3" in q_low:
            chunk = SimpleNamespace(
                id="SOP-05-c000",
                text="Judul: Kelistrikan & Panel Server FITE. Wajib ditangani teknisi bersertifikat ELECTRICAL (TECH-01).",
                similarity=0.84,
                distance=0.16,
                metadata={"doc_id": "SOP-05", "title": "Kelistrikan & Panel Server FITE", "category": "listrik"},
            )
            return SimpleNamespace(query=query, results=[chunk], top_similarity=0.84, threshold=threshold, rejected=False)
        chunk = SimpleNamespace(
            id="SOP-01-c000",
            text="Judul: Penanganan Proyektor/Infokus Rusak. Target SLA 2 jam.",
            similarity=0.82,
            distance=0.18,
            metadata={"doc_id": "SOP-01", "title": "Penanganan Proyektor/Infokus Rusak", "category": "proyektor"},
        )
        return SimpleNamespace(query=query, results=[chunk], top_similarity=0.82, threshold=threshold, rejected=False)


def _runtime(admin_mode: bool = False) -> AppRuntime:
    return AppRuntime(
        mock_mode=True,
        vector_store=_FakeVectorStore(),
        genai_client=MockGenAIClient(chunk_delay_s=0.0),
        auto_warmup=False,
        admin_mode=admin_mode,
    )


async def _collect_submit(msg: str, state: Dict[str, Any], rt: AppRuntime, *, auto_approve: bool = False) -> List[tuple]:
    outs: List[tuple] = []
    async for out in handle_chat_submit(msg, True, state, rt):
        outs.append(out)
        if auto_approve and out[7].get("pending_confirm"):
            handle_confirm_decision(True, out[7])
    return outs


def test_a_cards_rendering_all_types_and_xss_escaping():
    xss = "<script>alert('xss')</script>"

    t_html = render_ticket_card(
        {
            "ticket_id": "TK-020",
            "location": f"Labkom 725 {xss}",
            "facility": "Mati Listrik",
            "urgency": "tinggi",
            "status": "Assigned",
            "sla_hours": 2,
            "deadline": "2026-12-18 14:00",
            "assigned_tech_id": "TECH-01",
            "issue_description": f"Korslet {xss}",
        },
        banner_text="Tiket baru dibuat",
        previous_status="Verified",
    )
    assert "<script>" not in t_html and "&lt;script&gt;" in t_html
    assert "TK-020" in t_html and "is-active" in t_html and "Assigned" in t_html
    assert "\n" not in t_html

    r_html = render_route_card(
        {
            "astar_route": ["Posko Teknisi", f"Koridor {xss}", "Labkom 725"],
            "travel_time_minutes": 11.0,
            "optimal_verified": True,
            "sla_hours": 2,
        }
    )
    assert "<script>" not in r_html and "Terverifikasi optimal" in r_html and "11.0 menit" in r_html

    inv_html = render_technician_equipment_card(
        {
            "technicians": [
                {"tech_id": "TECH-01", "name": f"Binsar {xss}", "skills": ["ELECTRICAL"], "max_work_minutes": 240, "remaining_capacity_minutes": 120}
            ],
            "spare_equipment": [
                {"name": "Proyektor Cadangan", "available_qty": 0, "location": f"Gudang {xss}"}
            ],
        }
    )
    assert "<script>" not in inv_html and "Stok habis" in inv_html and "del-w-50" in inv_html

    sched_html = render_schedule_card(
        {
            "algorithm": "CSP",
            "is_valid": True,
            "ticket_count": 1,
            "total_travel_time_minutes": 11,
            "total_lateness_minutes": 0,
            "assignments": [
                {
                    "ticket_id": "TK-020",
                    "location": "Labkom 725",
                    "facility": "Mati Listrik",
                    "technician_id": "TECH-01",
                    "technician_name": f"Binsar {xss}",
                    "start_time": "2026-12-18 10:00",
                    "finish_time": "2026-12-18 11:00",
                    "sla_violated": False,
                }
            ],
        }
    )
    assert "<script>" not in sched_html and "Jadwal Penugasan (CSP)" in sched_html

    err_html = render_error_card("update_ticket_status", {"message": f"Gagal {xss}", "hint": f"Coba {xss}"})
    assert "<script>" not in err_html and "Pembaruan Status Tiket" in err_html

    strip = render_cited_sources_strip([{"doc_id": "SOP-01", "title": f"Judul {xss}", "cited_in_answer": True}])
    assert "<script>" not in strip and "#source-card-SOP-01" in strip


def test_b_suggest_followups_deterministic_rules():
    r_slot = AgentResult(query="lapor", final_answer="Ruang mana?\n[[TANYA:lokasi]]")
    assert all(loc in suggest_followups(r_slot) for loc in ("Kelas 711", "Labkom 725"))

    r_ood = AgentResult(query="harga tiket pesawat", final_answer="Maaf di luar cakupan.", rejected_ood=True)
    assert suggest_followups(r_ood) == ["Tanya SOP fasilitas", "Cek status tiket", "Lapor kerusakan"]

    r_err = AgentResult(query="cek", final_answer="Gagal", terminated_reason="error")
    assert suggest_followups(r_err) == ["Coba lagi"]

    r_created = AgentResult(
        query="buat",
        final_answer="Dibuat",
        steps=[
            ThoughtStep(
                iteration=1,
                thought="",
                action_name="create_maintenance_ticket",
                action_args={},
                observation={"ok": True, "data": {"created": True, "ticket": {"ticket_id": "TK-021", "location": "Kelas 711"}}},
            )
        ],
    )
    f_created = suggest_followups(r_created)
    assert "Hitung rute teknisi ke Kelas 711" in f_created and len(f_created) <= 3

    r_assigned = AgentResult(
        query="cek",
        final_answer="Ada",
        steps=[
            ThoughtStep(
                iteration=1,
                thought="",
                action_name="check_ticket_status",
                action_args={},
                observation={"ok": True, "data": {"tickets": [{"ticket_id": "TK-011", "status": "Assigned"}]}},
            )
        ],
    )
    assert any("Tandai tiket TK-011 selesai" == x for x in suggest_followups(r_assigned))

    r_sop = AgentResult(query="sop", final_answer="SOP", citations=[{"doc_id": "SOP-01", "cited_in_answer": True}])
    assert "Buat laporan kerusakan untuk ini" in suggest_followups(r_sop)


def test_c_d_slot_filling_strips_markers_and_avoids_db_write(isolated_ops_store):
    rt = _runtime()
    state = new_session_state()
    before = len(isolated_ops_store.list_tickets())

    cleaned, slots = extract_and_strip_slot_questions("Ruang mana?\n[[TANYA:lokasi]] [[TANYA:fasilitas]]")
    assert cleaned == "Ruang mana?"
    assert slots == ["lokasi", "fasilitas"]

    outs = asyncio.run(_collect_submit("tolong lapor kerusakan", state, rt))
    final = outs[-1]
    msgs, _, _, _, _, _, _, next_state = final
    ans = [m for m in msgs if m.get("role") == "assistant" and not m.get("metadata")][-1]
    assert "[[TANYA:" not in ans["content"]
    assert "[[TANYA:" not in next_state["history"][-1]["content"]
    opt_vals = [o["value"] for o in (ans.get("options") or [])]
    assert "Kelas 711" in opt_vals and "Labkom 725" in opt_vals
    assert len(isolated_ops_store.list_tickets()) == before

    # Formulir Lapor Cepat menyusun pesan terstruktur dan memicu create_maintenance_ticket lewat HITL
    quick_msg = format_quick_report_message("Kelas 711", "WiFi", "Access point mati mendadak.", True, False)
    outs2 = asyncio.run(_collect_submit(quick_msg, next_state, rt, auto_approve=True))
    assert len(isolated_ops_store.list_tickets()) == before + 1
    ans2 = [m for m in outs2[-1][0] if m.get("role") == "assistant" and not m.get("metadata")][-1]
    assert "del-card-ticket" in ans2["content"]


def test_e_reference_resolution_and_history_trimming():
    resolved = resolve_contextual_references(
        "bagaimana status tiket tadi di ruangan itu?",
        {"tickets": ["TK-020"], "locations": ["Labkom 725"], "docs": ["SOP-05"]},
    )
    assert "[Konteks sesi:" in resolved
    assert "TK-020" in resolved and "Labkom 725" in resolved

    unchanged = resolve_contextual_references("Apa SOP proyektor?", {"tickets": ["TK-020"]})
    assert unchanged == "Apa SOP proyektor?"

    long_hist: List[Dict[str, str]] = []
    for i in range(1, 13):  # 12 giliran (24 pesan) -> harus dipangkas jadi ringkasan + 16 pesan terakhir
        long_hist.append({"role": "user", "content": f"Cek tiket TK-{i:03d} di Kelas 711"})
        long_hist.append({"role": "assistant", "content": f"Status TK-{i:03d} berdasarkan [SOP-01] oke."})
    trimmed = trim_history(long_hist, max_turns=8)
    assert len(trimmed) == 17
    assert trimmed[0]["content"].startswith("Sebelumnya dibahas:")
    assert "TK-001" in trimmed[0]["content"]
    assert "TK-012" in trimmed[-1]["content"]


def test_f_g_undo_retry_and_export_markdown(isolated_ops_store):
    rt = _runtime()
    state = new_session_state()

    outs1 = asyncio.run(_collect_submit("Di Labkom 725 ada korsleting panel server saat praktikum. Jelaskan aturan K3 dan teknisi yang berwenang, buat tiketnya, dan hitung estimasi rute dari Posko Teknisi.", state, rt, auto_approve=True))
    state = outs1[-1][7]
    md = build_export_markdown(state)
    assert "# Ekspor Percakapan Del-MaintOps Copilot" in md
    assert "TK-020" in md and "SOP-05" in md

    # Undo giliran pertama (yang memanggil create_maintenance_ticket non-error / ok)
    evt_undo = gr.UndoData(target=None, data={"index": 0, "value": ""})
    undone = handle_undo(evt_undo, state, rt)
    assert undone[7]["turn_traces"] == []
    assert undone[7]["history"] == []
    assert any("tetap dipertahankan" in m.get("content", "") for m in undone[0])

    # Uji retry pada giliran normal
    state2 = new_session_state()
    outs_a = asyncio.run(_collect_submit("harga tiket pesawat Jakarta ke Medan", state2, rt))
    state2 = outs_a[-1][7]

    async def _run_retry():
        res = []
        evt_r = gr.RetryData(target=None, data={"index": 0, "value": "harga tiket pesawat Jakarta ke Medan"})
        async for item in handle_retry(evt_r, True, state2, rt):
            res.append(item)
        return res

    retried = asyncio.run(_run_retry())
    assert len(retried[-1][7]["turn_traces"]) == 1


def test_h_i_ticket_drawer_dataframe_admin_gating_and_app_smoke():
    rows_all, ids_all = load_tickets_dataframe("Semua", "Semua")
    assert len(rows_all) >= 10 and "TK-020" in ids_all

    rows_lab, _ = load_tickets_dataframe("Semua", "Labkom 725")
    assert all(r[1] == "Labkom 725" for r in rows_lab)

    demo, _ = create_app(mock_mode=True, auto_warmup=False, admin_mode=False)
    cfg = demo.get_config_file()
    elem_ids = {c["props"].get("elem_id") for c in cfg["components"] if c["props"].get("elem_id")}
    for expected in (
        "del-topbar",
        "del-role-selector",
        "del-tickets-btn",
        "del-export-btn",
        "del-tickets-drawer",
        "del-quick-report-box",
        "del-followup-nonce",
        "del-inspector-sidebar",
    ):
        assert expected in elem_ids

    comps = {c["props"].get("elem_id"): c["props"] for c in cfg["components"] if c["props"].get("elem_id")}
    assert comps["del-build-idx-btn"]["visible"] is False
    assert comps["del-reset-db-btn"]["visible"] is False
