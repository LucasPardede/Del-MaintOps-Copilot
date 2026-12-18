# Naskah Video Demo (≤ 3 Menit) & Kerangka Laporan `Grup01-Tugas05.pdf`

---

## Bagian A — Naskah Video Demo (Total Durasi: ± 2 Menit 50 Detik)

> **Persiapan sebelum merekam**:
> 1. Pastikan `.env` berisi `GEMINI_API_KEY` valid (atau jalankan `--mock` jika internet kampus tidak stabil; pastikan badge mode `LIVE` / `MOCK` terlihat jelas).
> 2. Buka terminal di root repo, jalankan `uv run python app.py --admin`, tunggu hingga chip status di topbar menampilkan **"Siap · Basis SOP 46 chunk"**.
> 3. Klik **🔍 Inspektur** → buka tab **Sistem**, lalu klik **"Reset Data Tiket"** sekali agar `TK-020` berada di status awal `Verified`, lalu tutup kembali sidebar Inspektur agar tampilan beranda bersih.
> 4. Rekam layar 1920×1080 (atau 1440×900) dengan audio narasi yang jernih.

### Segmen 1 — Pembukaan & Arsitektur Dashboard Modern (0:00 – 0:25 | 25 detik)
- **Aksi Layar**: Tampilkan beranda `Del-MaintOps` (1440px). Sorot topbar tipis `56px` (badge `LIVE`, chip status `Siap`, pemilih peran `Pelapor / Teknisi / Admin`, tombol `Tiket`, `Ekspor`, `Baru`, `⚙`, `🔍 Inspektur`, `☾`), hero sapaan + 4 kartu *intent*, kotak input menyatu, serta tombol **Contoh skenario ▾** dan **Lapor cepat**.
- **Narasi**:
  > "Halo, kami Kelompok 01 FITE IT Del mempersembahkan **Del-MaintOps Copilot** pada Milestone 5. Aplikasi web Gradio ini mengemas seluruh pipeline AI dari Milestone 1 hingga 4—graf rute A*, solver jadwal CSP/GA, RAG SOP ChromaDB, hingga agen ReAct Gemini dan 6 alat FastMCP—ke dalam antarmuka percakapan satu kolom yang bersih, transparan, dan tetap menempatkan manusia sebagai pemegang keputusan akhir."

### Segmen 2 — Skenario 1: RAG SOP, Akordeon Proses, Pita Sitasi & Inspektur (0:25 – 1:00 | 35 detik)
- **Aksi Layar**: Buka **Contoh skenario ▾** dan klik contoh ke-1 (*"Layar presentasi di Kelas 711 mati total..."*). Tunjukkan akordeon proses dalam chat (*Menelusuri permintaan...* → *Selesai menelusuri*) dan streaming token jawaban. Klik tautan sitasi `[📄 SOP-01 - Penanganan Proyektor/Infokus Rusak]` di jawaban atau pita **Rujukan** di bawahnya agar Sidebar **Inspektur** otomatis terbuka di tab **Sumber** dan menyorot kartu `SOP-01` beserta skor kemiripan & cuplikan teksnya. Tunjukkan sebentar tab **Proses** (jejak ReAct & detail teknis).
- **Narasi**:
  > "Saat dosen melaporkan proyektor Kelas 711 mati total, pengguna melihat progres dalam bahasa awam tanpa jargon teknis langsung di dalam percakapan, diikuti jawaban yang mengalir bertahap. Ketika sitasi `[SOP-01]` diklik, panel Inspektur otomatis terbuka pada tab Sumber Rujukan untuk memverifikasi cuplikan dokumen asli beserta skor kemiripannya, sementara tab Proses menyimpan jejak ReAct lengkap bagi auditor teknis."

### Segmen 3 — Skenario 2: Kartu Hasil Terstruktur, Drawer Tiket & Status Sistem (1:00 – 1:25 | 25 detik)
- **Aksi Layar**: Klik **Baru**, pilih contoh ke-2 (*"Tolong cek status tiket TK-020 saat ini dan apakah masih ada stok Proyektor Portabel Cadangan?"*). Sorot **Kartu Tiket** `TK-020` (stepper 5 status + urgensi) dan **Kartu Teknisi & Perangkat Cadangan** (kapasitas shift & stok 2 unit). Buka sekilas tab **Sistem** di Inspektur (status 7 alat & kesehatan 4 subsistem) serta drawer **Tiket** read-only di topbar.
- **Narasi**:
  > "Untuk data operasional terkini, agen memanggil server FastMCP dan menampilkan hasilnya sebagai kartu terstruktur—lengkap dengan stepper status tiket, sisa kapasitas shift teknisi, dan stok gudang—bukan sekadar teks polos. Staf juga dapat memeriksa kesehatan subsistem di Inspektur atau memfilter daftar tiket aktif lewat tombol Tiket."

### Segmen 4 — Skenario 4 & Lapor Cepat: K3 Self-Correction + HITL Inline (1:25 – 2:15 | 50 detik)
- **Aksi Layar**:
  1. Klik **Baru**, pilih contoh ke-4 (*"Tugaskan teknisi Roy (TECH-02) untuk menangani tiket TK-020 dengan status Assigned."*).
  2. Saat kartu kuning **Konfirmasi Diperlukan** muncul inline di chat untuk `TECH-02`, klik **Setujui & jalankan**. Server MCP menolak `TECH-02` (aturan K3 listrik) dan agen melakukan **self-correction** mengusulkan `TECH-01` (Binsar). Ketika konfirmasi kedua muncul untuk `TECH-01`, klik **Setujui & jalankan**, lalu perlihatkan badge *Kendala* & *Self-Correction* di *Inspektur > Proses*.
  3. Klik **Lapor cepat** di bawah kotak input untuk menunjukkan formulir terstruktur; kirim laporan atau klik contoh ke-3 lalu klik **Tolak** (atau **Ubah detail**) pada kartu HITL untuk membuktikan penolakan membatalkan mutasi DB (`USER_DECLINED`).
- **Narasi**:
  > "Prinsip *human-agency* kami terapkan lewat konfirmasi inline sebelum aksi yang mengubah data. Saat diminta menugaskan teknisi non-listrik Roy (`TECH-02`) ke gangguan panel server `TK-020`, server MCP menolak berdasarkan aturan K3. Agen melakukan koreksi mandiri ke teknisi listrik bersertifikat Binsar (`TECH-01`), dan tetap meminta persetujuan manusia sebelum mengeksekusi penugasan. Pengguna juga dapat menolak atau memilih Ubah detail agar basis data tetap aman."

### Segmen 5 — Skenario 5 (OOD Guard), Memori Multi-Turn & Penutup (2:15 – 2:50 | 35 detik)
- **Aksi Layar**:
  1. Uji contoh ke-5 (*"harga tiket pesawat Jakarta ke Medan"*). Tunjukkan penolakan sopan instan tanpa memanggil LLM dan chip pengalihan topik FITE.
  2. Di percakapan yang sama setelah mengecek `TK-020` (atau menggunakan chip konteks aktif di atas input), ketik `"bagaimana status tiket tadi?"` → tunjukkan resolusi rujukan kontekstual mengingat `TK-020`, diikuti *follow-up chips* serta tombol **Ekspor** `.md` dan toggle tema gelap **☾**.
- **Narasi**:
  > "Pertanyaan di luar cakupan seperti harga tiket pesawat ditolak seketika oleh guard deterministik tanpa biaya LLM. Pada percakapan multi-turn, sistem melacak konteks aktif sehingga pertanyaan lanjutan seperti 'bagaimana status tiket tadi?' langsung dipahami secara akurat, lengkap dengan saran langkah lanjut, mode gelap, dan ekspor percakapan ke Markdown. Sekian demonstrasi dari Kelompok 01, terima kasih."

---

## Bagian B — Kerangka Laporan `Grup01-Tugas05.pdf`

Laporan disusun menggunakan template resmi FITE IT Del (`10S3001 – Kecerdasan Buatan (+P)`, Dosen Pengampu: `Samuel Indra Gunawan Situmeang, S.T.I., M.Sc.`) dengan struktur bab berikut:

1. **Halaman Sampul & Identitas Kelompok**
   - Judul: *Del-MaintOps Copilot: Purwarupa Antarmuka Web Interaktif Berbasis Gradio & Integrasi Sistem*
   - Daftar Anggota & NIM: Lucas Pardede (`12S24015`), Ika Maria Manurung (`12S24021`), Geralda Natali Gultom (`12S24051`)
   - Tautan Repositori GitHub (`main`, commit `5c33a28`) & tempat tautan Video Demo (≤ 3 menit).
2. **Bab 1 — Tujuan, Latar Belakang Bisnis & Ruang Lingkup**: integrasi M1–M4 ke antarmuka web modern berbasis Gradio (`app.py`, `src/ui/*`) pada tiga pilar rubrik (UX & Human-Agency 30%, Fitur Cerdas & Transparansi 40%, Stabilitas Integrasi 30%).
3. **Bab 2 — Arsitektur Sistem Ujung-ke-Ujung**: diagram arsitektur UI satu kolom + Sidebar Inspektur + `AppRuntime` ↔ `DelMaintOpsAgent.astream()` ↔ RAG ChromaDB & FastMCP (6 alat) + SQLite / A* / CSP-GA, kontrak tuple 8 elemen (`_pack`), serta alur event & slot-filling (`docs/10_ui_redesign.md`).
4. **Bab 3 — Desain Interaksi Human-AI & UX**: tata letak satu kolom terpusat (`820px`), header `56px`, hero + 4 kartu *intent*, *Lapor cepat*, slot-filling `[[TANYA:...]]`, pemilih peran (`Pelapor`/`Teknisi`/`Admin`) beserta batasan jujurnya, konfirmasi HITL inline (*Setujui & jalankan / Tolak / Ubah detail*), kontrol *Stop/Baru/Retry/Undo/Like/Ekspor*, drawer **Tiket** read-only, gating `--admin`, dan manajemen memori multi-turn (`resolve_contextual_references`, `trim_history`).
5. **Bab 4 — Implementasi Fitur Cerdas & Transparansi**: streaming token & akordeon proses bahasa awam, kartu hasil terstruktur aman XSS (`src/ui/cards.py`), pita sitasi & Sidebar *Inspektur* (*Proses*, *Sumber*, *Sistem*), serta ketahanan (`AppRuntime` warm-up, retry/backoff 5x, `MockGenAIClient`).
6. **Bab 5 — Hasil Pengujian, QA Visual & Evaluasi Performa**: hasil `uv run pytest -q` (**15 berkas tes, 136/136 lulus dalam 51,98 detik**, mencakup `test_13`, `test_14`, dan `test_15_ui_redesign.py`), benchmark live Gemini `gemini-3.5-flash-lite` & uji konkurensi 3 sesi paralel (`docs/m5_performance.md`), serta 6 tangkapan layar UI baru (`desktop_home.png`, `desktop_cards_followup.png`, `desktop_hitl_quick.png`, `desktop_dark_inspector.png`, `desktop_tickets_drawer.png`, `mobile_home.png`).
7. **Bab 6 — Kendala yang Dihadapi & Solusi**: cold-load embedding, pembatasan `sanitize_html=True` Gradio terhadap inline CSS, keterpaparan tombol admin di UI publik, riwayat chat terlalu panjang & rujukan anaforis, serta mutasi `TK-020` saat demo berulang.
8. **Bab 7 — Pembagian Kerja Anggota & Penutup**: kontribusi terperinci Lucas Pardede (`12S24015`), Ika Maria Manurung (`12S24021`), dan Geralda Natali Gultom (`12S24051`).
