#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pemandu interaktif Automation Plot (Olah CSV -> Excel -> Peta & Grafik).

Menggunakan tampilan & navigasi TUI yang sama dengan Orbit Dust Monitor Tool,
serta folder data terpusat di root proyek:
  - data/csv_data/  : salinan file CSV dari kartu SD
  - data/excel/     : file Excel gabungan & koordinat
  - data/plot/      : hasil plot SVG (peta 2D, 3D, dan grafik waktu)
"""

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
SCRIPT_DIR = APP_DIR.parent
ROOT_DIR = SCRIPT_DIR.parent
DATA_DIR = ROOT_DIR / "data"
CSV_DIR = DATA_DIR / "csv_data"
EXCEL_DIR = DATA_DIR / "excel"
PLOT_DIR = DATA_DIR / "plot"
VENV_DIR = APP_DIR / ".venv"
CAL_DIR = SCRIPT_DIR / "calibration_and_upload"
if str(CAL_DIR) not in sys.path:
    sys.path.insert(0, str(CAL_DIR))
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import orbit_dust_tool as ui  # noqa: E402
import import_sdcard  # noqa: E402

COORDINATE_ASCII_LINES = [
    "  Y (meter) - arah ATAS",
    "  ^",
    "  |  (0, Area_Y)                  (Area_X, Area_Y)",
    "  +--------------------------------------+",
    "  |    [Unit 03]            [Unit 04]    |",
    "  |               X Sumber               |",
    "  |    [Unit 01]            [Unit 02]    |",
    "  +--------------------------------------+---> X (meter) - arah KANAN",
    "(0, 0) Pojok kiri-bawah           (Area_X, 0)",
]

_READY_PY = None


def ensure_dirs():
    for d in (CSV_DIR, EXCEL_DIR, PLOT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def open_path(target: Path):
    try:
        if os.name == "nt":
            os.startfile(str(target))
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(
                ["xdg-open", str(target)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        ui.warn(f"Tidak bisa membuka otomatis. Buka manual: {target}")


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def ensure_venv(force: bool = False):
    global _READY_PY
    if _READY_PY and not force:
        return _READY_PY

    py = venv_python()
    if not py.is_file():
        with ui.Spinner("Menyiapkan lingkungan Python khusus plot (.venv)") as sp:
            rc = subprocess.call(
                [sys.executable, "-m", "venv", str(VENV_DIR)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            sp.good = rc == 0 and py.is_file()
        if not py.is_file():
            shutil.rmtree(VENV_DIR, ignore_errors=True)
            ui.fail("Gagal membuat lingkungan Python (.venv).")
            if platform.system() == "Linux":
                ui.hint("Di Ubuntu/Debian jalankan: sudo apt install python3-venv")
            return None

    check = subprocess.call(
        [str(py), "-c", "import openpyxl, matplotlib, numpy"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if check != 0:
        ui.info("Memasang kebutuhan program (openpyxl, matplotlib, numpy). Butuh internet, harap tunggu...")
        rc = subprocess.call([str(py), "-m", "pip", "install", "openpyxl", "matplotlib", "numpy"])
        if rc != 0:
            ui.fail("Pemasangan gagal. Periksa koneksi internet, lalu coba lagi.")
            return None

    ui.ok("Python dan semua kebutuhan plot sudah siap.")
    _READY_PY = py
    return py


def latest_workbooks():
    return sorted(
        EXCEL_DIR.glob("dust_monitoring_*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def step_merge() -> bool:
    ui.short_header("Automation Plot · Langkah 1 · Gabung CSV")
    py = ensure_venv()
    if not py:
        ui.pause()
        return False

    print()
    print(ui.box([
        "Salin file CSV dari kartu SD keempat alat (mis. U1120701.CSV .. U4120701.CSV)",
        f"ke folder: {ui.paint(str(CSV_DIR), 'cyan')}",
        "File lama boleh tetap di sana; program memilih sesi terbaru yang beririsan.",
    ], "Sumber data CSV", "cyan"))
    print()

    while True:
        entered = ui.ask("Folder CSV (Enter = pakai data/csv_data)", "").strip('"').strip("'")
        src = Path(entered).expanduser() if entered else CSV_DIR
        if not src.is_dir():
            ui.fail(f"Folder tidak ditemukan: {src}")
            continue
        csvs = sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() == ".csv")
        if not csvs:
            ui.warn(f"Belum ada file .csv di: {src}")
            if src == CSV_DIR:
                c = ui.choose(
                    "Belum ada file CSV, pilih aksi",
                    [
                        ("Impor otomatis dari kartu SD", "deteksi kartu SD & salin ke data/csv_data/"),
                        ("Buka folder data/csv_data", "salin manual lewat file manager"),
                    ],
                    default=1,
                    allow_back=True,
                )
                if c < 0:
                    return False
                if c == 0:
                    import_sdcard.run_import_menu()
                    continue
                open_path(CSV_DIR)
                ui.pause("Salin file CSV ke folder yang terbuka, lalu tekan Enter")
            continue
        ui.ok(f"Ditemukan {len(csvs)} file CSV:")
        for f in csvs[:12]:
            ui.info(f.name)
        if len(csvs) > 12:
            ui.hint(f"... dan {len(csvs) - 12} file lainnya")
        print()
        if ui.confirm("Pakai file-file ini?"):
            break

    print()
    ui.info("Menggabungkan data (mencari sesi terbaru yang beririsan di keempat alat)...")
    rc = subprocess.call([str(py), str(APP_DIR / "build_readings.py"), str(src), "--output-dir", str(EXCEL_DIR)])
    if rc == 4:
        ui.warn("Dibatalkan.")
        ui.pause()
        return False
    if rc != 0:
        ui.fail("Penggabungan gagal. Baca pesan di atas (pastikan 4 alat punya waktu rekam yang beririsan).")
        ui.pause()
        return False

    wbs = latest_workbooks()
    if not wbs:
        ui.fail(f"File Excel tidak ditemukan di {EXCEL_DIR}")
        ui.pause()
        return False

    newest = wbs[0]
    print()
    print(ui.box([
        f"File Excel siap: {ui.paint(newest.name, 'green', bold=True)}",
        "Isi sel KUNING pada sheet 'Sensors' (X_m, Y_m) dan 'Area' (ukuran & sumber).",
        "Gunakan TITIK untuk desimal (contoh 2.5). Simpan (Ctrl+S) lalu TUTUP Excel.",
    ], "Langkah berikutnya", "green"))
    print()
    print(ui.box(COORDINATE_ASCII_LINES, "Panduan arah koordinat", "accent"))
    print()
    if ui.confirm("Buka file Excel sekarang?"):
        open_path(newest)
    return True


def pick_workbook():
    wbs = latest_workbooks()
    if not wbs:
        ui.fail(f"Belum ada file Excel di {EXCEL_DIR}. Jalankan Langkah 1 dulu.")
        ui.pause()
        return None
    if len(wbs) == 1:
        return wbs[0]
    opts = [(wb.name, "paling baru" if i == 0 else "") for i, wb in enumerate(wbs)]
    idx = ui.choose("Pilih file Excel (terbaru di atas)", opts, default=1, allow_back=True)
    if idx < 0:
        return None
    return wbs[idx]


def step_plot() -> bool:
    ui.short_header("Automation Plot · Langkah 2 · Buat Peta & Grafik")
    py = ensure_venv()
    if not py:
        ui.pause()
        return False
    wb = pick_workbook()
    if not wb:
        return False
    ui.info(f"File Excel: {ui.paint(wb.name, 'cyan', bold=True)}")
    print()
    while subprocess.call([str(py), str(APP_DIR / "cek_koordinat.py"), str(wb)]) != 0:
        print()
        ui.warn("Perbaiki isian di Excel, simpan (Ctrl+S), lalu TUTUP Excel.")
        print()
        print(ui.box(COORDINATE_ASCII_LINES, "Panduan arah koordinat", "accent"))
        print()
        if ui.confirm("Buka file Excel sekarang?"):
            open_path(wb)
        if not ui.confirm("Sudah selesai & Excel ditutup? Periksa ulang sekarang"):
            return False

    print()
    ui.hint("Apakah ada alat yang rusak / tidak mengeluarkan sinyal (selalu 0)?")
    ui.hint("Alat tersebut bisa dikeluarkan dari perhitungan peta (grafik waktu tetap menampilkannya).")
    exclude_args = []
    while True:
        raw = ui.ask("Nomor alat yang dikeluarkan, mis. '4' atau '3 4' (Enter = tidak ada)", "")
        if not raw:
            break
        parts = raw.split()
        if all(p in ("1", "2", "3", "4") for p in parts):
            exclude_args = ["--exclude-units"] + [f"Unit 0{p}" for p in parts]
            break
        ui.warn("Hanya boleh angka 1 sampai 4.")

    print()
    stat_opts = [
        ("median  " + ui.paint("(disarankan)", "green"), "nilai tengah - tahan lonjakan sesaat / outlier"),
        ("mean (rata-rata)", "cocok untuk analisis paparan total / K3 (TWA)"),
        ("max (puncak)", "menampilkan skenario terburuk saat puncak debu"),
    ]
    stat_idx = ui.choose("Pilih metode statistik peta kontur", stat_opts, default=1)
    statistic = ("median", "mean", "max")[stat_idx]

    print()
    win_opts = [
        ("Keseluruhan data", "1 set peta kontur 2D & permukaan 3D dari seluruh sesi"),
        ("Per 1 menit", "membuat peta kontur terpisah untuk setiap segmen 1 menit"),
        ("Per 5 menit", "membuat peta kontur terpisah untuk setiap segmen 5 menit"),
        ("Per 10 menit", "membuat peta kontur terpisah untuk setiap segmen 10 menit"),
    ]
    win_idx = ui.choose("Pilih interval waktu pembuatan peta", win_opts, default=1)
    window_minutes = (0, 1, 5, 10)[win_idx]

    stem = wb.stem.replace("dust_monitoring_", "")
    suffix_parts = [f"plot_{stem}"]
    if statistic != "median":
        suffix_parts.append(statistic)
    if window_minutes > 0:
        suffix_parts.append(f"{window_minutes}m")
    out_dir = PLOT_DIR / "_".join(suffix_parts)
    print()
    ui.info("Membuat peta 2D, permukaan 3D, dan grafik waktu 3D...")
    cmd = [
        str(py), str(APP_DIR / "main.py"),
        "--workbook", str(wb),
        "--coordinates", "excel",
        "--output-dir", str(out_dir),
        "--statistic", statistic,
        "--window-minutes", str(window_minutes),
        *exclude_args,
    ]
    if subprocess.call(cmd) != 0:
        ui.fail("Pembuatan plot gagal. Baca pesan di atas.")
        ui.pause()
        return False

    svgs = sorted(p.name for p in out_dir.glob("*.svg"))
    print()
    print(ui.box([
        f"Folder hasil: {ui.paint(str(out_dir), 'green', bold=True)}",
        f"Total file SVG dihasilkan: {len(svgs)} file ({statistic}, "
        + (f"per {window_minutes} menit)" if window_minutes > 0 else "keseluruhan data)"),
        "  - dust_map_2d*.svg           : peta 2D berkontur",
        "  - dust_map_3d*.svg           : permukaan 3D",
        "  - dust_readings_3d_lines.svg : grafik 3D terhadap waktu",
        "Tanda '>=' pada plot = sensor jenuh (nilai asli lebih tinggi).",
    ], "Plot selesai", "green"))
    print()
    if ui.confirm("Buka folder hasil plot sekarang?"):
        open_path(out_dir)
    ui.pause()
    return True


def step_guided():
    if not step_merge():
        return
    print()
    ui.pause("Setelah Excel diisi, disimpan, dan DITUTUP, tekan Enter untuk membuat plot")
    step_plot()


def plot_status_line():
    n_csv = (
        sum(1 for p in CSV_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".csv")
        if CSV_DIR.is_dir()
        else 0
    )
    n_xls = len(list(EXCEL_DIR.glob("dust_monitoring_*.xlsx"))) if EXCEL_DIR.is_dir() else 0
    n_plt = len([p for p in PLOT_DIR.iterdir() if p.is_dir()]) if PLOT_DIR.is_dir() else 0
    return (
        ui.paint("CSV: ", "muted") + ui.paint(f"{n_csv} file", "cyan")
        + ui.paint("   Excel: ", "muted") + ui.paint(f"{n_xls} file", "white")
        + ui.paint("   Plot: ", "muted") + ui.paint(f"{n_plt} folder", "green")
    )


def run_plot_menu():
    ensure_dirs()
    while True:
        ui.short_header("Automation Plot · Olah Data & Grafik")
        print("  " + plot_status_line())
        print()
        items = [
            ("Panduan lengkap  " + ui.paint("(disarankan)", "green"), "gabung CSV -> isi koordinat Excel -> buat plot"),
            ("Impor CSV dari Kartu SD", "deteksi kartu SD & salin otomatis ke data/csv_data/"),
            ("Gabungkan CSV menjadi Excel", "simpan ke data/excel/"),
            ("Buat plot dari Excel yang sudah diisi", "simpan ke data/plot/"),
            ("Buka folder data/csv_data", "tempat file CSV dari kartu SD"),
            ("Buka folder data/excel", "file Excel hasil penggabungan"),
            ("Buka folder data/plot", "hasil peta 2D/3D & grafik (.svg)"),
            ("Periksa / pasang kebutuhan program", "openpyxl, matplotlib, numpy"),
        ]
        idx = ui.choose("Menu Automation Plot", items, default=1, allow_back=True, back_label="Kembali ke menu utama")
        try:
            if idx < 0:
                return
            if idx == 0:
                step_guided()
            elif idx == 1:
                import_sdcard.run_import_menu()
            elif idx == 2:
                step_merge()
                ui.pause()
            elif idx == 3:
                step_plot()
            elif idx == 4:
                open_path(CSV_DIR)
            elif idx == 5:
                open_path(EXCEL_DIR)
            elif idx == 6:
                open_path(PLOT_DIR)
            elif idx == 7:
                ui.short_header("Persiapan kebutuhan plot")
                ensure_venv(force=True)
                print()
                ui.pause()
        except KeyboardInterrupt:
            print()
            ui.warn("Dibatalkan. Kembali ke menu.")


def main():
    ui._enable_ansi()
    try:
        run_plot_menu()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
