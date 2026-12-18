"""
Runtime bersama lintas-sesi untuk Dashboard Web Del-MaintOps Copilot:
- Warm-up latar untuk `SOPVectorStore` + model embedding Sentence-Transformers
- Pemeriksaan kesehatan subsistem (Gemini API, ChromaDB, FastMCP, SQLite ops DB)
- Pengelolaan mode LIVE vs MOCK dan penyediaan instance `DelMaintOpsAgent` yang aman
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv

from agent_core import DEFAULT_MODEL, DelMaintOpsAgent
from knowledge.retrieval_config import COLLECTION_NAME, EMBEDDING_MODEL_NAME, PERSIST_DIR
from mcp_server import get_ops_store, mcp as default_mcp_server
from ui.mock_client import MockGenAIClient

logger = logging.getLogger(__name__)
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _hf_model_cached_locally(model_name: str) -> bool:
    """Mengecek apakah model HuggingFace sudah tersedia di cache lokal."""
    hub_dir = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    slug = "models--" + model_name.replace("/", "--")
    return (hub_dir / slug).exists()


class AppRuntime:
    """State runtime bersama yang aman diakses paralel oleh beberapa sesi Gradio."""

    def __init__(
        self,
        *,
        mock_mode: bool = False,
        model_name: Optional[str] = None,
        vector_store: Optional[Any] = None,
        genai_client: Optional[Any] = None,
        auto_warmup: bool = True,
        admin_mode: Optional[bool] = None,
    ) -> None:
        load_dotenv(_REPO_ROOT / ".env", override=False)
        self.mock_mode = bool(mock_mode)
        self.admin_mode = (
            bool(admin_mode)
            if admin_mode is not None
            else os.getenv("MAINTOPS_ADMIN", "").strip().lower() in {"1", "true", "yes"}
        )
        self.model_name = (
            model_name
            or os.getenv("GEMINI_MODEL", "").strip()
            or DEFAULT_MODEL
        )
        self._lock = threading.RLock()
        self._vector_store: Optional[Any] = vector_store
        self._genai_client: Optional[Any] = genai_client
        self._warmup_thread: Optional[threading.Thread] = None

        self.warmup_state: str = "ready" if vector_store is not None else "pending"
        self.warmup_message: str = (
            "Basis SOP siap" if vector_store is not None else "Menyiapkan model embedding..."
        )
        self.chunk_count: Optional[int] = None
        self.mcp_tool_count: int = self._count_mcp_tools()
        self.warmup_duration_ms: Optional[float] = None

        if self.mock_mode and self._genai_client is None:
            self._genai_client = MockGenAIClient()

        if auto_warmup and self._vector_store is None:
            self.start_background_warmup()

    @staticmethod
    def _count_mcp_tools() -> int:
        try:
            tm = getattr(default_mcp_server, "_tool_manager", None)
            if tm is not None and hasattr(tm, "_tools"):
                return len(tm._tools)
        except Exception:  # noqa: BLE001
            pass
        return 6

    def has_api_key(self) -> bool:
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))

    def start_background_warmup(self) -> None:
        """Memuat SOPVectorStore dan model embedding di thread latar tanpa memblokir startup UI."""
        with self._lock:
            if self._warmup_thread is not None and self._warmup_thread.is_alive():
                return
            if self.warmup_state == "ready" and self._vector_store is not None:
                return
            self.warmup_state = "warming"
            self.warmup_message = "Menyiapkan basis SOP & embedding..."
            t = threading.Thread(
                target=self._warmup_worker,
                name="maintops-warmup",
                daemon=True,
            )
            self._warmup_thread = t
            t.start()

    def _warmup_worker(self) -> None:
        t0 = time.perf_counter()
        try:
            if _hf_model_cached_locally(EMBEDDING_MODEL_NAME):
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
                os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

            from knowledge.vector_store import SOPVectorStore

            store = SOPVectorStore(
                persist_dir=PERSIST_DIR,
                collection_name=COLLECTION_NAME,
                model_name=EMBEDDING_MODEL_NAME,
            )
            count = int(store._collection.count())
            # Preload model embedding di background agar TTFT kueri pertama cepat
            if count > 0:
                store._get_model()

            with self._lock:
                self._vector_store = store
                self.chunk_count = count
                self.warmup_duration_ms = (time.perf_counter() - t0) * 1000
                if count == 0:
                    self.warmup_state = "empty_index"
                    self.warmup_message = (
                        "Indeks ChromaDB kosong (0 chunk) — jalankan: "
                        "uv run python scripts/build_index.py --reset"
                    )
                else:
                    self.warmup_state = "ready"
                    self.warmup_message = f"Basis SOP siap ({count} chunk)"
            logger.info(
                "Warm-up selesai dalam %.1f ms (state=%s, chunks=%s).",
                self.warmup_duration_ms,
                self.warmup_state,
                count,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Warm-up gagal: %s", exc)
            with self._lock:
                self.warmup_state = "error"
                self.warmup_message = f"Gagal memuat ChromaDB: {exc}"

    def build_index_now(self) -> str:
        """Membangun ulang indeks ChromaDB dari korpus `data/corpus` (opsional dari UI)."""
        try:
            from knowledge.chunker import load_and_chunk_corpus
            from knowledge.vector_store import SOPVectorStore

            chunks = load_and_chunk_corpus(_REPO_ROOT / "data" / "corpus")
            store = self._vector_store or SOPVectorStore()
            n = store.index_chunks(chunks, reset=True)
            with self._lock:
                self._vector_store = store
                self.chunk_count = int(n)
                self.warmup_state = "ready" if n > 0 else "empty_index"
                self.warmup_message = f"Basis SOP siap ({n} chunk)"
            return self.warmup_message
        except Exception as exc:  # noqa: BLE001
            logger.exception("Gagal membangun indeks SOP: %s", exc)
            return f"Gagal membangun indeks: {exc}"

    def get_vector_store(self, wait_timeout: float = 0.0) -> Optional[Any]:
        thread: Optional[threading.Thread]
        with self._lock:
            if self._vector_store is not None:
                return self._vector_store
            thread = self._warmup_thread
        if wait_timeout > 0 and thread is not None and thread.is_alive():
            thread.join(timeout=wait_timeout)
        with self._lock:
            return self._vector_store

    def get_agent(self, wait_warmup_s: float = 30.0) -> DelMaintOpsAgent:
        """Mengembalikan instance `DelMaintOpsAgent` yang berbagi vector store & klien LLM."""
        store = self.get_vector_store(wait_timeout=wait_warmup_s)
        with self._lock:
            client = self._genai_client
            if not self.mock_mode and client is None and self.has_api_key():
                from google import genai

                key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
                client = genai.Client(api_key=key)
                self._genai_client = client

        return DelMaintOpsAgent(
            model=self.model_name,
            genai_client=client,
            vector_store=store,
            mcp_target=default_mcp_server,
        )

    def check_health(self) -> Dict[str, Any]:
        """Memeriksa status kesehatan Gemini, ChromaDB, FastMCP, dan SQLite secara aman."""
        if self.mock_mode:
            api_ok = True
            api_label = "Mode MOCK aktif (simulasi)"
        elif self.has_api_key():
            api_ok = True
            api_label = f"API Key siap ({self.model_name})"
        else:
            api_ok = False
            api_label = "GEMINI_API_KEY belum diset"

        with self._lock:
            w_state = self.warmup_state
            w_msg = self.warmup_message
            store = self._vector_store
            if store is not None and self.chunk_count is None:
                try:
                    self.chunk_count = int(store._collection.count())
                except Exception:  # noqa: BLE001
                    self.chunk_count = None
            c_count = self.chunk_count

        if w_state == "ready":
            chroma_ok = True
            chroma_label = f"Siap ({c_count if c_count is not None else '?'} chunk)"
        elif w_state in ("pending", "warming"):
            chroma_ok = False
            chroma_label = "Menyiapkan..."
        elif w_state == "empty_index":
            chroma_ok = False
            chroma_label = "Indeks kosong (0 chunk)"
        else:
            chroma_ok = False
            chroma_label = w_msg[:48]

        try:
            ops_store = get_ops_store()
            ticket_count = len(ops_store.all_ticket_ids())
            db_ok = True
            db_label = f"Aktif ({ticket_count} tiket)"
        except Exception as exc:  # noqa: BLE001
            db_ok = False
            db_label = f"Galat DB: {exc}"

        mcp_count = self._count_mcp_tools()
        self.mcp_tool_count = mcp_count
        mcp_ok = mcp_count > 0
        mcp_label = f"{mcp_count} alat terdaftar"

        return {
            "mode": "MOCK" if self.mock_mode else "LIVE",
            "model_name": self.model_name,
            "admin_mode": self.admin_mode,
            "warmup_state": w_state,
            "warmup_message": w_msg,
            "chunk_count": c_count,
            "api_ok": api_ok,
            "api_label": api_label,
            "chroma_ok": chroma_ok,
            "chroma_label": chroma_label,
            "mcp_ok": mcp_ok,
            "mcp_label": mcp_label,
            "db_ok": db_ok,
            "db_label": db_label,
        }
