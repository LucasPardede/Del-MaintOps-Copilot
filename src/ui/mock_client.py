"""
Klien Gemini simulasi deterministik (`MockGenAIClient`) untuk mode `--mock` dan pengujian UI.
Mengikuti pola FakeGenAIClient dengan dukungan `generate_content_stream` bertahap serta
inspeksi `contents` agar mendukung multi-sesi, multi-turn follow-up, self-correction K3,
dan konfirmasi HITL (`USER_DECLINED`).
"""

from __future__ import annotations

import json
import re
import time
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

_TICKET_ID_RE = re.compile(r"\b(TK-\d{3}|TKT-\d{3})\b", re.IGNORECASE)


def _part_thought(txt: str) -> SimpleNamespace:
    return SimpleNamespace(thought=True, text=txt, function_call=None)


def _part_call(name: str, args: Dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        thought=False,
        text=None,
        function_call=SimpleNamespace(name=name, args=args),
    )


def _part_text(txt: str) -> SimpleNamespace:
    return SimpleNamespace(thought=False, text=txt, function_call=None)


def _resp(parts: List[SimpleNamespace]) -> SimpleNamespace:
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=parts))],
        function_calls=[],
        text="",
    )


def _extract_turn_context(
    contents: Sequence[Any],
) -> Tuple[str, List[str], List[Tuple[str, Dict[str, Any]]]]:
    """
    Mengurai `(latest_user_query, all_historical_texts, current_turn_tool_observations)`
    dari daftar `types.Content` yang dikirim agen.
    """
    last_text_idx = -1
    latest_query = ""
    all_texts: List[str] = []

    for idx, item in enumerate(contents):
        role = getattr(item, "role", "")
        parts = getattr(item, "parts", None) or []
        for p in parts:
            txt = getattr(p, "text", None)
            if txt and role == "user":
                cleaned = (
                    txt.replace("<<<USER_INPUT>>>", "")
                    .replace("<<<END_USER_INPUT>>>", "")
                    .strip()
                )
                # Abaikan pesan instruksi cutoff internal saat mendeteksi query pengguna
                if not cleaned.startswith("Batas iterasi maksimum tercapai"):
                    last_text_idx = idx
                    latest_query = cleaned
                    all_texts.append(cleaned)
            elif txt and role == "model":
                all_texts.append(txt)

    tool_obs: List[Tuple[str, Dict[str, Any]]] = []
    if last_text_idx >= 0:
        for item in contents[last_text_idx + 1 :]:
            parts = getattr(item, "parts", None) or []
            for p in parts:
                fr = getattr(p, "function_response", None)
                if fr is not None:
                    name = str(getattr(fr, "name", ""))
                    resp = getattr(fr, "response", None)
                    tool_obs.append((name, dict(resp) if isinstance(resp, dict) else {}))

    return latest_query, all_texts, tool_obs


def _chunk_text_for_stream(text: str, words_per_chunk: int = 3) -> List[str]:
    tokens = re.findall(r"\s*\S+|\s+", text)
    if not tokens:
        return [text] if text else []
    return [
        "".join(tokens[i : i + words_per_chunk])
        for i in range(0, len(tokens), words_per_chunk)
    ]


class MockGenAIClient:
    """Klien Gemini palsu terskrip untuk demo luring (`--mock`) dan unit test UI."""

    def __init__(self, chunk_delay_s: float = 0.025) -> None:
        self._chunk_delay_s = max(0.0, float(chunk_delay_s))
        self.calls: List[Dict[str, Any]] = []

        class _Models:
            def __init__(self, outer: MockGenAIClient) -> None:
                self._outer = outer

            def generate_content(self, **kwargs: Any) -> Any:
                self._outer.calls.append(kwargs)
                parts = self._outer._decide_next_parts(kwargs.get("contents") or [])
                return _resp(parts)

            def generate_content_stream(self, **kwargs: Any) -> Iterator[Any]:
                self._outer.calls.append(kwargs)
                parts = self._outer._decide_next_parts(kwargs.get("contents") or [])
                has_call = any(getattr(p, "function_call", None) is not None for p in parts)
                if has_call:
                    yield _resp(parts)
                    return

                full_text = "".join(getattr(p, "text", "") or "" for p in parts if not getattr(p, "thought", False))
                thoughts = [p for p in parts if getattr(p, "thought", False)]
                if thoughts:
                    yield _resp(thoughts)
                for piece in _chunk_text_for_stream(full_text):
                    if self._outer._chunk_delay_s > 0:
                        time.sleep(self._outer._chunk_delay_s)
                    yield _resp([_part_text(piece)])

        self.models = _Models(self)

    def _decide_next_parts(self, contents: Sequence[Any]) -> List[SimpleNamespace]:
        latest_query, all_texts, tool_obs = _extract_turn_context(contents)
        q_low = latest_query.lower()
        called_names = [name for name, _ in tool_obs]

        # 1. Skenario 4: Self-correction K3 (TECH-02 -> QUALIFICATION_VIOLATION -> TECH-01)
        if (re.search(r"\broy\b", q_low) or "tech-02" in q_low) and "tk-020" in q_low:
            if not tool_obs:
                return [
                    _part_thought("Mencoba menugaskan teknisi Roy (TECH-02) ke tiket TK-020 sesuai permintaan."),
                    _part_call(
                        "update_ticket_status",
                        {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-02"},
                    ),
                ]
            last_name, last_obs = tool_obs[-1]
            err = last_obs.get("error") or {}
            if last_name == "update_ticket_status" and err.get("code") == "USER_DECLINED":
                return [
                    _part_thought("Pengguna membatalkan penugasan tiket melalui konfirmasi."),
                    _part_text(
                        "Aksi penugasan teknisi untuk tiket **TK-020** **dibatalkan oleh pengguna** pada tahap konfirmasi. "
                        "Status tiket di basis data tetap tidak berubah."
                    ),
                ]
            if last_name == "update_ticket_status" and err.get("code") == "QUALIFICATION_VIOLATION" and len(tool_obs) == 1:
                return [
                    _part_thought(
                        "TECH-02 ditolak aturan K3 kelistrikan (QUALIFICATION_VIOLATION). "
                        "Melakukan koreksi mandiri ke TECH-01 (Binsar) yang bersertifikat ELECTRICAL."
                    ),
                    _part_call(
                        "update_ticket_status",
                        {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-01"},
                    ),
                ]
            if last_obs.get("ok"):
                return [
                    _part_thought("Penugasan terkoreksi ke TECH-01 berhasil diverifikasi."),
                    _part_text(
                        "Penugasan awal ke **Roy (TECH-02)** ditolak otomatis oleh sistem karena tiket **TK-020** "
                        "merupakan gangguan kelistrikan (`Mati Listrik` di Labkom 725) yang mewajibkan teknisi bersertifikat K3 kelistrikan.\n\n"
                        "Sistem telah melakukan **koreksi mandiri (self-correction)** dan berhasil menugaskan tiket **TK-020** "
                        "kepada **Binsar (TECH-01)** dengan status **Assigned**."
                    ),
                ]
            return [
                _part_text(f"Pembaruan status TK-020 tidak dapat dilanjutkan: {err.get('message', 'terjadi kendala validasi')}.")
            ]

        # 2. Skenario 3: Korsleting panel server Labkom 725 (RAG + Create Ticket + Route)
        if "725" in q_low and ("korsleting" in q_low or "panel" in q_low or "k3" in q_low):
            if "search_sop_knowledge_base" not in called_names:
                return [
                    _part_thought("Mencari aturan K3 kelistrikan dan kualifikasi teknisi panel server di basis pengetahuan SOP."),
                    _part_call(
                        "search_sop_knowledge_base",
                        {
                            "query": "korsleting panel server K3 kelistrikan teknisi berwenang",
                            "category": "listrik",
                            "top_k": 3,
                        },
                    ),
                ]
            if "create_maintenance_ticket" not in called_names:
                return [
                    _part_thought("Mencoba membuat tiket darurat korsleting panel server Labkom 725."),
                    _part_call(
                        "create_maintenance_ticket",
                        {
                            "location": "Labkom 725",
                            "facility": "Mati Listrik",
                            "issue_description": "Korsleting panel server saat praktikum.",
                            "practicum_active": True,
                            "safety_hazard": True,
                        },
                    ),
                ]
            # Periksa apakah create_maintenance_ticket dibatalkan pengguna
            create_obs = next((obs for n, obs in tool_obs if n == "create_maintenance_ticket"), {})
            create_err = (create_obs.get("error") or {}).get("code")
            if create_err == "USER_DECLINED":
                if "calculate_sla_and_route" not in called_names:
                    return [
                        _part_thought("Pembuatan tiket dibatalkan pengguna; tetap hitung estimasi rute ke Labkom 725 sebagai informasi."),
                        _part_call(
                            "calculate_sla_and_route",
                            {"origin": "Posko Teknisi", "destination": "Labkom 725", "urgency": "tinggi"},
                        ),
                    ]
                route_obs = next((obs for n, obs in tool_obs if n == "calculate_sla_and_route"), {})
                travel_min = (route_obs.get("data") or {}).get("travel_time_minutes", 11.0)
                return [
                    _part_text(
                        "Berdasarkan [SOP-05 - Kelistrikan & Panel Server FITE], penanganan korsleting panel server "
                        "wajib memutus aliran listrik utama terlebih dahulu dan hanya boleh ditangani oleh teknisi kelistrikan "
                        "bersertifikat (**Binsar / TECH-01**).\n\n"
                        "- **Pembuatan Tiket**: **Dibatalkan oleh pengguna** pada langkah konfirmasi (`USER_DECLINED`), sehingga tidak ada tiket baru yang disimpan.\n"
                        f"- **Estimasi Rute**: Dari Posko Teknisi ke Labkom 725 memakan waktu sekitar **{travel_min} menit**."
                    )
                ]

            if "calculate_sla_and_route" not in called_names:
                return [
                    _part_thought("Menghitung rute tercepat A* dari Posko Teknisi menuju Labkom 725."),
                    _part_call(
                        "calculate_sla_and_route",
                        {"origin": "Posko Teknisi", "destination": "Labkom 725", "urgency": "tinggi"},
                    ),
                ]

            route_data = next((obs.get("data", {}) for n, obs in tool_obs if n == "calculate_sla_and_route"), {})
            create_data = create_obs.get("data", {})
            dup_note = (
                f"Terdeteksi tiket aktif serupa (**{create_data.get('existing_ticket', {}).get('ticket_id', 'TK-020')}**) di Labkom 725 sehingga sistem mencegah duplikasi tiket."
                if create_data.get("duplicate_detected")
                else f"Tiket baru **{create_data.get('ticket_id', 'TK-NEW')}** berhasil dibuat."
            )
            travel_min = route_data.get("travel_time_minutes", 11.0)
            path_str = " → ".join(route_data.get("path", ["Posko Teknisi", "Labkom 725"]))
            return [
                _part_thought("Menyusun panduan K3, status tiket/duplikasi, dan rute A* ter-grounding."),
                _part_text(
                    "Penanganan darurat korsleting panel server di **Labkom 725** mengacu pada [SOP-05 - Kelistrikan & Panel Server FITE]:\n\n"
                    "1. **Aturan K3 & Teknisi Berwenang**: Hentikan praktikum sementara, amankan area, dan putus MCB utama bila aman. "
                    "Perbaikan hanya boleh dilakukan oleh teknisi berkeahlian kelistrikan (**Binsar / TECH-01**).\n"
                    f"2. **Status Tiket**: {dup_note}\n"
                    f"3. **Estimasi Rute Teknisi**: Jalur optimal `{path_str}` dengan waktu tempuh **{travel_min} menit** (urgensi tinggi, target SLA 2 jam)."
                ),
            ]

        # 3. Skenario 2: Cek status TK-020 & stok Proyektor Portabel Cadangan
        if "tk-020" in q_low and ("stok" in q_low or "proyektor" in q_low or "cadangan" in q_low):
            if "check_ticket_status" not in called_names:
                return [
                    _part_thought("Memeriksa status terkini tiket TK-020 di basis data operasional."),
                    _part_call("check_ticket_status", {"ticket_id": "TK-020"}),
                ]
            if "check_technician_and_equipment" not in called_names:
                return [
                    _part_thought("Memeriksa stok Proyektor Portabel Cadangan di gudang IT."),
                    _part_call("check_technician_and_equipment", {"equipment_query": "proyektor"}),
                ]
            t_obs = next((obs for n, obs in tool_obs if n == "check_ticket_status"), {})
            e_obs = next((obs for n, obs in tool_obs if n == "check_technician_and_equipment"), {})
            ticket = ((t_obs.get("data") or {}).get("tickets") or [{}])[0]
            equip = ((e_obs.get("data") or {}).get("spare_equipment") or [{}])[0]
            return [
                _part_thought("Merangkum status TK-020 dan ketersediaan perangkat cadangan."),
                _part_text(
                    f"Berikut hasil pemeriksaan operasional terkini:\n\n"
                    f"- **Tiket {ticket.get('ticket_id', 'TK-020')}**: berlokasi di **{ticket.get('location', 'Labkom 725')}** "
                    f"({ticket.get('facility', 'Mati Listrik')}), status saat ini **{ticket.get('status', 'Verified')}**, "
                    f"urgensi **{ticket.get('urgency', 'tinggi')}** (target SLA {ticket.get('sla_hours', 2)} jam).\n"
                    f"- **Stok Perangkat**: **{equip.get('name', 'Proyektor Portabel Cadangan')}** tersedia "
                    f"**{equip.get('available_qty', 2)} unit** di **{equip.get('location', 'Posko Teknisi')}**."
                ),
            ]

        # 4. Skenario 1: Layar presentasi / proyektor Kelas 711
        if "proyektor" in q_low or "layar presentasi" in q_low or "711" in q_low:
            if not tool_obs:
                return [
                    _part_thought("Mencari prosedur penanganan proyektor mati dan target SLA pada basis SOP."),
                    _part_call(
                        "search_sop_knowledge_base",
                        {
                            "query": "prosedur layar presentasi mati total SLA Kelas 711",
                            "category": "proyektor",
                            "top_k": 3,
                        },
                    ),
                ]
            return [
                _part_thought("Menyusun langkah penanganan dan target SLA berdasarkan SOP-01."),
                _part_text(
                    "Berdasarkan [SOP-01 - Penanganan Proyektor/Infokus Rusak], gangguan layar presentasi/proyektor "
                    "yang mati total saat perkuliahan termasuk **prioritas Tinggi**:\n\n"
                    "1. **Verifikasi Awal**: Catat ruang (**Kelas 711**) dan gejala, lalu periksa kabel HDMI serta sumber listrik.\n"
                    "2. **Tindakan Teknisi AV**: Periksa indikator lampu (*Lamp/Temp*) dan bersihkan filter debu bila *overheating*.\n"
                    "3. **Unit Pengganti**: Bila lampu putus, teknisi segera menyediakan **Proyektor Portabel Cadangan** agar kelas tetap berjalan.\n"
                    "4. **Target SLA**: Maksimal **2 jam** sejak laporan diverifikasi (estimasi pengerjaan sekitar **35 menit**)."
                ),
            ]

        # 5. Multi-turn follow-up (merujuk tiket dari percakapan sebelumnya)
        if any(kw in q_low for kw in ("tadi", "sebelumnya", "tersebut", "status tiket", "cek status")):
            # Cari ID tiket di query saat ini atau riwayat teks sebelumnya
            found_ids: List[str] = []
            for txt in all_texts:
                found_ids.extend(_TICKET_ID_RE.findall(txt))
            target_tid = found_ids[-1].upper() if found_ids else "TK-020"
            if not tool_obs:
                return [
                    _part_thought(f"Melacak kembali status tiket {target_tid} dari konteks percakapan sebelumnya."),
                    _part_call("check_ticket_status", {"ticket_id": target_tid}),
                ]
            t_obs = tool_obs[-1][1]
            tickets = (t_obs.get("data") or {}).get("tickets") or []
            if tickets:
                t = tickets[0]
                tech_info = f", ditangani oleh **{t['assigned_tech_id']}**" if t.get("assigned_tech_id") else ", belum ada teknisi ditugaskan"
                return [
                    _part_thought("Menyajikan status terbaru tiket dari basis data SQLite."),
                    _part_text(
                        f"Status terkini tiket **{t['ticket_id']}** ({t['facility']} di **{t['location']}**): "
                        f"**{t['status']}** (urgensi **{t['urgency']}**, SLA {t['sla_hours']} jam{tech_info})."
                    ),
                ]
            return [_part_text(f"Tiket {target_tid} tidak ditemukan pada basis data operasional.")]

        # 6. Fallback umum untuk kueri lain (termasuk OOD yang lolos intent guard)
        if not tool_obs:
            return [
                _part_thought("Memeriksa relevansi pertanyaan terhadap basis pengetahuan SOP FITE."),
                _part_call("search_sop_knowledge_base", {"query": latest_query or "sop fasilitas", "top_k": 3}),
            ]

        last_obs = tool_obs[-1][1]
        if last_obs.get("rejected_ood") or not last_obs.get("found"):
            return [
                _part_thought("Kueri berada di luar cakupan basis pengetahuan fasilitas FITE."),
                _part_text(
                    "Maaf, pertanyaan tersebut berada di luar cakupan basis pengetahuan dan layanan "
                    "pemeliharaan fasilitas FITE IT Del. Silakan ajukan pertanyaan terkait SOP fasilitas, "
                    "tiket kerusakan, teknisi, atau rute penanganan di gedung FITE."
                ),
            ]

        results = last_obs.get("results") or []
        top = results[0]
        doc_id = top.get("doc_id", "SOP-01")
        title = top.get("title", "Dokumen SOP FITE")
        excerpt = str(top.get("text", "")).strip()
        if len(excerpt) > 320:
            excerpt = excerpt[:317] + "..."
        return [
            _part_thought(f"Merangkum informasi ter-grounding dari {doc_id}."),
            _part_text(f"Berdasarkan [{doc_id} - {title}]:\n\n{excerpt}"),
        ]
