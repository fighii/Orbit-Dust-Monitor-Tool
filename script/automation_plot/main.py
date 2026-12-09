#!/usr/bin/env python3
"""Generate spatial dust maps and a 3D time-series plot from a workbook.

Spatial model
-------------
Dust released from a point source thins out with distance r roughly as C ~ 1/r^k
(k = 1 for still air, up to about 2 inside a wind-driven plume). Plain inverse-
distance weighting (IDW) can never exceed the highest sensor reading, so it makes
the area around the source look *cleaner* than the sensors. Here the readings are
first normalised to a common reference, s_i = C_i * r_i^k (r_i = sensor distance
to the source), those source terms are interpolated with IDW, and the result is
divided by r^k again:

    C(P) = IDW(s)(P) / sqrt(r(P)^2 + r_core^2)^k

The field reproduces every sensor exactly and keeps rising towards the source
(smoothly flattened inside the core radius r_core so it stays finite).
"""

from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean, median
from typing import Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.cm import ScalarMappable
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

UNIT_IDS = ("Unit 01", "Unit 02", "Unit 03", "Unit 04")
ROOT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DEFAULT_EXCEL_DIR = ROOT_DATA_DIR / "excel"
DEFAULT_PLOT_DIR = ROOT_DATA_DIR / "plot"
UNIT_COLORS = ("#1f77b4", "#ff7f0e", "#2ca02c", "#d62728")
MAX_GRID_CELLS = 200
DUST_COLOR_STOPS = ("#0227fd", "#00defb", "#4dfa03", "#fcfa06", "#fc0500", "#5e0a08")
DUST_CMAP = LinearSegmentedColormap.from_list("dust-map", DUST_COLOR_STOPS, N=256)
UNIT_LABEL = "Dust density (µg/m³)"
INK = "#172033"
Point = tuple[float, float]

DEFAULT_EXPONENT = 1.0
MIN_EXPONENT, MAX_EXPONENT = 0.5, 3.0
SATURATION_FRACTION = 0.05  # share of samples pinned at the maximum => saturated
SATURATION_MIN_VALUE = 450.0  # Sharp GP2Y1010AU0F saturates near ~500 ug/m3

plt.rcParams.update(
    {
        "svg.fonttype": "none",
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "axes.edgecolor": "#475569",
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
    }
)


@dataclass(frozen=True)
class SpatialGeometry:
    area_x: float
    area_y: float
    source: Point
    sensor_positions: dict[str, Point]
    source_size: Point = (0.0, 0.0)  # (width_m, height_m); (0, 0) = point source


def _distance_to_source(x, y, source: Point, source_size: Point = (0.0, 0.0)):
    hw = max(0.0, source_size[0] / 2.0)
    hh = max(0.0, source_size[1] / 2.0)
    dx = np.maximum(np.abs(np.asarray(x, dtype=float) - source[0]) - hw, 0.0)
    dy = np.maximum(np.abs(np.asarray(y, dtype=float) - source[1]) - hh, 0.0)
    return np.hypot(dx, dy)


@dataclass(frozen=True)
class DecayModel:
    """Point- or area-source decay field built from the representative sensor values."""

    source: Point
    exponent: float
    exponent_note: str
    core_radius: float
    sensors: tuple[tuple[Point, float], ...]
    idw_power: float = 2.0
    source_size: Point = (0.0, 0.0)

    def _radius(self, x, y):
        return np.hypot(_distance_to_source(x, y, self.source, self.source_size), self.core_radius)

    def evaluate(self, x, y):
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        numerator = np.zeros_like(x)
        denominator = np.zeros_like(x)
        for (px, py), value in self.sensors:
            dist = float(_distance_to_source(px, py, self.source, self.source_size))
            sensor_radius = math.hypot(dist, self.core_radius)
            source_term = value * sensor_radius**self.exponent
            weight = 1.0 / np.maximum(np.hypot(x - px, y - py), 1e-9) ** self.idw_power
            numerator += weight * source_term
            denominator += weight
        return numerator / denominator / self._radius(x, y) ** self.exponent

    def peak(self) -> float:
        return float(self.evaluate(np.array(self.source[0]), np.array(self.source[1])))


# --------------------------------------------------------------------------- input


def reading_column_name(unit_id: str) -> str:
    """Readings-sheet header for one unit (same text as build_readings.py writes)."""
    return f"{unit_id} Dust Density (ug/m3)"


def _parse_excel_float(value) -> float:
    if isinstance(value, bool):
        raise ValueError("boolean is not a number")
    return float(value)


def load_readings_from_excel(path: Path) -> tuple[dict[str, list[float]], list[datetime] | None]:
    """Read time-aligned measurements: one row per timestamp, one column per unit.

    Returns the per-unit samples and, when the sheet has a valid Timestamp column,
    the shared timestamps (otherwise None).
    """
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Readings" not in workbook.sheetnames:
            raise ValueError("Excel workbook must contain a 'Readings' sheet")
        rows = workbook["Readings"].iter_rows(values_only=True)
        header_values = next(rows, None)
        if not header_values:
            raise ValueError("'Readings' sheet is empty")
        headers = [str(value).strip() if value is not None else "" for value in header_values]
        nonempty_headers = [header for header in headers if header]
        if len(nonempty_headers) != len(set(nonempty_headers)):
            raise ValueError("'Readings' sheet has duplicate column names")
        unit_columns: dict[str, int] = {}
        missing_columns: list[str] = []
        for unit_id in UNIT_IDS:
            column_name = reading_column_name(unit_id)
            if column_name in headers:
                unit_columns[unit_id] = headers.index(column_name)
            else:
                missing_columns.append(column_name)
        if missing_columns:
            hint = (
                " This looks like the old one-row-per-sample layout; regenerate the "
                "workbook with build_readings.py."
                if "Monitor_ID" in headers
                else ""
            )
            raise ValueError(
                "'Readings' sheet must contain columns: "
                f"{', '.join(missing_columns)}.{hint}"
            )
        time_column = headers.index("Timestamp") if "Timestamp" in headers else None
        samples: dict[str, list[float]] = {unit_id: [] for unit_id in UNIT_IDS}
        stamps: list[datetime | None] = []
        for line_number, row in enumerate(rows, start=2):
            if not row or all(value is None for value in row):
                continue
            for unit_id, column in unit_columns.items():
                raw_value = row[column] if column < len(row) else None
                try:
                    dust_value = _parse_excel_float(raw_value)
                except (TypeError, ValueError) as error:
                    raise ValueError(
                        f"Invalid dust value for {unit_id} on Readings row {line_number}"
                    ) from error
                if not math.isfinite(dust_value) or dust_value < 0:
                    raise ValueError(
                        f"Dust value for {unit_id} on Readings row {line_number} "
                        "must be finite and non-negative"
                    )
                samples[unit_id].append(dust_value)
            stamp = row[time_column] if time_column is not None and time_column < len(row) else None
            stamps.append(stamp if isinstance(stamp, datetime) else None)
    finally:
        workbook.close()

    if not samples[UNIT_IDS[0]]:
        raise ValueError("'Readings' sheet has no data rows")
    timestamps = stamps if stamps and all(stamp is not None for stamp in stamps) else None
    return samples, timestamps


def load_geometry_from_excel(path: Path) -> SpatialGeometry:
    """Read sensor coordinates and site dimensions from workbook sheets."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        missing_sheets = {"Sensors", "Area"}.difference(workbook.sheetnames)
        if missing_sheets:
            names = ", ".join(sorted(missing_sheets))
            raise ValueError(f"Excel workbook must contain these sheets: {names}")

        sensor_rows = workbook["Sensors"].iter_rows(values_only=True)
        sensor_headers = next(sensor_rows, None)
        if not sensor_headers:
            raise ValueError("'Sensors' sheet is empty")
        sensor_columns = {
            str(value).strip(): index
            for index, value in enumerate(sensor_headers)
            if value is not None
        }
        required_sensor_columns = {"Monitor_ID", "X_m", "Y_m"}
        if not required_sensor_columns.issubset(sensor_columns):
            expected = ", ".join(sorted(required_sensor_columns))
            raise ValueError(f"'Sensors' sheet must contain columns: {expected}")

        positions: dict[str, Point] = {}
        for line_number, row in enumerate(sensor_rows, start=2):
            if not row or all(value is None for value in row):
                continue
            try:
                unit_value = row[sensor_columns["Monitor_ID"]]
                x_cell = row[sensor_columns["X_m"]]
                y_cell = row[sensor_columns["Y_m"]]
            except IndexError as error:
                raise ValueError(f"Incomplete coordinates on Sensors row {line_number}") from error
            unit_id = str(unit_value).strip() if unit_value is not None else ""
            if unit_id not in UNIT_IDS:
                raise ValueError(
                    f"Unexpected Monitor_ID on Sensors row {line_number}: {unit_id or '(blank)'}"
                )
            if unit_id in positions:
                raise ValueError(f"Duplicate coordinates for {unit_id}")
            try:
                positions[unit_id] = (_parse_excel_float(x_cell), _parse_excel_float(y_cell))
            except (TypeError, ValueError) as error:
                raise ValueError(f"Invalid coordinates on Sensors row {line_number}") from error

        area_rows = workbook["Area"].iter_rows(values_only=True)
        area_headers = next(area_rows, None)
        if not area_headers:
            raise ValueError("'Area' sheet is empty")
        area_columns = {
            str(value).strip(): index
            for index, value in enumerate(area_headers)
            if value is not None
        }
        if not {"Parameter", "Value"}.issubset(area_columns):
            raise ValueError("'Area' sheet must contain columns: Parameter, Value")
        settings: dict[str, float] = {}
        for line_number, row in enumerate(area_rows, start=2):
            if not row or all(value is None for value in row):
                continue
            try:
                parameter_value = row[area_columns["Parameter"]]
                value_cell = row[area_columns["Value"]]
            except IndexError as error:
                raise ValueError(f"Incomplete setting on Area row {line_number}") from error
            parameter = str(parameter_value).strip() if parameter_value is not None else ""
            if not parameter:
                raise ValueError(f"Missing parameter name on Area row {line_number}")
            if parameter in settings:
                raise ValueError(f"Duplicate parameter on Area row {line_number}: {parameter}")
            try:
                settings[parameter] = _parse_excel_float(value_cell)
            except (TypeError, ValueError) as error:
                raise ValueError(f"Invalid value for {parameter} on Area row {line_number}") from error
    finally:
        workbook.close()

    required_settings = {"Area_X_m", "Area_Y_m", "Dust_Source_X_m", "Dust_Source_Y_m"}
    missing_settings = required_settings.difference(settings)
    if missing_settings:
        raise ValueError(f"'Area' sheet is missing settings: {', '.join(sorted(missing_settings))}")
    source_w = max(0.0, settings.get("Dust_Source_W_m", 0.0))
    source_h = max(0.0, settings.get("Dust_Source_H_m", 0.0))
    geometry = SpatialGeometry(
        area_x=settings["Area_X_m"],
        area_y=settings["Area_Y_m"],
        source=(settings["Dust_Source_X_m"], settings["Dust_Source_Y_m"]),
        sensor_positions=positions,
        source_size=(source_w, source_h),
    )
    validate_geometry(geometry.area_x, geometry.area_y, geometry.source, geometry.sensor_positions)
    if not (math.isfinite(source_w) and math.isfinite(source_h)) or source_w < 0 or source_h < 0:
        raise ValueError("Source area dimensions must be finite non-negative numbers")
    return geometry


def validate_geometry(
    area_x: float, area_y: float, source: Point, sensor_positions: dict[str, Point]
) -> None:
    if not math.isfinite(area_x) or not math.isfinite(area_y) or area_x <= 0 or area_y <= 0:
        raise ValueError("Area dimensions must be finite numbers greater than zero")
    points = [source, *sensor_positions.values()]
    if any(not math.isfinite(coordinate) for point in points for coordinate in point):
        raise ValueError("All coordinates must be finite numbers")
    if set(sensor_positions) != set(UNIT_IDS):
        raise ValueError(f"Provide exactly one coordinate for each: {', '.join(UNIT_IDS)}")
    if len(set(sensor_positions.values())) != len(UNIT_IDS):
        raise ValueError("Sensor positions must be distinct")


def _prompt_number(label: str) -> float:
    try:
        value = float(input(label))
    except ValueError as error:
        raise ValueError(f"{label.strip()} must be a number") from error
    if not math.isfinite(value):
        raise ValueError(f"{label.strip()} must be a finite number")
    return value


def _prompt_point(label: str) -> Point:
    return _prompt_number(f"{label} x (m): "), _prompt_number(f"{label} y (m): ")


def prompt_geometry() -> SpatialGeometry:
    print()
    print("Petunjuk arah koordinat (satuan meter, pakai titik untuk desimal mis. 2.5):")
    print("  Y (meter) - arah ATAS")
    print("  ^")
    print("  |  (0, Area_Y)                  (Area_X, Area_Y)")
    print("  +--------------------------------------+")
    print("  |    [Unit 03]            [Unit 04]    |")
    print("  |               X Sumber               |")
    print("  |    [Unit 01]            [Unit 02]    |")
    print("  +--------------------------------------+---> X (meter) - arah KANAN")
    print("(0, 0) Pojok kiri-bawah           (Area_X, 0)")
    print()
    area_x = _prompt_number("Ukuran area ke arah X / lebar (m): ")
    area_y = _prompt_number("Ukuran area ke arah Y / panjang (m): ")
    source = _prompt_point("Sumber debu")
    positions = {unit_id: _prompt_point(unit_id) for unit_id in UNIT_IDS}
    validate_geometry(area_x, area_y, source, positions)
    return SpatialGeometry(area_x, area_y, source, positions)


# ------------------------------------------------------------------------ analysis


def aggregate_samples(
    samples: dict[str, list[float]], statistic: str = "median"
) -> dict[str, float]:
    """Reduce each unit's capture to one representative concentration."""
    if statistic not in {"median", "mean", "max"}:
        raise ValueError("Statistic must be median, mean, or max")
    aggregated: dict[str, float] = {}
    for unit_id in UNIT_IDS:
        values = samples.get(unit_id)
        if not values:
            raise ValueError(f"No readings available for {unit_id}")
        if statistic == "median":
            aggregated[unit_id] = float(median(values))
        elif statistic == "mean":
            aggregated[unit_id] = mean(values)
        else:
            aggregated[unit_id] = max(values)
    return aggregated


def classify_units(samples: dict[str, list[float]]) -> dict[str, str]:
    """Flag units whose data cannot be taken at face value.

    saturated  - many samples pinned at the sensor ceiling: true values are higher
    no signal  - perfectly constant zero: sensor off, disconnected or faulty
    ok         - anything else
    """
    status: dict[str, str] = {}
    for unit_id in UNIT_IDS:
        values = np.asarray(samples[unit_id], dtype=float)
        peak = float(values.max())
        if peak == 0.0:
            status[unit_id] = "no signal"
        elif peak >= SATURATION_MIN_VALUE and np.mean(values >= 0.995 * peak) >= SATURATION_FRACTION:
            status[unit_id] = "saturated"
        else:
            status[unit_id] = "ok"
    return status


def estimate_decay_exponent(
    source: Point,
    sensor_positions: dict[str, Point],
    values: dict[str, float],
    status: dict[str, str],
    units: Sequence[str],
    source_size: Point = (0.0, 0.0),
) -> tuple[float, str]:
    """Fit C ~ r^-k by log-log regression when the sensor distances allow it.

    Needs at least three trustworthy sensors whose distances to the source differ
    by a factor of 1.5 or more. Otherwise the exponent is not identifiable and the
    still-air value k = 1 is used.
    """
    pairs = []
    for unit_id in units:
        x, y = sensor_positions[unit_id]
        radius = float(_distance_to_source(x, y, source, source_size))
        if status[unit_id] == "ok" and values[unit_id] > 0 and radius > 0:
            pairs.append((radius, values[unit_id]))
    if len(pairs) < 3:
        return DEFAULT_EXPONENT, "default: fewer than 3 usable sensors"
    radii = np.array([pair[0] for pair in pairs])
    if radii.max() / radii.min() < 1.5:
        return DEFAULT_EXPONENT, "default: sensors are (almost) equidistant from the source"
    log_r = np.log(radii)
    log_c = np.log([pair[1] for pair in pairs])
    slope, intercept = np.polyfit(log_r, log_c, 1)
    residual = log_c - (slope * log_r + intercept)
    total = float(np.sum((log_c - log_c.mean()) ** 2))
    r_squared = 1.0 - float(np.sum(residual**2)) / total if total > 0 else 0.0
    if r_squared < 0.6 or slope >= 0:
        return DEFAULT_EXPONENT, f"default: distance fit too weak (R2={r_squared:.2f})"
    exponent = min(MAX_EXPONENT, max(MIN_EXPONENT, -float(slope)))
    return exponent, f"fitted from sensors (R2={r_squared:.2f})"


def build_model(
    geometry: SpatialGeometry,
    values: dict[str, float],
    status: dict[str, str],
    *,
    exponent: float | None = None,
    core_radius: float = 1.0,
    excluded: Sequence[str] = (),
) -> DecayModel:
    if not math.isfinite(core_radius) or core_radius <= 0:
        raise ValueError("Core radius must be a finite number greater than zero")
    units = [unit_id for unit_id in UNIT_IDS if unit_id not in excluded]
    if len(units) < 2:
        raise ValueError("At least two units must remain in the model")
    if exponent is None:
        exponent, note = estimate_decay_exponent(
            geometry.source, geometry.sensor_positions, values, status, units, geometry.source_size
        )
    else:
        if not math.isfinite(exponent) or exponent <= 0:
            raise ValueError("Decay exponent must be a finite number greater than zero")
        note = "user-specified"
    sensors = tuple((geometry.sensor_positions[unit_id], values[unit_id]) for unit_id in units)
    return DecayModel(geometry.source, exponent, note, core_radius, sensors, source_size=geometry.source_size)


# -------------------------------------------------------------------------- plots


def _sensor_text(unit_id: str, value: float, state: str, excluded: bool) -> str:
    if state == "saturated":
        text = f"≥{value:.0f}"
    elif state == "no signal":
        text = "0 (no signal)"
    else:
        text = f"{value:.1f}"
    if excluded:
        text += " (not in model)"
    return f"{unit_id}: {text}"


def _model_footnote(
    model: DecayModel,
    status: dict[str, str],
    statistic: str = "median",
    window_label: str = "",
) -> str:
    stat_label = {"median": "Median", "mean": "Mean", "max": "Maximum"}.get(statistic, statistic.capitalize())
    win_part = f" Window: {window_label}." if window_label else ""
    text = (
        f"Model: IDW of C·r^k divided by r^k, k = {model.exponent:.2f} "
        f"({model.exponent_note}); core radius {model.core_radius:g} m. "
        f"{stat_label} of time-aligned readings.{win_part}"
    )
    notes = []
    if "saturated" in status.values():
        notes.append("≥ = sensor saturated, true value is higher")
    if "no signal" in status.values():
        notes.append("check sensors with no signal")
    notes.append("values near the source are extrapolated estimates")
    return text + "\n" + "; ".join(notes).capitalize() + "."


def _field_grid(geometry: SpatialGeometry, model: DecayModel, columns: int):
    rows = max(2, min(MAX_GRID_CELLS * 2, round(columns * geometry.area_y / geometry.area_x)))
    x_values = np.linspace(0.0, geometry.area_x, columns + 1)
    y_values = np.linspace(0.0, geometry.area_y, rows + 1)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    return x_grid, y_grid, model.evaluate(x_grid, y_grid)


def _inside(geometry: SpatialGeometry, point: Point) -> bool:
    return 0.0 <= point[0] <= geometry.area_x and 0.0 <= point[1] <= geometry.area_y


def _save(figure, output_path: Path, preview_path: Path | None = None) -> None:
    try:
        figure.savefig(output_path, format="svg", metadata={"Date": None})
        if preview_path is not None:
            preview_path.parent.mkdir(parents=True, exist_ok=True)
            figure.savefig(preview_path, format="png", dpi=110, bbox_inches="tight")
    finally:
        plt.close(figure)


def write_spatial_svg(
    output_path: Path,
    geometry: SpatialGeometry,
    model: DecayModel,
    sensor_values: dict[str, float],
    status: dict[str, str],
    excluded: Sequence[str] = (),
    *,
    grid_cells: int = 60,
    preview_path: Path | None = None,
    statistic: str = "median",
    window_label: str = "",
    vmax: float | None = None,
) -> None:
    """2D heat map strictly limited to the site area, with contours and a colour bar."""
    x_grid, y_grid, field = _field_grid(geometry, model, min(400, grid_cells * 4))
    scale_max = float(vmax) if (vmax is not None and math.isfinite(vmax) and vmax > 0) else (float(field.max()) or 1.0)
    norm = Normalize(vmin=0.0, vmax=scale_max)

    aspect = geometry.area_y / geometry.area_x
    figure, axes = plt.subplots(figsize=(9.4, max(6.0, 6.2 * min(1.4, max(0.7, aspect)) + 1.9)),
                                layout="constrained")
    figure.get_layout_engine().set(rect=(0.0, 0.07, 1.0, 0.92))
    image = axes.imshow(
        field, origin="lower", extent=(0, geometry.area_x, 0, geometry.area_y),
        cmap=DUST_CMAP, norm=norm, interpolation="bilinear", aspect="equal",
    )
    contours = axes.contour(
        x_grid, y_grid, field, levels=np.linspace(0, scale_max, 9)[1:-1],
        colors="white", linewidths=0.7, alpha=0.8,
    )
    axes.clabel(contours, fmt="%.0f", fontsize=7)
    axes.set_xlim(0, geometry.area_x)
    axes.set_ylim(0, geometry.area_y)
    axes.set_xlabel("X (m)")
    axes.set_ylabel("Y (m)")
    axes.grid(True, color="white", alpha=0.25, linewidth=0.6)
    for spine in axes.spines.values():
        spine.set_linewidth(1.4)

    centre_x, centre_y = geometry.area_x / 2, geometry.area_y / 2
    for unit_id in UNIT_IDS:
        position = geometry.sensor_positions[unit_id]
        if not _inside(geometry, position):
            continue
        axes.scatter(*position, s=90, c="white", edgecolors=INK, linewidths=1.8, zorder=5)
        right = position[0] > centre_x
        top = position[1] > centre_y
        axes.annotate(
            _sensor_text(unit_id, sensor_values[unit_id], status[unit_id], unit_id in excluded),
            xy=position,
            xytext=(-10 if right else 10, -10 if top else 10),
            textcoords="offset points",
            ha="right" if right else "left",
            va="top" if top else "bottom",
            fontsize=8.5, fontweight="bold",
            bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#94a3b8", "alpha": 0.92},
            zorder=6,
        )
    if _inside(geometry, geometry.source):
        sw, sh = geometry.source_size
        if sw > 0 and sh > 0:
            rect = Rectangle(
                (geometry.source[0] - sw / 2.0, geometry.source[1] - sh / 2.0),
                sw,
                sh,
                facecolor="#111827",
                alpha=0.18,
                edgecolor="#111827",
                linewidth=1.8,
                linestyle="--",
                zorder=5,
            )
            axes.add_patch(rect)
            src_label = f"Dust source area ({sw:g}x{sh:g} m)\n≈{model.peak():.0f} (est.)"
        else:
            src_label = f"Dust source\n≈{model.peak():.0f} (est.)"
        axes.scatter(*geometry.source, s=170, marker="X", c="#111827", edgecolors="white",
                     linewidths=1.5, zorder=6)
        src_right = geometry.source[0] > centre_x
        src_top = geometry.source[1] > centre_y
        axes.annotate(
            src_label, xy=geometry.source,
            xytext=(-14 if src_right else 14, -14 if src_top else 14),
            textcoords="offset points",
            ha="right" if src_right else "left",
            va="top" if src_top else "bottom",
            fontsize=8.5, fontweight="bold",
            bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#94a3b8", "alpha": 0.92},
            zorder=6,
        )
    colorbar = figure.colorbar(image, ax=axes, shrink=0.85, pad=0.02)
    colorbar.set_label(UNIT_LABEL)
    title_suffix = f" ({window_label})" if window_label else ""
    axes.set_title(
        f"Indicative dust map – {statistic} readings{title_suffix}",
        loc="left", fontsize=14, fontweight="bold", pad=12,
    )
    figure.text(
        0.02, 0.01, _model_footnote(model, status, statistic=statistic, window_label=window_label),
        fontsize=7.5, color="#475569", va="bottom",
    )
    _save(figure, output_path, preview_path)


def write_spatial_surface_3d_svg(
    output_path: Path,
    geometry: SpatialGeometry,
    model: DecayModel,
    sensor_values: dict[str, float],
    status: dict[str, str],
    excluded: Sequence[str] = (),
    *,
    grid_cells: int = 35,
    preview_path: Path | None = None,
    statistic: str = "median",
    window_label: str = "",
    vmax: float | None = None,
) -> None:
    """3D surface limited to the site area, with stems to each sensor and the source."""
    if not 2 <= grid_cells <= MAX_GRID_CELLS:
        raise ValueError(f"Grid cells must be between 2 and {MAX_GRID_CELLS}")
    columns = min(120, max(grid_cells * 2, 60))
    x_grid, y_grid, field = _field_grid(geometry, model, columns)
    scale_max = float(vmax) if (vmax is not None and math.isfinite(vmax) and vmax > 0) else (float(field.max()) or 1.0)
    norm = Normalize(vmin=0.0, vmax=scale_max)
    z_top = scale_max * 1.12

    figure = plt.figure(figsize=(10.5, 7.6))
    axes = figure.add_subplot(111, projection="3d")
    figure.subplots_adjust(left=0.02, right=0.86, bottom=0.11, top=0.90)
    axes.plot_surface(
        x_grid, y_grid, field, cmap=DUST_CMAP, norm=norm, rcount=min(field.shape[0], 60),
        ccount=min(field.shape[1], 60), linewidth=0, antialiased=True, alpha=0.93,
        shade=False,
    )
    for unit_id in UNIT_IDS:
        position = geometry.sensor_positions[unit_id]
        if not _inside(geometry, position):
            continue
        value = sensor_values[unit_id]
        axes.plot([position[0]] * 2, [position[1]] * 2, [0, value], color=INK, linewidth=1.3, zorder=10)
        axes.scatter(*position, value, s=46, c="white", edgecolors=INK, linewidths=1.6,
                     depthshade=False, zorder=11)
        near_z_axis = position[0] >= geometry.area_x * 0.75 and position[1] >= geometry.area_y * 0.75
        near_left_edge = position[0] <= geometry.area_x * 0.25 and position[1] <= geometry.area_y * 0.25
        label_x = position[0] - geometry.area_x * 0.06 if near_z_axis else (
            position[0] + geometry.area_x * 0.04 if near_left_edge else position[0]
        )
        label_y = position[1] - geometry.area_y * 0.06 if near_z_axis else position[1]
        label_ha = "right" if near_z_axis else ("left" if near_left_edge else "center")
        axes.text(
            label_x, label_y, value + z_top * 0.06,
            _sensor_text(unit_id, value, status[unit_id], unit_id in excluded).replace(": ", "\n"),
            fontsize=8, fontweight="bold", ha=label_ha, va="bottom", zorder=12,
            bbox={"boxstyle": "round,pad=0.2", "facecolor": "white", "edgecolor": "#94a3b8", "alpha": 0.92},
        )
    if _inside(geometry, geometry.source):
        peak = model.peak()
        sw, sh = geometry.source_size
        if sw > 0 and sh > 0:
            x0, x1 = geometry.source[0] - sw / 2.0, geometry.source[0] + sw / 2.0
            y0, y1 = geometry.source[1] - sh / 2.0, geometry.source[1] + sh / 2.0
            axes.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], [0, 0, 0, 0, 0],
                      color="#111827", linewidth=1.6, linestyle="--", zorder=10)
        axes.plot([geometry.source[0]] * 2, [geometry.source[1]] * 2, [0, peak],
                  color="#111827", linewidth=1.3, linestyle="--", zorder=10)
        axes.scatter(*geometry.source, 0.0, s=90, marker="X", c="#d62728", edgecolors=INK,
                     linewidths=1.0, depthshade=False, zorder=11)
        axes.text(geometry.source[0], geometry.source[1], peak + z_top * 0.05,
                  f"Dust source\n≈{peak:.0f} (est.)", fontsize=8, fontweight="bold",
                  ha="center", va="bottom", zorder=12,
                  bbox={"boxstyle": "round,pad=0.2", "facecolor": "white", "edgecolor": "#94a3b8", "alpha": 0.92})

    axes.set_xlim(0, geometry.area_x)
    axes.set_ylim(0, geometry.area_y)
    axes.set_zlim(0, z_top)
    axes.set_xlabel("X (m)", labelpad=8)
    axes.set_ylabel("Y (m)", labelpad=8)
    axes.set_zlabel("Dust (µg/m³)", labelpad=8)
    axes.set_box_aspect((geometry.area_x, geometry.area_y, max(geometry.area_x, geometry.area_y) * 0.7))
    axes.view_init(elev=27, azim=-58)
    for axis in (axes.xaxis, axes.yaxis, axes.zaxis):
        axis.set_pane_color((0.97, 0.98, 0.99, 1.0))
    figure.colorbar(ScalarMappable(norm=norm, cmap=DUST_CMAP), ax=axes, shrink=0.6, pad=0.10,
                    fraction=0.035, label=UNIT_LABEL)
    title_suffix = f" ({window_label})" if window_label else ""
    figure.suptitle(
        f"3D interpolated dust surface – {statistic} readings{title_suffix}",
        x=0.03, y=0.965, ha="left", fontsize=14, fontweight="bold",
    )
    figure.text(
        0.03, 0.015, _model_footnote(model, status, statistic=statistic, window_label=window_label),
        fontsize=7.5, color="#475569", va="bottom",
    )
    _save(figure, output_path, preview_path)


def write_readings_3d_lines_svg(
    output_path: Path,
    sensor_readings: dict[str, list[float]],
    status: dict[str, str],
    timestamps: list[datetime] | None = None,
    *,
    preview_path: Path | None = None,
) -> None:
    """3D time series: one filled ribbon per unit along a real time axis."""
    if set(sensor_readings) != set(UNIT_IDS):
        raise ValueError(f"Provide readings for each: {', '.join(UNIT_IDS)}")
    if any(not values for values in sensor_readings.values()):
        raise ValueError("Each unit must have at least one reading")
    if any(not math.isfinite(v) or v < 0 for values in sensor_readings.values() for v in values):
        raise ValueError("Dust readings must be finite and non-negative")

    count = max(len(values) for values in sensor_readings.values())
    if timestamps is not None and len(timestamps) == count:
        time_axis = np.array([(stamp - timestamps[0]).total_seconds() for stamp in timestamps])
        x_label = "Time (HH:MM:SS)"
    else:
        timestamps = None
        time_axis = np.arange(count, dtype=float)
        x_label = "Sample index (one per shared timestamp)"
    z_max = max(max(values) for values in sensor_readings.values()) or 1.0

    figure = plt.figure(figsize=(11, 7.4))
    axes = figure.add_subplot(111, projection="3d")
    figure.subplots_adjust(left=0.02, right=0.94, bottom=0.09, top=0.81)
    handles = []
    for unit_index, (unit_id, color) in enumerate(zip(UNIT_IDS, UNIT_COLORS), start=1):
        values = np.asarray(sensor_readings[unit_id], dtype=float)
        t = time_axis[: len(values)]
        vertices = [[(t[0], 0.0), *zip(t, values), (t[-1], 0.0)]]
        axes.add_collection3d(
            PolyCollection(vertices, facecolors=color, alpha=0.28, edgecolors="none"),
            zs=[unit_index], zdir="y",
        )
        axes.plot(t, np.full_like(t, unit_index), values, color=color, linewidth=1.5)
        label = unit_id
        if status[unit_id] == "saturated":
            label += f" – saturated (≈{values.max():.0f})"
        elif status[unit_id] == "no signal":
            label += " – constant 0 (check sensor)"
        handles.append(Line2D([0], [0], color=color, linewidth=3, label=label))

    axes.set_xlim(time_axis[0], time_axis[-1])
    axes.set_ylim(0.5, len(UNIT_IDS) + 0.5)
    axes.set_zlim(0, z_max * 1.05)
    if timestamps is not None:
        tick_positions = np.linspace(0, count - 1, min(6, count)).round().astype(int)
        axes.set_xticks(time_axis[tick_positions])
        axes.set_xticklabels([timestamps[i].strftime("%H:%M:%S") for i in tick_positions], fontsize=8)
    axes.set_yticks(range(1, len(UNIT_IDS) + 1))
    axes.set_yticklabels(UNIT_IDS, fontsize=8)
    axes.set_xlabel(x_label, labelpad=12)
    axes.set_zlabel("Dust (µg/m³)", labelpad=8)
    axes.set_box_aspect((3.0, 1.7, 1.25))
    axes.view_init(elev=24, azim=-62)
    for axis in (axes.xaxis, axes.yaxis, axes.zaxis):
        axis.set_pane_color((0.97, 0.98, 0.99, 1.0))
    figure.legend(
        handles=handles, loc="upper left", bbox_to_anchor=(0.03, 0.92),
        ncol=2, fontsize=8.5, frameon=True, columnspacing=1.5,
    )
    figure.suptitle("3D dust readings over time by unit", x=0.03, y=0.97,
                    ha="left", fontsize=15, fontweight="bold")
    span = f"{count} time-aligned samples per unit"
    if timestamps is not None:
        span += f", {timestamps[0]:%H:%M:%S}–{timestamps[-1]:%H:%M:%S}"
    figure.text(0.03, 0.015, span + ". Each ribbon is one monitor; all units share the same timestamps.",
                fontsize=8, color="#475569", va="bottom")
    _save(figure, output_path, preview_path)


def slice_samples_by_window(
    samples: dict[str, list[float]],
    timestamps: list[datetime] | None,
    window_minutes: int,
) -> list[tuple[str, str, dict[str, list[float]]]]:
    """Split aligned samples into time windows of *window_minutes* (0 = full dataset).

    Returns list of (file_suffix, display_label, sub_samples).
    """
    if window_minutes < 0:
        raise ValueError("Window minutes must be 0 (all data) or a positive integer")
    if window_minutes == 0:
        return [("", "", samples)]

    count = len(samples[UNIT_IDS[0]])
    window_sec = window_minutes * 60
    buckets: dict[int, list[int]] = {}
    if timestamps is not None and len(timestamps) == count:
        t0 = timestamps[0]
        for idx, stamp in enumerate(timestamps):
            bucket = int(max(0.0, (stamp - t0).total_seconds()) // window_sec)
            buckets.setdefault(bucket, []).append(idx)
    else:
        for idx in range(count):
            bucket = idx // window_sec
            buckets.setdefault(bucket, []).append(idx)

    slices: list[tuple[str, str, dict[str, list[float]]]] = []
    for seq, bucket_idx in enumerate(sorted(buckets), start=1):
        indices = buckets[bucket_idx]
        sub = {unit_id: [samples[unit_id][i] for i in indices] for unit_id in UNIT_IDS}
        if timestamps is not None and len(timestamps) == count:
            t_start = timestamps[indices[0]]
            t_end = timestamps[indices[-1]]
            suffix = f"_{seq:02d}_{t_start:%H%M%S}_{t_end:%H%M%S}"
            label = f"Segmen {seq:02d}: {t_start:%H:%M:%S}-{t_end:%H:%M:%S}"
        else:
            suffix = f"_{seq:02d}"
            label = f"Segmen {seq:02d} ({window_minutes}m)"
        slices.append((suffix, label, sub))
    return slices


def generate_maps(
    samples: dict[str, list[float]],
    geometry: SpatialGeometry,
    output_directory: Path,
    *,
    timestamps: list[datetime] | None = None,
    grid_cells: int = 60,
    decay_exponent: float | None = None,
    core_radius: float = 1.0,
    excluded: Sequence[str] = (),
    preview_directory: Path | None = None,
    statistic: str = "median",
    window_minutes: int = 0,
) -> tuple[Path, Path, Path, DecayModel, dict[str, str]]:
    """Generate spatial maps (full or per time window) and a 3D time-series plot."""
    if not 2 <= grid_cells <= MAX_GRID_CELLS:
        raise ValueError(f"Grid cells must be between 2 and {MAX_GRID_CELLS}")
    if statistic not in {"median", "mean", "max"}:
        raise ValueError("Statistic must be median, mean, or max")

    overall_values = aggregate_samples(samples, statistic)
    overall_status = classify_units(samples)
    overall_model = build_model(
        geometry, overall_values, overall_status,
        exponent=decay_exponent, core_radius=core_radius, excluded=excluded,
    )
    output_directory.mkdir(parents=True, exist_ok=True)

    slices = slice_samples_by_window(samples, timestamps, window_minutes)
    prepared: list[tuple[str, str, dict[str, float], dict[str, str], DecayModel]] = []
    for suffix, win_label, sub_samples in slices:
        if suffix == "":
            sub_values, sub_status, sub_model = overall_values, overall_status, overall_model
        else:
            sub_values = aggregate_samples(sub_samples, statistic)
            sub_status = classify_units(sub_samples)
            sub_model = build_model(
                geometry, sub_values, sub_status,
                exponent=decay_exponent, core_radius=core_radius, excluded=excluded,
            )
        prepared.append((suffix, win_label, sub_values, sub_status, sub_model))

    # Shared color/Z scale across all segments (and between 2D & 3D) for consistent visual comparison
    cols_2d = min(400, grid_cells * 4)
    cols_3d = min(120, max(grid_cells * 2, 60))
    shared_vmax = 0.0
    for _, _, sub_values, _, sub_model in prepared:
        _, _, f2d = _field_grid(geometry, sub_model, cols_2d)
        _, _, f3d = _field_grid(geometry, sub_model, cols_3d)
        shared_vmax = max(shared_vmax, float(f2d.max()), float(f3d.max()), max(sub_values.values(), default=0.0))
    shared_vmax = shared_vmax or 1.0

    first_2d: Path | None = None
    first_3d: Path | None = None
    for suffix, win_label, sub_values, sub_status, sub_model in prepared:
        map_2d = output_directory / f"dust_map_2d{suffix}.svg"
        map_3d = output_directory / f"dust_map_3d{suffix}.svg"
        p_2d = (preview_directory / f"dust_map_2d{suffix}.png") if preview_directory is not None else None
        p_3d = (preview_directory / f"dust_map_3d{suffix}.png") if preview_directory is not None else None
        write_spatial_svg(
            map_2d, geometry, sub_model, sub_values, sub_status, excluded,
            grid_cells=grid_cells, preview_path=p_2d, statistic=statistic, window_label=win_label,
            vmax=shared_vmax,
        )
        write_spatial_surface_3d_svg(
            map_3d, geometry, sub_model, sub_values, sub_status, excluded,
            grid_cells=grid_cells, preview_path=p_3d, statistic=statistic, window_label=win_label,
            vmax=shared_vmax,
        )
        if first_2d is None:
            first_2d, first_3d = map_2d, map_3d

    time_series_3d = output_directory / "dust_readings_3d_lines.svg"
    p_ts = (preview_directory / "dust_readings_3d_lines.png") if preview_directory is not None else None
    write_readings_3d_lines_svg(time_series_3d, samples, overall_status, timestamps, preview_path=p_ts)
    assert first_2d is not None and first_3d is not None
    return first_2d, first_3d, time_series_3d, overall_model, overall_status


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Generate two spatial dust maps and one 3D time-series plot."
    )
    parser.add_argument("--workbook", type=Path,
                        help="Excel workbook (from build_readings.py) with Readings, Sensors, and Area sheets")
    parser.add_argument("--output-dir", type=Path, help="directory where all three SVG plots will be saved")
    parser.add_argument("--coordinates", choices=("excel", "form"),
                        help="read coordinates from the workbook or enter them in the terminal")
    parser.add_argument("--grid-cells", type=int, default=60,
                        help=f"map resolution along X (default: 60, range: 2-{MAX_GRID_CELLS})")
    parser.add_argument("--decay-exponent", type=float,
                        help="k in C ~ 1/r^k (default: fitted if sensor distances allow, otherwise 1.0; "
                             "about 1 in still air, up to 2 inside a wind-driven plume)")
    parser.add_argument("--core-radius", type=float, default=1.0,
                        help="softening radius in m around the source that keeps the peak finite (default: 1.0)")
    parser.add_argument("--exclude-units", nargs="*", default=[], metavar="UNIT",
                        help='units left out of the spatial model, e.g. --exclude-units "Unit 04"')
    parser.add_argument("--statistic", choices=("median", "mean", "max"), default="median",
                        help="per-unit summary statistic for spatial maps (default: median)")
    parser.add_argument("--window-minutes", type=int, default=0,
                        help="split spatial maps into N-minute intervals (0 = entire dataset, e.g. 1, 5, 10)")
    parser.add_argument("--preview-dir", type=Path,
                        help="optional directory to also save PNG previews from the same figures")
    arguments = parser.parse_args(argv)
    if not 2 <= arguments.grid_cells <= MAX_GRID_CELLS:
        parser.error(f"--grid-cells must be between 2 and {MAX_GRID_CELLS}")
    if arguments.window_minutes < 0:
        parser.error("--window-minutes must be 0 or a positive integer")
    unknown = [unit for unit in arguments.exclude_units if unit not in UNIT_IDS]
    if unknown:
        parser.error(f"Unknown unit(s) in --exclude-units: {', '.join(unknown)}")

    default_workbooks = (
        sorted(DEFAULT_EXCEL_DIR.glob("dust_monitoring_*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
        if DEFAULT_EXCEL_DIR.is_dir()
        else []
    )
    default_workbook = default_workbooks[0] if default_workbooks else None
    if arguments.workbook is None:
        prompt = f"Excel workbook path [{default_workbook.name}]: " if default_workbook else "Excel workbook path: "
        entered_path = input(prompt).strip()
        if entered_path:
            workbook_path = Path(entered_path).expanduser()
        elif default_workbook is not None:
            workbook_path = default_workbook
        else:
            parser.error(f"No Excel workbook found in {DEFAULT_EXCEL_DIR}")
    else:
        workbook_path = arguments.workbook.expanduser()
    if not workbook_path.is_file():
        parser.error(f"Excel workbook does not exist: {workbook_path}")

    samples, timestamps = load_readings_from_excel(workbook_path)
    print(f"Loaded measurements from {workbook_path}:")
    for unit_id in UNIT_IDS:
        print(f"  {unit_id}: {len(samples[unit_id])} samples")

    coordinate_source = arguments.coordinates
    if coordinate_source is None:
        choice = input("Coordinates: [1] Excel workbook (recommended), [2] enter now [1]: ").strip()
        if choice in {"", "1", "excel"}:
            coordinate_source = "excel"
        elif choice in {"2", "form"}:
            coordinate_source = "form"
        else:
            raise ValueError("Choose 1 for Excel coordinates or 2 to enter coordinates")
    geometry = load_geometry_from_excel(workbook_path) if coordinate_source == "excel" else prompt_geometry()

    output_directory = arguments.output_dir
    if output_directory is None:
        stem = workbook_path.stem.replace("dust_monitoring_", "")
        default_output_directory = DEFAULT_PLOT_DIR / f"plot_{stem}"
        entered = input(f"Output folder [{default_output_directory}]: ").strip()
        output_directory = Path(entered).expanduser() if entered else default_output_directory

    map_2d, map_3d, time_series_3d, model, status = generate_maps(
        samples, geometry, output_directory, timestamps=timestamps,
        grid_cells=arguments.grid_cells, decay_exponent=arguments.decay_exponent,
        core_radius=arguments.core_radius, excluded=arguments.exclude_units,
        preview_directory=arguments.preview_dir.expanduser() if arguments.preview_dir else None,
        statistic=arguments.statistic,
        window_minutes=arguments.window_minutes,
    )

    print(f"Representative values ({arguments.statistic}, ug/m3):")
    for unit_id, value in aggregate_samples(samples, arguments.statistic).items():
        flag = {"saturated": "  <- sensor saturated, true value is higher",
                "no signal": "  <- constant 0, check this sensor"}.get(status[unit_id], "")
        print(f"  {unit_id}: {value:.1f}{flag}")
    print(f"Decay exponent k = {model.exponent:.2f} ({model.exponent_note}); core radius {model.core_radius:g} m")
    print(f"Estimated value at the source: {model.peak():.0f} ug/m3 (extrapolation, treat as indicative)")
    print("  sensitivity to k:", ", ".join(
        f"k={k:g} -> {DecayModel(model.source, k, '', model.core_radius, model.sensors).peak():.0f}"
        for k in (1.0, 1.5, 2.0)))
    outside = [u for u in UNIT_IDS if not _inside(geometry, geometry.sensor_positions[u])]
    if outside:
        print(f"  NOTE: {', '.join(outside)} lie outside the area; used in the model but not drawn.")
    if arguments.window_minutes > 0:
        slices = slice_samples_by_window(samples, timestamps, arguments.window_minutes)
        print(f"Generated {len(slices)} time-window map pair(s) (every {arguments.window_minutes} minute(s)):")
        for suffix, _, _ in slices:
            print(f"2D map saved to {output_directory / f'dust_map_2d{suffix}.svg'}")
            print(f"3D map saved to {output_directory / f'dust_map_3d{suffix}.svg'}")
    else:
        print(f"2D map saved to {map_2d}")
        print(f"3D map saved to {map_3d}")
    print(f"3D time-series plot saved to {time_series_3d}")


if __name__ == "__main__":
    try:
        main()
    except EOFError:
        print("Input ended before map generation.", file=sys.stderr)
        raise SystemExit(2)
    except (InvalidFileException, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(2)
