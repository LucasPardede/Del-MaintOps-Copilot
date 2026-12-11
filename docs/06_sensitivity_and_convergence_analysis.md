# Laporan Analisis Sensitivitas & Pengujian Kasus Ekstrem (Milestone 2)

**Del-MaintOps Copilot — Fakultas Informatika dan Teknik Elektro (FITE), Institut Teknologi Del**  
*Mata Kuliah: 10S3001 Kecerdasan Buatan (+P) | Tugas 2 (Milestone 2 - W04)*  
*Kelompok 1 (Grup 01): Lucas Pardede (12S24015), Ika Maria Manurung (12S24021), Geralda Natali Gultom (12S24051)*

---

## 1. Ringkasan Eksekutif

Laporan ini menyajikan hasil empiris terbaru dari eksekusi `scripts/run_m2_benchmark.py` setelah perbaikan efisiensi CSP (reduksi domain $O(|\mathcal{K}|)$, trail-based forward checking, LCV sadar-beban/SLA) dan peningkatan GA (*fast numeric evaluation* + *memetic bottleneck repair*):

1. **CSP Solver**: Kini menyelesaikan skala kecil hingga sangat besar ($5 \text{ s/d } 100$ tiket) dengan **100% VALID (0 pelanggaran SLA & kapasitas shift)** dalam waktu **0.34 ms – 160.47 ms** (turun drastis dari versi sebelumnya yang membutuhkan $6583.90\text{ ms}$ pada 50 tiket).
2. **Memetic Elitist GA**: Menunjukkan konvergensi bertahap yang nyata dan monoton pada skenario kompleks 25 tiket (Gen 1 fitness `675.22` $\to$ Gen 60 fitness `860.59`), serta mencapai biaya lebih rendah daripada CSP pada skala 25 dan 50 tiket (`51.5` vs `54.5` dan `104.6` vs `138.0`).

---

## 2. Pengujian Skalabilitas Ukuran Masalah (5 s/d 100 Tiket)

Tabel berikut merupakan output langsung dari `python scripts/run_m2_benchmark.py`:

| Skenario Pengujian | Tiket | Teknisi | CSP Waktu (ms) | CSP Status | GA Waktu (ms) | GA Status | CSP Penalti | GA Penalti |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Skala Kecil** | 5 | 3 | **0.34 ms** | **VALID** | 52.02 ms | **VALID** | **15.5** | 21.4 |
| **Skala Sedang (Resmi)** | 10 | 3 | **0.54 ms** | **VALID** | 75.00 ms | **VALID** | **36.5** | 40.3 |
| **Skala Besar** | 25 | 4 | **4.88 ms** | **VALID** | 163.81 ms | **VALID** | 54.5 | **51.5** |
| **Skala Sangat Besar** | 50 | 5 | **18.33 ms** | **VALID** | 282.05 ms | **VALID** | 138.0 | **104.6** |
| **Skala Ekstrem** | 100 | 8 | **160.47 ms** | **VALID** | 1038.01 ms | PELANGGARAN (SLA minor) | **221.5** | 301.6 |

### Analisis Skalabilitas:
1. **Keunggulan CSP pada Validitas & Kecepatan Real-Time**:
   Dengan reduksi domain ke variabel teknisi dan *trail-based forward checking*, CSP mengeksplorasi solusi secara deterministik tanpa *deepcopy* berulang. Pada 50 tiket, runtime turun **>350x** (dari `6583.90 ms` menjadi `18.33 ms`) dan pada 100 tiket tetap selesai dalam `160.47 ms` dengan 0 pelanggaran.
2. **Keunggulan GA pada Optimasi Biaya Rute Skala Menengah-Besar (25–50 Tiket)**:
   Pada 25 dan 50 tiket, seluruh batasan wajib terpenuhi (**VALID**), dan GA mampu menekan penalti total lebih rendah dari CSP (`104.6` vs `138.0` pada 50 tiket) karena operator mutasi dan *local search* meminimalkan variasi beban kerja dan jarak tempuh antar ruangan.
3. **Batas Kompleksitas 100 Tiket**:
   Pada 100 tiket dengan 8 teknisi, CSP tetap menemukan jadwal **100% VALID** dalam 160 ms, sedangkan GA stokastik dengan anggaran 80 generasi masih menyisakan penalti minor pada beberapa tiket SLA 2 jam (`301.6` vs `221.5`), menunjukkan bahwa CSP lebih andal untuk jaminan kelayakan keras (*hard feasibility*) pada beban ekstrem.

---

## 3. Analisis Konvergensi Algoritma Genetika (25 Tiket Kompleks)

Eksperimen dilakukan pada dataset 25 tiket ($P=60, G=60, P_c=0.85, P_m=0.20, E=3$):

| Generasi | Best Fitness | Best Cost / Penalti | Jumlah Pelanggaran |
|:---:|:---:|:---:|:---:|
| **Gen 1** | 675.22 | 147.10 | 0 |
| **Gen 5** | 745.71 | 133.10 | 0 |
| **Gen 10** | 764.53 | 129.80 | 0 |
| **Gen 20** | 823.72 | 120.40 | 0 |
| **Gen 30** | 823.72 | 120.40 | 0 |
| **Gen 40** | 852.51 | 116.30 | 0 |
| **Gen 50** | 855.43 | 115.90 | 0 |
| **Gen 60** | **860.59** | **115.20** | **0** |

**Temuan Konvergensi:**
- Tidak terjadi stagnasi prematur: *Best Cost* turun konsisten sebesar **21.7%** dari `147.10` (Gen 1) ke `115.20` (Gen 60).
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
