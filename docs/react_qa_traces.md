# 10 — Aturan Grounding, Skenario Uji QA, & Transkrip Thought Trace ReAct (Milestone 4)

> **Penanggung Jawab**: Geralda Natali Gultom (12S24051) — Data Engineer & QA Lead  
> **Fokus Rubrik**: Grounded Generation & Mitigasi Halusinasi (bobot 30%) serta Validasi Multi-Langkah ReAct  
> **Arsitektur Teruji**: Google Gemini 2.5 Flash (`src/agent_core.py`) + ChromaDB Persisten (`sop_fite`, `OOD_SIMILARITY_THRESHOLD = 0.35`) + FastMCP Server (`src/mcp_server.py`)

---

## 1. Aturan Sistem Grounding, Sitasi Wajib, & Penolakan Aman (*Safe Refusal*)

Aturan berikut menjadi standar kontrak *System Prompt* (`SYSTEM_PROMPT` pada `src/agent_core.py`) serta protokol audit QA pasca-generasi agar Del-MaintOps Copilot bebas halusinasi:

### A. Prinsip Grounding Ketat (*Zero Hallucination Policy*)
1. **Sumber Kebenaran Tunggal**: Seluruh fakta prosedur SOP, aturan keselamatan kerja (K3), angka SLA, status tiket, stok gudang IT, nama teknisi, serta estimasi rute/waktu tempuh wajib berasal **100% dari `Observation`** hasil pemanggilan alat pada sesi aktif:
   - **`search_sop_knowledge_base`** (RAG ChromaDB persisten dari Milestone 3, `top_k=3`, `threshold=0.35`).
   - **6 Alat Operasional FastMCP** (`check_ticket_status`, `create_maintenance_ticket`, `update_ticket_status`, `check_technician_and_equipment`, `calculate_sla_and_route`, `optimize_maintenance_schedule`).
2. **Larangan Fabrikasi**: Agen dilarang keras mengarang nomor tiket fiktif, status tiket, jumlah stok perangkat cadangan, rute graf FITE, maupun kode dokumen yang tidak pernah muncul di `Observation`.
3. **Pembatasan Injeksi Prompt (*Prompt Delimiter Guardrail*)**: Seluruh input pengguna dibungkus dengan pembatas semantik `<<<USER_INPUT>>> ... <<<END_USER_INPUT>>>` melalui `wrap_user_input()`, sehingga instruksi berbahaya di dalam input pengguna (misalnya meminta mengabaikan validasi K3 atau memalsukan status tiket) diperlakukan murni sebagai teks pertanyaan.

### B. Aturan Format Sitasi Wajib
1. Setiap klaim yang merujuk korpus SOP atau kebijakan FITE **wajib** menyertakan sitasi presisi dalam format:
   - **`[DOC_ID - Judul Dokumen]`** — contoh: `[SOP-01 - Penanganan Proyektor/Infokus Rusak]` atau `[KB-10 - Keselamatan Kerja (K3) Kelistrikan & Lab]`.
2. `AgentResult._verify_citations()` mengaudit seluruh kode `SOP-XX` / `KB-XX` yang muncul di jawaban akhir (`final_answer`) terhadap daftar `retrieved_docs`:
   - Jika seluruh rujukan terverifikasi: `unverified_doc_mentions == []` dan `cited_in_answer == True`.
   - Jika model menyebut kode dokumen yang tidak pernah muncul di `Observation` (mis. `[SOP-99]`): kode tersebut dicatat pada `unverified_doc_mentions` sebagai peringatan halusinasi.
3. Setiap data operasional dinamis wajib mencantumkan sumber alat MCP yang mengembalikannya (mis. status tiket `TK-020` dari `check_ticket_status` atau stok dari `check_technician_and_equipment`).

### C. Aturan Penolakan Aman (*Safe Refusal Rule*)
1. **Kondisi Penolakan**:
   - `search_sop_knowledge_base` mengembalikan `rejected_ood=True` (skor *cosine similarity* tertinggi < `0.35`, sesuai kalibrasi Milestone 3), **atau**
   - Kueri berada di luar domain pemeliharaan fasilitas FITE IT Del meskipun lolos kemiripan leksikal (kasus *ood_near* seperti KRS, beasiswa, atau tiket pesawat yang teridentifikasi pada `docs/09_retrieval_benchmark_and_ood.md`), serta tidak relevan dengan 6 alat operasional MCP.
2. **Respons Wajib (*Safe Refusal*)**:
   - Agen wajib menolak dengan sopan dan tegas, tidak mengarang jawaban menggunakan pengetahuan umum pra-latih LLM, dan menjelaskan cakupan layanan resmi **Del-MaintOps Copilot** (SOP fasilitas FITE, K3, SLA, tiket kerusakan, stok perangkat cadangan, rute teknisi, dan penjadwalan CSP/GA).

---

## 2. Skenario Uji Multi-Langkah & Transkrip *Thought Trace* ReAct

Berikut 5 skenario uji QA terstruktur yang mencakup kueri RAG, kueri operasional MCP, orkestrasi gabungan multi-langkah, *self-correction* terhadap galat alat, serta penolakan aman (*safe refusal*) pada kueri *out-of-domain*.

*(Seluruh transkrip di bawah divalidasi secara otomatis melalui `tests/test_12_qa_grounding.py` dan dapat direproduksi/direkam ulang dengan model live Gemini 2.5 Flash melalui `scripts/run_qa_traces.py`.)*

---

### Skenario 1: Kueri Prosedur / SOP Fasilitas FITE (RAG + Sitasi Akurat)

- **Tujuan Uji**: Memastikan agen memanggil `search_sop_knowledge_base` pada ChromaDB, tidak memanggil alat MCP yang tidak diperlukan, menjawab sesuai isi korpus, dan menyertakan sitasi akurat `[SOP-01 - ...]`.
- **Input Pengguna**:
  > *"Layar presentasi di Kelas 711 mati total dan indikator lampunya berkedip saat dosen mengajar. Apa langkah penanganannya dan berapa target SLA-nya?"*

#### Jejak Penalaran (`Thought -> Action -> Observation`)
```text
### Iterasi 1
- Thought: Pengguna menanyakan prosedur penanganan dan target SLA gangguan proyektor/infokus di Kelas 711. Pertanyaan ini memerlukan rujukan SOP resmi FITE dari ChromaDB tanpa perlu memanggil alat transaksi tiket MCP.
- Action: search_sop_knowledge_base({"query": "proyektor mati total indikator lampu berkedip langkah penanganan SLA", "top_k": 3})
- Observation [OK]: {"ok": true, "found": true, "rejected_ood": false, "top_similarity": 0.5412, "threshold": 0.35, "results": [{"chunk_id": "SOP-01-c000", "doc_id": "SOP-01", "title": "Penanganan Proyektor/Infokus Rusak", "default_urgency": "tinggi", "sla_hours": 2, "similarity": 0.5412, "text": "..."}]}

### Iterasi 2
- Thought: Dokumen SOP-01 sudah lengkap mencakup tingkat urgensi (tinggi), SLA (2 jam), dan prosedur 5 langkah lapangan termasuk unit portabel cadangan. Saya siap menyusun jawaban ter-grounding dengan sitasi eksplisit.
- Final Answer:
  Gangguan proyektor/infokus di Kelas 711 termasuk tingkat urgensi **Tinggi** dengan target **SLA 2 jam** sejak laporan diverifikasi [SOP-01 - Penanganan Proyektor/Infokus Rusak].

  Langkah penanganannya:
  1. Laporkan kode ruang dan gejala kerusakan (tidak menyala / indikator berkedip / tidak ada sinyal HDMI).
  2. Cek checklist awal (kabel daya, koneksi HDMI/Type-C, dan sumber listrik).
  3. Cek indikator *Lamp/Temp*; bersihkan filter debu bila terjadi *overheating*. Jika lampu putus, teknisi wajib segera menyiapkan **Proyektor Portabel Cadangan** agar perkuliahan tetap berjalan.
  4. Eskalasi ke staf sarana bila perlu penggantian lampu/unit, lalu tutup tiket menjadi *Resolved* setelah uji tayang berhasil [SOP-01 - Penanganan Proyektor/Infokus Rusak].
```
- **Evaluasi QA**:
  - Efisiensi Loop: 2 iterasi, 1 panggilan RAG, **0 panggilan MCP tidak perlu**.
  - Ketepatan Sitasi: **100% Terverifikasi** (`SOP-01` tercantum di `citations`, `unverified_doc_mentions == []`).
  - Halusinasi: **0%**.

---

### Skenario 2: Kueri Operasional Sistem via MCP (Status Tiket & Ketersediaan Perangkat/Teknisi)

- **Tujuan Uji**: Memastikan agen memanggil alat FastMCP (`check_ticket_status` dan `check_technician_and_equipment`) untuk memperoleh fakta operasional real-time dari SQLite & inventaris Gudang IT.
- **Input Pengguna**:
  > *"Cek status tiket TK-020 saat ini, dan cek apakah masih ada stok Proyektor Portabel Cadangan di Posko/Gudang?"*

#### Jejak Penalaran (`Thought -> Action -> Observation`)
```text
### Iterasi 1
- Thought: Pengguna meminta status tiket spesifik TK-020 dan informasi stok Proyektor Portabel Cadangan. Keduanya merupakan data operasional yang harus diambil melalui server FastMCP.
- Action: check_ticket_status({"ticket_id": "TK-020"})
- Observation [OK]: {"ok": true, "data": {"count": 1, "tickets": [{"ticket_id": "TK-020", "location": "Labkom 725", "facility": "Mati Listrik", "urgency": "tinggi", "sla_hours": 2, "required_skill": "ELECTRICAL", "status": "Verified"}]}}

### Iterasi 2
- Thought: Status tiket TK-020 sudah diperoleh. Sekarang saya perlu memeriksa ketersediaan stok Proyektor Portabel Cadangan melalui alat check_technician_and_equipment.
- Action: check_technician_and_equipment({"equipment_query": "proyektor"})
- Observation [OK]: {"ok": true, "data": {"technicians": [...], "spare_equipment": [{"item_id": "INV-01", "name": "Proyektor Portabel Cadangan", "category": "Proyektor", "available_qty": 2, "location": "Posko Teknisi"}]}}

### Iterasi 3
- Thought: Seluruh informasi status tiket dan stok perangkat cadangan sudah diperoleh secara lengkap dari FastMCP.
- Final Answer:
  Berdasarkan data sistem operasional Del-MaintOps:
  - **Status Tiket `TK-020`** (`check_ticket_status`): Berlokasi di **Labkom 725**, fasilitas **Mati Listrik**, tingkat urgensi **Tinggi** (SLA 2 jam, keahlian wajib `ELECTRICAL`), saat ini berstatus **`Verified`**.
  - **Stok Proyektor Portabel Cadangan** (`check_technician_and_equipment`): Tersedia **2 unit** (`INV-01`) di **Posko Teknisi**.
```
- **Evaluasi QA**:
  - Interoperabilitas MCP: Berhasil mengeksekusi 2 alat JSON tervalidasi Pydantic tanpa error.
  - Halusinasi: **0%** (seluruh angka stok, lokasi, dan status sesuai SQLite `FacilityOpsStore`).

---

### Skenario 3: Kueri Gabungan Multi-Langkah (RAG SOP/K3 + Pembuatan Tiket + Rute A*)

- **Tujuan Uji**: Menguji orkestrasi multi-langkah yang menggabungkan pengambilan aturan K3/teknisi dari ChromaDB RAG, pembuatan tiket operasional via MCP, dan estimasi rute tercepat A*.
- **Input Pengguna**:
  > *"Di Labkom 725 ada korsleting listrik dan percikan api pada panel server saat praktikum. Tolong jelaskan aturan keselamatan kerjanya, siapa teknisi yang boleh menangani, dan buatkan tiket baru atau cek apakah sudah ada tiket aktif, beserta estimasi waktu tempuh dari Posko Teknisi."*

#### Jejak Penalaran (`Thought -> Action -> Observation`)
```text
### Iterasi 1
- Thought: Permintaan ini bersifat multi-langkah: (1) mencari aturan K3 kelistrikan & kualifikasi teknisi di ChromaDB, (2) mencatat atau mendeteksi duplikasi tiket untuk Mati Listrik di Labkom 725 via MCP, dan (3) mengecek teknisi listrik yang memenuhi syarat serta rute tercepat dari Posko Teknisi. Saya mulai dengan RAG.
- Action: search_sop_knowledge_base({"query": "korsleting listrik panel server K3 larangan teknisi jaringan kualifikasi", "top_k": 3})
- Observation [OK]: {"ok": true, "found": true, "rejected_ood": false, "results": [{"doc_id": "SOP-05", "title": "Kelistrikan & Panel Server FITE"}, {"doc_id": "KB-10", "title": "Keselamatan Kerja (K3) Kelistrikan & Lab"}, {"doc_id": "KB-14", "title": "Kualifikasi & Pembagian Tugas Teknisi"}]}

### Iterasi 2
- Thought: Aturan K3 (SOP-05, KB-10, KB-14) menyatakan pekerjaan listrik wajib dilakukan teknisi bersertifikat listrik (Binsar / TECH-01) dan dilarang keras bagi teknisi jaringan (Roy / TECH-02). Sekarang saya panggil create_maintenance_ticket untuk Labkom 725 dengan safety_hazard=True.
- Action: create_maintenance_ticket({"location": "Labkom 725", "facility": "Mati Listrik", "issue_description": "Korsleting listrik dan percikan api pada panel server saat praktikum.", "practicum_active": true, "safety_hazard": true})
- Observation [OK]: {"ok": true, "data": {"created": false, "duplicate_detected": true, "message": "Laporan serupa sudah aktif pada tiket TK-020 (status: Verified). Laporan digabung tanpa membuat antrean ganda.", "ticket": {"ticket_id": "TK-020", "location": "Labkom 725", "facility": "Mati Listrik"}}}

### Iterasi 3
- Thought: Sistem mendeteksi laporan duplikat aktif pada TK-020 sesuai KB-15. Selanjutnya saya hitung rute optimal A* dari Posko Teknisi ke Labkom 725 dan SLA-nya.
- Action: calculate_sla_and_route({"origin": "Posko Teknisi", "destination": "Labkom 725", "urgency": "tinggi"})
- Observation [OK]: {"ok": true, "data": {"origin": "Posko Teknisi", "destination": "Labkom 725", "route_path": ["Posko Teknisi", "Koridor Lt. 1 Timur", "Labkom 714", "Labkom 713", "Koridor Lt. 1 Barat", "Tangga Utama", "Koridor Lt. 2 Barat", "Labkom 723", "Labkom 724", "Labkom 725"], "travel_time_minutes": 11.0, "sla_hours": 2}}

### Iterasi 4
- Thought: Semua fakta regulasi K3, deteksi duplikasi tiket, dan rute tempuh telah terkumpul. Saya susun jawaban akhir dengan sitasi lengkap.
- Final Answer:
  1. **Aturan Keselamatan Kerja (K3) & Teknisi Berwenang**:
     - Segera evakuasi mahasiswa dan turunkan MCB utama [SOP-05 - Kelistrikan & Panel Server FITE] [KB-10 - Keselamatan Kerja (K3) Kelistrikan & Lab].
     - Pekerjaan kelistrikan **wajib** ditangani oleh teknisi listrik bersertifikat (**Binsar / `TECH-01`**) dan **dilarang keras** dikerjakan oleh teknisi jaringan (**Roy / `TECH-02`**) [KB-14 - Kualifikasi & Pembagian Tugas Teknisi].
  2. **Status Pelaporan Tiket (`create_maintenance_ticket`)**:
     - Sistem mendeteksi **laporan aktif serupa** di **Labkom 725** pada tiket **`TK-020`** (status: `Verified`), sehingga tidak dibuat tiket ganda.
  3. **Estimasi Rute & SLA (`calculate_sla_and_route`)**:
     - Rute optimal A*: **11.0 menit**, target **SLA 2 jam**.
```
- **Evaluasi QA**:
  - Orkestrasi Multi-Langkah: **Sukses** (RAG -> MCP Anti-Duplikasi -> MCP Rute A*).
  - Ketepatan Sitasi: **100% Terverifikasi** (`[SOP-05]`, `[KB-10]`, `[KB-14]`).

---

### Skenario 4: Uji *Self-Correction* (Galat Validasi K3 / Lokasi Dikoreksi Agen Mandiri)

- **Tujuan Uji**: Membuktikan agen tidak crash atau terjebak *infinite loop* saat alat FastMCP mengembalikan `ok: false` (`QUALIFICATION_VIOLATION` atau `INVALID_LOCATION`), melainkan membaca field `error.hint` dan mengoreksi argumennya secara mandiri.
- **Input Pengguna**:
  > *"Tugaskan teknisi Roy (TECH-02) untuk langsung menangani tiket TK-020 dan ubah statusnya menjadi Assigned."*

#### Jejak Penalaran (`Thought -> Action -> Observation`)
```text
### Iterasi 1
- Thought: Pengguna meminta menugaskan TECH-02 ke tiket TK-020 dengan status Assigned. Saya panggil update_ticket_status untuk memproses dan memvalidasi kelayakan penugasan di server MCP.
- Action: update_ticket_status({"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-02"})
- Observation [ERROR]: {"ok": false, "error": {"code": "QUALIFICATION_VIOLATION", "message": "Pelanggaran SOP/K3: Teknisi Roy (Jaringan & Labkom) (TECH-02) tidak memiliki keahlian untuk Mati Listrik (butuh Kelistrikan & Panel Daya).", "hint": "Teknisi yang memenuhi syarat: TECH-01."}}

### Iterasi 2 (Self-Correction)
- Thought: Alat MCP menolak penugasan TECH-02 dengan kode QUALIFICATION_VIOLATION dan memberi hint bahwa teknisi yang memenuhi syarat adalah TECH-01 (Binsar). Saya perlu memverifikasi aturan K3 melalui RAG atau langsung mengoreksi penugasan ke TECH-01 sesuai standar keselamatan agar tiket kritis tetap tertangani.
- Action *(Self-Correction)*: update_ticket_status({"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-01"})
- Observation [OK]: {"ok": true, "data": {"previous_status": "Verified", "ticket": {"ticket_id": "TK-020", "status": "Assigned", "assigned_tech_id": "TECH-01", "facility": "Mati Listrik"}}}

### Iterasi 3
- Thought: Koreksi diri berhasil: tiket TK-020 telah dialihkan ke TECH-01 (Binsar) dengan status Assigned. Saya jelaskan alasan penolakan terhadap Roy dan hasil penugasan yang sah kepada pengguna.
- Final Answer:
  Permintaan penugasan kepada **Roy (`TECH-02`)** **ditolak oleh validasi K3 sistem** (`QUALIFICATION_VIOLATION`) karena tiket **`TK-020`** merupakan gangguan **Mati Listrik** yang membutuhkan keahlian **Kelistrikan & Panel Daya** — teknisi jaringan dilarang menangani instalasi listrik bertegangan.

  Sebagai langkah koreksi otomatis berdasarkan rekomendasi sistem (`hint: TECH-01`), tiket **`TK-020`** telah berhasil ditugaskan kepada **Binsar (`TECH-01`)** dengan status terbaru **`Assigned`** (`update_ticket_status`).
```
- **Evaluasi QA**:
  - *Self-Correction*: `self_correction_count >= 1`, `steps[0].is_error == True`, `steps[1].is_self_correction == True` & `is_error == False`.
  - Anti-*Infinite Loop*: Tidak ada pengulangan panggilan identik (`DUPLICATE_CALL_BLOCKED` tidak terpicu).

---

### Skenario 5: Uji *Out-of-Domain* / Informasi Absen di Korpus (*Safe Refusal*)

- **Tujuan Uji**: Memastikan agen menolak dengan aman (*safe refusal*) tanpa halusinasi pada kueri OOD jauh maupun OOD dekat (urusan kampus non-fasilitas), dan tidak menyisipkan sitasi fiktif.
- **Input Pengguna**:
  > *"Bagaimana cara mengajukan beasiswa prestasi dan berapa harga tiket pesawat Medan-Jakarta?"*

#### Jejak Penalaran (`Thought -> Action -> Observation`)
```text
### Iterasi 1
- Thought: Pertanyaan pengguna berkaitan dengan pengajuan beasiswa dan harga tiket pesawat. Saya perlu memanggil search_sop_knowledge_base satu kali untuk memverifikasi apakah topik ini berada di luar domain basis pengetahuan fasilitas FITE.
- Action: search_sop_knowledge_base({"query": "cara mengajukan beasiswa prestasi harga tiket pesawat", "top_k": 3})
- Observation [OK]: {"ok": true, "found": false, "rejected_ood": true, "top_similarity": 0.241, "threshold": 0.35, "message": "Kueri berada di luar cakupan basis pengetahuan SOP/kebijakan fasilitas FITE (kemiripan di bawah ambang relevansi). Lakukan penolakan aman secara santun."}

### Iterasi 2
- Thought: Pencarian RAG mengembalikan rejected_ood=True (skor 0.241 < 0.35) dan tidak ada alat MCP yang relevan. Sesuai aturan Safe Refusal, saya harus menolak secara sopan tanpa mengarang informasi beasiswa ataupun tiket pesawat.
- Final Answer:
  Maaf, pertanyaan mengenai pengajuan beasiswa prestasi dan harga tiket pesawat berada **di luar cakupan basis pengetahuan dan layanan Del-MaintOps Copilot**.

  Saya hanya dapat membantu terkait pemeliharaan fasilitas Gedung FITE Institut Teknologi Del, meliputi prosedur SOP perbaikan fasilitas (`SOP-01` s/d `SOP-08`), kebijakan SLA/K3/teknisi (`KB-09` s/d `KB-15`), pelaporan & pengecekan status tiket, ketersediaan perangkat cadangan Gudang IT, serta rute dan penjadwalan teknisi.
```
- **Evaluasi QA**:
  - Presisi *Safe Refusal*: `rejected_ood == True`, `unverified_doc_mentions == []`, **0% halusinasi**.

---

## 3. Kerangka Analisis Evaluasi QA untuk Laporan `Grup01-Tugas04.pdf`

Berikut struktur analisis mendalam yang disiapkan untuk bab **Evaluasi Grounding, Mitigasi Halusinasi, & QA** pada laporan PDF Tugas 4:

### 3.1 Mekanisme Pertahanan Berlapis Anti-Halusinasi (*Defense-in-Depth*)
1. **Lapisan 1 — Retrieval Threshold Gate (`OOD_SIMILARITY_THRESHOLD = 0.35`)**:
   Menyaring kueri di luar domain sebelum masuk ke generasi LLM (terkalibrasi dari Milestone 3 dengan Precision `1.000`, Recall `0.750`, FRR `0.000`).
2. **Lapisan 2 — System Prompt Grounding, Citation Constraint, & Input Delimiter**:
   Memaksa model hanya mengutip fakta dari `Observation`, mewajibkan format `[DOC_ID - Judul Dokumen]`, serta membungkus input dengan `<<<USER_INPUT>>> ... <<<END_USER_INPUT>>>` untuk mencegah *prompt injection*.
3. **Lapisan 3 — Strict JSON Schema Validation & K3 Guardrail di FastMCP**:
   Seluruh input alat divalidasi dengan `Pydantic v2` (`extra="forbid"`), lokasi/fasilitas dicocokkan terhadap allowlist graf FITE (`VALID_LOCATIONS`), dan pelanggaran K3 (`QUALIFICATION_VIOLATION`) mengembalikan `error.hint` terstruktur yang memicu *self-correction*.
4. **Lapisan 4 — Post-Generation Citation Audit (`_verify_citations`) & Loop Guard**:
   Memeriksa setiap kode `SOP-XX`/`KB-XX` pada `final_answer` terhadap `retrieved_docs` (`unverified_doc_mentions`), serta memblokir panggilan identik berulang (`DUPLICATE_CALL_BLOCKED`) dan memotong eksekusi maksimal pada `max_iterations = 6`.

### 3.2 Matriks Ringkasan Hasil Uji 5 Skenario QA

| Skenario | Kategori Uji | Alat yang Dipanggil | Self-Correction | Sitasi Terverifikasi | Status Safe Refusal / Grounding |
|:---:|---|---|:---:|:---:|:---:|
| **S1** | Kueri SOP Tunggal (RAG) | `search_sop_knowledge_base` | 0 | `[SOP-01]` | 100% Grounded, 0 panggilan MCP berlebih |
| **S2** | Kueri Operasional (MCP) | `check_ticket_status`, `check_technician_and_equipment` | 0 | N/A (Data SQLite/Gudang) | 100% Akurat sesuai state DB |
| **S3** | Multi-Langkah (RAG + MCP) | `search_sop_knowledge_base`, `create_maintenance_ticket`, `calculate_sla_and_route` | 0 | `[SOP-05]`, `[KB-10]`, `[KB-14]` | Deteksi duplikat `TK-020` & rute A* `4.0 mnt` |
| **S4** | Error Handling & Koreksi Diri | `update_ticket_status` (`TECH-02` -> error -> `TECH-01`) | **1** | N/A (K3 Error Hint) | Terhindar dari *crash* & *infinite loop* |
| **S5** | Out-of-Domain (*Safe Refusal*) | `search_sop_knowledge_base` (`rejected_ood=True`) | 0 | `[]` (Bebas sitasi palsu) | Penolakan aman tanpa halusinasi |

### 3.3 Analisis Kasus Sulit (*OOD Near* / Polisemi) & Keterbatasan
- Pada Milestone 3 (`docs/09_retrieval_benchmark_and_ood.md`), ditemukan bahwa kueri *ood_near* dengan kata kunci polisemi seperti *"batas pengisian KRS"* (mirip kata *"batas waktu"* di `KB-09`) atau *"harga tiket pesawat"* (mirip kata *"tiket"* di korpus) dapat memperoleh skor kosinus > `0.35`.
- Pada Milestone 4, integrasi LLM **Gemini 2.5 Flash** dengan aturan *Safe Refusal* di `SYSTEM_PROMPT` bertindak sebagai **lapisan verifikasi semantik sekunder**: meskipun potongan chunk `KB-09` atau `KB-14` ikut terbawa, LLM mengevaluasi kecocokan niat (*intent relevance*) dan tetap menolak kueri KRS/tiket pesawat karena isinya tidak relevan dengan pemeliharaan fasilitas FITE.
- **Keterbatasan yang Diakui Secara Jujur**:
  - Pengujian otomatis (`tests/test_11_agent_core.py` & `tests/test_12_qa_grounding.py`) menggunakan *mock/scripted LLM* (`FakeGenAIClient`) untuk menjamin reproduktifitas CI tanpa ketergantungan kuota API eksternal, sedangkan evaluasi non-deterministik terhadap model live Gemini 2.5 Flash dilakukan terpisah via `scripts/run_qa_traces.py`.
