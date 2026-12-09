# Referensi Matematis Model Spasial Sebaran Debu

Dokumen ini menjelaskan dasar matematis, alur perhitungan, asumsi, dan keterbatasan model estimasi spasial yang digunakan oleh `automation_plot/main.py` untuk membangun peta kontur 2D (`dust_map_2d.svg`) dan permukaan 3D (`dust_map_3d.svg`) dari empat titik sensor debu.

---

## 1. Mengapa Tidak Memakai IDW Polos?

Interpolasi *Inverse Distance Weighting* (IDW) standar menghitung nilai di titik sembarang sebagai rata-rata terbobot dari nilai sensor yang ada. Karena sifat rata-rata terbobot, nilai hasil IDW polos **selalu berada di antara nilai sensor terendah dan sensor tertinggi**:

$$\min_i(C_i) \le C_{\text{IDW}}(P) \le \max_i(C_i)$$

Pada kasus pemantauan debu sandblasting, sumber debu berada di antara atau di dekat empat titik sensor, bukan tepat di lokasi salah satu sensor. Jika IDW polos dipakai langsung, area di sekitar titik sumber justru terlihat lebih rendah atau sejajar dengan sensor, padahal secara fisik konsentrasi debu memuncak mendekati sumber dan meluruh seiring bertambahnya jarak.

Untuk mengatasi keterbatasan ini, `main.py` menggabungkan **hukum peluruhan sumber titik** (*power-law point-source decay*) dengan **interpolasi IDW pada faktor sumber yang telah dinormalisasi** (*source-normalized IDW*).

---

## 2. Formulasi Matematis di `main.py`

### 2.1 Nilai Wakil Tiap Sensor

Misalkan terdapat $N$ sensor aktif (maksimal 4 unit: Unit 01 sampai Unit 04; minimal 2 unit bila ada unit yang dikecualikan lewat `--exclude-units`) pada koordinat $P_i = (x_i, y_i)$ dalam meter, dan titik sumber debu pada $P_s = (x_s, y_s)$.

Dari deret waktu pembacaan yang beririsan di seluruh unit, setiap sensor direpresentasikan oleh nilai **median** (bawaan, dapat juga dipilih `mean` atau `max` melalui `--statistic`):

$$C_i = \operatorname{median}\bigl(\{c_i(t)\}_{t \in T_{\text{irisan}}}\bigr)$$

Median dipilih sebagai nilai bawaan (fungsi `aggregate_samples`) agar nilai wakil tiap titik tahan terhadap lonjakan singkat (*outlier*) selama periode perekaman. Untuk analisis dinamika waktu, data juga dapat dipecah menjadi segmen per $N$ menit (`--window-minutes 1/5/10`) dengan skala warna legend dan batas sumbu Z yang dikunci seragam memakai nilai puncak tertinggi lintas seluruh segmen dalam folder yang sama.

### 2.2 Jarak Efektif ke Sumber (Regularisasi Radius Inti)

Untuk sembarang titik $P = (x, y)$ di dalam area kerja, jarak efektif terhadap titik sumber $P_s = (x_s, y_s)$ didefinisikan sebagai (fungsi `DecayModel._radius`):

$$r_{\text{eff}}(P) = \sqrt{d_x^2 + d_y^2 + r_{\text{core}}^2}$$

dengan $d_x = x - x_s,\ d_y = y - y_s$ untuk sumber titik (atau jarak ke tepi terdekat persegi sumber berukuran $W \times H$ untuk mode sumber area, bernilai $0$ di dalam area sumber), dan $r_{\text{core}} > 0$ adalah radius inti (*core radius* / *softening radius*, bawaan `1.0 m`). Penambahan $r_{\text{core}}^2$ di dalam akar mencegah singularitas ($1/0 \to \infty$) tepat di sumber, sehingga puncak konsentrasi tetap berhingga dan halus di sekitar zona sumber.

### 2.3 Normalisasi Kekuatan Sumber dan Interpolasi IDW

Model peluruhan dasar terhadap jarak dari sumber titik adalah:

$$C(P) \propto \frac{1}{r_{\text{eff}}(P)^k}$$

Langkah perhitungan di `DecayModel.evaluate` adalah sebagai berikut:

1. **Normalisasi tiap sensor ke kekuatan sumber efektif ($s_i$):**
   $$s_i = C_i \cdot r_{\text{eff}}(P_i)^k$$
   Secara fisik, $s_i$ merepresentasikan kekuatan sumber yang "dilihat" dari arah sensor ke-$i$. Apabila angin dominan membawa debu ke arah sensor tertentu, sensor tersebut memiliki $C_i$ lebih besar dan otomatis menghasilkan $s_i$ lebih besar.

2. **Interpolasi spasial $s_i$ dengan IDW (Shepard, 1968):**
   $$w_i(P) = \frac{1}{\max\bigl(\|P - P_i\|_2,\; \varepsilon\bigr)^p}, \qquad p = 2.0,\quad \varepsilon = 10^{-9}$$
   $$s(P) = \frac{\sum_{i=1}^{N} w_i(P)\, s_i}{\sum_{i=1}^{N} w_i(P)}$$

3. **Rekonstruksi konsentrasi debu di titik $P$:**
   $$C(P) = \frac{s(P)}{r_{\text{eff}}(P)^k}$$

### 2.4 Sifat Penting Model

- **Interpolasi eksak di posisi sensor:** saat $P \to P_i$, bobot $w_i(P)$ mendominasi sehingga $s(P_i) = s_i$ dan $C(P_i) = \frac{C_i \cdot r_{\text{eff}}(P_i)^k}{r_{\text{eff}}(P_i)^k} = C_i$. Peta selalu cocok tepat dengan median hasil ukur di titik sensor.
- **Memuncak di dekat sumber:** saat $P \to P_s$, $r_{\text{eff}}(P)$ mengecil menuju $r_{\text{core}}$, sehingga $C(P)$ naik di atas nilai sensor di sekitarnya.
- **Menangkap asimetri arah sebaran:** jika dua sensor berada pada jarak sama dari sumber tetapi satu sensor membaca jauh lebih tinggi (misalnya searah angin), nilai $s_i$ yang berbeda membentuk pola sebaran tidak simetris ke arah sensor tersebut.

---

## 3. Penentuan Eksponen Peluruhan ($k$)

Eksponen $k$ mengatur seberapa cepat konsentrasi debu menurun menjauh dari sumber:

- **$k \approx 1.0$**: mendekati solusi stasioner difusi 3D Hukum Fick di udara tenang ($C(r) = \frac{Q}{4\pi D r}$).
- **$k \approx 1.4$ sampai $2.0$**: mendekati laju peluruhan sepanjang sumbu sebaran pada model Gaussian Plume ketika terdapat aliran angin dominan ($C(x) \propto \frac{1}{\sigma_y(x)\sigma_z(x)}$).

Di fungsi `estimate_decay_exponent`, program menentukan $k$ secara otomatis melalui **regresi linear log-log**:

$$\ln C_i = a - k \ln r_i, \qquad r_i = \|P_i - P_s\|_2$$

Regresi dari data hanya dipakai apabila seluruh syarat berikut terpenuhi:
1. Minimal terdapat **3 sensor berstatus `ok`** (tidak jenuh/`saturated`, tidak mati/`no signal`, $C_i > 0$, dan $r_i > 0$).
2. Rasio jarak terjauh dibanding terdekat ke sumber memenuhi $\frac{\max(r_i)}{\min(r_i)} \ge 1.5$.
3. Koefisien determinasi memenuhi $R^2 \ge 0.6$ dan gradien regresi bernilai negatif (konsentrasi benar-benar menurun seiring bertambahnya jarak).

Jika memenuhi syarat, nilai $k$ dibatasi pada rentang $[0.5,\; 3.0]$. Jika tidak memenuhi syarat (misalnya keempat sensor ditaruh pada jarak yang hampir sama dari sumber), program memakai nilai standar **`k = 1.0`** dan menampilkan analisis sensitivitas puncak sumber untuk $k \in \{1.0,\; 1.5,\; 2.0\}$. Pengguna juga dapat menetapkan nilai $k$ secara manual melalui opsi `--decay-exponent`.

---

## 4. Deteksi Status Sensor

Sebelum model dibangun, fungsi `classify_units` memeriksa deret waktu masing-masing sensor:

- **`no signal`**: nilai maksimum sepanjang pengukuran tepat `0.0` (indikasi sensor mati, kabel lepas, atau tidak terbaca).
- **`saturated`**: nilai maksimum $\ge 450.0\ \mu\text{g/m}^3$ (mendekati batas atas Sharp GP2Y1010AU0F di kisaran $500\ \mu\text{g/m}^3$) dan minimal $5\%$ sampel tertahan pada $\ge 99.5\%$ dari nilai maksimum tersebut.
- **`ok`**: pembacaan berada dalam rentang kerja normal.

Sensor berstatus `saturated` atau `no signal` tidak diikutsertakan dalam regresi penentuan $k$ agar tidak membiaskan laju peluruhan.

---

## 5. Batasan dan Ruang Lingkup Penggunaan

Agar hasil peta dibaca secara tepat di laporan teknis maupun operasional:

1. **Model semi-empiris indikatif, bukan simulasi CFD:** model ini tidak memasukkan data kecepatan/arah angin dari anemometer, tinggi pelepasan sumber, geometri dinding/penghalang, maupun kecepatan pengendapan gravitasi partikel kasar sandblasting.
2. **Sensitivitas nilai di titik sumber:** estimasi tepat di titik sumber (`Dust source ≈ ... (est.)`) merupakan ekstrapolasi yang bergantung langsung pada pilihan $r_{\text{core}}$ dan $k$, bukan hasil pengukuran langsung.
3. **Keterbatasan 4 titik ukur:** dengan empat sensor, peta ditujukan untuk menggambarkan pola sebaran relatif, arah dominan debu, dan gradien konsentrasi antar zona, bukan sebagai dasar tunggal pengujian kepatuhan Nilai Ambang Batas (NAB) K3 resmi.
4. **Penempatan sensor yang disarankan:** untuk memungkinkan estimasi $k$ dari data, tempatkan keempat sensor pada jarak yang bervariasi dari sumber (misalnya 2 m, 4 m, 6 m, dan 8 m) di luar zona saturasi sensor.

---

## 6. Daftar Pustaka

1. **Fick, A. (1855).** Ueber Diffusion. *Annalen der Physik und Chemie*, Vol. 94 (Seri lengkap Vol. 170), No. 1, hlm. 59-86.
   *(Dasar persamaan difusi yang menghasilkan solusi stasioner $C \propto 1/r$ untuk sumber titik di medium tenang.)*
2. **Pasquill, F. (1961).** The estimation of the dispersion of windborne material. *The Meteorological Magazine*, Vol. 90, No. 1063, hlm. 33-49.
   *(Dasar klasifikasi stabilitas atmosfer dan dispersi polutan terbawa angin.)*
3. **Gifford, F. A., Jr. (1961).** Use of routine meteorological observations for estimating atmospheric dispersion. *Nuclear Safety*, Vol. 2, No. 4, hlm. 47-51.
   *(Formulasi parameter dispersi $\sigma_y$ dan $\sigma_z$ pada model Gaussian Plume.)*
4. **Shepard, D. (1968).** A two-dimensional interpolation function for irregularly-spaced data. *Proceedings of the 1968 23rd ACM National Conference*, hlm. 517-524.
   *(Formulasi asli metode interpolasi Inverse Distance Weighting / IDW.)*
5. **Hengl, T., Heuvelink, G. B. M., & Rossiter, D. G. (2007).** About regression-kriging: From equations to case studies. *Computers & Geosciences*, Vol. 33, No. 10, hlm. 1301-1315. DOI: `10.1016/j.cageo.2007.05.001`.
   *(Landasan metodologi geostatistik pemisahan tren deterministik sebelum interpolasi spasial.)*
6. **Lu, G. Y., & Wong, D. W. (2008).** An adaptive inverse-distance weighting spatial interpolation technique. *Computers & Geosciences*, Vol. 34, No. 9, hlm. 1044-1055.
   *(Evaluasi dan pengembangan interpolasi IDW pada data lingkungan/spasial.)*
7. **Seinfeld, J. H., & Pandis, S. N. (2016).** *Atmospheric Chemistry and Physics: From Air Pollution to Climate Change* (3rd ed.). John Wiley & Sons. ISBN: 978-1118947401.
   *(Referensi baku dispersi atmosfer, difusi turbulen, dan model Gaussian Plume.)*
