# Orbit Dust Monitor Tool 1.0

Paket perangkat lunak dan firmware resmi **Orbit Agency Studio** untuk mengelola **4 Unit Monitor Debu Sandblasting** (`Unit 01` sampai `Unit 04`) — mulai dari kalibrasi & upload Arduino, monitor serial + grafik real-time, impor kartu SD, penggabungan sesi CSV ke Excel, hingga pembuatan **Peta Sebaran 2D**, **Peta Sebaran 3D**, dan **Grafik Waktu 3D**.

Panduan pengguna bergambar lengkap (Perangkat Keras + Aplikasi Desktop + Referensi Matematis) tersedia langsung di:
- **[Manual_Book_Orbit_Dust_Monitor_1.0.pdf](Manual_Book_Orbit_Dust_Monitor_1.0.pdf)**

---

## 1. Fitur Utama Aplikasi Desktop (Flet)

- **100% Portabel & Offline di Windows:** Paket rilis `OrbitDustMonitor-Windows-Offline-Bundle` (dari GitHub Actions) sudah menyertakan `OrbitDustApp.exe` (Python + Flet + `openpyxl` + `matplotlib` + `numpy`) serta `arduino-cli.exe` + `arduino:avr` + `RTClib` + `SD`. Pengguna Windows baru **tidak perlu install Python, library Python, maupun Arduino IDE**.
- **Tab 1 — Arduino:** Deteksi port COM/USB, kalibrasi baseline sensor (`Voc` & `ADC`), pelacakan **Status Upload** per unit, upload firmware, **Monitor Serial Langsung**, dan **Grafik Garis Real-Time** (60 sampel terakhir, auto-skala Y).
- **Tab 2 — Impor SD:** Deteksi drive kartu SD otomatis, menyaring file CSV logger valid (`U1*.CSV` s.d. `U4*.CSV`), dan menyalin aman ke `data/csv_data/` tanpa menghapus isi kartu SD.
- **Tab 3 — Peta & Grafik:**
  - Pemilihan **sesi CSV beririsan 4 alat** + peringatan jika file Excel sudah ada (mencegah file ganda).
  - **Grid Interaktif** (seret posisi `U1`–`U4`, sumber **Titik** atau **Area** dengan handle resize, *snap grid*, *auto-clamp*, dan tombol **Batal / Keluar**).
  - Pilihan statistik **Median / Mean / Max** dan interval **Keseluruhan / Per 1 / 5 / 10 menit** dengan **skala warna legend & sumbu Z seragam** antar segmen.
  - Pratinjau **Peta Sebaran 2D**, **Peta Sebaran 3D**, dan **Grafik Waktu 3D** dengan navigasi segmen (`<` / `>`) dan toolbar **Zoom** mengambang (*scroll* & *klik-seret*).
- **Mode Terang & Mode Gelap** serta tombol bantuan bulat **`?`** di setiap kotak bagian.

---

## 2. Struktur Folder Proyek

```text
Orbit-Dust-Monitor-Tool-1.0/
├── OrbitDustApp.exe                         Aplikasi desktop Windows portabel (hasil build)
├── Manual_Book_Orbit_Dust_Monitor_1.0.pdf   Buku panduan lengkap Perangkat & Aplikasi (PDF)
├── start.bat                                Mode terminal alternatif Windows
├── README.md                                Ringkasan proyek ini
├── data/                                    Folder kerja data Anda:
│   ├── csv_data/                            File CSV hasil impor dari 4 kartu SD
│   ├── excel/                               Workbook Excel gabungan & koordinat sensor
│   └── plot/                                Hasil Peta 2D, Peta 3D & Grafik Waktu 3D (.svg)
├── docs/
│   └── manual_images/                       Foto produk studio & screenshot panduan
├── bom/                                     Daftar komponen (BOM.xlsx) & invoice pembelian
└── script/                                  Kode sumber & skrip internal:
    ├── banner.txt                           Banner splash screen & watermark
    ├── start.sh                             Launcher terminal untuk Linux / macOS
    ├── OrbitDustNative.bat                  Launcher GUI Windows (tanpa .exe)
    ├── build_exe.bat                        Skrip build OrbitDustApp.exe lokal di Windows
    ├── gui_app/                             Aplikasi desktop Flet (flet_app.py), backend (runner.py) & logo (assets/)
    ├── calibration_and_upload/              Firmware Arduino, kalibrasi, & folder .orbit (arduino-cli)
    ├── automation_plot/                     Impor SD, penggabung Excel, pembuat peta & MATHREFERENCE.md
    └── tests/                               Unit test otomatis (test_core_scripts.py, test_gui_runner.py)
```

---

## 3. Cara Menjalankan

### A. Pengguna Windows (Paket Offline — Disarankan)
1. Unduh artifact **`OrbitDustMonitor-Windows-Offline-Bundle`** dari tab **Actions** GitHub.
2. Ekstrak seluruh isi file `.zip` ke folder biasa (misalnya `C:\OrbitDustMonitor`). Jangan jalankan dari dalam `.zip`.
3. Klik dua kali **`OrbitDustApp.exe`**. *(Jika muncul SmartScreen "Windows protected your PC", klik **More info** lalu **Run anyway**.)*

### B. Pengguna Linux / Pengembangan
```bash
# Jalankan GUI desktop Flet
script/automation_plot/.venv/bin/python script/gui_app/flet_app.py

# Atau mode terminal interaktif
bash script/start.sh

# Jalankan seluruh unit test
script/automation_plot/.venv/bin/python -m unittest discover -s script/tests -v
```

---

## 4. Build Otomatis Windows EXE (GitHub Actions)

Setiap `git push` ke branch `master` (atau pemicuan manual di tab **Actions → Build Windows EXE → Run workflow**) secara otomatis menjalankan unit test lalu menghasilkan dua artifact di `.github/workflows/build-windows-exe.yml`:
1. **`OrbitDustMonitor-Windows-Offline-Bundle`** — paket lengkap siap pakai 100% offline untuk pengguna Windows baru.
2. **`OrbitDustApp-windows-exe`** — file `OrbitDustApp.exe` saja untuk pembaruan cepat.

---

## 5. Referensi Teknis & Matematis

- Dasar matematis model spasial (*source-normalized IDW*, eksponen peluruhan $k$, radius inti $r_{\text{core}}$, deteksi saturasi sensor, dan daftar pustaka ilmiah): [script/automation_plot/MATHREFERENCE.md](script/automation_plot/MATHREFERENCE.md) (juga tercantum lengkap pada **Bab 8** di [Manual_Book_Orbit_Dust_Monitor_1.0.pdf](Manual_Book_Orbit_Dust_Monitor_1.0.pdf)).
- Dokumentasi modul kalibrasi & firmware: [script/calibration_and_upload/README.md](script/calibration_and_upload/README.md).
- Dokumentasi modul automation plot: [script/automation_plot/README.md](script/automation_plot/README.md).

---

## 6. Dukungan Teknis

**Orbit Agency Studio** — Dust Sandblasting Monitoring  
Email: `fighisurya@gmail.com` | WhatsApp: `+62 821-9321-6142`
