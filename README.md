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

### Fitur Transparansi & Human-Agency

| Fitur | Keterangan | Implementasi |
|---|---|---|
| **Streaming Token & Progres Tahap** | Mengalirkan token jawaban bertahap via `generate_content_stream` (fallback pseudo-stream) beserta bar tahap *Memeriksa cakupan → Mencari SOP → Memanggil alat → Menyusun jawaban*. | `src/agent_core.py`, `src/ui/handlers.py` |
| **Accordion Jejak ReAct (`<details>`)** | Ringkasan bahasa awam 1 kalimat per langkah + sub-accordion *Detail teknis* (Thought, Action JSON, Observation, latensi, badge *Self-Correction*). | `src/ui/renderers.py` |
| **Sumber Rujukan Interaktif** | Kartu dokumen SOP lengkap dengan skor kemiripan, badge *Dikutip di jawaban*, cuplikan chunk, dan tautan pill `[DOC_ID - Judul]` di jawaban yang menyorot kartu terkait saat diklik. | `src/ui/renderers.py`, `src/ui/theme.py` |
| **Status 7 Alat MCP & Kesehatan** | Status real-time 1 alat RAG + 6 alat FastMCP (`Siaga` / `Berjalan...` / `Sukses` / `Galat`, latensi, penanda `TULIS`) dan kesehatan API, ChromaDB, MCP, SQLite. | `src/ui/renderers.py`, `src/ui/runtime.py` |
| **Human-in-the-Loop (HITL)** | Panel konfirmasi **Setujui & Jalankan / Tolak Aksi** sebelum `create_maintenance_ticket` dan `update_ticket_status` (default aktif), tombol **Stop**, dan **Percakapan Baru**. | `src/agent_core.py`, `src/ui/handlers.py` |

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
5. Opsi peluncuran & mode demo luring (`--mock` tanpa API key/kuota):
   ```bash
   uv run python app.py --mock
   uv run python app.py --port 7860 --share
   ```

### Tangkapan Layar Dashboard

- **Beranda & Jejak ReAct + Sitasi Interaktif (Desktop 1440px)**:
  - ![Trace ReAct Skenario 1](docs/screenshots/desktop_01_s1_trace.png)
  - ![Sumber Rujukan Interaktif](docs/screenshots/desktop_01b_s1_sources.png)
- **Status Alat MCP & Konfirmasi Human-in-the-Loop**:
  - ![Status Alat MCP](docs/screenshots/desktop_02_s2_mcp_status.png)
  - ![Konfirmasi HITL](docs/screenshots/desktop_03a_hitl_confirm.png)
- **Tampilan Mobile Responsif (390px)**:
  - ![Mobile Skenario 1](docs/screenshots/mobile_01_s1_sop.png)

### Troubleshooting Singkat

- **Badge header menampilkan *Indeks ChromaDB kosong (0 chunk)***: jalankan `uv run python scripts/build_index.py --reset` atau klik tombol **Bangun Indeks SOP** di tab *Status Alat MCP*.
- **Error `API Key Gemini tidak ditemukan` / kuota 429**: periksa `GEMINI_API_KEY` di `.env`, atau luncurkan `python app.py --mock` untuk demo luring deterministik.
- **Skenario 4 menolak transisi `Assigned -> Assigned`**: setelah menguji S4 di mode LIVE, klik tombol **Reset Data Tiket** pada tab *Status Alat MCP* untuk mengembalikan 10 tiket resmi ke status awal (`TK-020` kembali `Verified`).
- **Detail log kesalahan**: catatan teknis tersimpan di `logs/app.log` (tidak ditampilkan sebagai stack trace ke pengguna).

Dokumen terkait Milestone 5: [docs/m5_performance.md](docs/m5_performance.md), [docs/m5_rubric_traceability.md](docs/m5_rubric_traceability.md), dan [docs/m5_video_script_and_report_outline.md](docs/m5_video_script_and_report_outline.md).

## Tim pengembang

| Peran | Nama dan NIM | Fokus |
|---|---|---|
| AI Architect & Solver Engineer | Lucas Pardede (`12S24015`) | Search, solver, vector store, dan agen |
| Data Modeler & Knowledge Engineer | Ika Maria Manurung (`12S24021`) | Model domain, graf FITE, SOP, dan korpus |
| QA, Sensitivity & Interface Lead | Geralda Natali Gultom (`12S24051`) | Pengujian, benchmark, dan CLI |
