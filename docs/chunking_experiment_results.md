# Hasil Eksperimen Chunking (Milestone 3)

> Dihasilkan otomatis oleh `scripts/chunking_experiment.py`. Jangan disunting manual.

- Waktu eksekusi: 2026-12-11T10:34:28 (durasi 289.1 detik)
- Model embedding: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`; batas token model: 128
- Kueri evaluasi: 10 kueri relevan (synonym + ambiguous) dari `data/benchmark_queries.json`
- Konfigurasi bawaan saat ini: size=120, overlap=20, prepend_title=True
- Tiap konfigurasi memakai indeks sementara; `chroma_db/` utama tidak disentuh.

## Tabel hasil

| Size | Overlap | Judul | #Chunk | Rata-rata kata | Chunk > batas token | Hit@1 | Hit@3 | MRR | Cosine target |
|---|---|---|---|---|---|---|---|---|---|
| 60 | 0 | ya | 87 | 52.7 | 0% | 0.800 | 1.000 | 0.900 | 0.473 |
| 60 | 0 | tidak | 87 | 46.2 | 0% | 0.700 | 0.900 | 0.820 | 0.484 |
| 60 | 10 | ya | 94 | 56.1 | 0% | 0.700 | 1.000 | 0.850 | 0.504 |
| 60 | 10 | tidak | 94 | 49.6 | 0% | 0.500 | 1.000 | 0.750 | 0.507 |
| **60** | 15 | ya | 100 | 56.1 | 0% | 0.800 | 1.000 | 0.900 | 0.495 |
| 60 | 15 | tidak | 100 | 49.6 | 0% | 0.700 | 0.900 | 0.825 | 0.492 |
| 60 | 20 | ya | 103 | 56.9 | 0% | 0.700 | 0.900 | 0.825 | 0.483 |
| 60 | 20 | tidak | 103 | 50.4 | 0% | 0.700 | 0.900 | 0.820 | 0.484 |
| 60 | 30 | ya | 119 | 57.7 | 0% | 0.600 | 0.900 | 0.775 | 0.485 |
| 60 | 30 | tidak | 119 | 51.3 | 0% | 0.700 | 0.900 | 0.814 | 0.487 |
| 80 | 0 | ya | 68 | 65.5 | 21% | 0.700 | 1.000 | 0.850 | 0.466 |
| 80 | 0 | tidak | 68 | 59.1 | 6% | 0.700 | 0.900 | 0.808 | 0.468 |
| 80 | 10 | ya | 73 | 68.3 | 34% | 0.800 | 1.000 | 0.900 | 0.482 |
| 80 | 10 | tidak | 73 | 61.9 | 7% | 0.700 | 1.000 | 0.833 | 0.491 |
| 80 | 15 | ya | 76 | 68.4 | 38% | 0.700 | 1.000 | 0.833 | 0.478 |
| 80 | 15 | tidak | 76 | 62.0 | 7% | 0.600 | 0.900 | 0.770 | 0.478 |
| 80 | 20 | ya | 80 | 67.8 | 39% | 0.700 | 1.000 | 0.833 | 0.469 |
| 80 | 20 | tidak | 80 | 61.4 | 9% | 0.600 | 0.900 | 0.770 | 0.468 |
| 80 | 30 | ya | 85 | 70.9 | 45% | 0.500 | 1.000 | 0.750 | 0.476 |
| 80 | 30 | tidak | 85 | 64.4 | 9% | 0.400 | 0.900 | 0.653 | 0.468 |
| 100 | 0 | ya | 52 | 83.8 | 67% | 0.700 | 0.900 | 0.792 | 0.462 |
| 100 | 0 | tidak | 52 | 77.3 | 63% | 0.700 | 0.800 | 0.782 | 0.475 |
| 100 | 10 | ya | 60 | 80.1 | 63% | 0.700 | 1.000 | 0.833 | 0.472 |
| 100 | 10 | tidak | 60 | 73.6 | 47% | 0.700 | 0.900 | 0.825 | 0.481 |
| 100 | 15 | ya | 61 | 80.7 | 64% | 0.700 | 1.000 | 0.833 | 0.474 |
| 100 | 15 | tidak | 61 | 74.2 | 48% | 0.500 | 0.800 | 0.700 | 0.479 |
| 100 | 20 | ya | 61 | 82.6 | 70% | 0.600 | 1.000 | 0.767 | 0.474 |
| 100 | 20 | tidak | 61 | 76.1 | 52% | 0.600 | 0.900 | 0.758 | 0.479 |
| 100 | 30 | ya | 63 | 86.1 | 79% | 0.800 | 1.000 | 0.883 | 0.477 |
| 100 | 30 | tidak | 63 | 79.7 | 59% | 0.600 | 0.900 | 0.737 | 0.480 |
| 150 | 0 | ya | 30 | 140.5 | 100% | 0.700 | 0.900 | 0.810 | 0.454 |
| 150 | 0 | tidak | 30 | 134.0 | 100% | 0.700 | 0.900 | 0.798 | 0.460 |
| 150 | 10 | ya | 33 | 132.9 | 94% | 0.700 | 0.900 | 0.809 | 0.462 |
| 150 | 10 | tidak | 33 | 126.5 | 91% | 0.700 | 0.900 | 0.794 | 0.469 |
| 150 | 15 | ya | 34 | 131.3 | 91% | 0.600 | 0.900 | 0.759 | 0.452 |
| 150 | 15 | tidak | 34 | 124.9 | 88% | 0.600 | 0.900 | 0.744 | 0.460 |
| 150 | 20 | ya | 36 | 126.9 | 86% | 0.600 | 0.900 | 0.758 | 0.454 |
| 150 | 20 | tidak | 36 | 120.4 | 83% | 0.600 | 0.800 | 0.718 | 0.456 |
| 150 | 30 | ya | 38 | 125.8 | 84% | 0.600 | 0.900 | 0.742 | 0.451 |
| 150 | 30 | tidak | 38 | 119.3 | 79% | 0.500 | 0.700 | 0.643 | 0.452 |
| 200 | 0 | ya | 30 | 140.5 | 87% | 0.600 | 0.900 | 0.761 | 0.446 |
| 200 | 0 | tidak | 30 | 134.0 | 77% | 0.500 | 0.900 | 0.698 | 0.446 |
| 200 | 10 | ya | 30 | 145.0 | 93% | 0.500 | 0.900 | 0.710 | 0.446 |
| 200 | 10 | tidak | 30 | 138.6 | 87% | 0.500 | 0.900 | 0.698 | 0.448 |
| 200 | 15 | ya | 30 | 146.3 | 97% | 0.600 | 0.900 | 0.760 | 0.446 |
| 200 | 15 | tidak | 30 | 139.8 | 87% | 0.600 | 0.900 | 0.748 | 0.446 |
| 200 | 20 | ya | 30 | 147.2 | 97% | 0.600 | 0.900 | 0.760 | 0.446 |
| 200 | 20 | tidak | 30 | 140.7 | 87% | 0.700 | 0.900 | 0.798 | 0.446 |
| 200 | 30 | ya | 30 | 151.9 | 100% | 0.500 | 0.900 | 0.693 | 0.459 |
| 200 | 30 | tidak | 30 | 145.4 | 97% | 0.400 | 0.900 | 0.611 | 0.458 |
| 120 | 20 | ya | 46 | 102.3 | 87% | 0.800 | 1.000 | 0.900 | 0.469 |
| 120 | 20 | tidak | 46 | 95.8 | 74% | 0.500 | 0.900 | 0.708 | 0.466 |

Baris tebal = konfigurasi terbaik menurut urutan: MRR, Hit@1, cosine target, lalu proporsi chunk terpotong terkecil.

## Kesimpulan (dihitung dari tabel di atas)

- Konfigurasi terbaik: **size=60, overlap=15, prepend_title=True** (MRR=0.900, Hit@1=0.800, cosine target=0.495, 100 chunk).
- Rata-rata MRR dengan judul: 0.807; rata-rata cosine target: 0.468.
- Rata-rata MRR tanpa judul: 0.755; rata-rata cosine target: 0.470.
- Rata-rata MRR per ukuran chunk: 60 kata = 0.828, 80 kata = 0.800, 100 kata = 0.791, 120 kata = 0.804, 150 kata = 0.758, 200 kata = 0.724.
- Chunk yang melebihi batas 128 token terpotong diam-diam saat di-embed (bagian akhir tidak ikut terwakili). Proporsi terbesar: 100% (size=150, overlap=0).

## Trade-off

- Chunk kecil: representasi fokus dan muat di batas token model, tetapi jumlah chunk membengkak dan konteks prosedur lebih mudah terpecah.
- Chunk besar: konteks utuh, tetapi bagian yang melewati batas token tidak terwakili dalam vektor dan topik bercampur.
- Overlap besar: menjaga kontinuitas antar-chunk, tetapi menambah duplikasi dan jumlah chunk; overlap 0 berisiko memutus konteks di batas chunk.

## Keterbatasan

- Hanya 10 kueri relevan; selisih satu kueri mengubah Hit@1 sebesar 10 poin persen. Perbedaan kecil antar konfigurasi tidak boleh dianggap signifikan secara statistik dan tidak boleh diklaim sebagai generalisasi.
- Korpus hanya 15 dokumen berukuran seragam (sekitar 250-320 kata per dokumen).
