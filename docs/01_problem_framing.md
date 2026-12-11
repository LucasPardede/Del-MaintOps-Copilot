# Bab 1 — Pendahuluan & Latar Belakang Masalah Bisnis
## Del-MaintOps Copilot: Generative AI-Driven Facility Recommendation & Decision Support System for FITE IT Del

### 1.1 Profil Organisasi & Konteks Domain
Fakultas Informatika dan Teknik Elektro (FITE) Institut Teknologi Del mengelola ruang kelas multimedia (`Kelas 711, 712, 721, 722`, `Ruang Kelas 301`), laboratorium komputer dan praktikum (`Labkom 713–716, 723–726`, `Lab RPL`, `Lab Jaringan`), ruang kolaborasi (`Idea Hub`), serta fasilitas penunjang umum (`Saung`, `Toilet Lt.1`) yang digunakan ratusan mahasiswa setiap hari. Setiap ruangan bergantung pada perangkat pendukung — proyektor/infokus, pendingin ruangan (AC), jaringan komputer/LAN/WiFi, kelistrikan/panel server, Idea Hub, CCTV, serta PC/periferal lab — yang rutin mengalami gangguan operasional.

### 1.2 Rumusan Masalah Bisnis (Pain Points)
Proses pelaporan dan penanganan kerusakan fasilitas di FITE sebelumnya bersifat informal dan tidak terpusat:

1. **Pelaporan tidak terstruktur** — laporan tersebar melalui grup WhatsApp, chat pribadi ke staf, atau lisan langsung tanpa ID tiket, kategori SOP, maupun jejak status yang bisa ditelusuri.
2. **Tidak ada mekanisme prioritas formal** — gangguan kritis (mis. panel listrik korslet atau jaringan lab mati saat jam praktikum) sering tertunda karena ditangani setara dengan kerusakan minor (mis. stop kontak kendor atau kursi saung rusak).
3. **Minim akses cepat ke SOP & batasan keahlian** — teknisi maupun mahasiswa piket kesulitan menemukan SOP penanganan yang tepat untuk kalimat keluhan non-literal, serta berisiko salah menugaskan teknisi (mis. teknisi jaringan menangani panel listrik).
4. **Tidak terukurnya Service Level Agreement (SLA) & rute teknisi** — ketiadaan pencatatan waktu lapor vs tenggat SLA (`1 / 2 / 24 / 72 jam`) dan rute fisik antar lantai menghambat evaluasi kinerja sarpras.
5. **Duplikasi laporan** — kerusakan yang sama pada ruangan dan kategori yang sama dilaporkan berulang tanpa penggabungan log pendukung.

### 1.3 Alur Kerja Terpadu Sistem (End-to-End Operational Workflow)
Agar alur kerja stabil dari pelaporan hingga penutupan tiket, Del-MaintOps Copilot menerapkan satu alur kerja deterministik 5 tahap yang menghubungkan Milestone 1, 2, dan 3:

```mermaid
flowchart LR
    S1["1. Pelaporan & Validasi<br/>(Lokasi valid, cek duplikat)"] --> S2["2. Deteksi SOP & Urgensi<br/>(Keyword + Semantic Search M3<br/>+ OOD Guardrail)"]
    S2 --> S3["3. Antrean Prioritas<br/>(PriorityTicketQueue heapq<br/>Kritis > Tinggi > Sedang > Rendah)"]
    S3 --> S4["4. Navigasi & Penjadwalan<br/>(M1: UCS / A* Graph Search<br/>M2: CSP AC-3 / GA Solver)"]
    S4 --> S5["5. Eksekusi SOP & Audit SLA<br/>(Reported -> Verified -> Assigned<br/>-> In Progress -> Resolved)"]
```

Setiap tahap memiliki masukan, keluaran, dan transisi status yang jelas:
1. **Pelaporan & Validasi**: Pelapor memilih ruang valid pada graf FITE dan mendeskripsikan keluhan; sistem memeriksa duplikasi aktif `(lokasi, kategori_sop)`.
2. **Deteksi SOP & Klasifikasi Urgensi**: Sistem memetakan keluhan ke `SOP-01..SOP-08` (atau penelusuran semantik ChromaDB terhadap korpus `SOP-01..08` & `KB-09..15` sambil menolak kueri *out-of-domain*) dan menetapkan urgensi serta SLA.
3. **Antrean Prioritas (`heapq`)**: Tiket masuk antrean berprioritas dengan urutan `Kritis (0) < Tinggi (1) < Sedang (2) < Rendah (3)` dan pemecah seri kronologis FIFO.
4. **Navigasi (M1) & Optimasi Penjadwalan (M2)**:
   - *Single/Multi-Ticket Routing (M1)*: Menghitung rute terpendek dan urutan layanan optimal pada graf gedung FITE menggunakan UCS / A*.
   - *Multi-Technician Constraint Solver (M2)*: Mengalokasikan seluruh antrean tiket ke pool teknisi bersertifikat menggunakan CSP (`AC-3 + MAC + MRV/LCV`) atau Algoritma Genetika tanpa melanggar keahlian, prioritas absolut, kapasitas shift, dan SLA.
5. **Eksekusi Lapangan & Penutupan**: Teknisi menjalankan langkah SOP dan memperbarui status tiket hingga `Resolved`.

### 1.4 Justifikasi Solusi AI
- **Symbolic Search (M1 — UCS / A\*)**: Menjamin rute terpendek dan urutan kunjungan optimal secara matematis dengan fungsi heuristik *admissible*.
- **Constraint Reasoning & Metaheuristics (M2 — CSP & GA)**: Memastikan penugasan teknisi 100% patuh pada batasan regulasi K3, kualifikasi, prioritas, kapasitas shift, serta meminimalkan keterlambatan SLA.
- **Semantic Vector Search / RAG Foundation (M3 — Sentence-Transformers + ChromaDB)**: Menjembatani bahasa keluhan non-literal/sinonim pengguna ke basis pengetahuan SOP/kebijakan dengan *Relevance Threshold Guardrail* agar pertanyaan di luar domain ditolak secara presisi.

### 1.5 Batasan Sistem (Scope)
- **Cakupan lokasi**: Gedung FITE IT Del (Lantai 1 & 2 serta area penunjang FITE pada `FITE_UNIFIED_GRAPH`).
- **Cakupan fasilitas**: Proyektor/Infokus, AC, Jaringan/LAN/WiFi, Listrik/Panel/Colokan, PC/Periferal, Idea Hub, CCTV, serta fasilitas umum Saung/Toilet.
- **Cakupan Milestone 1–3**: Problem framing, PEAS, UCS/A* baseline search, CSP/GA constraint solver, serta korpus & semantic vector search ChromaDB. (Integrasi penuh LLM ReAct Agent/FastMCP dan UI Gradio dilanjutkan pada Milestone 4–5).
