# Orbit Dust Monitor Tool

Paket terpadu untuk menyiapkan perangkat **Monitor Debu Sandblasting** (Unit 01 sampai 04) dan mengolah data hasil pengukuran menjadi peta 2D, permukaan 3D, serta grafik waktu 3D.

Semua pekerjaan dijalankan lewat **satu pintu** di folder utama ini (`OrbitDustApp.exe` untuk aplikasi desktop Windows, `start.bat` untuk mode terminal Windows, atau `bash script/start.sh` di Linux/macOS). Anda tidak perlu membuka folder `script/` atau memasang Arduino IDE.

---

## 1. Struktur folder

```
Orbit-Dust-Monitor-Tool-1.0/
├── OrbitDustApp.exe            Aplikasi desktop utama Windows (klik dua kali)
├── start.bat                   Mode terminal Windows (klik dua kali)
├── data/                       Folder kerja data Anda:
│   ├── csv_data/               Tempat menyalin file CSV dari 4 kartu SD
│   ├── excel/                  File Excel gabungan & isian koordinat
│   └── plot/                   Hasil peta 2D, permukaan 3D, dan grafik 3D (.svg)
├── script/                     Program internal (jangan diubah atau dipindah):
│   ├── start.sh                Launcher terminal untuk Linux / macOS
│   ├── banner.txt              Logo/watermark aplikasi & terminal
│   ├── calibration_and_upload/ Modul kalibrasi & upload Arduino
│   └── automation_plot/        Modul impor kartu SD, olah Excel, & pembuat plot
└── bom/                        Daftar komponen (BOM) & invoice pembelian
```

Panduan teknis rinci masing-masing modul tersedia di `script/calibration_and_upload/README.md`, `script/automation_plot/README.md`, dan `script/automation_plot/MATHREFERENCE.md`.

---

## 2. Persiapan pertama di komputer Windows baru (sekali saja)

### Langkah 1: Ekstrak file ZIP

Jangan menjalankan program dari dalam file `.zip`.

1. Klik kanan file ZIP, pilih **Extract All...** (atau **Ekstrak Semua...**).
2. Ekstrak ke folder biasa, misalnya `C:\OrbitDustMonitor`.
3. Buka folder hasil ekstrak tersebut.

### Langkah 2: Pasang Python 3.8 atau lebih baru

Lewati langkah ini jika Python 3.8+ sudah terpasang.

1. Buka <https://www.python.org/downloads/> dan klik tombol **Download Python 3.x.x**.
2. Buka file installer yang selesai diunduh.
3. **Penting**: di bagian bawah jendela pertama, **centang kotak `Add python.exe to PATH`**, lalu klik **Install Now**.
4. Setelah selesai, klik **Close**.

*(Jika terlanjur lupa mencentang: jalankan ulang installer -> pilih **Modify** -> **Next** -> centang **Add Python to environment variables** -> **Install**.)*

### Langkah 3: Jalankan program

- **Windows**: klik dua kali **`start.bat`** di folder utama ini (jika ekstensi disembunyikan Windows, tampil sebagai **`start`** berikon roda gigi).
  Jika muncul layar biru **Windows protected your PC**, klik **More info** lalu **Run anyway**.
- **Linux / macOS**: buka terminal di folder utama ini, lalu jalankan `bash script/start.sh` (atau `python3 script/gui_app/native_app.py` untuk GUI).

Di menu utama (pilih pakai **panah atas/bawah + Enter** atau **ketik angka + Enter**), tersedia:
- **1) Kalibrasi & Upload Program Arduino**
- **2) Impor CSV dari Kartu SD** (deteksi kartu SD otomatis & salin ke `data/csv_data/`)
- **3) Automation Plot (Olah Data & Grafik)**
- **4) Buka folder `data`**

Koneksi internet hanya dibutuhkan saat **pemakaian pertama** di masing-masing menu (mengunduh alat Arduino di menu 1, dan pustaka grafik di menu 2). Setelah itu keduanya bisa dipakai tanpa internet.

---

## 3. Alur kerja dari awal sampai jadi peta

1. **Siapkan 4 alat** lewat `start.bat` -> menu **1 (Kalibrasi & Upload Program Arduino)** -> pilih **1 (Mode panduan)**.
   Kalibrasi (pilih kondisi ruangan: ber-AC `8 ug/m3`, ruang biasa `22 ug/m3`, atau nol relatif `0 ug/m3`) dan upload untuk Unit 01, Unit 02, Unit 03, dan Unit 04.

2. **Rekam data di lapangan**.
   Setiap kali alat dinyalakan, Arduino otomatis membuat file baru di kartu SD sehingga file lama tidak pernah tertimpa.

   Format nama file CSV di kartu SD (mengikuti batas 8 karakter kartu SD Arduino):

   ```
   U1120701.CSV
   || | | |
   || | | +-- nomor urut sesi di hari tersebut (01 sampai 99, bertambah otomatis)
   || | +---- tanggal (07)
   || +------ bulan (12 = Desember)
   |+-------- nomor unit (1 sampai 4)
   +--------- penanda Unit
   ```

   Contoh: `U1120701.CSV` berarti rekaman **Unit 1**, tanggal **7 Desember**, **sesi ke-01**. Jika modul RTC tidak terbaca saat alat menyala, bagian tanggal otomatis diisi `0000` (misalnya `U1000001.CSV`).

3. **Impor data dari 4 kartu SD** ke folder **`data/csv_data/`**.
   Colok kartu SD lewat card reader, lalu pilih menu **2 (Impor CSV dari Kartu SD)** di `start.bat` (program otomatis mendeteksi kartu SD dan menyalin hanya file CSV logger debu tanpa menghapus isi kartu SD). Anda juga bisa menyalin manual ke `data/csv_data/`. File lama boleh tetap dibiarkan di sana.

4. **Olah data dan buat peta** lewat `start.bat` -> menu **3 (Automation Plot)** -> pilih **1 (Panduan lengkap)**.
   - Program mencari sesi pengukuran terbaru yang beririsan di keempat alat lalu membuat file Excel di **`data/excel/`**.
   - Buka Excel, ikuti diagram koordinat di sheet `Instructions`, lalu isi sel kuning pada sheet `Sensors` dan `Area`. Simpan (`Ctrl+S`) dan tutup Excel.
   - Program otomatis membuat 3 file gambar `.svg` (`dust_map_2d.svg`, `dust_map_3d.svg`, `dust_readings_3d_lines.svg`) di dalam folder **`data/plot/`** yang bisa dibuka di browser atau dimasukkan ke Word/PowerPoint.

---

## 4. Menghilangkan watermark (opsional)

File **`script/banner.txt`** menampilkan logo/watermark di aplikasi dan terminal. Jika Anda ingin menghilangkan tampilan watermark tersebut, cukup **hapus file `script/banner.txt`**; program tetap berjalan normal tanpa logo.

---

## Dukungan

**Orbit Agency Studio**, Dust Sandblasting Monitoring
Email: fighisurya@gmail.com | WhatsApp/Telepon: +6282193216142
