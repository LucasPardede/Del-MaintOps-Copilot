# Pemodelan Matematis Formal: Modul Pemecahan Batasan Keputusan Bisnis (CSP & GA)

**Del-MaintOps Copilot — Fakultas Informatika dan Teknik Elektro (FITE), Institut Teknologi Del**  
*Mata Kuliah: 10S3001 Kecerdasan Buatan (+P) | Tugas 2 (Milestone 2 - W04)*  
*Kelompok 1 (Grup 01): Lucas Pardede (12S24015), Ika Maria Manurung (12S24021), Geralda Natali Gultom (12S24051)*

---

## 1. Domain Masalah Bisnis & Regulasi Operasional

Dalam operasional fasilitas di Fakultas Informatika dan Teknik Elektro (FITE) IT Del, penugasan teknisi dan penjadwalan perbaikan tiket terikat empat regulasi ketat:
1. **Regulasi Ketenagakerjaan & K3 (SOP Teknis)**: Perbaikan fasilitas mewajibkan kompetensi spesifik. Khusus gangguan kelistrikan (*Mati Listrik / Korsleting Panel*), hanya teknisi bersertifikasi `ELECTRICAL` yang boleh ditugaskan (teknisi jaringan dilarang keras menangani panel listrik).
2. **Kepatuhan Service Level Agreement (SLA)**:
   - **Kritis**: Maksimal **1 Jam** ($60\text{ menit}$).
   - **Tinggi**: Maksimal **2 Jam** ($120\text{ menit}$).
   - **Sedang**: Maksimal **24 Jam** ($1440\text{ menit}$).
   - **Rendah**: Maksimal **72 Jam** ($4320\text{ menit}$).
3. **Keterbatasan Fisik & Navigasi**: Waktu tempuh antar ruangan gedung FITE dihitung secara eksak melalui `CampusDistanceMatrix` berbasis UCS/A* pada `FITE_UNIFIED_GRAPH`.
4. **Kapasitas Shift Kerja & Non-Overlapping**: Satu teknisi hanya menangani satu tiket dalam satu waktu (*non-preemptive*) dengan total beban kerja harian $\le \text{MaxWorkMinutes}_k$ ($480\text{ menit}$ standar).

---

## 2. Pemodelan Formal Constraint Satisfaction Problem (CSP)

Masalah dimodelkan sebagai tupel CSP:
$$\mathcal{P} = \langle X, D, C \rangle$$

### 2.1. Reduksi Ruang Variabel Keputusan ($X$)
Diberikan $N$ tiket $T = \{t_1, \dots, t_N\}$ dan himpunan teknisi $\mathcal{K}$. Karena pada setiap teknisi urutan eksekusi ditentukan secara unik oleh aturan hierarki prioritas absolut dan *FIFO tie-breaker* (`(-priority_rank, request_time, ticket_id)`), maka variabel keputusan cukup direpresentasikan sebagai alokasi teknisi:
$$X_i = \text{Tech}_i \in \mathcal{K}, \qquad i \in \{1, \dots, N\}$$
Reduksi ini memangkas ukuran domain dari $O(|\mathcal{K}| \cdot N)$ menjadi $O(|\mathcal{K}|)$, mencegah ledakan kombinatorial saat $N \ge 50$.

### 2.2. Domain Nilai ($D$) & Unary Filtering
$$D(X_i) = \{ k \in \mathcal{K} \mid \text{is\_compatible}(k, t_i) \land \text{duration}(t_i) \le \text{MaxWorkMinutes}_k \}$$
Pool teknisi standar FITE:
- `TECH-01` (Binsar): $\{\text{ELECTRICAL}, \text{HVAC}, \text{GENERAL}\}$
- `TECH-02` (Roy): $\{\text{NETWORK}, \text{COMPUTING}, \text{GENERAL}\}$
- `TECH-03` (Togu): $\{\text{AV}, \text{COMPUTING}, \text{GENERAL}\}$

### 2.3. Himpunan Batasan (Constraints $C$)

#### A. Batasan Wajib (Hard Constraints — $C_{\text{hard}}$)
1. **Kualifikasi Kompetensi**: $\forall i: \text{required\_skill}(t_i) \in \text{skills}(\text{Tech}_i)$, dan untuk `Mati Listrik` wajib $\text{ELECTRICAL} \in \text{skills}(\text{Tech}_i)$.
2. **Hierarki Prioritas Absolut & Tanpa Tabrakan (By Construction)**: Untuk setiap teknisi $k$, antrean $Q_k = \{t_i \mid \text{Tech}_i = k\}$ diurutkan berdasarkan $(- \text{rank}(t_i), \text{req}(t_i), \text{id}(t_i))$ dan dijadwalkan berurutan tanpa tumpang tindih.
3. **Kapasitas Shift Kerja Maksimal**:
   $$\forall k \in \mathcal{K}: \quad \sum_{t \in Q_k} \text{duration}(t) + \text{Travel}(Q_k) \le \text{MaxWorkMinutes}_k$$
4. **Kepatuhan Tenggat SLA**: $\forall i: \text{Finish}_i \le \text{Deadline}_i$.

#### B. Batasan Optimasi (Soft Constraints — $C_{\text{soft}}$)
1. **FIFO Tie-Breaker**: Tiket dengan urgensi sama diproses menurut waktu lapor lebih awal.
2. **Penalti Keterlambatan SLA & Travel**:
   $$\text{Cost}_{\text{total}} = \sum_{i=1}^{N} \left(2 \cdot \text{rank}(t_i) \cdot \max(0, \text{Finish}_i - \text{Deadline}_i) + 0.5 \cdot \text{travel}_i\right)$$

### 2.4. Strategi Inferensi CSP Cepat (`src/optimization/csp_solver.py`)
- **AC-3 Constraint Propagation**: Memeriksa konsistensi berpasangan (kapasitas shift gabungan antar tiket pada teknisi yang sama) dan mendeteksi *over-constrained* seketika ($D(X_i) = \emptyset$).
- **MRV + Urgency Priority + Degree Heuristic**: Memilih variabel dengan sisa domain terkecil, memprioritaskan tiket berurgensi tinggi agar slot SLA aman lebih dulu.
- **Workload/SLA-Aware LCV**: Mengurutkan kandidat teknisi berdasarkan proyeksi keterlambatan SLA terkecil, beban kerja aktual terendah, jarak tempuh terdekat, lalu konflik tetangga paling sedikit.
- **Trail-Based Forward Checking**: Mencatat perubahan domain pada *undo trail* ($O(k)$) tanpa `deepcopy` rekursif sehingga waktu eksekusi tetap sub-detik bahkan pada $N = 100$ tiket.

---

## 3. Pemodelan Formal Algoritma Genetika (GA)

Sebagai pembanding metaheuristik (*memetic elitist GA* di `src/optimization/ga_solver.py`):

### 3.1. Skema Kromosom & Dekoding
$$\mathbf{C} = \langle (k_1, w_1), (k_2, w_2), \dots, (k_N, w_N) \rangle$$
di mana $k_i \in \{0, \dots, |\mathcal{K}|-1\}$ adalah indeks teknisi dan $w_i \in \mathbb{R}$ adalah bobot urutan intra-urgensi. Pada tiap teknisi, tiket diurutkan menurut `(-priority_rank, -w_i, request_time)` sehingga prioritas absolut terjaga sementara evolusi mengoptimalkan keseimbangan beban dan rute.

### 3.2. Formulasi Penalti & Fungsi Kebugaran (Fitness Function)
$$\text{Penalty}_{\text{hard}} = 50\,000 \cdot N_{\text{illegal\_skill}} + 20\,000 \cdot N_{\text{shift\_overload}} + 50 \cdot \text{ExcessMinutes}$$
$$\text{Cost}(\mathbf{C}) = \text{Penalty}_{\text{SLA}} + 0.5 \cdot \text{Cost}_{\text{travel}} + 0.1 \cdot \text{Makespan} + 0.1 \cdot (\max W_k - \min W_k) + \text{Penalty}_{\text{hard}}$$
$$f(\mathbf{C}) = \frac{100\,000}{1.0 + \text{Cost}(\mathbf{C})}$$

### 3.3. Operator Evolusioner & Memetic Repair
1. **Seleksi Turnamen ($k=3$)** dan **Two-Point Crossover ($P_c = 0.85$)**.
2. **Mutasi Terarah ($P_m = 0.20$)**: Re-alokasi teknisi sah dan *priority jitter*.
3. **Elitisme ($E=3$)** yang menjamin $f(\mathbf{P}_{t+1}) \ge f(\mathbf{P}_t)$.
4. **Memetic Bottleneck & SLA Repair**: Secara periodik memindahkan tiket dari teknisi dengan beban tertinggi ke teknisi kompatibel berbeban lebih ringan untuk memastikan konvergensi pada skala kompleks ($N=25\text{–}100$).
