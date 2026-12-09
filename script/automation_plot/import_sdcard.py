#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deteksi kartu SD dan salin file CSV logger debu ke data/csv_data/."""

import csv
import hashlib
import os
import platform
import shutil
import string
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
SCRIPT_DIR = APP_DIR.parent
ROOT_DIR = SCRIPT_DIR.parent
CSV_DIR = ROOT_DIR / "data" / "csv_data"
CAL_DIR = SCRIPT_DIR / "calibration_and_upload"
if str(CAL_DIR) not in sys.path:
    sys.path.insert(0, str(CAL_DIR))

import orbit_dust_tool as ui  # noqa: E402

REQUIRED_HEADERS = {"Timestamp_ISO8601", "Monitor_ID", "DustDensity_ug_m3"}
VALID_UNITS = {"Unit 01", "Unit 02", "Unit 03", "Unit 04"}


def _windows_volume_label(drive_root: str) -> str:
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(drive_root), buf, len(buf), None, None, None, None, 0
        )
        return buf.value.strip() if ok and buf.value else ""
    except Exception:
        return ""


def _linux_is_removable_device(dev_path: str) -> bool:
    """Return True if a Linux block device (e.g. /dev/sdb1, /dev/mmcblk0p1) is removable/USB/SD."""
    if not dev_path.startswith("/dev/"):
        return False
    try:
        real_name = Path(dev_path).resolve().name
        sys_entry = Path("/sys/class/block") / real_name
        if not sys_entry.exists():
            return False
        resolved = sys_entry.resolve()
        disk_dir = resolved.parent if (resolved / "partition").exists() else resolved
        rem_file = disk_dir / "removable"
        if rem_file.is_file() and rem_file.read_text(encoding="ascii", errors="ignore").strip() == "1":
            return True
        # USB card readers & built-in MMC/SD readers
        disk_str = str(disk_dir)
        if "/usb" in disk_str or disk_dir.name.startswith("mmcblk"):
            return True
    except OSError:
        return False
    return False


def detect_sd_drives() -> list:
    """Kembalikan daftar dict {'path': Path, 'label': str} untuk kartu SD / drive removable."""
    found = []
    seen = set()
    sysname = platform.system()

    if sysname == "Windows":
        try:
            import ctypes
            get_type = ctypes.windll.kernel32.GetDriveTypeW
            for letter in string.ascii_uppercase:
                if letter in ("A", "B"):
                    continue
                root = f"{letter}:\\"
                if get_type(ctypes.c_wchar_p(root)) == 2 and os.path.isdir(root):
                    p = Path(root)
                    lbl = _windows_volume_label(root) or "Removable Disk"
                    found.append({"path": p, "label": f"{letter}:  ({lbl})"})
                    seen.add(str(p))
        except Exception:
            pass
    elif sysname == "Darwin":
        vols = Path("/Volumes")
        if vols.is_dir():
            for child in sorted(vols.iterdir()):
                if child.is_dir() and not child.is_symlink():
                    found.append({"path": child, "label": child.name})
                    seen.add(str(child))
    else:
        # Linux: baca /proc/mounts dan filter hanya perangkat removable/USB/SD
        mount_prefixes = ("/media/", "/run/media/", "/mnt/")
        try:
            with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) < 3:
                        continue
                    dev = parts[0]
                    mp = parts[1].replace("\\040", " ")
                    fstype = parts[2].lower()
                    if not mp.startswith(mount_prefixes):
                        continue
                    if fstype in ("autofs", "tmpfs", "devtmpfs", "proc", "sysfs"):
                        continue
                    if not _linux_is_removable_device(dev):
                        continue
                    p = Path(mp)
                    if p.is_dir() and str(p) not in seen:
                        found.append({"path": p, "label": f"{p.name}  ({fstype})"})
                        seen.add(str(p))
        except Exception:
            pass

    return found


def inspect_logger_csv(path: Path):
    """Periksa apakah file adalah CSV logger debu. Mengembalikan dict info atau None."""
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = [h.strip() for h in (reader.fieldnames or [])]
            if not REQUIRED_HEADERS.issubset(headers):
                return None
            reader.fieldnames = headers
            unit = "-"
            rows = 0
            for row in reader:
                rows += 1
                if unit == "-":
                    u = (row.get("Monitor_ID") or "").strip()
                    if u in VALID_UNITS:
                        unit = u
                if rows >= 20 and unit != "-":
                    break
            return {"path": path, "unit": unit, "size": path.stat().st_size}
    except Exception:
        return None


def scan_logger_csvs(folder: Path) -> list:
    """Cari semua file CSV logger debu di folder (termasuk subfolder, abaikan folder tersembunyi)."""
    results = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in sorted(dirs) if not d.startswith(".") and d != "System Volume Information"]
        for name in sorted(files):
            if not name.lower().endswith(".csv") or name.startswith("."):
                continue
            info = inspect_logger_csv(Path(root) / name)
            if info:
                results.append(info)
    return results


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def unique_dest_path(dest_dir: Path, filename: str) -> Path:
    base = Path(filename).stem
    ext = Path(filename).suffix
    idx = 2
    while True:
        cand = dest_dir / f"{base}_{idx}{ext}"
        if not cand.exists():
            return cand
        idx += 1


def import_csv_files(csv_infos: list, dest_dir: Path = CSV_DIR) -> dict:
    """Salin file CSV ke dest_dir dengan aman (tidak menimpa file berbeda).

    Mengembalikan dict {'copied': [(src, dst)], 'skipped': [src], 'renamed': [(src, dst)], 'failed': [(src, err)]}.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied, skipped, renamed, failed = [], [], [], []
    for item in csv_infos:
        src = item["path"]
        target = dest_dir / src.name
        try:
            if target.exists():
                if target.stat().st_size == src.stat().st_size and sha256_file(target) == sha256_file(src):
                    skipped.append(src)
                    continue
                target = unique_dest_path(dest_dir, src.name)
                shutil.copy2(src, target)
                renamed.append((src, target))
            else:
                shutil.copy2(src, target)
                copied.append((src, target))
        except OSError as exc:
            failed.append((src, str(exc)))
    return {"copied": copied, "skipped": skipped, "renamed": renamed, "failed": failed}


def run_import_menu():
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    while True:
        ui.short_header("Impor CSV dari Kartu SD")
        drives = detect_sd_drives()
        opts = []
        for d in drives:
            opts.append((d["label"], str(d["path"])))
        opts.append(("Cari ulang kartu SD", "colok kartu SD lalu segarkan daftar"))
        opts.append(("Pilih / ketik folder manual", "jika kartu SD tidak muncul di daftar"))

        if drives:
            ui.ok(f"Terdeteksi {len(drives)} kartu SD / drive removable.")
        else:
            ui.warn("Belum ada kartu SD yang terdeteksi otomatis.")
            ui.hint("Colok kartu SD lewat card reader, lalu pilih 'Cari ulang kartu SD' atau ketik path manual.")
        print()

        idx = ui.choose("Pilih sumber kartu SD", opts, default=1, allow_back=True, back_label="Kembali")
        if idx < 0:
            return
        if idx == len(drives):
            continue
        if idx == len(drives) + 1:
            raw = ui.ask("Path folder kartu SD (contoh E:\\ atau /media/user/SDCARD)").strip('"').strip("'")
            if not raw:
                continue
            src_dir = Path(raw).expanduser()
            if not src_dir.is_dir():
                ui.fail(f"Folder tidak ditemukan: {src_dir}")
                ui.pause()
                continue
        else:
            src_dir = drives[idx]["path"]

        print()
        with ui.Spinner(f"Memindai file CSV logger di {src_dir}") as sp:
            found = scan_logger_csvs(src_dir)
            sp.good = True

        if not found:
            ui.warn(f"Tidak ditemukan file CSV logger debu di {src_dir}.")
            ui.hint("Pastikan kartu SD berasal dari alat Monitor Debu (memiliki kolom Timestamp_ISO8601, Monitor_ID, DustDensity_ug_m3).")
            print()
            ui.pause()
            continue

        rows = [ui.paint(f"{'File':<28}{'Unit':<10}{'Ukuran':>10}", "muted")]
        for it in found[:15]:
            kb = f"{it['size'] / 1024.0:.1f} KB"
            rows.append(f"{it['path'].name:<28}{it['unit']:<10}{kb:>10}")
        if len(found) > 15:
            rows.append(ui.paint(f"... dan {len(found) - 15} file lainnya", "muted"))
        print()
        print(ui.box(rows, f"Ditemukan {len(found)} file CSV logger", "cyan"))
        print()
        ui.hint(f"Tujuan: {CSV_DIR}  (file di kartu SD tidak akan dihapus)")
        print()

        if ui.confirm(f"Salin {len(found)} file CSV ini ke data/csv_data/?"):
            res = import_csv_files(found, CSV_DIR)
            summary = [
                f"Disalin baru          {ui.paint(str(len(res['copied'])), 'green', bold=True)} file",
                f"Disalin (nama baru)   {ui.paint(str(len(res['renamed'])), 'cyan', bold=True)} file",
                f"Dilewati (identik)    {ui.paint(str(len(res['skipped'])), 'muted')} file",
                f"Gagal disalin         {ui.paint(str(len(res['failed'])), 'red' if res['failed'] else 'muted')} file",
                f"Folder tujuan         {CSV_DIR}",
            ]
            print()
            print(ui.box(summary, "Hasil impor kartu SD", "amber" if res["failed"] else "green"))
            for src, dst in res["renamed"][:5]:
                ui.info(f"{src.name} disimpan sebagai {dst.name} (nama sama, isi berbeda)")
            for src, err in res["failed"][:5]:
                ui.fail(f"{src.name} gagal disalin: {err}")
            print()
            if not ui.confirm("Impor dari kartu SD unit lainnya?"):
                return


def main():
    ui._enable_ansi()
    try:
        run_import_menu()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
