"""Pure-stdlib backend runner for Orbit Dust Monitor Tool GUI."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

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


def check_venv_ready() -> bool:
    """Return True if the venv Python exists and required packages import."""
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


def build_excel_from_csv(overwrite: bool = False) -> dict[str, Any]:
    """Run build_readings.py non-interactively to build an Excel workbook from CSVs."""
    py = find_venv_python()
    if py is None or not check_venv_ready():
        return {
            "ok": False,
            "returncode": -1,
            "stdout": "",
            "stderr": "Environment Python belum siap. Jalankan Setup Environment terlebih dahulu.",
            "workbook_name": None,
        }

    cmd = [
        str(py),
        str(AUTOMATION_DIR / "build_readings.py"),
        str(CSV_DIR),
        "--output-dir",
        str(EXCEL_DIR),
        "--yes",
        "--overwrite" if overwrite else "--new-copy",
    ]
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


def _default_plot_dir_name(workbook_path: Path) -> str:
    stem = workbook_path.stem
    if stem.startswith("dust_monitoring_"):
        return "plot_" + stem[len("dust_monitoring_"):]
    return f"plot_{stem}"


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

    out_name = str(opts.get("output_dir_name") or _default_plot_dir_name(wb_path)).strip()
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

    try:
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
            "output_dir_name": out_dir.name,
            "svgs": [],
            "summary": {},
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

    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(py),
        str(AUTOMATION_DIR / "main.py"),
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
    ]
    if decay_exponent is not None:
        cmd.extend(["--decay-exponent", str(decay_exponent)])

    if opts.get("generate_previews"):
        cmd.extend(["--preview-dir", str(out_dir / ".preview")])

    exclude_units = opts.get("exclude_units") or []
    if isinstance(exclude_units, (list, tuple)) and exclude_units:
        cmd.append("--exclude-units")
        cmd.extend(str(u) for u in exclude_units if str(u).strip())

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
