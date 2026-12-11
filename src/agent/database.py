"""
Del-MaintOps Copilot - Basis Data Operasional SQLite (Milestone 4)
------------------------------------------------------------------
Menyediakan lapisan persistensi relasional SQLite untuk:
1. Tiket pemeliharaan fasilitas FITE IT Del (di-seed dari 10 tiket resmi Milestone 2).
2. Daftar teknisi bersertifikat beserta spesialisasi kompetensi K3/SOP (KB-14).
3. Inventaris perangkat cadangan & suku cadang Gudang IT/Sarpras FITE (KB-13).
4. Jejak audit perubahan status tiket (ticket_logs sesuai KB-15).

Seluruh operasi query menggunakan parameterized SQL (?) untuk keamanan penuh.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from core.models import (
    FACILITY_SPECS,
    MaintenanceTicket,
    SkillCategory,
    Technician,
    UrgencyLevel,
)
from knowledge.data_loader import (
    get_default_technicians,
    get_official_milestone2_tickets,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = _REPO_ROOT / "data" / "maintops.db"

VALID_TICKET_STATUSES = (
    "Reported",
    "Verified",
    "Assigned",
    "In Progress",
    "Resolved",
)

# Status awal realistis untuk 10 tiket resmi agar skenario operasional kaya
_SEED_STATUS_OVERRIDES: Dict[str, Tuple[str, Optional[str], str]] = {
    "TK-020": ("In Progress", "TECH-01", "MCB utama telah diturunkan; teknisi listrik sedang cek panel."),
    "TK-017": ("Assigned", "TECH-03", "Ditugaskan ke Togu; proyektor portabel cadangan disiapkan."),
    "TK-022": ("Verified", None, "Terverifikasi oleh petugas piket lantai 1."),
    "TK-018": ("Assigned", "TECH-02", "Ditugaskan ke Roy untuk pengecekan OS Labkom 714."),
    "TK-023": ("Verified", None, "AC dimatikan sementara sesuai K3 KB-10; menunggu teknisi HVAC."),
    "TK-021": ("Reported", None, "Menunggu verifikasi jumlah port switch terdampak."),
    "TK-024": ("Reported", None, "Dilaporkan oleh mahasiswa di Kelas 721."),
    "TK-019": ("Reported", None, "Laporan minor colokan kendor."),
    "TK-025": ("Reported", None, "Butuh penggantian keyboard cadangan dari Gudang IT."),
    "TK-026": ("Resolved", "TECH-02", "Sudut lensa dikalibrasi dan rekaman NVR terkonfirmasi normal."),
}

# Inventaris Gudang IT & Sarpras FITE IT Del sesuai KB-13
_SEED_SPARE_PARTS: List[Dict[str, Any]] = [
    {
        "part_id": "PART-PRJ-01",
        "name": "Proyektor Portabel Cadangan",
        "category": "Audio-Visual",
        "stock_qty": 2,
        "min_threshold": 1,
        "location": "Gudang IT FITE",
        "notes": "Solusi sementara KBM saat proyektor utama mati atau menunggu penggantian lampu (KB-13).",
    },
    {
        "part_id": "PART-LMP-01",
        "name": "Lampu Proyektor Epson EB-X500",
        "category": "Audio-Visual",
        "stock_qty": 0,
        "min_threshold": 1,
        "location": "Gudang Sarpras FITE",
        "notes": "Stok habis; pengadaan memerlukan eskalasi ke staf sarana/vendor resmi (KB-13).",
    },
    {
        "part_id": "PART-KBD-01",
        "name": "Keyboard USB Cadangan",
        "category": "Periferal Labkom",
        "stock_qty": 6,
        "min_threshold": 2,
        "location": "Gudang IT FITE",
        "notes": "Penggantian langsung plug-and-play setelah cek port USB CPU normal (KB-13).",
    },
    {
        "part_id": "PART-MSE-01",
        "name": "Mouse Optik USB Cadangan",
        "category": "Periferal Labkom",
        "stock_qty": 5,
        "min_threshold": 2,
        "location": "Gudang IT FITE",
        "notes": "Penggantian langsung plug-and-play untuk periferal lab rusak fisik (KB-13).",
    },
    {
        "part_id": "PART-WB-01",
        "name": "Papan Tulis Manual Portabel",
        "category": "Audio-Visual",
        "stock_qty": 2,
        "min_threshold": 1,
        "location": "Gudang Sarpras FITE",
        "notes": "Alternatif sementara saat Idea Hub tidak dapat digunakan (KB-13).",
    },
    {
        "part_id": "PART-LAN-01",
        "name": "Kabel Patch Cord LAN Cat6 + RJ-45",
        "category": "Jaringan",
        "stock_qty": 15,
        "min_threshold": 5,
        "location": "Gudang IT FITE",
        "notes": "Untuk perbaikan koneksi LAN meja labkom atau penggantian patch cord putus (SOP-03).",
    },
    {
        "part_id": "PART-MCB-01",
        "name": "Modul Stop Kontak & Sekring Panel 16A",
        "category": "Kelistrikan",
        "stock_qty": 4,
        "min_threshold": 2,
        "location": "Gudang Sarpras FITE",
        "notes": "Hanya boleh dipasang oleh teknisi bersertifikat kelistrikan disertai uji multitester (KB-10).",
    },
    {
        "part_id": "PART-PC-01",
        "name": "Modul RAM DDR4 8GB / PSU 450W",
        "category": "Komputasi",
        "stock_qty": 1,
        "min_threshold": 2,
        "location": "Gudang IT FITE",
        "notes": "Stok menipis. PC menunggu komponen ini wajib diberi label isolasi merah (KB-13).",
    },
]


def _compute_stock_status(stock_qty: int, min_threshold: int) -> str:
    if stock_qty <= 0:
        return "Habis"
    if stock_qty <= min_threshold:
        return "Stok Menipis"
    return "Tersedia"


class MaintOpsDatabase:
    """Manajer basis data SQLite persisten untuk Del-MaintOps Copilot."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH, *, auto_init: bool = True) -> None:
        path = Path(db_path)
        if str(db_path) != ":memory:" and not path.is_absolute():
            path = _REPO_ROOT / path
        self.db_path = path
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if auto_init:
            self.init_db(reset=False)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self, *, reset: bool = False) -> None:
        """Membuat skema tabel dan melakukan seeding awal jika kosong atau reset=True."""
        with self._connect() as conn:
            if reset:
                conn.executescript(
                    """
                    DROP TABLE IF EXISTS ticket_logs;
                    DROP TABLE IF EXISTS tickets;
                    DROP TABLE IF EXISTS technicians;
                    DROP TABLE IF EXISTS spare_parts;
                    """
                )

            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS technicians (
                    tech_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    skills_json TEXT NOT NULL,
                    base_location TEXT NOT NULL,
                    shift_start_minute INTEGER NOT NULL,
                    shift_end_minute INTEGER NOT NULL,
                    max_work_minutes INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    location TEXT NOT NULL,
                    facility TEXT NOT NULL,
                    issue_description TEXT NOT NULL,
                    urgency TEXT NOT NULL,
                    sla_hours INTEGER NOT NULL,
                    estimated_duration_minutes INTEGER NOT NULL,
                    required_skill TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assigned_tech_id TEXT NULL REFERENCES technicians(tech_id),
                    request_time TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS spare_parts (
                    part_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    stock_qty INTEGER NOT NULL,
                    min_threshold INTEGER NOT NULL,
                    location TEXT NOT NULL,
                    unit_status TEXT NOT NULL,
                    notes TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ticket_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id TEXT NOT NULL REFERENCES tickets(ticket_id) ON DELETE CASCADE,
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

            existing_techs = conn.execute("SELECT COUNT(*) FROM technicians").fetchone()[0]
            if existing_techs == 0:
                self._seed_technicians(conn)

            existing_tickets = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            if existing_tickets == 0:
                self._seed_tickets(conn)

            existing_parts = conn.execute("SELECT COUNT(*) FROM spare_parts").fetchone()[0]
            if existing_parts == 0:
                self._seed_spare_parts(conn)

    def _seed_technicians(self, conn: sqlite3.Connection) -> None:
        for tech in get_default_technicians():
            conn.execute(
                """
                INSERT INTO technicians (
                    tech_id, name, skills_json, base_location,
                    shift_start_minute, shift_end_minute, max_work_minutes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tech.tech_id,
                    tech.name,
                    json.dumps(sorted(s.value for s in tech.skills), ensure_ascii=False),
                    tech.base_location,
                    tech.shift_start_minute,
                    tech.shift_end_minute,
                    tech.max_work_minutes,
                ),
            )

    def _seed_tickets(self, conn: sqlite3.Connection) -> None:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        for ticket in get_official_milestone2_tickets():
            status, tech_id, note = _SEED_STATUS_OVERRIDES.get(
                ticket.ticket_id, ("Reported", None, "")
            )
            req_str = ticket.request_time.strftime("%Y-%m-%d %H:%M")
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, location, facility, issue_description, urgency,
                    sla_hours, estimated_duration_minutes, required_skill,
                    status, assigned_tech_id, request_time, updated_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket.ticket_id,
                    ticket.location,
                    ticket.facility,
                    ticket.issue_description,
                    ticket.urgency.value,
                    ticket.sla_hours,
                    ticket.estimated_duration_minutes,
                    ticket.required_skill.value,
                    status,
                    tech_id,
                    req_str,
                    now_str,
                    note,
                ),
            )
            conn.execute(
                """
                INSERT INTO ticket_logs (ticket_id, action, detail, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    ticket.ticket_id,
                    f"SEED_{status.upper().replace(' ', '_')}",
                    note or "Tiket awal dimuat dari dataset resmi Milestone 2.",
                    req_str,
                ),
            )

    def _seed_spare_parts(self, conn: sqlite3.Connection) -> None:
        for part in _SEED_SPARE_PARTS:
            unit_status = _compute_stock_status(part["stock_qty"], part["min_threshold"])
            conn.execute(
                """
                INSERT INTO spare_parts (
                    part_id, name, category, stock_qty, min_threshold,
                    location, unit_status, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    part["part_id"],
                    part["name"],
                    part["category"],
                    part["stock_qty"],
                    part["min_threshold"],
                    part["location"],
                    unit_status,
                    part["notes"],
                ),
            )

    # -- Read Operations ------------------------------------------------------

    def list_technicians(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM technicians ORDER BY tech_id ASC").fetchall()
        result: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["skills"] = json.loads(item.pop("skills_json"))
            result.append(item)
        return result

    def get_technician(self, tech_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM technicians WHERE tech_id = ?",
                (tech_id,),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["skills"] = json.loads(item.pop("skills_json"))
        return item

    def list_tickets(
        self,
        *,
        location: Optional[str] = None,
        status: Optional[str] = None,
        urgency: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if location is not None:
            clauses.append("t.location = ?")
            params.append(location)
        if status is not None:
            clauses.append("t.status = ?")
            params.append(status)
        if urgency is not None:
            clauses.append("t.urgency = ?")
            params.append(urgency)

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT t.*, tech.name AS assigned_tech_name
            FROM tickets t
            LEFT JOIN technicians tech ON t.assigned_tech_id = tech.tech_id
            {where_sql}
            ORDER BY
                CASE t.urgency
                    WHEN 'kritis' THEN 1
                    WHEN 'tinggi' THEN 2
                    WHEN 'sedang' THEN 3
                    ELSE 4
                END ASC,
                t.request_time ASC,
                t.ticket_id ASC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT t.*, tech.name AS assigned_tech_name
                FROM tickets t
                LEFT JOIN technicians tech ON t.assigned_tech_id = tech.tech_id
                WHERE t.ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()
            if row is None:
                return None
            logs = conn.execute(
                """
                SELECT action, detail, created_at
                FROM ticket_logs
                WHERE ticket_id = ?
                ORDER BY log_id ASC
                """,
                (ticket_id,),
            ).fetchall()
        data = dict(row)
        data["logs"] = [dict(lg) for lg in logs]
        return data

    def list_spare_parts(
        self,
        *,
        item_keyword: Optional[str] = None,
        part_id: Optional[str] = None,
        only_available: bool = False,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if part_id is not None:
            clauses.append("part_id = ?")
            params.append(part_id)
        if item_keyword:
            kw = f"%{item_keyword.strip().lower()}%"
            clauses.append("(LOWER(name) LIKE ? OR LOWER(category) LIKE ? OR LOWER(notes) LIKE ?)")
            params.extend([kw, kw, kw])
        if only_available:
            clauses.append("stock_qty > 0")

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM spare_parts {where_sql} ORDER BY part_id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def find_duplicate_active_ticket(
        self, location: str, facility: str
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM tickets
                WHERE location = ?
                  AND LOWER(facility) = LOWER(?)
                  AND status != 'Resolved'
                ORDER BY request_time ASC
                LIMIT 1
                """,
                (location, facility),
            ).fetchone()
        return dict(row) if row is not None else None

    # -- Write Operations ----------------------------------------------------

    def _next_ticket_id(self, conn: sqlite3.Connection) -> str:
        rows = conn.execute("SELECT ticket_id FROM tickets").fetchall()
        max_num = 26
        for r in rows:
            tid = str(r["ticket_id"])
            parts = tid.split("-")
            if len(parts) == 2 and parts[1].isdigit():
                max_num = max(max_num, int(parts[1]))
        return f"TK-{max_num + 1:03d}"

    def create_ticket(
        self,
        *,
        location: str,
        facility: str,
        issue_description: str,
        urgency: UrgencyLevel,
        required_skill: SkillCategory,
        estimated_duration_minutes: int,
        note: str = "",
    ) -> Dict[str, Any]:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        with self._connect() as conn:
            tid = self._next_ticket_id(conn)
            sla_hours = urgency.default_sla_hours
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, location, facility, issue_description, urgency,
                    sla_hours, estimated_duration_minutes, required_skill,
                    status, assigned_tech_id, request_time, updated_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Verified', NULL, ?, ?, ?)
                """,
                (
                    tid,
                    location,
                    facility,
                    issue_description,
                    urgency.value,
                    sla_hours,
                    estimated_duration_minutes,
                    required_skill.value,
                    now_str,
                    now_str,
                    note or "Tiket dibuat dan diverifikasi otomatis oleh Del-MaintOps Copilot.",
                ),
            )
            conn.execute(
                """
                INSERT INTO ticket_logs (ticket_id, action, detail, created_at)
                VALUES (?, 'CREATED_AND_VERIFIED', ?, ?)
                """,
                (tid, f"Lokasi: {location}, Fasilitas: {facility}, Urgensi: {urgency.value}", now_str),
            )
        return self.get_ticket(tid)  # type: ignore[return-value]

    def assign_technician(
        self,
        *,
        ticket_id: str,
        tech_id: str,
        new_status: str = "Assigned",
    ) -> Dict[str, Any]:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tickets
                SET assigned_tech_id = ?, status = ?, updated_at = ?
                WHERE ticket_id = ?
                """,
                (tech_id, new_status, now_str, ticket_id),
            )
            conn.execute(
                """
                INSERT INTO ticket_logs (ticket_id, action, detail, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    f"ASSIGNED_{new_status.upper().replace(' ', '_')}",
                    f"Ditugaskan ke {tech_id} dengan status {new_status}.",
                    now_str,
                ),
            )
        return self.get_ticket(ticket_id)  # type: ignore[return-value]

    def update_ticket_status(
        self,
        *,
        ticket_id: str,
        new_status: str,
        verification_note: str = "",
    ) -> Dict[str, Any]:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tickets
                SET status = ?, updated_at = ?, notes = CASE WHEN ? != '' THEN ? ELSE notes END
                WHERE ticket_id = ?
                """,
                (new_status, now_str, verification_note, verification_note, ticket_id),
            )
            conn.execute(
                """
                INSERT INTO ticket_logs (ticket_id, action, detail, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    f"STATUS_{new_status.upper().replace(' ', '_')}",
                    verification_note or f"Status diperbarui menjadi {new_status}.",
                    now_str,
                ),
            )
        return self.get_ticket(ticket_id)  # type: ignore[return-value]

    # -- Conversion to M2 Domain Objects -------------------------------------

    def load_domain_entities(
        self, *, include_resolved: bool = False
    ) -> Tuple[List[MaintenanceTicket], List[Technician]]:
        """Memuat entitas MaintenanceTicket & Technician untuk CSP/GA Solver."""
        rows = self.list_tickets()
        if not include_resolved:
            rows = [r for r in rows if r["status"] != "Resolved"]

        skill_by_value = {s.value: s for s in SkillCategory}
        tickets: List[MaintenanceTicket] = []
        for r in rows:
            req_dt = datetime.strptime(r["request_time"], "%Y-%m-%d %H:%M")
            req_skill = skill_by_value.get(r["required_skill"], SkillCategory.GENERAL)
            tickets.append(
                MaintenanceTicket(
                    ticket_id=r["ticket_id"],
                    location=r["location"],
                    facility=r["facility"],
                    issue_description=r["issue_description"],
                    request_time=req_dt,
                    urgency=UrgencyLevel.from_str(r["urgency"]),
                    sla_hours=int(r["sla_hours"]),
                    estimated_duration_minutes=int(r["estimated_duration_minutes"]),
                    required_skill=req_skill,
                )
            )

        tech_rows = self.list_technicians()
        technicians: List[Technician] = []
        for tr in tech_rows:
            skills = {skill_by_value[s] for s in tr["skills"] if s in skill_by_value}
            technicians.append(
                Technician(
                    tech_id=tr["tech_id"],
                    name=tr["name"],
                    skills=skills,
                    base_location=tr["base_location"],
                    shift_start_minute=int(tr["shift_start_minute"]),
                    shift_end_minute=int(tr["shift_end_minute"]),
                    max_work_minutes=int(tr["max_work_minutes"]),
                )
            )
        return tickets, technicians
