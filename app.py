"""
Del-MaintOps Copilot — Entry Point Dashboard Web Gradio (Milestone 5)
--------------------------------------------------------------------
Menjalankan aplikasi web interaktif Gradio yang mengemas pipeline M1–M4:
- Agen ReAct Gemini (streaming token, retry/backoff, konfirmasi tulis HITL)
- Basis Pengetahuan SOP ChromaDB + OOD two-layer guard + sitasi terverifikasi
- Server alat operasional FastMCP (6 tool + SQLite + A*/UCS + CSP/GA)

Contoh peluncuran:
    python app.py
    uv run python app.py
    uv run python app.py --mock --port 7860
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from knowledge.retrieval_config import EMBEDDING_MODEL_NAME  # noqa: E402

_hub_dir = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
if (_hub_dir / ("models--" + EMBEDDING_MODEL_NAME.replace("/", "--"))).exists():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from ui.layout import build_demo  # noqa: E402
from ui.runtime import AppRuntime  # noqa: E402
from ui.theme import CUSTOM_CSS, CUSTOM_JS, create_del_theme  # noqa: E402


def configure_logging() -> Path:
    """Mengatur logging terstruktur ke `logs/app.log` dan konsol."""
    logs_dir = ROOT_DIR / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / "app.log"

    root_logger = logging.getLogger()
    if not any(
        isinstance(h, RotatingFileHandler) and Path(h.baseFilename) == log_path
        for h in root_logger.handlers
    ):
        file_handler = RotatingFileHandler(
            log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        root_logger.addHandler(file_handler)

    if root_logger.level == logging.NOTSET:
        root_logger.setLevel(logging.INFO)
    return log_path


def create_app(
    *,
    mock_mode: bool = False,
    auto_warmup: bool = True,
    admin_mode: Optional[bool] = None,
):
    """Membuat runtime dan objek `gr.Blocks` siap dijalankan atau diuji."""
    configure_logging()
    is_admin = (
        bool(admin_mode)
        if admin_mode is not None
        else os.getenv("MAINTOPS_ADMIN", "").strip().lower() in {"1", "true", "yes"}
    )
    runtime = AppRuntime(mock_mode=mock_mode, auto_warmup=auto_warmup, admin_mode=is_admin)
    demo = build_demo(runtime)
    return demo, runtime


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Dashboard Web Gradio Del-MaintOps Copilot (FITE IT Del)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("GRADIO_SERVER_PORT", "7860")),
        help="Port HTTP server Gradio (default: 7860).",
    )
    parser.add_argument(
        "--host",
        type=str,
        default=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"),
        help="Alamat host binding server Gradio (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--share",
        action="store_true",
        help="Aktifkan tautan publik Gradio share.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Jalankan dengan klien Gemini simulasi (tanpa API key/kuota).",
    )
    parser.add_argument(
        "--no-warmup",
        action="store_true",
        help="Lewati warm-up latar saat start.",
    )
    parser.add_argument(
        "--admin",
        action="store_true",
        help="Tampilkan kontrol admin (Bangun Indeks SOP & Reset Data Tiket).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    if args.mock:
        from mcp_server import FacilityOpsStore, set_ops_store

        set_ops_store(FacilityOpsStore(":memory:"))
    admin_flag = bool(args.admin) or os.getenv("MAINTOPS_ADMIN", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    demo, runtime = create_app(
        mock_mode=args.mock,
        auto_warmup=not args.no_warmup,
        admin_mode=admin_flag,
    )
    logging.getLogger(__name__).info(
        "Meluncurkan Del-MaintOps Copilot UI (mode=%s, host=%s, port=%d, share=%s)",
        "MOCK" if runtime.mock_mode else "LIVE",
        args.host,
        args.port,
        args.share,
    )
    demo.launch(
        server_name=args.host,
        server_port=args.port,
        share=args.share,
        theme=create_del_theme(),
        css=CUSTOM_CSS,
        js=CUSTOM_JS,
        show_error=False,
    )


if __name__ == "__main__":
    main()
