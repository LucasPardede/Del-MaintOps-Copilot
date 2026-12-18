# Naskah Video Demo (≤ 3 Menit) & Kerangka Laporan `Grup01-Tugas05.pdf`

---

## Bagian A — Naskah Video Demo (Total Durasi: ± 2 Menit 50 Detik)

> **Persiapan sebelum merekam**:
> 1. Pastikan `.env` berisi `GEMINI_API_KEY` valid (atau jalankan `--mock` jika internet kampus tidak stabil; pastikan badge mode terlihat jelas).
> 2. Buka terminal di root repo, jalankan `uv run python app.py`, tunggu hingga badge kanan atas menampilkan **"Basis SOP siap (46 chunk)"**.
> 3. Buka tab **Status Alat MCP**, klik **"Reset Data Tiket"** sekali agar `TK-020` berada di status awal `Verified`.
> 4. Rekam layar 1920×1080 (atau 1440×900) dengan audio narasi yang jernih.

### Segmen 1 — Pembukaan & Arsitektur Dashboard (0:00 – 0:25 | 25 detik)
- **Aksi Layar**: Tampilkan halaman utama `Del-MaintOps Copilot` (1440px). Sorot header (badge `MODE LIVE` / `Model: gemini-3.5-flash-lite` / `Basis SOP siap`), kolom kiri (chat, toggle HITL aktif, 5 contoh skenario), dan 3 tab transparansi di kanan (*Jejak ReAct*, *Sumber Rujukan*, *Status Alat MCP*).
- **Narasi**:
  > "Halo, kami Kelompok 01 FITE IT Del mempersembahkan **Del-MaintOps Copilot** pada Milestone 5. Aplikasi Gradio ini mengemas seluruh pipeline AI dari Milestone 1 hingga 4—mulai dari graf rute A*, solver jadwal CSP/GA, basis vektor SOP ChromaDB, hingga agen ReAct Gemini dan 6 alat operasional FastMCP—ke dalam satu antarmuka bisnis yang transparan dan kendali manusia (*Human-in-the-Loop*) penuh."

### Segmen 2 — Skenario 1: RAG SOP, Streaming Token, Trace & Sitasi Interaktif (0:25 – 1:00 | 35 detik)
- **Aksi Layar**: Klik contoh ke-1 (*"Layar presentasi di Kelas 711 mati total..."*) lalu klik **Kirim**. Tunjukkan indikator tahap bergerak (*Memeriksa cakupan → Mencari SOP → Menyusun jawaban*), streaming token jawaban di chatbot, dan accordion **Jejak ReAct** di kanan (ringkasan awam + buka sub-accordion *Detail teknis*). Lalu klik pill sitasi `[📄 SOP-01 - Penanganan Proyektor/Infokus Rusak]` di dalam jawaban untuk melompat ke tab **Sumber Rujukan** dan menyorot cuplikan chunk serta bar skor kemiripan.
- **Narasi**:
  > "Pada skenario pertama, saat dosen melaporkan layar proyektor Kelas 711 mati total, pengguna langsung melihat progres tahapan dan jawaban yang mengalir bertahap. Di panel kanan, pengguna bisnis dapat membaca ringkasan penalaran dalam bahasa awam atau membuka detail teknis JSON-nya. Saat tautan sitasi `[SOP-01]` diklik, dashboard otomatis membuka kartu sumber rujukan lengkap dengan skor kemiripan semantik dan cuplikan teks SOP aslinya."

### Segmen 3 — Skenario 2: Alat MCP & Status Alat Real-Time (1:00 – 1:25 | 25 detik)
- **Aksi Layar**: Pindah ke tab **Status Alat MCP**, klik **Percakapan Baru**, pilih contoh ke-2 (*"Tolong cek status tiket TK-020 saat ini..."*) lalu klik **Kirim**. Sorot indikator alat `check_ticket_status` dan `check_technician_and_equipment` berubah menjadi `Berjalan...` lalu `Sukses` beserta latensi ms dan indikator kesehatan 4 subsistem.
- **Narasi**:
  > "Untuk pertanyaan operasional terkini, agen memanggil server FastMCP—bukan menebak dari memori model. Pada tab Status Alat MCP, kita dapat memantau tujuh alat yang tersedia, penanda alat tulis, latensi eksekusi masing-masing alat secara langsung, serta status kesehatan API, ChromaDB, server MCP, dan basis data tiket SQLite."

### Segmen 4 — Skenario 4 & 3: K3 Self-Correction + Konfirmasi Human-in-the-Loop (1:25 – 2:15 | 50 detik)
- **Aksi Layar**:
  1. Klik **Percakapan Baru**, pilih contoh ke-4 (*"Tugaskan teknisi Roy (TECH-02) untuk menangani tiket TK-020 dengan status Assigned."*), klik **Kirim**.
  2. Saat panel kuning **Konfirmasi Diperlukan** muncul untuk `TECH-02`, klik **Setujui & Jalankan**. Sistem menolak `TECH-02` (`QUALIFICATION_VIOLATION` aturan K3 listrik) dan agen melakukan **self-correction** mengusulkan `TECH-01` (Binsar); ketika panel konfirmasi kedua muncul untuk `TECH-01`, klik **Setujui & Jalankan**. Buka tab **Jejak ReAct** untuk menunjukkan badge merah *Kendala* pada Iterasi 1 dan badge hijau *Self-Correction* pada Iterasi 2.
  3. (Opsional singkat jika waktu cukup, atau tunjukkan **Tolak Aksi** pada contoh ke-3 korsleting Labkom 725): klik contoh ke-3, saat konfirmasi `create_maintenance_ticket` muncul, klik **Tolak Aksi** untuk memperlihatkan bahwa aksi tulis benar-benar dibatalkan (`USER_DECLINED`) tanpa mengubah database.
- **Narasi**:
  > "Prinsip *human-agency* kami terapkan lewat konfirmasi eksplisit sebelum aksi yang mengubah data. Saat diminta menugaskan teknisi non-listrik Roy (`TECH-02`) ke gangguan panel server `TK-020`, server MCP menolak berdasarkan aturan K3. Agen membaca pesan galatnya, melakukan koreksi mandiri ke teknisi listrik bersertifikat Binsar (`TECH-01`), dan tetap meminta persetujuan manusia sebelum mengeksekusi penugasan. Pengguna juga dapat menolak aksi kapan saja untuk membatalkan penulisan ke basis data."

### Segmen 5 — Skenario 5 (OOD Guard) & Multi-Turn Follow-Up + Penutup (2:15 – 2:50 | 35 detik)
- **Aksi Layar**:
  1. Uji contoh ke-5 (*"harga tiket pesawat Jakarta ke Medan"*). Tunjukkan penolakan instan tanpa memanggil LLM dan tab **Sumber Rujukan** menampilkan badge *"Di luar cakupan (ditolak guard)"*.
  2. Lanjutkan di percakapan yang sama (atau setelah cek `TK-020`) dengan mengetik follow-up: `"bagaimana status tiket tadi?"` -> tunjukkan agen mengingat `TK-020` dari konteks multi-turn dan menjawab akurat tanpa kebocoran HTML.
- **Narasi**:
  > "Terakhir, pertanyaan di luar cakupan fasilitas seperti tiket pesawat langsung ditolak oleh guard deterministik tanpa biaya pemanggilan LLM dan tanpa sitasi palsu. Pada sesi multi-turn, pengguna juga dapat menanyakan tindak lanjut seperti 'bagaimana status tiket tadi?' dan agen tetap menjaga konteks percakapan dengan aman. Sekian demonstrasi Del-MaintOps Copilot dari Kelompok 01, terima kasih."

---

## Bagian B — Kerangka Laporan `Grup01-Tugas05.pdf`

Susun laporan menggunakan template resmi FITE IT Del (header: `10S3001 – Kecerdasan Buatan (+P)`, Dosen Pengampu: `Samuel Indra Gunawan Situmeang, S.T.I., M.Sc.`) dengan struktur bab berikut:

1. **Halaman Sampul & Identitas Kelompok**
   - Judul: *Tugas 5 (Milestone 5): Purwarupa Antarmuka Web Interaktif Berbasis Gradio & Integrasi Sistem — Del-MaintOps Copilot*
   - Daftar Anggota & NIM:
     - Lucas Pardede (`12S24015`) — *AI Architect & Model Lead*
     - Ika Maria Manurung (`12S24021`) — *Data Modeler & Knowledge Engineer*
     - Geralda Natali Gultom (`12S24051`) — *QA & Interface Lead*
   - Tautan Repositori GitHub & Tautan Video Demo (Google Drive / YouTube *unlisted*).

2. **Bab 1 — Tujuan, Latar Belakang Bisnis & Ruang Lingkup**
   - Masalah adopsi AI di operasional fasilitas FITE IT Del (kebutuhan kecepatan, transparansi penalaran, verifikasi SOP, dan kendali persetujuan staf sebelum mutasi tiket).
   - Ruang lingkup integrasi M1–M4 ke antarmuka web Gradio `app.py`.

3. **Bab 2 — Arsitektur Sistem Ujung-ke-Ujung**
   - Diagram arsitektur Mermaid (dari `README.md` bagian M5) yang memetakan Lapisan UI Gradio (`app.py`, `src/ui/*`) ↔ Orkestrator ReAct Streaming (`src/agent_core.py`) ↔ ChromaDB RAG (`SOPVectorStore`) ↔ Server FastMCP (`src/mcp_server.py`) ↔ SQLite, A*/UCS, dan CSP/GA.
   - Penjelasan alur event `astream` (`status`, `tool_start`, `tool_end`, `step`, `token`, `done`, `error`) dan warm-up latar non-blocking.

4. **Bab 3 — Desain Interaksi Human-AI & UX**
   - Rasional tata letak 2 kolom desktop / tumpuk mobile, palet Navy–Teal IT Del, mode terang-gelap, serta bahasa non-teknis untuk pengguna bisnis.
   - Penerapan prinsip *Human-Agency*: konfirmasi HITL (`confirm_write`), tombol Stop, Reset Percakapan, dan verifikasi sitasi interaktif.
   - Strategi manajemen sesi multi-turn (`history` polos bebas HTML + ringkasan ID konteks aman melewati `wrap_user_input`).

5. **Bab 4 — Implementasi Fitur Cerdas & Transparansi**
   - Streaming token (`generate_content_stream` + fallback pseudo-stream) & indikator tahapan berjalan.
   - Accordion Jejak Penalaran ReAct (`<details>`, ringkasan awam + *Detail teknis*, badge *Self-Correction*).
   - Panel Sumber Rujukan & tautan sitasi interaktif (`#source-card-DOC_ID`, progress bar similarity, peringatan `unverified_doc_mentions`, guard OOD).
   - Panel Status 7 Alat & Kesehatan Subsistem (live update + `Periksa ulang`, `Bangun Indeks SOP`, `Reset Data Tiket`).

6. **Bab 5 — Hasil Pengujian, QA Visual & Evaluasi Performa**
   - Ringkasan suite pytest (129/129 lulus, termasuk `test_13_agent_streaming.py` dan `test_14_gradio_app.py`).
   - Tabel hasil 5 skenario live (`docs/m5_performance.md`): TTFT, total latensi, status, sitasi, serta analisis jujur mengapa S3 > 3s dari awal submit.
   - Uji konkurensi 3 sesi paralel (3.190,1 ms wall-clock, 0 error).
   - Bukti tangkapan layar QA visual dari `docs/screenshots/` (desktop 1440px & mobile 390px: beranda, trace + sitasi interaktif, status MCP, konfirmasi HITL, self-correction, OOD guard, dan tampilan mobile).
   - Matriks keterlacakan rubrik (`docs/m5_rubric_traceability.md`).

7. **Bab 6 — Kendala yang Dihadapi & Solusi**
   - Cold-load model embedding (~8–11 detik) → diselesaikan dengan background warm-up non-blocking & deteksi cache offline HuggingFace (`HF_HUB_OFFLINE`).
   - Overlay loading Gradio menghalangi input saat generator aktif → `show_progress="hidden"` + bar tahap khusus.
   - Buffer pipe Windows saat meluncurkan subproses MCP/Rich → dokumentasi logging terpusat ke `logs/app.log` + isolasi SQLite `:memory:` pada mode `--mock`.
   - Status tiket `TK-020` termutasi setelah uji S4 → penambahan tombol `Reset Data Tiket` untuk kesiapan live demo.

8. **Bab 7 — Pembagian Kerja Anggota & Penutup**
   - **Lucas Pardede (`12S24015`) — AI Architect**: Pengembangan `DelMaintOpsAgent.astream`, retry/backoff eksponensial, hook `confirm_write`, arsitektur `AppRuntime` warm-up, optimasi konkurensi & stabilitas backend.
   - **Ika Maria Manurung (`12S24021`) — Data Modeler**: Kurasi 5 skenario contoh operasional & follow-up multi-turn, validasi konsistensi sitasi korpus SOP-01–KB-15, skenario `MockGenAIClient`, serta dukungan penyusunan laporan.
   - **Geralda Natali Gultom (`12S24051`) — QA & Interface Lead**: Perancangan tema & CSS responsif (`src/ui/theme.py`), implementasi komponen Gradio (`app.py`, `src/ui/layout.py`, `renderers.py`, `handlers.py`), pengujian `test_13`/`test_14`, QA visual Playwright (1440px & 390px), dan benchmark performa live.
