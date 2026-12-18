"""
Komponen kartu hasil terstruktur (HTML satu baris aman XSS) untuk Del-MaintOps Copilot.
Fungsi-fungsi di modul ini bersifat murni (tanpa state) dan memakai class CSS dari
`src/ui/theme.py` agar tetap lolos `sanitize_html=True` Gradio.
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional, Sequence

from mcp_server import VALID_STATUSES

_URGENCY_CLASS = {
    "kritis": "del-urg-kritis",
    "tinggi": "del-urg-tinggi",
    "sedang": "del-urg-sedang",
    "rendah": "del-urg-rendah",
}

_FRIENDLY_TOOL_LABELS = {
    "check_ticket_status": "Pemeriksaan Tiket",
    "create_maintenance_ticket": "Pembuatan Tiket",
    "update_ticket_status": "Pembaruan Status Tiket",
    "check_technician_and_equipment": "Pemeriksaan Teknisi & Stok",
    "calculate_sla_and_route": "Perhitungan Rute & SLA",
    "optimize_maintenance_schedule": "Optimasi Jadwal Teknisi",
    "search_sop_knowledge_base": "Pencarian SOP",
}


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _collapse_line(raw: str) -> str:
    return " ".join(line.strip() for line in raw.splitlines() if line.strip())


def render_ticket_card(
    ticket: Dict[str, Any],
    *,
    banner_text: str = "",
    banner_kind: str = "info",
    previous_status: str = "",
) -> str:
    """Merender kartu tiket terstruktur dengan badge urgensi dan stepper 5 status."""
    tid = _esc(ticket.get("ticket_id") or "-")
    loc = _esc(ticket.get("location") or "-")
    fac = _esc(ticket.get("facility") or "-")
    urg_raw = str(ticket.get("urgency") or "sedang").strip().lower()
    urg_cls = _URGENCY_CLASS.get(urg_raw, "del-urg-sedang")
    urg_lbl = _esc(urg_raw.capitalize())
    status_now = str(ticket.get("status") or "Reported").strip()
    sla_hours = ticket.get("sla_hours")
    deadline = _esc(ticket.get("deadline") or "-")
    tech = _esc(ticket.get("assigned_tech_id") or "Belum ditugaskan")
    desc = _esc(ticket.get("issue_description") or "")
    note = _esc(ticket.get("resolution_note") or "")

    banner_html = ""
    if banner_text:
        bcls = "del-card-banner-warn" if banner_kind == "warn" else "del-card-banner-ok"
        banner_html = f"<div class='del-card-banner {bcls}'>{_esc(banner_text)}</div>"

    try:
        active_idx = VALID_STATUSES.index(status_now)
    except ValueError:
        active_idx = 0

    step_nodes: List[str] = []
    for idx, st in enumerate(VALID_STATUSES):
        if idx < active_idx:
            scls = "is-done"
        elif idx == active_idx:
            scls = "is-active"
        else:
            scls = "is-pending"
        step_nodes.append(
            f"<div class='del-step-node {scls}'><span class='del-step-dot'></span>"
            f"<span class='del-step-lbl'>{_esc(st)}</span></div>"
        )
    stepper_html = "<div class='del-stepper'>" + "".join(step_nodes) + "</div>"

    prev_html = (
        f"<div class='del-card-sub'>Transisi: <span>{_esc(previous_status)}</span> → <strong>{_esc(status_now)}</strong></div>"
        if previous_status
        else ""
    )
    sla_txt = f"{_esc(sla_hours)} jam" if sla_hours is not None else "-"
    desc_html = f"<div class='del-card-note'><strong>Keluhan:</strong> {desc}</div>" if desc else ""
    note_html = f"<div class='del-card-note'><strong>Catatan:</strong> {note}</div>" if note else ""

    return _collapse_line(
        f"<div class='del-res-card del-card-ticket'>"
        f"{banner_html}"
        f"<div class='del-card-top'>"
        f"<div><span class='del-ticket-id'>{tid}</span> <span class='del-card-place'>{loc} · {fac}</span></div>"
        f"<span class='del-urg-pill {urg_cls}'>{urg_lbl}</span>"
        f"</div>"
        f"{prev_html}"
        f"{stepper_html}"
        f"<div class='del-card-meta'>"
        f"<span><strong>SLA:</strong> {sla_txt}</span>"
        f"<span><strong>Tenggat:</strong> {deadline}</span>"
        f"<span><strong>Teknisi:</strong> {tech}</span>"
        f"</div>"
        f"{desc_html}{note_html}"
        f"</div>"
    )


def render_route_card(route_data: Dict[str, Any]) -> str:
    """Merender kartu rute navigasi FITE dengan breadcrumb simpul & SLA."""
    nodes = (
        route_data.get("astar_route")
        or route_data.get("recommended_route_from_posko")
        or route_data.get("path")
        or []
    )
    if not nodes and route_data.get("origin") and route_data.get("destination"):
        nodes = [route_data.get("origin"), route_data.get("destination")]

    breadcrumb = " <span class='del-route-arrow'>→</span> ".join(
        f"<span class='del-route-node'>{_esc(n)}</span>" for n in nodes
    )
    travel = route_data.get("travel_time_minutes")
    if travel is None:
        travel = route_data.get("estimated_travel_minutes")
    travel_txt = f"{_esc(travel)} menit" if travel is not None else "-"
    arrival = _esc(route_data.get("estimated_arrival") or "")
    sla_hours = route_data.get("sla_hours")
    sla_deadline = _esc(route_data.get("sla_deadline_from_now") or "")
    optimal = bool(route_data.get("optimal_verified"))

    opt_badge = (
        "<span class='del-tag del-tag-ok'>Terverifikasi optimal</span>"
        if optimal
        else ""
    )
    extras: List[str] = [f"<span><strong>Waktu tempuh:</strong> {travel_txt}</span>"]
    if arrival:
        extras.append(f"<span><strong>Estimasi tiba:</strong> {arrival}</span>")
    if sla_hours is not None:
        extras.append(f"<span><strong>Target SLA:</strong> {_esc(sla_hours)} jam</span>")
    if sla_deadline:
        extras.append(f"<span><strong>Batas SLA:</strong> {sla_deadline}</span>")

    return _collapse_line(
        f"<div class='del-res-card del-card-route'>"
        f"<div class='del-card-top'>"
        f"<strong>Rute Penanganan Teknisi</strong>"
        f"{opt_badge}"
        f"</div>"
        f"<div class='del-route-crumb'>{breadcrumb}</div>"
        f"<div class='del-card-meta'>{''.join(extras)}</div>"
        f"</div>"
    )


def render_technician_equipment_card(data: Dict[str, Any]) -> str:
    """Merender kartu ketersediaan teknisi (kapasitas shift) & stok perangkat cadangan."""
    techs: Sequence[Dict[str, Any]] = data.get("technicians") or []
    equip: Sequence[Dict[str, Any]] = data.get("spare_equipment") or []

    tech_rows: List[str] = []
    for t in techs:
        max_m = max(1, int(t.get("max_work_minutes") or 240))
        rem_m = max(0, int(t.get("remaining_capacity_minutes") or 0))
        pct = max(0, min(100, int(round((rem_m / max_m) * 100))))
        bucket = int(round(pct / 10.0) * 10)
        skills = ", ".join(_esc(s) for s in (t.get("skills") or [])) or "-"
        tech_rows.append(
            f"<tr>"
            f"<td><strong>{_esc(t.get('name'))}</strong> <span class='del-muted-sm'>({_esc(t.get('tech_id'))})</span></td>"
            f"<td>{skills}</td>"
            f"<td><div class='del-cap-wrap'><div class='del-cap-track'><div class='del-cap-fill del-w-{bucket}'></div></div>"
            f"<span class='del-muted-sm'>{rem_m}/{max_m} mnt</span></div></td>"
            f"</tr>"
        )

    tech_html = ""
    if tech_rows:
        tech_html = (
            "<div class='del-card-subhdr'>Kapasitas Teknisi</div>"
            "<table class='del-card-table'><thead><tr><th>Teknisi</th><th>Keahlian</th><th>Sisa Shift</th></tr></thead>"
            f"<tbody>{''.join(tech_rows)}</tbody></table>"
        )

    eq_items: List[str] = []
    for item in equip:
        qty = int(item.get("available_qty") or 0)
        qcls = "del-tag-err" if qty <= 0 else "del-tag-ok"
        qtxt = "Stok habis" if qty <= 0 else f"{qty} unit"
        eq_items.append(
            f"<div class='del-eq-row'>"
            f"<div><strong>{_esc(item.get('name'))}</strong> <span class='del-muted-sm'>· {_esc(item.get('location') or '-')}</span></div>"
            f"<span class='del-tag {qcls}'>{_esc(qtxt)}</span>"
            f"</div>"
        )
    eq_html = ""
    if eq_items:
        eq_html = "<div class='del-card-subhdr'>Stok Perangkat Cadangan</div><div class='del-eq-list'>" + "".join(eq_items) + "</div>"

    if not tech_html and not eq_html:
        return ""
    return _collapse_line(
        f"<div class='del-res-card del-card-inventory'>"
        f"<div class='del-card-top'><strong>Teknisi & Perangkat Cadangan</strong></div>"
        f"{tech_html}{eq_html}"
        f"</div>"
    )


def render_schedule_card(data: Dict[str, Any]) -> str:
    """Merender kartu jadwal penugasan multi-teknisi (CSP / GA)."""
    algo = _esc(data.get("algorithm") or "CSP")
    count = int(data.get("ticket_count") or len(data.get("assignments") or []))
    late = data.get("total_lateness_minutes", 0)
    travel = data.get("total_travel_time_minutes", 0)
    is_valid = bool(data.get("is_valid", True))
    valid_badge = (
        "<span class='del-tag del-tag-ok'>Jadwal valid</span>"
        if is_valid
        else "<span class='del-tag del-tag-err'>Ada pelanggaran batas</span>"
    )

    rows: List[str] = []
    for a in data.get("assignments") or []:
        sla_bad = bool(a.get("sla_violated"))
        sla_tag = (
            "<span class='del-tag del-tag-err'>Lewat SLA</span>"
            if sla_bad
            else "<span class='del-tag del-tag-ok'>Aman</span>"
        )
        rows.append(
            f"<tr>"
            f"<td><strong>{_esc(a.get('ticket_id'))}</strong><div class='del-muted-sm'>{_esc(a.get('location'))} · {_esc(a.get('facility'))}</div></td>"
            f"<td>{_esc(a.get('technician_name'))} <span class='del-muted-sm'>({_esc(a.get('technician_id'))})</span></td>"
            f"<td>{_esc(a.get('start_time'))} – {_esc(a.get('finish_time'))}</td>"
            f"<td>{sla_tag}</td>"
            f"</tr>"
        )

    table_html = (
        "<table class='del-card-table'><thead><tr><th>Tiket</th><th>Teknisi</th><th>Waktu</th><th>SLA</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        if rows
        else "<div class='del-muted-sm'>Tidak ada tiket aktif untuk dijadwalkan.</div>"
    )

    return _collapse_line(
        f"<div class='del-res-card del-card-schedule'>"
        f"<div class='del-card-top'><strong>Jadwal Penugasan ({algo})</strong>{valid_badge}</div>"
        f"<div class='del-card-meta'>"
        f"<span><strong>Tiket:</strong> {count}</span>"
        f"<span><strong>Total perjalanan:</strong> {_esc(travel)} mnt</span>"
        f"<span><strong>Total keterlambatan:</strong> {_esc(late)} mnt</span>"
        f"</div>"
        f"{table_html}"
        f"</div>"
    )


def render_error_card(tool_name: str, error_dict: Dict[str, Any]) -> str:
    """Merender kartu galat ramah tanpa memaparkan kode internal mentah."""
    title = _FRIENDLY_TOOL_LABELS.get(tool_name, "Tindakan Operasional")
    msg = _esc(error_dict.get("message") or "Terjadi kendala saat menjalankan tindakan.")
    hint = _esc(error_dict.get("hint") or "")
    hint_html = f"<div class='del-card-hint'><strong>Saran:</strong> {hint}</div>" if hint else ""
    return _collapse_line(
        f"<div class='del-res-card del-card-err'>"
        f"<div class='del-card-top'><strong>Kendala pada {_esc(title)}</strong></div>"
        f"<div class='del-card-note'>{msg}</div>"
        f"{hint_html}"
        f"</div>"
    )


def render_cited_sources_strip(citations: Sequence[Dict[str, Any]]) -> str:
    """Merender pita pill sitasi sumber SOP yang benar-benar dikutip dalam jawaban."""
    cited = [c for c in citations if c.get("cited_in_answer")]
    if not cited:
        return ""
    pills: List[str] = []
    seen = set()
    for c in cited:
        did = str(c.get("doc_id") or "").upper()
        if not did or did in seen:
            continue
        seen.add(did)
        title = str(c.get("title") or "").strip()
        label = f"{did} - {title}" if title else did
        pills.append(
            f"<a class='del-cite-pill' href='#source-card-{_esc(did)}'>{_esc(label)}</a>"
        )
    if not pills:
        return ""
    return _collapse_line(
        "<div class='del-cited-strip'>"
        "<span class='del-cited-lbl'>Rujukan:</span>"
        + "".join(pills)
        + "</div>"
    )


def render_tool_cards_from_steps(
    steps: Sequence[Any],
    citations: Optional[Sequence[Dict[str, Any]]] = None,
) -> str:
    """Merangkai semua kartu hasil terstruktur + pita sitasi dari langkah `AgentResult`."""
    # Lacak apakah suatu tool akhirnya sukses setelah self-correction agar galat sementara tidak membingungkan.
    last_ok_by_tool: Dict[str, bool] = {}
    for st in steps:
        name = str(getattr(st, "action_name", "") or "")
        obs = getattr(st, "observation", None) or {}
        if name:
            last_ok_by_tool[name] = bool(obs.get("ok", not getattr(st, "is_error", False)))

    blocks: List[str] = []
    rendered_ticket_ids: set[str] = set()

    for st in steps:
        name = str(getattr(st, "action_name", "") or "")
        if not name or name == "search_sop_knowledge_base":
            continue
        obs = getattr(st, "observation", None) or {}
        is_ok = bool(obs.get("ok", not getattr(st, "is_error", False)))
        if not is_ok:
            err = obs.get("error") or {}
            err_code = str(err.get("code") or "")
            if err_code == "USER_DECLINED":
                continue
            # Jika percobaan berikutnya untuk tool yang sama sudah berhasil, lewati galat sementara.
            if last_ok_by_tool.get(name, False):
                continue
            blocks.append(render_error_card(name, err))
            continue

        data = obs.get("data") or {}
        if name == "check_ticket_status":
            for t in (data.get("tickets") or [])[:4]:
                tid = str(t.get("ticket_id") or "")
                if tid and tid not in rendered_ticket_ids:
                    rendered_ticket_ids.add(tid)
                    blocks.append(render_ticket_card(t))
        elif name == "create_maintenance_ticket":
            is_dup = bool(data.get("duplicate_detected"))
            is_new = bool(data.get("created"))
            t = data.get("ticket") or data.get("existing_ticket") or {}
            if t:
                tid = str(t.get("ticket_id") or "")
                if tid:
                    rendered_ticket_ids.add(tid)
                banner = (
                    "Laporan digabung ke tiket yang sudah aktif"
                    if is_dup
                    else ("Tiket baru dibuat" if is_new else "")
                )
                blocks.append(
                    render_ticket_card(
                        t,
                        banner_text=banner,
                        banner_kind="warn" if is_dup else "ok",
                    )
                )
            if data.get("recommended_route_from_posko"):
                blocks.append(render_route_card(data))
        elif name == "update_ticket_status":
            t = data.get("ticket") or {}
            if t:
                tid = str(t.get("ticket_id") or "")
                if tid:
                    rendered_ticket_ids.add(tid)
                blocks.append(
                    render_ticket_card(
                        t,
                        banner_text="Status tiket diperbarui",
                        banner_kind="ok",
                        previous_status=str(data.get("previous_status") or ""),
                    )
                )
        elif name == "calculate_sla_and_route":
            blocks.append(render_route_card(data))
        elif name == "check_technician_and_equipment":
            html_blk = render_technician_equipment_card(data)
            if html_blk:
                blocks.append(html_blk)
        elif name == "optimize_maintenance_schedule":
            blocks.append(render_schedule_card(data))

    strip = render_cited_sources_strip(citations or [])
    if strip:
        blocks.append(strip)
    return "".join(blocks)
