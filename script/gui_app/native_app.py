"""Unified native desktop GUI (tkinter) for Orbit Dust Monitor Tool.

Swiss-Minimalist industrial instrument UI (UI/UX Pro Max design system) with
Light & Dark modes, rounded buttons with smooth hover fade, geometric symbols,
chevron list rows & collapsible chevron sections, smooth progress meters, and
window fade-in transitions. Zero external GUI dependencies.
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
from ui_widgets import (  # noqa: E402
    ChevronRow,
    ChevronSection,
    RoundedButton,
    SmoothProgressBar,
    fade_window,
)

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

# UI/UX Pro Max: Minimalism & Swiss Industrial Instrument Palette (WCAG AA/AAA >= 4.5:1)
THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F8FAFC",
        "header_bg": "#F1F5F9",
        "surface": "#FFFFFF",
        "border": "#CBD5E1",
        "border_subtle": "#E2E8F0",
        "ink": "#0F172A",
        "muted": "#475569",
        "primary": "#1E3A5F",
        "primary_hover": "#2563EB",
        "primary_fg": "#FFFFFF",
        "accent": "#059669",
        "accent_hover": "#047857",
        "accent_fg": "#FFFFFF",
        "btn_bg": "#FFFFFF",
        "btn_hover": "#F1F5F9",
        "tab_bg": "#E2E8F0",
        "trough": "#E2E8F0",
        "ring": "#2563EB",
        "ok": "#059669",
        "warn": "#B45309",
        "err": "#DC2626",
        "err_hover": "#B91C1C",
    },
    "dark": {
        "bg": "#0F172A",
        "header_bg": "#162032",
        "surface": "#1E293B",
        "border": "#334155",
        "border_subtle": "#263244",
        "ink": "#F8FAFC",
        "muted": "#94A3B8",
        "primary": "#2563EB",
        "primary_hover": "#3B82F6",
        "primary_fg": "#FFFFFF",
        "accent": "#10B981",
        "accent_hover": "#059669",
        "accent_fg": "#06281E",
        "btn_bg": "#1E293B",
        "btn_hover": "#334155",
        "tab_bg": "#162032",
        "trough": "#334155",
        "ring": "#60A5FA",
        "ok": "#34D399",
        "warn": "#FBBF24",
        "err": "#F87171",
        "err_hover": "#EF4444",
    },
}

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
    """Enable DPI awareness on Windows so text and controls stay crisp."""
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
    """Swiss-Minimalist Light/Dark native desktop utility for Orbit Dust Monitor."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Orbit Dust Monitor 1.0")
        self.minsize(900, 640)

        self._busy = False
        self._monitoring = False
        self._stop_event = threading.Event()
        self._photo_refs: dict[str, tk.PhotoImage] = {}
        self._orig_photos: dict[str, tk.PhotoImage] = {}
        self._theme_mode = _load_saved_theme()
        self._pal = THEMES[self._theme_mode]
        self._bg = self._pal["bg"]

        self._boards: list[tuple[str, str]] = []
        self._room_presets: list[tuple[str, str, str, float]] = []
        self._sd_drives: list[dict[str, Any]] = []
        self._sd_files: list[dict[str, Any]] = []
        self._workbooks: list[dict[str, Any]] = []
        self._plot_dirs: list[dict[str, Any]] = []
        self._plot_segments: list[tuple[str, str]] = []
        self._last_log_text = "Belum ada aktivitas pada sesi ini."

        # Theme-tracked custom widget registries
        self._rounded_buttons: list[tuple[RoundedButton, str]] = []  # (widget, bg_key)
        self._chevron_rows: list[tuple[ChevronRow, str]] = []
        self._chevron_sections: list[tuple[ChevronSection, str]] = []
        self._smooth_bars: list[tuple[SmoothProgressBar, str]] = []
        self._card_frames: list[tk.Frame] = []
        self._tab_frames: list[tk.Frame] = []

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
        self._zoom_idx: dict[str, int] = {key: 3 for key, _ in PLOT_TABS}

        self._drag_target: str | None = None
        self._denah_transform: tuple[float, float, float, float, float] = (10.0, 10.0, 10.0, 20.0, 20.0)
        self._suspend_denah_trace = False
        self._denah_win: tk.Toplevel | None = None
        self.denah_canvas: tk.Canvas | None = None
        self._lbl_denah_coords: ttk.Label | None = None
        self._active_place_target: str | None = None
        self._palette_buttons: dict[str, RoundedButton] = {}

        self._setup_fonts()
        self._build_layout()
        self._apply_theme(self._theme_mode)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if not self._show_splash_if_banner():
            self._maximize_window()
        self.after(60, self.refresh_all)

    # ------------------------------------------------------------------ Helpers & Theme

    def _setup_fonts(self) -> None:
        family = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
        self._fonts = {
            "title": (family, 12, "bold"),
            "section": (family, 9, "bold"),
            "base": (family, 9),
            "bold": (family, 9, "bold"),
            "small": (family, 8),
            "mono": ("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9),
            "readout": (family, 18, "bold"),
        }

    def _make_btn(
        self,
        parent: tk.Misc,
        text: str,
        command,
        *,
        symbol: str = "",
        variant: str = "secondary",
        bg_key: str = "surface",
        width: int | None = None,
        height: int = 32,
    ) -> RoundedButton:
        btn = RoundedButton(
            parent,
            text=text,
            command=command,
            symbol=symbol,
            variant=variant,
            font=self._fonts["bold"] if variant in ("primary", "accent") else self._fonts["base"],
            width=width,
            height=height,
            palette=self._pal,
        )
        self._rounded_buttons.append((btn, bg_key))
        return btn

    def _make_chevron_row(
        self,
        parent: tk.Misc,
        title: str,
        subtitle: str,
        command,
        *,
        symbol: str = "▪",
        bg_key: str = "surface",
    ) -> ChevronRow:
        row = ChevronRow(
            parent,
            title=title,
            subtitle=subtitle,
            symbol=symbol,
            command=command,
            font_title=self._fonts["bold"],
            font_sub=self._fonts["small"],
            palette=self._pal,
        )
        self._chevron_rows.append((row, bg_key))
        return row

    def _make_card(self, parent: tk.Misc, title: str, symbol: str = "▪") -> tuple[tk.Frame, ttk.Frame]:
        p = self._pal
        outer = tk.Frame(
            parent,
            bg=p["surface"],
            highlightbackground=p["border"],
            highlightthickness=1,
        )
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)
        self._card_frames.append(outer)

        hdr = tk.Frame(outer, bg=p["header_bg"])
        hdr.grid(row=0, column=0, sticky="ew")
        lbl_sym = tk.Label(hdr, text=symbol, bg=p["header_bg"], fg=p["accent"], font=self._fonts["bold"])
        lbl_sym.pack(side="left", padx=(10, 4), pady=5)
        lbl_t = tk.Label(hdr, text=title, bg=p["header_bg"], fg=p["ink"], font=self._fonts["section"])
        lbl_t.pack(side="left", pady=5)
        outer._hdr = hdr  # type: ignore[attr-defined]
        outer._lbl_sym = lbl_sym  # type: ignore[attr-defined]
        outer._lbl_t = lbl_t  # type: ignore[attr-defined]

        body = ttk.Frame(outer, style="Card.TFrame", padding=(10, 8))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        return outer, body

    def _apply_theme(self, mode: str) -> None:
        self._theme_mode = mode if mode in THEMES else "light"
        p = THEMES[self._theme_mode]
        self._pal = p
        self._bg = p["bg"]

        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure(".", background=p["bg"], foreground=p["ink"], font=self._fonts["base"])
        style.configure("TFrame", background=p["bg"])
        style.configure("Card.TFrame", background=p["surface"])
        style.configure("TLabel", background=p["surface"], foreground=p["ink"])
        style.configure("Page.TLabel", background=p["bg"], foreground=p["ink"])
        style.configure("Muted.TLabel", background=p["surface"], foreground=p["muted"], font=self._fonts["small"])
        style.configure("PageMuted.TLabel", background=p["bg"], foreground=p["muted"], font=self._fonts["small"])
        style.configure("Ok.TLabel", background=p["surface"], foreground=p["ok"], font=self._fonts["small"])
        style.configure("Warn.TLabel", background=p["surface"], foreground=p["warn"], font=self._fonts["small"])
        style.configure("Err.TLabel", background=p["surface"], foreground=p["err"], font=self._fonts["small"])
        style.configure("PageOk.TLabel", background=p["bg"], foreground=p["ok"], font=self._fonts["small"])
        style.configure("PageWarn.TLabel", background=p["bg"], foreground=p["warn"], font=self._fonts["small"])
        style.configure("PageErr.TLabel", background=p["bg"], foreground=p["err"], font=self._fonts["small"])
        style.configure("TCheckbutton", background=p["surface"], foreground=p["ink"])
        style.map("TCheckbutton", background=[("active", p["surface"])])
        style.configure("Page.TCheckbutton", background=p["bg"], foreground=p["ink"])
        style.map("Page.TCheckbutton", background=[("active", p["bg"])])
        style.configure(
            "TCombobox",
            fieldbackground=p["surface"],
            background=p["btn_bg"],
            foreground=p["ink"],
            arrowcolor=p["ink"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            padding=4,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", p["surface"]), ("disabled", p["header_bg"])],
            foreground=[("readonly", p["ink"]), ("disabled", p["muted"])],
        )
        style.configure(
            "TEntry",
            fieldbackground=p["surface"],
            foreground=p["ink"],
            insertcolor=p["ink"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            padding=4,
        )
        style.configure(
            "Treeview",
            background=p["surface"],
            fieldbackground=p["surface"],
            foreground=p["ink"],
            bordercolor=p["border"],
            rowheight=24,
        )
        style.configure(
            "Treeview.Heading",
            background=p["header_bg"],
            foreground=p["ink"],
            bordercolor=p["border"],
            font=self._fonts["bold"],
        )
        style.map("Treeview", background=[("selected", p["primary"])], foreground=[("selected", p["primary_fg"])])
        style.configure("TNotebook", background=p["bg"], bordercolor=p["border"], tabmargins=(0, 0, 0, 0))
        style.configure(
            "TNotebook.Tab",
            background=p["tab_bg"],
            foreground=p["muted"],
            padding=(14, 7),
            font=self._fonts["bold"],
            bordercolor=p["border"],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", p["surface"])],
            foreground=[("selected", p["ink"])],
        )
        style.configure("Vertical.TScrollbar", background=p["header_bg"], troughcolor=p["bg"], arrowcolor=p["ink"])

        self.configure(bg=p["bg"])
        self.option_add("*TCombobox*Listbox.background", p["surface"])
        self.option_add("*TCombobox*Listbox.foreground", p["ink"])
        self.option_add("*TCombobox*Listbox.selectBackground", p["primary"])
        self.option_add("*TCombobox*Listbox.selectForeground", p["primary_fg"])

        # Top header bar
        self.hdr_frame.configure(bg=p["header_bg"], highlightbackground=p["border"])
        for extra in self._card_hdr_extras:
            if extra.winfo_exists():
                extra.configure(bg=p["header_bg"])
        self.lbl_app_mark.configure(bg=p["header_bg"], fg=p["accent"])
        self.lbl_app_title.configure(bg=p["header_bg"], fg=p["ink"])
        self.lbl_top_summary.configure(bg=p["header_bg"], fg=p["muted"])

        # Cards
        for card in self._card_frames:
            if not card.winfo_exists():
                continue
            card.configure(bg=p["surface"], highlightbackground=p["border"])
            card._hdr.configure(bg=p["header_bg"])  # type: ignore[attr-defined]
            card._lbl_sym.configure(bg=p["header_bg"], fg=p["accent"])  # type: ignore[attr-defined]
            card._lbl_t.configure(bg=p["header_bg"], fg=p["ink"])  # type: ignore[attr-defined]

        # Custom rounded buttons, chevron rows, chevron sections, smooth bars
        self._rounded_buttons = [(b, k) for b, k in self._rounded_buttons if b.winfo_exists()]
        for btn, bg_key in self._rounded_buttons:
            btn.apply_palette(p, parent_bg=p[bg_key])

        self._chevron_rows = [(r, k) for r, k in self._chevron_rows if r.winfo_exists()]
        for row, bg_key in self._chevron_rows:
            row.apply_palette(p, parent_bg=p[bg_key])

        self._chevron_sections = [(s, k) for s, k in self._chevron_sections if s.winfo_exists()]
        for sec, bg_key in self._chevron_sections:
            sec.apply_palette(p, parent_bg=p[bg_key])

        self._smooth_bars = [(bar, k) for bar, k in self._smooth_bars if bar.winfo_exists()]
        for bar, bg_key in self._smooth_bars:
            bar.apply_palette(p, parent_bg=p[bg_key])

        self.lbl_mon_val.configure(bg=p["surface"], fg=p["ink"])
        for frame in self._tab_frames:
            if frame.winfo_exists():
                frame.configure(bg=p["surface"])
        for canvas in self.tab_canvases.values():
            if canvas.winfo_exists():
                canvas.configure(bg=p["surface"])
                canvas.itemconfigure("placeholder", fill=p["muted"])

        if self._denah_win is not None and self._denah_win.winfo_exists():
            self._denah_win.configure(bg=p["bg"])
        if self.denah_canvas is not None and self.denah_canvas.winfo_exists():
            self.denah_canvas.configure(bg=p["surface"], highlightbackground=p["border"])

        if self._theme_mode == "dark":
            self.btn_theme.set_text("Mode Terang", symbol="☀")
        else:
            self.btn_theme.set_text("Mode Gelap", symbol="◐")
        self.draw_denah()

    def _on_toggle_theme(self) -> None:
        next_mode = "light" if self._theme_mode == "dark" else "dark"
        self._apply_theme(next_mode)
        _save_theme_pref(next_mode)

    def _show_splash_if_banner(self, duration_ms: int = 5000) -> bool:
        """Display script/banner.png or script/banner.txt for 5s with smooth fade-in/out."""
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
        splash.protocol("WM_DELETE_WINDOW", lambda: None)

        frame = tk.Frame(
            splash,
            bg=p["header_bg"],
            highlightbackground=p["primary"],
            highlightthickness=2,
            padx=24,
            pady=18,
        )
        frame.pack(fill="both", expand=True)

        if banner_img is not None:
            splash._banner_ref = banner_img  # type: ignore[attr-defined]
            tk.Label(frame, image=banner_img, bg=p["header_bg"]).pack(pady=(0, 12))
        else:
            tk.Label(
                frame,
                text=banner_txt,
                bg=p["header_bg"],
                fg=p["ink"],
                font=self._fonts["mono"],
                justify="left",
            ).pack(pady=(0, 12))

        bar = SmoothProgressBar(frame, maximum=100, height=8, palette=p)
        bar.apply_palette(p, parent_bg=p["header_bg"])
        bar.pack(fill="x", pady=(0, 8))
        bar.start_indeterminate()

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
        splash.geometry(f"{ww}x{wh}+{max(0, (sw - ww) // 2)}+{max(0, (sh - wh) // 2)}")
        fade_window(splash, 0.0, 1.0, duration_ms=260, steps=12)

        closed = {"done": False}

        def finish() -> None:
            if closed["done"]:
                return
            closed["done"] = True

            def _reveal() -> None:
                try:
                    bar.stop_indeterminate()
                    splash.destroy()
                except tk.TclError:
                    pass
                if self.winfo_exists():
                    self.deiconify()
                    self._maximize_window()

            fade_window(splash, 1.0, 0.0, duration_ms=220, steps=10, on_done=_reveal)

        splash.after(duration_ms, finish)
        return True

    def _maximize_window(self) -> None:
        try:
            if os.name == "nt" or platform.system() == "Darwin":
                self.state("zoomed")
            else:
                self.attributes("-zoomed", True)
        except tk.TclError:
            self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")

    # ------------------------------------------------------------------ Layout

    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        root = ttk.Frame(self, padding=(14, 10, 14, 12))
        root.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        # Header strip
        p = self._pal
        self.hdr_frame = tk.Frame(root, bg=p["header_bg"], highlightbackground=p["border"], highlightthickness=1)
        self.hdr_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        hdr_left = tk.Frame(self.hdr_frame, bg=p["header_bg"])
        hdr_left.pack(side="left", fill="x", expand=True, padx=12, pady=8)
        title_row = tk.Frame(hdr_left, bg=p["header_bg"])
        title_row.pack(anchor="w")
        self.lbl_app_mark = tk.Label(title_row, text="◉", bg=p["header_bg"], fg=p["accent"], font=self._fonts["title"])
        self.lbl_app_mark.pack(side="left", padx=(0, 6))
        self.lbl_app_title = tk.Label(
            title_row, text="Orbit Dust Monitor Tool", bg=p["header_bg"], fg=p["ink"], font=self._fonts["title"]
        )
        self.lbl_app_title.pack(side="left")
        self.lbl_top_summary = tk.Label(
            hdr_left, text="Memeriksa status perangkat & folder data...", bg=p["header_bg"], fg=p["muted"], font=self._fonts["small"]
        )
        self.lbl_top_summary.pack(anchor="w", pady=(2, 0))
        # Track inner frames so theme switch updates them
        self._card_hdr_extras = (hdr_left, title_row)

        # 3-tab Notebook
        self.main_tabs = ttk.Notebook(root)
        self.main_tabs.grid(row=1, column=0, sticky="nsew", pady=(0, 10))

        tab_arduino = ttk.Frame(self.main_tabs, padding=(10, 10))
        tab_sd = ttk.Frame(self.main_tabs, padding=(10, 10))
        tab_plot = ttk.Frame(self.main_tabs, padding=(10, 10))
        self.main_tabs.add(tab_arduino, text="  1. Arduino  ")
        self.main_tabs.add(tab_sd, text="  2. Impor SD  ")
        self.main_tabs.add(tab_plot, text="  3. Peta & Grafik  ")

        self._build_arduino_tab(tab_arduino)
        self._build_sd_tab(tab_sd)
        self._build_plot_tab(tab_plot)

        # Bottom Status + Action Bar
        self._build_status_section(root)
        self._build_action_bar(root)

    # ------------------------------------------------------------------ Tab 1: Arduino

    def _build_arduino_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=0, minsize=470)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        left_col = ttk.Frame(parent)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left_col.columnconfigure(0, weight=1)

        # Card 1: Device & Connection
        dev_card, dev = self._make_card(left_col, "Perangkat & Koneksi", symbol="◈")
        dev_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        dev.columnconfigure(1, weight=1)

        ttk.Label(dev, text="Unit").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=3)
        self.var_ard_unit = tk.StringVar(value="Unit 01")
        self.cmb_ard_unit = ttk.Combobox(dev, textvariable=self.var_ard_unit, values=UNIT_IDS, state="readonly")
        self.cmb_ard_unit.grid(row=0, column=1, columnspan=2, sticky="ew", pady=3)

        ttk.Label(dev, text="Papan").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=3)
        self.var_ard_board = tk.StringVar()
        self.cmb_ard_board = ttk.Combobox(dev, textvariable=self.var_ard_board, state="readonly")
        self.cmb_ard_board.grid(row=1, column=1, columnspan=2, sticky="ew", pady=3)

        ttk.Label(dev, text="Port").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=3)
        self.var_ard_port = tk.StringVar()
        self.cmb_ard_port = ttk.Combobox(dev, textvariable=self.var_ard_port)
        self.cmb_ard_port.grid(row=2, column=1, sticky="ew", padx=(0, 6), pady=3)
        self.btn_refresh_ports = self._make_btn(dev, "Segarkan", self._on_refresh_ports, symbol="↻", width=104, height=30)
        self.btn_refresh_ports.grid(row=2, column=2, sticky="e", pady=3)

        self.row_ard_setup = self._make_chevron_row(
            dev,
            "Persiapan Arduino CLI",
            "Memeriksa status arduino-cli, AVR, RTClib, & SD...",
            self._on_arduino_setup,
            symbol="⚙",
        )
        self.row_ard_setup.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 0))

        # Card 2: Calibration & Baseline
        cal_card, cal = self._make_card(left_col, "Kalibrasi & Baseline Sensor", symbol="◎")
        cal_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        cal.columnconfigure(0, weight=1)

        ttk.Label(cal, text="Kondisi ruangan kalibrasi", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.var_ard_room = tk.StringVar()
        self.cmb_ard_room = ttk.Combobox(cal, textvariable=self.var_ard_room, state="readonly")
        self.cmb_ard_room.grid(row=1, column=0, sticky="ew", pady=(2, 8))

        self.tree_cal = ttk.Treeview(cal, columns=("unit", "src", "adc", "voc", "date"), show="headings", height=4)
        for col, title, w in (
            ("unit", "Unit", 66),
            ("src", "Sumber", 84),
            ("adc", "ADC", 50),
            ("voc", "Voc (V)", 72),
            ("date", "Tanggal", 92),
        ):
            self.tree_cal.heading(col, text=title)
            self.tree_cal.column(col, width=w, anchor="w" if col in ("unit", "src") else "center")
        self.tree_cal.grid(row=2, column=0, sticky="ew", pady=(0, 8))

        # Collapsible Chevron Section for Arduino Advanced Settings
        self.sec_ard_adv = ChevronSection(
            cal,
            "Pengaturan Lanjutan",
            subtitle="Warmup, sensitivitas, interval",
            font_title=self._fonts["bold"],
            font_sub=self._fonts["small"],
            palette=self._pal,
        )
        self.sec_ard_adv.grid(row=3, column=0, sticky="ew")
        self._chevron_sections.append((self.sec_ard_adv, "surface"))

        adv_body = self.sec_ard_adv.body
        adv_body.columnconfigure((0, 1, 2), weight=1)
        self.var_ard_warmup = tk.StringVar(value="180")
        self.var_ard_sens = tk.StringVar(value="170.0")
        self.var_ard_interval = tk.StringVar(value="1000")
        for col, (lbl, var) in enumerate(
            (
                ("Warmup (dtk)", self.var_ard_warmup),
                ("Sensitivitas", self.var_ard_sens),
                ("Interval (ms)", self.var_ard_interval),
            )
        ):
            cell = ttk.Frame(adv_body, style="Card.TFrame")
            cell.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col < 2 else 0), pady=(2, 6))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        adv_btns = ttk.Frame(adv_body, style="Card.TFrame")
        adv_btns.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.btn_ard_save_cfg = self._make_btn(adv_btns, "Simpan", self._on_save_ard_settings, symbol="✓", width=110, height=30)
        self.btn_ard_save_cfg.pack(side="left", padx=(0, 6))
        self.btn_ard_del_cal = self._make_btn(
            adv_btns, "Hapus Kalibrasi", self._on_delete_cal, symbol="✕", variant="danger", width=148, height=30
        )
        self.btn_ard_del_cal.pack(side="left")

        # Arduino primary action buttons
        act = ttk.Frame(left_col)
        act.grid(row=2, column=0, sticky="ew", pady=(2, 0))
        act.columnconfigure((0, 1, 2), weight=1)
        self.btn_ard_cal = self._make_btn(act, "Kalibrasi", self._on_calibrate_unit, symbol="◎", bg_key="bg", height=36)
        self.btn_ard_cal.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.btn_ard_upload = self._make_btn(
            act, "Upload Program", self._on_upload_unit, symbol="▶", variant="primary", bg_key="bg", height=36
        )
        self.btn_ard_upload.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.btn_ard_monitor = self._make_btn(
            act, "Monitor", self._on_toggle_monitor, symbol="●", variant="accent", bg_key="bg", height=36
        )
        self.btn_ard_monitor.grid(row=0, column=2, sticky="ew")

        # Right column: Live Monitor card
        mon_card, mon = self._make_card(parent, "Monitor Langsung (Serial)", symbol="●")
        mon_card.grid(row=0, column=1, sticky="nsew")
        mon.columnconfigure(0, weight=1)
        mon.rowconfigure(3, weight=1)

        self.lbl_mon_val = tk.Label(
            mon, text="- ug/m3", bg=self._pal["surface"], fg=self._pal["ink"], font=self._fonts["readout"], anchor="w"
        )
        self.lbl_mon_val.grid(row=0, column=0, sticky="w")
        self.lbl_mon_meta = ttk.Label(mon, text="Klik Monitor untuk membaca data serial secara langsung.", style="Muted.TLabel")
        self.lbl_mon_meta.grid(row=1, column=0, sticky="w", pady=(2, 6))

        self.mon_meter = SmoothProgressBar(mon, maximum=500, height=12, palette=self._pal)
        self.mon_meter.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self._smooth_bars.append((self.mon_meter, "surface"))

        self.tree_mon = ttk.Treeview(mon, columns=("sec", "ts", "unit", "val"), show="headings", height=12)
        for col, title, w in (
            ("sec", "Detik", 70),
            ("ts", "Timestamp", 175),
            ("unit", "Unit", 85),
            ("val", "Debu (ug/m3)", 115),
        ):
            self.tree_mon.heading(col, text=title)
            self.tree_mon.column(col, width=w, anchor="center" if col != "ts" else "w")
        self.tree_mon.grid(row=3, column=0, sticky="nsew")

    # ------------------------------------------------------------------ Tab 2: SD Card

    def _build_sd_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        src_card, src = self._make_card(parent, "Sumber Kartu SD", symbol="▤")
        src_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        src.columnconfigure(0, weight=1)

        ttk.Label(src, text="Drive removable terdeteksi atau pilih folder manual:", style="Muted.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        self.var_sd_source = tk.StringVar()
        self.cmb_sd_drive = ttk.Combobox(src, textvariable=self.var_sd_source)
        self.cmb_sd_drive.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        self.cmb_sd_drive.bind("<<ComboboxSelected>>", lambda _e: self._on_scan_sd())

        self.btn_sd_refresh = self._make_btn(src, "Segarkan", self._on_refresh_sd, symbol="↻", width=108, height=30)
        self.btn_sd_refresh.grid(row=1, column=1, padx=(0, 6))
        self.btn_sd_browse = self._make_btn(src, "Pilih Folder", self._on_browse_sd, symbol="⊞", width=122, height=30)
        self.btn_sd_browse.grid(row=1, column=2)

        self.lbl_sd_info = ttk.Label(src, text="Colok kartu SD lalu klik Segarkan atau Pilih Folder.", style="Muted.TLabel")
        self.lbl_sd_info.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        lst_card, lst = self._make_card(parent, "File CSV Logger Ditemukan", symbol="≡")
        lst_card.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        lst.columnconfigure(0, weight=1)
        lst.rowconfigure(0, weight=1)

        self.tree_sd = ttk.Treeview(lst, columns=("name", "unit", "size"), show="headings", height=10)
        self.tree_sd.heading("name", text="Nama File")
        self.tree_sd.heading("unit", text="Unit")
        self.tree_sd.heading("size", text="Ukuran")
        self.tree_sd.column("name", width=260, anchor="w")
        self.tree_sd.column("unit", width=100, anchor="center")
        self.tree_sd.column("size", width=90, anchor="e")
        sb = ttk.Scrollbar(lst, orient="vertical", command=self.tree_sd.yview)
        self.tree_sd.configure(yscrollcommand=sb.set)
        self.tree_sd.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")

        act = ttk.Frame(parent)
        act.grid(row=2, column=0, sticky="ew")
        act.columnconfigure(0, weight=1)
        ttk.Label(act, text="File di kartu SD tidak akan dihapus (otomatis melewati file identik).", style="PageMuted.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.btn_sd_copy = self._make_btn(
            act, "Salin ke data/csv_data", self._on_copy_sd, symbol="↓", variant="primary", bg_key="bg", width=210, height=36
        )
        self.btn_sd_copy.grid(row=0, column=1, sticky="e")

    # ------------------------------------------------------------------ Tab 3: Plot

    def _build_plot_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=0, minsize=475)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        left_col = ttk.Frame(parent)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left_col.columnconfigure(0, weight=1)

        # Card 1: Workbook & CSV Session Picker (Chevron Row)
        data_card, data_box = self._make_card(left_col, "Sumber Data", symbol="≡")
        data_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        data_box.columnconfigure(0, weight=1)

        ttk.Label(data_box, text="Workbook Excel (data/excel)", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.var_workbook = tk.StringVar()
        self.cmb_workbook = ttk.Combobox(data_box, textvariable=self.var_workbook, state="readonly")
        self.cmb_workbook.grid(row=1, column=0, sticky="ew", pady=(2, 6))
        self.cmb_workbook.bind("<<ComboboxSelected>>", lambda _e: self.load_geometry())

        self.row_build_excel = self._make_chevron_row(
            data_box,
            "Pilih Sesi & Buat Excel dari CSV",
            "Memeriksa folder data/csv_data...",
            self._on_build_excel,
            symbol="＋",
        )
        self.row_build_excel.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        venv_row = ttk.Frame(data_box, style="Card.TFrame")
        venv_row.grid(row=3, column=0, sticky="ew")
        venv_row.columnconfigure(0, weight=1)
        self.lbl_venv = ttk.Label(venv_row, text="Pustaka plot: memeriksa...", style="Muted.TLabel")
        self.lbl_venv.grid(row=0, column=0, sticky="w")
        self.btn_setup_venv = self._make_btn(venv_row, "Siapkan Pustaka", self._on_setup_venv, symbol="⚙", width=148, height=28)
        self.btn_setup_venv.grid(row=0, column=1, sticky="e")
        self.btn_setup_venv.grid_remove()

        # Card 2: Area & Sensor Coordinates + Floating Grid Chevron Row
        geo_card, geo_box = self._make_card(left_col, "Posisi Area & Sensor (meter)", symbol="⊞")
        geo_card.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        geo_box.columnconfigure(0, weight=1)

        area_grid = ttk.Frame(geo_box, style="Card.TFrame")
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
            cell = ttk.Frame(area_grid, style="Card.TFrame")
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 8 if c == 0 else 0), pady=(0, 3))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            var = tk.StringVar()
            var.trace_add("write", lambda *_a: self.draw_denah())
            self.geo_vars[key] = var
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        self.var_source_mode = tk.StringVar(value="Titik")
        self.var_snap_grid = tk.BooleanVar(value=True)
        for opt_key in ("Dust_Source_W_m", "Dust_Source_H_m"):
            v = tk.StringVar(value="0")
            v.trace_add("write", lambda *_a: self.draw_denah())
            self.geo_vars[opt_key] = v

        tbl = ttk.Frame(geo_box, style="Card.TFrame")
        tbl.grid(row=1, column=0, sticky="ew", pady=(3, 6))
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

        self.row_open_grid = self._make_chevron_row(
            geo_box,
            "Atur Posisi di Grid Interaktif",
            "Seret U1-U4 & Sumber (Titik / Area) pada kanvas besar",
            self._open_denah_window,
            symbol="⊞",
        )
        self.row_open_grid.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        self.sec_plot_adv = ChevronSection(
            geo_box,
            "Opsi Lanjutan Model",
            subtitle="Grid cells, core radius, decay k",
            font_title=self._fonts["bold"],
            font_sub=self._fonts["small"],
            palette=self._pal,
        )
        self.sec_plot_adv.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        self._chevron_sections.append((self.sec_plot_adv, "surface"))

        adv_in = self.sec_plot_adv.body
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
            cell = ttk.Frame(adv_in, style="Card.TFrame")
            cell.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col < 2 else 0))
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=lbl, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Entry(cell, textvariable=var).grid(row=1, column=0, sticky="ew")

        srow = ttk.Frame(geo_box, style="Card.TFrame")
        srow.grid(row=4, column=0, sticky="ew")
        srow.columnconfigure(0, weight=1)
        self.lbl_step2_info = ttk.Label(srow, text="Koordinat siap diatur.", style="Muted.TLabel")
        self.lbl_step2_info.grid(row=0, column=0, sticky="w")
        self.btn_save_geo = self._make_btn(srow, "Simpan Excel", self._on_save_geometry, symbol="✓", width=130, height=28)
        self.btn_save_geo.grid(row=0, column=1, sticky="e")

        # Card 3: Plot Statistic & Time-Window Options
        opt_card, opt_box = self._make_card(left_col, "Opsi Plot (Statistik & Interval)", symbol="◔")
        opt_card.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        opt_box.columnconfigure((0, 1), weight=1)

        ttk.Label(opt_box, text="Metode statistik", style="Muted.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Label(opt_box, text="Interval pembuatan peta", style="Muted.TLabel").grid(row=0, column=1, sticky="w")

        self.var_stat_choice = tk.StringVar(value=STAT_CHOICES[0][1])
        self.cmb_stat = ttk.Combobox(
            opt_box, textvariable=self.var_stat_choice, values=[lbl for _, lbl, _ in STAT_CHOICES], state="readonly"
        )
        self.cmb_stat.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(2, 4))
        self.cmb_stat.bind("<<ComboboxSelected>>", lambda _e: self._update_stat_hint())

        self.var_win_choice = tk.StringVar(value=WINDOW_CHOICES[0][1])
        self.cmb_win = ttk.Combobox(
            opt_box, textvariable=self.var_win_choice, values=[lbl for _, lbl in WINDOW_CHOICES], state="readonly"
        )
        self.cmb_win.grid(row=1, column=1, sticky="ew", pady=(2, 4))

        self.lbl_stat_hint = ttk.Label(opt_box, text=STAT_CHOICES[0][2], style="Muted.TLabel", wraplength=430)
        self.lbl_stat_hint.grid(row=2, column=0, columnspan=2, sticky="w")

        self.btn_run_plot = self._make_btn(
            left_col,
            "MULAI: Buat Peta & Grafik",
            self._on_run_main,
            symbol="▶",
            variant="primary",
            bg_key="bg",
            height=38,
        )
        self.btn_run_plot.grid(row=3, column=0, sticky="ew")

        # Right column inside Tab 3: Plot Visualization Viewer
        viewer_col = ttk.Frame(parent)
        viewer_col.grid(row=0, column=1, sticky="nsew")
        self._build_viewer(viewer_col)

    # ------------------------------------------------------------------ Status, Action Bar & Viewer

    def _build_status_section(self, parent: ttk.Frame) -> None:
        card, box = self._make_card(parent, "Status", symbol="▪")
        card.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        prow = ttk.Frame(box, style="Card.TFrame")
        prow.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        prow.columnconfigure(0, weight=1)
        self.progress = SmoothProgressBar(prow, maximum=100, height=10, palette=self._pal)
        self.progress.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._smooth_bars.append((self.progress, "surface"))

        self.btn_cancel = self._make_btn(prow, "Batal", self._on_cancel_task, symbol="■", variant="danger", width=88, height=28)
        self.btn_cancel.set_state("disabled")
        self.btn_cancel.grid(row=0, column=1, sticky="e")

        self.lbl_run_status = ttk.Label(box, text="SIAP", style="Muted.TLabel")
        self.lbl_run_status.grid(row=1, column=0, sticky="w")

    def _build_action_bar(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent)
        bar.grid(row=3, column=0, sticky="ew")
        bar.columnconfigure(3, weight=1)

        self._make_btn(
            bar, "Folder Data", lambda: open_in_os(runner.DATA_DIR), symbol="▤", bg_key="bg", width=124, height=32
        ).grid(row=0, column=0, padx=(0, 6))
        self._make_btn(
            bar, "Log & Ringkasan", self._open_log_dialog, symbol="≡", bg_key="bg", width=148, height=32
        ).grid(row=0, column=1, padx=(0, 6))
        self.btn_theme = self._make_btn(
            bar, "Mode Gelap", self._on_toggle_theme, symbol="◐", bg_key="bg", width=126, height=32
        )
        self.btn_theme.grid(row=0, column=2, padx=(0, 6))
        self._make_btn(bar, "TUTUP", self._on_close, symbol="✕", bg_key="bg", width=96, height=32).grid(row=0, column=4)

    def _build_viewer(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        card, box = self._make_card(parent, "Hasil Visualisasi", symbol="◈")
        card.grid(row=0, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(1, weight=1)

        hdr = ttk.Frame(box, style="Card.TFrame")
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        hdr.columnconfigure(0, weight=1)

        self.var_plot_dir = tk.StringVar()
        self.cmb_plot_dir = ttk.Combobox(hdr, textvariable=self.var_plot_dir, state="readonly")
        self.cmb_plot_dir.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.cmb_plot_dir.bind("<<ComboboxSelected>>", lambda _e: self._on_plot_dir_changed())

        self.var_plot_seg = tk.StringVar()
        self.cmb_plot_seg = ttk.Combobox(hdr, textvariable=self.var_plot_seg, state="readonly", width=22)
        self.cmb_plot_seg.grid(row=0, column=1, padx=(0, 6))
        self.cmb_plot_seg.bind("<<ComboboxSelected>>", lambda _e: self._on_plot_seg_changed())

        self._make_btn(hdr, "－", lambda: self._step_preview_zoom(-1), width=32, height=28).grid(row=0, column=2, padx=(0, 2))
        self.lbl_zoom_pct = ttk.Label(hdr, text="100%", width=5, anchor="center", style="Muted.TLabel")
        self.lbl_zoom_pct.grid(row=0, column=3, padx=(0, 2))
        self._make_btn(hdr, "＋", lambda: self._step_preview_zoom(1), width=32, height=28).grid(row=0, column=4, padx=(0, 4))
        self._make_btn(hdr, "Reset", self._reset_preview_zoom, width=64, height=28).grid(row=0, column=5, padx=(0, 6))

        self._make_btn(hdr, "Buka SVG", self._on_open_svg, symbol="↗", width=102, height=28).grid(row=0, column=6, padx=(0, 4))
        self._make_btn(
            hdr,
            "Folder",
            lambda: open_in_os(
                runner.PLOT_DIR / self.var_plot_dir.get() if self.var_plot_dir.get() else runner.PLOT_DIR
            ),
            symbol="▤",
            width=88,
            height=28,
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

            self.notebook.add(frame, text=f"  {title}  ")
            self.tab_canvases[key] = canvas
            self._draw_preview_placeholder(
                key,
                "Belum ada pratinjau.\nJalankan MULAI pada tab 3. Peta & Grafik untuk melihat hasil.",
            )

    # ------------------------------------------------------------------ Floating Grid & Dialogs

    def _ensure_positions_populated(self) -> None:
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
        self._ensure_positions_populated()
        if self._denah_win is not None and self._denah_win.winfo_exists():
            self._denah_win.lift()
            self._denah_win.focus_force()
            self.draw_denah()
            return

        win = tk.Toplevel(self)
        win.title("Atur Posisi Sensor & Sumber Debu (Grid Interaktif)")
        win.geometry("820x660")
        win.minsize(640, 480)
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

        wrap = ttk.Frame(win, padding=12)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(2, weight=1)

        top1 = ttk.Frame(wrap)
        top1.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top1, text="Area X (m):", style="Page.TLabel").pack(side="left")
        ent_ax = ttk.Entry(top1, textvariable=self.geo_vars["Area_X_m"], width=6)
        ent_ax.pack(side="left", padx=(4, 10))
        ttk.Label(top1, text="Area Y (m):", style="Page.TLabel").pack(side="left")
        ent_ay = ttk.Entry(top1, textvariable=self.geo_vars["Area_Y_m"], width=6)
        ent_ay.pack(side="left", padx=(4, 12))
        for ent in (ent_ax, ent_ay):
            ent.bind("<FocusOut>", lambda _e: self._clamp_all_inside_area())
            ent.bind("<Return>", lambda _e: self._clamp_all_inside_area())
        ttk.Checkbutton(top1, text="Snap grid", variable=self.var_snap_grid, style="Page.TCheckbutton").pack(
            side="left", padx=(0, 8)
        )
        self._make_btn(top1, "Tata Default", self._on_default_positions, symbol="⊞", bg_key="bg", width=124, height=28).pack(
            side="left", padx=(0, 6)
        )
        self._make_btn(
            top1, "Masukkan ke Area", self._clamp_all_inside_area, symbol="◎", bg_key="bg", width=152, height=28
        ).pack(side="left")

        top2 = ttk.Frame(wrap)
        top2.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(top2, text="Bentuk Sumber:", style="Page.TLabel").pack(side="left")
        cmb_src_mode = ttk.Combobox(
            top2, textvariable=self.var_source_mode, values=("Titik", "Area"), state="readonly", width=10
        )
        cmb_src_mode.pack(side="left", padx=(4, 12))

        src_size_frame = ttk.Frame(top2)
        ttk.Label(src_size_frame, text="Lebar (m):", style="Page.TLabel").pack(side="left")
        ttk.Entry(src_size_frame, textvariable=self.geo_vars["Dust_Source_W_m"], width=6).pack(side="left", padx=(4, 10))
        ttk.Label(src_size_frame, text="Panjang (m):", style="Page.TLabel").pack(side="left")
        ttk.Entry(src_size_frame, textvariable=self.geo_vars["Dust_Source_H_m"], width=6).pack(side="left", padx=(4, 0))
        ttk.Label(src_size_frame, text="(seret sudut kotak untuk ubah ukuran)", style="PageMuted.TLabel").pack(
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

        body = ttk.Frame(wrap)
        body.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        pal_card, pal_box = self._make_card(body, "Pilih & Tempatkan", symbol="◈")
        pal_card.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        ttk.Label(
            pal_box,
            text="Klik item lalu klik di grid\nuntuk menempatkan langsung,\natau seret titik di grid.",
            style="Muted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        self._palette_buttons.clear()
        for key, label, sym in (
            ("SOURCE", "Sumber Debu", "✕"),
            ("Unit 01", "Unit 01", "●"),
            ("Unit 02", "Unit 02", "●"),
            ("Unit 03", "Unit 03", "●"),
            ("Unit 04", "Unit 04", "●"),
        ):
            btn = self._make_btn(
                pal_box, label, lambda k=key: self._select_palette_target(k), symbol=sym, width=170, height=32
            )
            btn.pack(fill="x", pady=3)
            self._palette_buttons[key] = btn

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

        bot = ttk.Frame(wrap)
        bot.grid(row=3, column=0, sticky="ew")
        bot.columnconfigure(0, weight=1)
        self._lbl_denah_coords = ttk.Label(
            bot,
            text="Seret titik U1-U4 / Sumber di grid, atau pilih dari panel kiri lalu klik lokasi di grid.",
            style="PageMuted.TLabel",
            wraplength=460,
        )
        self._lbl_denah_coords.grid(row=0, column=0, sticky="w")
        self._make_btn(bot, "Simpan ke Excel", self._on_save_geometry, symbol="✓", bg_key="bg", width=145, height=32).grid(
            row=0, column=1, padx=(8, 6)
        )
        self._make_btn(bot, "Selesai", _close_win, variant="primary", bg_key="bg", width=96, height=32).grid(
            row=0, column=2
        )

        self._clamp_all_inside_area()
        fade_window(win, 0.0, 1.0, duration_ms=180, steps=9)
        win.after(20, self.draw_denah)

    def _open_log_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Log & Ringkasan Aktivitas")
        dlg.geometry("580x360")
        dlg.configure(bg=self._bg)
        dlg.transient(self)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frame = ttk.Frame(dlg, padding=12)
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
        txt.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        self._make_btn(frame, "Tutup", dlg.destroy, bg_key="bg", width=96, height=30).grid(row=1, column=0, sticky="e")
        fade_window(dlg, 0.0, 1.0, duration_ms=180, steps=9)

    # ------------------------------------------------------------------ Busy & Lifecycle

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
            self.btn_ard_cal,
            self.btn_ard_upload,
            self.btn_refresh_ports,
            self.btn_ard_save_cfg,
            self.btn_ard_del_cal,
            self.btn_sd_refresh,
            self.btn_sd_browse,
            self.btn_sd_copy,
            self.btn_setup_venv,
            self.btn_save_geo,
            self.btn_run_plot,
        ):
            btn.set_state(state)
        if not self._monitoring:
            self.btn_ard_monitor.set_state(state)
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

        self.btn_cancel.set_state("normal" if (busy and cancellable) else "disabled")

        if busy:
            if determinate:
                self.progress.stop_indeterminate(0.0)
            else:
                self.progress.start_indeterminate()
        else:
            self.progress.stop_indeterminate(100.0 if progress_done else 0.0)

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
            self.row_build_excel.set_content(subtitle=f"{len(wb_names)} workbook tersedia | {csv_n} file CSV di data/csv_data")
        else:
            chosen = ""
            self.var_workbook.set("")
            self.row_build_excel.set_content(subtitle=f"Belum ada workbook. Tersedia {csv_n} CSV, klik untuk gabungkan.")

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
        cli_txt = "Arduino CLI: siap" if ard["cli_ready"] else "Arduino CLI: perlu persiapan"
        self.lbl_top_summary.configure(
            text=f"{cli_txt}   |   CSV: {csv_n}   |   Excel: {len(self._workbooks)}   |   Plot: {len(self._plot_dirs)}"
        )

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
            self.row_ard_setup.set_content(subtitle="Status: Siap (arduino-cli, AVR, RTClib, SD terpasang)")
        else:
            self.row_ard_setup.set_content(subtitle="Status: Belum siap - klik di sini untuk memasang otomatis")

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
        try:
            return int(self.var_ard_unit.get().strip().split()[-1])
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
        if self._busy:
            return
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
                    self.progress.set_value(pct),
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
            res = runner.run_arduino_upload(unit=unit, port=port, fqbn=self._selected_fqbn(), on_log=on_log)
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
            "Klik Monitor untuk memastikan data masuk.",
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
        self.btn_ard_monitor.set_text("Hentikan", symbol="■")
        self.btn_ard_monitor.set_variant("danger")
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
                self.mon_meter.set_value(min(500.0, max(0.0, val)))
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
                port=port, fqbn=self._selected_fqbn(), stop_event=self._stop_event, on_row=on_row, on_note=on_note
            )
            self.after(0, lambda: self._finish_monitor(res))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_monitor(self, res: dict[str, Any]) -> None:
        self._monitoring = False
        self.btn_ard_monitor.set_text("Monitor", symbol="●")
        self.btn_ard_monitor.set_variant("accent")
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
            self.tree_sd.insert("", "end", values=(item["name"], item["unit"], f"{item['size'] / 1024.0:.1f} KB"))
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

    # ------------------------------------------------------------------ Tab 3 Actions (Plot & Grid)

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
        self.lbl_step2_info.configure(text="Posisi default diterapkan.", style="Ok.TLabel")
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
            btn.set_text(base)
            btn.set_variant("primary" if active else "secondary")

    def _clamp_all_inside_area(self) -> None:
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
            msg = f"Unit di luar area ({ax:g}x{ay:g} m) dipindahkan otomatis ke dalam area."
            self.lbl_step2_info.configure(text=msg, style="Muted.TLabel")
            if self._lbl_denah_coords is not None and self._lbl_denah_coords.winfo_exists():
                self._lbl_denah_coords.configure(text=msg)
        self.draw_denah()

    def _px_to_world(self, px: float, py: float) -> tuple[float, float]:
        ax, ay, scale, ox, oy = self._denah_transform
        wx = max(0.0, min(ax, (px - ox) / max(scale, 1e-6)))
        wy = max(0.0, min(ay, ay - (py - oy) / max(scale, 1e-6)))
        if self.var_snap_grid.get():
            step = 0.1 if min(ax, ay) <= 3.0 else 0.5
        else:
            step = 0.05 if min(ax, ay) <= 3.0 else 0.1
        return round(round(wx / step) * step, 2), round(round(wy / step) * step, 2)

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
                ux, uy = float(vx.get()), float(vy.get())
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
                self.denah_canvas.configure(cursor="sizing" if target == "SOURCE_RESIZE" else "fleur")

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
        cw, ch = c.winfo_width(), c.winfo_height()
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
            c.create_text(px, y1 + 10, text=f"{gx:g}", fill=p["muted"], font=self._fonts["small"])
            gx += step
        gy = step
        while gy < ay - 1e-6:
            _, py = to_px(0, gy)
            c.create_line(x0, py, x1, py, fill=p["border"], dash=(2, 3))
            c.create_text(x0 - 6, py, text=f"{gy:g}", anchor="e", fill=p["muted"], font=self._fonts["small"])
            gy += step

        c.create_text(x0, y1 + 10, text="0", fill=p["muted"], font=self._fonts["small"])
        c.create_text(x1, y1 + 10, text=f"{ax:g}m", fill=p["muted"], font=self._fonts["small"])
        c.create_text(x0 - 6, y0, text=f"{ay:g}m", anchor="e", fill=p["muted"], font=self._fonts["small"])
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
                        rx0, ry0, rx1, ry1, outline=p["err"], width=2, dash=(4, 3), fill=p["err"], stipple="gray25"
                    )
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
                ux, uy = float(vx.get()), float(vy.get())
            except ValueError:
                continue
            if not (math.isfinite(ux) and math.isfinite(uy)):
                continue
            px, py = to_px(ux, uy)
            color = p["primary"] if self.include_vars[uid].get() else p["muted"]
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
        if self._busy:
            return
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
        dlg.geometry("780x520")
        dlg.minsize(640, 420)
        dlg.configure(bg=self._bg)
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        wrap = ttk.Frame(dlg, padding=12)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(1, weight=1)
        wrap.rowconfigure(2, weight=1)

        skipped = res.get("skipped") or []
        info_txt = f"Ditemukan {len(sessions)} sesi beririsan di 4 alat (dari {res.get('total_csvs', 0)} file CSV)."
        if skipped:
            info_txt += f" Dilewati non-logger: {len(skipped)} file."
        ttk.Label(wrap, text=info_txt, style="PageMuted.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))

        sec1_card, sec1 = self._make_card(wrap, "1. Tanggal & Rentang Timestamp Beririsan (terbaru di atas)", symbol="≡")
        sec1_card.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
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

        sec2_card, sec2 = self._make_card(wrap, "2. Detail File CSV & Timestamp Beririsan pada Sesi Terpilih", symbol="▤")
        sec2_card.grid(row=2, column=0, sticky="nsew", pady=(0, 10))
        sec2.columnconfigure(0, weight=1)
        sec2.rowconfigure(0, weight=1)

        tree_files = ttk.Treeview(sec2, columns=("unit", "file", "fspan", "ospan"), show="headings", height=5)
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
            run_export(int(sel[0]) if sel else sessions[0]["index"])

        btns = ttk.Frame(wrap)
        btns.grid(row=3, column=0, sticky="ew")
        btns.columnconfigure(0, weight=1)
        self._make_btn(btns, "Export Semua File", lambda: run_export(0), bg_key="bg", width=150, height=32).grid(
            row=0, column=1, padx=(0, 6)
        )
        self._make_btn(
            btns, "Export Sesi Terpilih", on_export_selected, symbol="▶", variant="primary", bg_key="bg", width=175, height=32
        ).grid(row=0, column=2, padx=(0, 6))
        self._make_btn(btns, "Batal", dlg.destroy, bg_key="bg", width=88, height=32).grid(row=0, column=3)
        fade_window(dlg, 0.0, 1.0, duration_ms=180, steps=9)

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

    # ------------------------------------------------------------------ Preview Zoom & Pan

    def _on_plot_dir_changed(self) -> None:
        name = self.var_plot_dir.get().strip()
        if name:
            self._load_preview_images(name)

    def _on_plot_seg_changed(self) -> None:
        name = self.var_plot_dir.get().strip()
        if name:
            self._render_selected_segment(name)

    def _discover_plot_segments(self, plot_dir_name: str) -> list[tuple[str, str]]:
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
        self.lbl_zoom_pct.configure(text=self._zoom_levels[self._zoom_idx.get(key, 3)][0])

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
        _, z_mul, z_div = self._zoom_levels[self._zoom_idx.get(key, 3)]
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
