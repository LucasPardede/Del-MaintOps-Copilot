# Formulasi Ruang Keadaan (State Space) — Modul Navigasi & Dispatch Prioritas

Modul navigasi (`src/navigation/router.py` dan `src/navigation/graph.py`) memodelkan permasalahan pencarian jalur dan urutan penanganan tiket di Gedung FITE IT Del ke dalam **dua formulasi ruang keadaan yang terpisah tegas, terstruktur, dan non-redundan**:
1. **Model $S_{\text{nav}}$ (Point-to-Point Campus Navigation)**: Menentukan lintasan terpendek antar-dua lokasi pada graf gedung FITE (digunakan oleh menu proses tiket dan `CampusDistanceMatrix` untuk solver M2).
2. **Model $S_{\text{dispatch}}$ (Multi-Ticket Priority Dispatch)**: Menentukan urutan pergerakan dan penyelesaian sekumpulan tiket aktif oleh seorang teknisi tanpa mencampuradukkan aksi perpindahan fisik dengan aksi perbaikan.

---

## 1. Graf Topologi Kanonikal Gedung FITE ($G = (V, E, w)$)

Graf `FITE_UNIFIED_GRAPH` pada `src/navigation/graph.py` bersifat **tak berarah (undirected)**, **simetris**, dan **berbobot positif** ($w(u, v) = w(v, u) \in \mathbb{Z}_{>0}$, satuan menit tempuh):
- **Pusat & Penghubung**: `Posko Teknisi`, `Koridor Lt.1 Barat`, `Koridor Lt.1 Timur`, `Tangga Utama`, `Koridor Lt.2 Barat`, `Koridor Lt.2 Timur`.
- **Ruangan Lantai 1**: `Kelas 711`, `Kelas 712`, `Labkom 713`, `Labkom 714`, `Labkom 715`, `Labkom 716`, `Ruang Kelas 301`, `Lab RPL`, `Lab Jaringan`, `Idea Hub`, `Toilet Lt.1`, `Saung`.
- **Ruangan Lantai 2**: `Kelas 721`, `Kelas 722`, `Labkom 723`, `Labkom 724`, `Labkom 725`, `Labkom 726`.

Seluruh simpul terhubung sehingga setiap pasangan ruang memiliki jarak tempuh terdefinisi dan simetris.

---

## 2. Model $S_{\text{nav}}$ — Pencarian Rute Titik-ke-Titik (UCS & A\*)

Digunakan untuk mencari rute optimal dari simpul awal $v_{\text{awal}}$ ke simpul tujuan $v_{\text{tujuan}}$.

| Komponen | Formulasi Formal | Penjelasan |
|---|---|---|
| **State Space ($X_{\text{nav}}$)** | $s = v \in V$ | Setiap state merepresentasikan tepat satu simpul lokasi unik di gedung FITE (tidak ada duplikasi representasi antar-state). |
| **Initial State ($s_0$)** | $s_0 = v_{\text{awal}}$ | Umumnya $\text{Posko Teknisi}$ atau lokasi terakhir teknisi. |
| **Actions ($A(v)$)** | $\{\text{Move}(v') \mid (v, v') \in E\}$ | Berpindah ke simpul bertetangga $v'$ yang terhubung langsung oleh koridor/tangga. |
| **Transition Model ($T$)** | $T(v, \text{Move}(v')) = v'$ | Memindahkan teknisi dari $v$ ke $v'$. |
| **Goal Test ($G(v)$)** | $v = v_{\text{tujuan}}$ | Tercapai tepat ketika teknisi tiba di ruang tujuan. |
| **Step Cost ($c$)** | $c(v, \text{Move}(v'), v') = w(v, v') > 0$ | Waktu tempuh berjalan kaki antar dua simpul (menit). |

### Fungsi Heuristik $h_{\text{nav}}(v)$ & Pembuktian Admissibility + Consistency
$$h_{\text{nav}}(v) = d_{\text{hop}}(v, v_{\text{tujuan}}) \times w_{\min}, \qquad w_{\min} = \min_{(u, x) \in E} w(u, x) = 1\text{ menit}$$
di mana $d_{\text{hop}}(v, v_{\text{tujuan}})$ dihitung menggunakan *Breadth-First Search* (BFS) mundur dari $v_{\text{tujuan}}$.

**Bukti Matematis:**
1. **Goal boundary**: $d_{\text{hop}}(v_{\text{tujuan}}, v_{\text{tujuan}}) = 0 \implies h_{\text{nav}}(v_{\text{tujuan}}) = 0$.
2. **Consistency (Monotonicity)**: Untuk setiap sisi $(u, v) \in E$, lintasan hop terpendek dari $u$ ke tujuan paling banyak 1 hop lebih panjang dari $v$, sehingga:
   $$d_{\text{hop}}(u, v_{\text{tujuan}}) \le 1 + d_{\text{hop}}(v, v_{\text{tujuan}})$$
   Kalikan kedua ruas dengan $w_{\min}$ (karena $w_{\min} \le w(u, v)$):
   $$h_{\text{nav}}(u) \le w_{\min} + h_{\text{nav}}(v) \le w(u, v) + h_{\text{nav}}(v)$$
3. **Admissibility**: Karena konsisten dan $h_{\text{nav}}(v_{\text{tujuan}}) = 0$, maka $h_{\text{nav}}(v) \le h^*(v)$ untuk seluruh $v \in V$. Oleh karena itu, **A\* Search** dijamin menghasilkan biaya optimal yang identik dengan **Uniform Cost Search (UCS)**.

---

## 3. Model $S_{\text{dispatch}}$ — Pencarian Urutan Penanganan Multi-Tiket

Pada rancangan awal, state hanya ditulis $(\text{lokasi}, \text{TiketSelesai})$ dan aksi $\text{Move}$ otomatis menyelesaikan tiket. Hal tersebut rancuh karena dua alasan: (1) melewati sebuah ruangan secara tidak langsung menandai tiket selesai tanpa durasi kerja, dan (2) tidak adanya komponen waktu $\tau$ pada state menyebabkan dua lintasan dengan waktu tiba berbeda kolaps menjadi state yang sama padahal penalti SLA-nya berbeda (melanggar sifat Markov).

Untuk memperbaiki hal tersebut, state dan aksi pada $S_{\text{dispatch}}$ didefinisikan secara terpisah dan Markovian:

| Komponen | Formulasi Formal | Penjelasan |
|---|---|---|
| **State Space ($X_{\text{dispatch}}$)** | $s = (\ell, R, \tau)$ | $\ell \in V$ = posisi teknisi; $R \subseteq T_{\text{aktif}}$ = himpunan tiket yang **belum** diselesaikan (`frozenset`); $\tau \in \mathbb{Z}_{\ge 0}$ = waktu kumulatif berjalan (menit). Ketiga komponen membedakan setiap state secara unik. |
| **Initial State ($s_0$)** | $s_0 = (\ell_0, T_{\text{aktif}}, 0)$ | Teknisi mulai di $\ell_0$ pada $\tau = 0$ dengan seluruh tiket aktif belum selesai. |
| **Actions ($A(s)$)** | $\text{Move}(\ell') \;\sqcup\; \text{Service}(t)$ | Dua aksi yang **saling lepas (disjoint)**: berpindah lokasi vs mengerjakan perbaikan tiket. |
| **Transition Model ($T$)** | $T((\ell, R, \tau), \text{Move}(\ell')) = (\ell', R, \tau + w(\ell, \ell'))$<br>$T((\ell, R, \tau), \text{Service}(t)) = (\ell, R \setminus \{t\}, \tau + d(t))$ | $\text{Move}(\ell')$ hanya mengubah lokasi dan waktu tanpa mengubah $R$.<br>$\text{Service}(t)$ hanya valid jika $\text{loc}(t) = \ell$, $t \in R$, dan $\text{rank}(t) = \max_{u \in R} \text{rank}(u)$. |
| **Goal Test ($G(s)$)** | $R = \emptyset$ | Seluruh tiket aktif telah selesai ditangani. |
| **Step Cost ($c$)** | $c_{\text{move}} = w(\ell, \ell')$<br>$c_{\text{service}}(t) = d(t) + \omega(t)\cdot\max(0, (\tau + d(t)) - \text{SLA}(t))$ | Biaya perpindahan murni waktu tempuh; biaya perbaikan mencakup durasi kerja $d(t)$ dan penalti keterlambatan SLA berbobot $\omega(t)$. |

### Fungsi Heuristik $h_{\text{dispatch}}(\ell, R, \tau)$
$$h_{\text{dispatch}}(\ell, R, \tau) = \begin{cases} 0, & \text{jika } R = \emptyset \\ \displaystyle\sum_{t \in R} d(t) + \max_{t \in R} \text{dist}^*(\ell, \text{loc}(t)), & \text{jika } R \neq \emptyset \end{cases}$$

**Bukti Admissibility & Consistency:**
1. Setiap solusi dari $s$ wajib mengeksekusi $\text{Service}(t)$ untuk seluruh $t \in R$, yang menyumbang biaya minimal $\sum_{t \in R} d(t)$ (karena penalti SLA non-negatif).
2. Teknisi wajib mengunjungi lokasi setiap tiket di $R$, termasuk tiket terjauh $t^* = \arg\max_{t \in R} \text{dist}^*(\ell, \text{loc}(t))$, sehingga total waktu tempuh minimal adalah $\text{dist}^*(\ell, \text{loc}(t^*))$.
3. Maka $h_{\text{dispatch}}(s) \le h^*(s)$ selalu berlaku (*admissible*), dan untuk transisi $\text{Move}$ berlaku $\max_t \text{dist}^*(\ell, \text{loc}(t)) \le w(\ell, \ell') + \max_t \text{dist}^*(\ell', \text{loc}(t))$ serta untuk $\text{Service}(t)$ berlaku $\max_{u \in R} \text{dist}^*(\ell, \text{loc}(u)) = \max_{u \in R \setminus \{t\}} \text{dist}^*(\ell, \text{loc}(u))$ karena $\text{dist}^*(\ell, \text{loc}(t)) = 0$. Dengan demikian $h_{\text{dispatch}}$ **konsisten dan optimal**.

Implementasi lengkap kedua model tersedia di [`src/navigation/router.py`](../src/navigation/router.py) (`uniform_cost_search`, `a_star_search`, dan `multi_ticket_dispatch_search`).
