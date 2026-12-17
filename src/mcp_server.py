"""
Del-MaintOps Copilot - FastMCP Operational Tools Server (Milestone 4)
---------------------------------------------------------------------
Server alat bisnis berbasis standar Model Context Protocol (FastMCP) yang
menghubungkan LLM/ReAct Agent dengan basis data operasional SQLite, graf
navigasi FITE (Milestone 1), dan solver batasan bisnis (Milestone 2).

Alat yang diekspos:
1. check_ticket_status           - Cek status tiket spesifik atau filter daftar tiket aktif.
2. create_maintenance_ticket     - Buat tiket kerusakan baru (validasi lokasi/fasilitas, anti-duplikat, SLA).
3. update_ticket_status          - Perbarui status tiket & penugasan teknisi (validasi K3 & SOP).
4. check_technician_and_equipment - Cek ketersediaan teknisi, sisa shift, & stok perangkat cadangan.
5. calculate_sla_and_route       - Hitung rute optimal (A*/UCS) antar ruang FITE & estimasi SLA.
6. optimize_maintenance_schedule - Jalankan penjadwalan multi-teknisi CSP / GA pada tiket aktif.

Seluruh alat menerapkan validasi skema Pydantic ketat (extra="forbid") serta
penanganan galat terstruktur yang mengembalikan JSON informatif tanpa crash.

Pemilik: Lucas Pardede (12S24015) — AI Architect & Model Lead
"""

from __future__ import annotations

import logging
import re
import sqlite3
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

_SRC_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SRC_DIR.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from core.models import (  # noqa: E402
    FACILITY_SPECS,
    MaintenanceTicket,
    SkillCategory,
    Technician,
    UrgencyLevel,
)
from knowledge.data_loader import (  # noqa: E402
    get_default_technicians,
    get_official_milestone2_tickets,
)
from knowledge.sops import classify_urgency, detect_category  # noqa: E402
from navigation.graph import FITE_UNIFIED_GRAPH  # noqa: E402
from navigation.router import a_star_search, uniform_cost_search  # noqa: E402
from optimization.solver import solve_maintenance_schedule  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = _REPO_ROOT / "data" / "maintops_ops.db"
VALID_STATUSES = ("Reported", "Verified", "Assigned", "In Progress", "Resolved")
VALID_STATUS_TRANSITIONS: Dict[str, tuple[str, ...]] = {
    "Reported": ("Verified", "Assigned", "In Progress", "Resolved"),
    "Verified": ("Assigned", "In Progress", "Resolved"),
    "Assigned": ("In Progress", "Resolved"),
    "In Progress": ("Resolved",),
    "Resolved": ("Resolved",),
}

# Inventaris perangkat cadangan Gudang IT FITE (selaras KB-13 & SOP-01/06)
EQUIPMENT_INVENTORY: List[Dict[str, Any]] = [
    {
        "item_id": "INV-01",
        "name": "Proyektor Portabel Cadangan",
        "category": "Proyektor",
        "available_qty": 2,
        "location": "Posko Teknisi",
        "notes": "Dipinjamkan darurat bila lampu proyektor ruang kelas putus (SOP-01).",
    },
    {
        "item_id": "INV-02",
        "name": "Kabel HDMI & Adaptor Type-C",
        "category": "Idea Hub",
        "available_qty": 5,
        "location": "Posko Teknisi",
        "notes": "Pengganti modul input presentasi kelas & Idea Hub (SOP-07).",
    },
    {
        "item_id": "INV-03",
        "name": "Keyboard & Mouse USB Plug-and-Play",
        "category": "Keyboard",
        "available_qty": 8,
        "location": "Gudang IT FITE",
        "notes": "Penggantian cepat periferal labkom rusak fisik (SOP-06).",
    },
    {
        "item_id": "INV-04",
        "name": "Switch Portabel & Access Point Cadangan",
        "category": "LAN",
        "available_qty": 2,
        "location": "Ruang Server FITE",
        "notes": "Unit cadangan bila switch/AP lab mati akibat lonjakan tegangan (SOP-03).",
    },
    {
        "item_id": "INV-05",
        "name": "Stop Kontak & Modul MCB Pengganti",
        "category": "Colokan",
        "available_qty": 6,
        "location": "Posko Teknisi",
        "notes": "Hanya boleh dipasang oleh teknisi kelistrikan bersertifikat (SOP-05).",
    },
]


# ---------------------------------------------------------------------------
# Helper Resolusi & Respons Terstruktur
# ---------------------------------------------------------------------------

def _ok(data: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": True, "data": data}


def _err(code: str, message: str, hint: Optional[str] = None) -> Dict[str, Any]:
    return {
        "ok": False,
        "error": {"code": code, "message": message, "hint": hint or "Periksa argumen dan coba kembali."},
    }


def _resolve_location(raw: str) -> Optional[str]:
    """Cocokkan lokasi case-insensitive terhadap simpul graf kanonikal FITE."""
    cleaned = " ".join(raw.strip().split()).lower()
    for node in FITE_UNIFIED_GRAPH:
        if node.lower() == cleaned:
            return node
    return None


def _resolve_facility(raw: str) -> Optional[str]:
    """Cocokkan fasilitas case-insensitive terhadap FACILITY_SPECS."""
    cleaned = " ".join(raw.strip().split()).lower()
    for fac in FACILITY_SPECS:
        if fac.lower() == cleaned:
            return fac
    return None


# ---------------------------------------------------------------------------
# Skema Validasi Input Pydantic Ketat
# ---------------------------------------------------------------------------

class CheckTicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: Optional[str] = Field(
        default=None,
        description="ID tiket spesifik (mis. 'TK-020'). Kosongkan untuk daftar tiket.",
    )
    status: Optional[Literal["Reported", "Verified", "Assigned", "In Progress", "Resolved"]] = Field(
        default=None,
        description="Filter opsional berdasarkan status tiket.",
    )
    location: Optional[str] = Field(
        default=None,
        description="Filter opsional berdasarkan lokasi ruangan FITE.",
    )

    @field_validator("ticket_id")
    @classmethod
    def _clean_tid(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip().upper()
        if not s:
            raise ValueError("ticket_id tidak boleh berupa string kosong.")
        if not re.fullmatch(r"(?:TK|TKT)-\d{3}", s):
            raise ValueError("Format ticket_id harus TK-000 atau TKT-000.")
        return s


class CreateTicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: str = Field(..., min_length=2, description="Nama ruangan valid di gedung FITE (mis. 'Labkom 725', 'Kelas 711').")
    facility: str = Field(..., min_length=2, description="Jenis fasilitas (mis. 'Mati Listrik', 'Proyektor', 'AC', 'LAN', 'WiFi', 'PC', 'Idea Hub', 'Colokan', 'Keyboard', 'CCTV').")
    issue_description: str = Field(..., min_length=5, max_length=500, description="Deskripsi gejala kerusakan.")
    practicum_active: bool = Field(default=False, description="True jika sedang berlangsung praktikum/ujian aktif.")
    safety_hazard: bool = Field(default=False, description="True jika ada risiko keselamatan/korsleting mendesak.")

    @field_validator("location", "facility", "issue_description", mode="before")
    @classmethod
    def _strip_required_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class UpdateTicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(..., min_length=3, description="ID tiket yang akan diperbarui (mis. 'TK-020').")
    new_status: Literal["Reported", "Verified", "Assigned", "In Progress", "Resolved"] = Field(
        ..., description="Status tujuan: Reported, Verified, Assigned, In Progress, atau Resolved."
    )
    technician_id: Optional[str] = Field(
        default=None,
        description="ID teknisi yang ditugaskan (mis. 'TECH-01', 'TECH-02', 'TECH-03'). Wajib diperiksa kualifikasi SOP/K3.",
    )
    resolution_note: str = Field(default="", max_length=400, description="Catatan pemeriksaan atau penyelesaian.")

    @field_validator("ticket_id")
    @classmethod
    def _norm_tid(cls, v: str) -> str:
        normalized = v.strip().upper()
        if not re.fullmatch(r"(?:TK|TKT)-\d{3}", normalized):
            raise ValueError("Format ticket_id harus TK-000 atau TKT-000.")
        return normalized

    @field_validator("technician_id")
    @classmethod
    def _norm_tech(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        normalized = v.strip().upper()
        if not re.fullmatch(r"TECH-\d{2}", normalized):
            raise ValueError("Format technician_id harus TECH-00.")
        return normalized


class CheckTechEquipmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_filter: Optional[str] = Field(
        default=None,
        description="Filter opsional keahlian/fasilitas (mis. 'ELECTRICAL', 'NETWORK', 'AV', 'Proyektor').",
    )
    equipment_query: Optional[str] = Field(
        default=None,
        description="Kata kunci pencarian perangkat cadangan di gudang IT (mis. 'proyektor', 'hdmi', 'keyboard').",
    )

    @field_validator("skill_filter", "equipment_query", mode="before")
    @classmethod
    def _normalize_optional_text(cls, value: Any) -> Any:
        return value.strip() or None if isinstance(value, str) else value


class CalculateSLARouteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: str = Field(default="Posko Teknisi", description="Lokasi awal teknisi pada graf FITE.")
    destination: str = Field(..., min_length=2, description="Lokasi ruang tujuan perbaikan pada graf FITE.")
    urgency: Literal["kritis", "tinggi", "sedang", "rendah"] = Field(
        default="sedang",
        description="Tingkat urgensi tiket ('kritis', 'tinggi', 'sedang', 'rendah').",
    )

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def _strip_location(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("urgency", mode="before")
    @classmethod
    def _lower_urg(cls, v: str) -> str:
        return v.strip().lower() if isinstance(v, str) else v


class OptimizeScheduleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    algorithm: Literal["csp", "ga"] = Field(
        default="csp",
        description="Algoritma optimasi jadwal: 'csp' (AC-3 + Backtracking MRV/LCV) atau 'ga' (Memetic GA).",
    )


# ---------------------------------------------------------------------------
# Lapisan Basis Data Operasional SQLite Thread-Safe
# ---------------------------------------------------------------------------

class FacilityOpsStore:
    """Penyimpanan operasional tiket & teknisi FITE berbasis SQLite."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self._db_path = str(db_path)
        self._lock = threading.RLock()
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_if_empty()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    location TEXT NOT NULL,
                    facility TEXT NOT NULL,
                    issue_description TEXT NOT NULL,
                    request_time TEXT NOT NULL,
                    urgency TEXT NOT NULL,
                    sla_hours INTEGER NOT NULL,
                    estimated_duration_minutes INTEGER NOT NULL,
                    required_skill TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Verified',
                    assigned_tech_id TEXT,
                    resolution_note TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS technicians (
                    tech_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    skills TEXT NOT NULL,
                    base_location TEXT NOT NULL,
                    max_work_minutes INTEGER NOT NULL
                );
                """
            )
            self._conn.commit()

    def _seed_if_empty(self) -> None:
        with self._lock:
            cnt = self._conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            if cnt == 0:
                for t in get_official_milestone2_tickets():
                    self._conn.execute(
                        """
                        INSERT INTO tickets (
                            ticket_id, location, facility, issue_description,
                            request_time, urgency, sla_hours, estimated_duration_minutes,
                            required_skill, status, assigned_tech_id, resolution_note, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            t.ticket_id,
                            t.location,
                            t.facility,
                            t.issue_description,
                            t.request_time.isoformat(timespec="minutes"),
                            t.urgency.value,
                            t.sla_hours,
                            t.estimated_duration_minutes,
                            t.required_skill.name,
                            "Verified",
                            None,
                            "",
                            t.request_time.isoformat(timespec="minutes"),
                        ),
                    )
            tcnt = self._conn.execute("SELECT COUNT(*) FROM technicians").fetchone()[0]
            if tcnt == 0:
                for tech in get_default_technicians():
                    skills_csv = ",".join(sorted(s.name for s in tech.skills))
                    self._conn.execute(
                        """
                        INSERT INTO technicians (tech_id, name, skills, base_location, max_work_minutes)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (tech.tech_id, tech.name, skills_csv, tech.base_location, tech.max_work_minutes),
                    )
            self._conn.commit()

    def reset(self) -> None:
        """Reset database ke kondisi awal 10 tiket resmi dan 3 teknisi FITE."""
        with self._lock:
            self._conn.execute("DELETE FROM tickets")
            self._conn.execute("DELETE FROM technicians")
            self._conn.commit()
            self._seed_if_empty()

    def _row_to_ticket_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        req_dt = datetime.fromisoformat(row["request_time"])
        deadline_dt = req_dt + timedelta(hours=int(row["sla_hours"]))
        return {
            "ticket_id": row["ticket_id"],
            "location": row["location"],
            "facility": row["facility"],
            "issue_description": row["issue_description"],
            "request_time": row["request_time"],
            "urgency": row["urgency"],
            "sla_hours": int(row["sla_hours"]),
            "deadline": deadline_dt.isoformat(timespec="minutes"),
            "estimated_duration_minutes": int(row["estimated_duration_minutes"]),
            "required_skill": row["required_skill"],
            "status": row["status"],
            "assigned_tech_id": row["assigned_tech_id"],
            "resolution_note": row["resolution_note"] or "",
            "updated_at": row["updated_at"],
        }

    def get_technicians(self) -> List[Technician]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM technicians ORDER BY tech_id").fetchall()
        result: List[Technician] = []
        for r in rows:
            skills = {SkillCategory[s] for s in r["skills"].split(",") if s}
            result.append(
                Technician(
                    tech_id=r["tech_id"],
                    name=r["name"],
                    skills=skills,
                    base_location=r["base_location"],
                    max_work_minutes=int(r["max_work_minutes"]),
                )
            )
        return result

    def list_tickets(
        self,
        ticket_id: Optional[str] = None,
        status: Optional[str] = None,
        location: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if ticket_id is not None:
            clauses.append("ticket_id = ?")
            params.append(ticket_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if location is not None:
            clauses.append("LOWER(location) = LOWER(?)")
            params.append(location)
        sql = "SELECT * FROM tickets"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY request_time ASC, ticket_id ASC"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_ticket_dict(r) for r in rows]

    def all_ticket_ids(self) -> List[str]:
        with self._lock:
            rows = self._conn.execute("SELECT ticket_id FROM tickets ORDER BY ticket_id").fetchall()
        return [r["ticket_id"] for r in rows]

    def find_active_duplicate(self, location: str, facility: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM tickets
                WHERE LOWER(location) = LOWER(?) AND LOWER(facility) = LOWER(?) AND status != 'Resolved'
                LIMIT 1
                """,
                (location, facility),
            ).fetchone()
        return self._row_to_ticket_dict(row) if row else None

    def next_ticket_id(self) -> str:
        with self._lock:
            rows = self._conn.execute("SELECT ticket_id FROM tickets").fetchall()
        nums: List[int] = []
        for r in rows:
            parts = str(r["ticket_id"]).split("-")
            if len(parts) == 2 and parts[1].isdigit():
                nums.append(int(parts[1]))
        nxt = (max(nums) + 1) if nums else 27
        return f"TK-{nxt:03d}"

    def insert_ticket(self, ticket: MaintenanceTicket, status: str = "Verified") -> Dict[str, Any]:
        with self._lock:
            now_iso = datetime.now().isoformat(timespec="minutes")
            self._conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, location, facility, issue_description,
                    request_time, urgency, sla_hours, estimated_duration_minutes,
                    required_skill, status, assigned_tech_id, resolution_note, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket.ticket_id,
                    ticket.location,
                    ticket.facility,
                    ticket.issue_description,
                    ticket.request_time.isoformat(timespec="minutes"),
                    ticket.urgency.value,
                    ticket.sla_hours,
                    ticket.estimated_duration_minutes,
                    ticket.required_skill.name,
                    status,
                    None,
                    "",
                    now_iso,
                ),
            )
            self._conn.commit()
            return self.list_tickets(ticket_id=ticket.ticket_id)[0]

    def update_ticket(
        self,
        ticket_id: str,
        new_status: str,
        technician_id: Optional[str],
        resolution_note: str,
    ) -> Dict[str, Any]:
        with self._lock:
            now_iso = datetime.now().isoformat(timespec="minutes")
            self._conn.execute(
                """
                UPDATE tickets
                SET status = ?, assigned_tech_id = COALESCE(?, assigned_tech_id),
                    resolution_note = CASE WHEN ? != '' THEN ? ELSE resolution_note END,
                    updated_at = ?
                WHERE ticket_id = ?
                """,
                (new_status, technician_id, resolution_note, resolution_note, now_iso, ticket_id),
            )
            self._conn.commit()
            return self.list_tickets(ticket_id=ticket_id)[0]

    def active_maintenance_tickets(self) -> List[MaintenanceTicket]:
        rows = [t for t in self.list_tickets() if t["status"] != "Resolved"]
        return [self.dict_to_model(r) for r in rows]

    @staticmethod
    def dict_to_model(r: Dict[str, Any]) -> MaintenanceTicket:
        return MaintenanceTicket(
            ticket_id=r["ticket_id"],
            location=r["location"],
            facility=r["facility"],
            issue_description=r["issue_description"],
            request_time=datetime.fromisoformat(r["request_time"]),
            urgency=UrgencyLevel.from_str(r["urgency"]),
            sla_hours=int(r["sla_hours"]),
            estimated_duration_minutes=int(r["estimated_duration_minutes"]),
            required_skill=SkillCategory[r["required_skill"]],
        )


# Store global default yang dapat di-override saat pengujian
_DEFAULT_STORE: Optional[FacilityOpsStore] = None


def get_ops_store() -> FacilityOpsStore:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = FacilityOpsStore()
    return _DEFAULT_STORE


def set_ops_store(store: FacilityOpsStore) -> None:
    global _DEFAULT_STORE
    _DEFAULT_STORE = store


# ---------------------------------------------------------------------------
# FastMCP Server & Definisi Alat Operasional FITE
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="del-maintops-mcp",
    instructions=(
        "Server MCP operasional fasilitas FITE Institut Teknologi Del. "
        "Menyediakan akses tervalidasi untuk cek/buat/update tiket, cek teknisi & inventaris, "
        "perhitungan rute A*/UCS & SLA, serta optimasi penjadwalan CSP/GA."
    ),
)


@mcp.tool()
def check_ticket_status(
    ticket_id: Optional[str] = None,
    status: Optional[str] = None,
    location: Optional[str] = None,
) -> Dict[str, Any]:
    """Memeriksa status satu tiket spesifik (mis. 'TK-020') atau daftar tiket berdasarkan filter status/lokasi."""
    try:
        args = CheckTicketInput(ticket_id=ticket_id, status=status, location=location)
    except ValidationError as exc:
        return _err(
            "VALIDATION_ERROR",
            f"Argumen check_ticket_status tidak valid: {exc.errors()[0]['msg']}",
            hint=f"Status yang valid: {', '.join(VALID_STATUSES)}. Contoh ticket_id: 'TK-020'.",
        )

    try:
        store = get_ops_store()
        resolved_loc: Optional[str] = None
        if args.location is not None:
            resolved_loc = _resolve_location(args.location)
            if resolved_loc is None:
                return _err(
                    "INVALID_LOCATION",
                    f"Lokasi '{args.location}' tidak ada pada topologi Gedung FITE.",
                    hint=f"Lokasi valid: {', '.join(sorted(FITE_UNIFIED_GRAPH.keys()))}.",
                )

        tickets = store.list_tickets(
            ticket_id=args.ticket_id,
            status=args.status,
            location=resolved_loc,
        )
        if args.ticket_id and not tickets:
            return _err(
                "TICKET_NOT_FOUND",
                f"Tiket '{args.ticket_id}' tidak ditemukan di sistem.",
                hint=f"Tiket yang tersedia: {', '.join(store.all_ticket_ids())}.",
            )
        return _ok({"count": len(tickets), "tickets": tickets})
    except Exception:  # noqa: BLE001
        logger.exception("Gagal pada check_ticket_status")
        return _err("INTERNAL_ERROR", "Terjadi kesalahan internal saat memeriksa tiket.")


@mcp.tool()
def create_maintenance_ticket(
    location: str,
    facility: str,
    issue_description: str,
    practicum_active: bool = False,
    safety_hazard: bool = False,
) -> Dict[str, Any]:
    """Membuat tiket laporan kerusakan fasilitas FITE baru dengan validasi lokasi, deteksi duplikasi, dan penetapan SLA otomatis."""
    try:
        args = CreateTicketInput(
            location=location,
            facility=facility,
            issue_description=issue_description,
            practicum_active=practicum_active,
            safety_hazard=safety_hazard,
        )
    except ValidationError as exc:
        return _err(
            "VALIDATION_ERROR",
            f"Argumen create_maintenance_ticket tidak valid: {exc.errors()[0]['msg']}",
            hint=(
                f"Lokasi valid: {', '.join(sorted(FITE_UNIFIED_GRAPH.keys()))}. "
                f"Fasilitas valid: {', '.join(FACILITY_SPECS.keys())}."
            ),
        )

    try:
        canonical_loc = _resolve_location(args.location)
        if canonical_loc is None:
            return _err(
                "INVALID_LOCATION",
                f"Lokasi '{args.location}' tidak terdaftar pada gedung FITE.",
                hint=f"Gunakan salah satu lokasi valid: {', '.join(sorted(FITE_UNIFIED_GRAPH.keys()))}.",
            )

        canonical_fac = _resolve_facility(args.facility)
        if canonical_fac is None:
            return _err(
                "INVALID_FACILITY",
                f"Fasilitas '{args.facility}' tidak dikenali pada katalog FITE.",
                hint=f"Fasilitas valid: {', '.join(FACILITY_SPECS.keys())}.",
            )

        store = get_ops_store()
        dup = store.find_active_duplicate(canonical_loc, canonical_fac)
        if dup is not None:
            return _ok({
                "created": False,
                "duplicate_detected": True,
                "message": (
                    f"Laporan serupa sudah aktif pada tiket {dup['ticket_id']} "
                    f"(status: {dup['status']}). Laporan digabung tanpa membuat antrean ganda."
                ),
                "ticket": dup,
            })

        spec = FACILITY_SPECS[canonical_fac]
        sop_id = detect_category(f"{canonical_fac} {args.issue_description}")
        if sop_id is not None:
            urg_str = classify_urgency(
                sop_id,
                practicum_active=args.practicum_active,
                exam_or_temperature_sensitive=args.practicum_active,
                safety_hazard=args.safety_hazard,
            )
            urgency = UrgencyLevel.from_str(urg_str)
        else:
            urgency = spec["default_urgency"]

        if args.safety_hazard and urgency.priority_rank < UrgencyLevel.TINGGI.priority_rank:
            urgency = UrgencyLevel.TINGGI

        new_id = store.next_ticket_id()
        ticket = MaintenanceTicket(
            ticket_id=new_id,
            location=canonical_loc,
            facility=canonical_fac,
            issue_description=args.issue_description.strip(),
            request_time=datetime.now().replace(second=0, microsecond=0),
            urgency=urgency,
            sla_hours=urgency.default_sla_hours,
            estimated_duration_minutes=int(spec["est_duration_minutes"]),
            required_skill=spec["skill"],
        )
        saved = store.insert_ticket(ticket, status="Verified")
        route_path, route_cost = a_star_search(FITE_UNIFIED_GRAPH, "Posko Teknisi", canonical_loc)

        return _ok({
            "created": True,
            "duplicate_detected": False,
            "ticket": saved,
            "recommended_route_from_posko": route_path,
            "estimated_travel_minutes": route_cost,
        })
    except Exception:  # noqa: BLE001
        logger.exception("Gagal pada create_maintenance_ticket")
        return _err("INTERNAL_ERROR", "Gagal membuat tiket baru karena kesalahan internal.")


@mcp.tool()
def update_ticket_status(
    ticket_id: str,
    new_status: str,
    technician_id: Optional[str] = None,
    resolution_note: str = "",
) -> Dict[str, Any]:
    """Memperbarui status tiket dan/atau menugaskan teknisi dengan penegakan kualifikasi SOP & K3 FITE."""
    try:
        args = UpdateTicketInput(
            ticket_id=ticket_id,
            new_status=new_status,
            technician_id=technician_id,
            resolution_note=resolution_note,
        )
    except ValidationError as exc:
        return _err(
            "VALIDATION_ERROR",
            f"Argumen update_ticket_status tidak valid: {exc.errors()[0]['msg']}",
            hint=f"Status valid: {', '.join(VALID_STATUSES)}.",
        )

    try:
        store = get_ops_store()
        found = store.list_tickets(ticket_id=args.ticket_id)
        if not found:
            return _err(
                "TICKET_NOT_FOUND",
                f"Tiket '{args.ticket_id}' tidak ditemukan.",
                hint=f"Tiket yang tersedia: {', '.join(store.all_ticket_ids())}.",
            )
        current = found[0]
        cur_status = current["status"]
        allowed_next = VALID_STATUS_TRANSITIONS.get(cur_status, ())
        if args.new_status not in allowed_next:
            return _err(
                "INVALID_STATUS_TRANSITION",
                f"Transisi status '{cur_status}' -> '{args.new_status}' tidak diperbolehkan.",
                hint=f"Status tujuan yang valid dari '{cur_status}': {', '.join(allowed_next)}.",
            )

        if args.technician_id is not None:
            techs = {t.tech_id: t for t in store.get_technicians()}
            if args.technician_id not in techs:
                return _err(
                    "TECHNICIAN_NOT_FOUND",
                    f"Teknisi '{args.technician_id}' tidak terdaftar.",
                    hint=f"ID teknisi valid: {', '.join(sorted(techs.keys()))}.",
                )
            tech = techs[args.technician_id]
            ticket_model = store.dict_to_model(current)
            if not ticket_model.is_compatible_technician(tech):
                compatible_ids = [
                    tid for tid, candidate in techs.items()
                    if ticket_model.is_compatible_technician(candidate)
                ]
                return _err(
                    "QUALIFICATION_VIOLATION",
                    (
                        f"Pelanggaran SOP/K3: Teknisi {tech.name} ({tech.tech_id}) "
                        f"tidak memiliki keahlian untuk {ticket_model.facility} "
                        f"(butuh {ticket_model.required_skill.value})."
                    ),
                    hint=f"Teknisi yang memenuhi syarat: {', '.join(compatible_ids)}.",
                )

        updated = store.update_ticket(
            ticket_id=args.ticket_id,
            new_status=args.new_status,
            technician_id=args.technician_id,
            resolution_note=args.resolution_note.strip(),
        )
        return _ok({"previous_status": cur_status, "ticket": updated})
    except Exception:  # noqa: BLE001
        logger.exception("Gagal pada update_ticket_status")
        return _err("INTERNAL_ERROR", "Gagal memperbarui tiket karena kesalahan internal.")


@mcp.tool()
def check_technician_and_equipment(
    skill_filter: Optional[str] = None,
    equipment_query: Optional[str] = None,
) -> Dict[str, Any]:
    """Memeriksa ketersediaan teknisi FITE (keahlian & sisa beban shift) serta stok perangkat cadangan di gudang IT."""
    try:
        args = CheckTechEquipmentInput(skill_filter=skill_filter, equipment_query=equipment_query)
    except ValidationError as exc:
        return _err("VALIDATION_ERROR", f"Argumen tidak valid: {exc.errors()[0]['msg']}")

    try:
        store = get_ops_store()
        active_tickets = store.list_tickets()
        assigned_load: Dict[str, int] = {}
        for t in active_tickets:
            if t["status"] != "Resolved" and t["assigned_tech_id"]:
                tid = t["assigned_tech_id"]
                assigned_load[tid] = assigned_load.get(tid, 0) + int(t["estimated_duration_minutes"])

        tech_rows: List[Dict[str, Any]] = []
        filter_norm = args.skill_filter.strip().lower() if args.skill_filter else None

        for tech in store.get_technicians():
            skills_list = sorted(s.name for s in tech.skills)
            skills_desc = [s.value for s in tech.skills]
            if filter_norm:
                match_skill = any(
                    filter_norm in s.name.lower() or filter_norm in s.value.lower()
                    for s in tech.skills
                )
                fac_match = _resolve_facility(args.skill_filter or "")
                match_fac = fac_match is not None and (
                    FACILITY_SPECS[fac_match]["skill"] in tech.skills
                )
                if not (match_skill or match_fac):
                    continue
            used = assigned_load.get(tech.tech_id, 0)
            tech_rows.append({
                "tech_id": tech.tech_id,
                "name": tech.name,
                "skills": skills_list,
                "skills_description": skills_desc,
                "base_location": tech.base_location,
                "max_work_minutes": tech.max_work_minutes,
                "assigned_active_minutes": used,
                "remaining_capacity_minutes": max(0, tech.max_work_minutes - used),
            })

        eq_rows = list(EQUIPMENT_INVENTORY)
        if args.equipment_query:
            q = args.equipment_query.strip().lower()
            eq_rows = [
                item for item in EQUIPMENT_INVENTORY
                if q in item["name"].lower()
                or q in item["category"].lower()
                or q in item["notes"].lower()
            ]

        return _ok({"technicians": tech_rows, "spare_equipment": eq_rows})
    except Exception:  # noqa: BLE001
        logger.exception("Gagal pada check_technician_and_equipment")
        return _err("INTERNAL_ERROR", "Gagal memeriksa teknisi/inventaris karena kesalahan internal.")


@mcp.tool()
def calculate_sla_and_route(
    origin: str = "Posko Teknisi",
    destination: str = "",
    urgency: str = "sedang",
) -> Dict[str, Any]:
    """Menghitung rute tercepat antar ruang FITE menggunakan A* & UCS serta menghitung target SLA."""
    try:
        args = CalculateSLARouteInput(origin=origin, destination=destination, urgency=urgency)
    except ValidationError as exc:
        return _err(
            "VALIDATION_ERROR",
            f"Argumen calculate_sla_and_route tidak valid: {exc.errors()[0]['msg']}",
            hint=(
                f"Urgensi valid: kritis, tinggi, sedang, rendah. "
                f"Lokasi valid: {', '.join(sorted(FITE_UNIFIED_GRAPH.keys()))}."
            ),
        )

    try:
        src = _resolve_location(args.origin)
        dst = _resolve_location(args.destination)
        if src is None or dst is None:
            missing = args.origin if src is None else args.destination
            return _err(
                "INVALID_LOCATION",
                f"Lokasi '{missing}' tidak ditemukan pada topologi gedung FITE.",
                hint=f"Lokasi valid: {', '.join(sorted(FITE_UNIFIED_GRAPH.keys()))}.",
            )

        astar_path, astar_cost = a_star_search(FITE_UNIFIED_GRAPH, src, dst)
        ucs_path, ucs_cost = uniform_cost_search(FITE_UNIFIED_GRAPH, src, dst)
        urg_enum = UrgencyLevel.from_str(args.urgency)
        now = datetime.now().replace(second=0, microsecond=0)
        sla_hours = urg_enum.default_sla_hours
        deadline = now + timedelta(hours=sla_hours)

        return _ok({
            "origin": src,
            "destination": dst,
            "astar_route": astar_path,
            "ucs_route": ucs_path,
            "travel_time_minutes": astar_cost,
            "optimal_verified": astar_cost == ucs_cost,
            "urgency": urg_enum.value,
            "sla_hours": sla_hours,
            "estimated_arrival": (now + timedelta(minutes=int(astar_cost))).isoformat(timespec="minutes"),
            "sla_deadline_from_now": deadline.isoformat(timespec="minutes"),
        })
    except Exception:  # noqa: BLE001
        logger.exception("Gagal pada calculate_sla_and_route")
        return _err("INTERNAL_ERROR", "Gagal menghitung rute/SLA karena kesalahan internal.")


@mcp.tool()
def optimize_maintenance_schedule(algorithm: str = "csp") -> Dict[str, Any]:
    """Menjalankan solver penjadwalan multi-teknisi (CSP AC-3 atau Memetic GA) untuk seluruh tiket aktif."""
    try:
        args = OptimizeScheduleInput(algorithm=algorithm.lower().strip() if isinstance(algorithm, str) else algorithm)
    except ValidationError as exc:
        return _err(
            "VALIDATION_ERROR",
            f"Argumen optimize_maintenance_schedule tidak valid: {exc.errors()[0]['msg']}",
            hint="Gunakan algorithm='csp' atau algorithm='ga'.",
        )

    try:
        store = get_ops_store()
        active_tickets = store.active_maintenance_tickets()
        technicians = store.get_technicians()
        if not active_tickets:
            return _ok({"message": "Tidak ada tiket aktif yang perlu dijadwalkan.", "assignments": []})

        sol = solve_maintenance_schedule(
            tickets=active_tickets,
            technicians=technicians,
            algorithm=args.algorithm,
        )
        return _ok({
            "algorithm": sol.algorithm_name,
            "is_valid": sol.is_valid,
            "ticket_count": len(active_tickets),
            "computation_time_ms": round(sol.computation_time_ms, 3),
            "total_travel_time_minutes": sol.total_travel_time_minutes,
            "total_lateness_minutes": sol.total_lateness_minutes,
            "total_makespan_minutes": sol.total_makespan_minutes,
            "total_penalty": round(sol.total_penalty, 2),
            "violations": sol.violations,
            "assignments": [
                {
                    "ticket_id": a.ticket.ticket_id,
                    "urgency": a.ticket.urgency.value,
                    "facility": a.ticket.facility,
                    "location": a.ticket.location,
                    "technician_id": a.technician.tech_id,
                    "technician_name": a.technician.name,
                    "start_time": a.start_time.strftime("%Y-%m-%d %H:%M"),
                    "finish_time": a.finish_time.strftime("%Y-%m-%d %H:%M"),
                    "travel_time_minutes": a.travel_time_minutes,
                    "sla_violated": a.sla_violated,
                }
                for a in sol.assignments
            ],
        })
    except Exception:  # noqa: BLE001
        logger.exception("Gagal pada optimize_maintenance_schedule")
        return _err("INTERNAL_ERROR", "Gagal mengoptimalkan jadwal karena kesalahan internal.")


def _enforce_strict_fastmcp_input_schemas() -> None:
    """Make FastMCP's generated argument models reject undeclared properties.

    FastMCP builds an argument model from each Python signature and defaults it to
    ``extra='ignore'``. That would silently drop hallucinated tool arguments before
    our explicit Pydantic input models can validate them.
    """
    for tool in mcp._tool_manager.list_tools():
        argument_model = tool.fn_metadata.arg_model
        argument_model.model_config = {**argument_model.model_config, "extra": "forbid"}
        argument_model.model_rebuild(force=True)
        tool.parameters = argument_model.model_json_schema(by_alias=True)

        original_validate = tool.fn_metadata.call_fn_with_arg_validation

        async def validate_and_call(fn, fn_is_async, arguments, injected, *, _original=original_validate):
            try:
                return await _original(fn, fn_is_async, arguments, injected)
            except ValidationError as exc:
                first_error = exc.errors(include_input=False)[0]["msg"]
                return _err(
                    "VALIDATION_ERROR",
                    f"Argumen tool tidak valid: {first_error}",
                    hint="Periksa nama properti, tipe, format, dan nilai argumen.",
                )

        object.__setattr__(tool.fn_metadata, "call_fn_with_arg_validation", validate_and_call)


_enforce_strict_fastmcp_input_schemas()


if __name__ == "__main__":
    mcp.run()
