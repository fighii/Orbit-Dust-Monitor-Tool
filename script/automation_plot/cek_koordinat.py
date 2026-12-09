#!/usr/bin/env python3
"""Cek apakah sheet Sensors dan Area di file Excel sudah terisi dengan benar.

Dipakai oleh plot_cli.py sebelum membuat plot,
supaya pengguna mendapat pesan yang jelas (bukan pesan error teknis).
Kode keluar: 0 = siap, 1 = ada yang perlu diperbaiki.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from openpyxl import load_workbook

UNITS = ("Unit 01", "Unit 02", "Unit 03", "Unit 04")
AREA_KEYS = ("Area_X_m", "Area_Y_m", "Dust_Source_X_m", "Dust_Source_Y_m")


def as_number(value):
    """Return a float, or None when the cell is empty or not a plain number."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def read_table(sheet):
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return {}, []
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    return {name: index for index, name in enumerate(headers) if name}, rows[1:]


def main() -> int:
    if len(sys.argv) < 2:
        print("Pemakaian: python cek_koordinat.py <file.xlsx>")
        return 1
    path = Path(sys.argv[1])
    try:
        workbook = load_workbook(path, data_only=True, read_only=True)
    except Exception as error:  # noqa: BLE001 - friendly message for any open failure
        print(f"  Tidak bisa membuka file Excel: {error}")
        print("  Pastikan file Excel sudah DITUTUP dan tidak rusak.")
        return 1

    problems: list[str] = []
    positions: dict[str, tuple[float, float]] = {}
    settings: dict[str, float] = {}
    try:
        if "Sensors" not in workbook.sheetnames or "Area" not in workbook.sheetnames:
            print("  Sheet 'Sensors' atau 'Area' tidak ditemukan. Buat ulang file dengan langkah 1.")
            return 1

        columns, rows = read_table(workbook["Sensors"])
        if "Monitor_ID" not in columns:
            problems.append("Sheet Sensors: kolom header 'Monitor_ID' tidak ditemukan.")
        else:
            id_col = columns["Monitor_ID"]
            for row in rows:
                if not row or id_col >= len(row) or row[id_col] is None:
                    continue
                unit = str(row[id_col]).strip()
                x = as_number(row[columns["X_m"]]) if "X_m" in columns and columns["X_m"] < len(row) else None
                y = as_number(row[columns["Y_m"]]) if "Y_m" in columns and columns["Y_m"] < len(row) else None
                if unit in UNITS and x is not None and y is not None:
                    positions[unit] = (x, y)
            for unit in UNITS:
                if unit not in positions:
                    problems.append(
                        f"Sheet Sensors: kolom X_m dan Y_m untuk {unit} belum terisi "
                        "(isi dengan angka biasa, pakai titik untuk desimal, mis. 2.5)."
                    )

        columns, rows = read_table(workbook["Area"])
        if "Parameter" not in columns:
            problems.append("Sheet Area: kolom header 'Parameter' tidak ditemukan.")
        else:
            param_col = columns["Parameter"]
            for row in rows:
                if not row or param_col >= len(row) or row[param_col] is None:
                    continue
                key = str(row[param_col]).strip()
                value = as_number(row[columns["Value"]]) if "Value" in columns and columns["Value"] < len(row) else None
                if key in AREA_KEYS and value is not None:
                    settings[key] = value
            for key in AREA_KEYS:
                if key not in settings:
                    problems.append(f"Sheet Area: kolom Value untuk {key} belum terisi dengan angka.")
    finally:
        workbook.close()

    if not problems:
        if settings["Area_X_m"] <= 0 or settings["Area_Y_m"] <= 0:
            problems.append("Sheet Area: Area_X_m dan Area_Y_m harus lebih besar dari 0.")
        if len(set(positions.values())) != len(UNITS):
            problems.append("Sheet Sensors: dua alat tidak boleh punya koordinat yang persis sama.")

    if problems:
        print("  Ada yang perlu diperbaiki di file Excel:")
        for problem in problems:
            print(f"   - {problem}")
        return 1

    area_x, area_y = settings["Area_X_m"], settings["Area_Y_m"]
    source = (settings["Dust_Source_X_m"], settings["Dust_Source_Y_m"])
    print("  Koordinat terbaca dengan baik:")
    print(f"   Area   : {area_x:g} m x {area_y:g} m")
    print(f"   Sumber : ({source[0]:g}, {source[1]:g})")
    distances = []
    for unit in UNITS:
        x, y = positions[unit]
        distance = math.hypot(x - source[0], y - source[1])
        distances.append(distance)
        outside = "" if 0 <= x <= area_x and 0 <= y <= area_y else "   <- di LUAR area (tidak digambar)"
        print(f"   {unit}: ({x:g}, {y:g})  jarak ke sumber {distance:.2f} m{outside}")
    if max(distances) / max(min(distances), 1e-9) < 1.5:
        print("  Catatan: jarak keempat alat ke sumber hampir sama, sehingga laju penurunan debu")
        print("  tidak bisa dihitung dari data dan memakai nilai standar (k = 1).")
    if not (0 <= source[0] <= area_x and 0 <= source[1] <= area_y):
        print("  Catatan: sumber debu berada di luar area, titiknya tidak akan digambar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
