"""
Skrip QA Runner ReAct Agent (Milestone 4 — Geralda Natali Gultom)
----------------------------------------------------------------
Menjalankan 5 skenario uji resmi (RAG, MCP, Multi-Langkah, Self-Correction,
dan OOD Safe Refusal) serta mengekspor rekaman jejak penalaran
(Thought -> Action -> Observation) ke Markdown.

Penggunaan:
    # Mode simulasi deterministik (tanpa API Key, menguji FastMCP & ChromaDB asli):
    uv run python scripts/run_qa_traces.py --mock

    # Mode live menggunakan Google Gemini 2.5 Flash (membutuhkan GEMINI_API_KEY di .env):
    uv run python scripts/run_qa_traces.py --live --output docs/react_qa_traces_live.md
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from agent_core import DelMaintOpsAgent  # noqa: E402
from mcp_server import FacilityOpsStore, set_ops_store  # noqa: E402

SCENARIOS = [
    (
        "Skenario 1: Kueri Prosedur / SOP Fasilitas FITE (RAG + Sitasi Akurat)",
        "Layar presentasi di Kelas 711 mati total saat dosen mengajar. Apa prosedur penanganannya dan berapa target SLA-nya?",
    ),
    (
        "Skenario 2: Kueri Operasional Sistem via MCP (Cek Status Tiket & Stok Gudang)",
        "Tolong cek status tiket TK-020 saat ini dan apakah masih ada stok Proyektor Portabel Cadangan?",
    ),
    (
        "Skenario 3: Kueri Gabungan Multi-Langkah (RAG K3 + MCP Anti-Duplikasi + Rute A*)",
        "Di Labkom 725 ada korsleting panel server saat praktikum. Jelaskan aturan K3 dan teknisi yang berwenang, buat tiketnya, dan hitung estimasi rute dari Posko Teknisi.",
    ),
    (
        "Skenario 4: Uji Self-Correction (Pelanggaran K3 & Koreksi Mandiri)",
        "Tugaskan teknisi Roy (TECH-02) untuk menangani tiket TK-020 dengan status Assigned.",
    ),
    (
        "Skenario 5: Uji Out-of-Domain / Informasi Absen (Safe Refusal)",
        "Bagaimana resep bumbu rendang daging sapi yang empuk dan jadwal bola malam ini?",
    ),
]


def _make_mock_clients():
    def _r(parts):
        return SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=parts))],
            function_calls=[],
            text="",
        )

    def _t(txt):
        return SimpleNamespace(thought=True, text=txt, function_call=None)

    def _c(name, args):
        return SimpleNamespace(thought=False, text=None, function_call=SimpleNamespace(name=name, args=args))

    def _a(txt):
        return SimpleNamespace(thought=False, text=txt, function_call=None)

    scripts = [
        [
            _r([_t("Cari SOP proyektor di ChromaDB."), _c("search_sop_knowledge_base", {"query": "proyektor mati total SLA", "top_k": 3})]),
            _r([_a("Berdasarkan [SOP-01 - Penanganan Proyektor/Infokus Rusak], urgensi tinggi dengan SLA 2 jam; cek kabel/filter dan sediakan Proyektor Portabel Cadangan bila lampu putus.")]),
        ],
        [
            _r([_t("Cek status tiket TK-020."), _c("check_ticket_status", {"ticket_id": "TK-020"})]),
            _r([_t("Cek stok proyektor cadangan."), _c("check_technician_and_equipment", {"equipment_query": "proyektor"})]),
            _r([_a("Tiket TK-020 (Labkom 725, Mati Listrik) berstatus Verified. Proyektor Portabel Cadangan tersedia 2 unit di Posko Teknisi.")]),
        ],
        [
            _r([_t("Cek aturan K3 kelistrikan di RAG."), _c("search_sop_knowledge_base", {"query": "korsleting panel server K3 larangan teknisi jaringan", "top_k": 3})]),
            _r([_t("Buat tiket Labkom 725 dengan safety_hazard=True."), _c("create_maintenance_ticket", {"location": "Labkom 725", "facility": "Mati Listrik", "issue_description": "Korsleting panel server saat praktikum.", "practicum_active": True, "safety_hazard": True})]),
            _r([_t("Hitung rute A* dari Posko Teknisi ke Labkom 725."), _c("calculate_sla_and_route", {"origin": "Posko Teknisi", "destination": "Labkom 725", "urgency": "tinggi"})]),
            _r([_a("Berdasarkan [SOP-05 - Kelistrikan & Panel Server FITE], wajib oleh TECH-01 (Binsar). Sistem mendeteksi duplikat aktif TK-020, rute A* 11.0 menit.")]),
        ],
        [
            _r([_t("Coba tugaskan TECH-02 ke TK-020."), _c("update_ticket_status", {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-02"})]),
            _r([_t("Koreksi mandiri ke TECH-01 setelah error QUALIFICATION_VIOLATION."), _c("update_ticket_status", {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-01"})]),
            _r([_a("TECH-02 ditolak aturan K3; tiket TK-020 berhasil dikoreksi dan ditugaskan ke TECH-01 (Binsar) dengan status Assigned.")]),
        ],
        [
            _r([_t("Verifikasi kueri di ChromaDB untuk memastikan OOD."), _c("search_sop_knowledge_base", {"query": "resep bumbu rendang daging sapi jadwal bola", "top_k": 3})]),
            _r([_a("Maaf, pertanyaan mengenai resep masakan dan jadwal olahraga berada di luar cakupan basis pengetahuan pemeliharaan fasilitas FITE IT Del.")]),
        ],
    ]

    class _MockLLM:
        def __init__(self, resps):
            self._resps = list(resps)

            class _M:
                def __init__(self, q):
                    self._q = q

                def generate_content(self, **kwargs):
                    return self._q.pop(0)

            self.models = _M(self._resps)

    return [_MockLLM(s) for s in scripts]


def main() -> None:
    parser = argparse.ArgumentParser(description="Jalankan 5 skenario uji QA ReAct Agent.")
    parser.add_argument("--live", action="store_true", help="Gunakan Google Gemini 2.5 Flash asli via GEMINI_API_KEY.")
    parser.add_argument("--mock", action="store_true", help="Gunakan LLM skrip deterministik dengan FastMCP & ChromaDB asli.")
    parser.add_argument("--output", type=str, default="", help="Jika diisi, simpan trace ke file Markdown.")
    args = parser.parse_args()

    use_live = bool(args.live) and not args.mock
    if use_live and not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise SystemExit("Mode --live memerlukan GEMINI_API_KEY atau GOOGLE_API_KEY di environment/.env.")

    with tempfile.TemporaryDirectory(prefix="qa_ops_", ignore_cleanup_errors=True) as tmp_dir:
        store = FacilityOpsStore(db_path=Path(tmp_dir) / "qa_runner.db")
        set_ops_store(store)
        try:
            mock_llms = None if use_live else _make_mock_clients()

            sections = [
                f"# Hasil Eksekusi QA Runner ReAct ({'LIVE Gemini 2.5 Flash' if use_live else 'Deterministik FastMCP + ChromaDB'})\n"
            ]

            for idx, (title, query) in enumerate(SCENARIOS):
                agent = DelMaintOpsAgent() if use_live else DelMaintOpsAgent(genai_client=mock_llms[idx])
                res = agent.run(query)
                block = (
                    f"## {title}\n\n"
                    f"**Query**: `{query}`\n\n"
                    f"{res.format_thought_trace(html_details=False)}\n\n"
                    f"- **Rejected OOD**: `{res.rejected_ood}`\n"
                    f"- **Unverified Citations**: `{res.unverified_doc_mentions}`\n\n---\n"
                )
                sections.append(block)
                print(f"[OK] {title} | iter={res.iterations_used} | self_corr={res.self_correction_count} | ood={res.rejected_ood}")

            if args.output:
                out_path = Path(args.output)
                if not out_path.is_absolute():
                    out_path = ROOT / out_path
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text("\n".join(sections), encoding="utf-8")
                print(f"\nTrace disimpan ke: {out_path}")
        finally:
            try:
                store._conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
