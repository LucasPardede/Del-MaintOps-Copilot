"""
Del-MaintOps Copilot - Modul Agen ReAct Ter-Grounding (LLM + RAG + MCP)
-----------------------------------------------------------------------
Mengimplementasikan orkestrasi agen cerdas berbasis siklus ReAct
(Thought -> Action -> Observation) dengan:
1. Model Bahasa Besar: Google Gemini 2.5 Flash via SDK resmi ``google-genai``.
2. Interoperabilitas MCP: Terhubung ke FastMCP server (``mcp_server.py``)
   melalui transport standar ``stdio_client`` + ``ClientSession`` (atau adapter
   in-process untuk pengujian terisolasi).
3. Anti-Infinite Loop & Self-Correction:
   - Batas langkah maksimum per giliran (``max_steps``).
   - Deteksi pemanggilan alat duplikat identik (canonical signature guard).
   - Anggaran pemanggilan per alat & batas galat beruntun.
   - Umpan balik galat terstruktur (Pydantic/K3/DB) agar LLM melakukan koreksi diri.
4. Grounded Generation & Mitigasi Halusinasi:
   - Penegakan penolakan aman (Safe Refusal) ketika kueri di luar domain (OOD).
   - Verifikasi sitasi pasca-generasi agar setiap rujukan [SOP-XX]/[KB-XX]
     100% berasal dari observasi RAG aktual.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai._mcp_utils import mcp_to_gemini_tools
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

_SRC_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _SRC_DIR.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

logger = logging.getLogger("del_maintops.agent_core")

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_MCP_SCRIPT = _REPO_ROOT / "mcp_server.py"

_CITATION_PATTERN = re.compile(r"\[(SOP-\d{2}|KB-\d{2})\]")

REACT_SYSTEM_INSTRUCTION = """Anda adalah **Del-MaintOps Copilot**, asisten agen AI resmi untuk sistem rekomendasi dan pendukung keputusan pemeliharaan fasilitas Gedung FITE Institut Teknologi Del.

Anda bekerja dalam siklus penalaran **ReAct (Thought -> Action -> Observation)** menggunakan alat MCP yang tersedia.

### ATURAN PENALARAN & PEMILIHAN ALAT (EFISIENSI)
1. **Jangan memanggil alat yang tidak perlu**:
   - Untuk sapaan sederhana atau pertanyaan meta tentang kemampuan Anda, jawab langsung secara ringkas tanpa memanggil alat.
2. **Kapan memanggil `search_sop_knowledge` (RAG ChromaDB)**:
   - Wajib dipanggil untuk pertanyaan tentang prosedur perbaikan (SOP-01..SOP-08), kebijakan SLA & eskalasi (KB-09), keselamatan kerja K3 kelistrikan (KB-10), panduan pelaporan & daftar ruang valid (KB-11), aturan praktikum/ujian (KB-12), prosedur perangkat cadangan & gudang IT (KB-13), kualifikasi teknisi (KB-14), serta siklus status tiket & duplikasi (KB-15).
   - Juga panggil ketika Anda ragu apakah topik pengguna masuk cakupan fasilitas FITE atau berada di luar domain (OOD).
3. **Kapan memanggil alat operasional MCP (SQLite & Solver)**:
   - `get_ticket_status`: cek status tiket tertentu (`TK-XXX`) atau daftar tiket aktif/filter ruang/urgensi.
   - `check_spare_part_inventory`: cek stok perangkat cadangan atau suku cadang di Gudang IT/Sarpras FITE.
   - `create_maintenance_ticket`: mencatat laporan kerusakan baru (otomatis cek ruang valid, duplikasi, & klasifikasi SLA).
   - `assign_technician_to_ticket`: menugaskan teknisi (`TECH-01` Binsar, `TECH-02` Roy, `TECH-03` Togu) dengan verifikasi ketat aturan K3 kelistrikan.
   - `update_ticket_status`: memperbarui status tiket (`Reported` -> `Verified` -> `Assigned` -> `In Progress` -> `Resolved`).
   - `calculate_optimal_route`: menghitung jalur dan waktu tempuh berjalan kaki teknisi di gedung FITE (A* / UCS).
   - `optimize_technician_schedule`: menjalankan penjadwalan optimal multi-teknisi berbasis CSP (AC-3) atau GA.
4. **Skenario Multi-Langkah**:
   - Gabungkan beberapa alat secara berurutan bila diperlukan (mis. cek stok gudang IT + cek SOP KB-13 + cek status tiket + hitung rute atau tugaskan teknisi).

### ATURAN KOREKSI DIRI (SELF-CORRECTION)
- Jika sebuah pemanggilan alat mengembalikan `"ok": false` (mis. `VALIDATION_ERROR`, `TICKET_NOT_FOUND`, `QUALIFICATION_VIOLATION`, `DUPLICATE_ACTIVE_TICKET`), **baca `message`, `hint`, dan `valid_values`** pada Observation.
- Perbaiki argumen Anda atau panggil alat bantu (mis. `get_ticket_status` tanpa argumen) lalu coba lagi secara cerdas. Jangan mengulangi pemanggilan alat dengan argumen yang persis sama.

### ATURAN GROUNDING, SITASI & PENOLAKAN AMAN (ANTI-HALUSINASI)
1. **100% Berbasis Fakta Observasi**: Dilarang keras mengarang ID tiket, jumlah stok, nama teknisi, rute, angka waktu tempuh, aturan SOP, atau isi kebijakan di luar hasil alat yang Anda observasi.
2. **Sitasi Presisi Wajib**: Setiap klaim yang berasal dari `search_sop_knowledge` WAJIB menyertakan tag sitasi persis seperti `[SOP-05]` atau `[KB-10]` (hanya gunakan kode dokumen yang benar-benar muncul pada hasil observasi).
3. **Penolakan Aman (Safe Refusal)**:
   - Jika `search_sop_knowledge` mengembalikan `"in_domain": false` (di luar cakupan FITE), atau pertanyaan memang di luar domain pemeliharaan fasilitas FITE IT Del (mis. kuliner, olahraga, beasiswa, KRS, politik, cuaca), TOLAK dengan sopan dan tegas. Jelaskan batasan cakupan Anda tanpa mengarang jawaban.
4. Gunakan Bahasa Indonesia yang jelas, profesional, ringkas, dan terstruktur."""


class MissingAPIKeyError(RuntimeError):
    """Dilempar ketika GEMINI_API_KEY / GOOGLE_API_KEY belum dikonfigurasi."""


# ---------------------------------------------------------------------------
# Struktur Data Jejak ReAct & Hasil Giliran
# ---------------------------------------------------------------------------
@dataclass
class ReActStep:
    """Satu langkah siklus Thought -> Action -> Observation."""

    step_number: int
    thought: str
    action_name: Optional[str] = None
    action_args: Optional[Dict[str, Any]] = None
    observation: Optional[Dict[str, Any]] = None
    is_error: bool = False
    is_self_correction: bool = False
    blocked_by_loop_guard: bool = False
    latency_ms: float = 0.0


@dataclass
class AgentTurnResult:
    """Hasil lengkap satu giliran percakapan agen ReAct."""

    user_query: str
    final_answer: str
    steps: List[ReActStep] = field(default_factory=list)
    citations: List[Dict[str, Any]] = field(default_factory=list)
    tools_used: List[str] = field(default_factory=list)
    tool_calls_count: int = 0
    self_corrections_count: int = 0
    loop_guards_triggered: int = 0
    refused_ood: bool = False
    terminated_reason: str = "completed"
    total_latency_ms: float = 0.0
    warnings: List[str] = field(default_factory=list)

    def format_thought_trace(self, *, max_obs_chars: int = 380) -> str:
        """Memformat rekaman jejak penalaran Thought-Action-Observation secara rapi."""
        lines: List[str] = [
            f"=== JEJAK PENALARAN REACT (Query: {self.user_query}) ===",
            (
                f"Status: {self.terminated_reason} | Langkah: {len(self.steps)} | "
                f"Alat Dipanggil: {self.tool_calls_count} | Self-Correction: {self.self_corrections_count} | "
                f"Loop Guard: {self.loop_guards_triggered} | Total Waktu: {self.total_latency_ms:.1f} ms"
            ),
            "-" * 72,
        ]
        for step in self.steps:
            lines.append(f"[Step {step.step_number}]")
            lines.append(f"  Thought     : {step.thought.strip() or '(Penalaran internal model)'}")
            if step.action_name:
                args_str = json.dumps(step.action_args or {}, ensure_ascii=False)
                tag = " [SELF-CORRECTION]" if step.is_self_correction else ""
                if step.blocked_by_loop_guard:
                    tag += " [LOOP-GUARD-BLOCKED]"
                lines.append(f"  Action{tag}: {step.action_name}({args_str})")
                obs_str = json.dumps(step.observation or {}, ensure_ascii=False)
                if len(obs_str) > max_obs_chars:
                    obs_str = obs_str[:max_obs_chars].rstrip() + " ...}"
                status_lbl = "ERROR" if step.is_error else "OK"
                lines.append(f"  Observation [{status_lbl}, {step.latency_ms:.1f} ms]: {obs_str}")
        lines.append("-" * 72)
        if self.citations:
            cites = ", ".join(f"[{c['doc_id']}] {c.get('title', '')}" for c in self.citations)
            lines.append(f"  Sitasi Terverifikasi: {cites}")
        if self.warnings:
            lines.append(f"  Peringatan Grounding: {'; '.join(self.warnings)}")
        lines.append(f"  Final Answer:\n{self.final_answer}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Abstraksi Backend MCP (Stdio MCP Client & In-Process FastMCP)
# ---------------------------------------------------------------------------
class MCPBackend(Protocol):
    """Kontrak abstrak koneksi alat MCP untuk agen ReAct."""

    async def list_gemini_tools(self) -> List[types.Tool]:
        ...

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        ...


def _parse_mcp_call_result(result: Any) -> Tuple[Dict[str, Any], bool]:
    """Mengubah hasil CallToolResult MCP menjadi (dict_payload, is_error)."""
    is_error = bool(getattr(result, "isError", False))

    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        payload = dict(structured)
        if payload.get("ok") is False:
            is_error = True
        return payload, is_error

    texts: List[str] = []
    for item in getattr(result, "content", []) or []:
        txt = getattr(item, "text", None)
        if txt is not None:
            texts.append(txt)
    raw_text = "\n".join(texts).strip()

    if raw_text:
        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict):
                if parsed.get("ok") is False:
                    is_error = True
                return parsed, is_error
            return {"ok": not is_error, "result": parsed}, is_error
        except json.JSONDecodeError:
            return {
                "ok": False if is_error else True,
                "error_code": "MCP_TOOL_ERROR" if is_error else None,
                "message": raw_text,
            }, is_error

    return {"ok": not is_error, "message": "Empty tool response."}, is_error


def _merge_gemini_tools(mcp_tools: Sequence[Any]) -> List[types.Tool]:
    """Mengonversi daftar MCP Tool menjadi satu types.Tool berisi semua FunctionDeclaration."""
    converted = mcp_to_gemini_tools(list(mcp_tools))
    declarations = []
    for tool_obj in converted:
        if tool_obj.function_declarations:
            declarations.extend(tool_obj.function_declarations)
    if not declarations:
        return []
    return [types.Tool(function_declarations=declarations)]


class StdioMCPBackend:
    """Klien MCP riil yang berkomunikasi dengan mcp_server.py via stdio JSON-RPC."""

    def __init__(
        self,
        server_script: str | Path = DEFAULT_MCP_SCRIPT,
        *,
        python_executable: str = sys.executable,
        env_overrides: Optional[Dict[str, str]] = None,
        tool_timeout_s: float = 60.0,
    ) -> None:
        self.server_script = Path(server_script)
        self.python_executable = python_executable
        self.env_overrides = env_overrides or {}
        self.tool_timeout_s = tool_timeout_s
        self._exit_stack: Optional[AsyncExitStack] = None
        self._session: Optional[ClientSession] = None
        self._cached_tools: Optional[List[types.Tool]] = None

    async def __aenter__(self) -> StdioMCPBackend:
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def connect(self) -> None:
        if self._session is not None:
            return
        if not self.server_script.exists():
            raise FileNotFoundError(f"Skrip server MCP tidak ditemukan: {self.server_script}")

        env = dict(os.environ)
        env.update(self.env_overrides)
        params = StdioServerParameters(
            command=self.python_executable,
            args=[str(self.server_script)],
            env=env,
        )
        stack = AsyncExitStack()
        try:
            read_stream, write_stream = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
            await session.initialize()
        except Exception:
            await stack.aclose()
            raise
        self._exit_stack = stack
        self._session = session
        self._cached_tools = None

    async def close(self) -> None:
        self._session = None
        self._cached_tools = None
        if self._exit_stack is not None:
            await self._exit_stack.aclose()
            self._exit_stack = None

    async def list_gemini_tools(self) -> List[types.Tool]:
        if self._session is None:
            await self.connect()
        assert self._session is not None
        if self._cached_tools is None:
            resp = await self._session.list_tools()
            self._cached_tools = _merge_gemini_tools(resp.tools)
        return self._cached_tools

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        if self._session is None:
            await self.connect()
        assert self._session is not None
        try:
            res = await asyncio.wait_for(
                self._session.call_tool(name, arguments),
                timeout=self.tool_timeout_s,
            )
            return _parse_mcp_call_result(res)
        except asyncio.TimeoutError:
            return {
                "ok": False,
                "error_code": "MCP_TOOL_TIMEOUT",
                "message": f"Eksekusi alat '{name}' melebihi batas waktu {self.tool_timeout_s:.0f} detik.",
                "hint": "Coba sederhanakan parameter atau lanjutkan dengan informasi yang tersedia.",
            }, True
        except Exception as exc:
            return {
                "ok": False,
                "error_code": "MCP_CALL_EXCEPTION",
                "message": f"Gagal memanggil alat MCP '{name}': {exc}",
                "hint": "Periksa nama alat dan format argumen JSON.",
            }, True


class InProcessFastMCPBackend:
    """Adapter in-process terhadap instance FastMCP (ideal untuk unit test cepat & deterministik)."""

    def __init__(self, fastmcp_server: Any) -> None:
        self._server = fastmcp_server
        self._cached_tools: Optional[List[types.Tool]] = None

    async def list_gemini_tools(self) -> List[types.Tool]:
        if self._cached_tools is None:
            mcp_tools = await self._server.list_tools()
            self._cached_tools = _merge_gemini_tools(mcp_tools)
        return self._cached_tools

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        try:
            raw = await self._server.call_tool(name, arguments)
            # FastMCP.call_tool dapat mengembalikan (content_list, structured_dict) atau list[Content]
            if isinstance(raw, tuple) and len(raw) == 2 and isinstance(raw[1], dict):
                payload = dict(raw[1])
                if "result" in payload and len(payload) == 1 and isinstance(payload["result"], dict):
                    payload = payload["result"]
                is_err = payload.get("ok") is False
                return payload, is_err
            if isinstance(raw, list):
                texts = [getattr(c, "text", "") for c in raw if getattr(c, "text", None)]
                if texts:
                    try:
                        parsed = json.loads("\n".join(texts))
                        if isinstance(parsed, dict):
                            return parsed, parsed.get("ok") is False
                    except json.JSONDecodeError:
                        return {"ok": True, "text": "\n".join(texts)}, False
            if isinstance(raw, dict):
                return raw, raw.get("ok") is False
            return {"ok": True, "result": str(raw)}, False
        except Exception as exc:
            return {
                "ok": False,
                "error_code": "MCP_VALIDATION_OR_EXECUTION_ERROR",
                "message": str(exc),
                "hint": "Periksa kembali nama parameter, tipe data JSON, dan nilai valid sesuai skema alat.",
            }, True


# ---------------------------------------------------------------------------
# Wrapper Pemanggil Gemini API (Mendukung Dependency Injection Mock untuk Test)
# ---------------------------------------------------------------------------
class GeminiLLMClient(Protocol):
    """Protokol klien LLM agar mudah diuji dengan mock deterministik."""

    def generate(
        self,
        *,
        model: str,
        contents: List[types.Content],
        config: types.GenerateContentConfig,
    ) -> Any:
        ...


class GoogleGenAILLMClient:
    """Klien resmi Google Gemini API menggunakan SDK google-genai."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        load_dotenv()
        resolved_key = (
            api_key
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        )
        if not resolved_key:
            raise MissingAPIKeyError(
                "GEMINI_API_KEY belum ditemukan. Atur variabel lingkungan GEMINI_API_KEY "
                "atau buat file .env di root proyek sebelum menjalankan agen Gemini 2.5 Flash."
            )
        self._client = genai.Client(api_key=resolved_key)

    def generate(
        self,
        *,
        model: str,
        contents: List[types.Content],
        config: types.GenerateContentConfig,
    ) -> types.GenerateContentResponse:
        return self._client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )


# ---------------------------------------------------------------------------
# ReAct Agent Core
# ---------------------------------------------------------------------------
def _canonical_signature(tool_name: str, args: Dict[str, Any]) -> str:
    return f"{tool_name}::{json.dumps(args or {}, sort_keys=True, ensure_ascii=False)}"


def _run_coro_sync(coro):
    """Menjalankan coroutine secara sinkron dengan aman walau ada event loop aktif."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class DelMaintOpsReActAgent:
    """Orkestrator ReAct Agent (Thought-Action-Observation) untuk Del-MaintOps Copilot."""

    def __init__(
        self,
        *,
        model: Optional[str] = None,
        llm_client: Optional[GeminiLLMClient] = None,
        mcp_backend: Optional[MCPBackend] = None,
        max_steps: int = 8,
        max_consecutive_errors: int = 3,
        max_same_tool_calls: int = 4,
        temperature: float = 0.1,
        thinking_budget: int = 1024,
        system_instruction: str = REACT_SYSTEM_INSTRUCTION,
    ) -> None:
        load_dotenv()
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        self._llm_client = llm_client
        self._mcp_backend = mcp_backend
        self.max_steps = max_steps
        self.max_consecutive_errors = max_consecutive_errors
        self.max_same_tool_calls = max_same_tool_calls
        self.temperature = temperature
        self.thinking_budget = thinking_budget
        self.system_instruction = system_instruction
        self.chat_history: List[types.Content] = []

    def reset_history(self) -> None:
        """Menghapus memori percakapan multi-giliran."""
        self.chat_history.clear()

    def _get_llm(self) -> GeminiLLMClient:
        if self._llm_client is None:
            self._llm_client = GoogleGenAILLMClient()
        return self._llm_client

    @staticmethod
    def _extract_parts(response: Any) -> Tuple[str, str, List[Any], Optional[types.Content]]:
        """Memisahkan thought parts, text jawaban biasa, dan function_call dari response."""
        candidates = getattr(response, "candidates", None) or []
        if not candidates or not getattr(candidates[0], "content", None):
            fallback_txt = getattr(response, "text", "") or ""
            return "", fallback_txt, [], None

        model_content = candidates[0].content
        parts = getattr(model_content, "parts", None) or []
        thoughts: List[str] = []
        texts: List[str] = []
        function_calls: List[Any] = []

        for part in parts:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                function_calls.append(fc)
                continue
            part_text = getattr(part, "text", None)
            if part_text:
                if getattr(part, "thought", False):
                    thoughts.append(part_text)
                else:
                    texts.append(part_text)

        return "\n".join(thoughts).strip(), "\n".join(texts).strip(), function_calls, model_content

    @staticmethod
    def _build_safe_refusal(top_similarity: Optional[float] = None, threshold: Optional[float] = None) -> str:
        score_info = ""
        if top_similarity is not None and threshold is not None:
            score_info = (
                f" (skor kemiripan semantik tertinggi {top_similarity:.3f} < ambang batas "
                f"{threshold:.2f})"
            )
        return (
            "Maaf, pertanyaan tersebut berada di luar cakupan basis pengetahuan dan layanan "
            f"operasional **Del-MaintOps Copilot** (pemeliharaan fasilitas gedung FITE IT Del){score_info}. "
            "Saya hanya dapat membantu terkait pelaporan kerusakan fasilitas FITE, SOP penanganan, "
            "kebijakan SLA/K3, status tiket, stok perangkat cadangan Gudang IT, rute teknisi, dan penjadwalan."
        )

    @staticmethod
    def _verify_and_enrich_grounding(
        answer: str,
        *,
        rag_observations: List[Dict[str, Any]],
        verified_sop_refs: Dict[str, Dict[str, Any]],
        has_operational_facts: bool,
    ) -> Tuple[str, bool, List[str]]:
        """Audit pasca-generasi untuk mencegah halusinasi & memverifikasi sitasi."""
        warnings: List[str] = []

        # 1. Penegakan Safe Refusal bila seluruh pencarian RAG ditolak (OOD) & tak ada data operasional
        if rag_observations and not has_operational_facts:
            any_in_domain = any(obs.get("in_domain") is True for obs in rag_observations)
            if not any_in_domain:
                last_obs = rag_observations[-1]
                refusal_msg = DelMaintOpsReActAgent._build_safe_refusal(
                    top_similarity=last_obs.get("top_similarity"),
                    threshold=last_obs.get("threshold"),
                )
                return refusal_msg, True, warnings

        # 2. Deteksi sitasi palsu [SOP-XX]/[KB-XX] yang tidak ada pada observasi
        cited_in_text = _CITATION_PATTERN.findall(answer or "")
        allowed_ids = set(verified_sop_refs.keys())
        phantom_ids = sorted({cid for cid in cited_in_text if cid not in allowed_ids})
        cleaned_answer = answer or ""
        if phantom_ids:
            warnings.append(
                f"Sitasi tidak terverifikasi dihapus oleh guardrail: {', '.join(phantom_ids)}"
            )
            for pid in phantom_ids:
                cleaned_answer = cleaned_answer.replace(f"[{pid}]", f"[{pid} - tidak terverifikasi]")

        # 3. Pastikan ada rujukan dokumen terverifikasi bila jawaban memakai hasil RAG
        if verified_sop_refs:
            missing_tags = [
                doc_id for doc_id in verified_sop_refs if f"[{doc_id}]" not in cleaned_answer
            ]
            if len(missing_tags) == len(verified_sop_refs) and cleaned_answer.strip():
                ref_lines = ["\n\n**Referensi Dokumen Terverifikasi:**"]
                for doc_id, meta in verified_sop_refs.items():
                    sim = meta.get("similarity")
                    sim_str = f", kemiripan {sim:.3f}" if isinstance(sim, (int, float)) else ""
                    chunk = meta.get("chunk_id", "-")
                    ref_lines.append(
                        f"- `[{doc_id}]` {meta.get('title', '')} (chunk: `{chunk}`{sim_str})"
                    )
                cleaned_answer = cleaned_answer.rstrip() + "\n" + "\n".join(ref_lines)

        return cleaned_answer, False, warnings

    async def arun(self, user_query: str) -> AgentTurnResult:
        """Menjalankan satu giliran lengkap siklus ReAct secara asinkron."""
        t0 = time.perf_counter()
        query = (user_query or "").strip()
        if not query:
            return AgentTurnResult(
                user_query=user_query,
                final_answer="Pertanyaan atau perintah tidak boleh kosong. Silakan jelaskan kebutuhan pemeliharaan fasilitas FITE.",
                terminated_reason="empty_input",
                total_latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        llm = self._get_llm()
        own_stdio_backend: Optional[StdioMCPBackend] = None
        backend = self._mcp_backend
        if backend is None:
            own_stdio_backend = StdioMCPBackend()
            await own_stdio_backend.connect()
            backend = own_stdio_backend

        try:
            gemini_tools = await backend.list_gemini_tools()
            config = types.GenerateContentConfig(
                system_instruction=self.system_instruction,
                tools=gemini_tools or None,
                temperature=self.temperature,
                thinking_config=types.ThinkingConfig(
                    include_thoughts=True,
                    thinking_budget=self.thinking_budget,
                ),
            )

            turn_contents: List[types.Content] = list(self.chat_history)
            user_msg = types.Content(role="user", parts=[types.Part.from_text(text=query)])
            turn_contents.append(user_msg)

            steps: List[ReActStep] = []
            executed_signatures: set[str] = set()
            tool_call_counts: Dict[str, int] = {}
            tools_used: List[str] = []
            rag_observations: List[Dict[str, Any]] = []
            verified_sop_refs: Dict[str, Dict[str, Any]] = {}
            has_operational_facts = False

            consecutive_errors = 0
            last_step_had_error = False
            self_corrections_count = 0
            loop_guards_triggered = 0
            tool_calls_count = 0
            terminated_reason = "completed"
            raw_final_answer = ""

            for step_idx in range(1, self.max_steps + 1):
                try:
                    response = await asyncio.to_thread(
                        llm.generate,
                        model=self.model,
                        contents=turn_contents,
                        config=config,
                    )
                except Exception as exc:
                    logger.exception("Kesalahan saat memanggil Gemini API")
                    terminated_reason = "llm_error"
                    raw_final_answer = (
                        f"Terjadi gangguan komunikasi dengan model Gemini ({self.model}): {exc}"
                    )
                    steps.append(
                        ReActStep(
                            step_number=step_idx,
                            thought="Gagal memperoleh respons dari Gemini API.",
                            is_error=True,
                        )
                    )
                    break

                thought_txt, answer_txt, function_calls, model_content = self._extract_parts(response)

                if model_content is not None:
                    turn_contents.append(model_content)

                # Jika tidak ada tool call -> fase sintesis jawaban akhir
                if not function_calls:
                    raw_final_answer = answer_txt or thought_txt
                    steps.append(
                        ReActStep(
                            step_number=step_idx,
                            thought=thought_txt or "Seluruh informasi observasi cukup untuk menyintesis jawaban akhir.",
                        )
                    )
                    terminated_reason = "completed"
                    break

                # Ada satu atau lebih FunctionCall -> eksekusi via MCP
                function_response_parts: List[types.Part] = []

                for fc in function_calls:
                    fc_name = str(getattr(fc, "name", "") or "")
                    raw_args = getattr(fc, "args", None)
                    fc_args = dict(raw_args) if isinstance(raw_args, dict) else {}

                    sig = _canonical_signature(fc_name, fc_args)
                    tool_call_counts[fc_name] = tool_call_counts.get(fc_name, 0) + 1

                    step_t0 = time.perf_counter()
                    blocked = False
                    if sig in executed_signatures:
                        blocked = True
                        loop_guards_triggered += 1
                        obs_dict: Dict[str, Any] = {
                            "ok": False,
                            "error_code": "DUPLICATE_TOOL_CALL",
                            "message": (
                                f"Peringatan Anti-Loop: '{fc_name}' sudah dipanggil dengan argumen identik "
                                "pada langkah sebelumnya."
                            ),
                            "hint": "Gunakan hasil observasi sebelumnya atau ubah argumen bila memperbaiki galat.",
                        }
                        is_err = True
                    elif tool_call_counts[fc_name] > self.max_same_tool_calls:
                        blocked = True
                        loop_guards_triggered += 1
                        obs_dict = {
                            "ok": False,
                            "error_code": "TOOL_BUDGET_EXCEEDED",
                            "message": (
                                f"Batas pemanggilan alat '{fc_name}' dalam satu giliran tercapai "
                                f"(maks {self.max_same_tool_calls} kali)."
                            ),
                            "hint": "Hentikan pemanggilan ulang dan sintesis jawaban dari fakta yang sudah terkumpul.",
                        }
                        is_err = True
                    else:
                        executed_signatures.add(sig)
                        obs_dict, is_err = await backend.call_tool(fc_name, fc_args)
                        tool_calls_count += 1
                        if fc_name not in tools_used:
                            tools_used.append(fc_name)

                    step_ms = (time.perf_counter() - step_t0) * 1000.0
                    is_self_corr = False
                    if is_err:
                        consecutive_errors += 1
                    else:
                        if last_step_had_error and not blocked:
                            is_self_corr = True
                            self_corrections_count += 1
                        consecutive_errors = 0

                        # Kumpulkan jejak grounding
                        if fc_name == "search_sop_knowledge":
                            rag_observations.append(obs_dict)
                            for res_item in obs_dict.get("results", []) or []:
                                doc_id = res_item.get("doc_id")
                                if doc_id and doc_id not in verified_sop_refs:
                                    verified_sop_refs[doc_id] = {
                                        "doc_id": doc_id,
                                        "title": res_item.get("title", ""),
                                        "chunk_id": res_item.get("chunk_id", ""),
                                        "similarity": res_item.get("similarity"),
                                    }
                        else:
                            has_operational_facts = True
                            sop_ref = obs_dict.get("sop_reference")
                            if sop_ref and sop_ref not in verified_sop_refs:
                                verified_sop_refs[sop_ref] = {
                                    "doc_id": sop_ref,
                                    "title": f"Rujukan SOP tiket ({sop_ref})",
                                    "chunk_id": "operational_rule",
                                }
                            pol_ref = obs_dict.get("policy_ref")
                            if pol_ref and pol_ref not in verified_sop_refs:
                                verified_sop_refs[pol_ref] = {
                                    "doc_id": pol_ref,
                                    "title": "Prosedur Perangkat Cadangan & Gudang IT",
                                    "chunk_id": "operational_rule",
                                }

                    last_step_had_error = is_err
                    step_thought = (
                        thought_txt
                        or answer_txt
                        or f"Menjalankan alat '{fc_name}' untuk memperoleh data atau mengeksekusi aksi."
                    )
                    steps.append(
                        ReActStep(
                            step_number=step_idx,
                            thought=step_thought,
                            action_name=fc_name,
                            action_args=fc_args,
                            observation=obs_dict,
                            is_error=is_err,
                            is_self_correction=is_self_corr,
                            blocked_by_loop_guard=blocked,
                            latency_ms=step_ms,
                        )
                    )

                    function_response_parts.append(
                        types.Part.from_function_response(
                            name=fc_name,
                            response={"result": obs_dict},
                        )
                    )

                turn_contents.append(types.Content(role="user", parts=function_response_parts))

                if consecutive_errors >= self.max_consecutive_errors:
                    terminated_reason = "max_consecutive_errors"
                    last_err = steps[-1].observation or {}
                    raw_final_answer = (
                        "Eksekusi dihentikan demi keandalan karena terjadi galat beruntun "
                        f"({consecutive_errors}x). Rincian galat terakhir: "
                        f"{last_err.get('message', 'Tidak diketahui')}."
                    )
                    break
            else:
                # Loop habis mencapai max_steps tanpa jawaban final
                terminated_reason = "max_steps_reached"
                try:
                    synthesis_cfg = types.GenerateContentConfig(
                        system_instruction=self.system_instruction,
                        temperature=self.temperature,
                    )
                    turn_contents.append(
                        types.Content(
                            role="user",
                            parts=[
                                types.Part.from_text(
                                    text=(
                                        "Batas langkah penalaran tercapai. Berikan jawaban akhir yang ringkas "
                                        "dan 100% berdasarkan hasil observasi alat yang sudah diperoleh."
                                    )
                                )
                            ],
                        )
                    )
                    synth_resp = await asyncio.to_thread(
                        llm.generate,
                        model=self.model,
                        contents=turn_contents,
                        config=synthesis_cfg,
                    )
                    _, synth_text, _, synth_content = self._extract_parts(synth_resp)
                    if synth_content is not None:
                        turn_contents.append(synth_content)
                    raw_final_answer = synth_text or "Batas maksimum langkah ReAct tercapai."
                except Exception:
                    raw_final_answer = (
                        "Batas maksimum langkah ReAct tercapai. Gunakan data observasi terakhir atau "
                        "persempit pertanyaan Anda."
                    )

            # Audit Grounding & Mitigasi Halusinasi pasca-generasi
            final_answer, refused_ood, warnings = self._verify_and_enrich_grounding(
                raw_final_answer,
                rag_observations=rag_observations,
                verified_sop_refs=verified_sop_refs,
                has_operational_facts=has_operational_facts,
            )
            if refused_ood:
                terminated_reason = "ood_safe_refusal"

            # Simpan memori percakapan jika berhasil selesai
            if terminated_reason in {"completed", "ood_safe_refusal"}:
                self.chat_history = turn_contents

            return AgentTurnResult(
                user_query=query,
                final_answer=final_answer,
                steps=steps,
                citations=list(verified_sop_refs.values()),
                tools_used=tools_used,
                tool_calls_count=tool_calls_count,
                self_corrections_count=self_corrections_count,
                loop_guards_triggered=loop_guards_triggered,
                refused_ood=refused_ood,
                terminated_reason=terminated_reason,
                total_latency_ms=(time.perf_counter() - t0) * 1000.0,
                warnings=warnings,
            )
        finally:
            if own_stdio_backend is not None:
                await own_stdio_backend.close()

    def run(self, user_query: str) -> AgentTurnResult:
        """Antarmuka sinkron untuk menjalankan satu giliran ReAct."""
        return _run_coro_sync(self.arun(user_query))
