# Matriks Keterlacakan Rubrik Tugas 5 (Milestone 5)

Dokumen ini memetakan setiap deskriptor capaian **Skor 100 (Sangat Baik)** pada rubrik Tugas 5 ke fitur yang diimplementasikan (termasuk perombakan UI/UX modern di `docs/10_ui_redesign.md`), berkas kode, pengujian otomatis, dan bukti visual (tangkapan layar), disertai daftar kekurangan/catatan jujur.

---

## 1. Desain Interaksi Human-AI & UX (Bobot 30%)

**Deskriptor Skor 100**: *"Antarmuka web sangat elegan, estetis, responsif, intuitif bagi pengguna bisnis, dan menerapkan prinsip human-agency secara sempurna."*

| Kriteria Deskriptor | Implementasi Fitur | Berkas Kode | Bukti Tes & Visual |
|---|---|---|---|
| **Elegan & estetis** | Tema kustom `create_del_theme()` (palet Navy–Teal IT Del, tipografi *Plus Jakarta Sans* & *JetBrains Mono*, radius konsisten, dukungan mode terang/gelap lewat CSS variables + tombol toggle `☾`). Tata letak satu kolom chat terpusat (`max-width: 820px`) dengan header tipis `56px`. | `src/ui/theme.py`, `src/ui/layout.py` | `desktop_home.png`, `desktop_dark_inspector.png` |
| **Responsif (desktop & mobile)** | Antarmuka satu kolom terpusat di desktop (1440px), Sidebar *Inspektur* geser (`width=420`) tertutup secara default, serta aturan CSS `@media` yang menata header, pemilih peran, kartu intent, dan kotak input secara rapi di layar mobile 390px. | `src/ui/layout.py`, `src/ui/theme.py` | `desktop_home.png`, `mobile_home.png` |
| **Intuitif bagi pengguna bisnis** | Empty state hero + 4 kartu *intent* (*Lapor kerusakan*, *Cek status tiket*, *Tanya SOP & K3*, *Rute & jadwal teknisi*); laci *Contoh skenario ▾* (5 contoh FITE); formulir terstruktur *Lapor cepat*; slot-filling `[[TANYA:...]]` menjadi chip cepat; pemilih peran (`Pelapor` / `Teknisi` / `Admin`); drawer daftar **Tiket** read-only; serta akordeon proses berbahasa awam tanpa jargon di chat. | `src/ui/layout.py`, `src/ui/handlers.py`, `src/agent_core.py` | `tests/test_15_ui_redesign.py` (`test_b`, `test_c_d`, `test_h_i`), `desktop_home.png`, `desktop_tickets_drawer.png` |
| **Prinsip *human-agency* sempurna** | (1) Kartu konfirmasi HITL **inline di chat** (**Setujui & jalankan / Tolak / Ubah detail**) sebelum `create_maintenance_ticket` dan `update_ticket_status` (`USER_DECLINED` jika ditolak; toggle di popover `⚙`, default aktif). (2) Tombol **Stop** membatalkan generasi & konfirmasi tertunda. (3) Tombol **Baru** mereset sesi bersih. (4) Aksi **Ulangi**, **Urungkan (Undo)** yang melindungi catatan write DB, **👍/👎 Feedback**, **Ekspor `.md`**, dan pita sitasi terverifikasi. (5) Gating tombol admin (`--admin` / `MAINTOPS_ADMIN=1`). | `src/agent_core.py` (`confirm_write`), `src/ui/handlers.py`, `src/ui/layout.py` | `tests/test_13_agent_streaming.py`, `tests/test_14_gradio_app.py`, `tests/test_15_ui_redesign.py`, `desktop_hitl_quick.png` |

---

## 2. Kelengkapan Fitur Cerdas & Transparansi (Bobot 40%)

**Deskriptor Skor 100**: *"Seluruh fitur (chat, streaming respons, sitasi grounding interaktif, accordion thought trace, status alat MCP) berfungsi 100% tanpa cela."*

| Kriteria Deskriptor | Implementasi Fitur | Berkas Kode | Bukti Tes & Visual |
|---|---|---|---|
| **Chat multi-turn kontekstual & memori** | `gr.Chatbot` (`MessageDict`) + `gr.State` per sesi; `history` polos bebas HTML; pelacakan `last_context` (chip konteks aktif di atas input), resolusi rujukan anaforis (`resolve_contextual_references`), pemangkasan riwayat > 8 giliran (`trim_history`), serta preferensi peran via `gr.BrowserState`. | `src/ui/handlers.py` (`_build_safe_assistant_history_text`, `resolve_contextual_references`, `trim_history`) | `tests/test_14_gradio_app.py::test_handler_multiturn_followup_keeps_plain_history_without_html`, `tests/test_15_ui_redesign.py::test_e_reference_resolution_and_history_trimming` |
| **Streaming respons, akordeon proses & kartu hasil** | `DelMaintOpsAgent.astream()` memakai `generate_content_stream` (plus fallback pseudo-stream) dan async generator Gradio (`kontrak tuple 8 elemen`); akordeon proses dalam chat (`metadata` `id`/`parent_id`) berbahasa awam; kartu HTML terstruktur aman XSS (`cards.py`) untuk tiket (+ *stepper* 5 status), rute A*, teknisi & stok, jadwal CSP/GA, dan galat ramah + *follow-up chips*. | `src/agent_core.py`, `src/ui/handlers.py`, `src/ui/cards.py` | `tests/test_13_agent_streaming.py` (6/6 lulus), `tests/test_15_ui_redesign.py::test_a_cards_rendering_all_types_and_xss_escaping`, `desktop_cards_followup.png` |
| **Sitasi grounding interaktif** | Penanda `[DOC_ID - Judul]` di jawaban menjadi tautan pill `#source-card-DOC_ID` + pita rujukan (`render_cited_sources_strip`); saat diklik, `CUSTOM_JS` otomatis membuka Sidebar *Inspektur > Sumber*, menyorot kartu dokumen, dan membuka teks chunk penuh. Menampilkan skor cosine, badge `Dikutip di jawaban`, `unverified_doc_mentions`, dan badge OOD `Di luar cakupan (ditolak guard)`. | `src/ui/renderers.py`, `src/ui/cards.py`, `src/ui/theme.py` (`CUSTOM_JS`) | `tests/test_14_gradio_app.py::test_handler_streaming_trace_sources_and_tools_status`, `tests/test_14_gradio_app.py::test_handler_ood_query_displays_guard_badge_without_sources` |
| **Accordion thought trace (*Inspektur > Proses*)** | Accordion `<details class='del-trace-turn'>` per giliran dengan pembaruan real-time dari event `step`; menampilkan ringkasan awam + sub-accordion `Detail teknis` (Thought, Action JSON, Observation dipotong dengan ekspansi penuh, latency ms, badge `Self-Correction` & `Kendala`). | `src/ui/renderers.py` (`render_thought_traces_html`) | `desktop_dark_inspector.png`, `tests/test_14_gradio_app.py` |
| **Status alat MCP & sistem (*Inspektur > Sistem*)** | Kartu 7 alat (1 RAG + 6 MCP) berubah real-time dari `tool_start`/`tool_end` (`Siaga`, `Berjalan...`, `Sukses`, `Galat`, latensi ms, badge `TULIS`); kesehatan Gemini API, ChromaDB, FastMCP, SQLite DB + `Periksa ulang`, serta `Bangun Indeks SOP` dan `Reset Data Tiket` khusus mode `--admin`. | `src/ui/renderers.py`, `src/ui/runtime.py`, `src/ui/layout.py` | `tests/test_14_gradio_app.py::test_gradio_create_app_smoke_and_admin_gating`, `tests/test_14_gradio_app.py::test_handler_reset_ops_db_restores_verified_tk020` |

---

## 3. Stabilitas Integrasi Ujung-ke-Ujung (Bobot 30%)

**Deskriptor Skor 100**: *"Integrasi frontend ke backend LLM, ChromaDB, dan MCP server sangat kokoh, tanpa lag berlebih, dan bebas unhandled exception."*

| Kriteria Deskriptor | Implementasi Fitur | Berkas Kode | Bukti Tes & Visual |
|---|---|---|---|
| **Warm-up latar non-blocking** | `AppRuntime` memuat `SOPVectorStore` dan model Sentence-Transformers di thread latar (~11,2 detik) sementara UI Gradio siap dalam ~257 ms; `get_agent()` berbagi satu vector store antar sesi. | `src/ui/runtime.py` | `docs/m5_performance.md`, `logs/app.log` |
| **Ketahanan & retry/backoff** | Retry eksponensial hingga 5 percobaan untuk error jaringan/408/425/429/5xx pada `generate_content_stream` maupun `generate_content`; `asyncio.to_thread` untuk pencarian ChromaDB agar tidak memblokir event loop. | `src/agent_core.py` | `tests/test_13_agent_streaming.py::test_astream_retry_on_transient_errors_and_friendly_failure` |
| **Bebas unhandled exception & keamanan HTML** | Penanganan input kosong, input > 2000 karakter, escaping HTML/XSS pada `cards.py`, `renderers.py`, dan `handlers.py` agar lulus `sanitize_html=True` Gradio, API key hilang, serta error ChromaDB/MCP/LLM → pesan ramah di UI dan stack trace ke `logs/app.log`. | `src/ui/cards.py`, `src/ui/handlers.py`, `src/ui/renderers.py`, `app.py` | `tests/test_14_gradio_app.py::test_handler_edge_cases_empty_long_and_xss_escaping`, `tests/test_15_ui_redesign.py::test_a_cards_rendering_all_types_and_xss_escaping` |
| **Mode demo luring (`--mock`)** | Klien `MockGenAIClient` (mendukung 5 skenario, slot-filling, Lapor cepat, & multi-turn) + DB `:memory:` pada `--mock` memungkinkan demo penuh tanpa API key atau kuota internet. | `src/ui/mock_client.py`, `app.py` | `tests/test_14_gradio_app.py` (8/8 lulus), `tests/test_15_ui_redesign.py` (6/6 lulus) |
| **Konkurensi & batas queue** | `demo.queue(default_concurrency_limit=4, max_size=24)`, timeout tunggu agen (120s) & HITL (300s), serta SQLite `FacilityOpsStore` dengan `RLock`. | `src/ui/layout.py`, `src/ui/handlers.py`, `src/mcp_server.py` | `docs/m5_performance.md` (3 sesi paralel sukses 0 error dalam 3,19 s) |

---

## Catatan & Kekurangan Jujur

1. **TTFT dari awal submit pada skenario multi-alat (S3)**: Skenario 3 memerlukan beberapa putaran pemanggilan alat ReAct sebelum fase sintesis dimulai, sehingga TTFT token pertama dari awal submit pada uji live tercatat **7.858,5 ms** (di atas target 3.000 ms), walaupun akordeon proses & pembaruan status alat tampil langsung (`first_progress_ms ≈ 0 ms`) dan TTFT fase sintesis setelah alat selesai adalah 0 ms.
2. **Statefulness DB tiket pada mode LIVE**: Pada mode LIVE, eksekusi S4 mengubah status `TK-020` di `data/maintops_ops.db` menjadi `Assigned`. Jika demonstran menjalankan S4 berulang kali tanpa mereset DB, transisi `Assigned -> Assigned` akan ditolak sesuai aturan workflow MCP (`INVALID_STATUS_TRANSITION`). Jalankan server dengan `--admin` (atau `MAINTOPS_ADMIN=1`) agar tombol **Reset Data Tiket** muncul di *Inspektur > Sistem*.
3. **Sifat mode peran (`Pelapor` / `Teknisi` / `Admin`)**: Pemilih peran di header hanya menyesuaikan saran langkah lanjut (`suggest_followups`) untuk mempermudah demo dan **bukan** kontrol otorisasi/RBAC sebenarnya.
4. **Cakupan tangkapan layar UI baru**: Enam tangkapan layar perombakan UI (`desktop_home.png`, `desktop_cards_followup.png`, `desktop_hitl_quick.png`, `desktop_dark_inspector.png`, `desktop_tickets_drawer.png`, `mobile_home.png`) diambil pada mode `--mock` (dengan FastMCP & ChromaDB aktif) pada 18 Desember 2026.
5. **Luaran manual kelompok**: Perekaman video demo <= 3 menit tetap dikerjakan manual oleh kelompok dan tautannya ditempelkan pada `Grup01-Tugas05.pdf` sebelum pengumpulan.
