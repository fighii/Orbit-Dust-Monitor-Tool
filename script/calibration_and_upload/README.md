```
           #####
       ######          @@@@
     #####            @@@@@@
    ####               @@@@                       _       _   _
   ####                             ___    _ __  | |__   (_) | |_
   ####                   ####     / _ \  | '__| | '_ \  | | | __|
   ####                   ####    | (_) | | |    | |_) | | | | |_
    ####                 ####      \___/  |_|    |_.__/  |_|  \__|
     #####             #####
       ######       ######        A g e n c y   s t u d i o
           ###########

  ----------------------------------------------------------------------------
   Dust Sandblasting Monitoring By Orbit Agency Studio
   Contact us : fighisurya@gmail.com  |  +6282193216142
  ----------------------------------------------------------------------------
```

# Orbit Dust Monitor Tool

Program bantu untuk **mengkalibrasi sensor debu**, **mengatur nomor unit**, dan **memasukkan program ke Arduino** lewat menu di layar. Anda tidak perlu membuka kode atau memasang Arduino IDE.

Alat ini dibuat untuk Monitor Debu Sandblasting Unit 01 sampai 04 (Arduino Uno/Nano, sensor debu Sharp GP2Y1010AU0F, dan Arduino Data Logger Shield V1.0 dengan SD card + RTC DS1307).

---

## 1. Siapkan sebelum mulai

| Kebutuhan | Keterangan |
|---|---|
| Komputer | Windows 10/11 atau Linux |
| Python | Versi 3.8 atau lebih baru (gratis, cara pasang ada di bawah) |
| Koneksi internet | Hanya perlu saat **Persiapan pertama** (mengunduh alat Arduino resmi sekitar beberapa ratus MB) |
| Kabel USB | Kabel USB **data** (kabel yang hanya untuk mengisi daya HP tidak bisa dipakai) |
| Perangkat | Arduino Uno atau Nano yang sudah tersambung dengan sensor dan Data Logger Shield |

Anda tidak perlu memasang Arduino IDE. Program ini mengunduh dan mengatur sendiri semua alat Arduino di dalam folder `.orbit`.

---

## 2. Panduan cepat untuk Windows (dari komputer baru)

Ikuti langkah di bawah ini secara berurutan. Langkah 1 dan 2 hanya perlu dilakukan sekali saja.

### Langkah 1: Ekstrak file ZIP terlebih dahulu

Jangan membuka program langsung dari dalam file `.zip`, karena program tidak akan berjalan dengan benar.

1. Klik kanan file ZIP yang Anda terima.
2. Pilih **Extract All...** (atau **Ekstrak Semua...**).
3. Pilih folder tujuan yang mudah ditemukan, misalnya `C:\OrbitDustMonitor`, lalu klik **Extract**.
4. Buka folder hasil ekstrak tersebut.

### Langkah 2: Pasang Python (sekali saja)

Lewati langkah ini jika Python 3.8+ sudah terpasang di komputer Anda.

1. Buka browser, lalu masuk ke <https://www.python.org/downloads/>.
2. Klik tombol kuning **Download Python 3.x.x**.
3. Setelah selesai diunduh, klik dua kali file installer tersebut.
4. **Hal paling penting**: di bagian bawah layar pertama installer, **centang kotak `Add python.exe to PATH`**.
5. Setelah tercentang, klik **Install Now**.
6. Tunggu sampai pemasangan selesai, lalu klik **Close**.

> Jika Anda terlanjur lupa mencentang `Add python.exe to PATH`, jalankan lagi file installer Python tadi, pilih **Modify** -> **Next** -> centang **Add Python to environment variables** -> klik **Install**.

### Langkah 3: Jalankan program

1. Di folder utama (`Orbit-Dust-Monitor-Tool-1.0`), klik dua kali file **`start.bat`** (jika ekstensi file disembunyikan Windows, file ini tampil dengan nama **`start`** berikon roda gigi), lalu pilih menu **1 (Kalibrasi & Upload Program Arduino)**.
2. Jika muncul peringatan biru Windows Defender SmartScreen (**Windows protected your PC**), klik **More info** lalu klik **Run anyway**.
3. Jika antivirus bertanya tentang `arduino-cli`, izinkan. Itu adalah alat resmi dari `downloads.arduino.cc`.
4. Jendela menu akan terbuka. Anda bisa memilih menu dengan **tombol panah atas/bawah lalu tekan Enter**, atau **ketik angka menu lalu tekan Enter**.

> Tampilan paling rapi muncul di **Windows Terminal** (bawaan Windows 11). Di jendela Command Prompt (cmd) lama, program tetap berjalan normal dengan tampilan yang lebih sederhana.

### Catatan untuk Arduino/Nano klon di Windows

Jika kabel USB sudah dicolok tetapi Arduino tidak terdeteksi, kemungkinan komputer belum memiliki driver USB klon (CH340). Unduh dan pasang **CH340 driver** dari situs resmi WCH, lalu cabut dan colok ulang kabel USB.

---

## 3. Panduan untuk Linux

1. Pastikan Python 3.8+ sudah terpasang:
   ```bash
   python3 --version
   ```
   Jika belum ada (Ubuntu/Debian): `sudo apt install python3`.
2. Ekstrak file ZIP, buka terminal di folder utama (`Orbit-Dust-Monitor-Tool-1.0`), lalu jalankan:
   ```bash
   bash start.sh
   ```
   Pilih menu **1 (Kalibrasi & Upload Program Arduino)**.
3. Beri izin akses port USB (cukup sekali saja), lalu **logout dan login ulang**:
   ```bash
   sudo usermod -aG dialout $USER
   ```
4. Jika Arduino sempat terdeteksi lalu putus sendiri di Ubuntu, hentikan sementara ModemManager:
   ```bash
   sudo systemctl stop ModemManager
   ```

> Di macOS, `bash start.sh` kemungkinan besar juga bisa dijalankan, tetapi belum diuji secara penuh.

---

## 4. Cara memakai program (paling mudah: Mode Panduan)

Setelah menu utama terbuka, pilih nomor **1 (Mode panduan)**. Program akan menuntun Anda dari awal sampai alat siap dipakai:

```
Persiapan  ->  Kalibrasi  ->  Upload  ->  Monitor langsung
```

Anda juga bisa menjalankan tiap langkah secara terpisah dari menu utama.

### Tahap A: Persiapan (sekali saja, butuh internet)

Program mengunduh `arduino-cli`, paket papan Arduino AVR, serta library `RTClib` dan `SD`.
Proses pertama kali bisa memakan waktu beberapa menit tergantung kecepatan internet. Tunggu sampai muncul kotak hijau **Selesai**, jangan tutup jendela selama proses berjalan.

Setelah tahap ini selesai, kalibrasi dan upload bisa dilakukan tanpa internet.

### Tahap B: Kalibrasi sensor

Kalibrasi mencari nilai dasar (baseline) sensor di udara bersih agar angka debu akurat.

Sebelum memulai:
- Pastikan sensor sudah tersambung ke Arduino (Vo ke A0, LED ke pin 7, VCC 5V, GND) dan kabel USB sudah tercolok.
- Letakkan alat di ruangan bersih, bebas debu, asap, uap, dan tidak terkena angin kipas langsung.
- Jangan menyentuh atau menggeser sensor selama proses berlangsung.

Proses yang berjalan:
1. Program meminta Anda memilih **kondisi ruangan tempat kalibrasi**:
   - **Ruangan bersih ber-AC & tertutup** (perkiraan debu latar **8 ug/m3**)
   - **Ruangan biasa** (rumah/kantor, ventilasi alami, perkiraan debu latar **22 ug/m3**)
   - **Nol relatif / kotak berfilter HEPA** (**0 ug/m3**)
2. Program mengunggah sketsa kalibrasi ke Arduino.
3. Sensor dipanaskan selama 180 detik (3 menit) agar pembacaan stabil.
4. Sensor diukur selama 60 detik (1 menit), lalu program menghitung nilai tengah (median) dan menyesuaikan tegangan nol (`Voc`) sesuai kondisi ruangan yang dipilih.
5. Hasil dicek otomatis. Jika bacaan tidak stabil atau tidak wajar, program memberi peringatan dan menyarankan pengulangan.
6. Jika hasilnya baik, simpan. Data kalibrasi otomatis dipakai saat Upload.

Kapan perlu kalibrasi ulang:
- Saat sensor diganti, dilepas, atau dibongkar.
- Setelah lensa sensor dibersihkan.
- Secara berkala (program mengingatkan jika umur kalibrasi sudah lebih dari 30 hari).

### Tahap C: Upload program utama

1. Pilih **nomor unit** (Unit 01 sampai Unit 04) sesuai perangkat yang sedang tercolok. Nomor ini menentukan nama unit di data dan nama file di kartu SD dengan pola **`U<unit><MM><DD><NN>.CSV`** (contoh `U1120701.CSV` = Unit 1, tanggal 7 Desember, sesi ke-01; bertambah otomatis sampai `99` per hari sehingga file lama tidak tertimpa).
2. Port Arduino biasanya terdeteksi otomatis. Jika muncul daftar port, pilih port yang bertanda Arduino.
3. **Periksa jam komputer Anda**. Jam RTC pada Data Logger Shield diatur dari jam komputer saat proses upload, jadi pastikan tanggal, jam, dan zona waktu komputer sudah benar.
4. Periksa ringkasan di layar, lalu tekan Enter / ketik `y` untuk memulai kompilasi dan upload.

Salinan program yang berhasil diunggah beserta catatannya otomatis disimpan di folder `output/`.

### Tahap D: Monitor langsung

Menampilkan angka debu secara real-time di layar, lengkap dengan grafik mini dan peringatan jika pembacaan mendekati batas atas sensor. Tekan `Ctrl+C` pada keyboard untuk berhenti dan kembali ke menu.

---

## 5. Format data hasil rekaman

Setiap 1 detik, alat menulis satu baris data ke kartu SD (`U1MMDDNN.CSV` sampai `U4MMDDNN.CSV`, contoh `U1120701.CSV`) dan ke layar serial:

```csv
Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3
12,2026-12-05T10:15:32,Unit 03,24.7
```

- File CSV bisa dibuka langsung di Microsoft Excel atau LibreOffice Calc.
- Jika kolom waktu tertulis `RTC_UNAVAILABLE`, artinya modul jam RTC tidak terbaca (periksa posisi shield dan baterai RTC).
- Pembacaan sensor di firmware utama sudah dilengkapi penyaring lonjakan sesaat (median 5 sampel + rata-rata terpangkas) agar gangguan singkat tidak mengacaukan angka.

---

## 6. Pengaturan yang diubah otomatis oleh program

Anda tidak perlu mengedit kode Arduino secara manual. Program mengatur bagian berikut di `main.ino`:

| Variabel | Fungsi | Sumber nilai |
|---|---|---|
| `monitorUnitId` | Nomor unit 1 sampai 4 | Pilihan Anda saat Upload |
| `sensorZeroVoltages[]` | Tegangan dasar sensor per unit | Hasil kalibrasi |
| `sensorCalibratedByUnit[]` | Penanda unit sudah dikalibrasi | Hasil kalibrasi |
| `dustSensitivity` | Sensitivitas ug/m3 per volt (bawaan 170) | Menu Pengaturan |
| `outputInterval` | Jeda pencatatan dalam ms (bawaan 1000) | Menu Pengaturan |

Program ini juga sudah membawa **kalibrasi bawaan Orbit** (4 unit, tanggal 2026-12-04). Jika Anda melakukan kalibrasi sendiri, hasil kalibrasi Anda selalu dipakai lebih dulu. Unit yang belum punya data kalibrasi akan menolak berjalan dan menampilkan `ERROR,CALIBRATION_REQUIRED` agar tidak menghasilkan angka yang keliru.

---

## 7. Jika terjadi masalah

| Masalah yang muncul | Cara mengatasi |
|---|---|
| Muncul pesan "Python 3 belum terpasang" | Pasang Python dari `python.org/downloads`, pastikan kotak `Add python.exe to PATH` dicentang, lalu buka ulang `start.bat`. |
| Jendela langsung tertutup saat `start.bat` diklik | Pastikan file ZIP sudah diekstrak ke folder biasa, jangan dijalankan dari dalam ZIP. |
| Arduino tidak terdeteksi | Ganti kabel USB dengan kabel data, colok ulang ke port USB lain. Di Windows, pasang driver **CH340** jika memakai Arduino/Nano klon. |
| `Permission denied` (Linux) | Jalankan `sudo usermod -aG dialout $USER`, lalu logout dan login ulang. |
| Upload gagal dengan pesan `not in sync` | Jenis papan belum cocok. Buka menu **Pengaturan > Jenis papan**. Untuk Arduino Nano klon, pilih **Arduino Nano (bootloader lama / klon CH340)**. |
| Port sibuk / `Access is denied` | Tutup program lain yang sedang memakai port serial (Arduino IDE, Serial Monitor, PuTTY), lalu coba lagi. |
| Persiapan gagal | Periksa koneksi internet. Jika perlu ulang bersih, buka **Pengaturan > Pasang ulang lingkungan arduino-cli**. |
| Kalibrasi: "Bacaan tidak stabil" | Pindahkan alat ke ruangan yang tenang dan bersih, jauhkan dari angin kipas atau asap. |
| Kalibrasi: "Baseline terlalu tinggi" | Lensa sensor kotor, ada asap/debu, atau kabel Vo/A0 salah pasang. Bersihkan lensa dan cek ulang kabel. |
| Tidak ada file CSV di kartu SD | Pastikan Data Logger Shield terpasang rapat (CS di pin 10) dan kartu SD berformat FAT16 atau FAT32. |
| Jam di file CSV salah | Perbaiki jam komputer, lalu jalankan Upload ulang. Jika RTC masih menyimpan jam yang salah, lepas daya utama dan baterai koin RTC sebentar untuk mereset. |

Jika masalah masih berlanjut, kirim isi folder `logs/` ke kontak dukungan di bawah.

---

## 8. Catatan penting mengenai pembacaan sensor

- Angka dari sensor Sharp GP2Y1010AU0F adalah **indeks relatif**, bukan alat ukur baku untuk kepatuhan paparan debu. Sensor ini dirancang untuk partikel halus, sehingga responsnya terhadap partikel debu sandblasting yang lebih besar bisa berbeda.
- Rentang baca sensor sekitar **0 sampai 500 ug/m3**. Mendekati 500, bacaan mulai mentok (saturasi) dan program menampilkan peringatan. Geser posisi alat sedikit lebih jauh dari sumber semburan.
- Di area berdebu, lensa sensor cepat kotor. Lindungi dari semburan langsung, bersihkan lensa secara berkala, lalu kalibrasi ulang.

---

## 9. Isi folder (`script/calibration_and_upload/`)

```
orbit_dust_tool.py     Program utama (menu interaktif, dijalankan dari start.bat/start.sh di folder utama)
firmware/main/         Kode sumber program utama Arduino
firmware/calibration/  Kode sumber program kalibrasi Arduino
data/                  Data kalibrasi dan pengaturan tersimpan
output/                Salinan program yang sudah diunggah per unit
logs/                  Catatan teknis untuk bantuan jika terjadi error
.orbit/                Alat Arduino yang diunduh otomatis (aman dihapus jika ingin reset)
```

---

## Dukungan

**Orbit Agency Studio**, Dust Sandblasting Monitoring
Email: fighisurya@gmail.com | WhatsApp/Telepon: +6282193216142
