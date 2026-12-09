```
                                               ___   ____   ____   ___  _____
                     -----------------\\      / _ \ |  _ \ | __ ) |_ _||_   _|
                ///---                 \\\   | | | || |_) ||  _ \  | |   | |
            @////                        |   | |_| ||  _ < | |_) | | |   | |
         //@@@       #####               |    \___/ |_| \_\|____/ |___|  |_|
       ///  @      #########            //
     ///          ###########          //    A g e n c y   s t u d i o
    //           #############       ///
   |/             ###########     ////
   |               #########   ////
   |                   #   /////
   \\\                ----//
     \\----------------

  ----------------------------------------------------------------------------
   By Orbit Agency Studio
   Contact us : fighisurya@gmail.com  |  +6282193216142
  ----------------------------------------------------------------------------
```

# Dust Monitor - Peta dan Grafik Debu dari 4 Alat

Program ini mengubah data CSV dari **4 alat pemantau debu** (logger Arduino) menjadi:

1. **Peta 2D** - sebaran debu di area kerja (dilihat dari atas).
2. **Permukaan 3D** - bentuk "gunung" debu, makin tinggi makin pekat.
3. **Grafik 3D terhadap waktu** - naik-turunnya debu tiap alat selama pengukuran.

Anda **tidak perlu bisa pemrograman**. Cukup jalankan skrip pemandu, lalu ikuti pertanyaannya.

---

## 1. Isi folder

| File / folder | Fungsi |
|---|---|
| `launcher.py` | Menu utama terpadu (dijalankan dari `start.bat` / `start.sh` di folder utama) |
| `import_sdcard.py` | Deteksi kartu SD otomatis & salin CSV logger debu ke `../../data/csv_data/` |
| `plot_cli.py` | Menu interaktif Automation Plot (tampilan & navigasi seragam) |
| `build_readings.py` | Menggabungkan 4 file CSV menjadi satu file Excel di `../../data/excel/` |
| `cek_koordinat.py` | Memeriksa apakah isian koordinat di Excel sudah benar |
| `main.py` | Membuat peta dan grafik di `../../data/plot/` |
| `MATHREFERENCE.md` | Penjelasan matematis model spasial dan daftar pustaka ilmiah |
| `../../data/csv_data/` | **Tempat menyalin file CSV** dari kartu SD |
| `../../data/excel/` | **Tempat file Excel** hasil penggabungan |
| `../../data/plot/` | **Tempat hasil plot** `.svg` |

Jangan memindahkan file `.py` ke folder lain; semuanya harus tetap satu folder.

---

## 2. Di mana file CSV Arduino disimpan?

Logger Arduino menyimpan data ke **kartu SD di dalam masing-masing alat**. Satu alat = satu kartu SD.

Nama file memakai pola unit + tanggal (bulan & hari) + nomor urut otomatis (mengikuti batas 8 karakter kartu SD Arduino, sehingga file lama di kartu SD tidak pernah tertimpa):

```
U1120701.CSV
|| | | |
|| | | +-- nomor urut sesi di hari tersebut (01 sampai 99)
|| | +---- tanggal (07)
|| +------ bulan (12 = Desember)
|+-------- nomor alat (1 sampai 4)
+--------- penanda Unit
```

*(Jika modul RTC sedang tidak terbaca saat alat menyala, bagian tanggal otomatis diisi `0000`, misalnya `U1000001.CSV`. Program juga tetap bisa membaca file CSV lama dengan nama lain seperti `DUST_U01.CSV` atau `UNIT01_20261204_130000.csv`, karena nomor alat dan waktu dibaca langsung dari isi file.)*

Isi file (baris pertama adalah judul kolom, lalu satu baris per detik):

```
Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3
0,2026-12-04T13:00:00,Unit 01,4.7
1,2026-12-04T13:00:01,Unit 01,3.0
```

Cara mengambilnya:

1. Matikan alat, **cabut kartu SD** dari tiap alat.
2. Colokkan ke komputer (pakai pembaca kartu SD).
3. Cari file berakhiran `.csv` di kartu SD. Umumnya ada di **folder utama (root)** kartu.
   Jika tidak terlihat, cari `.csv` di dalam folder-foldernya.
4. **Salin** (bukan pindahkan) file `.csv` dari keempat kartu ke folder **`data_csv`** di program ini.
   **File lama tidak perlu dihapus.** Folder boleh berisi data dari banyak hari; lihat bagian 2a.

> **Penting:**
> - Harus ada data dari **keempat alat** (Unit 01, 02, 03, 04).
> - Jam di tiap alat harus benar. Program hanya memakai detik di mana **keempat alat sama-sama merekam**,
>   jadi alat tidak harus dinyalakan di detik yang sama, tetapi waktu rekamnya harus **tumpang tindih**.
> - Jika satu alat menghasilkan beberapa file CSV (misalnya karena dinyalakan ulang sebentar), salin semuanya;
>   program menggabungkannya otomatis.

### 2a. Banyak file di `data_csv`? Program memilih sesi terbaru

Anda boleh menyalin **semua** file CSV dari semua hari pengukuran ke `data_csv`. Saat menggabung, program:

1. Membaca rentang waktu di tiap file (dari isi file, bukan dari namanya) dan mengenali alat mana pemiliknya.
2. Mencari **waktu rekam terbaru yang beririsan di keempat alat**.
3. **Menampilkan file mana saja yang dipakai** dan file mana yang diabaikan, lalu **meminta konfirmasi** Anda:

```
Sesi pengukuran TERBARU yang beririsan di keempat alat:
  Waktu irisan : 2026-12-04 13:00:00 sampai 13:02:59 (180 detik)
  File yang dipakai:
    Unit 01  UNIT01_20261204_130000.csv  (2026-12-04 13:00:00 -> 13:03:39)
    Unit 02  UNIT02_20261204_125900.csv  (2026-12-04 12:59:00 -> 13:02:59)
    ...
  File lain yang diabaikan (4): UNIT01_20261203_080000.csv, ...
Pakai file-file ini? [y = ya, t = tidak / pilih sesi lain] (Enter = ya):
```

- Tekan **Enter** (atau `y`) bila benar.
- Ketik **`t`** bila ingin sesi lain: program menampilkan daftar semua sesi yang beririsan (terbaru di atas).
  Ketik nomor sesinya, `0` untuk memakai **semua** file tanpa penyaringan, atau `B` untuk batal.
- Hanya data di dalam waktu irisan yang dimasukkan ke Excel, jadi data hari lain tidak ikut tercampur
  walaupun satu file CSV berisi rekaman panjang.
- File CSV yang bukan dari logger debu (kolomnya berbeda) otomatis dilewati.
- "Terbaru" dihitung dari **waktu akhir rekaman**, bukan dari panjangnya. Sesi lama yang lebih panjang tidak akan dipilih kecuali Anda memilihnya sendiri.
- Sesi dianggap sah bila keempat alat beririsan minimal **5 detik**. Jeda penyalaan ulang alat sampai 5 detik dianggap satu rekaman yang bersambung.

---

## 3. Persiapan (hanya sekali)

Program butuh **Python 3** (gratis). Skrip pemandu akan mengecek dan memasang sisanya otomatis.

**Windows**
1. Unduh Python dari <https://www.python.org/downloads/>.
2. Saat memasang, **centang "Add python.exe to PATH"**, lalu Install.

**Linux (Ubuntu/Debian)**
```bash
sudo apt install python3 python3-venv python3-pip
```
Fedora: `sudo dnf install python3`. macOS: `brew install python`.

Saat pertama kali dijalankan, skrip akan memasang beberapa pustaka (openpyxl, matplotlib, numpy).
**Butuh internet hanya pada saat ini.** Setelah itu program bisa dipakai tanpa internet.

---

## 4. Cara memakai

### Windows
Di folder utama (`Orbit-Dust-Monitor-Tool-1.0`), klik dua kali **`start.bat`**, lalu pilih menu **2 (Automation Plot)**.
(Jika muncul peringatan "Windows protected your PC": klik **More info** lalu **Run anyway**.)

### Linux / macOS
Buka terminal di folder utama (`Orbit-Dust-Monitor-Tool-1.0`), lalu ketik:
```bash
bash start.sh
```
Lalu pilih menu **2 (Automation Plot)**.

### Di menu, pilih **1) Panduan lengkap**

Skrip akan memandu Anda:

1. **Gabung CSV** - menanyakan folder CSV (tekan Enter untuk memakai `data/csv_data`), mencari sesi terbaru yang beririsan di keempat alat, **meminta konfirmasi** Anda (bagian 2a), lalu membuat file Excel di folder `data/excel`.
2. **Isi koordinat di Excel** - skrip membuka file Excel. Isi **sel kuning** (lihat bagian 5), **simpan, lalu tutup Excel**.
3. **Buat plot** - skrip memeriksa isian Anda. Jika ada yang kurang, ia memberi tahu bagian mana. Jika sudah benar, ketiga plot dibuat di `data/plot/` dan bisa langsung dibuka.

Menu lain: **2** hanya menggabung CSV, **3** hanya membuat plot (kalau Excel sudah diisi), **4/5** membuka folder, **6** memeriksa/memasang kebutuhan program.

---

## 5. Mengisi koordinat di Excel

Buka file Excel di folder `hasil` (namanya seperti `dust_monitoring_20261204T130000_20261204T130259.xlsx`).
Isi **hanya sel yang berwarna kuning**.

**Aturan koordinat**
- Satuan **meter**.
- Titik **(0, 0) = pojok kiri-bawah area**. **X** ke arah kanan, **Y** ke arah atas.
- Gunakan **titik** untuk desimal (contoh `2.5`, bukan `2,5`) dan tulis sebagai angka biasa.

```
  Y (meter) - arah ATAS
  ^
  |  (0, Area_Y)                  (Area_X, Area_Y)
  +--------------------------------------+
  |                                      |
  |    [Unit 03]            [Unit 04]    |
  |    (2, 8)                (8, 8)      |
  |                                      |
  |               X Sumber               |
  |                (5, 5)                |
  |                                      |
  |    [Unit 01]            [Unit 02]    |
  |    (2, 2)                (8, 2)      |
  |                                      |
  +--------------------------------------+---> X (meter) - arah KANAN
(0, 0)                                (Area_X, 0)
Pojok kiri-bawah
```

Diagram panduan yang sama juga otomatis dicantumkan di sheet **`Instructions`** di dalam file Excel.

**Sheet `Sensors`** - posisi tiap alat:

| Monitor_ID | X_m | Y_m |
|---|---|---|
| Unit 01 | 2 | 2 |
| Unit 02 | 8 | 2 |
| Unit 03 | 2 | 8 |
| Unit 04 | 8 | 8 |

**Sheet `Area`** - ukuran area dan lokasi sumber debu (sandblasting):

| Parameter | Value |
|---|---|
| Area_X_m | 10 |
| Area_Y_m | 10 |
| Dust_Source_X_m | 5 |
| Dust_Source_Y_m | 5 |

Contoh di atas: area 10 x 10 m, sumber debu di tengah, empat alat di sudut-sudut.
Alat **boleh ditaruh di posisi bebas** (tidak harus membentuk kotak), misalnya Unit 04 hanya 1 m dari Unit 02.

Setelah selesai: **Simpan (Ctrl+S) dan TUTUP Excel** sebelum melanjutkan.

---

## 6. Hasil

Hasil ada di `data/plot/plot_<rentang waktu>/`:

| File | Isi |
|---|---|
| `dust_map_2d.svg` | Peta 2D lengkap dengan kontur, posisi alat, dan perkiraan di sumber |
| `dust_map_3d.svg` | Permukaan 3D |
| `dust_readings_3d_lines.svg` | Grafik debu tiap alat terhadap waktu |

File `.svg` dibuka dengan **browser** (Chrome, Firefox, Edge) dan bisa dimasukkan ke Word/PowerPoint
(Insert > Pictures) atau dibuka di Inkscape. Tidak buram saat diperbesar.

### Cara membaca peta
- Warna **biru = bersih**, **merah tua = sangat pekat**.
- Angka pada garis kontur adalah kadar debu (µg/m³).
- Peta dibuat dari **median** pembacaan tiap alat (nilai tengah selama pengukuran).

### Arti tanda dan peringatan

| Tampilan | Artinya | Yang sebaiknya dilakukan |
|---|---|---|
| `Unit 02: ≥579` (tanda **≥**) | Sensor **jenuh** (mentok di batas atas alat). Nilai sebenarnya **lebih tinggi**. | Anggap angkanya batas bawah. Pakai sensor dengan rentang ukur lebih besar bila perlu. |
| `Unit 04: 0 (no signal)` | Alat selalu membaca **tepat 0** tanpa naik-turun sama sekali. Kemungkinan **mati/rusak/kabel lepas**. | Periksa alatnya. Pilih untuk **mengeluarkannya dari perhitungan peta** saat skrip menanyakan. |
| `Dust source ≈1221 (est.)` | **Perkiraan** kadar di titik sumber, dihitung dari 4 alat. | Jangan dianggap hasil ukur; ini ekstrapolasi (lihat bagian 7). |

---

## 7. Bagaimana perkiraan di dekat sumber dihitung?

Debu makin pekat mendekati sumber dan menipis menjauh, kira-kira sebanding dengan **1 / jarak^k**.
Program menaikkan nilai ke arah sumber berdasarkan rumus ini, sehingga area dekat sumber **bisa lebih tinggi dari semua pembacaan alat**, bukan sekadar rata-rata.

- **k = 1** untuk udara tenang, naik hingga sekitar **2** bila ada angin kuat yang membawa debu searah.
- Jika alat-alat berada pada **jarak berbeda-beda** dari sumber (dan tidak jenuh), program **menghitung k dari data**.
- Jika semua alat berjarak **sama** dari sumber (misalnya di sudut area dengan sumber di tengah), k tidak bisa dihitung, sehingga dipakai **k = 1**.
  Nilai di sumber lalu hanya perkiraan kasar. Di bawah tabel ringkasan, program mencetak "sensitivity to k" (rentang jika k berbeda).

**Saran penempatan agar hasil lebih bisa dipercaya**
- Taruh alat pada jarak berbeda dari sumber, misalnya 2 m, 4 m, 6 m, dan 8 m.
- Pastikan alat tidak jenuh (jangan terlalu dekat jika pembacaan mentok di batas atas).
- Pastikan keempat alat berfungsi (tidak ada yang selalu 0).

---

## 8. Pemecahan masalah

| Masalah | Penyebab / solusi |
|---|---|
| "Python belum terpasang" | Pasang Python (bagian 3). Di Windows pastikan "Add to PATH" dicentang, lalu jalankan skrip lagi. |
| Gagal memasang kebutuhan | Periksa internet lalu coba lagi (menu 6). |
| "Tidak ada waktu rekam yang beririsan di keempat alat" | Tidak ada waktu di mana keempat alat sama-sama merekam (minimal 5 detik). Program menampilkan daftar file dan rentang waktunya. Periksa jam alat dan apakah semua alat menyala bersamaan. |
| "Tidak ada data untuk: Unit 0X" | File CSV alat tersebut belum disalin ke `data_csv`. |
| Sesi yang dipilih program bukan yang Anda maksud | Jawab `t` pada konfirmasi, lalu pilih nomor sesi lain dari daftar. |
| "File Excel ... sudah ada" | Data dengan rentang waktu sama sudah pernah digabung. Pilih **1 (Enter)** untuk memakai file lama agar koordinat aman, pilih **2** untuk membuat file Excel baru (`_2.xlsx`, dst.), atau pilih **3** (ketik `TIMPA`) jika memang ingin menimpa. |
| Skrip bilang koordinat belum terisi | Isi sel kuning, tulis sebagai **angka** (titik untuk desimal), **simpan**, dan **tutup Excel**. |
| Tidak bisa membuka Excel / file terkunci | Tutup Excel lalu coba lagi. |
| Pesan "skipped bad row(s)" | Ada baris CSV yang rusak (biasanya baris terakhir karena listrik mati). Baris itu dilewati, tidak masalah. |
| Plot SVG tidak terbuka dengan klik dua kali | Klik kanan > Open with > browser (Chrome/Firefox/Edge). |

---

## 9. Pemakaian lanjutan (opsional)

Bagi yang terbiasa dengan terminal (di Windows, ganti `.venv/bin/python` dengan `.venv\Scripts\python.exe`):

```bash
# Gabung CSV (otomatis memilih sesi terbaru dan meminta konfirmasi)
.venv/bin/python build_readings.py data_csv --output-dir hasil

# Buat plot
.venv/bin/python main.py --workbook hasil/<file>.xlsx --coordinates excel --output-dir hasil/plot_saya
```

Opsi tambahan untuk `build_readings.py`:

| Opsi | Fungsi |
|---|---|
| `--yes` | Langsung pakai sesi terbaru tanpa bertanya (cocok untuk otomatisasi) |
| `--all-files` | Matikan pemilihan sesi; pakai semua file apa adanya |
| `--new-copy` | Buat file Excel baru bernomor urut (`_2.xlsx`, `_3.xlsx`, ...) jika file sudah ada |
| `--overwrite` | Timpa file Excel yang sudah ada (koordinat yang sudah diisi akan hilang) |

Opsi tambahan untuk `main.py`:

| Opsi | Fungsi |
|---|---|
| `--exclude-units "Unit 04"` | Keluarkan alat yang rusak dari perhitungan peta |
| `--decay-exponent 1.5` | Tetapkan sendiri nilai k (≈1 udara tenang, hingga ≈2 saat berangin) |
| `--core-radius 1.0` | Radius (m) di sekitar sumber yang menjaga puncak tidak tak hingga |
| `--grid-cells 60` | Kehalusan peta (2 sampai 200) |

---

## 10. Kontak

Program ini dibuat oleh **Orbit Agency Studio**.

- Email : fighisurya@gmail.com
- WhatsApp / telepon : +6282193216142

Jika ada pertanyaan, kendala, atau ingin menyesuaikan program untuk kebutuhan lain, silakan hubungi kontak di atas.
