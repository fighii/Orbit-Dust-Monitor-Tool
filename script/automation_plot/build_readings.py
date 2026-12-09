#!/usr/bin/env python3
"""Merge SD-card CSV logs from the four dust monitors into one aligned workbook.

Only timestamps that exist for ALL four units are kept, so every row of the
Readings sheet is a truly simultaneous measurement. The output is named
dust_monitoring_<first timestamp>_<last timestamp>.xlsx and also contains empty
Sensors and Area sheets, ready for the site coordinates to be typed in before
the file is passed to main.py.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

UNIT_IDS = ("Unit 01", "Unit 02", "Unit 03", "Unit 04")
ROOT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DEFAULT_CSV_DIR = ROOT_DATA_DIR / "csv_data"
DEFAULT_EXCEL_DIR = ROOT_DATA_DIR / "excel"
TIMESTAMP_COLUMN = "Timestamp_ISO8601"
UNIT_COLUMN = "Monitor_ID"
VALUE_COLUMN = "DustDensity_ug_m3"
REQUIRED_COLUMNS = {TIMESTAMP_COLUMN, UNIT_COLUMN, VALUE_COLUMN}
FILENAME_STAMP = "%Y%m%dT%H%M%S"
MAX_SKIP_EXAMPLES = 3
MERGE_GAP_SECONDS = 5      # restart gaps up to this size count as one continuous recording
MIN_OVERLAP_SECONDS = 5    # shorter overlaps between the four units are not a real session
EXIT_ERROR, EXIT_OUTPUT_EXISTS, EXIT_CANCELLED = 2, 3, 4

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="4472C4")
FILL_IN = PatternFill("solid", fgColor="FFF2CC")
MONO_FONT = Font(name="Consolas", size=10)

COORDINATE_ASCII_GUIDE = (
    "  Y (meter) - arah ATAS",
    "  ^",
    "  |  (0, Area_Y)                  (Area_X, Area_Y)",
    "  +--------------------------------------+",
    "  |                                      |",
    "  |    [Unit 03]            [Unit 04]    |",
    "  |    (2, 8)                (8, 8)      |",
    "  |                                      |",
    "  |               X Sumber               |",
    "  |                (5, 5)                |",
    "  |                                      |",
    "  |    [Unit 01]            [Unit 02]    |",
    "  |    (2, 2)                (8, 2)      |",
    "  |                                      |",
    "  +--------------------------------------+---> X (meter) - arah KANAN",
    "(0, 0)                                (Area_X, 0)",
    "Pojok kiri-bawah",
)


def reading_column_name(unit_id: str) -> str:
    """Header used in the Readings sheet. main.py expects exactly this text."""
    return f"{unit_id} Dust Density (ug/m3)"


def parse_timestamp(text: str) -> datetime:
    """Parse an ISO-8601 timestamp, dropping time zone and sub-second part."""
    return datetime.fromisoformat(text).replace(tzinfo=None, microsecond=0)


def collect_csv_paths(inputs: list[Path]) -> list[Path]:
    paths: list[Path] = []
    for item in inputs:
        item = item.expanduser()
        if item.is_dir():
            found = sorted(
                path for path in item.iterdir()
                if path.is_file() and path.suffix.lower() == ".csv"
            )
            if not found:
                raise ValueError(f"No .csv files in folder: {item}")
            paths.extend(found)
        elif item.is_file():
            paths.append(item)
        else:
            raise ValueError(f"Input does not exist: {item}")
    return paths


def read_csv_file(
    path: Path, collected: dict[str, dict[datetime, list[float]]]
) -> int:
    """Add the valid rows of one CSV to `collected`; return the valid row count.

    A power cut often leaves a half-written last line on the SD card, so bad rows
    are skipped (and reported) instead of aborting the whole run.
    """
    skipped: list[tuple[int, str]] = []
    valid = 0
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        headers = [name.strip() for name in (reader.fieldnames or [])]
        missing = REQUIRED_COLUMNS.difference(headers)
        if missing:
            raise ValueError(f"{path.name}: missing columns: {', '.join(sorted(missing))}")
        reader.fieldnames = headers
        for line_number, row in enumerate(reader, start=2):
            if not any((value or "").strip() for key, value in row.items() if key):
                continue
            if None in row or any(row.get(name) is None for name in REQUIRED_COLUMNS):
                skipped.append((line_number, "incomplete row"))
                continue
            unit_id = row[UNIT_COLUMN].strip()
            if unit_id not in UNIT_IDS:
                skipped.append((line_number, f"unknown Monitor_ID '{unit_id}'"))
                continue
            try:
                timestamp = parse_timestamp(row[TIMESTAMP_COLUMN].strip())
            except ValueError:
                skipped.append((line_number, "invalid timestamp"))
                continue
            try:
                value = float(row[VALUE_COLUMN])
            except ValueError:
                skipped.append((line_number, "invalid dust value"))
                continue
            if not math.isfinite(value) or value < 0:
                skipped.append((line_number, f"dust value {value:g} is not finite/non-negative"))
                continue
            collected[unit_id][timestamp].append(value)
            valid += 1
    if skipped:
        examples = "; ".join(
            f"line {number}: {reason}" for number, reason in skipped[:MAX_SKIP_EXAMPLES]
        )
        more = "" if len(skipped) <= MAX_SKIP_EXAMPLES else ", ..."
        print(f"  WARNING {path.name}: skipped {len(skipped)} bad row(s) ({examples}{more})")
    return valid


class OutputExists(ValueError):
    """The target workbook already exists and --overwrite was not given."""


class Cancelled(Exception):
    """The user declined to continue at a confirmation prompt."""


@dataclass(frozen=True)
class FileSpan:
    """Time range covered by one unit inside one CSV file."""

    path: Path
    unit_id: str
    start: datetime
    end: datetime


Interval = tuple[datetime, datetime]


def scan_csv_file(path: Path) -> list[FileSpan]:
    """Return the time range per unit found in a CSV (empty if it is not a logger file)."""
    spans: dict[str, Interval] = {}
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            headers = [name.strip() for name in (reader.fieldnames or [])]
            if REQUIRED_COLUMNS.difference(headers):
                return []
            reader.fieldnames = headers
            for row in reader:
                if None in row or any(row.get(name) is None for name in REQUIRED_COLUMNS):
                    continue
                unit_id = row[UNIT_COLUMN].strip()
                if unit_id not in UNIT_IDS:
                    continue
                try:
                    timestamp = parse_timestamp(row[TIMESTAMP_COLUMN].strip())
                    value = float(row[VALUE_COLUMN])
                except ValueError:
                    continue
                if not math.isfinite(value) or value < 0:
                    continue
                low, high = spans.get(unit_id, (timestamp, timestamp))
                spans[unit_id] = (min(low, timestamp), max(high, timestamp))
    except (UnicodeDecodeError, csv.Error):
        return []
    return [FileSpan(path, unit_id, low, high) for unit_id, (low, high) in spans.items()]


def merge_intervals(intervals: list[Interval]) -> list[Interval]:
    """Merge overlapping intervals and those separated by a very short restart gap."""
    merged: list[Interval] = []
    gap = timedelta(seconds=MERGE_GAP_SECONDS)
    for start, end in sorted(intervals):
        if merged and start - merged[-1][1] <= gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def intersect_intervals(first: list[Interval], second: list[Interval]) -> list[Interval]:
    result: list[Interval] = []
    i = j = 0
    while i < len(first) and j < len(second):
        start = max(first[i][0], second[j][0])
        end = min(first[i][1], second[j][1])
        if start <= end:
            result.append((start, end))
        if first[i][1] < second[j][1]:
            i += 1
        else:
            j += 1
    return result


def _clock(value: datetime, reference: datetime | None = None) -> str:
    if reference is not None and value.date() == reference.date():
        return f"{value:%H:%M:%S}"
    return f"{value:%Y-%m-%d %H:%M:%S}"


def _describe_session(session: Interval) -> str:
    seconds = int((session[1] - session[0]).total_seconds()) + 1
    return f"{_clock(session[0])} sampai {_clock(session[1], session[0])} ({seconds} detik)"


def discover_sessions(
    csv_paths: list[Path],
) -> tuple[list[FileSpan], list[Interval], list[Path]]:
    """Scan CSVs and return (valid_spans, overlapping_sessions_newest_first, skipped_non_logger)."""
    spans: list[FileSpan] = []
    skipped: list[Path] = []
    for path in csv_paths:
        found = scan_csv_file(path)
        if not found:
            skipped.append(path)
        spans.extend(found)
    by_unit = {unit_id: [s for s in spans if s.unit_id == unit_id] for unit_id in UNIT_IDS}
    missing = [unit_id for unit_id, items in by_unit.items() if not items]
    if missing:
        raise ValueError(f"Tidak ada data untuk: {', '.join(missing)}. Salin file CSV alat tersebut dulu.")

    coverage = {
        unit_id: merge_intervals([(s.start, s.end) for s in items])
        for unit_id, items in by_unit.items()
    }
    common = coverage[UNIT_IDS[0]]
    for unit_id in UNIT_IDS[1:]:
        common = intersect_intervals(common, coverage[unit_id])
    sessions = sorted(
        (iv for iv in common if (iv[1] - iv[0]).total_seconds() >= MIN_OVERLAP_SECONDS),
        key=lambda iv: iv[1],
        reverse=True,
    )
    if not sessions:
        lines = []
        for unit_id in UNIT_IDS:
            for item in sorted(by_unit[unit_id], key=lambda s: s.start):
                lines.append(
                    f"  {unit_id}: {item.path.name}  ({item.start:%Y-%m-%d %H:%M:%S} -> {item.end:%Y-%m-%d %H:%M:%S})"
                )
        raise ValueError(
            "Tidak ada waktu rekam yang beririsan di keempat alat, jadi tidak ada yang bisa disejajarkan.\n"
            + "\n".join(lines)
            + "\nPeriksa apakah keempat alat menyala bersamaan dan jam alat sudah benar."
        )
    return spans, sessions, skipped


def files_for_session(spans: list[FileSpan], session: Interval) -> list[FileSpan]:
    """Return FileSpans overlapping *session*, sorted by unit and start time."""
    return sorted(
        (s for s in spans if s.start <= session[1] and s.end >= session[0]),
        key=lambda s: (s.unit_id, s.start),
    )


def describe_sessions_json(inputs: list[Path]) -> dict:
    """Return structured session metadata (dates, overlap timestamps, per-file spans) for GUI."""
    csv_paths = collect_csv_paths(inputs)
    spans, sessions, skipped = discover_sessions(csv_paths)
    items = []
    for idx, session in enumerate(sessions, start=1):
        start, end = session
        date_label = (
            f"{start:%Y-%m-%d}"
            if start.date() == end.date()
            else f"{start:%Y-%m-%d} .. {end:%Y-%m-%d}"
        )
        chosen = files_for_session(spans, session)
        items.append(
            {
                "index": idx,
                "date": date_label,
                "start": f"{start:%Y-%m-%d %H:%M:%S}",
                "end": f"{end:%Y-%m-%d %H:%M:%S}",
                "time_range": f"{_clock(start)} - {_clock(end, start)}",
                "duration_s": int((end - start).total_seconds()) + 1,
                "files": [
                    {
                        "unit_id": s.unit_id,
                        "name": s.path.name,
                        "start": f"{s.start:%Y-%m-%d %H:%M:%S}",
                        "end": f"{s.end:%Y-%m-%d %H:%M:%S}",
                        "overlap_start": f"{max(s.start, start):%Y-%m-%d %H:%M:%S}",
                        "overlap_end": f"{min(s.end, end):%Y-%m-%d %H:%M:%S}",
                    }
                    for s in chosen
                ],
            }
        )
    return {
        "sessions": items,
        "skipped": [p.name for p in skipped],
        "total_csvs": len(csv_paths),
    }


def select_session_files(
    csv_paths: list[Path],
    assume_yes: bool,
    session_index: int | None = None,
) -> tuple[list[Path], Interval | None]:
    """Pick the newest recording period that all four units share, then confirm it.

    Works even when the folder holds many old files: only files that overlap the
    chosen period are used, and only that period is kept. Returns the files and
    the time window (None = no filtering, i.e. the user chose to use every file).
    """
    spans, sessions, skipped = discover_sessions(csv_paths)
    for path in skipped:
        print(f"  Dilewati (bukan file logger debu): {path.name}")

    if session_index is not None:
        if session_index == 0:
            return sorted({s.path for s in spans}), None
        if not 1 <= session_index <= len(sessions):
            raise ValueError(f"Nomor sesi tidak valid: {session_index} (tersedia 1..{len(sessions)})")
        chosen = files_for_session(spans, sessions[session_index - 1])
        return sorted({s.path for s in chosen}), sessions[session_index - 1]

    index = 0
    while True:
        session = sessions[index]
        chosen = files_for_session(spans, session)
        used = {s.path for s in chosen}
        print()
        print("Sesi pengukuran " + ("TERBARU" if index == 0 else f"nomor {index + 1}")
              + " yang beririsan di keempat alat:")
        print(f"  Waktu irisan : {_describe_session(session)}")
        print("  File yang dipakai:")
        for item in chosen:
            print(f"    {item.unit_id}  {item.path.name}  "
                  f"({_clock(item.start)} -> {_clock(item.end, item.start)})")
        unused = [path.name for path in csv_paths if path not in used]
        if unused:
            shown = ", ".join(unused[:5]) + (", ..." if len(unused) > 5 else "")
            print(f"  File lain yang diabaikan ({len(unused)}): {shown}")
        if assume_yes:
            return sorted(used), session
        answer = input("Pakai file-file ini? [y = ya, t = tidak / pilih sesi lain] (Enter = ya): ").strip().lower()
        if answer in ("", "y", "ya"):
            return sorted(used), session
        if answer not in ("t", "tidak", "n"):
            print("  Ketik y atau t.")
            continue
        print("\nSesi yang beririsan di keempat alat (terbaru di atas):")
        for number, item in enumerate(sessions, start=1):
            print(f"  {number}) {_describe_session(item)}")
        print("  0) Pakai SEMUA file di folder tanpa penyaringan")
        choice = input("Ketik nomor sesi, 0 untuk semua file, atau B untuk batal: ").strip().lower()
        if choice in ("b", "batal"):
            raise Cancelled()
        if choice == "0":
            return sorted({s.path for s in spans}), None
        if choice.isdigit() and 1 <= int(choice) <= len(sessions):
            index = int(choice) - 1
        else:
            print("  Pilihan tidak valid.")


def find_common_timestamps(
    series: dict[str, dict[datetime, float]],
) -> list[datetime]:
    common = set.intersection(*(set(values) for values in series.values()))
    if not common:
        ranges = "\n".join(
            f"  {unit_id}: "
            + (
                f"{min(series[unit_id]):%Y-%m-%d %H:%M:%S} -> "
                f"{max(series[unit_id]):%Y-%m-%d %H:%M:%S}"
                if series[unit_id]
                else "(no samples in selected window)"
            )
            for unit_id in UNIT_IDS
        )
        raise ValueError(
            "The four units share no common timestamp, so there is nothing to align.\n"
            f"Recorded ranges:\n{ranges}\n"
            "Check that the units were running at the same time and that their "
            "clocks were set correctly."
        )
    return sorted(common)


def describe_gaps(timestamps: list[datetime]) -> str:
    if len(timestamps) < 2:
        return "single timestamp"
    steps = [(b - a).total_seconds() for a, b in zip(timestamps, timestamps[1:])]
    typical = median(steps)
    gaps = sum(1 for step in steps if step > 1.5 * typical)
    text = f"typical interval {typical:g} s"
    if gaps:
        text += f", {gaps} gap(s) where some units had no reading"
    return text


def write_workbook(
    path: Path, timestamps: list[datetime], series: dict[str, dict[datetime, float]]
) -> None:
    workbook = Workbook()

    instructions = workbook.active
    instructions.title = "Instructions"
    lines = (
        "Panduan Pengisian Koordinat - Dust Monitoring Workbook",
        f"Data Readings: {len(timestamps)} detik yang beririsan di keempat alat "
        f"({timestamps[0]:%Y-%m-%d %H:%M:%S} sampai {timestamps[-1]:%Y-%m-%d %H:%M:%S}).",
        "",
        "LANGKAH YANG PERLU DILAKUKAN:",
        "1. Buka sheet 'Sensors' lalu isi sel KUNING (X_m dan Y_m posisi tiap alat, dalam meter).",
        "2. Buka sheet 'Area' lalu isi sel KUNING (ukuran area Area_X_m, Area_Y_m dan lokasi sumber debu).",
        "3. Gunakan angka biasa dengan TITIK untuk desimal (contoh: 2.5, bukan 2,5).",
        "4. Simpan (Ctrl+S) lalu TUTUP Excel sebelum melanjutkan pembuatan plot.",
        "",
        "CARA MENENTUKAN KOORDINAT (contoh area 10 m x 10 m):",
    )
    for row_number, text in enumerate(lines, start=1):
        instructions.cell(row=row_number, column=1, value=text)
    instructions["A1"].font = Font(bold=True, size=14)
    instructions["A4"].font = Font(bold=True)
    instructions["A10"].font = Font(bold=True)
    for offset, diagram_line in enumerate(COORDINATE_ASCII_GUIDE, start=len(lines) + 1):
        cell = instructions.cell(row=offset, column=1, value=diagram_line)
        cell.font = MONO_FONT
    instructions.column_dimensions["A"].width = 96

    readings = workbook.create_sheet("Readings")
    headers = ["Index", "Timestamp", *(reading_column_name(unit) for unit in UNIT_IDS)]
    readings.append(headers)
    for index, timestamp in enumerate(timestamps, start=1):
        readings.append([index, timestamp, *(series[unit][timestamp] for unit in UNIT_IDS)])
    for row in readings.iter_rows(min_row=2, min_col=2, max_col=2):
        row[0].number_format = "yyyy-mm-dd hh:mm:ss"
    readings.freeze_panes = "A2"
    readings.column_dimensions["A"].width = 8
    readings.column_dimensions["B"].width = 20
    for column in range(3, 3 + len(UNIT_IDS)):
        readings.column_dimensions[get_column_letter(column)].width = 26

    sensors = workbook.create_sheet("Sensors")
    sensors.append(["Monitor_ID", "X_m", "Y_m", "Notes"])
    for unit_id in UNIT_IDS:
        sensors.append([unit_id, None, None, "FILL IN - measured site coordinate (m)"])
        sensors.cell(row=sensors.max_row, column=2).fill = FILL_IN
        sensors.cell(row=sensors.max_row, column=3).fill = FILL_IN
    sensors.column_dimensions["A"].width = 16
    sensors.column_dimensions["B"].width = 12
    sensors.column_dimensions["C"].width = 12
    sensors.column_dimensions["D"].width = 50

    area = workbook.create_sheet("Area")
    area.append(["Parameter", "Value", "Unit", "Notes"])
    for parameter, note in (
        ("Area_X_m", "FILL IN - total area dimension along X"),
        ("Area_Y_m", "FILL IN - total area dimension along Y"),
        ("Dust_Source_X_m", "FILL IN - sandblasting source coordinate along X"),
        ("Dust_Source_Y_m", "FILL IN - sandblasting source coordinate along Y"),
    ):
        area.append([parameter, None, "m", note])
        area.cell(row=area.max_row, column=2).fill = FILL_IN
    area.column_dimensions["A"].width = 20
    area.column_dimensions["B"].width = 14
    area.column_dimensions["C"].width = 8
    area.column_dimensions["D"].width = 55

    for sheet in (readings, sensors, area):
        for cell in sheet[1]:
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")

    workbook.save(path)


def next_available_path(path: Path) -> Path:
    """Return path with _2, _3, ... suffix that does not exist yet."""
    index = 2
    while True:
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def resolve_existing_output(
    output_path: Path, *, overwrite: bool, new_copy: bool, assume_yes: bool
) -> tuple[Path, bool]:
    """Return (target_path, should_write). Keeps existing coordinates safe by default."""
    if not output_path.exists() or overwrite:
        return output_path, True
    if new_copy:
        return next_available_path(output_path), True
    if assume_yes or not sys.stdin.isatty():
        raise OutputExists(
            f"{output_path} already exists. Re-running would erase the coordinates you "
            "may have typed into it. Use --new-copy or --overwrite."
        )
    alt = next_available_path(output_path)
    print()
    print(f"PERINGATAN: File Excel '{output_path.name}' sudah ada.")
    print("Menimpa file lama akan MENGHAPUS koordinat yang sudah Anda isi.")
    print(f"  1) Pakai file yang sudah ada (koordinat aman)  [Enter]")
    print(f"  2) Buat file Excel BARU ({alt.name})")
    print("  3) Timpa file lama (butuh konfirmasi ketik TIMPA)")
    while True:
        choice = input("Pilihan [1/2/3] (Enter = 1): ").strip()
        if choice in ("", "1"):
            print(f"Memakai file Excel yang sudah ada: {output_path}")
            return output_path, False
        if choice == "2":
            return alt, True
        if choice == "3":
            confirm = input("Ketik TIMPA dengan huruf besar untuk memastikan (Enter = batal): ").strip()
            if confirm == "TIMPA":
                return output_path, True
            print("Penimpaan dibatalkan. Memakai file Excel yang sudah ada.")
            return output_path, False
        print("  Ketik 1, 2, atau 3.")


def build_workbook(
    inputs: list[Path],
    output_directory: Path | None,
    overwrite: bool,
    *,
    new_copy: bool = False,
    select_latest: bool = True,
    assume_yes: bool = False,
    session_index: int | None = None,
) -> Path:
    csv_paths = collect_csv_paths(inputs)
    window: Interval | None = None
    if select_latest:
        print(f"Ditemukan {len(csv_paths)} file CSV. Mencari sesi terbaru yang beririsan di 4 alat...")
        csv_paths, window = select_session_files(csv_paths, assume_yes, session_index=session_index)
    collected: dict[str, dict[datetime, list[float]]] = {
        unit_id: defaultdict(list) for unit_id in UNIT_IDS
    }
    print(f"Reading {len(csv_paths)} CSV file(s):")
    for csv_path in csv_paths:
        count = read_csv_file(csv_path, collected)
        print(f"  {csv_path.name}: {count} valid rows")

    missing_units = [unit_id for unit_id in UNIT_IDS if not collected[unit_id]]
    if missing_units:
        raise ValueError(f"No valid readings found for: {', '.join(missing_units)}")

    series: dict[str, dict[datetime, float]] = {}
    duplicates = 0
    for unit_id in UNIT_IDS:
        series[unit_id] = {}
        for timestamp, values in collected[unit_id].items():
            if window is not None and not (window[0] <= timestamp <= window[1]):
                continue
            if len(values) > 1:
                duplicates += len(values) - 1
            series[unit_id][timestamp] = mean(values)
    if duplicates:
        print(f"  NOTE: {duplicates} repeated timestamp reading(s) were averaged.")

    print("Recorded range per unit:")
    for unit_id in UNIT_IDS:
        times = series[unit_id]
        if times:
            print(
                f"  {unit_id}: {len(times)} samples, "
                f"{min(times):%Y-%m-%d %H:%M:%S} -> {max(times):%Y-%m-%d %H:%M:%S}"
            )
        else:
            print(f"  {unit_id}: 0 samples in selected window")

    timestamps = find_common_timestamps(series)
    print(
        f"Common timestamps: {len(timestamps)} "
        f"({timestamps[0]:%H:%M:%S} -> {timestamps[-1]:%H:%M:%S}; {describe_gaps(timestamps)})"
    )
    for unit_id in UNIT_IDS:
        values = [series[unit_id][timestamp] for timestamp in timestamps]
        if min(values) == max(values):
            print(
                f"  WARNING {unit_id} reads a constant {values[0]:g} ug/m3 over this period - "
                "check whether the sensor was working."
            )

    directory = output_directory if output_directory is not None else DEFAULT_EXCEL_DIR
    directory = directory.expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    name = (
        f"dust_monitoring_{timestamps[0].strftime(FILENAME_STAMP)}_"
        f"{timestamps[-1].strftime(FILENAME_STAMP)}.xlsx"
    )
    output_path = directory / name
    output_path, should_write = resolve_existing_output(
        output_path, overwrite=overwrite, new_copy=new_copy, assume_yes=assume_yes
    )
    if should_write:
        write_workbook(output_path, timestamps, series)
    return output_path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Merge four-unit dust CSV logs into a time-aligned Excel workbook."
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        type=Path,
        help="CSV file(s) and/or folder(s) holding the SD-card logs",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_EXCEL_DIR,
        help="where to save the workbook (default: ../../data/excel)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an existing workbook with the same name",
    )
    parser.add_argument(
        "--new-copy",
        action="store_true",
        help="create a numbered new Excel file (_2, _3, ...) if the target already exists",
    )
    parser.add_argument(
        "--all-files",
        action="store_true",
        help="use every CSV as-is instead of auto-picking the newest session shared by all four units",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="do not ask for confirmation of the auto-picked session",
    )
    parser.add_argument(
        "--session-index",
        type=int,
        default=None,
        help="pick a specific overlapping session by 1-based index (newest=1, 0=all logger files)",
    )
    arguments = parser.parse_args(argv)

    inputs = arguments.inputs
    if not inputs:
        entered = input(f"CSV file or folder [{DEFAULT_CSV_DIR}]: ").strip()
        inputs = [Path(entered)] if entered else [DEFAULT_CSV_DIR]

    output_path = build_workbook(
        inputs,
        arguments.output_dir,
        arguments.overwrite,
        new_copy=arguments.new_copy,
        select_latest=not arguments.all_files,
        assume_yes=arguments.yes,
        session_index=arguments.session_index,
    )
    print(f"Workbook saved to {output_path}")
    print("Next: fill the yellow cells on the Sensors and Area sheets, then run main.py.")


if __name__ == "__main__":
    try:
        main()
    except EOFError:
        print("Input ended before the workbook was built.", file=sys.stderr)
        raise SystemExit(EXIT_ERROR)
    except Cancelled:
        print("Dibatalkan.", file=sys.stderr)
        raise SystemExit(EXIT_CANCELLED)
    except OutputExists as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(EXIT_OUTPUT_EXISTS)
    except (InvalidFileException, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(EXIT_ERROR)
