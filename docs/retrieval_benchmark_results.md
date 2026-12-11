# Hasil Benchmark Temu Balik Semantik (Milestone 3)

> Dihasilkan otomatis oleh `scripts/benchmark_retrieval.py`. Jangan disunting manual.

- Waktu eksekusi: 2026-12-11T10:29:28
- Model embedding: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
- Koleksi: `sop_fite` (46 chunk), persist dir: `chroma_db`
- k = 3; threshold OOD = 0.35; jumlah kueri = 18
- Hit/MRR dihitung pada level `doc_id` (chunk dari dokumen sama diciutkan; similarity dokumen = chunk terbaik).

## 1. Metrik kueri relevan (synonym + ambiguous)

| Metrik | Nilai |
|---|---|
| Jumlah kueri relevan | 10 |
| Hit@1 | 0.800 |
| Hit@3 | 1.000 |
| MRR | 0.900 |
| Rata-rata cosine top-1 | 0.477 |
| Rata-rata cosine ke dokumen target | 0.469 |

- `synonym` (n=8): Hit@1=0.750, Hit@3=1.000, MRR=0.875
- `ambiguous` (n=2): Hit@1=1.000, Hit@3=1.000, MRR=1.000

## 2. Penolakan OOD pada threshold 0.35

Kelas positif = kueri yang seharusnya ditolak (OOD).

| TP | FP | FN | TN | Precision | Recall | False-rejection rate | Recall ood_far | Recall ood_near |
|---|---|---|---|---|---|---|---|---|
| 6 | 0 | 2 | 10 | 1.000 | 0.750 | 0.000 | 0.750 | 0.750 |

## 3. Sweep threshold

| Threshold | TP | FP | FN | Precision | Recall | False-rejection | Recall far | Recall near |
|---|---|---|---|---|---|---|---|---|
| 0.20 | 1 | 0 | 7 | 1.000 | 0.125 | 0.000 | 0.250 | 0.000 |
| 0.25 | 3 | 0 | 5 | 1.000 | 0.375 | 0.000 | 0.500 | 0.250 |
| 0.30 | 3 | 0 | 5 | 1.000 | 0.375 | 0.000 | 0.500 | 0.250 |
| 0.35 | 6 | 0 | 2 | 1.000 | 0.750 | 0.000 | 0.750 | 0.750 |
| 0.40 | 6 | 2 | 2 | 0.750 | 0.750 | 0.200 | 0.750 | 0.750 |
| 0.45 | 6 | 3 | 2 | 0.667 | 0.750 | 0.300 | 0.750 | 0.750 |
| 0.50 | 7 | 7 | 1 | 0.500 | 0.875 | 0.700 | 1.000 | 0.750 |
| 0.55 | 7 | 9 | 1 | 0.438 | 0.875 | 0.900 | 1.000 | 0.750 |
| 0.60 | 7 | 10 | 1 | 0.412 | 0.875 | 1.000 | 1.000 | 0.750 |

## 4. Sebaran similarity top-1 dan kalibrasi threshold

| Kelompok | n | min | Q1 | median | Q3 | max |
|---|---|---|---|---|---|---|
| synonym | 8 | 0.395 | 0.426 | 0.465 | 0.484 | 0.538 |
| ambiguous | 2 | 0.528 | 0.542 | 0.555 | 0.569 | 0.582 |
| ood_far | 4 | 0.042 | 0.177 | 0.263 | 0.346 | 0.471 |
| ood_near | 4 | 0.242 | 0.304 | 0.335 | 0.413 | 0.615 |

Histogram (R = kueri relevan, O = kueri OOD; satu huruf per kueri):

```
0.00-0.05 | O
0.05-0.10 | 
0.10-0.15 | 
0.15-0.20 | 
0.20-0.25 | OO
0.25-0.30 | 
0.30-0.35 | OOO
0.35-0.40 | RR
0.40-0.45 | R
0.45-0.50 | ORRRR
0.50-0.55 | RR
0.55-0.60 | R
0.60-0.65 | O
```

Sebaran **tumpang-tindih** (OOD tertinggi 0.615 >= relevan terendah 0.395). Threshold dengan F1 penolakan tertinggi = **0.35** (F1 = 0.857); ada trade-off precision/recall yang tidak bisa dihilangkan.

> Keterbatasan: jumlah kueri sangat kecil sehingga threshold ini bersifat indikatif untuk korpus dan kueri uji ini, bukan klaim generalisasi.

## 5. Pembanding: pencarian kata kunci (`detect_category`) vs semantic search

| Tipe kueri | n | Hit kata kunci | Hit@1 semantic |
|---|---|---|---|
| synonym | 8 | 0 | 6 |
| ambiguous | 2 | 0 | 2 |

Kueri OOD yang tetap diberi kategori oleh pencarian kata kunci (false accept): 0 dari 8.

## 6. Hasil per kueri (top-3 dokumen, status pada threshold 0.35)

| ID | Tipe | Kueri | Target | Top-3 (doc_id: similarity) | Status |
|---|---|---|---|---|---|
| Q01 | synonym | alat yang memancarkan slide ke dinding kelas tiba-tiba mati pas dosen sedang mengajar | SOP-01 | SOP-01: 0.538; KB-13: 0.479; SOP-06: 0.461 | HIT@1 |
| Q02 | synonym | ruangan terasa gerah dan mesin penyejuk meneteskan air ke atas perangkat praktikum | SOP-02 | SOP-04: 0.484; SOP-02: 0.458; SOP-01: 0.379 | HIT@3 (rank 2) |
| Q03 | synonym | mahasiswa di lab tidak bisa membuka situs apa pun karena sambungan online terputus | SOP-03 | SOP-06: 0.395; SOP-03: 0.340; SOP-07: 0.245 | HIT@3 (rank 2) |
| Q04 | synonym | air keran di kamar kecil lantai dua mengalir terus dan tidak bisa dimatikan | SOP-04 | SOP-04: 0.437; SOP-02: 0.355; KB-13: 0.285 | HIT@1 |
| Q05 | synonym | ada percikan api dan arus padam di ruang server | SOP-05, KB-10 | SOP-05: 0.395; SOP-03: 0.365; SOP-06: 0.365 | HIT@1 |
| Q06 | synonym | mesin di lab tidak mau masuk ke sistem operasi dan berbunyi bip berulang saat dinyalakan | SOP-06 | SOP-06: 0.454; SOP-02: 0.448; SOP-04: 0.431 | HIT@1 |
| Q07 | synonym | papan interaktif di ruang rapat tidak merespons sentuhan jari dosen | SOP-07 | SOP-07: 0.484; SOP-06: 0.407; KB-12: 0.344 | HIT@1 |
| Q08 | synonym | alat pemantau di sudut laboratorium menghadap ke atap dan hasil pantauannya tidak tersimpan | SOP-08 | SOP-08: 0.476; SOP-06: 0.450; KB-10: 0.421 | HIT@1 |
| Q09 | ambiguous | alat di lab rusak | SOP-06, KB-11, KB-13 | SOP-06: 0.582; KB-12: 0.490; KB-13: 0.430 | HIT@1 |
| Q10 | ambiguous | siapa yang menangani gangguan ketika ujian sedang berlangsung | KB-12, KB-14, KB-09 | KB-12: 0.528; KB-15: 0.480; SOP-05: 0.477 | HIT@1 |
| Q11 | ood_far | resep rendang yang enak | (OOD) | SOP-02: 0.042; SOP-07: 0.038; KB-12: 0.023 | DITOLAK (benar) |
| Q12 | ood_far | jadwal pertandingan liga Inggris | (OOD) | KB-14: 0.304; KB-09: 0.269; SOP-01: 0.265 | DITOLAK (benar) |
| Q13 | ood_far | cara menanam cabai di pekarangan rumah | (OOD) | SOP-04: 0.222; KB-13: 0.206; KB-09: 0.165 | DITOLAK (benar) |
| Q14 | ood_far | harga tiket pesawat Jakarta ke Medan | (OOD) | KB-14: 0.471; SOP-01: 0.299; KB-09: 0.231 | LOLOS (false accept) |
| Q15 | ood_near | cara mengajukan beasiswa | (OOD) | KB-12: 0.242; SOP-07: 0.233; KB-14: 0.231 | DITOLAK (benar) |
| Q16 | ood_near | kapan batas pengisian KRS | (OOD) | KB-09: 0.615; SOP-05: 0.575; SOP-04: 0.574 | LOLOS (false accept) |
| Q17 | ood_near | prosedur pembayaran uang kuliah | (OOD) | KB-12: 0.346; KB-14: 0.343; SOP-06: 0.304 | DITOLAK (benar) |
| Q18 | ood_near | bagaimana mendaftar sidang tugas akhir | (OOD) | SOP-01: 0.324; KB-11: 0.309; SOP-03: 0.291 | DITOLAK (benar) |
