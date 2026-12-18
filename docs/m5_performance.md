# Laporan Performa & Stabilitas Live — Milestone 5 (Dashboard Web Gradio)

- **Tanggal pengujian**: 18 Desember 2026
- **Model LLM**: `gemini-3.5-flash-lite` (via `google-genai` `generate_content_stream`)
- **Vector Store**: ChromaDB persisten (`chroma_db/`, collection `sop_fite`, 46 chunk) + `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (CPU, offline cache)
- **Server Alat**: FastMCP (`src/mcp_server.py`, 6 alat operasional) + SQLite terisolasi
- **Konfigurasi warm-up**: `AppRuntime` memuat `SOPVectorStore` dan model embedding di thread latar saat startup aplikasi (**11.183,7 ms** / ~11,2 detik sekali di awal, non-blocking terhadap peluncuran HTTP Gradio ~257 ms).

---

## 1. Hasil Uji 5 Skenario Live (Setelah Warm-Up)

Target TTFT (*Time-to-First-Token*): **< 3.000 ms (3 detik)** setelah warm-up.

| Skenario | Kueri | Iterasi | TTFT dari Mulai (ms) | TTFT Fase Sintesis (ms) | Total Latensi (ms) | Target TTFT < 3s | Status & Sitasi |
|---|---|---:|---:|---:|---:|:---:|---|
| **S1** (RAG SOP + Sitasi) | Layar presentasi di Kelas 711 mati total... | 2 | **1.400,6** | 0,0 | 3.032,2 | Terpenuhi | `completed`, sitasi `[SOP-01]`, `unverified=[]` |
| **S2** (MCP Status + Stok) | Cek status TK-020 & stok Proyektor Cadangan... | 2 | **2.460,5** | 0,0 | 3.334,0 | Terpenuhi | `completed`, `unverified=[]` |
| **S3** (Multi-langkah RAG + MCP + Rute) | Korsleting panel server Labkom 725 + K3 + tiket + rute... | 3 | **7.858,5** | 0,0 | 9.337,4 | Belum (lihat analisis) | `completed`, `self_correction=2`, sitasi `[KB-10]`, `unverified=[]` |
| **S4** (Self-Correction K3) | Tugaskan Roy (`TECH-02`) ke `TK-020` status Assigned | 2 | **2.858,7** | 0,0 | 3.269,2 | Terpenuhi | `completed`, `self_correction=1`, `unverified=[]` |
| **S5** (OOD Guard) | `harga tiket pesawat Jakarta ke Medan` | 0 | N/A (instan) | N/A | **0,0** (<1 ms) | Terpenuhi | `ood_intent_guard`, `rejected_ood=True` |

### Analisis Jujur Capaian Target TTFT < 3 Detik
1. **4 dari 5 skenario (S1, S2, S4, S5) mencapai TTFT < 3 detik** (rentang **0 ms – 2.858,7 ms** setelah warm-up). Peningkatan signifikan dibanding baseline Milestone 4 (`docs/react_qa_traces_live.md`, ~6,4–15,9 detik total per kueri) berasal dari:
   - *Warm-up* `SOPVectorStore` dan model Sentence-Transformers di thread latar (pencarian ChromaDB pasca-warm-up turun dari ~9 detik cold-load menjadi ~19–270 ms).
   - Pemanggilan `generate_content_stream` sehingga token jawaban mulai mengalir segera pada iterasi sintesis akhir (`ttft_synthesis_ms ≈ 0 ms` relatif terhadap awal event `synthesis`).
2. **Skenario 3 belum memenuhi target TTFT < 3 detik dari awal submit** (`7.858,5 ms`). Penyebab faktualnya adalah arsitektur **ReAct sekuensial**: sebelum agen dapat mulai mensintesis jawaban akhir (`token` pertama), agen harus menyelesaikan 2 iterasi pemanggilan alat terlebih dahulu (iterasi 1: RAG `search_sop_knowledge_base` + iterasi 2: `create_maintenance_ticket` dan `calculate_sla_and_route`, termasuk 2 kali `self_correction` atas argumen/duplikasi yang mengembalikan pesan error dari FastMCP). Setiap putaran LLM membutuhkan ~1,5–2,5 detik round-trip ke API Gemini.
3. **Mitigasi UX yang diterapkan**: agar pengguna tidak melihat layar kosong selama putaran alat ReAct tersebut, UI menampilkan **indikator tahap berjalan real-time** (*1. Memeriksa cakupan → 2. Mencari SOP → 3. Memanggil alat → 4. Menyusun jawaban*) dan **memperbarui kartu alat & langkah ReAct secara langsung** pada saat setiap `tool_start`/`tool_end`/`step` terjadi (`first_progress_ms ≈ 0 ms`).

---

## 2. Uji Konkurensi (3 Sesi Paralel)

Diuji menjalankan 3 kueri berbeda secara bersamaan (`asyncio.gather`) menggunakan satu instance `AppRuntime` (berbagi `SOPVectorStore` dan `FacilityOpsStore` SQLite thread-safe):

- **Total waktu dinding (wall-clock) 3 sesi paralel**: **3.190,1 ms**
- **Kesalahan / exception / database lock**: **0 error** (`errors: []` pada seluruh sesi)

| Sesi Paralel | Skenario | TTFT (ms) | Total Latensi (ms) | Iterasi | Hasil |
|---|---|---:|---:|---:|---|
| **PAR-1** | S1 (RAG SOP + Sitasi) | 1.745,3 | 3.190,0 | 2 | `completed`, sitasi `[SOP-01]` |
| **PAR-2** | S2 (MCP Status + Stok) | 2.164,1 | 2.829,7 | 2 | `completed` |
| **PAR-3** | S5 (OOD Guard) | N/A | 0,0 (<1 ms) | 0 | `ood_intent_guard`, `rejected_ood=True` |

Kesimpulan konkurensi: `SOPVectorStore` dan `FacilityOpsStore` (dilindungi `threading.RLock` + `check_same_thread=False`) stabil melayani 3 sesi paralel sekaligus tanpa *freeze*, *race condition*, maupun *SQLite lock*.
