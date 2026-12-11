"""
Del-MaintOps Copilot - Server Alat Bisnis Berbasis FastMCP (Milestone 4)
------------------------------------------------------------------------
Layanan server Model Context Protocol (MCP) terstandar industri menggunakan
``mcp.server.fastmcp.FastMCP`` yang mengekspos alat operasional riil dan RAG:

1. ``search_sop_knowledge``      : Pencarian semantik RAG ter-grounding (ChromaDB M3) + OOD flag.
2. ``get_ticket_status``         : Cek status, detail, dan log audit tiket di SQLite.
3. ``check_spare_part_inventory``: Cek stok perangkat cadangan & suku cadang Gudang IT (KB-13).
4. ``create_maintenance_ticket`` : Buat tiket baru dengan validasi ruang, anti-duplikasi (KB-15),
                                   dan klasifikasi urgensi/SLA otomatis (KB-09/KB-12).
5. ``assign_technician_to_ticket``: Tugaskan teknisi dengan penegakan aturan K3 & kualifikasi (KB-10/KB-14).
6. ``update_ticket_status``      : Perbarui status siklus hidup tiket (Reported..Resolved) sesuai KB-15.
7. ``calculate_optimal_route``   : Hitung rute navigasi teknisi tercepat (A* / UCS, M1).
8. ``optimize_technician_schedule``: Optimasi penjadwalan multi-teknisi (CSP / GA, M2).

Seluruh argumen divalidasi ketat dengan Pydantic v2 (extra="forbid"), query SQL
terparameterisasi penuh, dan error ditangani secara kokoh menjadi JSON terstruktur
yang memandu mekanisme self-correction pada agen ReAct.
"""

from __future__ import annotations

import difflib
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

_SRC_DIR = Path(__file__).resolve().parents[1]
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from agent.database import (  # noqa: E402
    DEFAULT_DB_PATH,
    VALID_TICKET_STATUSES,
    MaintOpsDatabase,
)
from core.models import FACILITY_SPECS, SkillCategory, UrgencyLevel  # noqa: E402
from knowledge.retrieval_config import OOD_SIMILARITY_THRESHOLD  # noqa: E402
from knowledge.sops import SOP_CATALOG, classify_urgency, detect_category  # noqa: E402
from navigation.graph import FITE_UNIFIED_GRAPH  # noqa: E402
from navigation.router import a_star_search, uniform_cost_search  # noqa: E402
from optimization.solver import run_csp_solver, run_ga_solver  # noqa: E402

# PENTING: Pada transport MCP stdio, stdout khusus untuk JSON-RPC frame!
# Seluruh logging wajib diarahkan ke stderr.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("del_maintops.mcp_server")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

# ---------------------------------------------------------------------------
# Konstanta Allowlist Domain Kanonikal
# ---------------------------------------------------------------------------
VALID_LOCATIONS: List[str] = sorted(FITE_UNIFIED_GRAPH.keys())
VALID_FACILITIES: List[str] = sorted(set(FACILITY_SPECS.keys()) | {"Toilet"})
VALID_CORPUS_CATEGORIES: List[str] = [
    "proyektor",
    "ac",
    "jaringan",
    "umum",
    "listrik",
    "pc",
    "ideahub",
    "cctv",
    "sla",
    "k3",
    "pelaporan",
    "praktikum",
    "inventaris",
    "teknisi",
    "status_tiket",
]
VALID_URGENCIES: List[str] = ["kritis", "tinggi", "sedang", "rendah"]

_TICKET_ID_RE = re.compile(r"^(TK|TKT)-\d{3}$")
_TECH_ID_RE = re.compile(r"^TECH-\d{2}$")
_PART_ID_RE = re.compile(r"^PART-[A-Z]{2,4}-\d{2}$")

# ---------------------------------------------------------------------------
# State Singleton & Dependency Injection (untuk server & testing)
# ---------------------------------------------------------------------------
_db_instance: Optional[MaintOpsDatabase] = None
_vector_store_instance: Any = None


def configure_server(
    *,
    db: Optional[MaintOpsDatabase] = None,
    vector_store: Any = None,
) -> None:
    """Mengatur instance database atau vector store (berguna untuk isolasi unit test)."""
    global _db_instance, _vector_store_instance
    if db is not None:
        _db_instance = db
    if vector_store is not None:
        _vector_store_instance = vector_store


def reset_server_instances() -> None:
    """Mereset singleton server (khusus pengujian)."""
    global _db_instance, _vector_store_instance
    _db_instance = None
    _vector_store_instance = None


def _get_db() -> MaintOpsDatabase:
    global _db_instance
    if _db_instance is None:
        db_path = os.environ.get("MAINTOPS_DB_PATH") or DEFAULT_DB_PATH
        _db_instance = MaintOpsDatabase(db_path=db_path, auto_init=True)
    return _db_instance


def _get_vector_store():
    global _vector_store_instance
    if _vector_store_instance is None:
        from knowledge.vector_store import SOPVectorStore

        persist_dir = os.environ.get("MAINTOPS_CHROMA_DIR")
        if persist_dir:
            _vector_store_instance = SOPVectorStore(persist_dir=persist_dir)
        else:
            _vector_store_instance = SOPVectorStore()
    return _vector_store_instance


# ---------------------------------------------------------------------------
# Helper Validasi & Respon Error Terstruktur
# ---------------------------------------------------------------------------
def _suggest_matches(value: str, candidates: List[str], n: int = 4) -> List[str]:
    lower_map = {c.lower(): c for c in candidates}
    if value.strip().lower() in lower_map:
        return [lower_map[value.strip().lower()]]
    substring_hits = [c for c in candidates if value.strip().lower() in c.lower()]
    if substring_hits:
        return substring_hits[:n]
    return difflib.get_close_matches(value, candidates, n=n, cutoff=0.35)


def _error_response(
    error_code: str,
    message: str,
    *,
    hint: Optional[str] = None,
    valid_values: Optional[List[str]] = None,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "ok": False,
        "error_code": error_code,
        "message": message,
    }
    if hint:
        payload["hint"] = hint
    if valid_values is not None:
        payload["valid_values"] = valid_values
    if details:
        payload["details"] = details
    return payload


def _format_validation_error(exc: ValidationError) -> Dict[str, Any]:
    errors = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", ()))
        errors.append({"field": loc, "reason": err.get("msg", "Invalid value")})
    first_msg = errors[0]["reason"] if errors else str(exc)
    return _error_response(
        "VALIDATION_ERROR",
        f"Validasi argumen gagal: {first_msg}",
        hint="Perbaiki argumen sesuai skema JSON dan daftar nilai valid, lalu coba lagi.",
        details={"validation_errors": errors},
    )


# ---------------------------------------------------------------------------
# Skema Pydantic v2 Ketat (extra="forbid")
# ---------------------------------------------------------------------------
class _StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchSOPArgs(_StrictArgs):
    query: str = Field(..., min_length=3, max_length=300)
    top_k: int = Field(default=3, ge=1, le=5)
    category: Optional[str] = None

    @field_validator("category")
    @classmethod
    def _validate_category(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        val = v.lower()
        if val not in VALID_CORPUS_CATEGORIES:
            raise ValueError(
                f"Kategori '{v}' tidak dikenal. Pilih salah satu dari: {', '.join(VALID_CORPUS_CATEGORIES)}."
            )
        return val


class GetTicketStatusArgs(_StrictArgs):
    ticket_id: Optional[str] = None
    location: Optional[str] = None
    status: Optional[str] = None
    urgency: Optional[str] = None

    @field_validator("ticket_id")
    @classmethod
    def _validate_ticket_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        norm = v.upper()
        if not _TICKET_ID_RE.match(norm):
            raise ValueError(
                f"Format ticket_id '{v}' tidak valid. Gunakan format TK-XXX (mis. TK-020) atau TKT-XXX."
            )
        return norm

    @field_validator("location")
    @classmethod
    def _validate_location(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if v not in FITE_UNIFIED_GRAPH:
            suggestions = _suggest_matches(v, VALID_LOCATIONS)
            raise ValueError(
                f"Lokasi '{v}' tidak terdaftar di gedung FITE. Saran valid: {suggestions or VALID_LOCATIONS[:6]}"
            )
        return v

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        status_map = {s.lower(): s for s in VALID_TICKET_STATUSES}
        if v.lower() not in status_map:
            raise ValueError(
                f"Status '{v}' tidak valid. Pilihan valid: {list(VALID_TICKET_STATUSES)}."
            )
        return status_map[v.lower()]

    @field_validator("urgency")
    @classmethod
    def _validate_urgency(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        val = v.lower()
        if val not in VALID_URGENCIES:
            raise ValueError(
                f"Urgensi '{v}' tidak valid. Pilihan valid: {VALID_URGENCIES}."
            )
        return val


class CheckInventoryArgs(_StrictArgs):
    item_keyword: Optional[str] = Field(default=None, max_length=100)
    part_id: Optional[str] = None
    only_available: bool = False

    @field_validator("part_id")
    @classmethod
    def _validate_part_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        norm = v.upper()
        if not _PART_ID_RE.match(norm):
            raise ValueError(
                f"Format part_id '{v}' tidak valid. Contoh format benar: PART-PRJ-01, PART-KBD-01."
            )
        return norm


class CreateTicketArgs(_StrictArgs):
    location: str = Field(..., min_length=2, max_length=60)
    facility: str = Field(..., min_length=2, max_length=40)
    issue_description: str = Field(..., min_length=5, max_length=500)
    practicum_or_exam_active: bool = False
    safety_hazard: bool = False

    @field_validator("location")
    @classmethod
    def _validate_location(cls, v: str) -> str:
        if v not in FITE_UNIFIED_GRAPH:
            suggestions = _suggest_matches(v, VALID_LOCATIONS)
            raise ValueError(
                f"Lokasi '{v}' bukan ruang valid FITE. Gunakan salah satu ruang kanonikal seperti: "
                f"{suggestions or VALID_LOCATIONS[:8]}."
            )
        return v

    @field_validator("facility")
    @classmethod
    def _validate_facility(cls, v: str) -> str:
        fac_map = {f.lower(): f for f in VALID_FACILITIES}
        if v.lower() not in fac_map:
            suggestions = _suggest_matches(v, VALID_FACILITIES)
            raise ValueError(
                f"Fasilitas '{v}' tidak dikenali. Pilihan valid: {VALID_FACILITIES}. Saran: {suggestions}"
            )
        return fac_map[v.lower()]


class AssignTechnicianArgs(_StrictArgs):
    ticket_id: str
    tech_id: str
    new_status: Literal["Assigned", "In Progress"] = "Assigned"

    @field_validator("ticket_id")
    @classmethod
    def _validate_ticket_id(cls, v: str) -> str:
        norm = v.upper()
        if not _TICKET_ID_RE.match(norm):
            raise ValueError(
                f"Format ticket_id '{v}' tidak valid. Gunakan format TK-XXX (mis. TK-021)."
            )
        return norm

    @field_validator("tech_id")
    @classmethod
    def _validate_tech_id(cls, v: str) -> str:
        norm = v.upper()
        if not _TECH_ID_RE.match(norm):
            raise ValueError(
                f"Format tech_id '{v}' tidak valid. Gunakan format TECH-01, TECH-02, atau TECH-03."
            )
        return norm


class UpdateTicketStatusArgs(_StrictArgs):
    ticket_id: str
    new_status: Literal["Reported", "Verified", "Assigned", "In Progress", "Resolved"]
    verification_note: str = Field(default="", max_length=400)

    @field_validator("ticket_id")
    @classmethod
    def _validate_ticket_id(cls, v: str) -> str:
        norm = v.upper()
        if not _TICKET_ID_RE.match(norm):
            raise ValueError(
                f"Format ticket_id '{v}' tidak valid. Gunakan format TK-XXX (mis. TK-018)."
            )
        return norm


class CalculateRouteArgs(_StrictArgs):
    target_location: str
    start_location: str = "Posko Teknisi"
    algorithm: Literal["astar", "ucs"] = "astar"

    @field_validator("start_location", "target_location")
    @classmethod
    def _validate_node(cls, v: str) -> str:
        if v not in FITE_UNIFIED_GRAPH:
            suggestions = _suggest_matches(v, VALID_LOCATIONS)
            raise ValueError(
                f"Simpul lokasi '{v}' tidak ada di topologi gedung FITE. Saran: {suggestions or VALID_LOCATIONS[:6]}."
            )
        return v


class OptimizeScheduleArgs(_StrictArgs):
    algorithm: Literal["csp", "ga"] = "csp"
    include_resolved: bool = False


# ---------------------------------------------------------------------------
# Inisialisasi Server FastMCP
# ---------------------------------------------------------------------------
mcp = FastMCP(
    "Del-MaintOps-Copilot-MCP",
    instructions=(
        "Server MCP resmi Del-MaintOps Copilot untuk pemeliharaan fasilitas FITE IT Del. "
        "Gunakan search_sop_knowledge untuk mencari SOP/kebijakan resmi pada korpus ChromaDB, "
        "dan gunakan alat operasional SQLite/solver untuk mengecek tiket, stok gudang IT, "
        "penugasan teknisi (K3), rute optimal, serta penjadwalan."
    ),
)


# ---------------------------------------------------------------------------
# MCP Resources (Metadata Statis Kanonikal)
# ---------------------------------------------------------------------------
@mcp.resource("fite://locations")
def resource_fite_locations() -> str:
    """Daftar seluruh lokasi ruangan kanonikal pada topologi gedung FITE IT Del."""
    import json

    return json.dumps({"valid_locations": VALID_LOCATIONS}, ensure_ascii=False, indent=2)


@mcp.resource("fite://technicians")
def resource_fite_technicians() -> str:
    """Daftar teknisi FITE IT Del beserta kualifikasi kompetensi SOP/K3."""
    import json

    return json.dumps({"technicians": _get_db().list_technicians()}, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# MCP Tools (8 Modular Business & RAG Tools)
# ---------------------------------------------------------------------------
@mcp.tool()
def search_sop_knowledge(
    query: str,
    top_k: int = 3,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    """Cari dokumen SOP, kebijakan SLA, aturan K3, atau panduan FITE di ChromaDB RAG.

    Args:
        query: Pertanyaan atau deskripsi masalah fasilitas (3-300 karakter).
        top_k: Jumlah potongan dokumen teratas (1-5, default 3).
        category: Filter opsional kategori korpus (mis. 'listrik', 'k3', 'sla', 'inventaris').
    """
    try:
        args = SearchSOPArgs(query=query, top_k=top_k, category=category)
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        store = _get_vector_store()
        if store.count() == 0:
            return _error_response(
                "EMPTY_VECTOR_INDEX",
                "Indeks ChromaDB kosong (0 chunk).",
                hint="Bangun indeks terlebih dahulu dengan 'uv run python scripts/build_index.py --reset'.",
            )

        where_filter = {"category": args.category} if args.category else None
        resp = store.search(args.query, k=args.top_k, where=where_filter)

        if resp.rejected:
            return {
                "ok": True,
                "in_domain": False,
                "query": args.query,
                "top_similarity": round(resp.top_similarity, 4),
                "threshold": resp.threshold if resp.threshold else OOD_SIMILARITY_THRESHOLD,
                "results": [],
                "message": (
                    "Kueri berada di luar cakupan korpus SOP & kebijakan fasilitas FITE IT Del "
                    f"(top_similarity={resp.top_similarity:.3f} < threshold={resp.threshold:.2f})."
                ),
            }

        formatted_results = []
        for res in resp.results:
            meta = res.metadata or {}
            formatted_results.append(
                {
                    "chunk_id": res.id,
                    "doc_id": meta.get("doc_id", "UNKNOWN"),
                    "title": meta.get("title", ""),
                    "doc_type": meta.get("doc_type", ""),
                    "category": meta.get("category", ""),
                    "sla_hours": meta.get("sla_hours", 0),
                    "similarity": round(res.similarity, 4),
                    "excerpt": " ".join(res.text.split()),
                }
            )

        return {
            "ok": True,
            "in_domain": True,
            "query": args.query,
            "top_similarity": round(resp.top_similarity, 4),
            "threshold": resp.threshold,
            "count": len(formatted_results),
            "results": formatted_results,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan search_sop_knowledge")
        return _error_response(
            "RAG_SEARCH_ERROR",
            f"Terjadi kesalahan saat mencari korpus ChromaDB: {exc}",
            hint="Pastikan indeks chroma_db sudah dibangun dan dapat dibaca.",
        )


@mcp.tool()
def get_ticket_status(
    ticket_id: Optional[str] = None,
    location: Optional[str] = None,
    status: Optional[str] = None,
    urgency: Optional[str] = None,
) -> Dict[str, Any]:
    """Cek status tiket spesifik atau daftar tiket pemeliharaan di database SQLite.

    Args:
        ticket_id: ID tiket spesifik (format TK-XXX atau TKT-XXX, mis. 'TK-020').
        location: Filter lokasi ruang valid FITE (mis. 'Labkom 714').
        status: Filter status ('Reported', 'Verified', 'Assigned', 'In Progress', 'Resolved').
        urgency: Filter urgensi ('kritis', 'tinggi', 'sedang', 'rendah').
    """
    try:
        args = GetTicketStatusArgs(
            ticket_id=ticket_id,
            location=location,
            status=status,
            urgency=urgency,
        )
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        db = _get_db()
        if args.ticket_id is not None:
            ticket = db.get_ticket(args.ticket_id)
            if ticket is None:
                all_ids = [t["ticket_id"] for t in db.list_tickets()]
                return _error_response(
                    "TICKET_NOT_FOUND",
                    f"Tiket dengan ID '{args.ticket_id}' tidak ditemukan di database.",
                    hint="Panggil get_ticket_status tanpa parameter ticket_id untuk melihat daftar ID tiket yang tersedia.",
                    valid_values=all_ids,
                )
            return {"ok": True, "ticket": ticket}

        tickets = db.list_tickets(
            location=args.location,
            status=args.status,
            urgency=args.urgency,
        )
        return {
            "ok": True,
            "count": len(tickets),
            "tickets": tickets,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan get_ticket_status")
        return _error_response("DATABASE_ERROR", f"Kesalahan database saat membaca tiket: {exc}")


@mcp.tool()
def check_spare_part_inventory(
    item_keyword: Optional[str] = None,
    part_id: Optional[str] = None,
    only_available: bool = False,
) -> Dict[str, Any]:
    """Cek ketersediaan stok perangkat cadangan & suku cadang di Gudang IT/Sarpras (KB-13).

    Args:
        item_keyword: Kata kunci nama/kategori barang (mis. 'proyektor', 'keyboard', 'lampu', 'ram').
        part_id: Kode unik barang (format PART-XXX-XX, mis. 'PART-PRJ-01').
        only_available: Jika True, hanya tampilkan item dengan stok > 0.
    """
    try:
        args = CheckInventoryArgs(
            item_keyword=item_keyword,
            part_id=part_id,
            only_available=only_available,
        )
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        db = _get_db()
        items = db.list_spare_parts(
            item_keyword=args.item_keyword,
            part_id=args.part_id,
            only_available=args.only_available,
        )
        if args.part_id and not items:
            all_parts = [p["part_id"] for p in db.list_spare_parts()]
            return _error_response(
                "PART_NOT_FOUND",
                f"Kode suku cadang '{args.part_id}' tidak ditemukan di Gudang IT/Sarpras.",
                hint="Gunakan item_keyword atau panggil check_spare_part_inventory tanpa parameter untuk melihat semua stok.",
                valid_values=all_parts,
            )

        return {
            "ok": True,
            "count": len(items),
            "items": items,
            "policy_ref": "KB-13",
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan check_spare_part_inventory")
        return _error_response("DATABASE_ERROR", f"Kesalahan database inventaris: {exc}")


@mcp.tool()
def create_maintenance_ticket(
    location: str,
    facility: str,
    issue_description: str,
    practicum_or_exam_active: bool = False,
    safety_hazard: bool = False,
) -> Dict[str, Any]:
    """Catat laporan kerusakan fasilitas baru ke database SQLite dengan cek duplikasi & SLA otomatis.

    Args:
        location: Nama ruang valid FITE (mis. 'Labkom 715', 'Kelas 711').
        facility: Nama fasilitas (mis. 'Proyektor', 'AC', 'LAN', 'WiFi', 'Mati Listrik', 'PC', 'Keyboard').
        issue_description: Deskripsi gejala kerusakan (5-500 karakter).
        practicum_or_exam_active: True jika praktikum atau ujian sedang berlangsung (menaikkan prioritas sesuai KB-12).
        safety_hazard: True jika ada bahaya keselamatan/sanitasi mendesak (sesuai KB-09).
    """
    try:
        args = CreateTicketArgs(
            location=location,
            facility=facility,
            issue_description=issue_description,
            practicum_or_exam_active=practicum_or_exam_active,
            safety_hazard=safety_hazard,
        )
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        db = _get_db()
        duplicate = db.find_duplicate_active_ticket(args.location, args.facility)
        if duplicate is not None:
            return _error_response(
                "DUPLICATE_ACTIVE_TICKET",
                (
                    f"Laporan serupa untuk fasilitas '{args.facility}' di '{args.location}' "
                    f"sudah aktif pada tiket {duplicate['ticket_id']} (status: {duplicate['status']})."
                ),
                hint="Sesuai KB-15, laporan baru digabung ke tiket aktif yang ada tanpa membuat duplikat.",
                details={"existing_ticket": duplicate},
            )

        # Pemetaan fasilitas -> skill, durasi, dan SOP ID
        if args.facility in FACILITY_SPECS:
            spec = FACILITY_SPECS[args.facility]
            req_skill: SkillCategory = spec["skill"]
            est_dur: int = int(spec["est_duration_minutes"])
        else:
            # Toilet / fasilitas umum
            req_skill = SkillCategory.GENERAL
            est_dur = 30

        sop_id = detect_category(f"{args.facility} {args.issue_description}") or "SOP-04"
        urg_str = classify_urgency(
            sop_id,
            practicum_active=args.practicum_or_exam_active,
            exam_or_temperature_sensitive=args.practicum_or_exam_active,
            safety_hazard=args.safety_hazard,
        )
        urgency_enum = UrgencyLevel.from_str(urg_str)

        created = db.create_ticket(
            location=args.location,
            facility=args.facility,
            issue_description=args.issue_description,
            urgency=urgency_enum,
            required_skill=req_skill,
            estimated_duration_minutes=est_dur,
            note=f"Dibuat via MCP; SOP rujukan: {sop_id} - {SOP_CATALOG.get(sop_id, {}).get('title', '')}",
        )
        return {
            "ok": True,
            "message": f"Tiket {created['ticket_id']} berhasil dibuat dan diverifikasi.",
            "sop_reference": sop_id,
            "ticket": created,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan create_maintenance_ticket")
        return _error_response("DATABASE_ERROR", f"Gagal membuat tiket: {exc}")


@mcp.tool()
def assign_technician_to_ticket(
    ticket_id: str,
    tech_id: str,
    new_status: Literal["Assigned", "In Progress"] = "Assigned",
) -> Dict[str, Any]:
    """Tugaskan teknisi ke tiket aktif dengan penegakan aturan K3 & kompetensi SOP (KB-10 & KB-14).

    Args:
        ticket_id: ID tiket target (mis. 'TK-021').
        tech_id: ID teknisi ('TECH-01' Binsar, 'TECH-02' Roy, atau 'TECH-03' Togu).
        new_status: Status baru ('Assigned' atau 'In Progress').
    """
    try:
        args = AssignTechnicianArgs(ticket_id=ticket_id, tech_id=tech_id, new_status=new_status)
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        db = _get_db()
        ticket = db.get_ticket(args.ticket_id)
        if ticket is None:
            return _error_response(
                "TICKET_NOT_FOUND",
                f"Tiket '{args.ticket_id}' tidak ditemukan.",
                hint="Panggil get_ticket_status terlebih dahulu untuk memastikan ID tiket benar.",
            )

        if ticket["status"] == "Resolved":
            return _error_response(
                "TICKET_ALREADY_RESOLVED",
                f"Tiket '{args.ticket_id}' sudah berstatus Resolved dan tidak dapat ditugaskan ulang.",
            )

        tech = db.get_technician(args.tech_id)
        if tech is None:
            all_techs = [t["tech_id"] for t in db.list_technicians()]
            return _error_response(
                "TECHNICIAN_NOT_FOUND",
                f"Teknisi '{args.tech_id}' tidak terdaftar.",
                valid_values=all_techs,
                hint="Gunakan salah satu tech_id yang valid: TECH-01, TECH-02, atau TECH-03.",
            )

        req_skill = ticket["required_skill"]
        if req_skill not in tech["skills"]:
            eligible = [
                {"tech_id": t["tech_id"], "name": t["name"], "skills": t["skills"]}
                for t in db.list_technicians()
                if req_skill in t["skills"]
            ]
            return _error_response(
                "QUALIFICATION_VIOLATION",
                (
                    f"Penugasan ditolak oleh guardrail K3/Kualifikasi (KB-10 & KB-14): "
                    f"{tech['name']} ({tech['tech_id']}) tidak memiliki kompetensi '{req_skill}' "
                    f"yang diwajibkan untuk tiket {args.ticket_id} ({ticket['facility']})."
                ),
                hint="Pilih salah satu teknisi yang memenuhi syarat pada field 'eligible_technicians'.",
                details={"required_skill": req_skill, "eligible_technicians": eligible},
            )

        updated = db.assign_technician(
            ticket_id=args.ticket_id,
            tech_id=args.tech_id,
            new_status=args.new_status,
        )
        return {
            "ok": True,
            "message": f"Tiket {args.ticket_id} berhasil ditugaskan kepada {tech['name']} ({args.tech_id}).",
            "ticket": updated,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan assign_technician_to_ticket")
        return _error_response("DATABASE_ERROR", f"Gagal menugaskan teknisi: {exc}")


@mcp.tool()
def update_ticket_status(
    ticket_id: str,
    new_status: Literal["Reported", "Verified", "Assigned", "In Progress", "Resolved"],
    verification_note: str = "",
) -> Dict[str, Any]:
    """Perbarui status siklus hidup tiket pemeliharaan sesuai KB-15.

    Args:
        ticket_id: ID tiket target (mis. 'TK-022').
        new_status: Status tujuan ('Reported', 'Verified', 'Assigned', 'In Progress', 'Resolved').
        verification_note: Catatan hasil verifikasi (wajib diisi minimal 5 karakter saat menutup ke 'Resolved').
    """
    try:
        args = UpdateTicketStatusArgs(
            ticket_id=ticket_id,
            new_status=new_status,
            verification_note=verification_note,
        )
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        db = _get_db()
        ticket = db.get_ticket(args.ticket_id)
        if ticket is None:
            return _error_response(
                "TICKET_NOT_FOUND",
                f"Tiket '{args.ticket_id}' tidak ditemukan.",
                hint="Cek daftar tiket melalui get_ticket_status.",
            )

        if args.new_status == "Resolved" and len(args.verification_note.strip()) < 5:
            return _error_response(
                "VERIFICATION_NOTE_REQUIRED",
                "Sesuai KB-15, tiket hanya boleh ditutup menjadi 'Resolved' dengan catatan verifikasi uji normal (min. 5 karakter).",
                hint="Sertakan parameter verification_note, misalnya 'Uji tayang proyektor berhasil normal'.",
            )

        updated = db.update_ticket_status(
            ticket_id=args.ticket_id,
            new_status=args.new_status,
            verification_note=args.verification_note,
        )
        return {
            "ok": True,
            "message": f"Status tiket {args.ticket_id} diperbarui menjadi '{args.new_status}'.",
            "ticket": updated,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan update_ticket_status")
        return _error_response("DATABASE_ERROR", f"Gagal memperbarui status tiket: {exc}")


@mcp.tool()
def calculate_optimal_route(
    target_location: str,
    start_location: str = "Posko Teknisi",
    algorithm: Literal["astar", "ucs"] = "astar",
) -> Dict[str, Any]:
    """Hitung rute berjalan kaki tercepat teknisi antar ruangan di gedung FITE (Milestone 1).

    Args:
        target_location: Ruang tujuan di graf FITE (mis. 'Labkom 725').
        start_location: Ruang asal teknisi (default: 'Posko Teknisi').
        algorithm: Algoritma pencarian graf ('astar' atau 'ucs').
    """
    try:
        args = CalculateRouteArgs(
            target_location=target_location,
            start_location=start_location,
            algorithm=algorithm,
        )
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        if args.algorithm == "astar":
            path, cost = a_star_search(FITE_UNIFIED_GRAPH, args.start_location, args.target_location)
        else:
            path, cost = uniform_cost_search(FITE_UNIFIED_GRAPH, args.start_location, args.target_location)

        if path is None:
            return _error_response(
                "ROUTE_NOT_FOUND",
                f"Tidak ditemukan jalur dari '{args.start_location}' ke '{args.target_location}'.",
            )

        return {
            "ok": True,
            "algorithm": args.algorithm,
            "start_location": args.start_location,
            "target_location": args.target_location,
            "path": path,
            "hop_count": max(0, len(path) - 1),
            "total_travel_minutes": cost,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan calculate_optimal_route")
        return _error_response("ROUTING_ERROR", f"Gagal menghitung rute: {exc}")


@mcp.tool()
def optimize_technician_schedule(
    algorithm: Literal["csp", "ga"] = "csp",
    include_resolved: bool = False,
) -> Dict[str, Any]:
    """Jalankan solver penjadwalan multi-teknisi CSP (AC-3) atau GA pada tiket dari SQLite (Milestone 2).

    Args:
        algorithm: 'csp' (AC-3 + Backtracking MRV/LCV) atau 'ga' (Memetic Genetic Algorithm).
        include_resolved: Jika False (default), hanya menjadwalkan tiket aktif yang belum Resolved.
    """
    try:
        args = OptimizeScheduleArgs(algorithm=algorithm, include_resolved=include_resolved)
    except ValidationError as exc:
        return _format_validation_error(exc)

    try:
        db = _get_db()
        tickets, technicians = db.load_domain_entities(include_resolved=args.include_resolved)
        if not tickets:
            return {
                "ok": True,
                "algorithm": args.algorithm,
                "scheduled_count": 0,
                "assignments": [],
                "message": "Tidak ada tiket aktif yang perlu dijadwalkan saat ini.",
            }

        if args.algorithm == "csp":
            sol = run_csp_solver(tickets, technicians)
        else:
            sol = run_ga_solver(tickets, technicians, generations=60, population_size=50)

        assignments = []
        for a in sol.assignments:
            assignments.append(
                {
                    "ticket_id": a.ticket.ticket_id,
                    "facility": a.ticket.facility,
                    "location": a.ticket.location,
                    "urgency": a.ticket.urgency.value,
                    "technician_id": a.technician.tech_id,
                    "technician_name": a.technician.name,
                    "start_time": a.start_time.strftime("%H:%M"),
                    "end_time": a.end_time.strftime("%H:%M"),
                    "travel_minutes": round(a.travel_time_minutes, 1),
                    "work_minutes": a.ticket.estimated_duration_minutes,
                    "lateness_minutes": round(a.lateness_minutes, 1),
                }
            )

        return {
            "ok": True,
            "algorithm": sol.algorithm_name,
            "is_valid": sol.is_valid,
            "violations": sol.violations,
            "scheduled_count": len(assignments),
            "total_travel_time_minutes": round(sol.total_travel_time_minutes, 2),
            "total_lateness_minutes": round(sol.total_lateness_minutes, 2),
            "total_makespan_minutes": round(sol.total_makespan_minutes, 2),
            "computation_time_ms": round(sol.computation_time_ms, 2),
            "assignments": assignments,
        }
    except Exception as exc:
        logger.exception("Gagal menjalankan optimize_technician_schedule")
        return _error_response("SOLVER_ERROR", f"Gagal menjalankan optimasi penjadwalan: {exc}")


def main() -> None:
    """Entry point menjalankan FastMCP server via transport stdio."""
    _get_db()
    logger.info("Menjalankan FastMCP server '%s' pada stdio...", mcp.name)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
