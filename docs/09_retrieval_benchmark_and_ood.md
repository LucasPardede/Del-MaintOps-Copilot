# Evaluasi & Analisis Benchmark Temu Balik Semantik (Milestone 3)

**Del-MaintOps Copilot — Fakultas Informatika dan Teknik Elektro (FITE), Institut Teknologi Del**  
*Mata Kuliah: 10S3001 Kecerdasan Buatan (+P) | Tugas 3 (Milestone 3 - W07)*  
*Kelompok 1 (Grup 01): Lucas Pardede (12S24015), Ika Maria Manurung (12S24021), Geralda Natali Gultom (12S24051)*

---

## 1. Pengaturan Eksperimen Benchmark

Evaluasi dijalankan secara reproduktif melalui `uv run python scripts/benchmark_retrieval.py` terhadap indeks persisten ChromaDB (`chroma_db/`, collection `sop_fite`, 46 chunk dari 15 dokumen korpus) dengan model embedding `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`.

Dataset uji (`data/benchmark_queries.json`) terdiri dari **18 kueri** dalam 4 kategori:
1. **`synonym` (8 kueri, Q01–Q08)**: Kueri kerusakan fasilitas berbahasa Indonesia non-literal yang **sengaja menghindari kata kunci SOP** (mis. *"alat yang memancarkan slide ke dinding kelas tiba-tiba mati"* untuk `SOP-01`).
2. **`ambiguous` (2 kueri, Q09–Q10)**: Kueri umum/lintas-dokumen yang relevan ke beberapa SOP/KB sekaligus.
3. **`ood_far` (4 kueri, Q11–Q14)**: Topik luar domain yang jauh dari kampus/fasilitas (kuliner, sepak bola, pertanian, tiket pesawat).
4. **`ood_near` (4 kueri, Q15–Q18)**: Topik kampus/akademik yang memakai kosakata mirip korpus (beasiswa, pengisian KRS, pembayaran uang kuliah, sidang tugas akhir) untuk menguji ketahanan *false accept*.

*(Output mentah lengkap tersedia di [`docs/retrieval_benchmark_results.md`](retrieval_benchmark_results.md) dan [`reports/retrieval_benchmark_results.json`](../reports/retrieval_benchmark_results.json)).*

---

## 2. Hasil Metrik Akurasi Temu Balik (Hit@k & MRR)

### 2.1 Ringkasan Performa Pencarian Semantik vs Baseline Kata Kunci

| Metrik Evaluasi | Pencarian Semantik (`SOPVectorStore`) | Baseline Kata Kunci (`detect_category`) |
|---|:---:|:---:|
| **Hit@1 (Semua Relevan, n=10)** | **0.800 (8/10)** | 0.000 (0/10) |
| **Hit@3 (Semua Relevan, n=10)** | **1.000 (10/10)** | — |
| **Mean Reciprocal Rank (MRR)** | **0.900** | — |
| **Hit@1 `synonym` (n=8)** | **0.750 (6/8)** | 0.000 (0/8) |
| **Hit@3 `synonym` (n=8)** | **1.000 (8/8)** | — |
| **Hit@1 `ambiguous` (n=2)** | **1.000 (2/2)** | 0.000 (0/2) |
| **Rata-rata Cosine Top-1 (Relevan)** | **0.477** | — |
| **Rata-rata Cosine ke Target** | **0.469** | — |

### 2.2 Analisis Kueri yang Melenceng di Rank-1 (Q02 & Q03)
Seluruh 10 kueri relevan berhasil ditemukan dalam top-3 (**Hit@3 = 100%**). Dua kueri sinonim yang tidak berada di rank-1 tetap muncul tepat di **rank-2**:
- **Q02** (*"ruangan terasa gerah dan mesin penyejuk meneteskan air ke atas perangkat praktikum"* $\to$ target `SOP-02`): Rank-1 adalah `SOP-04` (`0.484`, karena kata *"air"* & *"ruangan"*) dan `SOP-02` berada sangat dekat di Rank-2 (`0.458`).
- **Q03** (*"mahasiswa di lab tidak bisa membuka situs apa pun karena sambungan online terputus"* $\to$ target `SOP-03`): Rank-1 adalah `SOP-06` (`0.395`, karena konteks *"mahasiswa di lab"*) dan `SOP-03` berada di Rank-2 (`0.340`).

Hal ini menegaskan pentingnya mengembalikan `top_k = 3` (bukan `top_k = 1`) kepada layer RAG/Agent pada Milestone 4 agar konteks target selalu ikut tertangkap.

---

## 3. Evaluasi Penolakan Out-of-Domain (OOD Rejection) & Kalibrasi Threshold

Dengan mendefinisikan kelas positif = **kueri OOD yang harus ditolak** (`top_similarity < threshold`):

### 3.1 Sweep Threshold (`0.20` – `0.60`)

| Threshold | TP | FP | FN | TN | Precision | Recall | False-Rejection Rate | Recall `ood_far` | Recall `ood_near` | F1 OOD |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 0.20 | 1 | 0 | 7 | 10 | 1.000 | 0.125 | 0.000 | 0.250 | 0.000 | 0.222 |
| 0.25 | 3 | 0 | 5 | 10 | 1.000 | 0.375 | 0.000 | 0.500 | 0.250 | 0.545 |
| 0.30 | 3 | 0 | 5 | 10 | 1.000 | 0.375 | 0.000 | 0.500 | 0.250 | 0.545 |
| **0.35** | **6** | **0** | **2** | **10** | **1.000** | **0.750** | **0.000** | **0.750** | **0.750** | **0.857** |
| 0.40 | 6 | 2 | 2 | 8 | 0.750 | 0.750 | 0.200 | 0.750 | 0.750 | 0.750 |
| 0.45 | 6 | 3 | 2 | 7 | 0.667 | 0.750 | 0.300 | 0.750 | 0.750 | 0.706 |
| 0.50 | 7 | 7 | 1 | 3 | 0.500 | 0.875 | 0.700 | 1.000 | 0.750 | 0.636 |

### 3.2 Sebaran Skor Similarity Top-1 (Kuartil)

| Kelompok | n | Min | Q1 | Median | Q3 | Max |
|---|---:|---:|---:|---:|---:|---:|
| `synonym` | 8 | 0.395 | 0.426 | 0.465 | 0.484 | 0.538 |
| `ambiguous` | 2 | 0.528 | 0.542 | 0.555 | 0.569 | 0.582 |
| `ood_far` | 4 | 0.042 | 0.177 | 0.263 | 0.346 | 0.471 |
| `ood_near` | 4 | 0.242 | 0.304 | 0.335 | 0.413 | 0.615 |

### 3.3 Analisis Kalibrasi & Kasus Tumpang-Tindih OOD
1. **Threshold Terkalibrasi = `0.35`**:
   - Mencapai **Precision = 1.000**, **Recall = 0.750**, **F1 = 0.857**, dan **False-Rejection Rate = 0.000** (nol kueri relevan yang salah ditolak; `min` skor relevan `0.395 > 0.35`).
   - Menaikkan threshold ke `0.40` tidak meningkatkan recall OOD (`0.750` tetap) tetapi langsung menyebabkan **20% false-rejection** pada kueri relevan (Q03 dan Q05 jatuh).
2. **Analisis Dua Kasus False-Accept (`Q14` dan `Q16`)**:
   - **Q14** (*"harga tiket pesawat Jakarta ke Medan"* $\to$ `KB-14`, sim `0.471`): Kata *"tiket"* muncul sangat dominan di seluruh korpus pemeliharaan fasilitas ("tiket kerusakan"), sehingga model multibahasa mengaitkan *tiket pesawat* dengan dokumen pengelolaan tiket.
   - **Q16** (*"kapan batas pengisian KRS"* $\to$ `KB-09`, sim `0.615`): Kata *"batas"* dan konteks waktu administratif beririsan kuat secara leksikal dengan `KB-09` (*Kebijakan SLA, Prioritas & Eskalasi Tiket* yang membahas "batas waktu").
3. **Kesimpulan & Mitigasi Lanjutan**:
   - Guardrail berbasis ambang batas cosine (`0.35`) efektif menyaring **75%** kueri OOD (termasuk 3 dari 4 kueri *ood_near* akademik seperti beasiswa, pembayaran SPP, dan sidang TA) tanpa mengorbankan satu pun kueri domain.
   - Untuk menangani kasus homonim/polisemi seperti *"tiket pesawat"* atau *"batas KRS"* yang lolos di atas `0.35`, lapisan Agent & Guardrails (Milestone 4) akan menambahkan **LLM Relevance Verification / System Prompt Grounding** agar agen tetap menolak pertanyaan non-fasilitas meskipun skor vektor melebihi `0.35`.
