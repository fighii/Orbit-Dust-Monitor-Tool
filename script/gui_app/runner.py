"""Pure-stdlib backend runner for Orbit Dust Monitor Tool GUI."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable

def _resolve_root_dir() -> Path:
    """Locate project root in both normal Python and frozen PyInstaller .exe modes."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for candidate in (exe_dir, exe_dir.parent, Path.cwd().resolve()):
            if (candidate / "script" / "automation_plot" / "main.py").is_file():
                return candidate
        return exe_dir
    return Path(__file__).resolve().parents[2]


ROOT_DIR = _resolve_root_dir()
DATA_DIR = ROOT_DIR / "data"
CSV_DIR = DATA_DIR / "csv_data"
EXCEL_DIR = DATA_DIR / "excel"
PLOT_DIR = DATA_DIR / "plot"
AUTOMATION_DIR = ROOT_DIR / "script" / "automation_plot"
CAL_DIR = ROOT_DIR / "script" / "calibration_and_upload"
VENV_DIR = AUTOMATION_DIR / ".venv"

UNIT_IDS = ("Unit 01", "Unit 02", "Unit 03", "Unit 04")
AREA_KEYS = ("Area_X_m", "Area_Y_m", "Dust_Source_X_m", "Dust_Source_Y_m")
REQUIRED_PACKAGES = ("openpyxl", "matplotlib", "numpy")


def safe_resolve_under(base_dir: Path, *parts: str) -> Path:
    """Resolve *parts* under *base_dir* and reject path traversal."""
    if not parts or any(not p or p in (".", "..") for p in parts):
        raise ValueError("Invalid relative path component.")
    base = base_dir.resolve()
    target = base.joinpath(*parts).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"Path escapes base directory: {target}") from exc
    if target == base:
        raise ValueError("Target path must be a child of base directory.")
    return target


def find_venv_python() -> Path | None:
    """Return path to the automation_plot virtualenv Python if it exists."""
    candidates = (
        (VENV_DIR / "Scripts" / "python.exe", VENV_DIR / "bin" / "python")
        if os.name == "nt"
        else (VENV_DIR / "bin" / "python", VENV_DIR / "Scripts" / "python.exe")
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


_EMBEDDED_PLOT_READY: bool | None = None


def _embedded_plot_libs_ready() -> bool:
    """Return True if openpyxl, matplotlib, and numpy are bundled in this interpreter."""
    global _EMBEDDED_PLOT_READY
    if _EMBEDDED_PLOT_READY is None:
        try:
            import matplotlib  # noqa: F401, PLC0415
            import numpy  # noqa: F401, PLC0415
            import openpyxl  # noqa: F401, PLC0415

            _EMBEDDED_PLOT_READY = True
        except ImportError:
            _EMBEDDED_PLOT_READY = False
    return _EMBEDDED_PLOT_READY


def check_venv_ready() -> bool:
    """Return True if plot packages are bundled in-process or available in .venv."""
    if _embedded_plot_libs_ready():
        return True
    py = find_venv_python()
    if py is None:
        return False
    try:
        proc = subprocess.run(
            [str(py), "-c", "import openpyxl, matplotlib, numpy"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _run_subprocess(
    cmd: list[str],
    *,
    timeout: int,
    cwd: Path | None = None,
    input_text: str | None = None,
) -> tuple[subprocess.CompletedProcess[str] | None, str | None]:
    """Run a subprocess safely, returning (proc, None) or (None, error_message)."""
    try:
        proc = subprocess.run(
            cmd,
            input=input_text,
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd else None,
            timeout=timeout,
        )
        return proc, None
    except subprocess.TimeoutExpired:
        return None, f"Proses melebihi batas waktu ({timeout} detik)."
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"Gagal menjalankan proses: {exc}"


def find_system_python() -> list[str] | None:
    """Find a Python 3.8+ interpreter command, even when running inside a frozen .exe."""
    if not getattr(sys, "frozen", False):
        return [sys.executable]
    candidates = (["py", "-3"], ["python"], ["python3"]) if os.name == "nt" else (["python3"], ["python"])
    for cmd in candidates:
        if shutil.which(cmd[0]) is None:
            continue
        proc, err = _run_subprocess(
            [*cmd, "-c", "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"],
            timeout=10,
        )
        if not err and proc is not None and proc.returncode == 0:
            return cmd
    return None


def ensure_venv_ready() -> tuple[bool, str]:
    """Ensure the automation_plot virtualenv exists with required packages."""
    if check_venv_ready():
        return True, "Environment Python sudah siap."

    py = find_venv_python()
    if py is None:
        sys_py = find_system_python()
        if sys_py is None:
            return False, "Python 3.8+ tidak ditemukan di sistem. Pasang Python lalu centang 'Add python.exe to PATH'."
        VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
        proc, err = _run_subprocess([*sys_py, "-m", "venv", str(VENV_DIR)], timeout=180)
        if err or proc is None or proc.returncode != 0:
            shutil.rmtree(VENV_DIR, ignore_errors=True)
            detail = err or (proc.stderr or proc.stdout).strip() if proc else err
            return False, f"Gagal membuat virtualenv: {detail or 'unknown error'}"
        py = find_venv_python()
        if py is None:
            return False, "Virtualenv terbuat, tetapi binary python tidak ditemukan."

    proc, err = _run_subprocess([str(py), "-m", "pip", "install", "--upgrade", "pip"], timeout=300)
    if err or proc is None or proc.returncode != 0:
        detail = err or (proc.stderr or proc.stdout).strip() if proc else err
        return False, f"Gagal memperbarui pip: {detail or 'unknown error'}"

    proc, err = _run_subprocess([str(py), "-m", "pip", "install", *REQUIRED_PACKAGES], timeout=600)
    if err or proc is None or proc.returncode != 0:
        detail = err or (proc.stderr or proc.stdout).strip() if proc else err
        return False, f"Gagal memasang dependensi ({', '.join(REQUIRED_PACKAGES)}): {detail or 'unknown error'}"

    if not check_venv_ready():
        return False, "Instalasi selesai tetapi import openpyxl/matplotlib/numpy gagal."
    return True, "Environment Python berhasil disiapkan."


def list_workbooks() -> list[dict[str, Any]]:
    """List .xlsx workbooks in data/excel/, newest first."""
    if not EXCEL_DIR.is_dir():
        return []
    items: list[tuple[float, dict[str, Any]]] = []
    for path in EXCEL_DIR.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() != ".xlsx" or path.name.startswith("~$"):
            continue
        stat = path.stat()
        modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
        items.append((
            stat.st_mtime,
            {
                "name": path.name,
                "path": str(path),
                "size_kb": round(stat.st_size / 1024.0, 1),
                "modified": modified,
            },
        ))
    items.sort(key=lambda pair: (pair[0], pair[1]["name"]), reverse=True)
    return [item for _, item in items]


def list_csv_files() -> list[str]:
    """List CSV filenames in data/csv_data/."""
    if not CSV_DIR.is_dir():
        return []
    return sorted(
        path.name
        for path in CSV_DIR.iterdir()
        if path.is_file() and path.suffix.lower() == ".csv"
    )


def list_plot_dirs() -> list[dict[str, Any]]:
    """List plot output directories and their SVGs in data/plot/, newest first."""
    if not PLOT_DIR.is_dir():
        return []
    items: list[tuple[float, dict[str, Any]]] = []
    for entry in PLOT_DIR.iterdir():
        if not entry.is_dir():
            continue
        svgs = sorted(
            f.name for f in entry.iterdir() if f.is_file() and f.suffix.lower() == ".svg"
        )
        items.append((
            entry.stat().st_mtime,
            {
                "name": entry.name,
                "svgs": svgs,
            },
        ))
    items.sort(key=lambda pair: (pair[0], pair[1]["name"]), reverse=True)
    return [item for _, item in items]


def _to_finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} harus berupa angka.")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} harus berupa angka.") from exc
    if not math.isfinite(num):
        raise ValueError(f"{field} harus berupa angka finite.")
    return num


def _normalize_geometry_payload(payload: dict[str, Any]) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    if not isinstance(payload, dict):
        raise ValueError("Payload harus berupa objek JSON.")

    area_src = payload.get("area", payload)
    if not isinstance(area_src, dict):
        raise ValueError("Field 'area' tidak valid.")

    area: dict[str, float] = {}
    for key in AREA_KEYS:
        if key not in area_src:
            raise ValueError(f"Field area '{key}' wajib diisi.")
        val = _to_finite_float(area_src[key], key)
        if key in ("Area_X_m", "Area_Y_m") and val <= 0:
            raise ValueError(f"{key} harus lebih besar dari 0.")
        area[key] = val

    for opt_key in ("Dust_Source_W_m", "Dust_Source_H_m"):
        raw_opt = area_src.get(opt_key)
        if raw_opt is not None and raw_opt != "":
            val = _to_finite_float(raw_opt, opt_key)
            if val < 0:
                raise ValueError(f"{opt_key} tidak boleh negatif.")
            area[opt_key] = val
        else:
            area[opt_key] = 0.0

    sensors_src = payload.get("sensors")
    if not isinstance(sensors_src, dict):
        raise ValueError("Field 'sensors' wajib diisi.")

    sensors: dict[str, dict[str, float]] = {}
    for unit_id in UNIT_IDS:
        entry = sensors_src.get(unit_id)
        if not isinstance(entry, dict):
            raise ValueError(f"Koordinat untuk '{unit_id}' wajib diisi.")
        raw_x = entry.get("X_m", entry.get("x"))
        raw_y = entry.get("Y_m", entry.get("y"))
        if raw_x is None or raw_y is None:
            raise ValueError(f"Koordinat X_m dan Y_m untuk '{unit_id}' wajib diisi.")
        sensors[unit_id] = {
            "X_m": _to_finite_float(raw_x, f"{unit_id}.X_m"),
            "Y_m": _to_finite_float(raw_y, f"{unit_id}.Y_m"),
        }

    if len({(c["X_m"], c["Y_m"]) for c in sensors.values()}) != len(UNIT_IDS):
        raise ValueError("Dua alat tidak boleh punya koordinat yang persis sama.")

    return area, sensors


def read_excel_geometry(workbook_name: str) -> dict[str, Any]:
    """Read Sensors and Area sheets from an Excel workbook in data/excel/."""
    try:
        wb_path = safe_resolve_under(EXCEL_DIR, workbook_name)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    if not wb_path.is_file():
        return {"ok": False, "error": f"Workbook tidak ditemukan: {workbook_name}"}

    if _embedded_plot_libs_ready():
        try:
            from openpyxl import load_workbook  # noqa: PLC0415

            def _num(v: Any) -> float | None:
                return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

            wb = load_workbook(str(wb_path), data_only=True, read_only=True)
            try:
                sensors: dict[str, dict[str, float | None]] = {}
                if "Sensors" in wb.sheetnames:
                    ws = wb["Sensors"]
                    for row in ws.iter_rows(min_row=2, values_only=True):
                        if not row or row[0] is None:
                            continue
                        uid = str(row[0]).strip()
                        x = _num(row[1]) if len(row) > 1 else None
                        y = _num(row[2]) if len(row) > 2 else None
                        sensors[uid] = {"X_m": x, "Y_m": y}
                area: dict[str, float | None] = {}
                if "Area" in wb.sheetnames:
                    ws = wb["Area"]
                    for row in ws.iter_rows(min_row=2, values_only=True):
                        if not row or row[0] is None:
                            continue
                        key = str(row[0]).strip()
                        val = _num(row[1]) if len(row) > 1 else None
                        area[key] = val
            finally:
                wb.close()
            return {"ok": True, "workbook": wb_path.name, "sensors": sensors, "area": area}
        except Exception as exc:
            return {"ok": False, "error": f"Gagal membaca workbook: {exc}"}

    py = find_venv_python()
    if py is None or not check_venv_ready():
        return {
            "ok": False,
            "error": "Environment Python belum siap. Jalankan Setup Environment terlebih dahulu.",
        }

    inline = (
        "import json, sys\n"
        "from openpyxl import load_workbook\n"
        "def _num(v):\n"
        "    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None\n"
        "wb = load_workbook(sys.argv[1], data_only=True, read_only=True)\n"
        "try:\n"
        "    sensors = {}\n"
        "    if 'Sensors' in wb.sheetnames:\n"
        "        ws = wb['Sensors']\n"
        "        for row in ws.iter_rows(min_row=2, values_only=True):\n"
        "            if not row or row[0] is None:\n"
        "                continue\n"
        "            uid = str(row[0]).strip()\n"
        "            x = _num(row[1]) if len(row) > 1 else None\n"
        "            y = _num(row[2]) if len(row) > 2 else None\n"
        "            sensors[uid] = {'X_m': x, 'Y_m': y}\n"
        "    area = {}\n"
        "    if 'Area' in wb.sheetnames:\n"
        "        ws = wb['Area']\n"
        "        for row in ws.iter_rows(min_row=2, values_only=True):\n"
        "            if not row or row[0] is None:\n"
        "                continue\n"
        "            key = str(row[0]).strip()\n"
        "            val = _num(row[1]) if len(row) > 1 else None\n"
        "            area[key] = val\n"
        "finally:\n"
        "    wb.close()\n"
        "print(json.dumps({'sensors': sensors, 'area': area}))\n"
    )
    proc, err = _run_subprocess([str(py), "-c", inline, str(wb_path)], timeout=30)
    if err or proc is None:
        return {"ok": False, "error": err or "Gagal menjalankan pembacaan workbook."}
    if proc.returncode != 0:
        return {
            "ok": False,
            "error": (proc.stderr or proc.stdout).strip() or "Gagal membaca workbook.",
        }
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"Output pembacaan Excel tidak valid: {exc}"}
    return {
        "ok": True,
        "workbook": wb_path.name,
        "sensors": data.get("sensors", {}),
        "area": data.get("area", {}),
    }


def save_excel_geometry(workbook_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and write Sensors and Area geometry into an Excel workbook."""
    try:
        wb_path = safe_resolve_under(EXCEL_DIR, workbook_name)
        area, sensors = _normalize_geometry_payload(payload)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    if not wb_path.is_file():
        return {"ok": False, "error": f"Workbook tidak ditemukan: {workbook_name}"}

    if _embedded_plot_libs_ready():
        try:
            from openpyxl import load_workbook  # noqa: PLC0415

            wb = load_workbook(str(wb_path))
            if "Sensors" not in wb.sheetnames or "Area" not in wb.sheetnames:
                return {"ok": False, "error": "Sheet Sensors atau Area tidak ditemukan di workbook."}
            ws_sensors = wb["Sensors"]
            seen_units: set[str] = set()
            for row in range(2, ws_sensors.max_row + 1):
                uid = ws_sensors.cell(row=row, column=1).value
                if uid is None:
                    continue
                key = str(uid).strip()
                if key in sensors:
                    ws_sensors.cell(row=row, column=2).value = sensors[key]["X_m"]
                    ws_sensors.cell(row=row, column=3).value = sensors[key]["Y_m"]
                    seen_units.add(key)
            for uid, coords in sensors.items():
                if uid not in seen_units:
                    ws_sensors.append([uid, coords["X_m"], coords["Y_m"], ""])
            ws_area = wb["Area"]
            seen_area: set[str] = set()
            for row in range(2, ws_area.max_row + 1):
                param = ws_area.cell(row=row, column=1).value
                if param is None:
                    continue
                key = str(param).strip()
                if key in area:
                    ws_area.cell(row=row, column=2).value = area[key]
                    seen_area.add(key)
            for param, val in area.items():
                if param not in seen_area:
                    ws_area.append([param, val, "m", ""])
            wb.save(str(wb_path))
            return {"ok": True, "workbook": wb_path.name, "area": area, "sensors": sensors}
        except Exception as exc:
            return {"ok": False, "error": f"Gagal menyimpan koordinat ke Excel: {exc}"}

    py = find_venv_python()
    if py is None or not check_venv_ready():
        return {
            "ok": False,
            "error": "Environment Python belum siap. Jalankan Setup Environment terlebih dahulu.",
        }

    inline = (
        "import json, sys\n"
        "from openpyxl import load_workbook\n"
        "data = json.loads(sys.stdin.read())\n"
        "wb = load_workbook(sys.argv[1])\n"
        "if 'Sensors' not in wb.sheetnames or 'Area' not in wb.sheetnames:\n"
        "    raise SystemExit('Sheet Sensors atau Area tidak ditemukan di workbook.')\n"
        "ws_sensors = wb['Sensors']\n"
        "seen_units = set()\n"
        "for row in range(2, ws_sensors.max_row + 1):\n"
        "    uid = ws_sensors.cell(row=row, column=1).value\n"
        "    if uid is None:\n"
        "        continue\n"
        "    key = str(uid).strip()\n"
        "    if key in data['sensors']:\n"
        "        ws_sensors.cell(row=row, column=2).value = data['sensors'][key]['X_m']\n"
        "        ws_sensors.cell(row=row, column=3).value = data['sensors'][key]['Y_m']\n"
        "        seen_units.add(key)\n"
        "for uid, coords in data['sensors'].items():\n"
        "    if uid not in seen_units:\n"
        "        ws_sensors.append([uid, coords['X_m'], coords['Y_m'], ''])\n"
        "ws_area = wb['Area']\n"
        "seen_area = set()\n"
        "for row in range(2, ws_area.max_row + 1):\n"
        "    param = ws_area.cell(row=row, column=1).value\n"
        "    if param is None:\n"
        "        continue\n"
        "    key = str(param).strip()\n"
        "    if key in data['area']:\n"
        "        ws_area.cell(row=row, column=2).value = data['area'][key]\n"
        "        seen_area.add(key)\n"
        "for param, val in data['area'].items():\n"
        "    if param not in seen_area:\n"
        "        ws_area.append([param, val, 'm', ''])\n"
        "wb.save(sys.argv[1])\n"
    )
    proc, err = _run_subprocess(
        [str(py), "-c", inline, str(wb_path)],
        timeout=30,
        input_text=json.dumps({"area": area, "sensors": sensors}),
    )
    if err or proc is None:
        return {"ok": False, "error": err or "Gagal menjalankan penyimpanan Excel."}
    if proc.returncode != 0:
        return {
            "ok": False,
            "error": (proc.stderr or proc.stdout).strip() or "Gagal menyimpan koordinat ke Excel.",
        }
    return {"ok": True, "workbook": wb_path.name, "area": area, "sensors": sensors}


def list_csv_sessions() -> dict[str, Any]:
    """Discover all overlapping 4-unit recording sessions in data/csv_data/."""
    if not CSV_DIR.is_dir():
        return {"ok": False, "sessions": [], "skipped": [], "error": f"Folder CSV tidak ditemukan: {CSV_DIR}"}

    if _embedded_plot_libs_ready():
        try:
            if str(AUTOMATION_DIR) not in sys.path:
                sys.path.insert(0, str(AUTOMATION_DIR))
            import build_readings as br  # noqa: PLC0415

            data = br.describe_sessions_json([CSV_DIR])
            return {"ok": True, **data}
        except Exception as exc:
            return {"ok": False, "sessions": [], "skipped": [], "error": str(exc)}

    py = find_venv_python()
    if py is None or not check_venv_ready():
        return {
            "ok": False,
            "sessions": [],
            "skipped": [],
            "error": "Environment Python belum siap. Jalankan Siapkan Pustaka terlebih dahulu.",
        }

    inline = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import build_readings as br\n"
        "try:\n"
        "    data = br.describe_sessions_json([Path(sys.argv[2])])\n"
        "    print(json.dumps({'ok': True, **data}))\n"
        "except Exception as exc:\n"
        "    print(json.dumps({'ok': False, 'sessions': [], 'skipped': [], 'error': str(exc)}))\n"
    )
    proc, err = _run_subprocess([str(py), "-c", inline, str(AUTOMATION_DIR), str(CSV_DIR)], timeout=60)
    if err or proc is None:
        return {"ok": False, "sessions": [], "skipped": [], "error": err or "Gagal memindai sesi CSV."}
    if proc.returncode != 0:
        return {
            "ok": False,
            "sessions": [],
            "skipped": [],
            "error": (proc.stderr or proc.stdout).strip() or "Gagal memindai sesi CSV.",
        }
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {"ok": False, "sessions": [], "skipped": [], "error": f"Output sesi CSV tidak valid: {exc}"}


def build_excel_from_csv(overwrite: bool = False, session_index: int | None = None) -> dict[str, Any]:
    """Run build_readings.py non-interactively to build an Excel workbook from CSVs."""
    argv = [
        str(CSV_DIR),
        "--output-dir",
        str(EXCEL_DIR),
        "--yes",
        "--overwrite" if overwrite else "--new-copy",
    ]
    if session_index is not None:
        argv.extend(["--session-index", str(int(session_index))])

    if _embedded_plot_libs_ready():
        if str(AUTOMATION_DIR) not in sys.path:
            sys.path.insert(0, str(AUTOMATION_DIR))
        import build_readings as br  # noqa: PLC0415

        out_buf, err_buf = io.StringIO(), io.StringIO()
        rc = 0
        try:
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                br.main(argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        except Exception as exc:
            rc = 1
            err_buf.write(f"{exc}\n")
        stdout_s, stderr_s = out_buf.getvalue(), err_buf.getvalue()
        match = re.search(r"Workbook saved to\s+(.+)", stdout_s)
        wb_name = Path(match.group(1).strip()).name if match else None
        return {"ok": rc == 0, "returncode": rc, "stdout": stdout_s, "stderr": stderr_s, "workbook_name": wb_name}

    py = find_venv_python()
    if py is None or not check_venv_ready():
        return {
            "ok": False,
            "returncode": -1,
            "stdout": "",
            "stderr": "Environment Python belum siap. Jalankan Setup Environment terlebih dahulu.",
            "workbook_name": None,
        }

    cmd = [str(py), str(AUTOMATION_DIR / "build_readings.py"), *argv]
    proc, err = _run_subprocess(cmd, cwd=ROOT_DIR, timeout=180)
    if err or proc is None:
        return {
            "ok": False,
            "returncode": -1,
            "stdout": "",
            "stderr": err or "Gagal menjalankan build_readings.py.",
            "workbook_name": None,
        }
    workbook_name = None
    match = re.search(r"Workbook saved to\s+(.+)", proc.stdout)
    if match:
        workbook_name = Path(match.group(1).strip()).name

    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "workbook_name": workbook_name,
    }


def parse_main_output(stdout: str) -> dict[str, Any]:
    """Parse metrics, status flags, decay exponent, peak, and SVGs from main.py output."""
    units: dict[str, dict[str, Any]] = {}
    decay_k: float | None = None
    decay_note: str | None = None
    core_radius_m: float | None = None
    source_peak: float | None = None
    svgs: list[str] = []

    unit_re = re.compile(r"^\s*(Unit\s+\d+):\s*([0-9]+(?:\.[0-9]+)?)(.*)$")
    decay_re = re.compile(
        r"Decay exponent k\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*\(([^)]+)\);\s*core radius\s*([0-9]+(?:\.[0-9]+)?)\s*m"
    )
    peak_re = re.compile(r"Estimated value at the source:\s*([0-9]+(?:\.[0-9]+)?)\s*ug/m3")
    svg_re = re.compile(r"(?:2D map|3D map|3D time-series plot) saved to\s+(.+)")

    in_representative = False
    for line in stdout.splitlines():
        if "representative values" in line.lower():
            in_representative = True
            continue

        if in_representative:
            m_unit = unit_re.match(line)
            if m_unit:
                unit_id = m_unit.group(1).strip()
                median_val = float(m_unit.group(2))
                trailing = m_unit.group(3).lower()
                if "saturated" in trailing:
                    status = "saturated"
                elif "constant 0" in trailing or "no signal" in trailing:
                    status = "no signal"
                else:
                    status = "ok"
                units[unit_id] = {"median": median_val, "status": status}
                continue
            in_representative = False

        m_decay = decay_re.search(line)
        if m_decay:
            decay_k = float(m_decay.group(1))
            decay_note = m_decay.group(2).strip()
            core_radius_m = float(m_decay.group(3))
            continue

        m_peak = peak_re.search(line)
        if m_peak:
            source_peak = float(m_peak.group(1))
            continue

        m_svg = svg_re.search(line)
        if m_svg:
            svgs.append(Path(m_svg.group(1).strip()).name)

    return {
        "units": units,
        "decay_k": decay_k,
        "decay_note": decay_note,
        "core_radius_m": core_radius_m,
        "source_peak": source_peak,
        "svgs": svgs,
    }


def _default_plot_dir_name(
    workbook_path: Path,
    statistic: str = "median",
    window_minutes: int = 0,
) -> str:
    stem = workbook_path.stem
    base = "plot_" + stem[len("dust_monitoring_"):] if stem.startswith("dust_monitoring_") else f"plot_{stem}"
    parts = [base]
    if statistic != "median":
        parts.append(statistic)
    if window_minutes > 0:
        parts.append(f"{window_minutes}m")
    return "_".join(parts)


def run_main_script(workbook_name: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate inputs and run script/automation_plot/main.py via the virtualenv Python."""
    opts = options or {}
    try:
        wb_path = safe_resolve_under(EXCEL_DIR, workbook_name)
    except ValueError as exc:
        return {
            "ok": False,
            "returncode": -1,
            "error": str(exc),
            "stdout": "",
            "stderr": str(exc),
            "output_dir_name": "",
            "svgs": [],
            "summary": {},
        }

    if not wb_path.is_file():
        msg = f"Workbook tidak ditemukan: {workbook_name}"
        return {
            "ok": False,
            "returncode": -1,
            "error": msg,
            "stdout": "",
            "stderr": msg,
            "output_dir_name": "",
            "svgs": [],
            "summary": {},
        }

    try:
        statistic = str(opts.get("statistic") or "median").strip().lower()
        if statistic not in ("median", "mean", "max"):
            raise ValueError("statistic harus median, mean, atau max.")
        raw_win = opts.get("window_minutes", 0)
        if isinstance(raw_win, bool):
            raise ValueError("window_minutes harus berupa angka 0 atau positif.")
        window_minutes = int(raw_win)
        if window_minutes < 0:
            raise ValueError("window_minutes harus 0 (semua data) atau lebih besar dari 0.")
        raw_grid = opts.get("grid_cells", 60)
        if isinstance(raw_grid, bool):
            raise ValueError("grid_cells harus berupa bilangan bulat antara 2 dan 200.")
        grid_cells = int(raw_grid)
        if not 2 <= grid_cells <= 200:
            raise ValueError("grid_cells harus antara 2 dan 200.")
        core_radius = _to_finite_float(opts.get("core_radius", 1.0), "core_radius")
        if core_radius <= 0:
            raise ValueError("core_radius harus lebih besar dari 0.")
        decay_exponent = opts.get("decay_exponent")
        if decay_exponent is not None and decay_exponent != "":
            decay_exponent = _to_finite_float(decay_exponent, "decay_exponent")
            if decay_exponent <= 0:
                raise ValueError("decay_exponent harus lebih besar dari 0.")
        else:
            decay_exponent = None
    except ValueError as exc:
        return {
            "ok": False,
            "returncode": -1,
            "error": str(exc),
            "stdout": "",
            "stderr": str(exc),
            "output_dir_name": "",
            "svgs": [],
            "summary": {},
        }

    out_name = str(
        opts.get("output_dir_name") or _default_plot_dir_name(wb_path, statistic, window_minutes)
    ).strip()
    try:
        out_dir = safe_resolve_under(PLOT_DIR, out_name)
    except ValueError as exc:
        return {
            "ok": False,
            "returncode": -1,
            "error": str(exc),
            "stdout": "",
            "stderr": str(exc),
            "output_dir_name": "",
            "svgs": [],
            "summary": {},
        }

    out_dir.mkdir(parents=True, exist_ok=True)
    main_argv = [
        "--workbook",
        str(wb_path),
        "--output-dir",
        str(out_dir),
        "--coordinates",
        "excel",
        "--grid-cells",
        str(grid_cells),
        "--core-radius",
        str(core_radius),
        "--statistic",
        statistic,
        "--window-minutes",
        str(window_minutes),
    ]
    if decay_exponent is not None:
        main_argv.extend(["--decay-exponent", str(decay_exponent)])

    if opts.get("generate_previews"):
        main_argv.extend(["--preview-dir", str(out_dir / ".preview")])

    exclude_units = opts.get("exclude_units") or []
    if isinstance(exclude_units, (list, tuple)) and exclude_units:
        main_argv.append("--exclude-units")
        main_argv.extend(str(u) for u in exclude_units if str(u).strip())

    if _embedded_plot_libs_ready():
        if str(AUTOMATION_DIR) not in sys.path:
            sys.path.insert(0, str(AUTOMATION_DIR))
        import matplotlib  # noqa: PLC0415

        matplotlib.use("Agg")
        import main as plot_main  # noqa: PLC0415

        out_buf, err_buf = io.StringIO(), io.StringIO()
        rc = 0
        try:
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                plot_main.main(main_argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        except Exception as exc:
            rc = 1
            err_buf.write(f"{exc}\n")
        stdout_s, stderr_s = out_buf.getvalue(), err_buf.getvalue()
        summary = parse_main_output(stdout_s)
        svgs = summary.get("svgs") or sorted(
            f.name for f in out_dir.iterdir() if f.is_file() and f.suffix.lower() == ".svg"
        )
        return {
            "ok": rc == 0,
            "returncode": rc,
            "stdout": stdout_s,
            "stderr": stderr_s,
            "output_dir_name": out_dir.name,
            "svgs": svgs,
            "summary": summary,
        }

    py = find_venv_python()
    if py is None or not check_venv_ready():
        msg = "Environment Python belum siap. Jalankan Setup Environment terlebih dahulu."
        return {
            "ok": False,
            "returncode": -1,
            "error": msg,
            "stdout": "",
            "stderr": msg,
            "output_dir_name": out_dir.name,
            "svgs": [],
            "summary": {},
        }

    cmd = [str(py), str(AUTOMATION_DIR / "main.py"), *main_argv]

    proc, err = _run_subprocess(cmd, cwd=ROOT_DIR, timeout=300)
    if err or proc is None:
        return {
            "ok": False,
            "returncode": -1,
            "stdout": "",
            "stderr": err or "Gagal menjalankan main.py.",
            "output_dir_name": out_dir.name,
            "svgs": [],
            "summary": parse_main_output(""),
        }
    summary = parse_main_output(proc.stdout)
    svgs = summary.get("svgs") or sorted(
        f.name for f in out_dir.iterdir() if f.is_file() and f.suffix.lower() == ".svg"
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "output_dir_name": out_dir.name,
        "svgs": svgs,
        "summary": summary,
    }


def generate_png_previews(
    workbook_name: str,
    output_dir_name: str,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render PNG preview images for tkinter display inside <plot_dir>/.preview."""
    try:
        wb_path = safe_resolve_under(EXCEL_DIR, workbook_name)
        out_dir = safe_resolve_under(PLOT_DIR, output_dir_name)
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "previews": {}}

    if not wb_path.is_file():
        return {"ok": False, "error": f"Workbook tidak ditemukan: {wb_path.name}", "previews": {}}

    py = find_venv_python()
    if py is None or not check_venv_ready():
        return {"ok": False, "error": "Environment Python belum siap.", "previews": {}}

    opts = options or {}
    preview_dir = out_dir / ".preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    inline = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "import matplotlib.pyplot as plt\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import main as m\n"
        "cfg = json.loads(sys.stdin.read())\n"
        "def _save_png(fig, path):\n"
        "    try:\n"
        "        fig.savefig(path, format='png', dpi=110, bbox_inches='tight')\n"
        "    finally:\n"
        "        plt.close(fig)\n"
        "m._save = _save_png\n"
        "samples, timestamps = m.load_readings_from_excel(Path(cfg['wb']))\n"
        "geometry = m.load_geometry_from_excel(Path(cfg['wb']))\n"
        "med = m.aggregate_samples(samples, 'median')\n"
        "st = m.classify_units(samples)\n"
        "excl = cfg.get('exclude_units') or []\n"
        "model = m.build_model(geometry, med, st, exponent=cfg.get('decay_exponent'), core_radius=cfg.get('core_radius', 1.0), excluded=excl)\n"
        "pdir = Path(cfg['preview_dir'])\n"
        "gc = int(cfg.get('grid_cells', 60))\n"
        "m.write_spatial_svg(pdir / 'dust_map_2d.png', geometry, model, med, st, excl, grid_cells=gc)\n"
        "m.write_spatial_surface_3d_svg(pdir / 'dust_map_3d.png', geometry, model, med, st, excl, grid_cells=gc)\n"
        "m.write_readings_3d_lines_svg(pdir / 'dust_readings_3d_lines.png', samples, st, timestamps)\n"
    )
    cfg = {
        "wb": str(wb_path),
        "preview_dir": str(preview_dir),
        "grid_cells": opts.get("grid_cells", 60),
        "core_radius": opts.get("core_radius", 1.0),
        "decay_exponent": opts.get("decay_exponent"),
        "exclude_units": opts.get("exclude_units") or [],
    }
    proc, err = _run_subprocess(
        [str(py), "-c", inline, str(AUTOMATION_DIR)],
        timeout=120,
        cwd=ROOT_DIR,
        input_text=json.dumps(cfg),
    )
    if err or proc is None or proc.returncode != 0:
        detail = err or (proc.stderr or proc.stdout).strip() if proc else "Gagal membuat preview PNG."
        return {"ok": False, "error": detail, "previews": {}}

    previews = {
        key: str(preview_dir / f"{key}.png")
        for key in ("dust_map_2d", "dust_map_3d", "dust_readings_3d_lines")
        if (preview_dir / f"{key}.png").is_file()
    }
    return {"ok": True, "previews": previews}


# ---------------------------------------------------------------------------
#  Unified backend bridges for start.sh modules (Arduino + SD Card)
# ---------------------------------------------------------------------------


def _load_cal_tool():
    for folder in (str(CAL_DIR), str(AUTOMATION_DIR)):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    import orbit_dust_tool as cal_tool  # noqa: PLC0415

    for d in (cal_tool.DATA_DIR, cal_tool.LOG_DIR, cal_tool.WORK_DIR, cal_tool.OUT_DIR):
        os.makedirs(d, exist_ok=True)
    return cal_tool


def _load_import_sdcard():
    for folder in (str(CAL_DIR), str(AUTOMATION_DIR)):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    import import_sdcard  # noqa: PLC0415

    return import_sdcard


def _upload_history_file(cal_tool) -> Path:
    return Path(cal_tool.DATA_DIR) / "upload_history.json"


def _load_upload_history(cal_tool) -> dict[str, dict[str, Any]]:
    path = _upload_history_file(cal_tool)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_upload_record(cal_tool, unit: int, record: dict[str, Any]) -> None:
    hist = _load_upload_history(cal_tool)
    hist[str(unit)] = record
    path = _upload_history_file(cal_tool)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(hist, indent=2), encoding="utf-8")


def get_arduino_status() -> dict[str, Any]:
    """Return arduino-cli readiness, current settings, boards, room presets, and unit calibrations."""
    cal_tool = _load_cal_tool()
    s = cal_tool.settings()
    cli = cal_tool.cli_path()
    sens = float(s.get("dust_sensitivity", 170.0))
    interval_ms = int(s.get("output_interval_ms", 1000))
    uploads = _load_upload_history(cal_tool)
    cals: dict[int, dict[str, Any] | None] = {}
    for u in range(1, 5):
        c = cal_tool.effective_cal(u)
        if c:
            c = dict(c)
            voc = cal_tool.effective_zero_voltage(c, sens)
            c["voc"] = voc
            c["age_days"] = cal_tool.cal_age_days(c)
            up = uploads.get(str(u))
            if isinstance(up, dict):
                try:
                    same = (
                        abs(float(up.get("voc", -1.0)) - voc) < 1e-4
                        and int(up.get("median_adc", -1)) == int(c.get("median_adc", -2))
                        and str(up.get("cal_date", "")) == str(c.get("date", ""))
                        and abs(float(up.get("dust_sensitivity", -1.0)) - sens) < 1e-4
                        and int(up.get("output_interval_ms", -1)) == interval_ms
                    )
                    c["upload_status"] = "uploaded" if same else "outdated"
                    c["uploaded_at"] = str(up.get("uploaded_at", ""))
                except (TypeError, ValueError):
                    c["upload_status"] = "unknown"
                    c["uploaded_at"] = ""
            else:
                c["upload_status"] = "unknown"
                c["uploaded_at"] = ""
        cals[u] = c
    bundled_ready = bool(
        cli
        and Path(cal_tool.TOOL_DIR, "data", "packages", "arduino", "hardware", "avr").is_dir()
        and Path(cal_tool.TOOL_DIR, "user", "libraries", "RTClib").is_dir()
    )
    return {
        "cli_path": cli or "",
        "cli_ready": bool((cli and s.get("setup_done")) or bundled_ready),
        "settings": s,
        "boards": list(cal_tool.BOARDS),
        "room_presets": list(cal_tool.ROOM_PRESETS),
        "calibrations": cals,
    }


def list_serial_ports() -> dict[str, Any]:
    """Detect serial ports via arduino-cli board list."""
    cal_tool = _load_cal_tool()
    if not cal_tool.cli_path():
        return {"ok": False, "ports": [], "error": "arduino-cli belum terpasang. Jalankan Persiapan dulu."}
    rc, out = cal_tool.run_cli(["board", "list", "--format", "json"], spin=False)
    if rc != 0:
        return {"ok": False, "ports": [], "error": out.strip() or "Gagal memindai port serial."}
    return {"ok": True, "ports": cal_tool.parse_ports(out), "error": ""}


def save_arduino_settings(
    *,
    fqbn: str,
    port: str,
    warmup_s: int,
    dust_sensitivity: float,
    output_interval_ms: int,
) -> dict[str, Any]:
    """Validate and persist Arduino tool settings."""
    if not (0 <= warmup_s <= 900):
        return {"ok": False, "error": "Waktu pemanasan harus antara 0 dan 900 detik."}
    if not (100.0 <= dust_sensitivity <= 300.0):
        return {"ok": False, "error": "Sensitivitas debu harus antara 100 dan 300 ug/m3 per volt."}
    if not (500 <= output_interval_ms <= 60000):
        return {"ok": False, "error": "Interval pencatatan harus antara 500 dan 60000 ms."}
    cal_tool = _load_cal_tool()
    s = cal_tool.settings()
    s["fqbn"] = fqbn.strip() or s["fqbn"]
    s["port"] = port.strip()
    s["warmup_s"] = int(warmup_s)
    s["dust_sensitivity"] = float(dust_sensitivity)
    s["output_interval_ms"] = int(output_interval_ms)
    cal_tool.save_settings(s)
    return {"ok": True, "settings": s}


def delete_unit_calibration(unit: int) -> dict[str, Any]:
    """Delete user calibration for a unit (1..4), falling back to factory calibration if any."""
    cal_tool = _load_cal_tool()
    uc = cal_tool.user_cal()
    if str(unit) not in uc:
        return {"ok": False, "error": f"Unit {unit:02d} tidak memiliki kalibrasi hasil pengguna."}
    del uc[str(unit)]
    cal_tool.save_json(cal_tool.CAL_FILE, uc)
    return {"ok": True}


def save_unit_calibration(unit: int, record: dict[str, Any]) -> dict[str, Any]:
    """Persist a calibration record for unit 1..4 to calibration.json."""
    cal_tool = _load_cal_tool()
    uc = cal_tool.user_cal()
    clean = {k: v for k, v in record.items() if k != "source"}
    uc[str(unit)] = clean
    cal_tool.save_json(cal_tool.CAL_FILE, uc)
    return {"ok": True, "record": dict(clean, source="user")}


def run_arduino_setup(on_log: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Install arduino-cli, arduino:avr core, RTClib, and SD library non-interactively."""
    cal_tool = _load_cal_tool()
    log_lines: list[str] = []

    def emit(msg: str) -> None:
        log_lines.append(msg)
        if on_log:
            on_log(msg)

    if not cal_tool.cli_path():
        emit("Mengunduh arduino-cli...")
        try:
            cal_tool.install_cli()
            emit("arduino-cli berhasil dipasang.")
        except Exception as exc:
            return {"ok": False, "error": f"Gagal mengunduh arduino-cli: {exc}", "log": "\n".join(log_lines)}
    else:
        emit(f"arduino-cli ditemukan: {cal_tool.cli_path()}")

    steps = [
        (["core", "update-index"], "Memperbarui daftar papan Arduino..."),
        (["core", "install", "arduino:avr"], "Memasang paket Arduino AVR (pertama kali agak lama)..."),
        (["lib", "install", "RTClib"], "Memasang library RTClib..."),
        (["lib", "install", "SD"], "Memasang library SD..."),
    ]
    for args, label in steps:
        emit(label)
        rc, out = cal_tool.run_cli(args, spin=False)
        if out.strip():
            emit(out.strip().splitlines()[-1])
        if rc != 0:
            return {
                "ok": False,
                "error": f"Gagal pada '{label}':\n{out.strip()[-600:]}",
                "log": "\n".join(log_lines),
            }

    s = cal_tool.settings()
    s["setup_done"] = True
    cal_tool.save_settings(s)
    emit("Persiapan Arduino selesai.")
    return {"ok": True, "log": "\n".join(log_lines)}


def run_arduino_calibration(
    *,
    unit: int,
    port: str,
    fqbn: str,
    room_idx: int,
    warmup_s: int,
    stop_event: threading.Event,
    on_progress: Callable[[str, float], None] | None = None,
    on_log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Compile & upload calibration sketch, then stream warmup + 60s baseline measurement."""
    cal_tool = _load_cal_tool()
    if not cal_tool.cli_path():
        return {"ok": False, "error": "arduino-cli belum terpasang. Jalankan Persiapan dulu."}
    if not port:
        return {"ok": False, "error": "Pilih port COM/USB Arduino terlebih dahulu."}

    room_key, room_label, _, ambient_ug = cal_tool.ROOM_PRESETS[room_idx]
    log_lines: list[str] = []

    def emit(msg: str) -> None:
        log_lines.append(msg)
        if on_log:
            on_log(msg)

    emit(f"Menyiapkan sketch kalibrasi Unit {unit:02d} (warmup {warmup_s}s)...")
    try:
        sketch = cal_tool.prepare_sketch("calibration", lambda t: cal_tool.patch_calibration(t, warmup_s))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "log": "\n".join(log_lines)}

    build = os.path.join(cal_tool.WORK_DIR, "build_calibration")
    emit("Mengompilasi program kalibrasi...")
    rc, out = cal_tool.run_cli(
        ["compile", "--fqbn", fqbn, "--clean", "--warnings", "none", "--build-path", build, sketch],
        spin=False,
    )
    if rc != 0:
        tips = "\n".join(cal_tool.diagnose(out))
        return {"ok": False, "error": f"Kompilasi gagal:\n{out[-600:]}\n{tips}".strip(), "log": "\n".join(log_lines)}

    emit(f"Mengunggah program kalibrasi ke {port}...")
    rc, out = cal_tool.run_cli(
        ["upload", "-p", port, "--fqbn", fqbn, "--input-dir", build, sketch],
        spin=False,
    )
    if rc != 0:
        tips = "\n".join(cal_tool.diagnose(out))
        return {"ok": False, "error": f"Upload gagal:\n{out[-600:]}\n{tips}".strip(), "log": "\n".join(log_lines)}

    emit("Membuka koneksi serial...")
    ss = cal_tool.SerialStream(port, fqbn)
    if not ss.open():
        return {"ok": False, "error": "Tidak bisa membuka port serial. Tutup program lain yang memakai port ini."}

    live: list[int] = []
    final: list[int] = []
    result: dict[str, Any] = {}
    t0 = time.time()
    try:
        total_to = warmup_s + 120
        for ln in ss.lines(total_to):
            if stop_event.is_set():
                return {"ok": False, "cancelled": True, "error": "Kalibrasi dibatalkan pengguna."}
            if ln.startswith("WARMUP,"):
                try:
                    rem = int(ln.split(",")[1])
                except (ValueError, IndexError):
                    continue
                frac = 1.0 - rem / max(warmup_s, 1)
                if on_progress:
                    on_progress(f"Pemanasan sensor: {rem} detik lagi", max(0.0, min(1.0, frac)) * 50.0)
            elif ln.startswith("LIVE,"):
                try:
                    _, i_s, v_s = ln.split(",")
                    idx_i, val_v = int(i_s), int(v_s)
                except (ValueError, IndexError):
                    continue
                live.append(val_v)
                if on_progress:
                    on_progress(f"Mengukur baseline: {idx_i}/60 (ADC {val_v})", 50.0 + (idx_i / 60.0) * 50.0)
            elif re.match(r"^\d+,\d+$", ln):
                final.append(int(ln.split(",")[1]))
            elif ln.startswith("MedianADC,"):
                try:
                    result["median"] = int(ln.split(",")[1])
                except (ValueError, IndexError):
                    continue
            elif ln.startswith("BaselineVoltage,"):
                try:
                    result["voltage"] = float(ln.split(",")[1])
                except (ValueError, IndexError):
                    continue
                break
            elif ln.startswith("ERROR"):
                return {"ok": False, "error": f"Arduino melaporkan error: {ln}"}
    except TimeoutError:
        return {"ok": False, "error": "Waktu habis menunggu hasil dari Arduino. Cek kabel USB & port."}
    except ConnectionError as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        ss.close()

    if "median" not in result:
        return {"ok": False, "error": "Hasil kalibrasi tidak lengkap."}

    samples = final or live
    median_adc = result["median"]
    measured_v = round(median_adc * 5.0 / 1024.0, 4)
    sens = float(cal_tool.settings()["dust_sensitivity"])
    raw_zero_v = measured_v - (ambient_ug / sens)
    volt = round(max(0.0, raw_zero_v), 4)
    warns, bad = cal_tool.evaluate(samples, median_adc)
    if raw_zero_v < 0:
        warns.append("Tegangan terukur terlalu rendah untuk offset ruangan ini; Voc dibatasi ke 0.0000 V.")

    record = {
        "median_adc": median_adc,
        "voltage": volt,
        "measured_voltage": measured_v,
        "ambient_ug": ambient_ug,
        "room_preset": room_key,
        "room_label": room_label,
        "date": datetime.now().date().isoformat(),
        "warmup_s": warmup_s,
        "samples": samples,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
    }
    return {
        "ok": True,
        "unit": unit,
        "record": record,
        "warns": warns,
        "bad": bad,
        "duration_s": round(time.time() - t0, 1),
    }


def run_arduino_upload(
    *,
    unit: int,
    port: str,
    fqbn: str,
    on_log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Patch main.ino with saved calibrations, compile, upload to Arduino, and archive build."""
    cal_tool = _load_cal_tool()
    if not cal_tool.cli_path():
        return {"ok": False, "error": "arduino-cli belum terpasang. Jalankan Persiapan dulu."}
    if not port:
        return {"ok": False, "error": "Pilih port COM/USB Arduino terlebih dahulu."}

    cal = cal_tool.effective_cal(unit)
    if cal is None:
        return {"ok": False, "error": f"Unit {unit:02d} belum punya data kalibrasi. Jalankan Kalibrasi dulu."}

    s = cal_tool.settings()
    cals = {u: cal_tool.effective_cal(u) for u in range(1, 5)}
    now = datetime.now().astimezone()
    stamp = now.strftime("%Y-%m-%d %H:%M:%S")
    log_lines: list[str] = []

    def emit(msg: str) -> None:
        log_lines.append(msg)
        if on_log:
            on_log(msg)

    emit(f"Menyiapkan firmware utama untuk Unit {unit:02d}...")
    try:
        sketch = cal_tool.prepare_sketch(
            "main",
            lambda t: cal_tool.patch_main(t, unit, cals, s["dust_sensitivity"], s["output_interval_ms"], stamp),
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc), "log": "\n".join(log_lines)}

    build = os.path.join(cal_tool.WORK_DIR, "build_main")
    args = ["compile", "--fqbn", fqbn, "--clean", "--warnings", "none", "--build-path", build, sketch]
    emit("Mengompilasi program utama...")
    rc, out = cal_tool.run_cli(args, spin=False)
    if rc != 0 and re.search(r"SD\.h", out):
        emit("Memasang library SD yang belum ada...")
        rc2, _ = cal_tool.run_cli(["lib", "install", "SD"], spin=False)
        if rc2 == 0:
            rc, out = cal_tool.run_cli(args, spin=False)
    if rc != 0:
        tips = "\n".join(cal_tool.diagnose(out))
        return {"ok": False, "error": f"Kompilasi gagal:\n{out[-600:]}\n{tips}".strip(), "log": "\n".join(log_lines)}

    emit(f"Mengunggah program utama ke {port}...")
    rc, out = cal_tool.run_cli(
        ["upload", "-p", port, "--fqbn", fqbn, "--input-dir", build, sketch],
        spin=False,
    )
    if rc != 0:
        tips = "\n".join(cal_tool.diagnose(out))
        return {"ok": False, "error": f"Upload gagal:\n{out[-600:]}\n{tips}".strip(), "log": "\n".join(log_lines)}

    out_dir = os.path.join(cal_tool.OUT_DIR, f"Unit{unit:02d}_{now:%Y%m%d_%H%M%S}")
    os.makedirs(out_dir, exist_ok=True)
    shutil.copy(os.path.join(sketch, "main.ino"), os.path.join(out_dir, "main.ino"))
    eff_v = cal_tool.effective_zero_voltage(cal, s["dust_sensitivity"])
    with open(os.path.join(out_dir, "BUILD_INFO.txt"), "w", encoding="utf-8") as f:
        f.write(f"Unit: {unit:02d}\nWaktu build: {stamp}\nTool: {cal_tool.VERSION}\nPapan: {fqbn}\nPort: {port}\n")
        f.write(f"Baseline Voc: {eff_v:.4f} V (ADC {cal['median_adc']}, {cal['source']}, {cal['date']})\n")
        f.write(f"Sensitivitas: {s['dust_sensitivity']:.1f}\nInterval: {s['output_interval_ms']} ms\n")

    _save_upload_record(
        cal_tool,
        unit,
        {
            "uploaded_at": stamp,
            "voc": round(eff_v, 4),
            "median_adc": int(cal["median_adc"]),
            "cal_date": str(cal.get("date", "")),
            "dust_sensitivity": float(s["dust_sensitivity"]),
            "output_interval_ms": int(s["output_interval_ms"]),
            "fqbn": fqbn,
            "port": port,
        },
    )

    emit(f"Unit {unit:02d} berhasil diunggah. Salinan: output/{os.path.basename(out_dir)}")
    return {"ok": True, "build_dir": out_dir, "voc": eff_v, "log": "\n".join(log_lines)}


def stream_arduino_monitor(
    *,
    port: str,
    fqbn: str,
    stop_event: threading.Event,
    on_row: Callable[[int, str, str, float], None],
    on_note: Callable[[str], None],
) -> dict[str, Any]:
    """Stream live CSV rows from Arduino serial monitor until stop_event is set."""
    cal_tool = _load_cal_tool()
    if not cal_tool.cli_path():
        return {"ok": False, "error": "arduino-cli belum terpasang."}
    ss = cal_tool.SerialStream(port, fqbn)
    if not ss.open():
        return {"ok": False, "error": "Tidak bisa membuka port serial. Tutup program lain yang memakai port ini."}

    try:
        while not stop_event.is_set():
            try:
                for ln in ss.lines(1.0):
                    if stop_event.is_set():
                        break
                    s_ln = ln.strip()
                    if s_ln.startswith("Monitor_ID,") or s_ln.startswith("Elapsed_s,"):
                        if s_ln != cal_tool.CSV_HEADER:
                            on_note("Peringatan: header CSV berbeda (firmware versi lama).")
                        continue
                    m = cal_tool.ROW_RE.match(s_ln)
                    if m:
                        on_row(int(m.group(1)), m.group(2), m.group(3), float(m.group(4)))
                        if m.group(2) == "RTC_UNAVAILABLE":
                            on_note("Peringatan: RTC tidak terdeteksi (cek kabel SDA/SCL & baterai RTC).")
                    elif s_ln.startswith("ERROR"):
                        on_note(f"ERROR perangkat: {s_ln}")
            except TimeoutError:
                continue
    except ConnectionError as exc:
        if not stop_event.is_set():
            return {"ok": False, "error": str(exc)}
    finally:
        ss.close()
    return {"ok": True}


def detect_sd_drives() -> list[dict[str, Any]]:
    """Detect removable SD card drives across Windows, macOS, and Linux."""
    mod = _load_import_sdcard()
    return [{"path": str(d["path"]), "label": d["label"]} for d in mod.detect_sd_drives()]


def scan_sd_folder(folder_path: str) -> dict[str, Any]:
    """Scan a folder for Orbit Dust Monitor CSV files."""
    target = Path(folder_path).expanduser()
    if not target.is_dir():
        return {"ok": False, "files": [], "error": f"Folder tidak ditemukan: {target}"}
    mod = _load_import_sdcard()
    found = mod.scan_logger_csvs(target)
    return {
        "ok": True,
        "files": [
            {"path": str(item["path"]), "name": item["path"].name, "unit": item["unit"], "size": item["size"]}
            for item in found
        ],
        "error": "",
    }


def copy_sd_csvs(file_paths: list[str]) -> dict[str, Any]:
    """Copy selected logger CSV files safely into data/csv_data/."""
    mod = _load_import_sdcard()
    infos = [{"path": Path(p)} for p in file_paths]
    res = mod.import_csv_files(infos, CSV_DIR)
    return {
        "ok": len(res["failed"]) == 0,
        "copied": [dst.name for _, dst in res["copied"]],
        "renamed": [(src.name, dst.name) for src, dst in res["renamed"]],
        "skipped": [src.name for src in res["skipped"]],
        "failed": [(src.name, err) for src, err in res["failed"]],
    }
