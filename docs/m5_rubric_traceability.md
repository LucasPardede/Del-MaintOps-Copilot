# Matriks Keterlacakan Rubrik Tugas 5 (Milestone 5)

Dokumen ini memetakan setiap deskriptor capaian **Skor 100 (Sangat Baik)** pada rubrik Tugas 5 ke fitur yang diimplementasikan, berkas kode, pengujian otomatis, dan bukti visual (tangkapan layar), disertai daftar kekurangan/catatan jujur.

---

## 1. Desain Interaksi Human-AI & UX (Bobot 30%)

**Deskriptor Skor 100**: *"Antarmuka web sangat elegan, estetis, responsif, intuitif bagi pengguna bisnis, dan menerapkan prinsip human-agency secara sempurna."*

| Kriteria Deskriptor | Implementasi Fitur | Berkas Kode | Bukti Tes & Visual |
|---|---|---|---|
| **Elegan & estetis** | Tema kustom `create_del_theme()` (palet Navy–Teal IT Del, tipografi *Plus Jakarta Sans* & *JetBrains Mono*, radius konsisten, dukungan mode terang/gelap lewat CSS variables). | `src/ui/theme.py` | `desktop_00_home.png`, `desktop_01_s1_trace.png` |
| **Responsif (desktop & mobile)** | Tata letak 2 kolom (`scale=7` / `scale=5`) pada desktop 1440px dan menumpuk vertikal otomatis di bawah 960px tanpa overflow horizontal pada 390px. | `src/ui/layout.py`, `src/ui/theme.py` | Verifikasi DOM Playwright (`horizontalOverflow: False`, `overlap: False` di 1440px & 390px); `mobile_01_s1_sop.png`, `mobile_03_s3_hitl.png` |
| **Intuitif bagi pengguna bisnis** | Label 100% berbahasa Indonesia tanpa jargon teknis di tampilan utama; ringkasan langkah ReAct 1 kalimat bahasa awam; 5 contoh skenario nyata FITE (`gr.Examples`); pesan sambutan & validasi ramah. | `src/ui/layout.py`, `src/ui/renderers.py` | `desktop_00_home.png`, `desktop_01_s1_trace.png` |
| **Prinsip *human-agency* sempurna** | (1) Toggle konfirmasi tulis (default ON) + panel **Setujui & Jalankan / Tolak Aksi** sebelum `create_maintenance_ticket` dan `update_ticket_status` (`USER_DECLINED` jika ditolak). (2) Tombol **Stop** membatalkan generasi & konfirmasi yang menunggu. (3) Tombol **Percakapan Baru** mereset sesi bersih. (4) Penanda sitasi interaktif agar pengguna dapat memverifikasi sumber SOP sendiri. | `src/agent_core.py` (`confirm_write`), `src/ui/handlers.py`, `src/ui/layout.py` | `tests/test_13_agent_streaming.py::test_astream_confirm_write_declined_blocks_db_mutation`, `tests/test_14_gradio_app.py::test_handler_hitl_confirm_write_declined_blocks_db_mutation`, `desktop_03a_hitl_confirm.png` |

---

## 2. Kelengkapan Fitur Cerdas & Transparansi (Bobot 40%)

**Deskriptor Skor 100**: *"Seluruh fitur (chat, streaming respons, sitasi grounding interaktif, accordion thought trace, status alat MCP) berfungsi 100% tanpa cela."*

| Kriteria Deskriptor | Implementasi Fitur | Berkas Kode | Bukti Tes & Visual |
|---|---|---|---|
| **Chat multi-turn kontekstual** | `gr.Chatbot` (`MessageDict`) + `gr.State` per sesi; `history` hanya menyimpan teks jawaban polos (bebas HTML trace/pill) dengan ringkasan ID tiket/dokumen aman agar follow-up seperti *"bagaimana status tiket tadi?"* tetap akurat. | `src/ui/handlers.py` (`_build_safe_assistant_history_text`) | `tests/test_14_gradio_app.py::test_handler_multiturn_followup_keeps_plain_history_without_html` |
| **Streaming respons & progres tahap** | `DelMaintOpsAgent.astream()` memakai `generate_content_stream` (plus fallback pseudo-stream) dan async generator Gradio; bar tahap berjalan (*Memeriksa cakupan → Mencari SOP → Memanggil alat → Menyusun jawaban*). | `src/agent_core.py`, `src/ui/handlers.py`, `src/ui/renderers.py` | `tests/test_13_agent_streaming.py` (6/6 lulus), `docs/m5_performance.md` |
| **Sitasi grounding interaktif** | Penanda `[DOC_ID - Judul]` di jawaban dirender sebagai pill tautan `#source-card-DOC_ID`; saat diklik otomatis berpindah ke tab **Sumber Rujukan**, menyorot kartu dokumen, dan membuka teks chunk penuh. Menampilkan skor cosine (progress bar), badge `Dikutip di jawaban`, peringatan `unverified_doc_mentions`, serta badge OOD `Di luar cakupan (ditolak guard)`. | `src/ui/renderers.py`, `src/ui/theme.py` (`CUSTOM_JS`) | `desktop_01b_s1_sources.png`, `desktop_05_s5_ood.png`, Playwright `[INTERACTIVE CITATION] source-card-SOP-01 open=True` |
| **Accordion thought trace** | Accordion `<details class='del-trace-turn'>` per giliran dengan pembaruan real-time dari event `step`; menampilkan ringkasan awam + sub-accordion `Detail teknis` (Thought, Action JSON, Observation dipotong dengan ekspansi penuh, latency, badge `Self-Correction` & `Kendala`). | `src/ui/renderers.py` (`render_thought_traces_html`) | `desktop_01_s1_trace.png`, `desktop_03b_s3_completed.png`, `desktop_04_s4_self_correction.png` |
| **Status alat MCP & sistem** | Kartu 7 alat (1 RAG + 6 MCP) berubah real-time dari `tool_start`/`tool_end` (`Siaga`, `Berjalan...`, `Sukses`, `Galat`, latensi ms, badge `TULIS`); kartu kesehatan Gemini API, ChromaDB (jumlah chunk), FastMCP (6 alat), SQLite DB (jumlah tiket) + tombol `Periksa ulang`, `Bangun Indeks SOP`, dan `Reset Data Tiket`. | `src/ui/renderers.py`, `src/ui/runtime.py`, `src/ui/layout.py` | `desktop_02_s2_mcp_status.png`, `tests/test_14_gradio_app.py::test_handler_clear_and_refresh_health` |

---

## 3. Stabilitas Integrasi Ujung-ke-Ujung (Bobot 30%)

**Deskriptor Skor 100**: *"Integrasi frontend ke backend LLM, ChromaDB, dan MCP server sangat kokoh, tanpa lag berlebih, dan bebas unhandled exception."*

| Kriteria Deskriptor | Implementasi Fitur | Berkas Kode | Bukti Tes & Visual |
|---|---|---|---|
| **Warm-up latar non-blocking** | `AppRuntime` memuat `SOPVectorStore` dan model Sentence-Transformers di thread latar (~8–11 detik) sementara UI Gradio siap dalam ~257 ms; `get_agent()` berbagi satu vector store antar sesi. | `src/ui/runtime.py` | `docs/m5_performance.md`, log `app.log` |
| **Ketahanan & retry/backoff** | Retry eksponensial hingga 5 percobaan untuk error jaringan/408/425/429/5xx pada `generate_content_stream` maupun `generate_content`; `asyncio.to_thread` untuk pencarian ChromaDB agar tidak memblokir event loop. | `src/agent_core.py` | `tests/test_13_agent_streaming.py::test_astream_retry_on_transient_errors_and_friendly_failure` |
| **Bebas unhandled exception** | Penanganan input kosong, input > 2000 karakter, escaping HTML/XSS pada panel trace/sumber, API key hilang, error ChromaDB/MCP/LLM → pesan ramah di UI dan stack trace dicatat ke `logs/app.log`. | `src/ui/handlers.py`, `src/ui/renderers.py`, `app.py` | `tests/test_14_gradio_app.py::test_handler_edge_cases_empty_long_and_xss_escaping` |
| **Mode demo luring (`--mock`)** | Klien `MockGenAIClient` + DB `:memory:` pada `--mock` memungkinkan demo 5 skenario + follow-up multi-turn berjalan penuh tanpa API key atau kuota internet. | `src/ui/mock_client.py`, `app.py` | `tests/test_14_gradio_app.py` (7/7 lulus), seluruh QA Playwright |
| **Konkurensi & batas queue** | `demo.queue(default_concurrency_limit=4, max_size=24)`, timeout tunggu agen & HITL, serta SQLite `FacilityOpsStore` dengan `RLock`. | `src/ui/layout.py`, `src/ui/handlers.py`, `src/mcp_server.py` | `docs/m5_performance.md` (3 sesi paralel sukses 0 error dalam 3,19 s) |

---

## Catatan & Kekurangan Jujur

1. **TTFT dari awal submit pada skenario multi-alat (S3)**: Skenario 3 memerlukan beberapa putaran pemanggilan alat ReAct sebelum fase sintesis dimulai, sehingga TTFT token pertama dari awal submit pada uji live tercatat **7.858,5 ms** (di atas target 3.000 ms), walaupun progres tahap & kartu alat tampil dalam < 100 ms dan TTFT fase sintesis setelah alat selesai adalah 0 ms.
2. **Statefulness DB tiket pada mode LIVE**: Pada mode LIVE, eksekusi S4 mengubah status `TK-020` di `data/maintops_ops.db` menjadi `Assigned`. Jika demonstran menjalankan S4 berulang kali tanpa mereset DB, transisi `Assigned -> Assigned` akan ditolak sesuai aturan workflow MCP (`INVALID_STATUS_TRANSITION`). Tersedia tombol **Reset Data Tiket** di tab *Status Alat MCP* untuk mengembalikan kondisi awal 10 tiket.
3. **Pengujian visual browser**: Tangkapan layar Playwright dijalankan pada mode `--mock` (memakai FastMCP & ChromaDB asli) agar deterministik; responsivitas & tata letak identik dengan mode LIVE.
4. **Luaran manual kelompok**: Perekaman video demo <= 3 menit dan penyusunan dokumen PDF final `Grup01-Tugas05.pdf` dikerjakan manual oleh kelompok berdasarkan naskah & kerangka di `docs/m5_video_script_and_report_outline.md`.
