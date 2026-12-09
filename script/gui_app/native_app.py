"""Unified native desktop GUI (tkinter) for Orbit Dust Monitor Tool.

Replaces start.sh / start.bat (launcher.py) with a compact, Rufus-inspired
native Windows desktop utility covering all 3 modules:
  1. Arduino (Persiapan CLI, Kalibrasi Sensor, Upload Firmware, Monitor Langsung)
  2. Impor Kartu SD (Deteksi drive removable / folder manual, salin aman CSV)
  3. Olah Data & Grafik (Gabung CSV -> Excel -> Peta 2D/3D & Grafik Waktu)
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
from tkinter import filedialog, messagebox, ttk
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

# Neutral Windows-utility palette (WCAG AA/AAA contrast >= 7:1 on light surface)
C_WIN_BG = "#F0F0F0"
C_HEADER_BG = "#E6E9EE"
C_SURFACE = "#FFFFFF"
C_BORDER = "#C8C8C8"
C_INK = "#1A1A1A"
C_MUTED = "#505050"
C_ACCENT = "#0067B8"
C_OK = "#107C10"
C_WARN = "#9D5D00"
C_ERR = "#C42B1C"

COMPACT_WIDTH = 500
EXPANDED_WIDTH = 1100
WINDOW_HEIGHT = 700


def enable_windows_dpi_awareness() -> None:
    """Enable DPI awareness on Windows so text and native controls stay sharp."""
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
    """All-in-one Rufus-style native desktop utility for Orbit Dust Monitor."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Orbit Dust Monitor 1.0")
        self.minsize(COMPACT_WIDTH, 600)

        self._busy = False
        self._plot_adv_open = False
        self._ard_adv_open = False
        self._viewer_open = True
        self._monitoring = False
        self._stop_event = threading.Event()
        self._photo_refs: dict[str, tk.PhotoImage] = {}

        self._boards: list[tuple[str, str]] = []
        self._room_presets: list[tuple[str, str, str, float]] = []
        self._sd_drives: list[dict[str, Any]] = []
        self._sd_files: list[dict[str, Any]] = []
        self._workbooks: list[dict[str, Any]] = []
        self._plot_dirs: list[dict[str, Any]] = []
        self._last_log_text = "Belum ada aktivitas pada sesi ini."

        self._setup_native_theme()
        self._build_layout()
        self._maximize_window()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(60, self.refresh_all)

    def _maximize_window(self) -> None:
        """Open window maximized across Windows, macOS, and Linux."""
        try:
            if os.name == "nt" or platform.system() == "Darwin":
                self.state("zoomed")
            else:
                self.attributes("-zoomed", True)
        except tk.TclError:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            self.geometry(f"{sw}x{sh}+0+0")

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
            style.configure(".", background=C_WIN_BG, foreground=C_INK, font=("DejaVu Sans", 9))
            style.configure("TFrame", background=C_WIN_BG)
            style.configure("TLabel", background=C_WIN_BG, foreground=C_INK)
            style.configure("TLabelframe", background=C_WIN_BG, foreground=C_INK)
            style.configure("TButton", padding=(10, 4))
            style.configure("TCheckbutton", background=C_WIN_BG)
            style.configure("TCombobox", fieldbackground=C_SURFACE)
            style.configure("TEntry", fieldbackground=C_SURFACE)
            style.configure("Treeview", background=C_SURFACE, fieldbackground=C_SURFACE, foreground=C_INK)
            style.configure("Horizontal.TProgressbar", background=C_OK, troughcolor="#DFDFDF")
            style.configure("TNotebook", background=C_WIN_BG)
            style.configure("TNotebook.Tab", padding=(10, 5))

        self.configure(bg=self._bg)
        family = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
        self._fonts = {
            "title": (family, 11, "bold"),
            "base": (family, 9),
            "bold": (family, 9, "bold"),
            "small": (family, 8),
            "mono": ("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9),
            "readout": (family, 14, "bold"),
        }
        style.configure("Section.TLabelframe.Label", font=self._fonts["bold"])
        style.configure("Muted.TLabel", foreground=C_MUTED, font=self._fonts["small"])
        style.configure("Ok.TLabel", foreground=C_OK, font=self._fonts["small"])
        style.configure("Warn.TLabel", foreground=C_WARN, font=self._fonts["small"])
        style.configure("Err.TLabel", foreground=C_ERR, font=self._fonts["small"])
        style.configure("Primary.TButton", font=self._fonts["bold"], padding=(14, 5))

    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=0, minsize=COMPACT_WIDTH)
        self.columnconfigure(1, weight=1, minsize=560)
        self.rowconfigure(0, weight=1)

        # Left main utility column
        left = ttk.Frame(self, padding=(10, 8, 10, 10))
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        # Compact top summary strip
        hdr = tk.Frame(left, bg=C_HEADER_BG, highlightbackground=C_BORDER, highlightthickness=1)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tk.Label(
            hdr,
            text="Orbit Dust Monitor Tool",
            bg=C_HEADER_BG,
            fg=C_INK,
            font=self._fonts["title"],
        ).pack(anchor="w", padx=10, pady=(6, 0))
        self.lbl_top_summary = tk.Label(
            hdr,
            text="Memeriksa status perangkat & folder data...",
            bg=C_HEADER_BG,
            fg=C_MUTED,
            font=self._fonts["small"],
        )
        self.lbl_top_summary.pack(anchor="w", padx=10, pady=(1, 6))

        # 3-tab Notebook (1:1 mapping to start.sh / launcher.py)
        self.main_tabs = ttk.Notebook(left)
        self.main_tabs.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        tab_arduino = ttk.Frame(self.main_tabs, padding=(8, 8))
        tab_sd = ttk.Frame(self.main_tabs, padding=(8, 8))
        tab_plot = ttk.Frame(self.main_tabs, padding=(8, 8))
        self.main_tabs.add(tab_arduino, text="1. Arduino")
        self.main_tabs.add(tab_sd, text="2. Impor SD")
        self.main_tabs.add(tab_plot, text="3. Peta & Grafik")

        self._build_arduino_tab(tab_arduino)
        self._build_sd_tab(tab_sd)
        self._build_plot_tab(tab_plot)

        # Shared Rufus-style Status + Action Bar
        self._build_status_section(left)
        self._build_action_bar(left)

        # Right-hand Plot Viewer (open by default for maximized layout)
        self.viewer_frame = ttk.Frame(self, padding=(0, 8, 10, 10))
        self._build_viewer(self.viewer_frame)
        self.viewer_frame.grid(row=0, column=1, sticky="nsew")

    # ------------------------------------------------------------------ Tab 1: Arduino

    def _build_arduino_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)

        # Device & Port section
        dev = ttk.LabelFrame(parent, text="Perangkat & Koneksi", style="Section.TLabelframe", padding=(8, 6))
        dev.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        dev.columnconfigure(1, weight=1)

        ttk.Label(dev, text="Unit").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.var_ard_unit = tk.StringVar(value="Unit 01")
        self.cmb_ard_unit = ttk.Combobox(dev, textvariable=self.var_ard_unit, values=UNIT_IDS, state="readonly")
        self.cmb_ard_unit.grid(row=0, column=1, columnspan=2, sticky="ew", pady=2)

        ttk.Label(dev, text="Papan").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=2)
        self.var_ard_board = tk.StringVar()
        self.cmb_ard_board = ttk.Combobox(dev, textvariable=self.var_ard_board, state="readonly")
        self.cmb_ard_board.grid(row=1, column=1, columnspan=2, sticky="ew", pady=2)

        ttk.Label(dev, text="Port").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=2)
        self.var_ard_port = tk.StringVar()
        self.cmb_ard_port = ttk.Combobox(dev, textvariable=self.var_ard_port)
        self.cmb_ard_port.grid(row=2, column=1, sticky="ew", padx=(0, 6), pady=2)
        self.btn_refresh_ports = ttk.Button(dev, text="Segarkan", command=self._on_refresh_ports)
        self.btn_refresh_ports.grid(row=2, column=2, sticky="e", pady=2)

        cli_row = ttk.Frame(dev)
        cli_row.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        cli_row.columnconfigure(0, weight=1)
        self.lbl_ard_cli = ttk.Label(cli_row, text="Arduino CLI: memeriksa...", style="Muted.TLabel")
        self.lbl_ard_cli.grid(row=0, column=0, sticky="w")
        self.btn_ard_setup = ttk.Button(cli_row, text="Persiapan CLI", command=self._on_arduino_setup)
        self.btn_ard_setup.grid(row=0, column=1, sticky="e")

        # Calibration & Baseline section
        cal = ttk.LabelFrame(parent, text="Kalibrasi & Baseline Sensor", style="Section.TLabelframe", padding=(8, 6))
        cal.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        cal.columnconfigure(0, weight=1)

        ttk.Label(cal, text="Kondisi ruangan kalibrasi", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.var_ard_room = tk.StringVar()
        self.cmb_ard_room = ttk.Combobox(cal, textvariable=self.var_ard_room, state="readonly")
        self.cmb_ard_room.grid(row=1, column=0, sticky="ew", pady=(2, 6))

        self.tree_cal = ttk.Treeview(
            cal,
            columns=("unit", "src", "adc", "voc", "date"),
            show="headings",
            height=4,
        )
        for col, title, w in (
            ("unit", "Unit", 66),
            ("src", "Sumber", 84),
            ("adc", "ADC", 50),
            ("voc", "Voc (V)", 72),
            ("date", "Tanggal", 92),
        ):
            self.tree_cal.heading(col, text=title)
            self.tree_cal.column(col, width=w, anchor="w" if col in ("unit", "src") else "center")
        self.tree_cal.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        self.btn_ard_adv = ttk.Button(cal, text="Pengaturan lanjutan", command=self._toggle_ard_advanced)
        self.btn_ard_adv.grid(row=3, column=0, sticky="w")

        self.ard_adv_frame = ttk.Frame(cal)
        self.ard_adv_frame.columnconfigure((0, 1, 2), weight=1)
        self.var_ard_warmup = tk.StringVar(value="180")
        self.var_ard_sens = tk.StringVar(value="170.0")
        self.var_ard_interval = tk.StringVar(value="1000")
        for col, (lbl, var) in enumerate(
            (
                ("Warmup (detik)", self.var_ard_warmup),
                ("Sensitivitas", self.var_ard_sens),
                ("Interval (ms)", self.var_ard_interval),
            )
        ):
            cell = ttk.Frame(self.ard_adv_frame)
            cell.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col < 2 else 0), pady=(6, 4))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        adv_btns = ttk.Frame(self.ard_adv_frame)
        adv_btns.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        self.btn_ard_save_cfg = ttk.Button(adv_btns, text="Simpan Pengaturan", command=self._on_save_ard_settings)
        self.btn_ard_save_cfg.pack(side="left", padx=(0, 6))
        self.btn_ard_del_cal = ttk.Button(adv_btns, text="Hapus Kalibrasi Unit", command=self._on_delete_cal)
        self.btn_ard_del_cal.pack(side="left")

        # Live Monitor readout box
        mon = ttk.LabelFrame(parent, text="Monitor Langsung", style="Section.TLabelframe", padding=(8, 6))
        mon.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        mon.columnconfigure(0, weight=1)

        self.lbl_mon_val = tk.Label(
            mon,
            text="- ug/m3",
            bg=self._bg,
            fg=C_INK,
            font=self._fonts["readout"],
            anchor="w",
        )
        self.lbl_mon_val.grid(row=0, column=0, sticky="w")
        self.lbl_mon_meta = ttk.Label(mon, text="Klik Monitor Langsung untuk membaca data serial.", style="Muted.TLabel")
        self.lbl_mon_meta.grid(row=1, column=0, sticky="w")
        self.mon_meter = ttk.Progressbar(mon, mode="determinate", maximum=500, value=0)
        self.mon_meter.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        # Arduino primary action buttons
        act = ttk.Frame(parent)
        act.grid(row=3, column=0, sticky="ew", pady=(2, 0))
        act.columnconfigure((0, 1, 2), weight=1)
        self.btn_ard_cal = ttk.Button(act, text="Kalibrasi Unit", command=self._on_calibrate_unit)
        self.btn_ard_cal.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_ard_upload = ttk.Button(act, text="Upload Program", style="Primary.TButton", command=self._on_upload_unit)
        self.btn_ard_upload.grid(row=0, column=1, sticky="ew", padx=(0, 4))
        self.btn_ard_monitor = ttk.Button(act, text="Monitor Langsung", command=self._on_toggle_monitor)
        self.btn_ard_monitor.grid(row=0, column=2, sticky="ew")

    # ------------------------------------------------------------------ Tab 2: SD Card

    def _build_sd_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        src = ttk.LabelFrame(parent, text="Sumber Kartu SD", style="Section.TLabelframe", padding=(8, 6))
        src.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        src.columnconfigure(0, weight=1)

        ttk.Label(src, text="Drive removable terdeteksi atau pilih folder manual:", style="Muted.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 3)
        )
        self.var_sd_source = tk.StringVar()
        self.cmb_sd_drive = ttk.Combobox(src, textvariable=self.var_sd_source)
        self.cmb_sd_drive.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.cmb_sd_drive.bind("<<ComboboxSelected>>", lambda _e: self._on_scan_sd())

        self.btn_sd_refresh = ttk.Button(src, text="Segarkan", command=self._on_refresh_sd)
        self.btn_sd_refresh.grid(row=1, column=1, padx=(0, 4))
        self.btn_sd_browse = ttk.Button(src, text="Pilih Folder...", command=self._on_browse_sd)
        self.btn_sd_browse.grid(row=1, column=2)

        self.lbl_sd_info = ttk.Label(src, text="Colok kartu SD lalu klik Segarkan atau Pilih Folder.", style="Muted.TLabel")
        self.lbl_sd_info.grid(row=2, column=0, columnspan=3, sticky="w", pady=(5, 0))

        lst = ttk.LabelFrame(parent, text="File CSV Logger Ditemukan", style="Section.TLabelframe", padding=(8, 6))
        lst.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        lst.columnconfigure(0, weight=1)
        lst.rowconfigure(0, weight=1)

        self.tree_sd = ttk.Treeview(lst, columns=("name", "unit", "size"), show="headings", height=10)
        self.tree_sd.heading("name", text="Nama File")
        self.tree_sd.heading("unit", text="Unit")
        self.tree_sd.heading("size", text="Ukuran")
        self.tree_sd.column("name", width=220, anchor="w")
        self.tree_sd.column("unit", width=90, anchor="center")
        self.tree_sd.column("size", width=80, anchor="e")
        sb = ttk.Scrollbar(lst, orient="vertical", command=self.tree_sd.yview)
        self.tree_sd.configure(yscrollcommand=sb.set)
        self.tree_sd.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")

        act = ttk.Frame(parent)
        act.grid(row=2, column=0, sticky="ew")
        act.columnconfigure(0, weight=1)
        ttk.Label(act, text="File di kartu SD tidak akan dihapus (aman dari duplikasi).", style="Muted.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.btn_sd_copy = ttk.Button(
            act, text="Salin ke data/csv_data", style="Primary.TButton", command=self._on_copy_sd
        )
        self.btn_sd_copy.grid(row=0, column=1, sticky="e")

    # ------------------------------------------------------------------ Tab 3: Plot

    def _build_plot_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)

        data_box = ttk.LabelFrame(parent, text="Sumber Data", style="Section.TLabelframe", padding=(8, 6))
        data_box.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        data_box.columnconfigure(0, weight=1)

        ttk.Label(data_box, text="Workbook Excel (data/excel)").grid(row=0, column=0, columnspan=2, sticky="w")
        self.var_workbook = tk.StringVar()
        self.cmb_workbook = ttk.Combobox(data_box, textvariable=self.var_workbook, state="readonly")
        self.cmb_workbook.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(2, 0))
        self.cmb_workbook.bind("<<ComboboxSelected>>", lambda _e: self.load_geometry())

        self.btn_build_excel = ttk.Button(data_box, text="Buat dari CSV", command=self._on_build_excel)
        self.btn_build_excel.grid(row=1, column=1, sticky="e", pady=(2, 0))

        meta = ttk.Frame(data_box)
        meta.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        meta.columnconfigure(0, weight=1)
        self.lbl_step1_info = ttk.Label(meta, text="Memeriksa workbook...", style="Muted.TLabel")
        self.lbl_step1_info.grid(row=0, column=0, sticky="w")
        self.lbl_venv = ttk.Label(meta, text="Pustaka plot: memeriksa...", style="Muted.TLabel")
        self.lbl_venv.grid(row=1, column=0, sticky="w")
        self.btn_setup_venv = ttk.Button(meta, text="Siapkan Pustaka", command=self._on_setup_venv)
        self.btn_setup_venv.grid(row=0, column=1, rowspan=2, sticky="e", padx=(6, 0))
        self.btn_setup_venv.grid_remove()

        geo_box = ttk.LabelFrame(parent, text="Posisi Area & Sensor (meter)", style="Section.TLabelframe", padding=(8, 6))
        geo_box.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        geo_box.columnconfigure(0, weight=1)

        area_grid = ttk.Frame(geo_box)
        area_grid.grid(row=0, column=0, sticky="ew")
        area_grid.columnconfigure((0, 1), weight=1)
        self.geo_vars: dict[str, tk.StringVar] = {}
        for idx, (key, lbl) in enumerate(
            (
                ("Area_X_m", "Lebar Area X (m)"),
                ("Area_Y_m", "Panjang Area Y (m)"),
                ("Dust_Source_X_m", "Sumber X (m)"),
                ("Dust_Source_Y_m", "Sumber Y (m)"),
            )
        ):
            r, c = divmod(idx, 2)
            cell = ttk.Frame(area_grid)
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 8 if c == 0 else 0), pady=(0, 3))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            var = tk.StringVar()
            var.trace_add("write", lambda *_a: self.draw_denah())
            self.geo_vars[key] = var
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        tbl = ttk.Frame(geo_box)
        tbl.grid(row=1, column=0, sticky="ew", pady=(3, 4))
        tbl.columnconfigure((1, 2), weight=1)
        ttk.Label(tbl, text="Unit", style="Muted.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8))
        ttk.Label(tbl, text="X (m)", style="Muted.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 6))
        ttk.Label(tbl, text="Y (m)", style="Muted.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 6))
        ttk.Label(tbl, text="Pakai", style="Muted.TLabel").grid(row=0, column=3)

        self.unit_vars: dict[str, tuple[tk.StringVar, tk.StringVar]] = {}
        self.include_vars: dict[str, tk.BooleanVar] = {}
        for idx, uid in enumerate(UNIT_IDS, start=1):
            ttk.Label(tbl, text=uid).grid(row=idx, column=0, sticky="w", padx=(0, 8), pady=1)
            vx, vy = tk.StringVar(), tk.StringVar()
            vx.trace_add("write", lambda *_a: self.draw_denah())
            vy.trace_add("write", lambda *_a: self.draw_denah())
            self.unit_vars[uid] = (vx, vy)
            ttk.Entry(tbl, textvariable=vx, width=10).grid(row=idx, column=1, sticky="ew", padx=(0, 6), pady=1)
            ttk.Entry(tbl, textvariable=vy, width=10).grid(row=idx, column=2, sticky="ew", padx=(0, 6), pady=1)
            inc = tk.BooleanVar(value=True)
            inc.trace_add("write", lambda *_a: self.draw_denah())
            self.include_vars[uid] = inc
            ttk.Checkbutton(tbl, variable=inc).grid(row=idx, column=3, pady=1)

        trow = ttk.Frame(geo_box)
        trow.grid(row=2, column=0, sticky="ew", pady=(3, 0))
        trow.columnconfigure(1, weight=1)
        self.btn_plot_adv = ttk.Button(trow, text="Denah & opsi lanjutan", command=self._toggle_plot_advanced)
        self.btn_plot_adv.grid(row=0, column=0, sticky="w")
        self.btn_save_geo = ttk.Button(trow, text="Simpan Excel", command=self._on_save_geometry)
        self.btn_save_geo.grid(row=0, column=2, sticky="e")

        self.lbl_step2_info = ttk.Label(geo_box, text="", style="Muted.TLabel")
        self.lbl_step2_info.grid(row=3, column=0, sticky="w", pady=(2, 0))

        self.plot_adv_frame = ttk.Frame(geo_box)
        self.plot_adv_frame.columnconfigure(0, weight=1)
        self.denah_canvas = tk.Canvas(
            self.plot_adv_frame, height=115, bg=C_SURFACE, highlightbackground=C_BORDER, highlightthickness=1
        )
        self.denah_canvas.grid(row=0, column=0, sticky="ew", pady=(5, 5))

        adv_in = ttk.Frame(self.plot_adv_frame)
        adv_in.grid(row=1, column=0, sticky="ew")
        adv_in.columnconfigure((0, 1, 2), weight=1)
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
            cell = ttk.Frame(adv_in)
            cell.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col < 2 else 0))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        self.btn_run_plot = ttk.Button(
            parent, text="MULAI: Buat Peta & Grafik", style="Primary.TButton", command=self._on_run_main
        )
        self.btn_run_plot.grid(row=2, column=0, sticky="ew", pady=(2, 0))

    # ------------------------------------------------------------------ Shared Status, Action Bar & Viewer

    def _build_status_section(self, parent: ttk.Frame) -> None:
        box = ttk.LabelFrame(parent, text="Status", style="Section.TLabelframe", padding=(8, 6))
        box.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        prow = ttk.Frame(box)
        prow.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        prow.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(prow, mode="determinate", maximum=100, value=0)
        self.progress.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.btn_cancel = ttk.Button(prow, text="Batal", command=self._on_cancel_task, state="disabled")
        self.btn_cancel.grid(row=0, column=1, sticky="e")

        self.lbl_run_status = ttk.Label(box, text="SIAP", style="Muted.TLabel", wraplength=455)
        self.lbl_run_status.grid(row=1, column=0, sticky="w")

    def _build_action_bar(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent)
        bar.grid(row=3, column=0, sticky="ew")
        bar.columnconfigure(3, weight=1)

        ttk.Button(bar, text="Folder Data", command=lambda: open_in_os(runner.DATA_DIR)).grid(
            row=0, column=0, padx=(0, 4)
        )
        ttk.Button(bar, text="Log / Ringkasan", command=self._open_log_dialog).grid(
            row=0, column=1, padx=(0, 4)
        )
        self.btn_toggle_viewer = ttk.Button(bar, text="Tutup Grafik", command=self._toggle_viewer)
        self.btn_toggle_viewer.grid(row=0, column=2, padx=(0, 4))
        ttk.Button(bar, text="TUTUP", command=self._on_close).grid(row=0, column=4)

    def _build_viewer(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        box = ttk.LabelFrame(parent, text="Hasil Visualisasi", style="Section.TLabelframe", padding=(8, 6))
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
                text="Belum ada pratinjau.\nJalankan MULAI pada tab 3. Peta & Grafik untuk melihat hasil.",
                bg=C_SURFACE,
                fg=C_MUTED,
                font=self._fonts["base"],
                justify="center",
            )
            lbl.pack(fill="both", expand=True, padx=10, pady=10)
            self.notebook.add(frame, text=title)
            self.tab_labels[key] = lbl

    # ------------------------------------------------------------------ UI State & Toggles

    def _toggle_ard_advanced(self) -> None:
        self._ard_adv_open = not self._ard_adv_open
        if self._ard_adv_open:
            self.ard_adv_frame.grid(row=4, column=0, sticky="ew")
            self.btn_ard_adv.configure(text="Sembunyikan pengaturan lanjutan")
        else:
            self.ard_adv_frame.grid_forget()
            self.btn_ard_adv.configure(text="Pengaturan lanjutan")

    def _toggle_plot_advanced(self) -> None:
        self._plot_adv_open = not self._plot_adv_open
        if self._plot_adv_open:
            self.plot_adv_frame.grid(row=4, column=0, sticky="ew")
            self.btn_plot_adv.configure(text="Sembunyikan denah & opsi")
            self.after(20, self.draw_denah)
        else:
            self.plot_adv_frame.grid_forget()
            self.btn_plot_adv.configure(text="Denah & opsi lanjutan")

    def _is_maximized(self) -> bool:
        try:
            if os.name == "nt" or platform.system() == "Darwin":
                return self.state() == "zoomed"
            return bool(self.attributes("-zoomed"))
        except tk.TclError:
            return False

    def _toggle_viewer(self, force_open: bool | None = None) -> None:
        target = (not self._viewer_open) if force_open is None else force_open
        if target == self._viewer_open:
            return
        self._viewer_open = target
        maximized = self._is_maximized()
        cur_h = max(self.winfo_height(), WINDOW_HEIGHT)
        if self._viewer_open:
            self.columnconfigure(0, weight=0, minsize=COMPACT_WIDTH)
            self.columnconfigure(1, weight=1, minsize=560)
            self.viewer_frame.grid(row=0, column=1, sticky="nsew")
            self.btn_toggle_viewer.configure(text="Tutup Grafik")
            if not maximized:
                self.geometry(f"{EXPANDED_WIDTH}x{cur_h}")
        else:
            self.viewer_frame.grid_forget()
            self.columnconfigure(1, weight=0, minsize=0)
            self.columnconfigure(0, weight=1 if maximized else 0, minsize=COMPACT_WIDTH)
            self.btn_toggle_viewer.configure(text="Hasil Grafik")
            if not maximized:
                self.geometry(f"{COMPACT_WIDTH}x{cur_h}")

    def _open_log_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Log & Ringkasan Aktivitas")
        dlg.geometry("560x340")
        dlg.configure(bg=self._bg)
        dlg.transient(self)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frame = ttk.Frame(dlg, padding=10)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        txt = tk.Text(
            frame, bg=C_SURFACE, fg=C_INK, font=self._fonts["mono"], relief="solid", borderwidth=1, wrap="word"
        )
        txt.insert("1.0", self._last_log_text)
        txt.configure(state="disabled")
        txt.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        ttk.Button(frame, text="Tutup", command=dlg.destroy).grid(row=1, column=0, sticky="e")

    def _set_busy(
        self,
        busy: bool,
        status_text: str = "",
        *,
        progress_done: bool = False,
        cancellable: bool = False,
        determinate: bool = False,
    ) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        cmb_state = "disabled" if busy else "readonly"
        for btn in (
            self.btn_ard_setup,
            self.btn_ard_cal,
            self.btn_ard_upload,
            self.btn_refresh_ports,
            self.btn_ard_save_cfg,
            self.btn_ard_del_cal,
            self.btn_sd_refresh,
            self.btn_sd_browse,
            self.btn_sd_copy,
            self.btn_build_excel,
            self.btn_setup_venv,
            self.btn_save_geo,
            self.btn_run_plot,
        ):
            btn.configure(state=state)
        if not self._monitoring:
            self.btn_ard_monitor.configure(state=state)
        for cmb in (self.cmb_workbook, self.cmb_plot_dir, self.cmb_ard_unit, self.cmb_ard_board, self.cmb_ard_room):
            cmb.configure(state=cmb_state)

        self.btn_cancel.configure(state="normal" if (busy and cancellable) else "disabled")

        if busy:
            if determinate:
                self.progress.stop()
                self.progress.configure(mode="determinate", value=0)
            else:
                self.progress.configure(mode="indeterminate")
                self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=100 if progress_done else 0)

        if status_text:
            style = "Ok.TLabel" if progress_done else "Muted.TLabel"
            self.lbl_run_status.configure(text=status_text, style=style)

    def _on_cancel_task(self) -> None:
        self._stop_event.set()
        self.lbl_run_status.configure(text="Menghentikan proses...", style="Warn.TLabel")

    def _on_close(self) -> None:
        self._stop_event.set()
        self.destroy()

    # ------------------------------------------------------------------ Refresh All

    def refresh_all(self, preferred_wb: str = "", preferred_plot: str = "") -> None:
        csv_n = len(runner.list_csv_files())
        self._workbooks = runner.list_workbooks()
        wb_names = [w["name"] for w in self._workbooks]
        self.cmb_workbook.configure(values=wb_names)
        if wb_names:
            chosen = preferred_wb if preferred_wb in wb_names else (
                self.var_workbook.get() if self.var_workbook.get() in wb_names else wb_names[0]
            )
            self.var_workbook.set(chosen)
            self.lbl_step1_info.configure(
                text=f"{len(wb_names)} workbook | {csv_n} file CSV di data/csv_data",
                style="Muted.TLabel",
            )
        else:
            chosen = ""
            self.var_workbook.set("")
            self.lbl_step1_info.configure(
                text=f"Belum ada workbook. Tersedia {csv_n} CSV, klik Buat dari CSV.",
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
            ard = runner.get_arduino_status()
            venv_ok = runner.check_venv_ready()
            geo_res = runner.read_excel_geometry(chosen) if (venv_ok and chosen) else None
            drives = runner.detect_sd_drives()
            self.after(0, lambda: self._apply_refresh(ard, venv_ok, chosen, geo_res, drives, csv_n))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_refresh(
        self,
        ard: dict[str, Any],
        venv_ok: bool,
        wb_name: str,
        geo_res: dict[str, Any] | None,
        drives: list[dict[str, Any]],
        csv_n: int,
    ) -> None:
        # Top summary bar
        cli_txt = "Arduino CLI: siap" if ard["cli_ready"] else "Arduino CLI: perlu persiapan"
        self.lbl_top_summary.configure(
            text=f"{cli_txt}  |  CSV: {csv_n}  |  Excel: {len(self._workbooks)}  |  Plot: {len(self._plot_dirs)}"
        )

        # Arduino tab state
        self._boards = ard["boards"]
        self._room_presets = ard["room_presets"]
        board_labels = [name for name, _ in self._boards]
        self.cmb_ard_board.configure(values=board_labels)
        cur_fqbn = ard["settings"].get("fqbn", "")
        cur_board = next((name for name, f in self._boards if f == cur_fqbn), board_labels[0] if board_labels else "")
        if not self.var_ard_board.get():
            self.var_ard_board.set(cur_board)

        room_labels = [f"{label} ({desc})" for _, label, desc, _ in self._room_presets]
        self.cmb_ard_room.configure(values=room_labels)
        if not self.var_ard_room.get() and len(room_labels) >= 2:
            self.var_ard_room.set(room_labels[1])

        if not self.var_ard_port.get() and ard["settings"].get("port"):
            self.var_ard_port.set(ard["settings"]["port"])

        self.var_ard_warmup.set(str(ard["settings"].get("warmup_s", 180)))
        self.var_ard_sens.set(str(ard["settings"].get("dust_sensitivity", 170.0)))
        self.var_ard_interval.set(str(ard["settings"].get("output_interval_ms", 1000)))

        if ard["cli_ready"]:
            self.lbl_ard_cli.configure(text="Arduino CLI: siap", style="Ok.TLabel")
        else:
            self.lbl_ard_cli.configure(text="Arduino CLI: belum siap (klik Persiapan CLI)", style="Warn.TLabel")

        self.tree_cal.delete(*self.tree_cal.get_children())
        for u in range(1, 5):
            c = ard["calibrations"].get(u)
            if not c:
                self.tree_cal.insert("", "end", values=(f"Unit {u:02d}", "belum ada", "-", "-", "-"))
            else:
                src = "Pengguna" if c.get("source") == "user" else "Bawaan"
                self.tree_cal.insert(
                    "",
                    "end",
                    values=(f"Unit {u:02d}", src, c.get("median_adc", "-"), f"{c.get('voc', 0.0):.4f}", c.get("date", "-")),
                )

        # SD drives
        self._sd_drives = drives
        self.cmb_sd_drive.configure(values=[f"{d['label']} - {d['path']}" for d in drives])
        if drives and not self.var_sd_source.get():
            self.var_sd_source.set(f"{drives[0]['label']} - {drives[0]['path']}")
            self.lbl_sd_info.configure(text=f"Terdeteksi {len(drives)} drive removable.", style="Ok.TLabel")
            self._on_scan_sd()
        elif not drives and not self.var_sd_source.get():
            self.lbl_sd_info.configure(
                text="Belum ada kartu SD terdeteksi otomatis. Colok SD atau klik Pilih Folder.",
                style="Muted.TLabel",
            )

        # Plot venv & geometry
        if venv_ok:
            self.lbl_venv.configure(text="Pustaka plot: siap", style="Ok.TLabel")
            self.btn_setup_venv.grid_remove()
        else:
            self.lbl_venv.configure(text="Pustaka plot belum siap (klik Siapkan Pustaka)", style="Warn.TLabel")
            self.btn_setup_venv.grid()
        if geo_res is not None and self.var_workbook.get().strip() == wb_name:
            self._apply_geometry(geo_res)

    # ------------------------------------------------------------------ Tab 1 Actions (Arduino)

    def _selected_unit_num(self) -> int:
        raw = self.var_ard_unit.get().strip()
        try:
            return int(raw.split()[-1])
        except (ValueError, IndexError):
            return 1

    def _selected_fqbn(self) -> str:
        chosen = self.var_ard_board.get().strip()
        for name, fqbn in self._boards:
            if name == chosen:
                return fqbn
        return "arduino:avr:uno"

    def _selected_room_idx(self) -> int:
        val = self.var_ard_room.get()
        for idx, (_, label, desc, _) in enumerate(self._room_presets):
            if val == f"{label} ({desc})":
                return idx
        return 1

    def _on_refresh_ports(self) -> None:
        self._set_busy(True, "Memindai port COM/USB Arduino...")

        def worker() -> None:
            res = runner.list_serial_ports()
            self.after(0, lambda: self._finish_refresh_ports(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_refresh_ports(self, res: dict[str, Any]) -> None:
        if not res.get("ok"):
            self._set_busy(False, "Gagal memindai port.")
            self.lbl_run_status.configure(style="Err.TLabel")
            messagebox.showwarning("Port Serial", res.get("error", "Gagal memindai port."))
            return
        ports = res.get("ports") or []
        addrs = [p["address"] for p in ports]
        self.cmb_ard_port.configure(values=addrs)
        if addrs:
            likely = [p["address"] for p in ports if p.get("likely")]
            self.var_ard_port.set(likely[0] if likely else addrs[0])
            self._set_busy(False, f"Terdeteksi {len(addrs)} port serial.", progress_done=True)
        else:
            self._set_busy(False, "Tidak ada Arduino terdeteksi. Cek kabel USB data.")
            self.lbl_run_status.configure(style="Warn.TLabel")

    def _on_arduino_setup(self) -> None:
        self._set_busy(True, "Memasang arduino-cli, paket AVR, RTClib, dan SD...")
        logs: list[str] = []

        def on_log(line: str) -> None:
            logs.append(line)
            self.after(0, lambda: self.lbl_run_status.configure(text=line, style="Muted.TLabel"))

        def worker() -> None:
            res = runner.run_arduino_setup(on_log=on_log)
            self.after(0, lambda: self._finish_arduino_setup(res, logs))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_arduino_setup(self, res: dict[str, Any], logs: list[str]) -> None:
        self._last_log_text = res.get("log") or "\n".join(logs)
        if not res.get("ok"):
            self._set_busy(False, "Persiapan Arduino CLI gagal.")
            self.lbl_run_status.configure(style="Err.TLabel")
            messagebox.showerror("Persiapan Gagal", res.get("error", "Gagal memasang arduino-cli."))
            return
        self._set_busy(False, "Persiapan Arduino CLI selesai.", progress_done=True)
        self.refresh_all()

    def _on_save_ard_settings(self) -> None:
        try:
            warmup = int(self.var_ard_warmup.get().strip())
            sens = float(self.var_ard_sens.get().strip())
            interval = int(self.var_ard_interval.get().strip())
        except ValueError:
            messagebox.showerror("Input Tidak Valid", "Warmup, sensitivitas, dan interval harus berupa angka.")
            return
        res = runner.save_arduino_settings(
            fqbn=self._selected_fqbn(),
            port=self.var_ard_port.get().strip(),
            warmup_s=warmup,
            dust_sensitivity=sens,
            output_interval_ms=interval,
        )
        if not res.get("ok"):
            messagebox.showerror("Pengaturan Tidak Valid", res.get("error", "Gagal menyimpan pengaturan."))
            return
        self.lbl_run_status.configure(text="Pengaturan Arduino disimpan.", style="Ok.TLabel")
        self.refresh_all()

    def _on_delete_cal(self) -> None:
        unit = self._selected_unit_num()
        if not messagebox.askyesno("Hapus Kalibrasi", f"Hapus kalibrasi hasil pengguna untuk Unit {unit:02d}?"):
            return
        res = runner.delete_unit_calibration(unit)
        if not res.get("ok"):
            messagebox.showinfo("Info", res.get("error", "Tidak ada data untuk dihapus."))
            return
        self.lbl_run_status.configure(text=f"Kalibrasi pengguna Unit {unit:02d} dihapus.", style="Ok.TLabel")
        self.refresh_all()

    def _on_calibrate_unit(self) -> None:
        unit = self._selected_unit_num()
        port = self.var_ard_port.get().strip()
        if not port:
            messagebox.showwarning("Port Kosong", "Pilih atau segarkan port COM/USB Arduino terlebih dahulu.")
            return
        try:
            warmup = int(self.var_ard_warmup.get().strip() or "180")
        except ValueError:
            messagebox.showerror("Input Tidak Valid", "Waktu pemanasan harus berupa angka detik.")
            return
        if not messagebox.askyesno(
            f"Kalibrasi Unit {unit:02d}",
            f"Pastikan perangkat fisik yang tercolok di {port} adalah Unit {unit:02d} dan berada di udara bersih.\n\n"
            f"Estimasi durasi: pemanasan {warmup} detik + pengukuran 60 detik.\nMulai sekarang?",
        ):
            return

        self._stop_event.clear()
        self._set_busy(True, f"Memulai kalibrasi Unit {unit:02d}...", cancellable=True, determinate=True)
        logs: list[str] = []

        def on_prog(msg: str, pct: float) -> None:
            self.after(
                0,
                lambda: (
                    self.progress.configure(value=pct),
                    self.lbl_run_status.configure(text=msg, style="Muted.TLabel"),
                ),
            )

        def on_log(line: str) -> None:
            logs.append(line)
            self.after(0, lambda: self.lbl_run_status.configure(text=line, style="Muted.TLabel"))

        def worker() -> None:
            res = runner.run_arduino_calibration(
                unit=unit,
                port=port,
                fqbn=self._selected_fqbn(),
                room_idx=self._selected_room_idx(),
                warmup_s=warmup,
                stop_event=self._stop_event,
                on_progress=on_prog,
                on_log=on_log,
            )
            self.after(0, lambda: self._finish_calibrate_unit(res, logs))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_calibrate_unit(self, res: dict[str, Any], logs: list[str]) -> None:
        self._last_log_text = res.get("log") or "\n".join(logs)
        if not res.get("ok"):
            self._set_busy(False, res.get("error", "Kalibrasi gagal."))
            self.lbl_run_status.configure(style="Warn.TLabel" if res.get("cancelled") else "Err.TLabel")
            if not res.get("cancelled"):
                messagebox.showerror("Kalibrasi Gagal", res.get("error", "Kalibrasi gagal."))
            return

        rec = res["record"]
        unit = res["unit"]
        warns = res.get("warns") or []
        bad = res.get("bad") or []
        summary = (
            f"Hasil Kalibrasi Unit {unit:02d}:\n"
            f"- Median ADC: {rec['median_adc']}\n"
            f"- Tegangan terukur: {rec['measured_voltage']:.4f} V\n"
            f"- Tegangan nol (Voc): {rec['voltage']:.4f} V\n"
            f"- Kondisi ruangan: {rec['room_label']}\n"
        )
        if warns:
            summary += "\nPeringatan:\n" + "\n".join(f"- {w}" for w in warns) + "\n"
        if bad:
            summary += "\nMasalah serius (tidak disarankan disimpan):\n" + "\n".join(f"- {b}" for b in bad) + "\n"

        self._last_log_text = summary
        self._set_busy(False, f"Kalibrasi Unit {unit:02d} selesai.", progress_done=True)

        if messagebox.askyesno("Simpan Kalibrasi?", summary + "\nSimpan hasil ini?"):
            runner.save_unit_calibration(unit, rec)
            self.lbl_run_status.configure(text=f"Kalibrasi Unit {unit:02d} disimpan.", style="Ok.TLabel")
            self.refresh_all()

    def _on_upload_unit(self) -> None:
        unit = self._selected_unit_num()
        port = self.var_ard_port.get().strip()
        if not port:
            messagebox.showwarning("Port Kosong", "Pilih atau segarkan port COM/USB Arduino terlebih dahulu.")
            return
        if not messagebox.askyesno(
            f"Upload Unit {unit:02d}",
            f"Unggah firmware utama ke Unit {unit:02d} pada port {port}?\n"
            "Pastikan jam komputer sudah benar (digunakan untuk mengatur RTC).",
        ):
            return

        self._set_busy(True, f"Mengompilasi & mengunggah firmware Unit {unit:02d}...")
        logs: list[str] = []

        def on_log(line: str) -> None:
            logs.append(line)
            self.after(0, lambda: self.lbl_run_status.configure(text=line, style="Muted.TLabel"))

        def worker() -> None:
            res = runner.run_arduino_upload(
                unit=unit,
                port=port,
                fqbn=self._selected_fqbn(),
                on_log=on_log,
            )
            self.after(0, lambda: self._finish_upload_unit(unit, res, logs))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_upload_unit(self, unit: int, res: dict[str, Any], logs: list[str]) -> None:
        self._last_log_text = res.get("log") or "\n".join(logs)
        if not res.get("ok"):
            self._set_busy(False, f"Upload Unit {unit:02d} gagal.")
            self.lbl_run_status.configure(style="Err.TLabel")
            messagebox.showerror("Upload Gagal", res.get("error", "Upload gagal."))
            return
        self._set_busy(False, f"SELESAI: Unit {unit:02d} berhasil diunggah.", progress_done=True)
        messagebox.showinfo(
            "Upload Selesai",
            f"Program utama Unit {unit:02d} berhasil diunggah.\n"
            f"Voc aktif: {res['voc']:.4f} V\n"
            "Anda bisa klik Monitor Langsung untuk memastikan data masuk.",
        )

    def _on_toggle_monitor(self) -> None:
        if self._monitoring:
            self._stop_event.set()
            return

        port = self.var_ard_port.get().strip()
        if not port:
            messagebox.showwarning("Port Kosong", "Pilih port COM/USB Arduino terlebih dahulu.")
            return

        self._monitoring = True
        self._stop_event.clear()
        self.btn_ard_monitor.configure(text="Hentikan Monitor")
        self._set_busy(True, f"Monitor serial aktif di {port}...", cancellable=True)
        notes: list[str] = []

        def on_row(elapsed: int, ts: str, unit_id: str, val: float) -> None:
            def _update() -> None:
                color = C_ERR if val >= 450.0 else C_INK
                self.lbl_mon_val.configure(text=f"{val:.1f} ug/m3  ({unit_id})", fg=color)
                self.lbl_mon_meta.configure(
                    text=f"Waktu: {ts}  |  Detik ke-{elapsed}" + ("  |  JENUH (>450)" if val >= 450 else ""),
                    style="Err.TLabel" if val >= 450.0 else "Muted.TLabel",
                )
                self.mon_meter.configure(value=min(500.0, max(0.0, val)))

            self.after(0, _update)

        def on_note(msg: str) -> None:
            if msg not in notes:
                notes.append(msg)
                self._last_log_text = "\n".join(notes)
                self.after(0, lambda: self.lbl_run_status.configure(text=msg, style="Warn.TLabel"))

        def worker() -> None:
            res = runner.stream_arduino_monitor(
                port=port,
                fqbn=self._selected_fqbn(),
                stop_event=self._stop_event,
                on_row=on_row,
                on_note=on_note,
            )
            self.after(0, lambda: self._finish_monitor(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_monitor(self, res: dict[str, Any]) -> None:
        self._monitoring = False
        self.btn_ard_monitor.configure(text="Monitor Langsung")
        if not res.get("ok"):
            self._set_busy(False, res.get("error", "Monitor terputus."))
            self.lbl_run_status.configure(style="Err.TLabel")
            messagebox.showerror("Monitor Serial", res.get("error", "Monitor serial gagal."))
            return
        self._set_busy(False, "Monitor serial dihentikan.")

    # ------------------------------------------------------------------ Tab 2 Actions (SD Card)

    def _selected_sd_path(self) -> str:
        raw = self.var_sd_source.get().strip()
        for d in self._sd_drives:
            if raw == f"{d['label']} - {d['path']}":
                return d["path"]
        return raw

    def _on_refresh_sd(self) -> None:
        drives = runner.detect_sd_drives()
        self._sd_drives = drives
        self.cmb_sd_drive.configure(values=[f"{d['label']} - {d['path']}" for d in drives])
        if drives:
            self.var_sd_source.set(f"{drives[0]['label']} - {drives[0]['path']}")
            self.lbl_sd_info.configure(text=f"Terdeteksi {len(drives)} drive removable.", style="Ok.TLabel")
            self._on_scan_sd()
        else:
            self.lbl_sd_info.configure(text="Belum ada kartu SD terdeteksi. Gunakan Pilih Folder.", style="Warn.TLabel")

    def _on_browse_sd(self) -> None:
        chosen = filedialog.askdirectory(title="Pilih Folder Kartu SD")
        if chosen:
            self.var_sd_source.set(chosen)
            self._on_scan_sd()

    def _on_scan_sd(self) -> None:
        folder = self._selected_sd_path()
        if not folder:
            return
        self._set_busy(True, f"Memindai file CSV logger di {folder}...")

        def worker() -> None:
            res = runner.scan_sd_folder(folder)
            self.after(0, lambda: self._finish_scan_sd(res, folder))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_scan_sd(self, res: dict[str, Any], folder: str) -> None:
        self.tree_sd.delete(*self.tree_sd.get_children())
        self._sd_files = []
        if not res.get("ok"):
            self._set_busy(False, "Gagal memindai folder.")
            self.lbl_sd_info.configure(text=res.get("error", "Folder tidak valid."), style="Err.TLabel")
            return
        files = res.get("files") or []
        self._sd_files = files
        for item in files:
            kb = f"{item['size'] / 1024.0:.1f} KB"
            self.tree_sd.insert("", "end", values=(item["name"], item["unit"], kb))
        if files:
            self.lbl_sd_info.configure(text=f"Ditemukan {len(files)} file CSV logger di {folder}.", style="Ok.TLabel")
            self._set_busy(False, f"Ditemukan {len(files)} file CSV siap disalin.", progress_done=True)
        else:
            self.lbl_sd_info.configure(text=f"Tidak ada file CSV logger debu di {folder}.", style="Warn.TLabel")
            self._set_busy(False, "Tidak ditemukan file CSV logger.")

    def _on_copy_sd(self) -> None:
        if not self._sd_files:
            messagebox.showwarning("Belum Ada File", "Pindai kartu SD atau pilih folder berisi CSV terlebih dahulu.")
            return
        paths = [f["path"] for f in self._sd_files]
        self._set_busy(True, f"Menyalin {len(paths)} file CSV ke data/csv_data...")

        def worker() -> None:
            res = runner.copy_sd_csvs(paths)
            self.after(0, lambda: self._finish_copy_sd(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_copy_sd(self, res: dict[str, Any]) -> None:
        msg = (
            f"Hasil impor kartu SD:\n"
            f"- Disalin baru: {len(res['copied'])} file\n"
            f"- Disalin (nama baru): {len(res['renamed'])} file\n"
            f"- Dilewati (identik): {len(res['skipped'])} file\n"
            f"- Gagal: {len(res['failed'])} file"
        )
        self._last_log_text = msg
        self._set_busy(False, f"Impor selesai: {len(res['copied'])} baru, {len(res['skipped'])} identik.", progress_done=res["ok"])
        messagebox.showinfo("Impor Kartu SD", msg)
        self.refresh_all()

    # ------------------------------------------------------------------ Tab 3 Actions (Plot)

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
            return None if not txt else float(txt)

        area = {k: _num(v.get()) for k, v in self.geo_vars.items()}
        sensors = {
            uid: {"X_m": _num(vx.get()), "Y_m": _num(vy.get())}
            for uid, (vx, vy) in self.unit_vars.items()
        }
        return {"area": area, "sensors": sensors}

    def draw_denah(self) -> None:
        if not self._plot_adv_open:
            return
        c = self.denah_canvas
        c.delete("all")
        w = max(c.winfo_width(), 380)
        h = max(c.winfo_height(), 112)

        try:
            ax = float(self.geo_vars["Area_X_m"].get() or 10)
            ay = float(self.geo_vars["Area_Y_m"].get() or 10)
        except ValueError:
            ax, ay = 10.0, 10.0
        if not (math.isfinite(ax) and math.isfinite(ay)) or ax <= 0 or ay <= 0:
            ax, ay = 10.0, 10.0

        pad = 16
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
            color = C_ACCENT if self.include_vars[uid].get() else C_MUTED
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
        self.refresh_all()

    def _on_build_excel(self) -> None:
        self._set_busy(True, "Menggabungkan CSV dari data/csv_data ke Excel...")

        def worker() -> None:
            res = runner.build_excel_from_csv(overwrite=False)
            self.after(0, lambda: self._finish_build_excel(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_build_excel(self, res: dict[str, Any]) -> None:
        self._last_log_text = (res.get("stdout") or "") + "\n" + (res.get("stderr") or "")
        if not res.get("ok"):
            err = res.get("stderr") or res.get("error") or "Gagal membuat Excel dari CSV."
            self._set_busy(False, "Gagal membuat Excel.")
            self.lbl_run_status.configure(style="Err.TLabel")
            messagebox.showerror("Gagal Membuat Excel", err)
            return
        wb_name = res.get("workbook_name") or ""
        self._set_busy(False, f"Excel siap: {wb_name}", progress_done=True)
        self.refresh_all(preferred_wb=wb_name)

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
            self._last_log_text = err
            messagebox.showerror("Analisis Gagal", err)
            return

        out_name = res.get("output_dir_name", "")
        self._set_busy(False, f"SELESAI: tersimpan di data/plot/{out_name}", progress_done=True)

        summary = res.get("summary") or {}
        lines = [f"Folder hasil: data/plot/{out_name}", ""]
        for uid, info in (summary.get("units") or {}).items():
            lines.append(f"{uid}: {info.get('median')} ug/m3 [{info.get('status')}]")
        if summary.get("decay_k") is not None:
            lines.append(f"Decay k = {summary['decay_k']} ({summary.get('decay_note') or ''})")
        if summary.get("source_peak") is not None:
            lines.append(f"Estimasi puncak sumber: {summary['source_peak']} ug/m3")
        self._last_log_text = "\n".join(lines) if len(lines) > 2 else (res.get("stdout") or "").strip()

        self._toggle_viewer(force_open=True)
        self.refresh_all(preferred_wb=self.var_workbook.get(), preferred_plot=out_name)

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
                "Klik Buka SVG atau jalankan MULAI untuk pratinjau.",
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
