# Del-MaintOps Copilot

**Generative AI-Driven Facility Recommendation & Decision Support System for FITE IT Del**

Asisten cerdas terintegrasi bagi civitas akademika Fakultas Informatika dan Teknik Elektro (FITE) Institut Teknologi Del untuk pelaporan kerusakan fasilitas gedung (Proyektor/Infokus, AC, Jaringan/LAN/WiFi, Kelistrikan/Panel, PC, Idea Hub, CCTV, dan fasilitas umum), penentuan rute teknisi optimal, penjadwalan multi-teknisi berbasis batasan bisnis, serta pencarian semantik SOP dan kebijakan berbasis vector store.

> Status Proyek: **Milestone 1 (W02), Milestone 2 (W04), & Milestone 3 (W07) Terintegrasi Penuh** — State-Space Search (`UCS`/`A*`), Constraint Optimization (`CSP` AC-3 & `Memetic GA`), serta Enterprise Knowledge Base (`Word-Aware Chunking` + `Sentence-Transformers` + `ChromaDB` Persistent + `OOD Guardrail`).

---

## Arsitektur Sistem Terpadu (Milestone 1–3)

```mermaid
flowchart TB
    subgraph L1["1. Data & Knowledge Layer (M1–M3)"]
        A1["Korpus 15 Dokumen SOP & Kebijakan (data/corpus/*.md)"]
        A2["Word-Aware Recursive Chunker (src/knowledge/chunker.py)"]
        A3["ChromaDB Persistent Vector Store + MiniLM-L12-v2 (vector_store.py)"]
        A4["Graf Topologi Kanonikal FITE & Data Tiket/Teknisi (graph.py, data_loader.py)"]
    end

    subgraph L2["2. Reasoning & Optimization Layer (M1–M2)"]
        B1["PriorityTicketQueue (heapq min-heap + FIFO)"]
        B2["Navigation & Dispatch Search: UCS / A* (S_nav & S_dispatch)"]
        B3["CSP Solver: AC-3 + Trail MAC + MRV/Degree + SLA-Aware LCV"]
        B4["Memetic GA Solver: Tournament, Crossover, Elitism & Bottleneck Repair"]
    end

    subgraph L3["3. Interface & Evaluation Layer (M1–M3)"]
        C1["Unified CLI Copilot (src/interfaces/cli_app.py)"]
        C2["M2 Sensitivity & Scaling Benchmark (scripts/run_m2_benchmark.py)"]
        C3["M3 Retrieval & OOD Benchmark (scripts/benchmark_retrieval.py)"]
        C4["Automated Pytest Suite (90/90 PASSED)"]
    end

    A1 --> A2 --> A3
    A3 --> C1
    A3 --> C3
    A4 --> B2 --> B3
    A4 --> B4
    B1 --> C1
    B2 --> C1
    B3 --> C1
    B4 --> C1
    B3 --> C2
    B4 --> C2
```

---

## Struktur Direktori Repositori

```
Del-MaintOps-Copilot/
├── data/
│   ├── corpus/                              # 15 dokumen korpus SOP & KB (SOP-01..08, KB-09..15)
│   └── benchmark_queries.json               # 18 kueri uji M3 (synonym, ambiguous, ood_far, ood_near)
├── docs/                                    # Dokumentasi teknis terurut (M1 -> M2 -> M3)
│   ├── 01_problem_framing.md                # [M1] Profil FITE, pain points & alur kerja terpadu
│   ├── 02_peas_specification.md             # [M1] Spesifikasi PEAS & 6 sifat lingkungan
│   ├── 03_state_space_search.md             # [M1] Formulasi formal S_nav & S_dispatch + bukti heuristik
│   ├── 04_sops_knowledge_base.md            # [M1/M2] Alur SOP, form tiket, 10 tiket resmi & SOP lapangan
│   ├── 05_constraint_modeling_csp_ga.md     # [M2] Pemodelan matematis formal CSP & GA
│   ├── 06_sensitivity_and_convergence_analysis.md # [M2] Benchmark skalabilitas 5-100 tiket & konvergensi
│   ├── 07_embedding_and_vector_store.md     # [M3] Pemilihan model embedding & desain ChromaDB persisten
│   ├── 08_corpus_and_chunking.md            # [M3] Kurasi korpus, cleaning, chunking & hasil grid eksperimen
│   ├── 09_retrieval_benchmark_and_ood.md    # [M3] Analisis lengkap Hit@k, MRR, OOD rejection & kalibrasi
│   ├── embedding_model_comparison.md        # [M3] Perbandingan 3 model Sentence-Transformers
│   ├── retrieval_benchmark_results.md       # [M3] Tabel keluaran otomatis benchmark_retrieval.py
│   └── chunking_experiment_results.md       # [M3] Tabel keluaran otomatis chunking_experiment.py
├── reports/                                 # Artefak JSON hasil eksperimen M3
│   ├── retrieval_benchmark_results.json
│   └── chunking_grid_results.json
├── scripts/                                 # Skrip CLI evaluasi & indexing
│   ├── build_index.py                       # Bangun indeks ChromaDB persisten (chroma_db/)
│   ├── compare_embedding_models.py          # Benchmark komparatif 3 model embedding
│   ├── chunking_experiment.py               # Grid eksperimen parameter chunking (52 kombinasi)
│   ├── benchmark_retrieval.py               # Benchmark Hit@k, MRR, OOD rejection & baseline kata kunci
│   ├── run_m2_benchmark.py                  # Benchmark skalabilitas M2 (5-100 tiket) & konvergensi GA
│   └── generate_unified_report.py           # Generator laporan dokumen Word terpadu
├── src/
│   ├── core/
│   │   ├── __init__.py
│   │   └── models.py                        # Entitas bisnis (Ticket, MaintenanceTicket, Technician, Queue)
│   ├── navigation/
│   │   ├── __init__.py
│   │   ├── graph.py                         # Graf kanonikal Gedung FITE (Lantai 1 & 2)
│   │   └── router.py                        # UCS, A*, Multi-Ticket Dispatch Search & DistanceMatrix
│   ├── optimization/
│   │   ├── __init__.py
│   │   ├── csp_solver.py                    # AC-3 + Trail-based MAC + MRV/Degree + SLA-Aware LCV
│   │   ├── ga_solver.py                     # Memetic Elitist GA dengan bottleneck & SLA repair
│   │   └── solver.py                        # Unified Facade Engine & CLI solver
│   ├── knowledge/
│   │   ├── __init__.py
│   │   ├── sops.py                          # Katalog SOP, deteksi kategori & eskalasi urgensi
│   │   ├── data_loader.py                   # 10 tiket resmi M2, pool teknisi & generator skenario
│   │   ├── retrieval_config.py              # Konfigurasi terpusat embedding, chunking & threshold OOD
│   │   ├── chunker.py                       # Word-aware recursive chunker dengan overlap
│   │   └── vector_store.py                  # SOPVectorStore (ChromaDB PersistentClient + cosine)
│   └── interfaces/
│       ├── __init__.py
│       └── cli_app.py                       # Aplikasi CLI Copilot interaktif terpadu (Menu 1-10)
├── tests/                                   # Test suite otomatis terpadu (90 tests PASSED)
│   ├── test_01_search_baseline.py           # [M1] PriorityQueue, UCS, A*, S_dispatch, simetri graf
│   ├── test_02_csp_solver.py                # [M2] CSP 10 tiket, AC-3, kasus kompleks 50 tiket
│   ├── test_03_ga_solver.py                 # [M2] GA 10 tiket, elitisme monoton, kasus kompleks 50 tiket
│   ├── test_04_edge_cases.py                # [M2] Unqualified tech, over-capacity shift, surge, solo tech
│   ├── test_05_integration_and_cli.py       # [M1/M2] Distance matrix, solver facade & alur CLI
│   ├── test_06_chunker.py                   # [M3] Validasi chunking & 15 dokumen korpus
│   ├── test_07_vector_store.py              # [M3] Persistensi ChromaDB, cosine, hybrid search, OOD
│   ├── test_08_benchmark_metrics.py         # [M3] Verifikasi rumus Hit@k, MRR, OOD & kalibrasi
│   └── test_09_cli_semantic_search.py       # [M3] Menu 9 CLI Semantic Search & penolakan OOD
├── solver.py                                # Root entry-point solver Milestone 2
├── Makefile                                 # Otomasi perintah terminal
├── pyproject.toml                           # Manajemen proyek Astral uv
├── uv.lock                                  # Lockfile dependensi reproduktif
└── README.md
```

---

## Ringkasan Capaian Empiris (M1–M3)

- **Milestone 1 (Navigasi & Dispatch)**: `A*` konsisten dengan `UCS` pada seluruh simpul `FITE_UNIFIED_GRAPH` (dan pada ruang keadaan multi-tiket $S_{\text{dispatch}} = (\ell, R, \tau)$ dengan aksi terpisah `Move` dan `Service`).
- **Milestone 2 (Constraint Solver)**:
  - **CSP (`AC-3 + MAC + MRV/LCV`)**: Menyelesaikan 10 tiket resmi dalam `< 1 ms` (`0` pelanggaran SLA) dan skala kompleks 50–100 tiket dalam `15–160 ms` (`100% VALID`).
  - **Memetic GA**: Konvergensi monoton dari Gen 1 (`cost 147.10`) ke Gen 60 (`cost 115.20`) pada skenario 25 tiket dan mengungguli biaya penalti rute CSP pada 25–50 tiket (`51.5` vs `54.5` dan `104.6` vs `138.0`).
- **Milestone 3 (Vector Knowledge Base & Retrieval Benchmark)**:
  - **Akurasi Temu Balik**: `Hit@1 = 0.800`, `Hit@3 = 1.000`, `MRR = 0.900` (berbanding `0.000` pada baseline kata kunci terhadap kueri sinonim & ambigu).
  - **OOD Rejection (`threshold = 0.35`)**: `Precision = 1.000`, `Recall = 0.750`, `F1 = 0.857`, `False-Rejection Rate = 0.000`.

---

## Panduan Eksekusi (Astral `uv`)

### 1. Setup Environment
```bash
uv sync --extra dev
```

### 2. Menjalankan Seluruh Test Suite (90 Tests)
```bash
uv run pytest -v
```

### 3. Menjalankan Aplikasi Copilot CLI Interaktif (M1 + M2 + M3)
```bash
uv run python src/interfaces/cli_app.py
```

### 4. Menjalankan Constraint Solver & Benchmark Milestone 2
```bash
uv run python solver.py
uv run python scripts/run_m2_benchmark.py
```

### 5. Membangun Indeks ChromaDB & Menjalankan Benchmark Milestone 3
```bash
uv run python scripts/build_index.py --reset
uv run python scripts/benchmark_retrieval.py
uv run python scripts/chunking_experiment.py
```

---

## Tim Pengembang (Kelompok 1 / Grup 01)

| Peran | Nama & NIM | Fokus Kontribusi |
|---|---|---|
| **AI Architect & Solver Engineer** | **Lucas Pardede** (`12S24015`) | Formulasi ruang keadaan M1, CSP AC-3/MAC & GA M2, Vector Store ChromaDB & pemilihan model M3 |
| **Data Modeler & Knowledge Engineer** | **Ika Maria Manurung** (`12S24021`) | Domain models, graf FITE, SOP knowledge base, kurasi 15 korpus & word-aware chunking |
| **QA, Sensitivity & Interface Lead** | **Geralda Natali Gultom** (`12S24051`) | Pengujian otomatis `pytest`, benchmark sensitivitas M2, benchmark `Hit@k`/OOD M3 & CLI terpadu |

## Milestone 4 — ReAct Agent + RAG + MCP

### Persiapan environment

Gunakan Python yang didukung proyek dan `uv`:

```bash
uv sync --extra dev
```

Dependency runtime Milestone 4 tercantum di `pyproject.toml` (`google-genai`, `mcp`, `python-dotenv`, `chromadb`, dan `sentence-transformers`) dan versinya dikunci di `uv.lock`. Jika menambahkan paket secara manual, gunakan:

```bash
uv add "google-genai>=2.33.0" "mcp>=1.9.0,<2" python-dotenv chromadb "sentence-transformers>=3.0.0" pydantic
```

`pydantic` juga merupakan dependency transitif dari MCP, tetapi dapat ditambahkan langsung jika kode proyek mengimpor API Pydantic secara langsung. `uv add` memperbarui `pyproject.toml` dan `uv.lock`.

Buat `.env` di root proyek (jangan commit file ini):

```dotenv
GEMINI_API_KEY=isi_api_key_anda
# Opsional:
# GEMINI_MODEL=gemini-3.5-flash-lite
# MAINTOPS_DB_PATH=data/maintops.db
# MAINTOPS_CHROMA_DIR=chroma_db
```

`.gitignore` mengabaikan `.env`, `.env.local`, basis data SQLite lokal, dan `chroma_db*/`. Jangan menyimpan API key di source control.

### Bangun knowledge index

Jika ChromaDB belum berisi indeks SOP, bangun dari korpus internal:

```bash
uv run python scripts/build_index.py --reset
```

### Jalankan agen CLI

Percakapan interaktif mempertahankan konteks multi-giliran. Ketik `/trace` untuk mengaktifkan atau mematikan ringkasan langkah ReAct yang menampilkan thought ringkas, nama dan argumen alat, observation, koreksi diri, dan sitasi yang sudah diverifikasi:

```bash
uv run python src/copilot_cli.py --interactive
```

Satu pertanyaan dengan trace:

```bash
uv run python src/copilot_cli.py --query "Cek status TK-020 dan langkah K3 penanganannya" --trace
```

Alias entry point root juga tersedia: `uv run python agent_core.py --interactive`.

### Jalankan MCP server secara terpisah

Server FastMCP menggunakan transport stdio ketika diluncurkan oleh agen, jadi biasanya tidak perlu dijalankan di terminal terpisah. Untuk inspeksi/manual client MCP:

```bash
uv run python mcp_server.py
```

Proses ini menunggu pesan MCP melalui stdin/stdout. Jangan mengetik pertanyaan biasa ke terminal server. Tutup dengan `Ctrl+C`; agen CLI mengelola lifecycle server MCP otomatis.
