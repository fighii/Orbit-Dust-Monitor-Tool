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
STAT_CHOICES = (
    ("median", "Median (nilai tengah)", "Disarankan: tahan terhadap lonjakan sesaat / outlier sensor."),
    ("mean", "Mean (rata-rata)", "Cocok untuk menghitung paparan total debu / standar K3 (TWA)."),
    ("max", "Max (puncak)", "Menampilkan skenario terburuk saat puncak penyemprotan debu."),
)
WINDOW_CHOICES = (
    (0, "Keseluruhan data (1 set peta)"),
    (1, "Per 1 menit"),
    (5, "Per 5 menit"),
    (10, "Per 10 menit"),
)

# Theme palettes (both meet WCAG AA/AAA contrast >= 4.5:1)
THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F0F0F0",
        "header_bg": "#E6E9EE",
        "surface": "#FFFFFF",
        "border": "#C8C8C8",
        "ink": "#1A1A1A",
        "muted": "#505050",
        "accent": "#0067B8",
        "accent_hover": "#005599",
        "accent_fg": "#FFFFFF",
        "btn_bg": "#E4E4E4",
        "btn_hover": "#D6D6D6",
        "tab_bg": "#E1E1E1",
        "trough": "#DFDFDF",
        "ok": "#107C10",
        "warn": "#9D5D00",
        "err": "#C42B1C",
    },
    "dark": {
        "bg": "#1E1E1E",
        "header_bg": "#252526",
        "surface": "#2B2B2B",
        "border": "#3E3E42",
        "ink": "#F3F3F3",
        "muted": "#B8B8B8",
        "accent": "#2B88D8",
        "accent_hover": "#1F74BE",
        "accent_fg": "#FFFFFF",
        "btn_bg": "#333337",
        "btn_hover": "#424247",
        "tab_bg": "#2D2D30",
        "trough": "#383838",
        "ok": "#4EC96B",
        "warn": "#F2C94C",
        "err": "#F47067",
    },
}

COMPACT_WIDTH = 500
EXPANDED_WIDTH = 1100
WINDOW_HEIGHT = 700
THEME_PREF_FILE = runner.DATA_DIR / ".ui_theme"


def _load_saved_theme() -> str:
    try:
        val = THEME_PREF_FILE.read_text(encoding="utf-8").strip().lower()
        if val in THEMES:
            return val
    except OSError:
        pass
    return "light"


def _save_theme_pref(mode: str) -> None:
    try:
        THEME_PREF_FILE.parent.mkdir(parents=True, exist_ok=True)
        THEME_PREF_FILE.write_text(mode, encoding="utf-8")
    except OSError:
        pass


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
        self.minsize(820, 600)

        self._busy = False
        self._plot_adv_open = False
        self._ard_adv_open = False
        self._monitoring = False
        self._stop_event = threading.Event()
        self._photo_refs: dict[str, tk.PhotoImage] = {}
        self._theme_mode = _load_saved_theme()
        self._pal = THEMES[self._theme_mode]

        self._boards: list[tuple[str, str]] = []
        self._room_presets: list[tuple[str, str, str, float]] = []
        self._sd_drives: list[dict[str, Any]] = []
        self._sd_files: list[dict[str, Any]] = []
        self._workbooks: list[dict[str, Any]] = []
        self._plot_dirs: list[dict[str, Any]] = []
        self._plot_segments: list[tuple[str, str]] = []  # (suffix, label)
        self._last_log_text = "Belum ada aktivitas pada sesi ini."
        self._tab_frames: list[tk.Frame] = []
        self._orig_photos: dict[str, tk.PhotoImage] = {}
        self._zoom_levels: tuple[tuple[str, int, int], ...] = (
            ("50%", 1, 2),
            ("67%", 2, 3),
            ("75%", 3, 4),
            ("100%", 1, 1),
            ("125%", 5, 4),
            ("150%", 3, 2),
            ("200%", 2, 1),
            ("250%", 5, 2),
            ("300%", 3, 1),
        )
        self._zoom_idx: dict[str, int] = {key: 3 for key, _ in PLOT_TABS}  # default 100%
        self._drag_target: str | None = None
        self._denah_transform: tuple[float, float, float, float, float] = (10.0, 10.0, 10.0, 20.0, 20.0)
        self._suspend_denah_trace = False
        self._denah_win: tk.Toplevel | None = None
        self.denah_canvas: tk.Canvas | None = None
        self._lbl_denah_coords: ttk.Label | None = None
        self._active_place_target: str | None = None
        self._palette_buttons: dict[str, ttk.Button] = {}

        self._setup_fonts()
        self._build_layout()
        self._apply_theme(self._theme_mode)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if not self._show_splash_if_banner():
            self._maximize_window()
        self.after(60, self.refresh_all)

    def _show_splash_if_banner(self, duration_ms: int = 5000) -> bool:
        """Display banner.png or banner.txt as a centered splash screen before the main window."""
        script_dir = runner.ROOT_DIR / "script"
        png_path = script_dir / "banner.png"
        txt_path = script_dir / "banner.txt"
        banner_img: tk.PhotoImage | None = None
        banner_txt = ""

        if png_path.is_file():
            try:
                banner_img = tk.PhotoImage(file=str(png_path))
            except tk.TclError:
                banner_img = None
        if banner_img is None and txt_path.is_file():
            try:
                banner_txt = txt_path.read_text(encoding="utf-8").strip("\n")
            except OSError:
                banner_txt = ""

        if banner_img is None and not banner_txt.strip():
            return False

        self.withdraw()
        p = self._pal
        splash = tk.Toplevel(self)
        splash.overrideredirect(True)
        splash.configure(bg=p["header_bg"])
        splash.attributes("-topmost", True)

        frame = tk.Frame(
            splash,
            bg=p["header_bg"],
            highlightbackground=p["accent"],
            highlightthickness=2,
            padx=20,
            pady=16,
        )
        frame.pack(fill="both", expand=True)

        if banner_img is not None:
            splash._banner_ref = banner_img  # type: ignore[attr-defined]
            tk.Label(frame, image=banner_img, bg=p["header_bg"]).pack(pady=(0, 10))
        else:
            tk.Label(
                frame,
                text=banner_txt,
                bg=p["header_bg"],
                fg=p["ink"],
                font=self._fonts["mono"],
                justify="left",
            ).pack(pady=(0, 10))

        bar = ttk.Progressbar(frame, mode="indeterminate", length=360)
        bar.pack(fill="x", pady=(0, 6))
        bar.start(12)
        tk.Label(
            frame,
            text="Memuat Orbit Dust Monitor Tool...",
            bg=p["header_bg"],
            fg=p["muted"],
            font=self._fonts["small"],
        ).pack()

        splash.update_idletasks()
        sw, sh = splash.winfo_screenwidth(), splash.winfo_screenheight()
        ww, wh = splash.winfo_reqwidth(), splash.winfo_reqheight()
        x = max(0, (sw - ww) // 2)
        y = max(0, (sh - wh) // 2)
        splash.geometry(f"{ww}x{wh}+{x}+{y}")

        closed = {"done": False}

        def finish(_event=None) -> None:
            if closed["done"]:
                return
            closed["done"] = True
            try:
                bar.stop()
                splash.destroy()
            except tk.TclError:
                pass
            if self.winfo_exists():
                self.deiconify()
                self._maximize_window()

        splash.protocol("WM_DELETE_WINDOW", lambda: None)
        splash.after(duration_ms, finish)
        return True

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

    def _setup_fonts(self) -> None:
        family = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
        self._fonts = {
            "title": (family, 11, "bold"),
            "base": (family, 9),
            "bold": (family, 9, "bold"),
            "small": (family, 8),
            "mono": ("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9),
            "readout": (family, 14, "bold"),
        }

    def _apply_theme(self, mode: str) -> None:
        self._theme_mode = mode if mode in THEMES else "light"
        p = THEMES[self._theme_mode]
        self._pal = p
        style = ttk.Style(self)
        available = style.theme_names()

        if self._theme_mode == "light" and os.name == "nt" and "vista" in available:
            style.theme_use("vista")
            self._bg = style.lookup("TFrame", "background") or p["bg"]
        elif self._theme_mode == "light" and platform.system() == "Darwin" and "aqua" in available:
            style.theme_use("aqua")
            self._bg = style.lookup("TFrame", "background") or p["bg"]
        else:
            if "clam" in available:
                style.theme_use("clam")
            self._bg = p["bg"]
            style.configure(".", background=p["bg"], foreground=p["ink"], font=self._fonts["base"])
            style.configure("TFrame", background=p["bg"])
            style.configure("TLabel", background=p["bg"], foreground=p["ink"])
            style.configure("TLabelframe", background=p["bg"], foreground=p["ink"], bordercolor=p["border"])
            style.configure("TLabelframe.Label", background=p["bg"], foreground=p["ink"])
            style.configure("TButton", background=p["btn_bg"], foreground=p["ink"], bordercolor=p["border"], padding=(10, 4))
            style.map(
                "TButton",
                background=[("active", p["btn_hover"]), ("disabled", p["bg"])],
                foreground=[("disabled", p["muted"])],
            )
            style.configure(
                "Primary.TButton",
                background=p["accent"],
                foreground=p["accent_fg"],
                bordercolor=p["accent"],
                font=self._fonts["bold"],
                padding=(14, 5),
            )
            style.map(
                "Primary.TButton",
                background=[("active", p["accent_hover"]), ("disabled", p["btn_bg"])],
                foreground=[("disabled", p["muted"])],
            )
            style.configure("TCheckbutton", background=p["bg"], foreground=p["ink"])
            style.map("TCheckbutton", background=[("active", p["bg"])])
            style.configure(
                "TCombobox",
                fieldbackground=p["surface"],
                background=p["btn_bg"],
                foreground=p["ink"],
                arrowcolor=p["ink"],
                bordercolor=p["border"],
            )
            style.map(
                "TCombobox",
                fieldbackground=[("readonly", p["surface"]), ("disabled", p["bg"])],
                foreground=[("readonly", p["ink"]), ("disabled", p["muted"])],
            )
            style.configure(
                "TEntry",
                fieldbackground=p["surface"],
                foreground=p["ink"],
                insertcolor=p["ink"],
                bordercolor=p["border"],
            )
            style.configure(
                "Treeview",
                background=p["surface"],
                fieldbackground=p["surface"],
                foreground=p["ink"],
                bordercolor=p["border"],
            )
            style.configure("Treeview.Heading", background=p["btn_bg"], foreground=p["ink"], bordercolor=p["border"])
            style.map("Treeview", background=[("selected", p["accent"])], foreground=[("selected", p["accent_fg"])])
            style.configure("Horizontal.TProgressbar", background=p["ok"], troughcolor=p["trough"], bordercolor=p["border"])
            style.configure("TNotebook", background=p["bg"], bordercolor=p["border"])
            style.configure("TNotebook.Tab", background=p["tab_bg"], foreground=p["ink"], padding=(10, 5))
            style.map("TNotebook.Tab", background=[("selected", p["bg"])], foreground=[("selected", p["ink"])])
            style.configure("Vertical.TScrollbar", background=p["btn_bg"], troughcolor=p["bg"], arrowcolor=p["ink"])

        self.configure(bg=self._bg)
        self.option_add("*TCombobox*Listbox.background", p["surface"])
        self.option_add("*TCombobox*Listbox.foreground", p["ink"])
        self.option_add("*TCombobox*Listbox.selectBackground", p["accent"])
        self.option_add("*TCombobox*Listbox.selectForeground", p["accent_fg"])

        style.configure("Section.TLabelframe.Label", font=self._fonts["bold"])
        style.configure("Muted.TLabel", foreground=p["muted"], font=self._fonts["small"])
        style.configure("Ok.TLabel", foreground=p["ok"], font=self._fonts["small"])
        style.configure("Warn.TLabel", foreground=p["warn"], font=self._fonts["small"])
        style.configure("Err.TLabel", foreground=p["err"], font=self._fonts["small"])
        if self._theme_mode == "light" and (os.name == "nt" or platform.system() == "Darwin"):
            style.configure("Primary.TButton", font=self._fonts["bold"], padding=(14, 5))

        # Update non-ttk tk widgets
        self.hdr_frame.configure(bg=p["header_bg"], highlightbackground=p["border"])
        self.lbl_app_title.configure(bg=p["header_bg"], fg=p["ink"])
        self.lbl_top_summary.configure(bg=p["header_bg"], fg=p["muted"])
        self.lbl_mon_val.configure(bg=self._bg, fg=p["ink"])
        if self._denah_win is not None and self._denah_win.winfo_exists():
            self._denah_win.configure(bg=self._bg)
        if self.denah_canvas is not None and self.denah_canvas.winfo_exists():
            self.denah_canvas.configure(bg=p["surface"], highlightbackground=p["border"])
        for frame in self._tab_frames:
            frame.configure(bg=p["surface"])
        for canvas in self.tab_canvases.values():
            canvas.configure(bg=p["surface"])
            canvas.itemconfigure("placeholder", fill=p["muted"])

        self.btn_theme.configure(text="Mode Terang" if self._theme_mode == "dark" else "Mode Gelap")
        self.draw_denah()

    def _on_toggle_theme(self) -> None:
        next_mode = "light" if self._theme_mode == "dark" else "dark"
        self._apply_theme(next_mode)
        _save_theme_pref(next_mode)

    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        root = ttk.Frame(self, padding=(12, 8, 12, 10))
        root.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        # Compact top summary strip
        p = self._pal
        self.hdr_frame = tk.Frame(root, bg=p["header_bg"], highlightbackground=p["border"], highlightthickness=1)
        self.hdr_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.lbl_app_title = tk.Label(
            self.hdr_frame,
            text="Orbit Dust Monitor Tool",
            bg=p["header_bg"],
            fg=p["ink"],
            font=self._fonts["title"],
        )
        self.lbl_app_title.pack(anchor="w", padx=10, pady=(6, 0))
        self.lbl_top_summary = tk.Label(
            self.hdr_frame,
            text="Memeriksa status perangkat & folder data...",
            bg=p["header_bg"],
            fg=p["muted"],
            font=self._fonts["small"],
        )
        self.lbl_top_summary.pack(anchor="w", padx=10, pady=(1, 6))

        # 3-tab Notebook (each tab uses the full maximized space for its own job)
        self.main_tabs = ttk.Notebook(root)
        self.main_tabs.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        tab_arduino = ttk.Frame(self.main_tabs, padding=(10, 10))
        tab_sd = ttk.Frame(self.main_tabs, padding=(10, 10))
        tab_plot = ttk.Frame(self.main_tabs, padding=(10, 10))
        self.main_tabs.add(tab_arduino, text="1. Arduino")
        self.main_tabs.add(tab_sd, text="2. Impor SD")
        self.main_tabs.add(tab_plot, text="3. Peta & Grafik")

        self._build_arduino_tab(tab_arduino)
        self._build_sd_tab(tab_sd)
        self._build_plot_tab(tab_plot)

        # Shared Rufus-style Status + Action Bar
        self._build_status_section(root)
        self._build_action_bar(root)

    # ------------------------------------------------------------------ Tab 1: Arduino

    def _build_arduino_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=0, minsize=460)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        left_col = ttk.Frame(parent)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left_col.columnconfigure(0, weight=1)

        # Device & Port section
        dev = ttk.LabelFrame(left_col, text="Perangkat & Koneksi", style="Section.TLabelframe", padding=(8, 6))
        dev.grid(row=0, column=0, sticky="ew", pady=(0, 8))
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
        cal = ttk.LabelFrame(left_col, text="Kalibrasi & Baseline Sensor", style="Section.TLabelframe", padding=(8, 6))
        cal.grid(row=1, column=0, sticky="ew", pady=(0, 8))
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

        # Arduino primary action buttons
        act = ttk.Frame(left_col)
        act.grid(row=2, column=0, sticky="ew", pady=(2, 0))
        act.columnconfigure((0, 1, 2), weight=1)
        self.btn_ard_cal = ttk.Button(act, text="Kalibrasi Unit", command=self._on_calibrate_unit)
        self.btn_ard_cal.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_ard_upload = ttk.Button(act, text="Upload Program", style="Primary.TButton", command=self._on_upload_unit)
        self.btn_ard_upload.grid(row=0, column=1, sticky="ew", padx=(0, 4))
        self.btn_ard_monitor = ttk.Button(act, text="Monitor Langsung", command=self._on_toggle_monitor)
        self.btn_ard_monitor.grid(row=0, column=2, sticky="ew")

        # Right column: Live Monitor readout + recent serial rows
        mon = ttk.LabelFrame(parent, text="Monitor Langsung (Serial)", style="Section.TLabelframe", padding=(10, 8))
        mon.grid(row=0, column=1, sticky="nsew")
        mon.columnconfigure(0, weight=1)
        mon.rowconfigure(3, weight=1)

        self.lbl_mon_val = tk.Label(
            mon,
            text="- ug/m3",
            bg=self._pal["bg"],
            fg=self._pal["ink"],
            font=self._fonts["readout"],
            anchor="w",
        )
        self.lbl_mon_val.grid(row=0, column=0, sticky="w")
        self.lbl_mon_meta = ttk.Label(mon, text="Klik Monitor Langsung untuk membaca data serial.", style="Muted.TLabel")
        self.lbl_mon_meta.grid(row=1, column=0, sticky="w", pady=(2, 4))
        self.mon_meter = ttk.Progressbar(mon, mode="determinate", maximum=500, value=0)
        self.mon_meter.grid(row=2, column=0, sticky="ew", pady=(0, 8))

        self.tree_mon = ttk.Treeview(mon, columns=("sec", "ts", "unit", "val"), show="headings", height=12)
        for col, title, w in (
            ("sec", "Detik", 70),
            ("ts", "Timestamp", 170),
            ("unit", "Unit", 80),
            ("val", "Debu (ug/m3)", 110),
        ):
            self.tree_mon.heading(col, text=title)
            self.tree_mon.column(col, width=w, anchor="center" if col != "ts" else "w")
        self.tree_mon.grid(row=3, column=0, sticky="nsew")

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
        parent.columnconfigure(0, weight=0, minsize=460)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        left_col = ttk.Frame(parent)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left_col.columnconfigure(0, weight=1)

        data_box = ttk.LabelFrame(left_col, text="Sumber Data", style="Section.TLabelframe", padding=(8, 6))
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

        geo_box = ttk.LabelFrame(left_col, text="Posisi Area & Sensor (meter)", style="Section.TLabelframe", padding=(8, 6))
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

        self.var_source_mode = tk.StringVar(value="Titik")
        for opt_key in ("Dust_Source_W_m", "Dust_Source_H_m"):
            v = tk.StringVar(value="0")
            v.trace_add("write", lambda *_a: self.draw_denah())
            self.geo_vars[opt_key] = v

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
        trow.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        trow.columnconfigure(1, weight=1)
        self.var_snap_grid = tk.BooleanVar(value=True)
        self.btn_open_grid = ttk.Button(trow, text="Atur Posisi di Grid...", command=self._open_denah_window)
        self.btn_open_grid.grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.btn_plot_adv = ttk.Button(trow, text="Opsi lanjutan", command=self._toggle_plot_advanced)
        self.btn_plot_adv.grid(row=0, column=2, sticky="e", padx=(0, 4))
        self.btn_save_geo = ttk.Button(trow, text="Simpan Excel", command=self._on_save_geometry)
        self.btn_save_geo.grid(row=0, column=3, sticky="e")

        self.lbl_step2_info = ttk.Label(
            geo_box,
            text="Isi koordinat manual atau klik 'Atur Posisi di Grid...' untuk geser langsung.",
            style="Muted.TLabel",
        )
        self.lbl_step2_info.grid(row=3, column=0, sticky="w", pady=(3, 0))

        self.plot_adv_frame = ttk.Frame(geo_box)
        self.plot_adv_frame.columnconfigure(0, weight=1)

        adv_in = ttk.Frame(self.plot_adv_frame)
        adv_in.grid(row=0, column=0, sticky="ew", pady=(5, 0))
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

        # Plot statistic & time-window selector (with explanation)
        opt_box = ttk.LabelFrame(left_col, text="Opsi Plot (Statistik & Interval)", style="Section.TLabelframe", padding=(8, 6))
        opt_box.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        opt_box.columnconfigure((0, 1), weight=1)

        ttk.Label(opt_box, text="Metode statistik", style="Muted.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Label(opt_box, text="Interval pembuatan peta", style="Muted.TLabel").grid(row=0, column=1, sticky="w")

        self.var_stat_choice = tk.StringVar(value=STAT_CHOICES[0][1])
        self.cmb_stat = ttk.Combobox(
            opt_box,
            textvariable=self.var_stat_choice,
            values=[lbl for _, lbl, _ in STAT_CHOICES],
            state="readonly",
        )
        self.cmb_stat.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(2, 3))
        self.cmb_stat.bind("<<ComboboxSelected>>", lambda _e: self._update_stat_hint())

        self.var_win_choice = tk.StringVar(value=WINDOW_CHOICES[0][1])
        self.cmb_win = ttk.Combobox(
            opt_box,
            textvariable=self.var_win_choice,
            values=[lbl for _, lbl in WINDOW_CHOICES],
            state="readonly",
        )
        self.cmb_win.grid(row=1, column=1, sticky="ew", pady=(2, 3))

        self.lbl_stat_hint = ttk.Label(
            opt_box, text=STAT_CHOICES[0][2], style="Muted.TLabel", wraplength=425
        )
        self.lbl_stat_hint.grid(row=2, column=0, columnspan=2, sticky="w")

        self.btn_run_plot = ttk.Button(
            left_col, text="MULAI: Buat Peta & Grafik", style="Primary.TButton", command=self._on_run_main
        )
        self.btn_run_plot.grid(row=3, column=0, sticky="ew", pady=(2, 0))

        # Right column inside Tab 3 ONLY: Plot Visualization Viewer
        viewer_col = ttk.Frame(parent)
        viewer_col.grid(row=0, column=1, sticky="nsew")
        self._build_viewer(viewer_col)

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
        self.btn_theme = ttk.Button(bar, text="Mode Gelap", command=self._on_toggle_theme)
        self.btn_theme.grid(row=0, column=2, padx=(0, 4))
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

        self.var_plot_seg = tk.StringVar()
        self.cmb_plot_seg = ttk.Combobox(hdr, textvariable=self.var_plot_seg, state="readonly", width=22)
        self.cmb_plot_seg.grid(row=0, column=1, padx=(0, 6))
        self.cmb_plot_seg.bind("<<ComboboxSelected>>", lambda _e: self._on_plot_seg_changed())

        ttk.Button(hdr, text="-", width=3, command=lambda: self._step_preview_zoom(-1)).grid(row=0, column=2, padx=(0, 2))
        self.lbl_zoom_pct = ttk.Label(hdr, text="100%", width=5, anchor="center", style="Muted.TLabel")
        self.lbl_zoom_pct.grid(row=0, column=3, padx=(0, 2))
        ttk.Button(hdr, text="+", width=3, command=lambda: self._step_preview_zoom(1)).grid(row=0, column=4, padx=(0, 2))
        ttk.Button(hdr, text="Reset", width=6, command=self._reset_preview_zoom).grid(row=0, column=5, padx=(0, 6))

        ttk.Button(hdr, text="Buka SVG", command=self._on_open_svg).grid(row=0, column=6, padx=(0, 4))
        ttk.Button(
            hdr,
            text="Buka Folder",
            command=lambda: open_in_os(
                runner.PLOT_DIR / self.var_plot_dir.get() if self.var_plot_dir.get() else runner.PLOT_DIR
            ),
        ).grid(row=0, column=7)

        self.notebook = ttk.Notebook(box)
        self.notebook.grid(row=1, column=0, sticky="nsew")
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._sync_zoom_label())

        self.tab_canvases: dict[str, tk.Canvas] = {}
        for key, title in PLOT_TABS:
            frame = tk.Frame(self.notebook, bg=self._pal["surface"])
            self._tab_frames.append(frame)
            frame.columnconfigure(0, weight=1)
            frame.rowconfigure(0, weight=1)

            canvas = tk.Canvas(frame, bg=self._pal["surface"], highlightthickness=0)
            canvas.grid(row=0, column=0, sticky="nsew")
            canvas.bind("<ButtonPress-1>", lambda e, c=canvas: c.scan_mark(e.x, e.y))
            canvas.bind("<B1-Motion>", lambda e, c=canvas: c.scan_dragto(e.x, e.y, gain=1))
            canvas.bind("<MouseWheel>", lambda e: self._step_preview_zoom(1 if e.delta > 0 else -1))
            canvas.bind("<Button-4>", lambda _e: self._step_preview_zoom(1))
            canvas.bind("<Button-5>", lambda _e: self._step_preview_zoom(-1))

            self.notebook.add(frame, text=title)
            self.tab_canvases[key] = canvas
            self._draw_preview_placeholder(
                key,
                "Belum ada pratinjau.\nJalankan MULAI pada tab 3. Peta & Grafik untuk melihat hasil.",
            )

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
            self.btn_plot_adv.configure(text="Sembunyikan opsi")
        else:
            self.plot_adv_frame.grid_forget()
            self.btn_plot_adv.configure(text="Opsi lanjutan")

    def _ensure_positions_populated(self) -> None:
        """Auto-fill only missing Area / Source / Unit coordinates so every marker is visible on the grid."""
        self._suspend_denah_trace = True
        try:
            try:
                ax = float(self.geo_vars["Area_X_m"].get())
                if not math.isfinite(ax) or ax <= 0:
                    raise ValueError
            except ValueError:
                ax = 10.0
                self.geo_vars["Area_X_m"].set("10")

            try:
                ay = float(self.geo_vars["Area_Y_m"].get())
                if not math.isfinite(ay) or ay <= 0:
                    raise ValueError
            except ValueError:
                ay = 10.0
                self.geo_vars["Area_Y_m"].set("10")

            if not self.geo_vars["Dust_Source_X_m"].get().strip():
                self.geo_vars["Dust_Source_X_m"].set(f"{round(ax * 0.5, 1):g}")
            if not self.geo_vars["Dust_Source_Y_m"].get().strip():
                self.geo_vars["Dust_Source_Y_m"].set(f"{round(ay * 0.5, 1):g}")

            defaults = {
                "Unit 01": (round(ax * 0.2, 1), round(ay * 0.2, 1)),
                "Unit 02": (round(ax * 0.8, 1), round(ay * 0.2, 1)),
                "Unit 03": (round(ax * 0.2, 1), round(ay * 0.8, 1)),
                "Unit 04": (round(ax * 0.8, 1), round(ay * 0.8, 1)),
            }
            for uid, (dx, dy) in defaults.items():
                vx, vy = self.unit_vars[uid]
                if not vx.get().strip():
                    vx.set(f"{dx:g}")
                if not vy.get().strip():
                    vy.set(f"{dy:g}")
        finally:
            self._suspend_denah_trace = False

    def _open_denah_window(self) -> None:
        """Open a spacious floating window with an interactive drag-on-grid canvas."""
        self._ensure_positions_populated()
        if self._denah_win is not None and self._denah_win.winfo_exists():
            self._denah_win.lift()
            self._denah_win.focus_force()
            self.draw_denah()
            return

        win = tk.Toplevel(self)
        win.title("Atur Posisi Sensor & Sumber Debu (Grid Interaktif)")
        win.geometry("800x650")
        win.minsize(600, 480)
        win.configure(bg=self._bg)
        win.transient(self)
        self._denah_win = win

        def _close_win(_event=None) -> None:
            self._drag_target = None
            self._active_place_target = None
            self._palette_buttons.clear()
            self.denah_canvas = None
            self._lbl_denah_coords = None
            self._denah_win = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", _close_win)
        win.bind("<Escape>", _close_win)

        wrap = ttk.Frame(win, padding=10)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(2, weight=1)

        # Toolbar row 1: Area size + snap + reset
        top1 = ttk.Frame(wrap)
        top1.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(top1, text="Area X (m):").pack(side="left")
        ent_ax = ttk.Entry(top1, textvariable=self.geo_vars["Area_X_m"], width=6)
        ent_ax.pack(side="left", padx=(4, 10))
        ttk.Label(top1, text="Area Y (m):").pack(side="left")
        ent_ay = ttk.Entry(top1, textvariable=self.geo_vars["Area_Y_m"], width=6)
        ent_ay.pack(side="left", padx=(4, 12))
        ent_ax.bind("<FocusOut>", lambda _e: self._clamp_all_inside_area())
        ent_ay.bind("<FocusOut>", lambda _e: self._clamp_all_inside_area())
        ent_ax.bind("<Return>", lambda _e: self._clamp_all_inside_area())
        ent_ay.bind("<Return>", lambda _e: self._clamp_all_inside_area())
        ttk.Checkbutton(top1, text="Snap grid", variable=self.var_snap_grid).pack(side="left", padx=(0, 8))
        ttk.Button(top1, text="Tata Default", command=self._on_default_positions).pack(side="left", padx=(0, 6))
        ttk.Button(top1, text="Masukkan Semua ke Area", command=self._clamp_all_inside_area).pack(side="left")

        # Toolbar row 2: Source shape (Point vs Area) + dimensions
        top2 = ttk.Frame(wrap)
        top2.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top2, text="Bentuk Sumber:").pack(side="left")
        cmb_src_mode = ttk.Combobox(
            top2, textvariable=self.var_source_mode, values=("Titik", "Area"), state="readonly", width=10
        )
        cmb_src_mode.pack(side="left", padx=(4, 12))

        src_size_frame = ttk.Frame(top2)
        ttk.Label(src_size_frame, text="Lebar Sumber (m):").pack(side="left")
        ttk.Entry(src_size_frame, textvariable=self.geo_vars["Dust_Source_W_m"], width=6).pack(side="left", padx=(4, 10))
        ttk.Label(src_size_frame, text="Panjang Sumber (m):").pack(side="left")
        ttk.Entry(src_size_frame, textvariable=self.geo_vars["Dust_Source_H_m"], width=6).pack(side="left", padx=(4, 0))
        ttk.Label(src_size_frame, text="(seret sudut kotak untuk ubah ukuran)", style="Muted.TLabel").pack(
            side="left", padx=(8, 0)
        )

        def _sync_source_mode(_event=None) -> None:
            if self.var_source_mode.get() == "Area":
                try:
                    w_val = float(self.geo_vars["Dust_Source_W_m"].get() or 0)
                    h_val = float(self.geo_vars["Dust_Source_H_m"].get() or 0)
                except ValueError:
                    w_val, h_val = 0.0, 0.0
                if w_val <= 0:
                    self.geo_vars["Dust_Source_W_m"].set("1")
                if h_val <= 0:
                    self.geo_vars["Dust_Source_H_m"].set("1")
                src_size_frame.pack(side="left")
            else:
                self.geo_vars["Dust_Source_W_m"].set("0")
                self.geo_vars["Dust_Source_H_m"].set("0")
                src_size_frame.pack_forget()
            self.draw_denah()

        cmb_src_mode.bind("<<ComboboxSelected>>", _sync_source_mode)
        _sync_source_mode()

        # Body: Left Unit/Source palette + Right spacious grid canvas
        body = ttk.Frame(wrap)
        body.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        pal_box = ttk.LabelFrame(body, text="Pilih & Tempatkan", style="Section.TLabelframe", padding=6)
        pal_box.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        ttk.Label(
            pal_box,
            text="Klik item lalu klik di grid\nuntuk menempatkan langsung,\natau seret titik di grid.",
            style="Muted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(0, 6))

        self._palette_buttons.clear()
        for key, label in (
            ("SOURCE", "Sumber Debu"),
            ("Unit 01", "Unit 01"),
            ("Unit 02", "Unit 02"),
            ("Unit 03", "Unit 03"),
            ("Unit 04", "Unit 04"),
        ):
            btn = ttk.Button(
                pal_box,
                text=label,
                width=18,
                command=lambda k=key: self._select_palette_target(k),
            )
            btn.pack(fill="x", pady=2)
            self._palette_buttons[key] = btn

        # Large resizable grid canvas
        canvas = tk.Canvas(
            body,
            bg=self._pal["surface"],
            highlightbackground=self._pal["border"],
            highlightthickness=1,
            cursor="crosshair",
        )
        canvas.grid(row=0, column=1, sticky="nsew")
        canvas.bind("<Configure>", lambda _e: self.draw_denah())
        canvas.bind("<ButtonPress-1>", self._on_denah_press)
        canvas.bind("<B1-Motion>", self._on_denah_drag)
        canvas.bind("<ButtonRelease-1>", self._on_denah_release)
        self.denah_canvas = canvas

        # Bottom status & actions
        bot = ttk.Frame(wrap)
        bot.grid(row=3, column=0, sticky="ew")
        bot.columnconfigure(0, weight=1)
        self._lbl_denah_coords = ttk.Label(
            bot,
            text="Seret titik U1-U4 / Sumber di grid, atau pilih dari panel kiri lalu klik lokasi di grid.",
            style="Muted.TLabel",
            wraplength=460,
        )
        self._lbl_denah_coords.grid(row=0, column=0, sticky="w")
        ttk.Button(bot, text="Simpan ke Excel", command=self._on_save_geometry).grid(row=0, column=1, padx=(8, 6))
        ttk.Button(bot, text="Selesai", style="Primary.TButton", command=_close_win).grid(row=0, column=2)

        self._clamp_all_inside_area()
        win.after(20, self.draw_denah)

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
            frame,
            bg=self._pal["surface"],
            fg=self._pal["ink"],
            insertbackground=self._pal["ink"],
            font=self._fonts["mono"],
            relief="solid",
            borderwidth=1,
            wrap="word",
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
        for cmb in (
            self.cmb_workbook,
            self.cmb_plot_dir,
            self.cmb_plot_seg,
            self.cmb_stat,
            self.cmb_win,
            self.cmb_ard_unit,
            self.cmb_ard_board,
            self.cmb_ard_room,
        ):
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
                color = self._pal["err"] if val >= 450.0 else self._pal["ink"]
                self.lbl_mon_val.configure(text=f"{val:.1f} ug/m3  ({unit_id})", fg=color)
                self.lbl_mon_meta.configure(
                    text=f"Waktu: {ts}  |  Detik ke-{elapsed}" + ("  |  JENUH (>450)" if val >= 450 else ""),
                    style="Err.TLabel" if val >= 450.0 else "Muted.TLabel",
                )
                self.mon_meter.configure(value=min(500.0, max(0.0, val)))
                self.tree_mon.insert("", 0, values=(elapsed, ts, unit_id, f"{val:.1f}"))
                children = self.tree_mon.get_children()
                if len(children) > 50:
                    self.tree_mon.delete(children[-1])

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
        self._suspend_denah_trace = True
        try:
            for key, var in self.geo_vars.items():
                val = area.get(key)
                if key in ("Dust_Source_W_m", "Dust_Source_H_m"):
                    var.set("0" if val is None else f"{val:g}")
                else:
                    var.set("" if val is None else str(val))
            sw = float(area.get("Dust_Source_W_m") or 0.0)
            sh = float(area.get("Dust_Source_H_m") or 0.0)
            self.var_source_mode.set("Area" if (sw > 0 and sh > 0) else "Titik")
            sensors = res.get("sensors", {})
            for uid, (vx, vy) in self.unit_vars.items():
                coords = sensors.get(uid, {})
                xm = coords.get("X_m")
                ym = coords.get("Y_m")
                vx.set("" if xm is None else str(xm))
                vy.set("" if ym is None else str(ym))
        finally:
            self._suspend_denah_trace = False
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

    def _on_default_positions(self) -> None:
        """Populate sensible default area & 4-corner sensor coordinates for quick dragging."""
        try:
            ax = float(self.geo_vars["Area_X_m"].get() or 10)
            ay = float(self.geo_vars["Area_Y_m"].get() or 10)
            if not (math.isfinite(ax) and math.isfinite(ay)) or ax <= 0 or ay <= 0:
                ax, ay = 10.0, 10.0
        except ValueError:
            ax, ay = 10.0, 10.0

        self._suspend_denah_trace = True
        try:
            self.geo_vars["Area_X_m"].set(f"{ax:g}")
            self.geo_vars["Area_Y_m"].set(f"{ay:g}")
            self.geo_vars["Dust_Source_X_m"].set(f"{round(ax * 0.5, 1):g}")
            self.geo_vars["Dust_Source_Y_m"].set(f"{round(ay * 0.5, 1):g}")
            defaults = {
                "Unit 01": (round(ax * 0.2, 1), round(ay * 0.2, 1)),
                "Unit 02": (round(ax * 0.8, 1), round(ay * 0.2, 1)),
                "Unit 03": (round(ax * 0.2, 1), round(ay * 0.8, 1)),
                "Unit 04": (round(ax * 0.8, 1), round(ay * 0.8, 1)),
            }
            for uid, (ux, uy) in defaults.items():
                vx, vy = self.unit_vars[uid]
                vx.set(f"{ux:g}")
                vy.set(f"{uy:g}")
        finally:
            self._suspend_denah_trace = False
        self.lbl_step2_info.configure(text="Posisi default diterapkan. Seret titik di grid untuk menyesuaikan.", style="Ok.TLabel")
        self.draw_denah()

    def _select_palette_target(self, target: str) -> None:
        self._active_place_target = None if self._active_place_target == target else target
        self._update_palette_labels()
        if self._active_place_target and self._lbl_denah_coords is not None and self._lbl_denah_coords.winfo_exists():
            lbl = "Sumber Debu" if target == "SOURCE" else target
            self._lbl_denah_coords.configure(text=f"Klik di grid untuk menempatkan {lbl} (atau seret langsung).")

    def _update_palette_labels(self) -> None:
        if not self._palette_buttons:
            return
        for key, btn in self._palette_buttons.items():
            if not btn.winfo_exists():
                continue
            if key == "SOURCE":
                sx = self.geo_vars["Dust_Source_X_m"].get().strip() or "-"
                sy = self.geo_vars["Dust_Source_Y_m"].get().strip() or "-"
                base = f"Sumber ({sx}, {sy})"
            else:
                vx, vy = self.unit_vars[key]
                ux = vx.get().strip() or "-"
                uy = vy.get().strip() or "-"
                base = f"{key} ({ux}, {uy})"
            active = self._active_place_target == key
            btn.configure(
                text=f"> {base}" if active else base,
                style="Primary.TButton" if active else "TButton",
            )

    def _clamp_all_inside_area(self) -> None:
        """Keep Source and all 4 units inside [0, Area_X] x [0, Area_Y] when Area shrinks."""
        try:
            ax = float(self.geo_vars["Area_X_m"].get())
            ay = float(self.geo_vars["Area_Y_m"].get())
            if not (math.isfinite(ax) and math.isfinite(ay)) or ax <= 0 or ay <= 0:
                return
        except ValueError:
            return

        defaults = {
            "Unit 01": (round(ax * 0.2, 2), round(ay * 0.2, 2)),
            "Unit 02": (round(ax * 0.8, 2), round(ay * 0.2, 2)),
            "Unit 03": (round(ax * 0.2, 2), round(ay * 0.8, 2)),
            "Unit 04": (round(ax * 0.8, 2), round(ay * 0.8, 2)),
        }
        changed = False
        self._suspend_denah_trace = True
        try:
            try:
                sx = float(self.geo_vars["Dust_Source_X_m"].get())
                sy = float(self.geo_vars["Dust_Source_Y_m"].get())
                if not (0.0 <= sx <= ax and 0.0 <= sy <= ay):
                    self.geo_vars["Dust_Source_X_m"].set(f"{round(ax * 0.5, 2):g}")
                    self.geo_vars["Dust_Source_Y_m"].set(f"{round(ay * 0.5, 2):g}")
                    changed = True
            except ValueError:
                pass

            if self.var_source_mode.get() == "Area":
                try:
                    sw = float(self.geo_vars["Dust_Source_W_m"].get() or 0)
                    sh = float(self.geo_vars["Dust_Source_H_m"].get() or 0)
                    if sw > ax:
                        self.geo_vars["Dust_Source_W_m"].set(f"{round(ax * 0.5, 2):g}")
                        changed = True
                    if sh > ay:
                        self.geo_vars["Dust_Source_H_m"].set(f"{round(ay * 0.5, 2):g}")
                        changed = True
                except ValueError:
                    pass

            for uid, (dx, dy) in defaults.items():
                vx, vy = self.unit_vars[uid]
                try:
                    ux = float(vx.get())
                    uy = float(vy.get())
                except ValueError:
                    continue
                if not (0.0 <= ux <= ax and 0.0 <= uy <= ay):
                    vx.set(f"{dx:g}")
                    vy.set(f"{dy:g}")
                    changed = True
        finally:
            self._suspend_denah_trace = False

        if changed:
            msg = f"Unit yang di luar area ({ax:g}x{ay:g} m) dipindahkan otomatis ke dalam area."
            self.lbl_step2_info.configure(text=msg, style="Muted.TLabel")
            if self._lbl_denah_coords is not None and self._lbl_denah_coords.winfo_exists():
                self._lbl_denah_coords.configure(text=msg)
        self.draw_denah()

    def _px_to_world(self, px: float, py: float) -> tuple[float, float]:
        ax, ay, scale, ox, oy = self._denah_transform
        wx = (px - ox) / max(scale, 1e-6)
        wy = ay - (py - oy) / max(scale, 1e-6)
        wx = max(0.0, min(ax, wx))
        wy = max(0.0, min(ay, wy))
        if self.var_snap_grid.get():
            step = 0.1 if min(ax, ay) <= 3.0 else 0.5
        else:
            step = 0.05 if min(ax, ay) <= 3.0 else 0.1
        wx = round(round(wx / step) * step, 2)
        wy = round(round(wy / step) * step, 2)
        return wx, wy

    def _on_denah_press(self, event: tk.Event) -> None:
        if self._busy:
            return
        if self._active_place_target:
            self._drag_target = self._active_place_target
            self._on_denah_drag(event)
            self._active_place_target = None
            self._update_palette_labels()
            return
        ax, ay, scale, ox, oy = self._denah_transform

        def to_px(x: float, y: float) -> tuple[float, float]:
            return ox + x * scale, oy + (ay - y) * scale

        candidates: list[tuple[float, str]] = []
        try:
            sx = float(self.geo_vars["Dust_Source_X_m"].get())
            sy = float(self.geo_vars["Dust_Source_Y_m"].get())
            if math.isfinite(sx) and math.isfinite(sy):
                sw = float(self.geo_vars["Dust_Source_W_m"].get() or 0)
                sh = float(self.geo_vars["Dust_Source_H_m"].get() or 0)
                if self.var_source_mode.get() == "Area" and sw > 0 and sh > 0:
                    hx, hy = to_px(sx + sw / 2.0, sy - sh / 2.0)
                    candidates.append((math.hypot(event.x - hx, event.y - hy), "SOURCE_RESIZE"))
                px, py = to_px(sx, sy)
                candidates.append((math.hypot(event.x - px, event.y - py), "SOURCE"))
        except ValueError:
            pass

        for uid, (vx, vy) in self.unit_vars.items():
            try:
                ux = float(vx.get())
                uy = float(vy.get())
            except ValueError:
                continue
            if math.isfinite(ux) and math.isfinite(uy):
                px, py = to_px(ux, uy)
                candidates.append((math.hypot(event.x - px, event.y - py), uid))

        if not candidates:
            return
        dist, target = min(candidates, key=lambda pair: pair[0])
        if dist <= 20.0:
            self._drag_target = target
            if self.denah_canvas is not None and self.denah_canvas.winfo_exists():
                cur = "sizing" if target == "SOURCE_RESIZE" else "fleur"
                self.denah_canvas.configure(cursor=cur)

    def _on_denah_drag(self, event: tk.Event) -> None:
        if not self._drag_target or self._busy:
            return
        wx, wy = self._px_to_world(float(event.x), float(event.y))
        self._suspend_denah_trace = True
        try:
            if self._drag_target == "SOURCE_RESIZE":
                sx = float(self.geo_vars["Dust_Source_X_m"].get() or 0)
                sy = float(self.geo_vars["Dust_Source_Y_m"].get() or 0)
                step = 0.5 if self.var_snap_grid.get() else 0.1
                new_w = max(step, round(round((abs(wx - sx) * 2.0) / step) * step, 2))
                new_h = max(step, round(round((abs(wy - sy) * 2.0) / step) * step, 2))
                self.geo_vars["Dust_Source_W_m"].set(f"{new_w:g}")
                self.geo_vars["Dust_Source_H_m"].set(f"{new_h:g}")
                msg = f"Ukuran Area Sumber: {new_w:g} x {new_h:g} m"
            elif self._drag_target == "SOURCE":
                self.geo_vars["Dust_Source_X_m"].set(f"{wx:g}")
                self.geo_vars["Dust_Source_Y_m"].set(f"{wy:g}")
                msg = f"Menggeser Sumber: ({wx:g}, {wy:g}) m"
            else:
                vx, vy = self.unit_vars[self._drag_target]
                vx.set(f"{wx:g}")
                vy.set(f"{wy:g}")
                msg = f"Menggeser {self._drag_target}: ({wx:g}, {wy:g}) m"
        finally:
            self._suspend_denah_trace = False
        self.lbl_step2_info.configure(text=msg, style="Muted.TLabel")
        if self._lbl_denah_coords is not None and self._lbl_denah_coords.winfo_exists():
            self._lbl_denah_coords.configure(text=msg)
        self.draw_denah()

    def _on_denah_release(self, _event: tk.Event) -> None:
        if self._drag_target:
            self._drag_target = None
            if self.denah_canvas is not None and self.denah_canvas.winfo_exists():
                self.denah_canvas.configure(cursor="crosshair")
            self.draw_denah()

    def draw_denah(self) -> None:
        if self._suspend_denah_trace:
            return
        if self.denah_canvas is None or not self.denah_canvas.winfo_exists():
            return
        c = self.denah_canvas
        c.delete("all")
        cw = c.winfo_width()
        ch = c.winfo_height()
        w = cw if cw > 10 else 520
        h = ch if ch > 10 else 420

        try:
            ax = float(self.geo_vars["Area_X_m"].get() or 10)
            ay = float(self.geo_vars["Area_Y_m"].get() or 10)
        except ValueError:
            ax, ay = 10.0, 10.0
        if not (math.isfinite(ax) and math.isfinite(ay)) or ax <= 0 or ay <= 0:
            ax, ay = 10.0, 10.0

        pad_l, pad_r, pad_t, pad_b = 42, 26, 24, 28
        usable_w = max(w - pad_l - pad_r, 40)
        usable_h = max(h - pad_t - pad_b, 40)
        scale = min(usable_w / ax, usable_h / ay)
        ox = pad_l + (usable_w - ax * scale) / 2
        oy = pad_t + (usable_h - ay * scale) / 2
        self._denah_transform = (ax, ay, scale, ox, oy)

        def to_px(x: float, y: float) -> tuple[float, float]:
            return ox + x * scale, oy + (ay - y) * scale

        p = self._pal
        x0, y0 = to_px(0, ay)
        x1, y1 = to_px(ax, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=p["ink"], width=1.5, fill=p["surface"])

        # Pick clean grid step (0.2, 0.5, 1, 2, 5, 10 m)
        max_dim = max(ax, ay)
        step = 1.0
        for cand in (0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0):
            if max_dim / cand <= 12:
                step = cand
                break

        gx = step
        while gx < ax - 1e-6:
            px, _ = to_px(gx, 0)
            c.create_line(px, y0, px, y1, fill=p["border"], dash=(2, 3))
            c.create_text(px, y1 + 9, text=f"{gx:g}", fill=p["muted"], font=self._fonts["small"])
            gx += step
        gy = step
        while gy < ay - 1e-6:
            _, py = to_px(0, gy)
            c.create_line(x0, py, x1, py, fill=p["border"], dash=(2, 3))
            c.create_text(x0 - 5, py, text=f"{gy:g}", anchor="e", fill=p["muted"], font=self._fonts["small"])
            gy += step

        # Origin & max axis labels
        c.create_text(x0, y1 + 9, text="0", fill=p["muted"], font=self._fonts["small"])
        c.create_text(x1, y1 + 9, text=f"{ax:g}m", fill=p["muted"], font=self._fonts["small"])
        c.create_text(x0 - 5, y0, text=f"{ay:g}m", anchor="e", fill=p["muted"], font=self._fonts["small"])

        self._update_palette_labels()

        try:
            sx = float(self.geo_vars["Dust_Source_X_m"].get())
            sy = float(self.geo_vars["Dust_Source_Y_m"].get())
            if math.isfinite(sx) and math.isfinite(sy):
                sw = float(self.geo_vars["Dust_Source_W_m"].get() or 0)
                sh = float(self.geo_vars["Dust_Source_H_m"].get() or 0)
                if self.var_source_mode.get() == "Area" and sw > 0 and sh > 0:
                    rx0, ry0 = to_px(sx - sw / 2.0, sy + sh / 2.0)
                    rx1, ry1 = to_px(sx + sw / 2.0, sy - sh / 2.0)
                    c.create_rectangle(
                        rx0, ry0, rx1, ry1,
                        outline=p["err"], width=2, dash=(4, 3), fill=p["err"], stipple="gray25",
                    )
                    # Bottom-right resize handle
                    c.create_rectangle(rx1 - 5, ry1 - 5, rx1 + 5, ry1 + 5, fill=p["err"], outline=p["surface"], width=1.5)
                    src_txt = f"Area Sumber {sw:g}x{sh:g}m ({sx:g}, {sy:g})"
                else:
                    src_txt = f"Sumber ({sx:g}, {sy:g})"
                px, py = to_px(sx, sy)
                r = 8 if self._drag_target == "SOURCE" else 7
                c.create_line(px - r, py - r, px + r, py + r, fill=p["err"], width=2.5)
                c.create_line(px - r, py + r, px + r, py - r, fill=p["err"], width=2.5)
                lbl_y = py + 15 if sy > ay * 0.85 else py - 14
                c.create_text(px, lbl_y, text=src_txt, fill=p["err"], font=self._fonts["bold"])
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
            color = p["accent"] if self.include_vars[uid].get() else p["muted"]
            r = 10 if self._drag_target == uid else 8
            c.create_oval(px - r, py - r, px + r, py + r, fill=color, outline=p["surface"], width=2)
            short_u = uid.replace("Unit 0", "U").replace("Unit ", "U")
            on_right = ux > ax * 0.72
            c.create_text(
                px - 12 if on_right else px + 12,
                py,
                text=f"{short_u} ({ux:g}, {uy:g})",
                anchor="e" if on_right else "w",
                fill=color,
                font=self._fonts["bold"],
            )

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
        self._set_busy(True, "Memindai tanggal & sesi beririsan di data/csv_data...")

        def worker() -> None:
            res = runner.list_csv_sessions()
            self.after(0, lambda: self._open_session_picker(res))

        threading.Thread(target=worker, daemon=True).start()

    def _open_session_picker(self, res: dict[str, Any]) -> None:
        self._set_busy(False, "SIAP")
        if not res.get("ok"):
            err = res.get("error") or "Gagal memindai sesi CSV."
            self.lbl_run_status.configure(text="Gagal memindai sesi CSV.", style="Err.TLabel")
            messagebox.showerror("Tidak Bisa Menggabungkan CSV", err)
            return

        sessions = res.get("sessions") or []
        if not sessions:
            messagebox.showwarning("Tidak Ada Sesi", "Tidak ditemukan sesi beririsan di keempat alat.")
            return

        dlg = tk.Toplevel(self)
        dlg.title("Pilih Sesi Pengambilan Data (4 Alat)")
        dlg.geometry("760x500")
        dlg.minsize(640, 420)
        dlg.configure(bg=self._bg)
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        wrap = ttk.Frame(dlg, padding=10)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(1, weight=1)
        wrap.rowconfigure(3, weight=1)

        skipped = res.get("skipped") or []
        info_txt = f"Ditemukan {len(sessions)} sesi beririsan di 4 alat (dari {res.get('total_csvs', 0)} file CSV)."
        if skipped:
            info_txt += f" Dilewati non-logger: {len(skipped)} file."
        ttk.Label(wrap, text=info_txt, style="Muted.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 6))

        # Section 1: Overlapping dates & sessions
        sec1 = ttk.LabelFrame(
            wrap, text="1. Tanggal & Rentang Timestamp Beririsan (terbaru di atas)", style="Section.TLabelframe", padding=6
        )
        sec1.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        sec1.columnconfigure(0, weight=1)
        sec1.rowconfigure(0, weight=1)

        tree_sess = ttk.Treeview(sec1, columns=("idx", "date", "range", "dur"), show="headings", height=5)
        for col, title, w in (
            ("idx", "Sesi", 55),
            ("date", "Tanggal Pengambilan", 155),
            ("range", "Irisan Timestamp (4 Alat)", 260),
            ("dur", "Durasi", 110),
        ):
            tree_sess.heading(col, text=title)
            tree_sess.column(col, width=w, anchor="center" if col in ("idx", "dur") else "w")
        sb1 = ttk.Scrollbar(sec1, orient="vertical", command=tree_sess.yview)
        tree_sess.configure(yscrollcommand=sb1.set)
        tree_sess.grid(row=0, column=0, sticky="nsew")
        sb1.grid(row=0, column=1, sticky="ns")

        for s in sessions:
            tree_sess.insert(
                "",
                "end",
                iid=str(s["index"]),
                values=(f"#{s['index']}", s["date"], s["time_range"], f"{s['duration_s']} detik"),
            )

        # Section 2: Per-file timestamp breakdown for selected session
        sec2 = ttk.LabelFrame(
            wrap, text="2. Detail File CSV & Timestamp Beririsan pada Sesi Terpilih", style="Section.TLabelframe", padding=6
        )
        sec2.grid(row=3, column=0, sticky="nsew", pady=(0, 8))
        sec2.columnconfigure(0, weight=1)
        sec2.rowconfigure(0, weight=1)

        tree_files = ttk.Treeview(sec2, columns=("unit", "file", "fspan", "ospan"), show="headings", height=6)
        for col, title, w in (
            ("unit", "Unit", 70),
            ("file", "Nama File CSV", 180),
            ("fspan", "Timestamp Asli File", 220),
            ("ospan", "Timestamp Beririsan", 220),
        ):
            tree_files.heading(col, text=title)
            tree_files.column(col, width=w, anchor="center" if col == "unit" else "w")
        sb2 = ttk.Scrollbar(sec2, orient="vertical", command=tree_files.yview)
        tree_files.configure(yscrollcommand=sb2.set)
        tree_files.grid(row=0, column=0, sticky="nsew")
        sb2.grid(row=0, column=1, sticky="ns")

        sessions_by_idx = {str(s["index"]): s for s in sessions}

        def populate_files(_event=None) -> None:
            sel = tree_sess.selection()
            if not sel:
                return
            sess = sessions_by_idx.get(sel[0])
            if not sess:
                return
            tree_files.delete(*tree_files.get_children())
            for f in sess["files"]:
                fspan = f"{f['start'][11:]} - {f['end'][11:]}" if f["start"][:10] == f["end"][:10] else f"{f['start']} - {f['end']}"
                ospan = (
                    f"{f['overlap_start'][11:]} - {f['overlap_end'][11:]}"
                    if f["overlap_start"][:10] == f["overlap_end"][:10]
                    else f"{f['overlap_start']} - {f['overlap_end']}"
                )
                tree_files.insert("", "end", values=(f["unit_id"], f["name"], fspan, ospan))

        tree_sess.bind("<<TreeviewSelect>>", populate_files)
        first_iid = str(sessions[0]["index"])
        tree_sess.selection_set(first_iid)
        tree_sess.focus(first_iid)
        populate_files()

        def run_export(chosen_index: int) -> None:
            dlg.destroy()
            label = "semua file CSV" if chosen_index == 0 else f"sesi #{chosen_index}"
            self._set_busy(True, f"Menggabungkan {label} ke Excel...")

            def worker() -> None:
                build_res = runner.build_excel_from_csv(overwrite=False, session_index=chosen_index)
                self.after(0, lambda: self._finish_build_excel(build_res))

            threading.Thread(target=worker, daemon=True).start()

        def on_export_selected() -> None:
            sel = tree_sess.selection()
            idx = int(sel[0]) if sel else sessions[0]["index"]
            run_export(idx)

        btns = ttk.Frame(wrap)
        btns.grid(row=4, column=0, sticky="ew")
        btns.columnconfigure(0, weight=1)
        ttk.Button(btns, text="Export Semua File", command=lambda: run_export(0)).grid(row=0, column=1, padx=(0, 6))
        ttk.Button(btns, text="Export Sesi Terpilih", style="Primary.TButton", command=on_export_selected).grid(
            row=0, column=2, padx=(0, 6)
        )
        ttk.Button(btns, text="Batal", command=dlg.destroy).grid(row=0, column=3)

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

    def _selected_statistic(self) -> str:
        chosen = self.var_stat_choice.get()
        for key, lbl, _ in STAT_CHOICES:
            if lbl == chosen:
                return key
        return "median"

    def _selected_window_minutes(self) -> int:
        chosen = self.var_win_choice.get()
        for mins, lbl in WINDOW_CHOICES:
            if lbl == chosen:
                return mins
        return 0

    def _update_stat_hint(self) -> None:
        chosen = self.var_stat_choice.get()
        for _, lbl, desc in STAT_CHOICES:
            if lbl == chosen:
                self.lbl_stat_hint.configure(text=desc)
                return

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

        stat = self._selected_statistic()
        win_m = self._selected_window_minutes()
        opts = {
            "grid_cells": grid_cells,
            "core_radius": core_radius,
            "decay_exponent": decay_exp,
            "exclude_units": [u for u, v in self.include_vars.items() if not v.get()],
            "statistic": stat,
            "window_minutes": win_m,
            "generate_previews": True,
        }
        win_txt = f"per {win_m} menit" if win_m > 0 else "keseluruhan data"
        self._set_busy(True, f"Menyimpan koordinat & membuat peta ({stat}, {win_txt})...")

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

        self.refresh_all(preferred_wb=self.var_workbook.get(), preferred_plot=out_name)

    def _on_plot_dir_changed(self) -> None:
        name = self.var_plot_dir.get().strip()
        if name:
            self._load_preview_images(name)

    def _on_plot_seg_changed(self) -> None:
        name = self.var_plot_dir.get().strip()
        if name:
            self._render_selected_segment(name)

    def _discover_plot_segments(self, plot_dir_name: str) -> list[tuple[str, str]]:
        """Find single ('') or windowed ('_01_HHMMSS_HHMMSS', ...) map suffixes in a plot dir."""
        folder = runner.PLOT_DIR / plot_dir_name
        if not folder.is_dir():
            return [("", "Keseluruhan")]
        svgs = sorted(p.stem for p in folder.glob("dust_map_2d*.svg"))
        segments: list[tuple[str, str]] = []
        for stem in svgs:
            suffix = stem[len("dust_map_2d"):]
            if not suffix:
                segments.append(("", "Keseluruhan"))
            else:
                parts = suffix.lstrip("_").split("_")
                if len(parts) == 3 and len(parts[1]) == 6 and len(parts[2]) == 6:
                    t1 = f"{parts[1][:2]}:{parts[1][2:4]}:{parts[1][4:]}"
                    t2 = f"{parts[2][:2]}:{parts[2][2:4]}:{parts[2][4:]}"
                    segments.append((suffix, f"Segmen {parts[0]} ({t1}-{t2})"))
                else:
                    segments.append((suffix, f"Segmen {suffix.lstrip('_')}"))
        return segments or [("", "Keseluruhan")]

    def _selected_segment_suffix(self) -> str:
        chosen = self.var_plot_seg.get()
        for suffix, label in self._plot_segments:
            if label == chosen:
                return suffix
        return self._plot_segments[0][0] if self._plot_segments else ""

    def _load_preview_images(self, plot_dir_name: str) -> None:
        self._plot_segments = self._discover_plot_segments(plot_dir_name)
        labels = [lbl for _, lbl in self._plot_segments]
        self.cmb_plot_seg.configure(values=labels)
        if labels:
            self.var_plot_seg.set(labels[0])
        self._render_selected_segment(plot_dir_name)

    def _active_preview_key(self) -> str:
        try:
            idx = self.notebook.index(self.notebook.select())
            return PLOT_TABS[idx][0]
        except Exception:
            return PLOT_TABS[0][0]

    def _sync_zoom_label(self) -> None:
        key = self._active_preview_key()
        idx = self._zoom_idx.get(key, 3)
        self.lbl_zoom_pct.configure(text=self._zoom_levels[idx][0])

    def _draw_preview_placeholder(self, key: str, text: str) -> None:
        canvas = self.tab_canvases[key]
        canvas.delete("all")
        canvas.configure(cursor="")
        cw = max(canvas.winfo_width(), 420)
        ch = max(canvas.winfo_height(), 320)
        canvas.create_text(
            cw // 2,
            ch // 2,
            text=text,
            fill=self._pal["muted"],
            font=self._fonts["base"],
            justify="center",
            tags="placeholder",
        )

    def _draw_preview_image(self, key: str) -> None:
        orig = self._orig_photos.get(key)
        canvas = self.tab_canvases[key]
        if orig is None:
            return
        idx = self._zoom_idx.get(key, 3)
        _, z_mul, z_div = self._zoom_levels[idx]
        img = orig
        if z_mul != 1:
            img = img.zoom(z_mul, z_mul)
        if z_div != 1:
            img = img.subsample(z_div, z_div)
        self._photo_refs[key] = img
        canvas.delete("all")
        canvas.configure(cursor="fleur")
        iw, ih = img.width(), img.height()
        cw = max(canvas.winfo_width(), iw)
        ch = max(canvas.winfo_height(), ih)
        cx = max(cw // 2, iw // 2 + 20)
        cy = max(ch // 2, ih // 2 + 20)
        canvas.create_image(cx, cy, image=img, anchor="center", tags="preview_img")
        canvas.configure(scrollregion=(0, 0, max(cw, iw + 40), max(ch, ih + 40)))
        canvas.xview_moveto(0.0)
        canvas.yview_moveto(0.0)
        self._sync_zoom_label()

    def _step_preview_zoom(self, delta: int) -> None:
        key = self._active_preview_key()
        if key not in self._orig_photos:
            return
        cur = self._zoom_idx.get(key, 3)
        nxt = max(0, min(len(self._zoom_levels) - 1, cur + delta))
        if nxt != cur:
            self._zoom_idx[key] = nxt
            self._draw_preview_image(key)

    def _reset_preview_zoom(self) -> None:
        key = self._active_preview_key()
        if key not in self._orig_photos:
            return
        self._zoom_idx[key] = self._fit_zoom_index(key)
        self._draw_preview_image(key)

    def _fit_zoom_index(self, key: str) -> int:
        orig = self._orig_photos.get(key)
        canvas = self.tab_canvases[key]
        if orig is None:
            return 3
        cw = max(canvas.winfo_width() - 24, 520)
        ch = max(canvas.winfo_height() - 24, 400)
        ow, oh = max(orig.width(), 1), max(orig.height(), 1)
        fit_ratio = min(cw / ow, ch / oh, 1.0)
        best = 0
        for i, (_, zm, zd) in enumerate(self._zoom_levels):
            if (zm / zd) <= fit_ratio + 0.05:
                best = i
        return best

    def _render_selected_segment(self, plot_dir_name: str) -> None:
        preview_dir = runner.PLOT_DIR / plot_dir_name / ".preview"
        suffix = self._selected_segment_suffix()
        self._photo_refs.clear()
        self._orig_photos.clear()
        for key, _title in PLOT_TABS:
            file_stem = key if key == "dust_readings_3d_lines" else f"{key}{suffix}"
            png_path = preview_dir / f"{file_stem}.png"
            if png_path.is_file():
                try:
                    self._orig_photos[key] = tk.PhotoImage(file=str(png_path))
                    self._zoom_idx[key] = self._fit_zoom_index(key)
                    self._draw_preview_image(key)
                    continue
                except tk.TclError:
                    pass
            self._draw_preview_placeholder(
                key,
                f"File {file_stem}.svg tersedia di data/plot/{plot_dir_name}.\n"
                "Klik Buka SVG atau jalankan MULAI untuk pratinjau.",
            )
        self._sync_zoom_label()

    def _on_open_svg(self) -> None:
        plot_dir = self.var_plot_dir.get().strip()
        if not plot_dir:
            return
        idx = self.notebook.index(self.notebook.select())
        key = PLOT_TABS[idx][0]
        suffix = "" if key == "dust_readings_3d_lines" else self._selected_segment_suffix()
        svg_path = runner.PLOT_DIR / plot_dir / f"{key}{suffix}.svg"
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
