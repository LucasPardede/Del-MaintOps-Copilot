# Dokumen Standar Operasional Prosedur (SOP) & Alur Penanganan Kerusakan Fasilitas FITE IT Del
*(Basis Pengetahuan Operasional Terpadu Milestone 1, 2, & 3)*

---

## 1. Alur Logika Terpadu Sistem Penanganan Kerusakan (Workflow)

Alur kerja Del-MaintOps Copilot disusun linier dan konsisten di seluruh modul (`cli_app.py`, `router.py`, `csp_solver.py`, `ga_solver.py`, `vector_store.py`) untuk mencegah ambiguitas pemrosesan:

```mermaid
flowchart TD
    A["1. Input Laporan / Kueri Pengguna<br/>(Lokasi valid FITE + Deskripsi Keluhan)"] --> B["2. Validasi Lokasi & Cek Duplikasi<br/>(Lokasi + Kategori SOP aktif)"]
    B -->|Duplikat aktif| B1["Gabung ke tiket aktif sebagai log pendukung"]
    B -->|Tiket baru| C["3. Pemetaan SOP & Klasifikasi Urgensi<br/>(Keyword sops.py / Semantic Search M3<br/>+ OOD Rejection Guardrail)"]
    C --> D["4. Antrean Prioritas (M1: PriorityTicketQueue)<br/>Hierarki: KRITIS (1j) > TINGGI (2j) > SEDANG (24j) > RENDAH (72j)<br/>Tie-Breaker: FIFO Request Time"]
    D --> E["5a. Navigasi Rute (M1)<br/>UCS / A* pada FITE_UNIFIED_GRAPH<br/>(S_nav & S_dispatch)"]
    D --> F["5b. Alokasi & Penjadwalan Multi-Teknisi (M2)<br/>CSP (AC-3 + MAC + MRV/LCV) / GA<br/>(Keahlian, Prioritas, Shift <= 480m, SLA)"]
    E --> G["6. Eksekusi SOP Lapangan & Update Status<br/>Reported -> Verified -> Assigned -> In Progress -> Resolved"]
    F --> G
```

Aturan hierarki keputusan:
1. **Kualifikasi Keahlian & K3 (Hard Constraint)**: Perbaikan wajib ditangani teknisi berkompeten (mis. `Mati Listrik` hanya oleh teknisi berkeahlian `ELECTRICAL`, dilarang oleh teknisi jaringan).
2. **Tingkat Kerusakan / Urgensi (Hard Constraint)**: `Kritis` (1 Jam) > `Tinggi` (2 Jam) > `Sedang` (24 Jam) > `Rendah` (72 Jam).
3. **Kapasitas Shift & Tanpa Konflik (Hard Constraint)**: Tidak ada tabrakan jadwal pada satu teknisi dan total beban kerja harian $\le \text{MaxWorkMinutes}_k$ (480 menit standar).
4. **FIFO Tie-Breaker & Minimasi Rute/SLA (Soft Constraint)**: Pada urgensi setara, tiket yang masuk lebih awal didahulukan dengan tetap meminimalkan waktu tempuh antar-ruang dan keterlambatan SLA.

---

## 2. Spesifikasi Form Tiket Kerusakan

### A. Input oleh Pengguna (User)
* **Lokasi (Ruangan Valid FITE)**:
  * **Kelas**: `Kelas 711`, `Kelas 712`, `Kelas 721`, `Kelas 722`, `Ruang Kelas 301`
  * **Labkom & Lab**: `Labkom 713`, `Labkom 714`, `Labkom 715`, `Labkom 716`, `Labkom 723`, `Labkom 724`, `Labkom 725`, `Labkom 726`, `Lab RPL`, `Lab Jaringan`
  * **Area Penunjang**: `Idea Hub`, `Saung`, `Toilet Lt.1`
* **Fasilitas**: `Mati Listrik`, `Proyektor`, `Idea Hub`, `PC`, `AC`, `LAN`, `WiFi`, `Colokan`, `Keyboard`, `CCTV`, `Saung`, `Toilet`.
* **Deskripsi Masalah**: Keluhan spesifik dari pengguna.

### B. Dikelola Otomatis oleh Sistem
* **ID Tiket**: Nomor urut unik pencatatan (`TKT-XXX` / `TK-XXX`).
* **Tanggal & Waktu Request**: Timestamp otomatis format ISO `YYYY-MM-DD HH:MM`.
* **Tingkat Kerusakan & SLA**:
  * **Kritis**: Maksimal **1 Jam** (eskalasi khusus, mis. jaringan lab mati saat praktikum aktif).
  * **Tinggi**: Maksimal **2 Jam**.
  * **Sedang**: Maksimal **24 Jam**.
  * **Rendah**: Maksimal **72 Jam**.

---

## 3. Data Dummy Tiket Kerusakan Resmi (10 Tiket Milestone 2)

Data antrean tugas teknisi di bawah ini telah diurutkan berdasarkan hierarki bisnis (**Tingkat Kerusakan > Waktu Request FIFO**):

| Urutan | ID Tiket | Tingkat Kerusakan | Tanggal & Waktu Request | Durasi Penanganan (SLA) | Lokasi | Fasilitas | Deskripsi Masalah |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1** | **TK-020** | **Tinggi** | 2026-10-02 08:00 | Maksimal 2 Jam | Labkom 725 | Mati Listrik | Korsleting di panel server lab, listrik padam. |
| **2** | **TK-017** | **Tinggi** | 2026-10-02 08:30 | Maksimal 2 Jam | Kelas 711 | Proyektor | Mati total saat kelas berlangsung. |
| **3** | **TK-022** | **Tinggi** | 2026-10-02 09:15 | Maksimal 2 Jam | Kelas 712 | Idea Hub | Layar sentuh hang, presentasi terhenti. |
| **4** | **TK-018** | **Sedang** | 2026-10-02 08:15 | Maksimal 24 Jam | Labkom 714 | PC | 3 unit PC di baris C gagal masuk sistem Windows. |
| **5** | **TK-023** | **Sedang** | 2026-10-02 08:45 | Maksimal 24 Jam | Labkom 714 | AC | AC bocor meneteskan air ke meja PC. |
| **6** | **TK-021** | **Sedang** | 2026-10-02 10:00 | Maksimal 24 Jam | Labkom 716 | LAN | Koneksi terputus di 2 meja pojok belakang. |
| **7** | **TK-024** | **Sedang** | 2026-10-02 11:30 | Maksimal 24 Jam | Kelas 721 | WiFi | Sinyal Access Point mati/tidak terdeteksi. |
| **8** | **TK-019** | **Rendah** | 2026-10-02 07:30 | Maksimal 72 Jam | Kelas 722 | Colokan | 2 slot stop kontak belakang kendor. |
| **9** | **TK-025** | **Rendah** | 2026-10-02 09:30 | Maksimal 72 Jam | Labkom 726 | Keyboard | Tombol spasi macet di PC-15. |
| **10** | **TK-026** | **Rendah** | 2026-10-02 11:00 | Maksimal 72 Jam | Labkom 713 | CCTV | Kamera bergeser menghadap plafon. |

---

## 4. Standar Operasional Prosedur (SOP) Eksekusi Fasilitas

### A. Kelistrikan & Keamanan
* **Mati Listrik (SLA 2 Jam - Tinggi, Keahlian: Electrical)**:
  Evakuasi mahasiswa dari radius bahaya. Turunkan MCB utama, cari titik beban berlebih, dan ganti sekring/kabel utama yang terbakar. Perbaikan ini **wajib** oleh teknisi listrik bersertifikat dan **dilarang keras** dikerjakan oleh teknisi jaringan.
* **Colokan (SLA 72 Jam - Rendah, Keahlian: Electrical)**:
  Matikan arus lokal sementara, ganti modul stop kontak, dan uji tegangan dengan multitester sebelum arus dinyalakan kembali.
* **CCTV (SLA 72 Jam - Rendah, Keahlian: Network)**:
  Kalibrasi posisi lensa, periksa konektor BNC/UTP di ujung kamera, dan pastikan rekaman aktif pada server NVR pusat.

### B. Visual & Presentasi
* **Proyektor (SLA 2 Jam - Tinggi, Keahlian: AV)**:
  Cek indikator *Lamp/Temp*, bersihkan filter debu jika *overheating*, atau sediakan **Proyektor Portabel Cadangan** agar KBM tetap berjalan.
* **Idea Hub (SLA 2 Jam - Tinggi, Keahlian: AV)**:
  Lakukan *hard restart* sistem, periksa kabel HDMI/Type-C, dan eskalasi ke vendor jika panel sentuh rusak fisik.

### C. Komputasi & Aksesori
* **PC & CPU (SLA 24 Jam - Sedang, Keahlian: Computing)**:
  Diagnosa *beep code* motherboard, backup data partisi sekunder sebelum *restore* OS, dan beri label isolasi merah bila menunggu suku cadang.
* **Keyboard & Mouse (SLA 72 Jam - Rendah, Keahlian: Computing)**:
  Verifikasi port USB vs kerusakan fisik periferal; ganti unit dari stok cadangan gudang IT (*plug and play*).

### D. Jaringan & Lingkungan
* **LAN & WiFi (SLA 24 Jam - Sedang, Keahlian: Network; naik ke Kritis 1 Jam saat praktikum aktif)**:
  Gunakan LAN tester, *crimping* ulang konektor RJ45, *reboot* Access Point (AP), dan cek konfigurasi IP di *controller* pusat.
* **AC (SLA 24 Jam - Sedang, Keahlian: HVAC; naik ke Tinggi saat ruang ujian/praktikum)**:
  Matikan AC dan amankan perangkat PC di bawahnya jika meneteskan air; periksa saluran drain dan tekanan freon.
