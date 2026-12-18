# Del-MaintOps Copilot

**Asisten rekomendasi dan dukungan keputusan pemeliharaan fasilitas FITE IT Del**

Del-MaintOps Copilot mendukung pelaporan dan pengelolaan tiket fasilitas, pencarian prosedur SOP berbasis RAG, pemeriksaan teknisi dan inventaris, perhitungan rute, serta optimasi jadwal. Sistem menggabungkan algoritma pencarian UCS/A*, solver CSP/GA, ChromaDB, agen ReAct, dan server operasional FastMCP.

## Arsitektur

Implementasi agen dan server MCP hanya memiliki satu sumber kanonik:

- `src/agent_core.py`: `DelMaintOpsAgent`, orkestrasi ReAct, RAG, OOD guard, dan verifikasi sitasi. Batas default agen adalah enam iterasi.
- `src/mcp_server.py`: satu server FastMCP dengan enam alat operasional tervalidasi.
- `src/copilot_cli.py`: CLI agen yang menggunakan implementasi kanonik.
- Root `agent_core.py` dan `mcp_server.py`: entry point kompatibilitas yang meneruskan ke modul di `src/`.

Folder duplikat `src/agent/` sudah tidak digunakan dan tidak ada di arsitektur saat ini. `src/interfaces/cli_app.py` tetap menyediakan CLI menu operasional M1–M3 yang terpisah dari CLI agen.

```mermaid
flowchart LR
    U[Pengguna] --> CLI[src/copilot_cli.py]
    CLI --> A[src/agent_core.py<br/>DelMaintOpsAgent]
    A --> RAG[Knowledge RAG<br/>SOPVectorStore + OOD gate]
    A <-->|MCP protocol| M[src/mcp_server.py<br/>FastMCP: 6 tools]
    M --> DB[(SQLite ops store)]
    M --> NAV[UCS / A*]
    M --> OPT[CSP / GA]
    MENU[src/interfaces/cli_app.py<br/>menu M1–M3] --> CORE[core / navigation / optimization]
```

Enam alat MCP: `check_ticket_status`, `create_maintenance_ticket`, `update_ticket_status`, `check_technician_and_equipment`, `calculate_sla_and_route`, dan `optimize_maintenance_schedule`. Root `mcp_server.py` dapat dijalankan untuk membuka server stdio secara mandiri.

## Gerbang OOD dua lapis

OOD (out-of-domain) dijaga oleh dua pemeriksaan yang saling melengkapi:

1. **Guard intent deterministik sebelum pemanggilan model/retrieval** menolak intent non-fasilitas yang dikenali, termasuk administrasi akademik, perjalanan/pesawat, cuaca, kuliner, dan olahraga.
2. **Pemeriksaan pasca-retrieval** menolak skor similarity di bawah `OOD_SIMILARITY_THRESHOLD = 0.35`. Guard intent juga diterapkan pada hasil vector store, sehingga skor tinggi tidak dapat meloloskan kueri seperti Q14 atau Q16.

Benchmark 18 kueri (`data/benchmark_queries.json`, 10 in-domain dan 8 OOD) menghasilkan:

| Metrik OOD pada threshold 0.35 | Hasil |
|---|---:|
| Precision | **1.000** |
| Recall | **1.000 (8/8 OOD ditolak)** |
| False-rejection rate | **0.000 (0/10 in-domain salah ditolak)** |

Q14 (“harga tiket pesawat Jakarta ke Medan”, similarity sekitar 0.471) dan Q16 (“kapan batas pengisian KRS”, sekitar 0.615) ditolak oleh guard intent meskipun skor similarity berada di atas threshold. Hasil lengkap ada di [docs/retrieval_benchmark_results.md](docs/retrieval_benchmark_results.md) dan [reports/retrieval_benchmark_results.json](reports/retrieval_benchmark_results.json). Metrik ini berlaku untuk set benchmark yang tersedia, bukan jaminan generalisasi ke semua kueri.

## Evaluasi live Gemini

Artefak [docs/react_qa_traces_live.md](docs/react_qa_traces_live.md) merekam evaluasi **5/5 skenario QA lulus** menggunakan `gemini-3.5-flash-lite` (17 Desember 2026). Skenario 3 mencatat dua koreksi mandiri dan skenario 4 mencatat satu koreksi mandiri untuk penolakan penugasan yang melanggar K3. Skenario 5 ditolak oleh guard intent sebelum pemanggilan model. Pemeriksaan tambahan Q14 dan Q16 juga ditolak; seluruh skenario menunjukkan `unverified_doc_mentions` kosong.

## Struktur repositori

```text
app.py                     # Entry point Dashboard Web Gradio (Milestone 5)
src/
├── agent_core.py          # Agen ReAct kanonik (arun + astream), RAG, OOD, verifikasi sitasi
├── mcp_server.py          # Server FastMCP kanonik, enam alat operasional
├── copilot_cli.py         # CLI agen
├── ui/                    # Paket antarmuka web Gradio (Milestone 5)
│   ├── layout.py          # gr.Blocks 2 kolom responsif + tab inspeksi + HITL
│   ├── handlers.py        # Async generator streaming, Stop, multi-turn, confirm_write
│   ├── renderers.py       # Renderer HTML <details>, sumber rujukan, status 7 alat
│   ├── runtime.py         # AppRuntime bersama + background warm-up ChromaDB
│   ├── mock_client.py     # MockGenAIClient untuk mode --mock luring
│   └── theme.py           # Tema kustom IT Del, CSS gelap-terang, JS sitasi interaktif
├── core/                  # Model domain
├── knowledge/             # Korpus, chunker, retrieval config, vector store
├── navigation/            # Graf FITE, UCS, A*
├── optimization/          # CSP, GA, facade solver
└── interfaces/cli_app.py  # CLI menu operasional M1–M3
scripts/
├── build_index.py         # Bangun index ChromaDB dari data/corpus
├── benchmark_retrieval.py # Benchmark retrieval dan OOD
└── run_qa_traces.py       # Trace QA mock atau Gemini live
tests/                     # test_01 sampai test_14
docs/m5_performance.md
docs/m5_rubric_traceability.md
docs/m5_video_script_and_report_outline.md
docs/screenshots/
```

## Setup dan reproduksi

Persyaratan: Python sesuai `pyproject.toml` (>=3.10) dan `uv`.

```bash
uv sync
```

Siapkan `.env` di root repositori untuk pemanggilan Gemini:

```dotenv
GEMINI_API_KEY=isi_api_key_anda
# Opsional; default: gemini-3.5-flash-lite
GEMINI_MODEL=gemini-3.5-flash-lite
```

Jangan commit file `.env`. Model dapat diganti melalui `GEMINI_MODEL` di environment atau `.env`.

Bangun ulang indeks SOP jika belum tersedia atau ingin mereproduksi benchmark dari korpus:

```bash
uv run python scripts/build_index.py --reset
uv run python scripts/benchmark_retrieval.py
```

Jalankan suite MCP, agen, dan QA grounding:

```bash
uv run --with pytest pytest tests/test_10_mcp_server.py tests/test_11_agent_core.py tests/test_12_qa_grounding.py -v
```

Jalankan CLI agen:

```bash
uv run python src/copilot_cli.py --interactive
uv run python src/copilot_cli.py --query "Cek status TK-020 dan langkah K3 penanganannya" --trace
```

CLI menu M1–M3 tersedia terpisah:

```bash
uv run python src/interfaces/cli_app.py
```

Jalankan trace deterministik atau evaluasi live. Mode live membutuhkan `GEMINI_API_KEY` dan menulis artefak ke lokasi yang ditentukan:

```bash
uv run python scripts/run_qa_traces.py --mock
uv run python scripts/run_qa_traces.py --live --output docs/react_qa_traces_live.md
```

Runner live memakai `google-genai`, model default `gemini-3.5-flash-lite`, serta retry exponential backoff untuk gangguan jaringan sementara dan rate-limit/server error.

Jalankan server MCP secara terpisah hanya untuk inspeksi atau MCP client manual:

```bash
uv run python mcp_server.py
```

Server memakai transport stdio. Dalam alur normal, CLI agen mengelola lifecycle server MCP secara otomatis.

## Dashboard Web (Milestone 5)

Dashboard web interaktif berbasis **Gradio** (`app.py` + `src/ui/`) mengemas seluruh pipeline M1–M4 (pencarian rute A*, optimasi jadwal CSP/GA, ChromaDB RAG, agen ReAct Gemini, dan server FastMCP) menjadi antarmuka bisnis transparan dengan kendali manusia (*Human-in-the-Loop*).

### Arsitektur UI + Backend

```mermaid
flowchart LR
    U[Pengguna Web] --> UI[app.py & src/ui/layout.py<br/>Gradio Blocks + Chatbot]
    UI --> HD[src/ui/handlers.py<br/>Async Stream + HITL + Multi-turn]
    HD --> RT[src/ui/runtime.py<br/>AppRuntime + Background Warm-up]
    RT --> A[src/agent_core.py<br/>DelMaintOpsAgent.astream]
    A --> RAG[SOPVectorStore<br/>ChromaDB + OOD Guard]
    A <-->|MCP protocol| M[src/mcp_server.py<br/>FastMCP: 6 tools]
    M --> DB[(SQLite ops store)]
    M --> NAV[UCS / A*]
    M --> OPT[CSP / GA]
```

### Fitur Transparansi, UX Modern & Human-Agency

| Fitur | Keterangan | Implementasi |
|---|---|---|
| **Antarmuka Chat Satu Kolom** | Layout chat modern terpusat (`820px`), header tipis `56px` + chip status, empty state hero + 4 kartu *intent*, input dock menyatu (tombol Kirim/Stop, counter karakter `>=1800/2000`), mode terang & gelap. | `src/ui/layout.py`, `src/ui/theme.py` |
| **Akordeon Proses & Streaming Token** | Mengalirkan token jawaban bertahap + akordeon proses dalam chat berbahasa awam tanpa jargon (`metadata` Gradio), sementara jejak ReAct & JSON mentah tetap utuh di Sidebar *Inspektur > Proses*. | `src/agent_core.py`, `src/ui/handlers.py` |
| **Kartu Hasil Terstruktur & Sitasi** | Kartu HTML aman XSS untuk tiket (+ *stepper* 5 status), rute A*, teknisi & stok gudang, jadwal CSP/GA, galat ramah, serta pita sitasi terverifikasi yang menyorot kartu di *Inspektur > Sumber*. | `src/ui/cards.py`, `src/ui/renderers.py` |
| **Slot-Filling, Lapor Cepat & Memori** | Laporan kurang detail memicu pertanyaan + chip cepat (`[[TANYA:...]]`), tersedia formulir *Lapor cepat*, resolusi rujukan (`"tiket tadi"`), chip konteks aktif, serta pemangkasan history > 8 giliran. | `src/agent_core.py`, `src/ui/handlers.py` |
| **HITL Inline & Kontrol Pengguna** | Konfirmasi inline **Setujui & jalankan / Tolak / Ubah detail** sebelum ubah tiket (toggle di menu `⚙`), *follow-up chips* kontekstual, 👍/👎 (`logs/feedback.jsonl`), ulangi/hapus giliran, ekspor `.md`, drawer **Tiket**, dan mode peran (*Pelapor* / *Teknisi* / *Admin*). | `src/ui/handlers.py`, `src/ui/layout.py` |
| **Gating Admin & Status MCP** | Status 7 alat + kesehatan subsistem di *Inspektur > Sistem*; tombol **Bangun Indeks SOP** & **Reset Data Tiket** hanya muncul saat `--admin` / `MAINTOPS_ADMIN=1`. | `app.py`, `src/ui/runtime.py` |

### Prasyarat & Peluncuran Lokal

1. Sinkronisasi dependensi (termasuk Gradio):
   ```bash
   uv sync
   ```
2. Siapkan `.env` di root repositori berisi `GEMINI_API_KEY` (lihat bagian *Setup dan reproduksi* di bawah).
3. Bangun indeks ChromaDB jika folder `chroma_db/` belum tersedia:
   ```bash
   uv run python scripts/build_index.py --reset
   ```
4. Luncurkan dashboard web (mode LIVE):
   ```bash
   uv run python app.py
   # atau menggunakan environment Python virtual yang aktif:
   python app.py
   # atau via Makefile:
   make run-app
   ```
5. Opsi peluncuran demo luring, pemeliharaan admin, & port:
   ```bash
   uv run python app.py --mock --no-warmup
   uv run python app.py --mock --no-warmup --admin
   uv run python app.py --port 7860 --share
   ```

### Tangkapan Layar Dashboard

- **Beranda Modern & 4 Kartu Intent (Desktop 1440px & Mobile 390px)**:
  - ![Beranda Desktop](docs/screenshots/desktop_home.png)
  - ![Beranda Mobile](docs/screenshots/mobile_home.png)
- **Kartu Hasil Terstruktur, Akordeon Proses & Follow-Up Chips**:
  - ![Kartu Tiket & Teknisi](docs/screenshots/desktop_cards_followup.png)
- **Konfirmasi HITL Inline, Drawer Tiket & Mode Gelap + Sidebar Inspektur**:
  - ![Konfirmasi HITL Inline](docs/screenshots/desktop_hitl_quick.png)
  - ![Drawer Daftar Tiket](docs/screenshots/desktop_tickets_drawer.png)
  - ![Mode Gelap & Inspektur](docs/screenshots/desktop_dark_inspector.png)

### Troubleshooting Singkat

- **Badge header menampilkan *Indeks kosong***: jalankan `uv run python scripts/build_index.py --reset` atau luncurkan dengan `--admin` lalu klik tombol **Bangun Indeks SOP** di *Inspektur > Sistem*.
- **Error `API Key Gemini tidak ditemukan` / kuota 429**: periksa `GEMINI_API_KEY` di `.env`, atau luncurkan `python app.py --mock --no-warmup` untuk demo luring deterministik.
- **Skenario 4 menolak transisi `Assigned -> Assigned`**: setelah menguji S4 di mode LIVE, jalankan dengan `--admin` lalu klik **Reset Data Tiket** pada *Inspektur > Sistem* untuk mengembalikan 10 tiket resmi (`TK-020` kembali `Verified`).
- **Detail log kesalahan**: catatan teknis tersimpan di `logs/app.log` (tidak ditampilkan sebagai stack trace ke pengguna).

Dokumen terkait Milestone 5 & perombakan UI: [docs/10_ui_redesign.md](docs/10_ui_redesign.md), [docs/m5_performance.md](docs/m5_performance.md), [docs/m5_rubric_traceability.md](docs/m5_rubric_traceability.md), dan [docs/m5_video_script_and_report_outline.md](docs/m5_video_script_and_report_outline.md).

## Tim pengembang

| Peran | Nama dan NIM | Fokus |
|---|---|---|
| AI Architect & Solver Engineer | Lucas Pardede (`12S24015`) | Search, solver, vector store, dan agen |
| Data Modeler & Knowledge Engineer | Ika Maria Manurung (`12S24021`) | Model domain, graf FITE, SOP, dan korpus |
| QA, Sensitivity & Interface Lead | Geralda Natali Gultom (`12S24051`) | Pengujian, benchmark, dan CLI |
