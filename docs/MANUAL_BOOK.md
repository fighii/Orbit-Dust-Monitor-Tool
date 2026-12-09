# Buku Panduan Pengguna (Manual Book)
## Orbit Dust Monitor Tool 1.0

Panduan ini disusun untuk membantu pengguna awam hingga operator lapangan mengoperasikan **Orbit Dust Monitor Tool 1.0** secara lengkap: mulai dari kalibrasi & unggah firmware ke 4 unit sensor Arduino, impor data dari kartu SD, penggabungan sesi CSV ke Excel, pengaturan posisi sensor pada grid interaktif, hingga pembuatan peta sebaran debu 2D/3D dan grafik waktu 3D.

---

## Daftar Isi
1. [Gambaran Umum & Alur Kerja](#1-gambaran-umum--alur-kerja)
2. [Persiapan & Cara Menjalankan Aplikasi](#2-persiapan--cara-menjalankan-aplikasi)
3. [Layar Pembuka (Splash Banner) & Tampilan Utama](#3-layar-pembuka-splash-banner--tampilan-utama)
4. [Tab 1: Arduino (Kalibrasi, Upload & Monitor Langsung)](#4-tab-1-arduino-kalibrasi-upload--monitor-langsung)
5. [Tab 2: Impor Kartu SD](#5-tab-2-impor-kartu-sd)
6. [Tab 3: Peta & Grafik (Analisis & Visualisasi)](#6-tab-3-peta--grafik-analisis--visualisasi)
   - [6.1 Memilih Sesi CSV Beririsan & Membuat Excel](#61-memilih-sesi-csv-beririsan--membuat-excel)
   - [6.2 Mengatur Posisi Sensor & Sumber Debu di Grid Interaktif](#62-mengatur-posisi-sensor--sumber-debu-di-grid-interaktif)
   - [6.3 Opsi Statistik & Interval Peta](#63-opsi-statistik--interval-peta)
   - [6.4 Melihat Hasil Visualisasi (2D, 3D, Grafik Waktu 3D & Zoom)](#64-melihat-hasil-visualisasi-2d-3d-grafik-waktu-3d--zoom)
7. [Mode Terang & Mode Gelap](#7-mode-terang--mode-gelap)
8. [Struktur Folder Proyek](#8-struktur-folder-proyek)
9. [Pemecahan Masalah (Troubleshooting)](#9-pemecahan-masalah-troubleshooting)

---

## 1. Gambaran Umum & Alur Kerja

Aplikasi ini menggabungkan 3 tahap kerja monitoring debu (4 unit sensor: **Unit 01** s.d. **Unit 04**) dalam satu aplikasi desktop:

1. **Tab 1 - Arduino**: Kalibrasi baseline sensor debu (GP2Y1010AU0F), unggah firmware logger ke Arduino Uno/Nano, dan pantau pembacaan serial secara langsung.
2. **Tab 2 - Impor SD**: Deteksi kartu SD logger secara otomatis dan salin file `.CSV` dengan aman ke folder `data/csv_data` (file di kartu SD tidak dihapus; file identik dilewati otomatis).
3. **Tab 3 - Peta & Grafik**: Pilih sesi pengukuran yang beririsan waktu di 4 alat, ekspor ke Excel, atur koordinat area & sensor di grid interaktif, lalu hasilkan **Peta Sebaran 2D**, **Peta Sebaran 3D**, dan **Grafik Waktu 3D** dengan skala warna legend yang konsisten.

---

## 2. Persiapan & Cara Menjalankan Aplikasi

### Pengguna Windows (Disarankan)
- **Menggunakan file portabel `.exe`**: Klik dua kali `OrbitDustApp.exe` di folder utama.
- **Atau melalui skrip launcher**: Klik dua kali `script/OrbitDustNative.bat`.

### Pengguna Linux
Buka terminal di folder proyek lalu jalankan:
```bash
script/automation_plot/.venv/bin/python script/gui_app/flet_app.py
```

---

## 3. Layar Pembuka (Splash Banner) & Tampilan Utama

Saat aplikasi dibuka, jendela otomatis tampil penuh (*maximize*) dan menampilkan **Splash Banner selama 5 detik** (diambil dari `script/banner.png` atau `script/banner.txt`) sementara aplikasi memindai status Arduino CLI, file CSV, workbook Excel, dan folder plot di latar belakang.

![Layar Pembuka Splash Banner](manual_images/01_splash_banner.png)

Setelah 5 detik, aplikasi masuk ke halaman utama yang terdiri dari:
- **Bilah Atas (Header)**: Ringkasan cepat status Arduino CLI, jumlah CSV, Excel, Plot, serta tombol **Folder Data**, **Log**, dan **Mode Gelap / Mode Terang**.
- **Navigasi Kiri**: Berpindah antar 3 modul (`1. Arduino`, `2. Impor SD`, `3. Peta & Grafik`) dengan transisi halus (*fade*).
- **Bilah Status Bawah (Footer)**: Menampilkan progress bar, status proses terkini, dan tombol **Batal** untuk menghentikan kalibrasi atau monitor serial.

---

## 4. Tab 1: Arduino (Kalibrasi, Upload & Monitor Langsung)

Tab ini digunakan untuk menyiapkan unit sensor sebelum pengambilan data di lapangan.

![Tab 1 Arduino Mode Terang](manual_images/02_tab1_arduino_light.png)

### Bagian-bagian Penting:
1. **Perangkat & Koneksi**:
   - Pilih **Unit** (`Unit 01` s.d. `Unit 04`) dan jenis **Papan** (`Arduino Uno`, `Arduino Nano`, dll.).
   - Klik **Segarkan** untuk mendeteksi port COM/USB Arduino, lalu pilih dari daftar **Port Terdeteksi** atau ketik manual di **Port COM / USB**.
   - Jika `arduino-cli` belum terpasang, klik baris **Persiapan Arduino CLI** untuk pemasangan otomatis (termasuk core AVR, library `RTClib`, dan `SD`).
2. **Kalibrasi & Baseline Sensor**:
   - Pilih **Kondisi Ruangan Kalibrasi** sesuai lokasi kalibrasi (ruangan bersih, ruangan biasa, dll.).
   - Tabel menampilkan status keempat unit:
     - **Unit**: Nomor unit sensor (`Unit 01` - `Unit 04`).
     - **Sumber**: `Pengguna` (hasil kalibrasi sendiri) atau `Bawaan` (nilai pabrik).
     - **ADC & Voc (V)**: Nilai ADC median dan tegangan nol sensor hasil kalibrasi.
     - **Tgl Kalibrasi**: Tanggal pengukuran baseline kalibrasi disimpan.
     - **Status Upload**: Catatan lokal dari PC ini apakah nilai kalibrasi dan pengaturan terbaru sudah diunggah ke unit:
       - `Sudah Upload` (hijau): Kalibrasi & pengaturan aktif sudah diunggah ke unit dari PC ini.
       - `Perlu Upload` (kuning): Kalibrasi atau pengaturan berubah sejak unggahan terakhir; silakan klik **Upload Program**.
       - `Belum Tercatat` (abu-abu): Belum ada riwayat unggahan dari PC ini (misalnya unit diunggah dari komputer lain).
   - Klik **Pengaturan Lanjutan** untuk mengubah waktu pemanasan (*warmup*), sensitivitas sensor, interval pencatatan (ms), atau menghapus kalibrasi pengguna.
3. **Tombol Aksi Utama**:
   - **Kalibrasi**: Mengunggah program kalibrasi, menjalankan pemanasan, mengukur 60 sampel baseline, lalu menawarkan penyimpanan hasil.
   - **Upload Program**: Menyisipkan nilai kalibrasi terbaru ke firmware logger lalu mengunggah ke Arduino.
   - **Monitor**: Membaca keluaran debu (µg/m³) secara langsung melalui port serial di panel kanan (**Monitor Langsung**).

---

## 5. Tab 2: Impor Kartu SD

Setelah pengambilan data selesai, cabut kartu SD dari tiap unit logger dan masukkan ke komputer.

![Tab 2 Impor Kartu SD](manual_images/03_tab2_impor_sd.png)

### Langkah Impor:
1. Klik **Segarkan** untuk mendeteksi drive kartu SD (*removable disk*) secara otomatis, atau klik **Pilih Folder** jika ingin memilih folder manual.
2. Daftar file CSV logger yang valid (`U1*.CSV` s.d. `U4*.CSV`) akan tampil pada tabel beserta unit dan ukurannya.
3. Klik **Salin ke data/csv_data**.
   - File asli di kartu SD **tidak dihapus**.
   - File yang sudah pernah disalin dengan isi identik akan dilewati otomatis.
   - File dengan nama sama namun isi berbeda otomatis diberi nama baru agar tidak menimpa data lama.

---

## 6. Tab 3: Peta & Grafik (Analisis & Visualisasi)

Tab ini adalah pusat pengolahan data CSV menjadi workbook Excel dan peta kontur sebaran debu.

### 6.1 Memilih Sesi CSV Beririsan & Membuat Excel

Di kartu **Sumber Data**, klik baris **Pilih Sesi & Buat Excel dari CSV**.

![Dialog Pilih Sesi CSV Beririsan](manual_images/09_dialog_pilih_sesi.png)

- Aplikasi otomatis memindai folder `data/csv_data` dan mengelompokkan **sesi pengambilan data di mana keempat alat (Unit 01 - Unit 04) memiliki rentang timestamp yang saling beririsan**.
- Klik salah satu sesi untuk melihat rincian file CSV tiap unit, rentang waktu file asli, serta rentang timestamp yang beririsan.
- Klik **Export Sesi Terpilih** untuk membuat file Excel di `data/excel/`, atau **Export Semua File** jika ingin menggabungkan seluruh file CSV tanpa penyaringan sesi.

---

### 6.2 Mengatur Posisi Sensor & Sumber Debu di Grid Interaktif

Di kartu **Posisi Area & Sensor (meter)**, klik **Atur Posisi di Grid Interaktif** untuk membuka jendela grid berukuran besar.

![Dialog Grid Interaktif](manual_images/08_dialog_grid_interaktif.png)

### Fitur Grid Interaktif:
- **Ukuran Area**: Ubah `Area X (m)` dan `Area Y (m)` lalu klik **Terapkan & Masuk Area**. Jika ada unit yang berada di luar area baru, posisi unit otomatis disesuaikan ke dalam batas area.
- **Bentuk Sumber Debu**:
  - **Titik**: Sumber debu berupa satu koordinat pusat `(X, Y)`.
  - **Area**: Sumber debu berupa bidang persegi (`Lebar` x `Panjang` meter). Ukuran area sumber dapat diketik lalu klik **Terapkan Ukuran**, atau **diseret langsung lewat kotak merah kecil di sudut kanan-bawah area sumber**.
- **Memindahkan Posisi**:
  - Seret langsung lingkaran **U1 - U4** atau tanda **X (Sumber)** pada grid.
  - Atau klik tombol unit di panel kiri (**Pilih & Tempatkan**) lalu klik lokasi tujuan di grid.
- **Snap grid**: Centang untuk merapikan koordinat ke kelipatan grid secara otomatis.
- Klik **Simpan ke Excel** untuk menyimpan koordinat ke workbook aktif, lalu klik **Selesai**.

---

### 6.3 Opsi Statistik & Interval Peta

Sebelum menekan **MULAI: Buat Peta & Grafik**, atur dua opsi utama pada kartu **Opsi Plot (Statistik & Interval)**:

1. **Metode Statistik**:
   - **Median (nilai tengah)** *(disarankan)*: Tahan terhadap lonjakan sesaat (*outlier*) dari sensor.
   - **Mean (rata-rata)**: Cocok untuk menghitung paparan total debu atau standar K3 (TWA).
   - **Max (puncak)**: Menampilkan skenario terburuk pada saat puncak penyemprotan debu.
2. **Interval Peta**:
   - **Keseluruhan data (1 set peta)**: Menghasilkan 1 peta 2D dan 1 peta 3D dari seluruh durasi sesi.
   - **Per 1 menit / Per 5 menit / Per 10 menit**: Memecah sesi menjadi beberapa segmen waktu sehingga pergerakan sebaran debu dari menit ke menit dapat diamati.
   - Seluruh segmen dalam satu folder menggunakan **batas warna legend dan skala sumbu Z yang seragam** agar perbandingan warna antar segmen akurat.

---

### 6.4 Melihat Hasil Visualisasi (2D, 3D, Grafik Waktu 3D & Zoom)

Setelah proses selesai, hasil langsung tampil pada panel kanan (**Hasil Visualisasi**):

#### Peta Sebaran 2D (Multi-Segmen)
![Tab 3 Peta Sebaran 2D](manual_images/04_tab3_peta_2d_multi.png)

- Gunakan dropdown **Folder Plot** untuk membuka hasil plot lama atau terbaru.
- Jika folder memiliki lebih dari 1 segmen waktu, dropdown **Segmen** serta tombol panah **Sebelumnya (`<`)** dan **Berikutnya (`>`)** otomatis muncul. Jika hanya ada 1 segmen (keseluruhan data), kontrol segmen disembunyikan agar tampilan tetap bersih.
- Gunakan **toolbar Zoom mengambang (floating)** di sudut kanan-bawah kotak pratinjau (**Zoom Out**, **Reset Zoom**, **Zoom In**), atau gunakan *scroll mouse* untuk memperbesar dan *klik-seret* untuk menggeser peta.
- Klik **Buka SVG** untuk membuka file vektor resolusi tinggi di aplikasi penampil sistem, atau **Folder** untuk membuka direktori penyimpanan.

#### Peta Sebaran 3D
![Tab 3 Peta Sebaran 3D](manual_images/05_tab3_peta_3d.png)

Menampilkan permukaan 3D konsentrasi debu dengan batang indikator pada posisi tiap unit sensor serta estimasi puncak pada sumber debu.

#### Grafik Waktu 3D
![Tab 3 Grafik Waktu 3D](manual_images/06_tab3_grafik_waktu_3d.png)

Menampilkan grafik deret waktu (*time-series*) keempat unit secara bersamaan. Karena grafik ini mencakup seluruh rentang waktu sesi, dropdown Segmen dan tombol `<` / `>` otomatis disembunyikan.

---

## 7. Mode Terang & Mode Gelap

Klik tombol **Mode Gelap** / **Mode Terang** di sudut kanan-atas kapan saja. Pilihan tema tersimpan otomatis (`data/.ui_theme`) dan tetap aktif saat aplikasi dibuka kembali.

![Tab 3 Mode Gelap](manual_images/07_tab3_dark_mode.png)

---

## 8. Struktur Folder Proyek

```text
Orbit-Dust-Monitor-Tool-1.0/
├── OrbitDustApp.exe          # Aplikasi portabel Windows (hasil build)
├── start.bat                 # Launcher alternatif CLI Windows
├── README.md                 # Ringkasan proyek
├── docs/
│   ├── MANUAL_BOOK.md        # Buku panduan pengguna ini
│   └── manual_images/        # Screenshot tampilan aplikasi
├── data/
│   ├── csv_data/             # File CSV hasil impor kartu SD
│   ├── excel/                # Workbook Excel gabungan 4 unit
│   └── plot/                 # Folder hasil peta 2D, 3D & grafik waktu 3D
└── script/
    ├── banner.txt            # Banner splash screen (atau banner.png)
    ├── OrbitDustNative.bat   # Launcher GUI desktop Windows
    ├── build_exe.bat         # Skrip build OrbitDustApp.exe (Flet + PyInstaller)
    ├── gui_app/              # Kode aplikasi GUI Flet & runner backend
    ├── calibration_and_upload/ # Firmware Arduino & skrip kalibrasi
    └── automation_plot/      # Skrip impor SD, gabung Excel, & pembuat peta
```

---

## 9. Pemecahan Masalah (Troubleshooting)

| Gejala | Penyebab Umum | Solusi |
| :--- | :--- | :--- |
| Port Arduino tidak muncul saat klik **Segarkan** | Kabel USB hanya kabel charger (tanpa jalur data) atau driver CH340/CP2102 belum terpasang | Ganti kabel USB data, pasang driver serial, lalu klik **Segarkan** lagi. |
| Status Upload bertuliskan `Belum Tercatat` padahal alat sudah dipakai | Unit diunggah dari komputer lain atau sebelum fitur pencatatan aktif | Normal. Jika ingin memastikan nilai kalibrasi terbaru terpasang, klik **Upload Program** sekali dari PC ini. |
| Kartu SD tidak terdeteksi di Tab 2 | Reader kartu SD belum terpasang penuh atau mount khusus | Lepas-pasang kartu SD lalu klik **Segarkan**, atau gunakan tombol **Pilih Folder**. |
| Sesi beririsan tidak ditemukan saat buat Excel | Jam RTC di salah satu unit melenceng jauh sehingga waktu 4 alat tidak tumpang tindih | Cek rentang timestamp di file CSV, atau gunakan opsi **Export Semua File** bila memang diperlukan. |
| Legend warna pada folder plot lama masih berbeda antar segmen | Folder plot dibuat sebelum pembaruan skala warna seragam | Buka Tab 3, pilih workbook & interval yang sama, lalu klik **MULAI: Buat Peta & Grafik** untuk menimpa dengan skala seragam. |
