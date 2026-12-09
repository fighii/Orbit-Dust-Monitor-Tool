#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Menu utama terpadu Orbit Dust Monitor Tool.

Menyatukan tampilan dan cara kerja:
  1. Kalibrasi & Upload Program Arduino (calibration_and_upload/orbit_dust_tool.py)
  2. Impor CSV dari Kartu SD            (automation_plot/import_sdcard.py)
  3. Automation Plot (Olah Data & Plot) (automation_plot/plot_cli.py)
"""

import os
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
SCRIPT_DIR = APP_DIR.parent
ROOT_DIR = SCRIPT_DIR.parent
DATA_DIR = ROOT_DIR / "data"
CSV_DIR = DATA_DIR / "csv_data"
EXCEL_DIR = DATA_DIR / "excel"
PLOT_DIR = DATA_DIR / "plot"
CAL_DIR = SCRIPT_DIR / "calibration_and_upload"

for p in (str(CAL_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import orbit_dust_tool as cal_tool  # noqa: E402
import import_sdcard  # noqa: E402
import plot_cli  # noqa: E402


def ensure_data_dirs():
    for d in (CSV_DIR, EXCEL_DIR, PLOT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def root_status_line():
    n_csv = len([p for p in CSV_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".csv"]) if CSV_DIR.is_dir() else 0
    n_xls = len(list(EXCEL_DIR.glob("dust_monitoring_*.xlsx"))) if EXCEL_DIR.is_dir() else 0
    n_plt = len([p for p in PLOT_DIR.iterdir() if p.is_dir()]) if PLOT_DIR.is_dir() else 0
    cli_ok = cal_tool.cli_path() and cal_tool.settings().get("setup_done")
    cli_txt = cal_tool.paint("✔ siap", "green") if cli_ok else cal_tool.paint("✖ perlu Persiapan", "amber")
    return (
        cal_tool.paint("Arduino CLI: ", "muted") + cli_txt
        + cal_tool.paint("   CSV: ", "muted") + cal_tool.paint(str(n_csv), "cyan")
        + cal_tool.paint("   Excel: ", "muted") + cal_tool.paint(str(n_xls), "white")
        + cal_tool.paint("   Plot: ", "muted") + cal_tool.paint(str(n_plt), "green")
    )


def main():
    cal_tool._enable_ansi()
    ensure_data_dirs()
    for d in (cal_tool.DATA_DIR, cal_tool.LOG_DIR, cal_tool.WORK_DIR, cal_tool.OUT_DIR):
        os.makedirs(d, exist_ok=True)

    first = True
    while True:
        if first or cal_tool.term_size()[1] >= 42:
            cal_tool.full_header(root_status_line())
        else:
            cal_tool.short_header("Menu utama")
            print("  " + root_status_line())
            print()
        first = False

        items = [
            ("Kalibrasi & Upload Program Arduino", "persiapan alat, kalibrasi sensor, upload unit 01-04, monitor langsung"),
            ("Impor CSV dari Kartu SD", "deteksi kartu SD & salin otomatis ke data/csv_data/"),
            ("Automation Plot (Olah Data & Grafik)", "gabung CSV -> isi koordinat Excel -> peta 2D/3D & grafik waktu"),
            ("Buka folder data", "lihat data/csv_data, data/excel, dan data/plot"),
        ]
        idx = cal_tool.choose("Menu utama", items, default=1, allow_back=True, back_label="Keluar")
        try:
            if idx < 0:
                print()
                wm = cal_tool.paint(cal_tool.WATERMARK_SHORT, "muted") if cal_tool.WATERMARK_SHORT else ""
                print("  " + cal_tool.paint("Terima kasih. ", "white") + wm)
                print()
                return
            if idx == 0:
                cal_tool.main_menu()
            elif idx == 1:
                import_sdcard.run_import_menu()
            elif idx == 2:
                plot_cli.run_plot_menu()
            elif idx == 3:
                cal_tool.open_folder(str(DATA_DIR))
        except KeyboardInterrupt:
            print()
            cal_tool.warn("Dibatalkan. Kembali ke menu utama.")
            time.sleep(0.8)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
