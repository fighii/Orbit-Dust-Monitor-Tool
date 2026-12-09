"""Unit tests for core scripts: orbit_dust_tool, import_sdcard, and automation_plot."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import queue
import sys
import tempfile
import unittest
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[1]
CAL_DIR = ROOT_DIR / "script" / "calibration_and_upload"
PLOT_DIR = ROOT_DIR / "script" / "automation_plot"

for path in (str(CAL_DIR), str(PLOT_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

import import_sdcard  # noqa: E402
import orbit_dust_tool as cal_tool  # noqa: E402

HAS_PLOT_DEPS = all(
    importlib.util.find_spec(pkg) is not None for pkg in ("openpyxl", "numpy", "matplotlib")
)


class TestOrbitDustTool(unittest.TestCase):
    def test_patch_main_on_real_firmware_and_banner_comment_sanitization(self) -> None:
        fw_path = CAL_DIR / "firmware" / "main" / "main.ino"
        src = fw_path.read_text(encoding="utf-8")
        cals = {
            1: {"median_adc": 80, "measured_voltage": 0.3906, "ambient_ug": 8.0, "date": "2026-12-09"},
            2: {"median_adc": 90, "voltage": 0.4395, "date": "2026-12-09"},
        }
        with mock.patch.object(cal_tool, "BANNER", "ORBIT */ TEST"):
            patched = cal_tool.patch_main(src, 2, cals, 170.0, 1500, "2026-12-09 10:00:00")
        self.assertIn("const uint8_t monitorUnitId = 2;", patched)
        self.assertIn("const unsigned long outputInterval = 1500;", patched)
        self.assertIn("ORBIT * / TEST", patched)
        self.assertIn("const bool sensorCalibratedByUnit[] = {true, true, false, false};", patched)

    def test_effective_zero_voltage_clamps_to_zero(self) -> None:
        cal = {"measured_voltage": 0.05, "ambient_ug": 22.0}
        self.assertEqual(cal_tool.effective_zero_voltage(cal, sensitivity=170.0), 0.0)

    def test_serial_stream_open_uses_fresh_queue_per_attempt(self) -> None:
        class FakeProc:
            def __init__(self, alive: bool, lines: list[str]) -> None:
                self._alive = alive
                self.stdout = iter(lines)

            def poll(self):
                return None if self._alive else 1

        procs = [FakeProc(False, []), FakeProc(True, ["LIVE,1,85\n"])]
        ss = cal_tool.SerialStream("/dev/ttyUSB0", "arduino:avr:uno")
        with (
            mock.patch.object(cal_tool, "cli_path", return_value="arduino-cli"),
            mock.patch.object(cal_tool.subprocess, "Popen", side_effect=procs),
            mock.patch.object(cal_tool.time, "sleep"),
        ):
            self.assertTrue(ss.open())
            first_line = next(ss.lines(2.0))
            self.assertEqual(first_line, "LIVE,1,85")


class TestImportSdcard(unittest.TestCase):
    def test_import_deduplicates_renames_and_reports_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src_dir = base / "sd"
            dest_dir = base / "dest"
            src_dir.mkdir()
            dest_dir.mkdir()

            csv_a = src_dir / "U1120901.CSV"
            csv_a.write_text(
                "Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3\n"
                "1,2026-12-09T10:00:01,Unit 01,12.3\n",
                encoding="utf-8",
            )
            missing = src_dir / "MISSING.CSV"

            first = import_sdcard.import_csv_files([{"path": csv_a}, {"path": missing}], dest_dir)
            self.assertEqual(len(first["copied"]), 1)
            self.assertEqual(len(first["failed"]), 1)

            second = import_sdcard.import_csv_files([{"path": csv_a}], dest_dir)
            self.assertEqual(len(second["skipped"]), 1)

            csv_a.write_text(
                "Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3\n"
                "1,2026-12-09T10:00:01,Unit 01,99.9\n",
                encoding="utf-8",
            )
            third = import_sdcard.import_csv_files([{"path": csv_a}], dest_dir)
            self.assertEqual(len(third["renamed"]), 1)
            self.assertEqual(third["renamed"][0][1].name, "U1120901_2.CSV")


@unittest.skipUnless(HAS_PLOT_DEPS, "openpyxl/numpy/matplotlib not installed in active interpreter")
class TestAutomationPlotCore(unittest.TestCase):
    def test_build_readings_all_files_option_skips_non_logger_csv(self) -> None:
        import build_readings

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = []
            for idx in range(1, 5):
                p = base / f"U{idx}120901.CSV"
                lines = ["Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3"]
                for sec in range(10):
                    lines.append(f"{sec},2026-12-09T10:00:{sec:02d},Unit 0{idx},{10.0 + idx}")
                p.write_text("\n".join(lines) + "\n", encoding="utf-8")
                paths.append(p)
            junk = base / "notes.csv"
            junk.write_text("colA,colB\n1,2\n", encoding="utf-8")
            paths.append(junk)

            with mock.patch("builtins.input", side_effect=["t", "0"]):
                chosen, window = build_readings.select_session_files(paths, assume_yes=False)
            self.assertIsNone(window)
            self.assertNotIn(junk, chosen)
            self.assertEqual(len(chosen), 4)

            meta = build_readings.describe_sessions_json([base])
            self.assertEqual(len(meta["sessions"]), 1)
            self.assertEqual(meta["sessions"][0]["date"], "2026-12-09")
            self.assertEqual(meta["sessions"][0]["duration_s"], 10)
            self.assertEqual(len(meta["sessions"][0]["files"]), 4)
            self.assertEqual(meta["skipped"], ["notes.csv"])

            chosen_1, win_1 = build_readings.select_session_files(paths, assume_yes=True, session_index=1)
            self.assertEqual(len(chosen_1), 4)
            self.assertIsNotNone(win_1)

    def test_main_rejects_boolean_excel_values_and_generates_previews(self) -> None:
        from openpyxl import Workbook
        import main as plot_main

        self.assertRaises(ValueError, plot_main._parse_excel_float, True)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            out_dir = base / "out"
            prev_dir = out_dir / ".preview"
            samples = {
                "Unit 01": [100.0, 105.0, 102.0],
                "Unit 02": [60.0, 62.0, 61.0],
                "Unit 03": [30.0, 31.0, 29.0],
                "Unit 04": [20.0, 22.0, 21.0],
            }
            geom = plot_main.SpatialGeometry(
                area_x=10.0,
                area_y=10.0,
                source=(5.0, 5.0),
                sensor_positions={
                    "Unit 01": (4.0, 5.0),
                    "Unit 02": (3.0, 5.0),
                    "Unit 03": (1.0, 5.0),
                    "Unit 04": (0.5, 5.0),
                },
            )
            plot_main.generate_maps(
                samples, geom, out_dir, grid_cells=10, preview_directory=prev_dir
            )
            for stem in ("dust_map_2d", "dust_map_3d", "dust_readings_3d_lines"):
                self.assertTrue((out_dir / f"{stem}.svg").is_file())
                self.assertTrue((prev_dir / f"{stem}.png").is_file())

            # Multi-window (per 1 minute) generates one 2D+3D pair per minute slice
            from datetime import datetime, timedelta

            t0 = datetime(2026, 12, 9, 13, 0, 0)
            ts_150 = [t0 + timedelta(seconds=s) for s in range(150)]  # 2.5 min => 3 slices
            samples_150 = {
                "Unit 01": [100.0 + (s % 5) for s in range(150)],
                "Unit 02": [60.0 for _ in range(150)],
                "Unit 03": [30.0 for _ in range(150)],
                "Unit 04": [20.0 for _ in range(150)],
            }
            win_out = base / "out_1m"
            win_prev = win_out / ".preview"
            plot_main.generate_maps(
                samples_150,
                geom,
                win_out,
                timestamps=ts_150,
                grid_cells=8,
                preview_directory=win_prev,
                statistic="mean",
                window_minutes=1,
            )
            self.assertEqual(len(list(win_out.glob("dust_map_2d_*.svg"))), 3)
            self.assertEqual(len(list(win_out.glob("dust_map_3d_*.svg"))), 3)
            self.assertEqual(len(list(win_prev.glob("dust_map_2d_*.png"))), 3)
            self.assertTrue((win_out / "dust_readings_3d_lines.svg").is_file())

            # Area source (non-zero source_size) evaluates zero distance inside rectangle & renders cleanly
            area_geom = plot_main.SpatialGeometry(
                area_x=10.0,
                area_y=10.0,
                source=(5.0, 5.0),
                sensor_positions=geom.sensor_positions,
                source_size=(2.0, 2.0),
            )
            self.assertEqual(float(plot_main._distance_to_source(5.5, 5.5, (5.0, 5.0), (2.0, 2.0))), 0.0)
            self.assertAlmostEqual(float(plot_main._distance_to_source(7.0, 5.0, (5.0, 5.0), (2.0, 2.0))), 1.0)
            area_out = base / "out_area_src"
            plot_main.generate_maps(samples, area_geom, area_out, grid_cells=8)
            self.assertTrue((area_out / "dust_map_2d.svg").is_file())
            self.assertTrue((area_out / "dust_map_3d.svg").is_file())

            # cek_koordinat handles missing Monitor_ID / Parameter headers without KeyError
            import cek_koordinat

            bad_wb = base / "bad.xlsx"
            wb = Workbook()
            ws1 = wb.active
            ws1.title = "Sensors"
            ws1.append(["WrongHeader", "X_m", "Y_m"])
            ws1.append(["Unit 01", 1, 2])
            ws2 = wb.create_sheet("Area")
            ws2.append(["WrongParam", "Value"])
            ws2.append(["Area_X_m", 10])
            wb.save(bad_wb)

            with mock.patch.object(sys, "argv", ["cek_koordinat.py", str(bad_wb)]):
                self.assertEqual(cek_koordinat.main(), 1)


if __name__ == "__main__":
    unittest.main()
