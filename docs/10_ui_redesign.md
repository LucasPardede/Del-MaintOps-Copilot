# Perombakan UI/UX, Alur Percakapan, dan Fitur — Del-MaintOps Copilot

Dokumen ini merangkum arsitektur baru lapisan presentasi (`app.py`, `src/ui/*`) setelah perombakan antarmuka menjadi produk asisten percakapan modern yang tetap mempertahankan 100% logika inti agen ReAct, RAG ChromaDB, 6 tool FastMCP, guard OOD, sitasi terverifikasi, dan konfirmasi HITL.

---

## 1. Keputusan Desain Utama

| Aspek | Kondisi Sebelumnya | Desain Setelah Perombakan |
|---|---|---|
| Tata letak utama | 2 kolom permanen (chat kiri + 3 tab kanan kosong di awal) | Satu kolom chat terpusat (`max-width: 820px`), `gr.Sidebar` *Inspektur* di kanan dalam kondisi tertutup secara default |
| Empty state | Teks sambutan kecil tanpa arahan | Hero + 4 kartu *intent* (*Lapor kerusakan*, *Cek status tiket*, *Tanya SOP & K3*, *Rute & jadwal teknisi*) + laci *Contoh skenario ▾* & tombol *Lapor cepat* |
| Header & kontrol sistem | Subjudul teknis panjang + tombol admin terlihat publik | Header tipis `56px` berisi brand, badge `LIVE`/`MOCK`, chip status 1 baris, pemilih peran (`Pelapor` / `Teknisi` / `Admin`), tombol `Tiket`, `Ekspor`, `Baru`, `⚙`, `🔍 Inspektur`, dan `☾`. Tombol admin digating oleh `--admin` / `MAINTOPS_ADMIN=1` |
| Masukan pengguna | 3 tombol bertumpuk + stage bar permanen | Input dock menyatu (`submit_btn=True`, `stop_btn=True`, toggle CSS `body.del-generating`), Enter kirim / Shift+Enter baris baru, counter karakter muncul di `>= 1800/2000` |
| Transparansi proses | Hanya di tab kanan dengan istilah Thought/Action/Observation | Akordeon proses di dalam chat memakai `metadata` (`id`/`parent_id`) dalam bahasa awam tanpa jargon, sementara jejak ReAct & JSON mentah tetap utuh di *Inspektur > Proses* |
| Hasil alat MCP | Narasi teks polos | Kartu HTML murni ter-escape di `src/ui/cards.py` (tiket + stepper 5 status, rute A*, teknisi & stok, jadwal CSP/GA, galat ramah, pita sitasi terverifikasi) dengan `sanitize_html=True` |
| Konfirmasi HITL | Panel terpisah di luar chat + checkbox global | Kartu konfirmasi inline di chat dengan opsi **Setujui & jalankan**, **Tolak**, dan **Ubah detail**; toggle global dipindah ke popover pengaturan `⚙` (default aktif) |
| Kontrol pengguna & memori | Riwayat datar tanpa pengingat konteks | Chip konteks aktif + resolusi rujukan (`"tiket itu"`, `"tadi"`), pemangkasan history > 8 giliran ke ringkasan 1 baris, saran langkah lanjut deterministik (`suggest_followups`), `like` (`logs/feedback.jsonl`), `retry`, `undo`, `Ekspor` `.md`, dan drawer daftar tiket read-only |

---

## 2. Diagram Alur Percakapan & Slot-Filling

```mermaid
flowchart TD
    U["Input Pengguna (Chat / Kartu Intent / Lapor Cepat / Chip Follow-up)"] --> R["resolve_contextual_references() + trim_history(8 giliran)"]
    R --> G["Agent Guard OOD & Loop ReAct (agent.astream)"]
    G -->|OOD ditolak| OOD["Penolakan sopan + Chip Pengalihan"]
    G -->|Slot lapor kurang| SF["Tanya slot kurang + [[TANYA:...]] dibuang UI -> Chip Lokasi/Fasilitas/Dampak"]
    G -->|Panggil alat baca| P["Akordeon Proses dalam chat (bahasa awam) + Tab Inspektur"]
    G -->|Panggil alat tulis| HITL{"Konfirmasi HITL Inline"}
    HITL -->|Setujui| EXEC["Eksekusi create/update_maintenance_ticket"]
    HITL -->|Tolak / Stop| DECL["USER_DECLINED — DB tidak berubah"]
    HITL -->|Ubah detail| EDIT["Tolak aman + isi draft 'Ubah laporan: ...' di input"]
    EXEC --> ANS["Streaming Token + Kartu Hasil (cards.py) + Pita Sitasi + Follow-up Chips"]
    P --> ANS
```

---

## 3. Kontrak Output Handler (`src/ui/handlers.py`)

Semua handler utama (`handle_chat_submit`, `handle_retry`, `handle_undo`, `handle_clear_conversation`) memakai kontrak **tuple 8 elemen** melalui helper `_pack(...)`:

```python
(
    chatbot_msgs,     # gr.Chatbot messages (termasuk metadata akordeon proses & options follow-up/HITL)
    user_input_value, # nilai kotak ketik
    status_html,      # baris chip konteks aktif di atas input (kosong bila tidak ada konteks)
    trace_html,       # HTML Inspektur > Proses (ReAct mentah)
    sources_html,     # HTML Inspektur > Sumber (kartu SOP + cuplikan chunk)
    tools_html,       # HTML Inspektur > Sistem (kesehatan subsistem + 7 alat)
    header_html,      # status ringkas di topbar
    session_state,    # gr.State (session_id, history, turn_traces, last_context, pending_confirm, turn_msg_start, feedback)
)
```

---

## 4. Daftar Fitur Lengkap & Batasan

- **Keamanan HTML/XSS**: Seluruh nilai dinamis di `cards.py`, `renderers.py`, dan `handlers.py` di-escape dengan `html.escape(..., quote=True)`. Semua kartu hasil memakai class CSS di `src/ui/theme.py` (hanya `width` berbasis class `del-w-0`..`del-w-100`) agar lulus `sanitize_html=True` Gradio.
- **Batasan Mode Peran (`Pelapor` / `Teknisi` / `Admin`)**: Pemilih peran di header **hanya mengubah gaya chip saran langkah lanjut** untuk mempercepat alur kerja demo dan **bukan mekanisme otorisasi/hak akses sebenarnya**. Gating tombol pemeliharaan indeks/reset DB dikendalikan di level peluncuran server lewat `--admin` atau `MAINTOPS_ADMIN=1`.
- **Ketentuan Inti M1–M4**: Satu-satunya perubahan di `src/agent_core.py` adalah penambahan aturan **5 (Slot-filling)** dan **6 (Gaya jawaban)** di `SYSTEM_PROMPT`. `src/mcp_server.py`, `src/knowledge/*`, `src/optimization/*`, dan `scripts/*` tidak diubah.
