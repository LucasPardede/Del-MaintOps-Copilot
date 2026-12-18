"""
Renderer HTML & Markdown murni (tanpa state global) untuk seluruh komponen transparansi UI:
- Header & badge mode/model
- Indikator tahap berjalan (guard -> retrieval -> llm -> tool -> synthesis)
- Accordion Jejak Penalaran ReAct (<details>) dengan ringkasan bahasa awam + detail teknis
- Panel Sumber Rujukan ter-grounding + tautan sitasi interaktif
- Status 7 alat (RAG + 6 MCP) & kesehatan sistem
- Kartu konfirmasi Human-in-the-Loop (HITL)
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from agent_core import WRITE_TOOLS, AgentResult, ThoughtStep

_CITATION_LINK_RE = re.compile(
    r"\[(?P<doc_id>(?:SOP|KB)[\s-]*\d{1,3})(?P<rest>(?:\s*-\s*[^\]]+)?)\]",
    re.IGNORECASE,
)

ALL_TOOLS_META: List[Dict[str, Any]] = [
    {
        "name": "search_sop_knowledge_base",
        "label": "Pencarian Basis Pengetahuan SOP (RAG)",
        "kind": "RAG",
        "is_write": False,
    },
    {
        "name": "check_ticket_status",
        "label": "Cek Status Tiket Pemeliharaan",
        "kind": "MCP",
        "is_write": False,
    },
    {
        "name": "create_maintenance_ticket",
        "label": "Buat Tiket Kerusakan Baru",
        "kind": "MCP",
        "is_write": True,
    },
    {
        "name": "update_ticket_status",
        "label": "Perbarui Status & Penugasan Tiket",
        "kind": "MCP",
        "is_write": True,
    },
    {
        "name": "check_technician_and_equipment",
        "label": "Cek Teknisi & Stok Perangkat Cadangan",
        "kind": "MCP",
        "is_write": False,
    },
    {
        "name": "calculate_sla_and_route",
        "label": "Hitung Target SLA & Rute Terpendek (A*)",
        "kind": "MCP",
        "is_write": False,
    },
    {
        "name": "optimize_maintenance_schedule",
        "label": "Optimasi Jadwal Teknisi (CSP / GA)",
        "kind": "MCP",
        "is_write": False,
    },
]


def default_tool_states() -> Dict[str, Dict[str, Any]]:
    """Membuat status awal `idle` untuk ketujuh alat (1 RAG + 6 MCP)."""
    return {
        meta["name"]: {"status": "idle", "latency_ms": None, "last_note": ""}
        for meta in ALL_TOOLS_META
    }


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _normalize_doc_id(raw_id: str) -> str:
    m = re.match(r"^(SOP|KB)[\s-]*(\d{1,3})$", raw_id.strip(), re.IGNORECASE)
    if not m:
        return raw_id.strip().upper()
    kind, num = m.group(1).upper(), int(m.group(2))
    return f"{kind}-{num:02d}"


def format_answer_with_interactive_citations(
    answer_text: str,
    verified_doc_ids: Optional[Set[str]] = None,
) -> str:
    """
    Mengubah penanda `[DOC_ID - Judul]` di dalam jawaban menjadi tautan pill Markdown
    `[📄 DOC_ID - Judul](#source-card-DOC_ID)` yang dapat diklik untuk menyorot panel sumber.
    """
    if not answer_text:
        return ""

    def _replace(match: re.Match[str]) -> str:
        norm_id = _normalize_doc_id(match.group("doc_id"))
        if verified_doc_ids is not None and norm_id not in verified_doc_ids:
            return match.group(0)
        rest = match.group("rest") or ""
        label = f"📄 {norm_id}{rest}"
        return f"[{label}](#source-card-{norm_id})"

    return _CITATION_LINK_RE.sub(_replace, answer_text)


def summarize_step_plain(step: ThoughtStep) -> str:
    """Menghasilkan ringkasan bahasa awam 1 kalimat untuk satu langkah ThoughtStep."""
    name = step.action_name
    args = step.action_args or {}
    obs = step.observation or {}

    if not name:
        return "Menyusun jawaban akhir yang terverifikasi berdasarkan fakta yang ditemukan."

    if step.is_error:
        err_code = (obs.get("error") or {}).get("code", "ERROR")
        if err_code == "USER_DECLINED":
            return f"Aksi pada alat '{name}' dibatalkan oleh pengguna pada tahap konfirmasi."
        if err_code == "QUALIFICATION_VIOLATION":
            return "Penugasan teknisi ditolak otomatis oleh aturan keselamatan K3 — agen menyiapkan koreksi."
        if err_code == "DUPLICATE_CALL_BLOCKED":
            return f"Pemanggilan berulang identik pada '{name}' dicegah sistem."
        return f"Alat '{name}' mengembalikan kendala ({err_code}); agen mengevaluasi perbaikan."

    if name == "search_sop_knowledge_base":
        q = str(args.get("query", "")).strip()
        if obs.get("rejected_ood"):
            return "Memeriksa relevansi pertanyaan terhadap SOP FITE dan mendeteksi di luar cakupan."
        return f"Mencari prosedur dan kebijakan terkait '{q[:60]}' di basis pengetahuan SOP."
    if name == "check_ticket_status":
        tid = args.get("ticket_id") or args.get("location") or "tiket aktif"
        return f"Memeriksa status terkini untuk {tid} di basis data operasional."
    if name == "create_maintenance_ticket":
        loc = args.get("location", "lokasi FITE")
        fac = args.get("facility", "fasilitas")
        if (obs.get("data") or {}).get("duplicate_detected"):
            return f"Memeriksa duplikasi laporan untuk {fac} di {loc} dan menautkan tiket aktif."
        return f"Mencatat tiket kerusakan baru ({fac}) di {loc}."
    if name == "update_ticket_status":
        tid = args.get("ticket_id", "tiket")
        st = args.get("new_status", "status baru")
        tech = args.get("technician_id")
        suffix = f" dengan teknisi {tech}" if tech else ""
        if step.is_self_correction:
            return f"Koreksi mandiri: memperbarui tiket {tid} ke status {st}{suffix}."
        return f"Memperbarui tiket {tid} ke status {st}{suffix}."
    if name == "check_technician_and_equipment":
        eq = args.get("equipment_query") or args.get("skill_filter") or "teknisi & perangkat"
        return f"Mengecek ketersediaan {eq} di Posko Teknisi dan Gudang IT."
    if name == "calculate_sla_and_route":
        orig = args.get("origin", "Posko Teknisi")
        dest = args.get("destination", "ruang tujuan")
        return f"Menghitung rute tercepat dari {orig} ke {dest} beserta target SLA."
    if name == "optimize_maintenance_schedule":
        algo = str(args.get("algorithm", "csp")).upper()
        return f"Menjalankan optimasi jadwal penugasan teknisi menggunakan algoritma {algo}."
    return f"Menjalankan alat operasional '{name}'."


def summarize_step_for_chat(step: ThoughtStep) -> Tuple[str, str]:
    """
    Menghasilkan `(judul_singkat, ringkasan_isi)` berbahasa awam tanpa istilah teknis
    (tanpa nama tool/kode error mentah) untuk akordeon proses di dalam percakapan.
    """
    name = step.action_name or ""
    args = step.action_args or {}
    obs = step.observation or {}
    sec = f"{max(0.0, float(step.latency_ms)) / 1000.0:.2f} detik"

    if step.is_error:
        err = obs.get("error") or {}
        code = str(err.get("code") or "")
        friendly_msg = str(err.get("message") or "Pemeriksaan awal perlu disesuaikan.").strip()
        if code == "USER_DECLINED":
            return ("Tindakan dibatalkan pengguna", f"Perubahan data tidak dijalankan atas pilihan Anda ({sec}).")
        if code == "QUALIFICATION_VIOLATION":
            return (
                "Memeriksa kesesuaian keselamatan K3",
                f"Teknisi awal belum memenuhi syarat keselamatan; menyiapkan penyesuaian ({sec}).",
            )
        if code == "DUPLICATE_CALL_BLOCKED":
            return ("Melewati pengecekan berulang", f"Data pemeriksaan sudah tersedia di sesi ini ({sec}).")
        return ("Menyesuaikan langkah pemeriksaan", f"{friendly_msg} ({sec}).")

    if name == "search_sop_knowledge_base":
        if obs.get("rejected_ood"):
            return ("Memeriksa kesesuaian topik", f"Topik terdeteksi di luar cakupan fasilitas FITE ({sec}).")
        q = str(args.get("query") or "").strip()
        q_short = q[:42] + ("..." if len(q) > 42 else "")
        title = f"Mencari panduan SOP: {q_short}" if q_short else "Mencari panduan SOP"
        count = len(obs.get("results") or [])
        body = f"Menemukan {count} rujukan SOP relevan ({sec})." if count else f"Pencarian panduan selesai ({sec})."
    elif name == "check_ticket_status":
        tid = args.get("ticket_id") or args.get("location") or args.get("status") or "tiket aktif"
        title = f"Mengecek tiket {tid}"
        cnt = len((obs.get("data") or {}).get("tickets") or [])
        body = f"Memperoleh {cnt} data tiket terkait ({sec})."
    elif name == "create_maintenance_ticket":
        loc = args.get("location") or "lokasi FITE"
        fac = args.get("facility") or "fasilitas"
        if (obs.get("data") or {}).get("duplicate_detected"):
            title = f"Menggabungkan ke tiket aktif ({loc})"
            body = f"Laporan {fac} di {loc} sudah memiliki tiket aktif ({sec})."
        else:
            title = f"Mencatat tiket {fac} di {loc}"
            body = f"Tiket kerusakan baru berhasil dicatat ({sec})."
    elif name == "update_ticket_status":
        tid = args.get("ticket_id") or "tiket"
        st = args.get("new_status") or "status baru"
        title = f"Memperbarui tiket {tid} ke {st}"
        body = f"Status tiket {tid} telah diperbarui ({sec})."
    elif name == "check_technician_and_equipment":
        title = "Mengecek ketersediaan teknisi & stok"
        body = f"Data kapasitas teknisi dan stok gudang siap ({sec})."
    elif name == "calculate_sla_and_route":
        dest = args.get("destination") or "ruang tujuan"
        title = f"Menghitung rute tercepat ke {dest}"
        tmin = (obs.get("data") or {}).get("travel_time_minutes")
        body = f"Estimasi waktu tempuh {tmin} menit ({sec})." if tmin is not None else f"Rute berhasil dihitung ({sec})."
    elif name == "optimize_maintenance_schedule":
        title = "Menyusun jadwal optimal teknisi"
        cnt = (obs.get("data") or {}).get("ticket_count")
        body = f"Menjadwalkan {cnt} tiket aktif ({sec})." if cnt is not None else f"Jadwal penugasan selesai ({sec})."
    else:
        title = "Memproses pemeriksaan permintaan"
        body = f"Selesai dalam {sec}."

    if step.is_self_correction:
        title = f"Memperbaiki langkah — {title}"
    return title, body


def render_header_html(
    *,
    mode: str,
    model_name: str,
    warmup_state: str,
    warmup_message: str,
    api_ok: bool = True,
    chunk_count: Optional[int] = None,
) -> str:
    """Merender sisi kiri header tipis: logo, badge mode ringkas, dan chip status sistem 1 baris."""
    is_mock = mode.upper() == "MOCK"
    mode_cls = "del-mode-mock" if is_mock else "del-mode-live"
    mode_label = "MOCK" if is_mock else "LIVE"

    if not api_ok and not is_mock:
        dot_cls = "del-dot-err"
        status_text = "API key belum diset"
    elif warmup_state == "empty_index":
        dot_cls = "del-dot-err"
        status_text = "Indeks kosong"
    elif warmup_state == "error":
        dot_cls = "del-dot-err"
        status_text = "Basis SOP bermasalah"
    elif warmup_state == "warming":
        dot_cls = "del-dot-warn"
        status_text = "Menyiapkan basis SOP..."
    elif warmup_state == "pending":
        dot_cls = "del-dot-ok" if is_mock else "del-dot-warn"
        status_text = "Siap · Mode simulasi" if is_mock else "Menyiapkan basis SOP..."
    else:
        dot_cls = "del-dot-ok"
        if chunk_count is not None:
            status_text = f"Siap · {chunk_count} bagian SOP"
        else:
            status_text = "Siap"

    logo_svg = (
        "<svg class='del-logo-svg' viewBox='0 0 24 24' fill='none' aria-hidden='true'>"
        "<path d='M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94"
        "l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z' "
        "stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/>"
        "</svg>"
    )
    return (
        "<div class='del-brand-bar'>"
        "<div class='del-brand-title'>"
        f"{logo_svg}"
        "<span class='del-brand-name'>Del-MaintOps</span>"
        f"<span class='del-mode-pill {mode_cls}'>{_esc(mode_label)}</span>"
        "</div>"
        f"<div class='del-status-chip' title='{_esc(warmup_message)}'>"
        f"<span class='del-status-dot {dot_cls}'></span>"
        f"<span>{_esc(status_text)}</span>"
        "</div>"
        "</div>"
    )


def render_context_chips_html(last_context: Optional[Dict[str, Any]]) -> str:
    """Merender baris tipis chip konteks aktif di atas kotak input (kosong bila tidak ada)."""
    ctx = last_context or {}
    tickets = [str(x) for x in (ctx.get("tickets") or []) if x]
    locations = [str(x) for x in (ctx.get("locations") or []) if x]
    docs = [str(x) for x in (ctx.get("docs") or []) if x]
    if not (tickets or locations or docs):
        return ""

    chips: List[str] = ["<div class='del-context-bar'>"]
    chips.append("<span class='del-context-label'>Konteks aktif:</span>")
    for tid in tickets[:4]:
        q = f"Cek status tiket {tid}"
        chips.append(
            f"<button type='button' class='del-ctx-chip del-ctx-ticket' "
            f"data-fill-query='{_esc(q)}' title='Klik untuk memeriksa {_esc(tid)}'>"
            f"🎫 {_esc(tid)}</button>"
        )
    for loc in locations[:3]:
        chips.append(
            f"<span class='del-ctx-chip del-ctx-loc'>📍 {_esc(loc)}</span>"
        )
    for did in docs[:3]:
        chips.append(
            f"<span class='del-ctx-chip del-ctx-doc'>📄 {_esc(did)}</span>"
        )
    chips.append(
        "<button type='button' class='del-ctx-clear' id='del-ctx-clear-trigger' "
        "aria-label='Kosongkan konteks aktif' title='Kosongkan konteks aktif'>×</button>"
    )
    chips.append("</div>")
    return "".join(chips)


def render_stage_indicator(stage: str = "idle", is_running: bool = False) -> str:
    """Merender indikator progres tahapan pipeline ReAct dalam bahasa Indonesia."""
    stages = [
        ("guard", "1. Memeriksa cakupan"),
        ("retrieval", "2. Mencari SOP"),
        ("tool", "3. Memanggil alat"),
        ("synthesis", "4. Menyusun jawaban"),
    ]
    if stage == "idle" and not is_running:
        return (
            "<div class='del-stage-bar'>"
            "<span class='del-stage-step'>Siap menerima pertanyaan seputar fasilitas FITE IT Del</span>"
            "</div>"
        )

    order = ["guard", "retrieval", "llm", "tool", "synthesis", "done"]
    current_idx = order.index(stage) if stage in order else 0

    pills: List[str] = []
    for key, label in stages:
        step_idx = order.index(key)
        if stage == "done":
            cls = "del-stage-step done"
        elif stage == "llm" and key == "retrieval":
            cls = "del-stage-step active"
        elif key == stage:
            cls = "del-stage-step active"
        elif step_idx < current_idx:
            cls = "del-stage-step done"
        else:
            cls = "del-stage-step"
        pills.append(f"<span class='{cls}'>{_esc(label)}</span>")

    extra = ""
    if stage == "llm" and is_running:
        extra = "<span class='del-stage-step active'>Menalar langkah berikutnya...</span>"
    elif stage == "done":
        extra = "<span class='del-stage-step done'>Selesai</span>"

    return f"<div class='del-stage-bar'>{''.join(pills)}{extra}</div>"


def render_thought_traces_html(turn_traces: Sequence[Dict[str, Any]]) -> str:
    """
    Merender daftar accordion `<details>` jejak penalaran ReAct per giliran jawaban.
    Setiap iterasi menampilkan ringkasan bahasa awam 1 kalimat dan sub-accordion `Detail teknis`.
    """
    if not turn_traces:
        return (
            "<div class='del-empty-box'>"
            "Belum ada jejak penalaran. Kirim pertanyaan untuk melihat siklus "
            "<strong>Thought → Action → Observation</strong> secara langsung."
            "</div>"
        )

    blocks: List[str] = ["<div class='del-panel-stack'>"]
    total_turns = len(turn_traces)

    # Tampilkan giliran terbaru di paling atas agar langsung terlihat saat streaming
    for rev_idx, turn in enumerate(reversed(turn_traces)):
        turn_num = total_turns - rev_idx
        is_latest = rev_idx == 0
        query_preview = str(turn.get("query", "")).strip()
        if len(query_preview) > 64:
            query_preview = query_preview[:61] + "..."
        steps: List[ThoughtStep] = list(turn.get("steps") or [])
        result: Optional[AgentResult] = turn.get("result")
        status_note = "Sedang berjalan..." if result is None else result.terminated_reason
        open_attr = " open" if is_latest else ""

        blocks.append(f"<details class='del-trace-turn'{open_attr}>")
        blocks.append(
            f"<summary>Giliran #{turn_num}: “{_esc(query_preview)}” "
            f"<span class='del-tag del-tag-info'>{len(steps)} langkah</span></summary>"
        )

        if not steps:
            if result and result.rejected_ood:
                blocks.append(
                    "<div class='del-plain-step'>"
                    "<strong>Ringkasan:</strong> Pertanyaan langsung ditolak oleh guard cakupan sebelum memanggil model AI."
                    "</div>"
                )
            else:
                blocks.append(
                    "<div class='del-plain-step'>Menunggu langkah penalaran pertama...</div>"
                )
        else:
            for step in steps:
                plain = summarize_step_plain(step)
                step_cls = "del-plain-step"
                badges = [f"<span class='del-tag del-tag-muted'>Iterasi {step.iteration}</span>"]
                if step.is_self_correction:
                    step_cls += " is-sc"
                    badges.append("<span class='del-tag del-tag-ok'>Self-Correction</span>")
                if step.is_error:
                    step_cls += " is-err"
                    badges.append("<span class='del-tag del-tag-err'>Kendala</span>")
                badges.append(f"<span class='del-tag del-tag-muted'>{step.latency_ms:.0f} ms</span>")

                blocks.append(f"<div class='{step_cls}'>")
                blocks.append(f"<div>{' '.join(badges)}</div>")
                blocks.append(f"<div style='margin-top:4px;font-weight:600;'>{_esc(plain)}</div>")

                # Sub-accordion Detail teknis
                args_json = json.dumps(step.action_args or {}, ensure_ascii=False, indent=2)
                obs_full = (
                    json.dumps(step.observation, ensure_ascii=False, indent=2)
                    if step.observation is not None
                    else ""
                )
                obs_truncated = len(obs_full) > 480
                obs_preview = obs_full[:477] + "..." if obs_truncated else obs_full
                obs_status = "ERROR" if step.is_error else "OK"

                blocks.append("<details class='del-tech-details'>")
                blocks.append("<summary>Detail teknis</summary>")
                if step.thought:
                    blocks.append(f"<p style='margin:6px 0;'><strong>Thought:</strong> {_esc(step.thought)}</p>")
                if step.action_name:
                    blocks.append(
                        f"<p style='margin:4px 0;'><strong>Action:</strong> <code>{_esc(step.action_name)}</code></p>"
                        f"<pre class='del-pre-json'>{_esc(args_json)}</pre>"
                    )
                if step.observation is not None:
                    blocks.append(
                        f"<p style='margin:4px 0;'><strong>Observation [{obs_status}]:</strong></p>"
                        f"<pre class='del-pre-json'>{_esc(obs_preview)}</pre>"
                    )
                    if obs_truncated:
                        blocks.append(
                            "<details class='del-source-chunk'>"
                            "<summary>Tampilkan observasi penuh</summary>"
                            f"<pre class='del-pre-json'>{_esc(obs_full)}</pre>"
                            "</details>"
                        )
                blocks.append("</details>")
                blocks.append("</div>")

        if result is not None:
            blocks.append(
                "<div style='margin-top:10px;padding-top:8px;border-top:1px solid var(--del-border);font-size:0.82rem;'>"
                f"<strong>Ringkasan akhir:</strong> iterasi={result.iterations_used} · "
                f"self_correction={result.self_correction_count} · "
                f"status=<code>{_esc(status_note)}</code> · "
                f"total={result.total_latency_ms:.0f} ms"
                "</div>"
            )
        blocks.append("</details>")

    blocks.append("</div>")
    return "".join(blocks)


def _extract_chunk_texts_by_doc(steps: Sequence[ThoughtStep]) -> Dict[str, List[Dict[str, Any]]]:
    """Mengambil teks chunk SOP dari observasi `search_sop_knowledge_base`."""
    chunks_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    for step in steps:
        if step.action_name != "search_sop_knowledge_base" or not isinstance(step.observation, dict):
            continue
        for item in step.observation.get("results") or []:
            doc_id = _normalize_doc_id(str(item.get("doc_id", "?")))
            chunks_by_doc.setdefault(doc_id, []).append(item)
    return chunks_by_doc


def _render_single_source_card(
    cit: Dict[str, Any],
    chunks: Sequence[Dict[str, Any]],
) -> str:
    doc_id = _normalize_doc_id(str(cit.get("doc_id", "?")))
    title = str(cit.get("title", "Dokumen SOP FITE"))
    category = str(cit.get("category", "-")) or "-"
    sim = float(cit.get("similarity", 0.0))
    pct = max(0, min(100, int(round(sim * 100))))
    cited = bool(cit.get("cited_in_answer"))

    cited_badge = (
        "<span class='del-tag del-tag-ok'>Dikutip di jawaban</span>"
        if cited
        else "<span class='del-tag del-tag-muted'>Diambil sebagai konteks</span>"
    )

    chunk_blocks: List[str] = []
    if chunks:
        for idx, ch in enumerate(chunks):
            cid = str(ch.get("chunk_id", f"{doc_id}-c{idx}"))
            ch_sim = float(ch.get("similarity", sim))
            txt = str(ch.get("text", "")).strip()
            open_first = " open" if idx == 0 else ""
            chunk_blocks.append(
                f"<details class='del-source-chunk'{open_first} style='margin-top:6px;'>"
                f"<summary>Cuplikan chunk <code>{_esc(cid)}</code> (skor {ch_sim:.3f})</summary>"
                f"<p style='margin:6px 0 0 0;font-size:0.84rem;line-height:1.5;'>{_esc(txt)}</p>"
                "</details>"
            )
    else:
        chunk_blocks.append(
            "<p style='margin:6px 0 0 0;font-size:0.82rem;color:var(--del-muted);'>"
            "Teks chunk tidak tersedia pada observasi sesi ini."
            "</p>"
        )

    return (
        f"<div class='del-card' id='source-card-{_esc(doc_id)}' data-doc-id='{_esc(doc_id)}'>"
        "<div class='del-card-header'>"
        f"<span class='del-card-title'>[{_esc(doc_id)}] {_esc(title)}</span>"
        f"{cited_badge}"
        "</div>"
        "<div style='display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:0.8rem;'>"
        f"<span class='del-tag del-tag-info'>Kategori: {_esc(category)}</span>"
        f"<span>Kemiripan semantik: <strong>{sim:.3f}</strong> ({pct}%)</span>"
        "</div>"
        f"<div class='del-sim-track'><div class='del-sim-fill' style='width:{pct}%;'></div></div>"
        f"{''.join(chunk_blocks)}"
        "</div>"
    )


def render_sources_html(
    turn_traces: Sequence[Dict[str, Any]],
) -> str:
    """
    Merender panel Sumber Rujukan (grounded sources) untuk giliran terbaru serta arsip
    dokumen dari giliran sebelumnya agar klik sitasi di seluruh riwayat chat tetap berfungsi.
    """
    if not turn_traces:
        return (
            "<div class='del-empty-box'>"
            "Belum ada dokumen rujukan. Saat agen mencari SOP di ChromaDB, kartu dokumen "
            "dan skor relevansinya akan tampil di sini."
            "</div>"
        )

    latest = turn_traces[-1]
    latest_result: Optional[AgentResult] = latest.get("result")
    latest_steps: List[ThoughtStep] = list(latest.get("steps") or [])
    latest_chunks = _extract_chunk_texts_by_doc(latest_steps)

    parts: List[str] = ["<div class='del-panel-stack'>"]

    if latest_result and latest_result.rejected_ood:
        parts.append(
            "<div class='del-card'>"
            "<div class='del-card-header'>"
            "<span class='del-card-title'>Status Cakupan Kueri</span>"
            "<span class='del-tag del-tag-warn'>Di luar cakupan (ditolak guard)</span>"
            "</div>"
            "<p style='margin:4px 0 0 0;font-size:0.86rem;'>"
            "Pertanyaan terdeteksi di luar domain pemeliharaan fasilitas FITE IT Del sehingga "
            "tidak ada dokumen SOP/KB yang dijadikan sumber rujukan."
            "</p>"
            "</div>"
        )

    if latest_result and latest_result.unverified_doc_mentions:
        unv_str = ", ".join(latest_result.unverified_doc_mentions)
        parts.append(
            "<div class='del-alert del-alert-warn'>"
            f"<strong>Peringatan Verifikasi Sitasi:</strong> Terdeteksi penyebutan dokumen yang belum "
            f"terverifikasi pada hasil retrieval sesi ini: <code>{_esc(unv_str)}</code>."
            "</div>"
        )

    latest_citations: List[Dict[str, Any]] = []
    if latest_result is not None:
        latest_citations = list(latest_result.citations or [])
    elif latest_chunks:
        # Saat masih streaming sebelum `done`, bangun kartu sementara dari langkah retrieval
        for doc_id, ch_list in latest_chunks.items():
            top_ch = max(ch_list, key=lambda c: float(c.get("similarity", 0.0)))
            latest_citations.append(
                {
                    "doc_id": doc_id,
                    "title": top_ch.get("title", ""),
                    "category": top_ch.get("category", ""),
                    "similarity": float(top_ch.get("similarity", 0.0)),
                    "chunk_id": top_ch.get("chunk_id", ""),
                    "cited_in_answer": False,
                }
            )

    seen_doc_ids: Set[str] = set()
    if latest_citations:
        for cit in sorted(latest_citations, key=lambda c: float(c.get("similarity", 0.0)), reverse=True):
            did = _normalize_doc_id(str(cit.get("doc_id", "?")))
            seen_doc_ids.add(did)
            parts.append(_render_single_source_card(cit, latest_chunks.get(did, [])))
    elif not (latest_result and latest_result.rejected_ood):
        parts.append(
            "<div class='del-empty-box'>"
            "Giliran terbaru tidak memanggil pencarian SOP (misalnya murni pemeriksaan tiket/stok via MCP)."
            "</div>"
        )

    # Simpan arsip rujukan dari giliran sebelumnya agar link sitasi lama tetap interaktif
    earlier_cards: List[str] = []
    for prev in reversed(turn_traces[:-1]):
        prev_res: Optional[AgentResult] = prev.get("result")
        if not prev_res or not prev_res.citations:
            continue
        prev_chunks = _extract_chunk_texts_by_doc(prev.get("steps") or [])
        for cit in prev_res.citations:
            did = _normalize_doc_id(str(cit.get("doc_id", "?")))
            if did in seen_doc_ids:
                continue
            seen_doc_ids.add(did)
            earlier_cards.append(_render_single_source_card(cit, prev_chunks.get(did, [])))

    if earlier_cards:
        parts.append("<details class='del-trace-turn'>")
        parts.append(f"<summary>Rujukan dari giliran sebelumnya ({len(earlier_cards)} dokumen)</summary>")
        parts.append("<div style='display:flex;flex-direction:column;gap:8px;margin-top:8px;'>")
        parts.extend(earlier_cards)
        parts.append("</div></details>")

    parts.append("</div>")
    return "".join(parts)


def render_tools_status_html(
    tool_states: Dict[str, Dict[str, Any]],
    health: Dict[str, Any],
) -> str:
    """Merender kartu status 7 alat (RAG + 6 MCP) serta indikator kesehatan sistem."""
    status_badge_map = {
        "idle": ("Siaga", "del-tag-muted"),
        "running": ("Berjalan...", "del-tag-info"),
        "ok": ("Sukses", "del-tag-ok"),
        "error": ("Galat", "del-tag-err"),
    }

    parts: List[str] = ["<div class='del-panel-stack'>"]

    # Indikator Kesehatan Sistem
    api_ok = bool(health.get("api_ok"))
    chroma_ok = bool(health.get("chroma_ok"))
    mcp_ok = bool(health.get("mcp_ok"))
    db_ok = bool(health.get("db_ok"))

    parts.append("<div class='del-card'>")
    parts.append("<div class='del-card-header'><span class='del-card-title'>Arsitektur &amp; Model</span></div>")
    parts.append(
        "<p style='margin:0 0 8px 0;font-size:0.8rem;color:var(--del-muted);'>"
        "Asisten Cerdas Pemeliharaan Fasilitas FITE — Institut Teknologi Del (ReAct + RAG ChromaDB + FastMCP)."
        "</p>"
    )
    parts.append(
        "<div style='display:flex;flex-wrap:wrap;gap:6px;font-size:0.78rem;'>"
        f"<span class='del-tag del-tag-info'>Mode: {_esc(health.get('mode', 'LIVE'))}</span>"
        f"<span class='del-tag del-tag-muted'>Model: {_esc(health.get('model_name', '-'))}</span>"
        "</div></div>"
    )

    parts.append("<div class='del-card'>")
    parts.append("<div class='del-card-header'><span class='del-card-title'>Kesehatan Subsistem</span></div>")
    parts.append("<div class='del-health-grid'>")
    health_items = [
        ("Gemini / LLM", health.get("api_label", "-"), api_ok),
        ("ChromaDB RAG", health.get("chroma_label", "-"), chroma_ok),
        ("Server FastMCP", health.get("mcp_label", "-"), mcp_ok),
        ("DB Tiket SQLite", health.get("db_label", "-"), db_ok),
    ]
    for title, label, ok in health_items:
        tag_cls = "del-tag-ok" if ok else "del-tag-warn"
        parts.append(
            "<div style='border:1px solid var(--del-border);border-radius:8px;padding:8px 10px;'>"
            f"<div style='font-size:0.78rem;color:var(--del-muted);'>{_esc(title)}</div>"
            f"<div style='margin-top:3px;'><span class='del-tag {tag_cls}'>{_esc(label)}</span></div>"
            "</div>"
        )
    parts.append("</div></div>")

    # Kartu 7 Alat
    parts.append("<div class='del-tool-grid'>")
    for meta in ALL_TOOLS_META:
        name = meta["name"]
        st = tool_states.get(name, {})
        state_key = str(st.get("status", "idle"))
        st_label, st_cls = status_badge_map.get(state_key, ("Siaga", "del-tag-muted"))
        lat = st.get("latency_ms")
        lat_html = f"<span class='del-tag del-tag-muted'>{lat:.0f} ms</span>" if lat is not None else ""
        write_html = "<span class='del-tag del-tag-warn'>TULIS</span>" if meta["is_write"] else ""
        kind_html = f"<span class='del-tag del-tag-info'>{_esc(meta['kind'])}</span>"

        parts.append(
            "<div class='del-card' style='padding:10px 12px;'>"
            "<div class='del-card-header' style='margin-bottom:4px;'>"
            f"<span class='del-card-title' style='font-size:0.86rem;'>{_esc(meta['label'])}</span>"
            f"<span>{write_html} {kind_html} <span class='del-tag {st_cls}'>{_esc(st_label)}</span> {lat_html}</span>"
            "</div>"
            f"<div style='font-size:0.76rem;color:var(--del-muted);'><code>{_esc(name)}</code></div>"
            "</div>"
        )
    parts.append("</div></div>")
    return "".join(parts)


def render_confirmation_card(tool_name: str, args: Dict[str, Any]) -> str:
    """Merender kartu konfirmasi Human-in-the-Loop (HITL) satu baris untuk pesan inline."""
    if tool_name == "create_maintenance_ticket":
        action_title = "Buat Tiket Pemeliharaan Baru"
        rows = [
            ("Lokasi", str(args.get("location", "-"))),
            ("Fasilitas", str(args.get("facility", "-"))),
            ("Keluhan", str(args.get("issue_description", "-"))),
            ("Praktikum aktif", "Ya" if args.get("practicum_active") else "Tidak"),
            ("Bahaya K3", "Ya" if args.get("safety_hazard") else "Tidak"),
        ]
    elif tool_name == "update_ticket_status":
        action_title = "Perbarui Status / Penugasan Tiket"
        rows = [
            ("ID Tiket", str(args.get("ticket_id", "-"))),
            ("Status tujuan", str(args.get("new_status", "-"))),
            ("Teknisi", str(args.get("technician_id") or "(tidak diubah)")),
        ]
        if args.get("resolution_note"):
            rows.append(("Catatan", str(args.get("resolution_note"))))
    else:
        action_title = f"Aksi Tulis: {tool_name}"
        rows = [(str(k), str(v)) for k, v in args.items()]

    row_html = "".join(
        f"<tr><td class='del-confirm-k'>{_esc(k)}</td><td class='del-confirm-v'>{_esc(v)}</td></tr>"
        for k, v in rows
    )
    return (
        "<div class='del-confirm-box'>"
        f"<div class='del-confirm-title'>⚠️ Konfirmasi Diperlukan — {_esc(action_title)}</div>"
        "<p class='del-confirm-desc'>Mohon tinjau detail perubahan data operasional sebelum dijalankan:</p>"
        f"<table class='del-confirm-table'><tbody>{row_html}</tbody></table>"
        "</div>"
    )
