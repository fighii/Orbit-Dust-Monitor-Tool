"""Native desktop GUI (tkinter) for Orbit Dust Monitor Tool.

Designed as a compact, familiar Windows utility (Rufus-style vertical flow)
using native OS widgets and DPI awareness, packaging cleanly to a single .exe
via PyInstaller (build_exe.bat) with zero external GUI dependencies.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import runner  # noqa: E402

UNIT_IDS = ("Unit 01", "Unit 02", "Unit 03", "Unit 04")
PLOT_TABS = (
    ("dust_map_2d", "Peta Kontur 2D"),
    ("dust_map_3d", "Permukaan 3D"),
    ("dust_readings_3d_lines", "Grafik Waktu 3D"),
)

# Neutral Windows-utility palette (high contrast >= 7:1 on light surface)
C_WIN_BG = "#F0F0F0"
C_SURFACE = "#FFFFFF"
C_BORDER = "#C8C8C8"
C_INK = "#1A1A1A"
C_MUTED = "#555555"
C_ACCENT = "#0067B8"
C_OK = "#107C10"
C_WARN = "#9D5D00"
C_ERR = "#C42B1C"

COMPACT_WIDTH = 440
EXPANDED_WIDTH = 1040
WINDOW_HEIGHT = 650


def enable_windows_dpi_awareness() -> None:
    """Enable per-monitor/system DPI awareness on Windows so text stays sharp."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        except Exception:
            pass


def open_in_os(target: Path) -> None:
    """Open a folder or file in the OS default handler."""
    try:
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(
                ["xdg-open", str(target)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except OSError as exc:
        messagebox.showerror("Gagal Membuka", f"Tidak bisa membuka {target}:\n{exc}")


class OrbitDustNativeApp(tk.Tk):
    """Compact Rufus-style native Windows utility for Orbit Dust Monitor."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Orbit Dust Monitor 1.0")
        self.geometry(f"{COMPACT_WIDTH}x{WINDOW_HEIGHT}")
        self.minsize(COMPACT_WIDTH, 560)

        self._busy = False
        self._adv_open = False
        self._viewer_open = False
        self._photo_refs: dict[str, tk.PhotoImage] = {}
        self._workbooks: list[dict[str, Any]] = []
        self._plot_dirs: list[dict[str, Any]] = []
        self._last_summary_text = "Belum ada hasil analisis pada sesi ini."

        self._setup_native_theme()
        self._build_layout()
        self.after(50, self.refresh_status)

    def _setup_native_theme(self) -> None:
        style = ttk.Style(self)
        available = style.theme_names()
        if os.name == "nt" and "vista" in available:
            style.theme_use("vista")
            self._bg = style.lookup("TFrame", "background") or C_WIN_BG
        elif platform.system() == "Darwin" and "aqua" in available:
            style.theme_use("aqua")
            self._bg = style.lookup("TFrame", "background") or C_WIN_BG
        else:
            if "clam" in available:
                style.theme_use("clam")
            self._bg = C_WIN_BG
            style.configure(".", background=C_WIN_BG, foreground=C_INK, font=("Segoe UI", 9))
            style.configure("TFrame", background=C_WIN_BG)
            style.configure("TLabel", background=C_WIN_BG, foreground=C_INK)
            style.configure("TLabelframe", background=C_WIN_BG, foreground=C_INK)
            style.configure(
                "TLabelframe.Label",
                background=C_WIN_BG,
                foreground=C_INK,
                font=("Segoe UI", 9, "bold"),
            )
            style.configure("TButton", padding=(10, 4))
            style.configure("TCheckbutton", background=C_WIN_BG)
            style.configure("TCombobox", fieldbackground=C_SURFACE)
            style.configure("TEntry", fieldbackground=C_SURFACE)
            style.configure("Horizontal.TProgressbar", background=C_OK, troughcolor="#DFDFDF")

        self.configure(bg=self._bg)
        base_font = ("Segoe UI", 9) if os.name == "nt" else ("DejaVu Sans", 9)
        bold_font = (base_font[0], 9, "bold")
        small_font = (base_font[0], 8)
        self._fonts = {"base": base_font, "bold": bold_font, "small": small_font}

        style.configure("Section.TLabelframe.Label", font=bold_font)
        style.configure("Muted.TLabel", foreground=C_MUTED, font=small_font)
        style.configure("Ok.TLabel", foreground=C_OK, font=small_font)
        style.configure("Warn.TLabel", foreground=C_WARN, font=small_font)
        style.configure("Err.TLabel", foreground=C_ERR, font=small_font)
        style.configure("Start.TButton", font=bold_font, padding=(16, 5))

    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=0, minsize=COMPACT_WIDTH)
        self.columnconfigure(1, weight=0)
        self.rowconfigure(0, weight=1)

        # Left column: compact Rufus-style vertical utility panel
        left = ttk.Frame(self, padding=(12, 10, 12, 10))
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)

        self._build_data_section(left)
        self._build_geometry_section(left)
        self._build_status_section(left)
        self._build_action_bar(left)

        # Right column: collapsible plot viewer (shown on demand or after run)
        self.viewer_frame = ttk.Frame(self, padding=(0, 10, 12, 10))
        self._build_viewer(self.viewer_frame)

    def _build_data_section(self, parent: ttk.Frame) -> None:
        box = ttk.LabelFrame(parent, text="Sumber Data", style="Section.TLabelframe", padding=(10, 6, 10, 8))
        box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        ttk.Label(box, text="Workbook Excel (data/excel)").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 2))

        self.var_workbook = tk.StringVar()
        self.cmb_workbook = ttk.Combobox(box, textvariable=self.var_workbook, state="readonly")
        self.cmb_workbook.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        self.cmb_workbook.bind("<<ComboboxSelected>>", lambda _e: self.load_geometry())

        self.btn_build_excel = ttk.Button(box, text="Buat dari CSV", command=self._on_build_excel)
        self.btn_build_excel.grid(row=1, column=1, sticky="e")

        meta_row = ttk.Frame(box)
        meta_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        meta_row.columnconfigure(0, weight=1)

        self.lbl_step1_info = ttk.Label(meta_row, text="Memeriksa folder data...", style="Muted.TLabel")
        self.lbl_step1_info.grid(row=0, column=0, sticky="w")

        self.lbl_venv = ttk.Label(meta_row, text="Pustaka: memeriksa...", style="Muted.TLabel")
        self.lbl_venv.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.btn_setup_venv = ttk.Button(meta_row, text="Siapkan Pustaka", command=self._on_setup_venv)
        self.btn_setup_venv.grid(row=0, column=1, rowspan=2, sticky="e", padx=(6, 0))
        self.btn_setup_venv.grid_remove()

    def _build_geometry_section(self, parent: ttk.Frame) -> None:
        box = ttk.LabelFrame(
            parent,
            text="Posisi Area & Sensor (meter)",
            style="Section.TLabelframe",
            padding=(10, 6, 10, 8),
        )
        box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        # Area & Source 2x2 grid
        area_grid = ttk.Frame(box)
        area_grid.grid(row=0, column=0, sticky="ew")
        for col in range(2):
            area_grid.columnconfigure(col, weight=1)

        self.geo_vars: dict[str, tk.StringVar] = {}
        area_fields = (
            ("Area_X_m", "Lebar Area X (m)"),
            ("Area_Y_m", "Panjang Area Y (m)"),
            ("Dust_Source_X_m", "Posisi Sumber X (m)"),
            ("Dust_Source_Y_m", "Posisi Sumber Y (m)"),
        )
        for idx, (key, label) in enumerate(area_fields):
            r, c = divmod(idx, 2)
            cell = ttk.Frame(area_grid)
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 8 if c == 0 else 0), pady=(0, 4))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=label, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            var = tk.StringVar()
            var.trace_add("write", lambda *_a: self.draw_denah())
            self.geo_vars[key] = var
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        # Sensor coordinates + active toggle table
        unit_tbl = ttk.Frame(box)
        unit_tbl.grid(row=1, column=0, sticky="ew", pady=(4, 4))
        unit_tbl.columnconfigure(1, weight=1)
        unit_tbl.columnconfigure(2, weight=1)

        ttk.Label(unit_tbl, text="Unit", style="Muted.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Label(unit_tbl, text="X (m)", style="Muted.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 6))
        ttk.Label(unit_tbl, text="Y (m)", style="Muted.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 6))
        ttk.Label(unit_tbl, text="Pakai", style="Muted.TLabel").grid(row=0, column=3)

        self.unit_vars: dict[str, tuple[tk.StringVar, tk.StringVar]] = {}
        self.include_vars: dict[str, tk.BooleanVar] = {}
        for idx, uid in enumerate(UNIT_IDS, start=1):
            ttk.Label(unit_tbl, text=uid).grid(row=idx, column=0, sticky="w", padx=(0, 8), pady=2)
            vx, vy = tk.StringVar(), tk.StringVar()
            vx.trace_add("write", lambda *_a: self.draw_denah())
            vy.trace_add("write", lambda *_a: self.draw_denah())
            self.unit_vars[uid] = (vx, vy)
            ttk.Entry(unit_tbl, textvariable=vx, width=10).grid(row=idx, column=1, sticky="ew", padx=(0, 6), pady=2)
            ttk.Entry(unit_tbl, textvariable=vy, width=10).grid(row=idx, column=2, sticky="ew", padx=(0, 6), pady=2)

            inc_var = tk.BooleanVar(value=True)
            inc_var.trace_add("write", lambda *_a: self.draw_denah())
            self.include_vars[uid] = inc_var
            ttk.Checkbutton(unit_tbl, variable=inc_var).grid(row=idx, column=3, pady=2)

        # Collapsible Rufus-style advanced / denah row
        toggle_row = ttk.Frame(box)
        toggle_row.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        toggle_row.columnconfigure(1, weight=1)

        self.btn_adv = ttk.Button(
            toggle_row,
            text="Tampilkan denah & opsi lanjutan",
            command=self._toggle_advanced,
        )
        self.btn_adv.grid(row=0, column=0, sticky="w")

        self.btn_save_geo = ttk.Button(toggle_row, text="Simpan Excel", command=self._on_save_geometry)
        self.btn_save_geo.grid(row=0, column=2, sticky="e")

        self.lbl_step2_info = ttk.Label(box, text="", style="Muted.TLabel")
        self.lbl_step2_info.grid(row=3, column=0, sticky="w", pady=(3, 0))

        # Collapsible container (hidden by default like Rufus advanced options)
        self.adv_frame = ttk.Frame(box)
        self.adv_frame.columnconfigure(0, weight=1)

        self.denah_canvas = tk.Canvas(
            self.adv_frame,
            height=130,
            bg=C_SURFACE,
            highlightbackground=C_BORDER,
            highlightthickness=1,
        )
        self.denah_canvas.grid(row=0, column=0, sticky="ew", pady=(6, 6))

        adv_inputs = ttk.Frame(self.adv_frame)
        adv_inputs.grid(row=1, column=0, sticky="ew")
        for col in range(3):
            adv_inputs.columnconfigure(col, weight=1)

        self.var_grid_cells = tk.StringVar(value="60")
        self.var_core_radius = tk.StringVar(value="1.0")
        self.var_decay_exp = tk.StringVar(value="")

        for col, (lbl, var) in enumerate(
            (
                ("Grid Cells (2-200)", self.var_grid_cells),
                ("Core Radius (m)", self.var_core_radius),
                ("Decay k (opsional)", self.var_decay_exp),
            )
        ):
            cell = ttk.Frame(adv_inputs)
            cell.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col < 2 else 0))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

    def _build_status_section(self, parent: ttk.Frame) -> None:
        box = ttk.LabelFrame(parent, text="Status", style="Section.TLabelframe", padding=(10, 6, 10, 8))
        box.grid(row=2, column=0, sticky="sew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        self.progress = ttk.Progressbar(box, mode="determinate", maximum=100, value=0)
        self.progress.grid(row=0, column=0, sticky="ew", pady=(2, 4))

        self.lbl_run_status = ttk.Label(box, text="SIAP", style="Muted.TLabel", wraplength=390)
        self.lbl_run_status.grid(row=1, column=0, sticky="w")

    def _build_action_bar(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent)
        bar.grid(row=3, column=0, sticky="ew")
        bar.columnconfigure(3, weight=1)

        ttk.Button(bar, text="Folder Data", command=lambda: open_in_os(runner.DATA_DIR)).grid(
            row=0, column=0, padx=(0, 4)
        )
        ttk.Button(bar, text="Ringkasan", command=self._open_summary_dialog).grid(
            row=0, column=1, padx=(0, 4)
        )
        self.btn_toggle_viewer = ttk.Button(bar, text="Hasil Grafik", command=self._toggle_viewer)
        self.btn_toggle_viewer.grid(row=0, column=2, padx=(0, 4))

        self.btn_run = ttk.Button(bar, text="MULAI", style="Start.TButton", command=self._on_run_main)
        self.btn_run.grid(row=0, column=4, padx=(0, 4))

        self.btn_close = ttk.Button(bar, text="TUTUP", command=self.destroy)
        self.btn_close.grid(row=0, column=5)

    def _build_viewer(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        box = ttk.LabelFrame(
            parent,
            text="Hasil Visualisasi",
            style="Section.TLabelframe",
            padding=(8, 6, 8, 8),
        )
        box.grid(row=0, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(1, weight=1)

        hdr = ttk.Frame(box)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        hdr.columnconfigure(0, weight=1)

        self.var_plot_dir = tk.StringVar()
        self.cmb_plot_dir = ttk.Combobox(hdr, textvariable=self.var_plot_dir, state="readonly")
        self.cmb_plot_dir.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.cmb_plot_dir.bind("<<ComboboxSelected>>", lambda _e: self._on_plot_dir_changed())

        ttk.Button(hdr, text="Buka SVG", command=self._on_open_svg).grid(row=0, column=1, padx=(0, 4))
        ttk.Button(
            hdr,
            text="Buka Folder",
            command=lambda: open_in_os(
                runner.PLOT_DIR / self.var_plot_dir.get() if self.var_plot_dir.get() else runner.PLOT_DIR
            ),
        ).grid(row=0, column=2)

        self.notebook = ttk.Notebook(box)
        self.notebook.grid(row=1, column=0, sticky="nsew")

        self.tab_labels: dict[str, tk.Label] = {}
        for key, title in PLOT_TABS:
            frame = tk.Frame(self.notebook, bg=C_SURFACE)
            lbl = tk.Label(
                frame,
                text="Belum ada pratinjau.\nKlik MULAI untuk membuat peta 2D, permukaan 3D, dan grafik waktu.",
                bg=C_SURFACE,
                fg=C_MUTED,
                font=self._fonts["base"],
                justify="center",
            )
            lbl.pack(fill="both", expand=True, padx=10, pady=10)
            self.notebook.add(frame, text=title)
            self.tab_labels[key] = lbl

    def _toggle_advanced(self) -> None:
        self._adv_open = not self._adv_open
        if self._adv_open:
            self.adv_frame.grid(row=4, column=0, sticky="ew")
            self.btn_adv.configure(text="Sembunyikan denah & opsi lanjutan")
            self.after(20, self.draw_denah)
        else:
            self.adv_frame.grid_forget()
            self.btn_adv.configure(text="Tampilkan denah & opsi lanjutan")

    def _toggle_viewer(self, force_open: bool | None = None) -> None:
        target = (not self._viewer_open) if force_open is None else force_open
        if target == self._viewer_open:
            return
        self._viewer_open = target
        cur_h = max(self.winfo_height(), WINDOW_HEIGHT)
        if self._viewer_open:
            self.columnconfigure(1, weight=1, minsize=560)
            self.viewer_frame.grid(row=0, column=1, sticky="nsew")
            self.btn_toggle_viewer.configure(text="Tutup Grafik")
            self.geometry(f"{EXPANDED_WIDTH}x{cur_h}")
        else:
            self.viewer_frame.grid_forget()
            self.columnconfigure(1, weight=0, minsize=0)
            self.btn_toggle_viewer.configure(text="Hasil Grafik")
            self.geometry(f"{COMPACT_WIDTH}x{cur_h}")

    def _open_summary_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Ringkasan & Log Analisis")
        dlg.geometry("520x320")
        dlg.configure(bg=self._bg)
        dlg.transient(self)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frame = ttk.Frame(dlg, padding=10)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        txt = tk.Text(
            frame,
            bg=C_SURFACE,
            fg=C_INK,
            font=("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9),
            relief="solid",
            borderwidth=1,
            wrap="word",
        )
        txt.insert("1.0", self._last_summary_text)
        txt.configure(state="disabled")
        txt.grid(row=0, column=0, sticky="nsew", pady=(0, 8))

        ttk.Button(frame, text="Tutup", command=dlg.destroy).grid(row=1, column=0, sticky="e")

    def _set_busy(self, busy: bool, status_text: str = "", progress_done: bool = False) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        cmb_state = "disabled" if busy else "readonly"
        self.btn_run.configure(state=state)
        self.btn_build_excel.configure(state=state)
        self.btn_setup_venv.configure(state=state)
        self.btn_save_geo.configure(state=state)
        self.cmb_workbook.configure(state=cmb_state)
        self.cmb_plot_dir.configure(state=cmb_state)

        if busy:
            self.progress.configure(mode="indeterminate")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=100 if progress_done else 0)

        if status_text:
            style = "Ok.TLabel" if progress_done else "Muted.TLabel"
            self.lbl_run_status.configure(text=status_text, style=style)

    def refresh_status(self, preferred_wb: str = "", preferred_plot: str = "") -> None:
        self._workbooks = runner.list_workbooks()
        wb_names = [w["name"] for w in self._workbooks]
        self.cmb_workbook.configure(values=wb_names)
        csv_n = len(runner.list_csv_files())
        if wb_names:
            chosen = preferred_wb if preferred_wb in wb_names else (
                self.var_workbook.get() if self.var_workbook.get() in wb_names else wb_names[0]
            )
            self.var_workbook.set(chosen)
            self.lbl_step1_info.configure(
                text=f"{len(wb_names)} workbook tersedia | {csv_n} file CSV di data/csv_data",
                style="Muted.TLabel",
            )
        else:
            chosen = ""
            self.var_workbook.set("")
            self.lbl_step1_info.configure(
                text=f"Belum ada workbook. Tersedia {csv_n} file CSV, klik Buat dari CSV.",
                style="Warn.TLabel",
            )

        self._plot_dirs = runner.list_plot_dirs()
        plot_names = [p["name"] for p in self._plot_dirs]
        self.cmb_plot_dir.configure(values=plot_names)
        if plot_names:
            chosen_plot = preferred_plot if preferred_plot in plot_names else (
                self.var_plot_dir.get() if self.var_plot_dir.get() in plot_names else plot_names[0]
            )
            self.var_plot_dir.set(chosen_plot)
            self._load_preview_images(chosen_plot)

        def worker() -> None:
            venv_ok = runner.check_venv_ready()
            geo_res = runner.read_excel_geometry(chosen) if (venv_ok and chosen) else None
            self.after(0, lambda: self._apply_status(venv_ok, chosen, geo_res))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_status(self, venv_ok: bool, wb_name: str, geo_res: dict[str, Any] | None) -> None:
        if venv_ok:
            self.lbl_venv.configure(text="Pustaka plot: siap", style="Ok.TLabel")
            self.btn_setup_venv.grid_remove()
        else:
            self.lbl_venv.configure(text="Pustaka plot belum siap (perlu setup)", style="Warn.TLabel")
            self.btn_setup_venv.grid()
        if geo_res is not None and self.var_workbook.get().strip() == wb_name:
            self._apply_geometry(geo_res)

    def load_geometry(self) -> None:
        wb = self.var_workbook.get().strip()
        if not wb:
            return
        self.lbl_step2_info.configure(text="Memuat koordinat dari Excel...", style="Muted.TLabel")

        def worker() -> None:
            res = runner.read_excel_geometry(wb)
            self.after(0, lambda: self._apply_geometry(res, expected_wb=wb))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_geometry(self, res: dict[str, Any], expected_wb: str = "") -> None:
        if expected_wb and self.var_workbook.get().strip() != expected_wb:
            return
        if not res.get("ok"):
            self.lbl_step2_info.configure(text=res.get("error", "Gagal membaca Excel."), style="Err.TLabel")
            return
        area = res.get("area", {})
        for key, var in self.geo_vars.items():
            val = area.get(key)
            var.set("" if val is None else str(val))
        sensors = res.get("sensors", {})
        for uid, (vx, vy) in self.unit_vars.items():
            coords = sensors.get(uid, {})
            xm = coords.get("X_m")
            ym = coords.get("Y_m")
            vx.set("" if xm is None else str(xm))
            vy.set("" if ym is None else str(ym))
        self.lbl_step2_info.configure(text="Koordinat dimuat dari Excel.", style="Ok.TLabel")
        self.draw_denah()

    def _collect_geometry(self) -> dict[str, Any]:
        def _num(raw: str) -> float | None:
            txt = raw.strip()
            if not txt:
                return None
            return float(txt)

        area = {k: _num(v.get()) for k, v in self.geo_vars.items()}
        sensors = {
            uid: {"X_m": _num(vx.get()), "Y_m": _num(vy.get())}
            for uid, (vx, vy) in self.unit_vars.items()
        }
        return {"area": area, "sensors": sensors}

    def draw_denah(self) -> None:
        if not self._adv_open:
            return
        c = self.denah_canvas
        c.delete("all")
        w = max(c.winfo_width(), 360)
        h = max(c.winfo_height(), 126)

        try:
            ax = float(self.geo_vars["Area_X_m"].get() or 10)
            ay = float(self.geo_vars["Area_Y_m"].get() or 10)
        except ValueError:
            ax, ay = 10.0, 10.0
        if not (math.isfinite(ax) and math.isfinite(ay)) or ax <= 0 or ay <= 0:
            ax, ay = 10.0, 10.0

        pad = 18
        scale = min((w - 2 * pad) / ax, (h - 2 * pad) / ay)
        ox = (w - ax * scale) / 2
        oy = (h - ay * scale) / 2

        def to_px(x: float, y: float) -> tuple[float, float]:
            return ox + x * scale, oy + (ay - y) * scale

        x0, y0 = to_px(0, ay)
        x1, y1 = to_px(ax, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=C_INK, width=1.5, fill=C_SURFACE)
        c.create_text(x0 + 4, y1 - 8, text=f"Area {ax:g}x{ay:g} m", anchor="w", fill=C_MUTED, font=self._fonts["small"])

        try:
            sx = float(self.geo_vars["Dust_Source_X_m"].get())
            sy = float(self.geo_vars["Dust_Source_Y_m"].get())
            if math.isfinite(sx) and math.isfinite(sy):
                px, py = to_px(sx, sy)
                c.create_line(px - 5, py - 5, px + 5, py + 5, fill=C_ERR, width=2)
                c.create_line(px - 5, py + 5, px + 5, py - 5, fill=C_ERR, width=2)
                c.create_text(px, py - 10, text="Sumber", fill=C_ERR, font=self._fonts["small"])
        except ValueError:
            pass

        for uid, (vx, vy) in self.unit_vars.items():
            try:
                ux = float(vx.get())
                uy = float(vy.get())
            except ValueError:
                continue
            if not (math.isfinite(ux) and math.isfinite(uy)):
                continue
            px, py = to_px(ux, uy)
            included = self.include_vars[uid].get()
            color = C_ACCENT if included else C_MUTED
            c.create_oval(px - 4, py - 4, px + 4, py + 4, fill=color, outline=C_SURFACE, width=1)
            c.create_text(px + 7, py, text=uid.replace("Unit ", "U"), anchor="w", fill=color, font=self._fonts["small"])

    def _on_setup_venv(self) -> None:
        self._set_busy(True, "Menyiapkan pustaka plot (openpyxl, matplotlib, numpy)...")

        def worker() -> None:
            ok, msg = runner.ensure_venv_ready()
            self.after(0, lambda: self._finish_setup_venv(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_setup_venv(self, ok: bool, msg: str) -> None:
        self._set_busy(False, msg, progress_done=ok)
        if not ok:
            self.lbl_run_status.configure(style="Err.TLabel")
            messagebox.showerror("Setup Pustaka Gagal", msg)
        self.refresh_status()

    def _on_build_excel(self) -> None:
        self._set_busy(True, "Menggabungkan CSV dari data/csv_data ke Excel...")

        def worker() -> None:
            res = runner.build_excel_from_csv(overwrite=False)
            self.after(0, lambda: self._finish_build_excel(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_build_excel(self, res: dict[str, Any]) -> None:
        if not res.get("ok"):
            err = res.get("stderr") or res.get("error") or "Gagal membuat Excel dari CSV."
            self._set_busy(False, "Gagal membuat Excel.")
            self.lbl_run_status.configure(style="Err.TLabel")
            self.lbl_step1_info.configure(text=err, style="Err.TLabel")
            messagebox.showerror("Gagal Membuat Excel", err)
            return
        wb_name = res.get("workbook_name") or ""
        self._set_busy(False, f"Excel siap: {wb_name}", progress_done=True)
        self.lbl_step1_info.configure(text=f"Berhasil dibuat: {wb_name}", style="Ok.TLabel")
        self.refresh_status(preferred_wb=wb_name)

    def _on_save_geometry(self) -> None:
        wb = self.var_workbook.get().strip()
        if not wb:
            messagebox.showwarning("Belum Ada Workbook", "Pilih atau buat workbook Excel terlebih dahulu.")
            return
        try:
            payload = self._collect_geometry()
        except ValueError:
            messagebox.showerror("Input Tidak Valid", "Pastikan semua koordinat berupa angka.")
            return
        self._set_busy(True, "Menyimpan koordinat ke Excel...")

        def worker() -> None:
            res = runner.save_excel_geometry(wb, payload)
            self.after(0, lambda: self._finish_save_geometry(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_save_geometry(self, res: dict[str, Any]) -> None:
        if not res.get("ok"):
            err = res.get("error", "Gagal menyimpan koordinat.")
            self._set_busy(False, "Gagal menyimpan koordinat.")
            self.lbl_run_status.configure(style="Err.TLabel")
            self.lbl_step2_info.configure(text=err, style="Err.TLabel")
            messagebox.showerror("Gagal Simpan", err)
            return
        self._set_busy(False, "Koordinat tersimpan ke Excel.", progress_done=True)
        self.lbl_step2_info.configure(text="Tersimpan ke Excel.", style="Ok.TLabel")

    def _on_run_main(self) -> None:
        wb = self.var_workbook.get().strip()
        if not wb:
            messagebox.showwarning("Belum Ada Workbook", "Pilih workbook Excel terlebih dahulu.")
            return
        try:
            payload = self._collect_geometry()
        except ValueError:
            messagebox.showerror("Input Tidak Valid", "Pastikan semua koordinat berupa angka.")
            return

        try:
            grid_cells = int(self.var_grid_cells.get().strip() or "60")
            core_radius = float(self.var_core_radius.get().strip() or "1.0")
            decay_raw = self.var_decay_exp.get().strip()
            decay_exp = None if decay_raw == "" else float(decay_raw)
        except ValueError:
            messagebox.showerror("Opsi Lanjutan Tidak Valid", "Periksa angka pada opsi lanjutan.")
            return

        opts = {
            "grid_cells": grid_cells,
            "core_radius": core_radius,
            "decay_exponent": decay_exp,
            "exclude_units": [u for u, v in self.include_vars.items() if not v.get()],
            "generate_previews": True,
        }
        self._set_busy(True, "Menyimpan koordinat & membuat peta sebaran debu...")

        def worker() -> None:
            save_res = runner.save_excel_geometry(wb, payload)
            if not save_res.get("ok"):
                self.after(0, lambda: self._finish_run_main(save_res))
                return
            res = runner.run_main_script(wb, opts)
            self.after(0, lambda: self._finish_run_main(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_run_main(self, res: dict[str, Any]) -> None:
        if not res.get("ok"):
            err = res.get("error") or res.get("stderr") or "Gagal menjalankan analisis."
            self._set_busy(False, "Analisis gagal.")
            self.lbl_run_status.configure(style="Err.TLabel")
            self._last_summary_text = err
            messagebox.showerror("Analisis Gagal", err)
            return

        out_name = res.get("output_dir_name", "")
        self._set_busy(False, f"SELESAI - tersimpan di data/plot/{out_name}", progress_done=True)

        summary = res.get("summary") or {}
        lines = [f"Folder hasil: data/plot/{out_name}", ""]
        for uid, info in (summary.get("units") or {}).items():
            lines.append(f"{uid}: {info.get('median')} ug/m3 [{info.get('status')}]")
        if summary.get("decay_k") is not None:
            lines.append(f"Decay k = {summary['decay_k']} ({summary.get('decay_note') or ''})")
        if summary.get("source_peak") is not None:
            lines.append(f"Estimasi puncak sumber: {summary['source_peak']} ug/m3")
        self._last_summary_text = "\n".join(lines) if len(lines) > 2 else (res.get("stdout") or "").strip()

        self._toggle_viewer(force_open=True)
        self.refresh_status(preferred_wb=self.var_workbook.get(), preferred_plot=out_name)

    def _on_plot_dir_changed(self) -> None:
        name = self.var_plot_dir.get().strip()
        if name:
            self._load_preview_images(name)

    def _load_preview_images(self, plot_dir_name: str) -> None:
        preview_dir = runner.PLOT_DIR / plot_dir_name / ".preview"
        self._photo_refs.clear()
        for key, _title in PLOT_TABS:
            lbl = self.tab_labels[key]
            png_path = preview_dir / f"{key}.png"
            if png_path.is_file():
                try:
                    img = tk.PhotoImage(file=str(png_path))
                    w = img.width()
                    if w > 540:
                        factor = max(1, round(w / 520))
                        img = img.subsample(factor, factor)
                    self._photo_refs[key] = img
                    lbl.configure(image=img, text="")
                    continue
                except tk.TclError:
                    pass
            lbl.configure(
                image="",
                text=f"File {key}.svg tersedia di data/plot/{plot_dir_name}.\n"
                "Klik 'Buka SVG' atau jalankan MULAI untuk pratinjau.",
            )

    def _on_open_svg(self) -> None:
        plot_dir = self.var_plot_dir.get().strip()
        if not plot_dir:
            return
        idx = self.notebook.index(self.notebook.select())
        key = PLOT_TABS[idx][0]
        svg_path = runner.PLOT_DIR / plot_dir / f"{key}.svg"
        if svg_path.is_file():
            open_in_os(svg_path)
        else:
            messagebox.showinfo("File Belum Ada", f"File {svg_path.name} tidak ditemukan.")


def main() -> None:
    enable_windows_dpi_awareness()
    app = OrbitDustNativeApp()
    app.mainloop()


if __name__ == "__main__":
    main()
