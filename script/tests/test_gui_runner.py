"""Unit tests for script/gui_app/runner.py."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
GUI_APP_DIR = ROOT_DIR / "script" / "gui_app"
if str(GUI_APP_DIR) not in sys.path:
    sys.path.insert(0, str(GUI_APP_DIR))

import runner  # noqa: E402


class TestSafeResolveUnder(unittest.TestCase):
    def test_valid_child_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            resolved = runner.safe_resolve_under(base, "sub", "file.xlsx")
            self.assertEqual(resolved, (base / "sub" / "file.xlsx").resolve())

    def test_rejects_traversal_and_outside_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for bad in (
                ("../secret.xlsx",),
                ("sub", "..", "..", "etc", "passwd"),
                ("/etc/passwd",),
                (".",),
                ("",),
            ):
                with self.subTest(bad=bad):
                    with self.assertRaises(ValueError):
                        runner.safe_resolve_under(base, *bad)


class TestListWorkbooks(unittest.TestCase):
    def test_lists_xlsx_newest_first_and_ignores_temp_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            excel_dir = Path(tmp)
            old_wb = excel_dir / "dust_monitoring_old.xlsx"
            new_wb = excel_dir / "dust_monitoring_new.xlsx"
            lock_wb = excel_dir / "~$dust_monitoring_new.xlsx"
            notes = excel_dir / "notes.txt"

            old_wb.write_bytes(b"old")
            new_wb.write_bytes(b"new-content")
            lock_wb.write_bytes(b"lock")
            notes.write_text("ignore", encoding="utf-8")

            os.utime(old_wb, (1_700_000_000, 1_700_000_000))
            os.utime(new_wb, (1_700_001_000, 1_700_001_000))

            with mock.patch.object(runner, "EXCEL_DIR", excel_dir):
                result = runner.list_workbooks()

            self.assertEqual([item["name"] for item in result], [
                "dust_monitoring_new.xlsx",
                "dust_monitoring_old.xlsx",
            ])
            self.assertIn("size_kb", result[0])
            self.assertIn("modified", result[0])


class TestParseMainOutput(unittest.TestCase):
    def test_parses_metrics_statuses_and_svgs(self) -> None:
        sample_stdout = """Loaded measurements from /tmp/test.xlsx:
  Unit 01: 180 samples
  Unit 02: 180 samples
  Unit 03: 180 samples
  Unit 04: 180 samples
Representative values (median, ug/m3):
  Unit 01: 120.5
  Unit 02: 1000.0  <- sensor saturated, true value is higher
  Unit 03: 0.0  <- constant 0, check this sensor
  Unit 04: 45.2
Decay exponent k = 1.45 (fitted from data); core radius 1 m
Estimated value at the source: 2345 ug/m3 (extrapolation, treat as indicative)
  sensitivity to k: k=1 -> 1500, k=1.5 -> 2400, k=2 -> 3800
2D map saved to /tmp/out/dust_map_2d.svg
3D map saved to /tmp/out/dust_map_3d.svg
3D time-series plot saved to /tmp/out/dust_time_series_3d.svg
"""
        parsed = runner.parse_main_output(sample_stdout)
        self.assertEqual(parsed["units"]["Unit 01"], {"median": 120.5, "status": "ok"})
        self.assertEqual(parsed["units"]["Unit 02"], {"median": 1000.0, "status": "saturated"})
        self.assertEqual(parsed["units"]["Unit 03"], {"median": 0.0, "status": "no signal"})
        self.assertEqual(parsed["units"]["Unit 04"], {"median": 45.2, "status": "ok"})
        self.assertAlmostEqual(parsed["decay_k"], 1.45)
        self.assertEqual(parsed["decay_note"], "fitted from data")
        self.assertAlmostEqual(parsed["core_radius_m"], 1.0)
        self.assertAlmostEqual(parsed["source_peak"], 2345.0)
        self.assertEqual(
            parsed["svgs"],
            ["dust_map_2d.svg", "dust_map_3d.svg", "dust_time_series_3d.svg"],
        )

    def test_ignores_sample_count_lines_when_representative_missing(self) -> None:
        partial_stdout = """Loaded measurements from /tmp/test.xlsx:
  Unit 01: 180 samples
  Unit 02: 180 samples
"""
        parsed = runner.parse_main_output(partial_stdout)
        self.assertEqual(parsed["units"], {})


class TestRunMainScriptValidation(unittest.TestCase):
    def test_rejects_traversal_and_missing_workbook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            excel_dir = base / "excel"
            plot_dir = base / "plot"
            excel_dir.mkdir()
            plot_dir.mkdir()
            valid_wb = excel_dir / "valid.xlsx"
            valid_wb.write_bytes(b"placeholder")

            with (
                mock.patch.object(runner, "EXCEL_DIR", excel_dir),
                mock.patch.object(runner, "PLOT_DIR", plot_dir),
            ):
                res_trav = runner.run_main_script("../escape.xlsx")
                self.assertFalse(res_trav["ok"])
                self.assertIn("escapes", res_trav["error"])

                res_missing = runner.run_main_script("missing.xlsx")
                self.assertFalse(res_missing["ok"])
                self.assertIn("tidak ditemukan", res_missing["error"])

                res_bad_dir = runner.run_main_script("valid.xlsx", {"output_dir_name": "../bad"})
                self.assertFalse(res_bad_dir["ok"])

                res_bad_grid = runner.run_main_script("valid.xlsx", {"grid_cells": 0})
                self.assertFalse(res_bad_grid["ok"])
                self.assertIn("grid_cells", res_bad_grid["error"])

                res_bad_core = runner.run_main_script("valid.xlsx", {"core_radius": -1})
                self.assertFalse(res_bad_core["ok"])
                self.assertIn("core_radius", res_bad_core["error"])

                res_grid_one = runner.run_main_script("valid.xlsx", {"grid_cells": 1})
                self.assertFalse(res_grid_one["ok"])
                self.assertIn("grid_cells", res_grid_one["error"])

                res_bad_decay = runner.run_main_script("valid.xlsx", {"decay_exponent": 0})
                self.assertFalse(res_bad_decay["ok"])
                self.assertIn("decay_exponent", res_bad_decay["error"])

                res_bad_stat = runner.run_main_script("valid.xlsx", {"statistic": "invalid"})
                self.assertFalse(res_bad_stat["ok"])
                self.assertIn("statistic", res_bad_stat["error"])

                res_bad_win = runner.run_main_script("valid.xlsx", {"window_minutes": -5})
                self.assertFalse(res_bad_win["ok"])
                self.assertIn("window_minutes", res_bad_win["error"])

    def test_normalize_geometry_rejects_duplicate_sensor_coords(self) -> None:
        payload = {
            "area": {"Area_X_m": 10, "Area_Y_m": 10, "Dust_Source_X_m": 5, "Dust_Source_Y_m": 5},
            "sensors": {
                "Unit 01": {"X_m": 2, "Y_m": 2},
                "Unit 02": {"X_m": 2, "Y_m": 2},
                "Unit 03": {"X_m": 2, "Y_m": 8},
                "Unit 04": {"X_m": 8, "Y_m": 8},
            },
        }
        with self.assertRaises(ValueError):
            runner._normalize_geometry_payload(payload)


class TestRunSubprocessErrorHandling(unittest.TestCase):
    def test_timeout_and_oserror_return_structured_error(self) -> None:
        import subprocess

        with mock.patch.object(
            subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd=["x"], timeout=5)
        ):
            proc, err = runner._run_subprocess(["x"], timeout=5)
            self.assertIsNone(proc)
            self.assertIsNotNone(err)
            self.assertIn("batas waktu", err)

        with mock.patch.object(subprocess, "run", side_effect=OSError("spawn failed")):
            proc, err = runner._run_subprocess(["x"], timeout=5)
            self.assertIsNone(proc)
            self.assertIsNotNone(err)
            self.assertIn("spawn failed", err)


class TestFrozenAndPreviewHelpers(unittest.TestCase):
    def test_resolve_root_dir_when_frozen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_py = root / "script" / "automation_plot" / "main.py"
            main_py.parent.mkdir(parents=True)
            main_py.write_text("# stub", encoding="utf-8")
            fake_exe = root / "OrbitDustApp.exe"
            with (
                mock.patch.object(runner.sys, "frozen", True, create=True),
                mock.patch.object(runner.sys, "executable", str(fake_exe)),
            ):
                self.assertEqual(runner._resolve_root_dir(), root.resolve())

    def test_generate_png_previews_rejects_traversal(self) -> None:
        res = runner.generate_png_previews("../evil.xlsx", "plot_1")
        self.assertFalse(res["ok"])
        self.assertIn("escapes", res["error"])


class TestUnifiedBackendBridges(unittest.TestCase):
    def test_get_arduino_status_and_settings_validation(self) -> None:
        st = runner.get_arduino_status()
        self.assertIn("boards", st)
        self.assertIn("room_presets", st)
        self.assertEqual(set(st["calibrations"].keys()), {1, 2, 3, 4})

        bad = runner.save_arduino_settings(
            fqbn="arduino:avr:uno",
            port="",
            warmup_s=9999,
            dust_sensitivity=170.0,
            output_interval_ms=1000,
        )
        self.assertFalse(bad["ok"])

    def test_scan_and_copy_sd_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sd_dir = base / "sd"
            dest_dir = base / "csv_data"
            sd_dir.mkdir()
            dest_dir.mkdir()
            sample = sd_dir / "U1120901.CSV"
            sample.write_text(
                "Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3\n"
                "1,2026-12-09T10:00:01,Unit 01,15.5\n",
                encoding="utf-8",
            )
            scanned = runner.scan_sd_folder(str(sd_dir))
            self.assertTrue(scanned["ok"])
            self.assertEqual(len(scanned["files"]), 1)
            self.assertEqual(scanned["files"][0]["unit"], "Unit 01")

            with mock.patch.object(runner, "CSV_DIR", dest_dir):
                copied = runner.copy_sd_csvs([scanned["files"][0]["path"]])
            self.assertTrue(copied["ok"])
            self.assertEqual(copied["copied"], ["U1120901.CSV"])


class TestFletAppSmoke(unittest.TestCase):
    def test_flet_module_palettes_and_theme_pref(self) -> None:
        try:
            import flet_app  # type: ignore[import-not-found]
        except ImportError:
            self.skipTest("flet not installed in this Python interpreter")

        self.assertEqual(set(flet_app.PALETTES.keys()), {"light", "dark"})
        for mode in ("light", "dark"):
            for key in ("bg", "surface", "header", "border", "ink", "muted", "primary", "accent", "err"):
                self.assertIn(key, flet_app.PALETTES[mode])

        with tempfile.TemporaryDirectory() as tmp:
            pref = Path(tmp) / ".ui_theme"
            with mock.patch.object(flet_app, "THEME_PREF_FILE", pref):
                self.assertEqual(flet_app._load_saved_theme(), "light")
                flet_app._save_theme_pref("dark")
                self.assertEqual(flet_app._load_saved_theme(), "dark")

        self.assertEqual(flet_app._safe_float("3.5", 1.0), 3.5)
        self.assertEqual(flet_app._safe_float("abc", 1.0), 1.0)
        self.assertEqual(flet_app._safe_float("nan", 2.0), 2.0)
        self.assertEqual(flet_app._safe_float(None, 4.0), 4.0)


if __name__ == "__main__":
    unittest.main()
