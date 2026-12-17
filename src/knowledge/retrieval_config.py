"""
Del-MaintOps Copilot - Konfigurasi Pipeline Retrieval & Vector Store
--------------------------------------------------------------------
Modul konstanta terpusat untuk pipeline embedding, chunking, dan
pencarian semantik berbasis ChromaDB. Semua parameter default
didefinisikan di sini agar mudah dikalibrasi tanpa mengubah logika
bisnis di modul lain.

Pemilik: Lucas Pardede (12S24015)
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Penyimpanan ChromaDB
# ---------------------------------------------------------------------------
PERSIST_DIR: str = "chroma_db"
"""Direktori penyimpanan persisten ChromaDB (relatif terhadap root repo)."""

COLLECTION_NAME: str = "sop_fite"
"""Nama collection ChromaDB untuk seluruh chunk SOP/kebijakan FITE."""

# ---------------------------------------------------------------------------
# Model Embedding
# ---------------------------------------------------------------------------
EMBEDDING_MODEL_NAME: str = (
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
"""Nama model Sentence-Transformers yang digunakan untuk dense embedding."""

QUERY_PREFIX: str = ""
"""Prefix yang ditambahkan ke kueri sebelum encoding (kosong untuk model
paraphrase-multilingual; diisi 'query: ' jika memakai model E5)."""

PASSAGE_PREFIX: str = ""
"""Prefix yang ditambahkan ke dokumen/passage sebelum encoding."""

# ---------------------------------------------------------------------------
# Parameter Chunking (default untuk chunker Ika)
# ---------------------------------------------------------------------------
DEFAULT_CHUNK_SIZE_WORDS: int = 120
"""Jumlah kata per chunk (word-aware chunking)."""

DEFAULT_OVERLAP_WORDS: int = 20
"""Jumlah kata overlap antar chunk berurutan."""

# ---------------------------------------------------------------------------
# Parameter Pencarian
# ---------------------------------------------------------------------------
DEFAULT_TOP_K: int = 3
"""Jumlah hasil teratas yang dikembalikan oleh search()."""

OOD_SIMILARITY_THRESHOLD: float = 0.35
"""Ambang batas similarity minimum. Kueri dengan top_similarity di bawah
nilai ini dianggap out-of-domain (OOD) dan ditolak.
Diterapkan bersama guard intent deterministik untuk intent non-fasilitas."""

# Domain non-fasilitas yang kerap mendapat similarity tinggi karena konteks kampus
# atau polisemi kata "tiket". Pola dibatasi ke intent spesifik agar kata umum seperti
# "jadwal", "tiket", "nilai", atau "ruang" sendiri tidak memblokir kueri fasilitas.
_OOD_INTENT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:krs|khs|ipk|beasiswa|ukt)\b", re.IGNORECASE), "urusan akademik/administrasi mahasiswa"),
    (re.compile(r"\b(?:nilai akademik|nilai mata kuliah|transkrip nilai|jadwal kuliah|jadwal perkuliahan|batas pengisian krs|pengisian krs|daftar sidang|sidang tugas akhir|registrasi semester)\b", re.IGNORECASE), "urusan akademik/administrasi mahasiswa"),
    (re.compile(r"\b(?:tiket\s+(?:pesawat|penerbangan|kereta|bus)|harga\s+tiket\s+(?:pesawat|kereta|bus)|pesawat\s+ke|penerbangan\s+ke|tiket\s+perjalanan|travel\s+(?:antar kota|antarkota)|perjalanan\s+wisata|hotel|bandara|liburan)\b", re.IGNORECASE), "perjalanan atau transportasi umum"),
    (re.compile(r"\b(?:cuaca|prakiraan hujan|ramalan cuaca|suhu hari ini)\b", re.IGNORECASE), "informasi cuaca"),
    (re.compile(r"\b(?:resep|kuliner|masakan|memasak|bahan makanan|restoran|makanan|rendang)\b", re.IGNORECASE), "kuliner"),
    (re.compile(r"\b(?:jadwal pertandingan|liga inggris|skor pertandingan|hasil pertandingan)\b", re.IGNORECASE), "olahraga"),
)


def ood_intent_reason(query: str) -> str | None:
    """Return a deterministic reason when query intent is clearly outside FITE ops."""
    normalized = " ".join((query or "").split())
    for pattern, reason in _OOD_INTENT_PATTERNS:
        if pattern.search(normalized):
            return reason
    return None

