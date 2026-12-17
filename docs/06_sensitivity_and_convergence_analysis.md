# Laporan Analisis Sensitivitas & Pengujian Kasus Ekstrem (Milestone 2)

**Del-MaintOps Copilot — Fakultas Informatika dan Teknik Elektro (FITE), Institut Teknologi Del**  
*Mata Kuliah: 10S3001 Kecerdasan Buatan (+P) | Tugas 2 (Milestone 2 - W04)*  
*Kelompok 1 (Grup 01): Lucas Pardede (12S24015), Ika Maria Manurung (12S24021), Geralda Natali Gultom (12S24051)*

---

## 1. Ringkasan Eksekutif

Laporan ini menyajikan hasil empiris terbaru dari eksekusi `scripts/run_m2_benchmark.py` setelah perbaikan efisiensi CSP (reduksi domain $O(|\mathcal{K}|)$, trail-based forward checking, LCV sadar-beban/SLA) dan peningkatan GA (*fast numeric evaluation* + *memetic bottleneck repair*):

1. **CSP Solver**: Kini menyelesaikan skala kecil hingga ekstrem ($5 \text{ s/d } 100$ tiket) dengan **100% VALID (0 pelanggaran SLA & kapasitas shift)** dalam waktu **0.26 ms – 125.59 ms** (turun drastis dari versi awal yang membutuhkan $6583.90\text{ ms}$ pada 50 tiket).
2. **Memetic Elitist GA**: Setelah pembaruan *SLA-aware greedy warm-start* dan *FIFO + swap memetic repair*, GA kini mencapai **100% VALID (0 pelanggaran SLA & shift)** di **seluruh skala** termasuk **100 tiket (370.76 ms, penalti 216.7)**, menunjukkan konvergensi monoton pada 25 tiket (Gen 1 fitness `735.84` $\to$ Gen 40–60 fitness `865.05`), serta menekan penalti total lebih rendah dari CSP pada skala 25, 50, dan 100 tiket.

---

## 2. Pengujian Skalabilitas Ukuran Masalah (5 s/d 100 Tiket)

Tabel berikut merupakan output langsung dari `uv run python scripts/run_m2_benchmark.py`:

| Skenario Pengujian | Tiket | Teknisi | CSP Waktu (ms) | CSP Status | GA Waktu (ms) | GA Status | CSP Penalti | GA Penalti |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Skala Kecil** | 5 | 3 | **0.26 ms** | **VALID** | 36.84 ms | **VALID** | **15.5** | 21.4 |
| **Skala Sedang (Resmi)** | 10 | 3 | **0.46 ms** | **VALID** | 52.55 ms | **VALID** | **36.5** | 37.4 |
| **Skala Besar** | 25 | 4 | **3.48 ms** | **VALID** | 114.93 ms | **VALID** | 54.5 | **48.6** |
| **Skala Sangat Besar** | 50 | 5 | **14.06 ms** | **VALID** | 223.52 ms | **VALID** | 138.0 | **90.6** |
| **Skala Ekstrem** | 100 | 8 | **125.59 ms** | **VALID** | 370.76 ms | **VALID** | 221.5 | **216.7** |

### Analisis Skalabilitas:
1. **Keunggulan CSP pada Validitas & Kecepatan Real-Time**:
   Dengan reduksi domain ke variabel teknisi, *trail-based forward checking*, serta fase pencarian ketat 0-keterlambatan SLA, CSP mengeksplorasi solusi secara deterministik tanpa *deepcopy* berulang. Pada 50 tiket runtime hanya **14.06 ms** dan pada 100 tiket selesai dalam **125.59 ms** dengan 0 pelanggaran.
2. **Keunggulan GA pada Optimasi Biaya Rute Skala Menengah hingga Ekstrem (25–100 Tiket)**:
   Pada skala 25, 50, dan 100 tiket, seluruh batasan wajib terpenuhi (**100% VALID**), dan GA mampu menekan penalti total lebih rendah dari CSP (`48.6` vs `54.5`, `90.6` vs `138.0`, dan `216.7` vs `221.5`) karena kombinasi *SLA-aware warm-start*, *FIFO/swap memetic repair*, dan mutasi meminimalkan variasi beban serta jarak tempuh antar-ruang.
3. **Keseimbangan Kompleksitas vs Jaminan Deterministik**:
   Meskipun GA mencapai biaya sedikit lebih rendah pada batch besar, CSP tetap lebih unggul untuk penjadwalan *real-time* karena deterministik dan **~3x–100x lebih cepat** (`125.59 ms` vs `370.76 ms` pada 100 tiket).

---

## 3. Analisis Konvergensi Algoritma Genetika (25 Tiket Kompleks)

Eksperimen dilakukan pada dataset 25 tiket ($P=60, G=60, P_c=0.85, P_m=0.20, E=3$):

| Generasi | Best Fitness | Best Cost / Penalti | Jumlah Pelanggaran |
|:---:|:---:|:---:|:---:|
| **Gen 1** | 735.84 | 134.90 | 0 |
| **Gen 5** | 736.38 | 134.80 | 0 |
| **Gen 10** | 752.45 | 131.90 | 0 |
| **Gen 20** | 780.64 | 127.10 | 0 |
| **Gen 30** | 816.99 | 121.40 | 0 |
| **Gen 40** | **865.05** | **114.60** | **0** |
| **Gen 50** | **865.05** | **114.60** | **0** |
| **Gen 60** | **865.05** | **114.60** | **0** |

**Temuan Konvergensi:**
- Tidak terjadi pelanggaran batasan sejak awal evolusi; *Best Cost* turun konsisten sebesar **15.0%** dari `134.90` (Gen 1) menuju titik optimal stabil `114.60` pada Gen 40–60.
- Elitisme ($E=3$) menjaga kurva kebugaran monoton tidak menurun di setiap generasi tanpa kehilangan solusi legal.

---

## 4. Pengujian Kasus Ekstrem (Edge Cases)

| Skenario Kasus Ekstrem | Beban Uji | Respon CSP Solver | Respon GA Solver |
|---|---|---|---|
| **1. Over-Constrained (Ketiadaan Kualifikasi)** | 1 tiket `Mati Listrik`, hanya tersedia teknisi Jaringan murni | **Menolak Elegan**: AC-3 mendeteksi $D(X_i) = \emptyset$ | **Pelanggaran Terdeteksi**: `is_valid=False` (+50.000 penalti) |
| **2. Emergency Surge (Lonjakan Darurat)** | 6 tiket `Tinggi` serentak (Listrik & Proyektor) | **100% VALID**: beban dibagi merata ke teknisi kompatibel | **100% VALID**: terbagi paralel tanpa SLA overrun |
| **3. Single Technician (Teknisi Tunggal)** | 10 tiket resmi ditangani 1 teknisi serba bisa | **100% VALID**: prioritas Tinggi $\to$ Sedang $\to$ Rendah terjaga ketat | **100% VALID**: rute berurutan tanpa pelanggaran SLA |

---

## 5. Kesimpulan & Rekomendasi Arsitektur
- **Primary Engine (Real-time Dispatch)**: Gunakan **CSP Solver** karena kecepatannya (< 20 ms hingga 50 tiket, ~160 ms pada 100 tiket) serta jaminan matematis kepatuhan kualifikasi, prioritas, kapasitas shift, dan SLA.
- **Batch Route Optimizer**: Gunakan **Memetic GA Solver** untuk penjadwalan batch periodik saat seluruh tiket layak kapasitas dan prioritas utama adalah meminimalkan total jarak tempuh serta menyeimbangkan beban kerja teknisi.
