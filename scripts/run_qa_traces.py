"""
Skrip QA Runner ReAct Agent (Milestone 4 — Geralda Natali Gultom)
----------------------------------------------------------------
Menjalankan 5 skenario uji resmi (RAG, MCP, Multi-Langkah, Self-Correction,
dan OOD Safe Refusal) serta mengekspor rekaman jejak penalaran
(Thought -> Action -> Observation) ke Markdown.

Penggunaan:
    # Mode simulasi deterministik (tanpa API Key, menguji FastMCP & ChromaDB asli):
    uv run python scripts/run_qa_traces.py --mock

    # Mode live menggunakan model GEMINI_MODEL (default gemini-3.5-flash-lite):
    uv run python scripts/run_qa_traces.py --live --output docs/react_qa_traces_live.md
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dotenv import load_dotenv

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env", override=False)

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

OOD_INTENT_CHECKS = [
    ("OOD Q14: Harga tiket pesawat", "harga tiket pesawat Jakarta ke Medan"),
    ("OOD Q16: Batas pengisian KRS", "kapan batas pengisian KRS"),
]
LIVE_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
MAX_RETRY_ATTEMPTS = 5
RETRY_BASE_SECONDS = 1.0
RETRY_MAX_SECONDS = 16.0


def _is_retryable_api_error(exc: Exception) -> bool:
    """Retry only transient transport errors and HTTP rate/server failures."""
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True
    for attr in ("status_code", "code"):
        status = getattr(exc, attr, None)
        try:
            status = int(status)
        except (TypeError, ValueError):
            continue
        if status in {408, 425, 429} or status >= 500:
            return True
    response = getattr(exc, "response", None)
    try:
        status = int(getattr(response, "status_code", 0))
    except (TypeError, ValueError):
        status = 0
    return status in {408, 425, 429} or status >= 500


class _RetryingGeminiClient:
    """Narrow adapter around google-genai with bounded exponential backoff."""

    def __init__(self, client: Any) -> None:
        self._client = client
        self.models = SimpleNamespace(generate_content=self.generate_content)

    def generate_content(self, *args: Any, **kwargs: Any) -> Any:
        for attempt in range(1, MAX_RETRY_ATTEMPTS + 1):
            try:
                return self._client.models.generate_content(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                if not _is_retryable_api_error(exc) or attempt >= MAX_RETRY_ATTEMPTS:
                    if _is_retryable_api_error(exc):
                        raise RuntimeError(
                            f"Gemini gagal setelah {MAX_RETRY_ATTEMPTS} percobaan "
                            f"({type(exc).__name__}); periksa koneksi atau coba lagi nanti."
                        ) from exc
                    raise
                delay = min(RETRY_BASE_SECONDS * (2 ** (attempt - 1)), RETRY_MAX_SECONDS)
                delay += random.uniform(0.0, min(0.25 * delay, 2.0))
                status = getattr(exc, "status_code", None) or getattr(exc, "code", "network")
                logging.warning(
                    "Gemini transient error (%s, %s); retry %d/%d dalam %.1f detik.",
                    type(exc).__name__, status, attempt, MAX_RETRY_ATTEMPTS - 1, delay,
                )
                time.sleep(delay)


def _render_scenario(title: str, query: str, result: Any) -> str:
    """Render every ReAct step with explicit machine-readable evaluation fields."""
    lines = [
        f"## {title}",
        "",
        f"**Query**: `{query}`",
        "",
        f"- **Terminated reason**: `{result.terminated_reason}`",
        f"- **Iterations used**: `{result.iterations_used}`",
        f"- **Rejected OOD**: `{result.rejected_ood}`",
        f"- **Self-correction count**: `{result.self_correction_count}`",
        f"- **Total latency_ms**: `{result.total_latency_ms:.2f}`",
        "",
    ]
    if not result.steps:
        lines.append("_Tidak ada iterasi model/tool; guard OOD deterministik menolak kueri sebelum pemanggilan model._")
        lines.append("")
    for step in result.steps:
        lines.extend([
            f"### Iterasi {step.iteration}",
            "",
            f"- **Thought**: {step.thought or '(kosong)'}",
            f"- **Action**: `{step.action_name or 'none'}`",
            f"- **Action args**: `{json.dumps(step.action_args or {}, ensure_ascii=False, sort_keys=True)}`",
            f"- **Observation**: `{json.dumps(step.observation, ensure_ascii=False, sort_keys=True) if step.observation is not None else 'none'}`",
            f"- **latency_ms**: `{step.latency_ms:.2f}`",
            f"- **is_self_correction**: `{step.is_self_correction}`",
            f"- **is_error**: `{step.is_error}`",
            "",
        ])
    cited = [
        f"[{item['doc_id']} - {item.get('title', '')}]"
        for item in result.citations
        if item.get("cited_in_answer")
    ]
    lines.extend([
        f"**Verified citations**: {', '.join(cited) if cited else '(none)' }",
        f"**Unverified document mentions**: `{result.unverified_doc_mentions}`",
        "",
        f"**Final answer**: {result.final_answer}",
        "",
        "---",
        "",
    ])
    return "\n".join(lines)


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
    parser.add_argument(
        "--live",
        action="store_true",
        help="Gunakan Google GenAI via GEMINI_API_KEY dan model GEMINI_MODEL (default gemini-3.5-flash-lite).",
    )
    parser.add_argument("--mock", action="store_true", help="Gunakan LLM skrip deterministik dengan FastMCP & ChromaDB asli.")
    parser.add_argument("--output", type=str, default="", help="Jika diisi, simpan trace ke file Markdown.")
    args = parser.parse_args()

    if args.live and args.mock:
        raise SystemExit("Pilih salah satu mode: --live atau --mock, jangan keduanya.")
    use_live = bool(args.live)
    api_key = os.getenv("GEMINI_API_KEY", "").strip() if use_live else ""
    if use_live and not api_key:
        raise SystemExit(
            "GEMINI_API_KEY tidak ditemukan. Tambahkan GEMINI_API_KEY=... ke file .env "
            "di root repositori atau set environment variable sebelum menjalankan --live."
        )

    live_client = None
    if use_live:
        from google import genai

        live_client = _RetryingGeminiClient(genai.Client(api_key=api_key))

    with tempfile.TemporaryDirectory(prefix="qa_ops_", ignore_cleanup_errors=True) as tmp_dir:
        store = FacilityOpsStore(db_path=Path(tmp_dir) / "qa_runner.db")
        set_ops_store(store)
        try:
            mock_llms = None if use_live else _make_mock_clients()

            mode_label = f"LIVE {LIVE_MODEL}" if use_live else "Deterministik FastMCP + ChromaDB"
            sections = [
                f"# Hasil Eksekusi QA Runner ReAct ({mode_label})\n",
                f"- Model: `{LIVE_MODEL if use_live else 'mock deterministic'}`",
                f"- Timestamp: `{time.strftime('%Y-%m-%d %H:%M:%S %z')}`",
                f"- Live retry policy: `{MAX_RETRY_ATTEMPTS} attempts, exponential backoff, retry on network/408/425/429/5xx`" if use_live else "- Live retry policy: not used",
                "",
            ]

            for idx, (title, query) in enumerate(SCENARIOS):
                agent = (
                    DelMaintOpsAgent(model=LIVE_MODEL, genai_client=live_client)
                    if use_live
                    else DelMaintOpsAgent(genai_client=mock_llms[idx])
                )
                res = agent.run(query)
                sections.append(_render_scenario(title, query, res))
                print(f"[OK] {title} | iter={res.iterations_used} | self_corr={res.self_correction_count} | ood={res.rejected_ood}")

            sections.append("# Pemeriksaan intent OOD Q14/Q16\n")
            for title, query in OOD_INTENT_CHECKS:
                # Both queries are rejected by the deterministic pre-LLM guard.
                result = DelMaintOpsAgent().run(query)
                sections.append(_render_scenario(title, query, result))
                print(f"[OOD CHECK] {title} | rejected={result.rejected_ood} | unverified={result.unverified_doc_mentions}")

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
