"""Flet (Flutter native desktop) GUI for Orbit Dust Monitor Tool.

Swiss-Minimalist Industrial Instrument UI (UI/UX Pro Max) supporting Light & Dark
modes, smooth fade transitions, rounded buttons, Material icons, chevron list rows
and expansion tiles, 5-second non-skippable splash banner, floating drag-on-grid
with point/area dust source, overlapping CSV session picker, median/mean/max +
per-1/5/10-minute maps, and 60fps InteractiveViewer zoom/pan preview.
"""

from __future__ import annotations

import asyncio
import html
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
from typing import Any

import flet as ft

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import runner  # noqa: E402

UNIT_IDS = ("Unit 01", "Unit 02", "Unit 03", "Unit 04")
PLOT_TABS = (
    ("dust_map_2d", "Peta Sebaran 2D"),
    ("dust_map_3d", "Peta Sebaran 3D"),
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

HELP_TOPICS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "ard_device": (
        "Bantuan: Perangkat & Koneksi",
        [
            ("Unit (Unit 01 - Unit 04)", "Nomor identitas alat sensor debu yang sedang dihubungkan ke komputer."),
            ("Papan", "Jenis board Arduino yang digunakan pada alat (misalnya Arduino Uno atau Arduino Nano)."),
            ("Port Terdeteksi & Segarkan", "Daftar port USB/COM Arduino yang ditemukan otomatis. Klik Segarkan setelah mencolok kabel USB."),
            ("Port COM / USB", "Alamat port aktif untuk komunikasi dengan Arduino (contoh: COM3 di Windows atau /dev/ttyACM0 di Linux). Bisa diketik manual jika perlu."),
            ("Persiapan Arduino CLI", "Memasang otomatis program kompilasi arduino-cli, paket board AVR, serta library RTClib dan SD (cukup dijalankan sekali)."),
        ],
    ),
    "ard_cal": (
        "Bantuan: Kalibrasi & Baseline Sensor",
        [
            ("Kondisi Ruangan Kalibrasi", "Perkiraan kebersihan udara tempat kalibrasi agar perhitungan titik nol sensor (Voc) lebih akurat."),
            ("Tabel Kalibrasi", "Menampilkan sumber kalibrasi (Pengguna/Bawaan), nilai ADC, Voc (V), Tgl Kalibrasi (tanggal baseline diukur), dan Status Upload dari komputer ini."),
            ("Pengaturan Lanjutan", "Mengatur lama pemanasan (warmup), sensitivitas sensor (ug/m3 per Volt), interval pencatatan (ms), atau menghapus kalibrasi pengguna."),
            ("Kalibrasi / Upload Program / Monitor", "Kalibrasi mengukur baseline sensor; Upload Program mengisi firmware + kalibrasi ke unit; Monitor membaca data serial secara langsung."),
        ],
    ),
    "ard_monitor": (
        "Bantuan: Monitor Langsung (Serial)",
        [
            ("Angka Debu & Meter", "Pembacaan konsentrasi debu terbaru (ug/m3) langsung dari sensor melalui kabel USB."),
            ("Tombol Bersihkan", "Mengosongkan tampilan tabel dan grafik sementara (tidak menghapus file di kartu SD)."),
            ("Tabel Serial", "Menampilkan 40 data terakhir berisi detik, timestamp, nama unit, dan kadar debu."),
        ],
    ),
    "ard_chart": (
        "Bantuan: Grafik Langsung (Debu vs Waktu)",
        [
            ("Garis Grafik Real-time", "Memplot otomatis 60 pembacaan serial terakhir terhadap waktu secara langsung."),
            ("Skala Sumbu Y Otomatis", "Batas awal 100 ug/m3 dan otomatis menyesuaikan naik/turun mengikuti data serial. Garis merah 450 (jenuh) menandakan batas atas sensor."),
        ],
    ),
    "sd_source": (
        "Bantuan: Sumber Kartu SD",
        [
            ("Drive Removable Terdeteksi", "Daftar kartu SD atau pembaca kartu yang otomatis terdeteksi komputer."),
            ("Segarkan", "Memindai ulang drive removable setelah kartu SD baru dicolok."),
            ("Pilih Folder", "Memilih folder berisi file CSV secara manual bila kartu SD tidak muncul otomatis."),
        ],
    ),
    "sd_files": (
        "Bantuan: File CSV Logger Ditemukan",
        [
            ("Daftar File CSV", "Menampilkan file rekaman logger yang valid (U1*.CSV s.d. U4*.CSV) beserta unit dan ukurannya."),
            ("Salin ke data/csv_data", "Menyalin file ke komputer dengan aman tanpa menghapus isi kartu SD. File yang identik otomatis dilewati."),
        ],
    ),
    "plot_source": (
        "Bantuan: Sumber Data",
        [
            ("Workbook Excel (data/excel)", "Memilih file Excel gabungan 4 unit yang akan dipakai untuk membuat peta dan grafik."),
            ("Pilih Sesi & Buat Excel dari CSV", "Memindai file CSV, menampilkan sesi yang beririsan waktu di 4 alat, lalu mengekspornya ke Excel (dilengkapi peringatan bila file sudah ada)."),
            ("Pustaka Plot", "Status kesiapan pustaka pengolah Excel dan peta (openpyxl, matplotlib, numpy)."),
        ],
    ),
    "plot_geo": (
        "Bantuan: Posisi Area & Sensor (meter)",
        [
            ("Area X & Area Y", "Lebar dan panjang area pengujian dalam satuan meter."),
            ("Sumber X & Sumber Y", "Koordinat pusat sumber debu di dalam area."),
            ("Unit 01 - Unit 04 & Pakai", "Koordinat posisi tiap sensor. Hapus centang Pakai jika ada sensor yang tidak ingin dimasukkan ke perhitungan peta."),
            ("Atur Posisi di Grid Interaktif", "Membuka jendela grid besar untuk menyeret posisi U1-U4 serta mengatur sumber debu berbentuk Titik atau Area."),
            ("Opsi Lanjutan & Simpan Excel", "Mengatur Grid Cells, Core Radius, Decay k, dan menyimpan perubahan koordinat ke file Excel."),
        ],
    ),
    "plot_opts": (
        "Bantuan: Opsi Plot (Statistik & Interval)",
        [
            ("Metode Statistik", "Median (tahan lonjakan sesaat, disarankan), Mean (rata-rata paparan total/K3), atau Max (nilai puncak terburuk)."),
            ("Interval Peta", "Keseluruhan data (1 set peta) atau Per 1 / 5 / 10 menit (beberapa segmen waktu dengan skala warna legend seragam)."),
        ],
    ),
    "plot_preview": (
        "Bantuan: Hasil Visualisasi",
        [
            ("Folder Plot & Segmen (< / >)", "Memilih folder hasil plot dan berpindah antar segmen waktu (muncul otomatis jika ada lebih dari 1 segmen pada Peta 2D/3D)."),
            ("Peta Sebaran 2D / 3D & Grafik Waktu 3D", "Berpindah jenis tampilan hasil analisis."),
            ("Toolbar Zoom Mengambang", "Tombol Zoom Out, Reset Zoom, dan Zoom In di sudut kanan-bawah gambar. Anda juga bisa scroll mouse dan klik-seret untuk menggeser."),
            ("Buka SVG & Folder", "Membuka file gambar vektor resolusi tinggi atau folder penyimpanannya."),
        ],
    ),
}

# UI/UX Pro Max Swiss-Minimalist Industrial Palette (WCAG AA/AAA >= 4.5:1)
PALETTES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F8FAFC",
        "surface": "#FFFFFF",
        "header": "#F1F5F9",
        "border": "#CBD5E1",
        "ink": "#0F172A",
        "muted": "#475569",
        "primary": "#1E3A5F",
        "secondary": "#2563EB",
        "accent": "#059669",
        "warn": "#B45309",
        "err": "#DC2626",
        "grid": "#E2E8F0",
    },
    "dark": {
        "bg": "#0F172A",
        "surface": "#1E293B",
        "header": "#162032",
        "border": "#334155",
        "ink": "#F8FAFC",
        "muted": "#94A3B8",
        "primary": "#2563EB",
        "secondary": "#3B82F6",
        "accent": "#10B981",
        "warn": "#FBBF24",
        "err": "#F87171",
        "grid": "#334155",
    },
}

THEME_PREF_FILE = runner.DATA_DIR / ".ui_theme"
BTN_SHAPE = ft.RoundedRectangleBorder(radius=8)


def _load_saved_theme() -> str:
    try:
        val = THEME_PREF_FILE.read_text(encoding="utf-8").strip().lower()
        if val in PALETTES:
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


def _safe_float(raw: str | None, fallback: float) -> float:
    try:
        val = float((raw or "").strip())
        return val if math.isfinite(val) else fallback
    except ValueError:
        return fallback


def _build_live_chart_svg(rows: list[tuple[int, str, str, float]], pal: dict[str, str]) -> bytes:
    """Render a crisp real-time SVG line chart (Dust density ug/m3 vs Time) from serial monitor rows."""
    w, h = 860.0, 260.0
    ml, mr, mt, mb = 52.0, 20.0, 18.0, 32.0
    pw, ph = w - ml - mr, h - mt - mb
    bg, grid_c, ink, muted = pal["surface"], pal["grid"], pal["ink"], pal["muted"]
    line_c, err_c = pal["secondary"], pal["err"]

    pts = [r for r in reversed(rows[:60]) if isinstance(r[3], (int, float)) and math.isfinite(r[3])]
    max_val = max((r[3] for r in pts), default=0.0)
    y_max = max(100.0, math.ceil((max_val * 1.15) / 50.0) * 50.0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}">',
        f'<rect width="{w:.0f}" height="{h:.0f}" fill="{bg}" rx="6"/>',
    ]

    # Horizontal grid + Y labels
    for i in range(5):
        frac = i / 4.0
        yv = y_max * (1.0 - frac)
        yp = mt + frac * ph
        parts.append(f'<line x1="{ml:.1f}" y1="{yp:.1f}" x2="{w - mr:.1f}" y2="{yp:.1f}" stroke="{grid_c}" stroke-width="1"/>')
        parts.append(
            f'<text x="{ml - 8:.1f}" y="{yp + 3.5:.1f}" text-anchor="end" font-family="sans-serif" font-size="10" fill="{muted}">{yv:.0f}</text>'
        )

    # Saturation reference line at 450 ug/m3 if visible
    if y_max >= 450.0:
        y_sat = mt + (1.0 - 450.0 / y_max) * ph
        parts.append(
            f'<line x1="{ml:.1f}" y1="{y_sat:.1f}" x2="{w - mr:.1f}" y2="{y_sat:.1f}" '
            f'stroke="{err_c}" stroke-width="1" stroke-dasharray="4,3" opacity="0.75"/>'
        )
        parts.append(
            f'<text x="{w - mr - 2:.1f}" y="{y_sat - 4:.1f}" text-anchor="end" font-family="sans-serif" font-size="9" fill="{err_c}">450 (jenuh)</text>'
        )

    # Axes
    parts.append(f'<line x1="{ml:.1f}" y1="{mt:.1f}" x2="{ml:.1f}" y2="{mt + ph:.1f}" stroke="{muted}" stroke-width="1"/>')
    parts.append(f'<line x1="{ml:.1f}" y1="{mt + ph:.1f}" x2="{w - mr:.1f}" y2="{mt + ph:.1f}" stroke="{muted}" stroke-width="1"/>')

    if not pts:
        parts.append(
            f'<text x="{ml + pw / 2:.1f}" y="{mt + ph / 2:.1f}" text-anchor="middle" '
            f'font-family="sans-serif" font-size="12" fill="{muted}">Menunggu data serial untuk grafik garis...</text>'
        )
    else:
        n = len(pts)
        coords: list[tuple[float, float]] = []
        for idx, (_, _, _, val) in enumerate(pts):
            xp = ml + (pw * idx / max(1, n - 1)) if n > 1 else (ml + pw / 2.0)
            yp = mt + (1.0 - max(0.0, min(y_max, val)) / y_max) * ph
            coords.append((xp, yp))

        if n > 1:
            poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
            area = f"{coords[0][0]:.1f},{mt + ph:.1f} {poly} {coords[-1][0]:.1f},{mt + ph:.1f}"
            parts.append(f'<polygon points="{area}" fill="{line_c}" opacity="0.16"/>')
            parts.append(f'<polyline points="{poly}" fill="none" stroke="{line_c}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>')

        # Latest point dot
        lx, ly = coords[-1]
        parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="{line_c}" stroke="{bg}" stroke-width="1.5"/>')

        # X-axis timestamps (first, middle, last)
        def _short_t(row: tuple[int, str, str, float]) -> str:
            ts = str(row[1] or "")
            raw_lbl = ts[11:19] if len(ts) >= 19 else (ts[-8:] if ts else f"{row[0]}s")
            return html.escape(raw_lbl)

        tick_indices = sorted({0, n // 2, n - 1})
        for ti in tick_indices:
            tx, _ = coords[ti]
            anchor = "start" if ti == 0 else ("end" if ti == n - 1 else "middle")
            parts.append(
                f'<text x="{tx:.1f}" y="{h - 10:.1f}" text-anchor="{anchor}" font-family="sans-serif" font-size="10" fill="{muted}">{_short_t(pts[ti])}</text>'
            )

    parts.append(
        f'<text x="{ml + 4:.1f}" y="{mt + 10:.1f}" font-family="sans-serif" font-size="9" fill="{ink}" opacity="0.75">ug/m3 (60 sampel terakhir)</text>'
    )
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


def open_in_os(target: Path) -> None:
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
    except OSError:
        pass


class OrbitFletApp:
    """Controller for the unified 3-tab Flet desktop application."""

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.theme_mode = _load_saved_theme()
        self.busy = False
        self.monitoring = False
        self.stop_event = threading.Event()
        self.active_nav = 0
        self.active_plot_tab = "dust_map_2d"
        self.last_log = "Belum ada aktivitas pada sesi ini."

        self.boards: list[tuple[str, str]] = []
        self.room_presets: list[tuple[str, str, str, float]] = []
        self.sd_drives: list[dict[str, Any]] = []
        self.sd_files: list[dict[str, Any]] = []
        self.workbooks: list[dict[str, Any]] = []
        self.plot_dirs: list[dict[str, Any]] = []
        self.plot_segments: list[tuple[str, str]] = [("", "Keseluruhan")]
        self.mon_rows: list[tuple[int, str, str, float]] = []

        # Plot geometry state
        self.source_mode = "Titik"
        self.snap_grid = True

        self.file_picker = ft.FilePicker()
        self.page.services.append(self.file_picker)

        self._configure_page_theme()
        self._build_controls()

    @property
    def pal(self) -> dict[str, str]:
        return PALETTES[self.theme_mode]

    def _configure_page_theme(self) -> None:
        p_light = PALETTES["light"]
        p_dark = PALETTES["dark"]
        self.page.title = "Orbit Dust Monitor 1.0"
        self.page.padding = 0
        self.page.theme = ft.Theme(
            color_scheme=ft.ColorScheme(
                primary=p_light["primary"],
                secondary=p_light["accent"],
                surface=p_light["surface"],
                error=p_light["err"],
            ),
            use_material3=True,
        )
        self.page.dark_theme = ft.Theme(
            color_scheme=ft.ColorScheme(
                primary=p_dark["primary"],
                secondary=p_dark["accent"],
                surface=p_dark["surface"],
                error=p_dark["err"],
            ),
            use_material3=True,
        )
        self.page.theme_mode = ft.ThemeMode.DARK if self.theme_mode == "dark" else ft.ThemeMode.LIGHT
        self.page.bgcolor = self.pal["bg"]

    def _open_help_dialog(self, help_key: str) -> None:
        topic = HELP_TOPICS.get(help_key)
        if not topic:
            return
        title, items = topic
        p = self.pal
        rows: list[ft.Control] = []
        for term, desc in items:
            rows.append(
                ft.Container(
                    bgcolor=p["header"],
                    border=ft.Border.all(1, p["border"]),
                    border_radius=ft.BorderRadius.all(8),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    content=ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text(term, size=12, weight=ft.FontWeight.W_600, color=p["ink"]),
                            ft.Text(desc, size=11, color=p["muted"]),
                        ],
                    ),
                )
            )
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Icon(ft.Icons.HELP_OUTLINE, color=p["accent"], size=20),
                            ft.Text(title, size=15, weight=ft.FontWeight.BOLD, color=p["ink"]),
                        ],
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=18,
                        tooltip="Tutup",
                        on_click=lambda _e: self.page.pop_dialog(),
                    ),
                ],
            ),
            content=ft.Container(
                width=520,
                content=ft.Column(
                    tight=True,
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                    controls=rows,
                ),
            ),
            actions=[
                self._btn_primary("Tutup", ft.Icons.CLOSE, lambda _e: self.page.pop_dialog()),
            ],
        )
        self.page.show_dialog(dlg)

    def _card(
        self,
        title: str,
        icon: ft.IconData,
        body: ft.Control,
        *,
        expand: bool = False,
        help_key: str | None = None,
    ) -> ft.Container:
        p = self.pal
        header_controls: list[ft.Control] = [
            ft.Row(
                spacing=6,
                controls=[
                    ft.Icon(icon, size=16, color=p["accent"]),
                    ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=p["ink"]),
                ],
            )
        ]
        if help_key and help_key in HELP_TOPICS:
            header_controls.append(
                ft.Container(
                    width=24,
                    height=24,
                    bgcolor=p["header"],
                    border=ft.Border.all(1, p["border"]),
                    border_radius=ft.BorderRadius.all(12),
                    alignment=ft.Alignment(0, 0),
                    ink=True,
                    tooltip=f"Bantuan: {title}",
                    on_click=lambda _e, hk=help_key: self._open_help_dialog(hk),
                    content=ft.Icon(ft.Icons.QUESTION_MARK, size=13, color=p["muted"]),
                )
            )
        return ft.Container(
            expand=expand,
            bgcolor=p["surface"],
            border=ft.Border.all(1, p["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.all(12),
            content=ft.Column(
                expand=expand,
                spacing=8,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=header_controls,
                    ),
                    ft.Divider(height=1, color=p["border"]),
                    body,
                ],
            ),
        )

    def _chevron_tile(self, title: str, subtitle: str, icon: ft.IconData, on_click) -> ft.Container:
        p = self.pal
        return ft.Container(
            bgcolor=p["header"],
            border=ft.Border.all(1, p["border"]),
            border_radius=ft.BorderRadius.all(8),
            ink=True,
            on_click=on_click,
            content=ft.ListTile(
                dense=True,
                leading=ft.Icon(icon, color=p["accent"], size=18),
                title=ft.Text(title, size=12, weight=ft.FontWeight.W_600, color=p["ink"]),
                subtitle=ft.Text(subtitle, size=11, color=p["muted"]),
                trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=p["muted"], size=18),
            ),
        )

    def _btn_primary(self, label: str, icon: ft.IconData, on_click, *, expand: bool = False) -> ft.FilledButton:
        return ft.FilledButton(
            content=label,
            icon=icon,
            expand=expand,
            style=ft.ButtonStyle(shape=BTN_SHAPE, padding=ft.Padding.symmetric(horizontal=14, vertical=10)),
            on_click=on_click,
        )

    def _btn_secondary(self, label: str, icon: ft.IconData | None, on_click, *, expand: bool = False) -> ft.OutlinedButton:
        return ft.OutlinedButton(
            content=label,
            icon=icon,
            expand=expand,
            style=ft.ButtonStyle(shape=BTN_SHAPE, padding=ft.Padding.symmetric(horizontal=12, vertical=10)),
            on_click=on_click,
        )

    def _notify(self, message: str, *, error: bool = False) -> None:
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Text(message, color="#FFFFFF"),
                bgcolor=self.pal["err"] if error else self.pal["primary"],
                duration=3000,
            )
        )

    # ------------------------------------------------------------------ Build Controls

    def _build_controls(self) -> None:
        # Shared status bar
        self.status_bar = ft.ProgressBar(value=0, height=6, border_radius=ft.BorderRadius.all(4))
        self.lbl_status = ft.Text("SIAP", size=12, color=self.pal["muted"])
        self.btn_cancel = ft.OutlinedButton(
            content="Batal",
            icon=ft.Icons.STOP_CIRCLE_OUTLINED,
            disabled=True,
            style=ft.ButtonStyle(shape=BTN_SHAPE),
            on_click=self._on_cancel,
        )
        self.lbl_top_summary = ft.Text("Memeriksa status perangkat & folder data...", size=11, color=self.pal["muted"])

        # ---- Tab 1: Arduino controls
        self.dd_ard_unit = ft.Dropdown(
            label="Unit",
            value="Unit 01",
            dense=True,
            expand=True,
            options=[ft.dropdown.Option(u) for u in UNIT_IDS],
        )
        self.dd_ard_board = ft.Dropdown(label="Papan", dense=True, expand=True, options=[])
        self.tf_ard_port = ft.TextField(label="Port COM / USB", dense=True, expand=True)
        self.dd_ard_port = ft.Dropdown(
            label="Port Terdeteksi",
            dense=True,
            expand=True,
            options=[],
            on_select=lambda e: self._set_port_from_dd(e.control.value),
        )
        self.dd_ard_room = ft.Dropdown(label="Kondisi Ruangan Kalibrasi", dense=True, expand=True, options=[])
        self.lbl_ard_cli_sub = ft.Text("Memeriksa status arduino-cli...", size=11, color=self.pal["muted"])
        self.tf_ard_warmup = ft.TextField(label="Warmup (dtk)", value="180", dense=True, expand=True)
        self.tf_ard_sens = ft.TextField(label="Sensitivitas", value="170.0", dense=True, expand=True)
        self.tf_ard_interval = ft.TextField(label="Interval (ms)", value="1000", dense=True, expand=True)

        self.tbl_cal = ft.DataTable(
            column_spacing=10,
            horizontal_margin=10,
            heading_row_height=32,
            data_row_min_height=30,
            data_row_max_height=32,
            columns=[
                ft.DataColumn(ft.Text("Unit", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Sumber", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("ADC", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Voc (V)", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Tgl Kalibrasi", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Status Upload", size=11, weight=ft.FontWeight.W_600)),
            ],
            rows=[],
        )
        self.lbl_mon_val = ft.Text("- ug/m3", size=24, weight=ft.FontWeight.BOLD)
        self.lbl_mon_meta = ft.Text("Klik Monitor untuk membaca data serial secara langsung.", size=11, color=self.pal["muted"])
        self.mon_meter = ft.ProgressBar(value=0, height=10, border_radius=ft.BorderRadius.all(5))
        self.tbl_mon = ft.DataTable(
            expand=True,
            column_spacing=24,
            horizontal_margin=14,
            heading_row_height=32,
            data_row_min_height=28,
            data_row_max_height=30,
            columns=[
                ft.DataColumn(ft.Text("Detik", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Timestamp", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Unit", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Debu (ug/m3)", size=11, weight=ft.FontWeight.W_600), numeric=True),
            ],
            rows=[],
        )
        self.btn_ard_monitor = ft.FilledButton(
            content="Monitor",
            icon=ft.Icons.SENSORS,
            expand=True,
            style=ft.ButtonStyle(shape=BTN_SHAPE, padding=ft.Padding.symmetric(horizontal=12, vertical=10)),
            on_click=self._on_toggle_monitor,
        )
        self.live_chart_img = ft.Image(
            src=_build_live_chart_svg(self.mon_rows, self.pal),
            fit=ft.BoxFit.CONTAIN,
            expand=True,
        )

        # ---- Tab 2: SD Card controls
        self.dd_sd_drive = ft.Dropdown(
            label="Drive Removable Terdeteksi",
            dense=True,
            expand=True,
            options=[],
            on_select=lambda _e: self.page.run_task(self._scan_sd_async),
        )
        self.lbl_sd_info = ft.Text("Colok kartu SD lalu klik Segarkan atau Pilih Folder.", size=11, color=self.pal["muted"])
        self.tbl_sd = ft.DataTable(
            column_spacing=20,
            heading_row_height=34,
            data_row_min_height=30,
            data_row_max_height=32,
            columns=[
                ft.DataColumn(ft.Text("Nama File", size=12, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Unit", size=12, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Ukuran", size=12, weight=ft.FontWeight.W_600)),
            ],
            rows=[],
        )

        # ---- Tab 3: Plot controls
        self.dd_workbook = ft.Dropdown(
            label="Workbook Excel (data/excel)",
            dense=True,
            expand=True,
            options=[],
            on_select=lambda _e: self.page.run_task(self._load_geometry_async),
        )
        self.lbl_csv_tile_sub = ft.Text("Memeriksa folder data/csv_data...", size=11, color=self.pal["muted"])
        self.lbl_venv = ft.Text("Pustaka plot: memeriksa...", size=11, color=self.pal["muted"])
        self.btn_setup_venv = ft.OutlinedButton(
            content="Siapkan Pustaka",
            icon=ft.Icons.DOWNLOAD,
            visible=False,
            style=ft.ButtonStyle(shape=BTN_SHAPE),
            on_click=lambda _e: self.page.run_task(self._setup_venv_async),
        )

        self.tf_geo: dict[str, ft.TextField] = {
            "Area_X_m": ft.TextField(label="Area X (m)", dense=True, expand=True),
            "Area_Y_m": ft.TextField(label="Area Y (m)", dense=True, expand=True),
            "Dust_Source_X_m": ft.TextField(label="Sumber X (m)", dense=True, expand=True),
            "Dust_Source_Y_m": ft.TextField(label="Sumber Y (m)", dense=True, expand=True),
            "Dust_Source_W_m": ft.TextField(label="Lebar Sumber (m)", value="0", dense=True, width=120),
            "Dust_Source_H_m": ft.TextField(label="Panjang Sumber (m)", value="0", dense=True, width=120),
        }
        self.tf_units: dict[str, tuple[ft.TextField, ft.TextField]] = {
            u: (ft.TextField(dense=True, expand=True), ft.TextField(dense=True, expand=True)) for u in UNIT_IDS
        }
        self.cb_units: dict[str, ft.Checkbox] = {u: ft.Checkbox(value=True) for u in UNIT_IDS}
        self.tf_grid_cells = ft.TextField(label="Grid Cells (2-200)", value="60", dense=True, expand=True)
        self.tf_core_radius = ft.TextField(label="Core Radius (m)", value="1.0", dense=True, expand=True)
        self.tf_decay_exp = ft.TextField(label="Decay k (opsional)", value="", dense=True, expand=True)

        self.dd_stat = ft.Dropdown(
            label="Metode Statistik",
            value="median",
            dense=True,
            expand=True,
            options=[ft.dropdown.Option(key=k, text=lbl) for k, lbl, _ in STAT_CHOICES],
            on_select=self._on_stat_change,
        )
        self.dd_win = ft.Dropdown(
            label="Interval Peta",
            value="0",
            dense=True,
            expand=True,
            options=[ft.dropdown.Option(key=str(m), text=lbl) for m, lbl in WINDOW_CHOICES],
        )
        self.lbl_stat_hint = ft.Text(STAT_CHOICES[0][2], size=11, color=self.pal["muted"])
        self.lbl_geo_info = ft.Text("Koordinat siap diatur.", size=11, color=self.pal["muted"])

        # Preview viewer controls
        self.dd_plot_dir = ft.Dropdown(
            label="Folder Plot",
            dense=True,
            expand=True,
            options=[],
            on_select=lambda _e: self._load_plot_dir(self.dd_plot_dir.value or ""),
        )
        self.dd_plot_seg = ft.Dropdown(
            label="Segmen",
            dense=True,
            width=210,
            options=[],
            on_select=lambda _e: (self._sync_segment_nav(), self._render_preview()),
        )
        self.btn_seg_prev = ft.IconButton(
            icon=ft.Icons.CHEVRON_LEFT,
            tooltip="Segmen Sebelumnya",
            visible=False,
            on_click=lambda _e: self._step_segment(-1),
        )
        self.btn_seg_next = ft.IconButton(
            icon=ft.Icons.CHEVRON_RIGHT,
            tooltip="Segmen Berikutnya",
            visible=False,
            on_click=lambda _e: self._step_segment(1),
        )
        self.preview_img_holder = ft.Container(
            alignment=ft.Alignment(0, 0),
            content=ft.Text("Belum ada pratinjau.\nKlik MULAI untuk membuat peta.", color=self.pal["muted"]),
        )
        self.interactive_viewer = ft.InteractiveViewer(
            expand=True,
            pan_enabled=True,
            scale_enabled=True,
            min_scale=0.5,
            max_scale=5.0,
            content=self.preview_img_holder,
        )

    # ------------------------------------------------------------------ Views

    def _build_arduino_view(self) -> ft.Control:
        left_col = ft.Column(
            width=520,
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            controls=[
                self._card(
                    "Perangkat & Koneksi",
                    ft.Icons.MEMORY,
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row([self.dd_ard_unit, self.dd_ard_board], spacing=8),
                            ft.Row(
                                [
                                    self.dd_ard_port,
                                    self._btn_secondary(
                                        "Segarkan",
                                        ft.Icons.REFRESH,
                                        lambda _e: self.page.run_task(self._refresh_ports_async),
                                    ),
                                ],
                                spacing=8,
                            ),
                            self.tf_ard_port,
                            ft.Container(
                                bgcolor=self.pal["header"],
                                border=ft.Border.all(1, self.pal["border"]),
                                border_radius=ft.BorderRadius.all(8),
                                ink=True,
                                on_click=lambda _e: self.page.run_task(self._setup_arduino_async),
                                content=ft.ListTile(
                                    dense=True,
                                    leading=ft.Icon(ft.Icons.BUILD_CIRCLE_OUTLINED, color=self.pal["accent"], size=18),
                                    title=ft.Text("Persiapan Arduino CLI", size=12, weight=ft.FontWeight.W_600),
                                    subtitle=self.lbl_ard_cli_sub,
                                    trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18),
                                ),
                            ),
                        ],
                    ),
                    help_key="ard_device",
                ),
                self._card(
                    "Kalibrasi & Baseline Sensor",
                    ft.Icons.TUNE,
                    ft.Column(
                        spacing=8,
                        controls=[
                            self.dd_ard_room,
                            ft.Container(
                                border=ft.Border.all(1, self.pal["border"]),
                                border_radius=ft.BorderRadius.all(8),
                                content=ft.Row([self.tbl_cal], scroll=ft.ScrollMode.AUTO),
                            ),
                            ft.Text(
                                "Tgl Kalibrasi = tanggal pengukuran baseline sensor. Status Upload = catatan apakah kalibrasi & pengaturan aktif sudah diunggah dari PC ini.",
                                size=10,
                                color=self.pal["muted"],
                            ),
                            ft.ExpansionTile(
                                title=ft.Text("Pengaturan Lanjutan", size=12, weight=ft.FontWeight.W_600),
                                subtitle=ft.Text("Warmup, sensitivitas, interval, hapus kalibrasi", size=11),
                                controls_padding=ft.Padding.all(8),
                                controls=[
                                    ft.Row([self.tf_ard_warmup, self.tf_ard_sens, self.tf_ard_interval], spacing=8),
                                    ft.Row(
                                        [
                                            self._btn_secondary("Simpan Pengaturan", ft.Icons.SAVE, self._on_save_ard_cfg),
                                            self._btn_secondary("Hapus Kalibrasi Unit", ft.Icons.DELETE_OUTLINE, self._on_del_cal),
                                        ],
                                        spacing=8,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    help_key="ard_cal",
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        self._btn_secondary(
                            "Kalibrasi",
                            ft.Icons.TRACK_CHANGES,
                            lambda _e: self.page.run_task(self._calibrate_async),
                            expand=True,
                        ),
                        self._btn_primary(
                            "Upload Program",
                            ft.Icons.UPLOAD,
                            lambda _e: self.page.run_task(self._upload_async),
                            expand=True,
                        ),
                        self.btn_ard_monitor,
                    ],
                ),
            ],
        )

        right_col = ft.Column(
            expand=True,
            spacing=10,
            controls=[
                self._card(
                    "Monitor Langsung (Serial)",
                    ft.Icons.MONITOR_HEART_OUTLINED,
                    ft.Column(
                        expand=True,
                        spacing=8,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Column(spacing=2, controls=[self.lbl_mon_val, self.lbl_mon_meta]),
                                    self._btn_secondary("Bersihkan", ft.Icons.CLEAR_ALL, self._on_clear_monitor),
                                ],
                            ),
                            self.mon_meter,
                            ft.Container(
                                expand=True,
                                border=ft.Border.all(1, self.pal["border"]),
                                border_radius=ft.BorderRadius.all(8),
                                content=ft.Column(
                                    [ft.Row([self.tbl_mon], expand=True)],
                                    scroll=ft.ScrollMode.AUTO,
                                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                    expand=True,
                                ),
                            ),
                        ],
                    ),
                    expand=True,
                    help_key="ard_monitor",
                ),
                self._card(
                    "Grafik Langsung (Debu vs Waktu)",
                    ft.Icons.SHOW_CHART,
                    ft.Container(
                        expand=True,
                        bgcolor=self.pal["surface"],
                        border=ft.Border.all(1, self.pal["border"]),
                        border_radius=ft.BorderRadius.all(8),
                        padding=ft.Padding.all(6),
                        content=ft.Row([self.live_chart_img], expand=True),
                    ),
                    expand=True,
                    help_key="ard_chart",
                ),
            ],
        )

        return ft.Row(expand=True, spacing=12, vertical_alignment=ft.CrossAxisAlignment.STRETCH, controls=[left_col, right_col])

    def _build_sd_view(self) -> ft.Control:
        return ft.Column(
            expand=True,
            spacing=10,
            controls=[
                self._card(
                    "Sumber Kartu SD",
                    ft.Icons.SD_STORAGE_OUTLINED,
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row(
                                spacing=8,
                                controls=[
                                    self.dd_sd_drive,
                                    self._btn_secondary("Segarkan", ft.Icons.REFRESH, self._on_refresh_sd),
                                    self._btn_secondary(
                                        "Pilih Folder",
                                        ft.Icons.FOLDER_OPEN,
                                        lambda _e: self.page.run_task(self._browse_sd_async),
                                    ),
                                ],
                            ),
                            self.lbl_sd_info,
                        ],
                    ),
                    help_key="sd_source",
                ),
                self._card(
                    "File CSV Logger Ditemukan",
                    ft.Icons.LIST_ALT,
                    ft.Column([self.tbl_sd], scroll=ft.ScrollMode.AUTO, expand=True),
                    expand=True,
                    help_key="sd_files",
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("File di kartu SD tidak akan dihapus (file identik dilewati otomatis).", size=12, color=self.pal["muted"]),
                        self._btn_primary(
                            "Salin ke data/csv_data",
                            ft.Icons.DOWNLOAD,
                            lambda _e: self.page.run_task(self._copy_sd_async),
                        ),
                    ],
                ),
            ],
        )

    def _build_plot_view(self) -> ft.Control:
        unit_rows = []
        for u in UNIT_IDS:
            tx, ty = self.tf_units[u]
            unit_rows.append(
                ft.Row(
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(u, width=56, size=12, weight=ft.FontWeight.W_500),
                        tx,
                        ty,
                        self.cb_units[u],
                    ],
                )
            )

        left_col = ft.Column(
            width=480,
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            controls=[
                self._card(
                    "Sumber Data",
                    ft.Icons.TABLE_CHART_OUTLINED,
                    ft.Column(
                        spacing=8,
                        controls=[
                            self.dd_workbook,
                            ft.Container(
                                bgcolor=self.pal["header"],
                                border=ft.Border.all(1, self.pal["border"]),
                                border_radius=ft.BorderRadius.all(8),
                                ink=True,
                                on_click=lambda _e: self.page.run_task(self._open_session_picker_async),
                                content=ft.ListTile(
                                    dense=True,
                                    leading=ft.Icon(ft.Icons.ADD_CHART, color=self.pal["accent"], size=18),
                                    title=ft.Text("Pilih Sesi & Buat Excel dari CSV", size=12, weight=ft.FontWeight.W_600),
                                    subtitle=self.lbl_csv_tile_sub,
                                    trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18),
                                ),
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[self.lbl_venv, self.btn_setup_venv],
                            ),
                        ],
                    ),
                    help_key="plot_source",
                ),
                self._card(
                    "Posisi Area & Sensor (meter)",
                    ft.Icons.GRID_ON,
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Row([self.tf_geo["Area_X_m"], self.tf_geo["Area_Y_m"]], spacing=8),
                            ft.Row([self.tf_geo["Dust_Source_X_m"], self.tf_geo["Dust_Source_Y_m"]], spacing=8),
                            ft.Row(
                                [
                                    ft.Text("Unit", width=56, size=11, color=self.pal["muted"]),
                                    ft.Text("X (m)", expand=True, size=11, color=self.pal["muted"]),
                                    ft.Text("Y (m)", expand=True, size=11, color=self.pal["muted"]),
                                    ft.Text("Pakai", width=40, size=11, color=self.pal["muted"]),
                                ],
                                spacing=6,
                            ),
                            *unit_rows,
                            self._chevron_tile(
                                "Atur Posisi di Grid Interaktif",
                                "Seret U1-U4 & Sumber (Titik / Area) pada jendela grid besar",
                                ft.Icons.OPEN_WITH,
                                lambda _e: self._open_grid_dialog(),
                            ),
                            ft.ExpansionTile(
                                title=ft.Text("Opsi Lanjutan Model", size=12, weight=ft.FontWeight.W_600),
                                subtitle=ft.Text("Grid cells, core radius, decay k", size=11),
                                controls_padding=ft.Padding.all(8),
                                controls=[ft.Row([self.tf_grid_cells, self.tf_core_radius, self.tf_decay_exp], spacing=8)],
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    self.lbl_geo_info,
                                    self._btn_secondary(
                                        "Simpan Excel",
                                        ft.Icons.SAVE_OUTLINED,
                                        lambda _e: self.page.run_task(self._save_geo_async),
                                    ),
                                ],
                            ),
                        ],
                    ),
                    help_key="plot_geo",
                ),
                self._card(
                    "Opsi Plot (Statistik & Interval)",
                    ft.Icons.PIE_CHART_OUTLINE,
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row([self.dd_stat, self.dd_win], spacing=8),
                            self.lbl_stat_hint,
                        ],
                    ),
                    help_key="plot_opts",
                ),
                self._btn_primary(
                    "MULAI: Buat Peta & Grafik",
                    ft.Icons.PLAY_ARROW,
                    lambda _e: self.page.run_task(self._run_plot_async),
                    expand=True,
                ),
            ],
        )

        # Plot view switcher buttons
        plot_tab_btns = [
            ft.FilledButton(
                content=title,
                style=ft.ButtonStyle(shape=BTN_SHAPE),
                on_click=lambda _e, k=key: self._switch_plot_tab(k),
            )
            if key == self.active_plot_tab
            else ft.OutlinedButton(
                content=title,
                style=ft.ButtonStyle(shape=BTN_SHAPE),
                on_click=lambda _e, k=key: self._switch_plot_tab(k),
            )
            for key, title in PLOT_TABS
        ]
        self.plot_tab_row = ft.Row(spacing=6, controls=plot_tab_btns)

        self._sync_segment_nav()
        floating_zoom_bar = ft.Container(
            right=12,
            bottom=12,
            bgcolor=ft.Colors.with_opacity(0.92, self.pal["header"]),
            border=ft.Border.all(1, self.pal["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.symmetric(horizontal=4, vertical=2),
            content=ft.Row(
                tight=True,
                spacing=2,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.ZOOM_OUT,
                        icon_size=18,
                        tooltip="Zoom Out",
                        on_click=lambda _e: self.page.run_task(self._zoom_preview_async, 0.8),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CENTER_FOCUS_STRONG,
                        icon_size=18,
                        tooltip="Reset Zoom",
                        on_click=lambda _e: self.page.run_task(self._reset_preview_async),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.ZOOM_IN,
                        icon_size=18,
                        tooltip="Zoom In",
                        on_click=lambda _e: self.page.run_task(self._zoom_preview_async, 1.25),
                    ),
                ],
            ),
        )

        right_col = self._card(
            "Hasil Visualisasi (Scroll / Klik-Seret untuk Zoom & Pan)",
            ft.Icons.MAP_OUTLINED,
            ft.Column(
                expand=True,
                spacing=8,
                controls=[
                    ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.dd_plot_dir,
                            self.btn_seg_prev,
                            self.dd_plot_seg,
                            self.btn_seg_next,
                            self._btn_secondary("Buka SVG", ft.Icons.OPEN_IN_NEW, self._on_open_svg),
                            self._btn_secondary("Folder", ft.Icons.FOLDER_OPEN, self._on_open_plot_folder),
                        ],
                    ),
                    self.plot_tab_row,
                    ft.Container(
                        expand=True,
                        bgcolor=self.pal["surface"],
                        border=ft.Border.all(1, self.pal["border"]),
                        border_radius=ft.BorderRadius.all(8),
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        content=ft.Stack(
                            expand=True,
                            controls=[
                                ft.Container(expand=True, content=self.interactive_viewer),
                                floating_zoom_bar,
                            ],
                        ),
                    ),
                ],
            ),
            expand=True,
            help_key="plot_preview",
        )

        return ft.Row(expand=True, spacing=12, vertical_alignment=ft.CrossAxisAlignment.STRETCH, controls=[left_col, right_col])

    def _build_shell(self) -> ft.Control:
        p = self.pal
        views = [self._build_arduino_view, self._build_sd_view, self._build_plot_view]
        self.content_switcher = ft.AnimatedSwitcher(
            expand=True,
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=220,
            reverse_duration=160,
            content=views[self.active_nav](),
        )

        rail = ft.NavigationRail(
            selected_index=self.active_nav,
            label_type=ft.NavigationRailLabelType.ALL,
            min_width=92,
            bgcolor=p["header"],
            destinations=[
                ft.NavigationRailDestination(
                    icon=ft.Icons.MEMORY_OUTLINED,
                    selected_icon=ft.Icons.MEMORY,
                    label="1. Arduino",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.SD_STORAGE_OUTLINED,
                    selected_icon=ft.Icons.SD_STORAGE,
                    label="2. Impor SD",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.MAP_OUTLINED,
                    selected_icon=ft.Icons.MAP,
                    label="3. Peta & Grafik",
                ),
            ],
            on_change=self._on_nav_change,
        )

        icon_png = runner.ROOT_DIR / "script" / "gui_app" / "assets" / "icon.png"
        if not icon_png.is_file():
            icon_png = APP_DIR / "assets" / "icon.png"
        brand_mark: ft.Control = (
            ft.Image(src=str(icon_png), width=28, height=28, fit=ft.BoxFit.CONTAIN)
            if icon_png.is_file()
            else ft.Icon(ft.Icons.RADAR, color=p["accent"], size=24)
        )

        header = ft.Container(
            bgcolor=p["header"],
            border=ft.Border(bottom=ft.BorderSide(1, p["border"])),
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            brand_mark,
                            ft.Column(
                                spacing=1,
                                controls=[
                                    ft.Text("Orbit Dust Monitor Tool", size=15, weight=ft.FontWeight.BOLD, color=p["ink"]),
                                    self.lbl_top_summary,
                                ],
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            self._btn_secondary("Folder Data", ft.Icons.FOLDER_OPEN, lambda _e: open_in_os(runner.DATA_DIR)),
                            self._btn_secondary("Log", ft.Icons.DESCRIPTION_OUTLINED, self._open_log_dialog),
                            self._btn_secondary(
                                "Mode Terang" if self.theme_mode == "dark" else "Mode Gelap",
                                ft.Icons.LIGHT_MODE if self.theme_mode == "dark" else ft.Icons.DARK_MODE,
                                self._on_toggle_theme,
                            ),
                        ],
                    ),
                ],
            ),
        )

        footer = ft.Container(
            bgcolor=p["header"],
            border=ft.Border(top=ft.BorderSide(1, p["border"])),
            padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Row(spacing=10, controls=[ft.Container(expand=True, content=self.status_bar), self.btn_cancel]),
                    self.lbl_status,
                ],
            ),
        )

        return ft.Column(
            expand=True,
            spacing=0,
            controls=[
                header,
                ft.Row(
                    expand=True,
                    spacing=0,
                    controls=[
                        rail,
                        ft.VerticalDivider(width=1, color=p["border"]),
                        ft.Container(expand=True, padding=ft.Padding.all(14), content=self.content_switcher),
                    ],
                ),
                footer,
            ],
        )

    # ------------------------------------------------------------------ Splash & Startup

    async def start(self) -> None:
        self.page.window.maximized = True
        icon_ico = runner.ROOT_DIR / "script" / "gui_app" / "assets" / ("icon.ico" if os.name == "nt" else "icon.png")
        if icon_ico.is_file():
            self.page.window.icon = str(icon_ico)
        script_dir = runner.ROOT_DIR / "script"
        png_path = script_dir / "banner.png"
        txt_path = script_dir / "banner.txt"

        banner_ctrl: ft.Control | None = None
        if png_path.is_file():
            banner_ctrl = ft.Image(src=str(png_path), fit=ft.BoxFit.CONTAIN, width=540)
        elif txt_path.is_file():
            txt = txt_path.read_text(encoding="utf-8").strip("\n")
            if txt.strip():
                banner_ctrl = ft.Text(txt, font_family="Consolas", size=12, color=self.pal["ink"])

        if banner_ctrl is not None:
            splash_card = ft.Container(
                opacity=0.0,
                animate_opacity=350,
                bgcolor=self.pal["surface"],
                border=ft.Border.all(2, self.pal["primary"]),
                border_radius=ft.BorderRadius.all(14),
                padding=ft.Padding.all(28),
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                    controls=[
                        banner_ctrl,
                        ft.ProgressBar(width=420, height=6, border_radius=ft.BorderRadius.all(4)),
                        ft.Text("Memuat Orbit Dust Monitor Tool...", size=12, color=self.pal["muted"]),
                    ],
                ),
            )
            self.page.controls = [
                ft.Container(
                    expand=True,
                    bgcolor=self.pal["bg"],
                    alignment=ft.Alignment(0, 0),
                    content=splash_card,
                )
            ]
            self.page.update()
            await asyncio.sleep(0.05)
            splash_card.opacity = 1.0
            self.page.update()
            # Non-skippable 5-second splash banner while background data loads
            refresh_task = asyncio.create_task(self._refresh_all_async())
            await asyncio.sleep(4.65)
            splash_card.opacity = 0.0
            self.page.update()
            await asyncio.sleep(0.35)
            self.page.controls = [self._build_shell()]
            self.page.update()
            await refresh_task
            self.page.update()
        else:
            self.page.controls = [self._build_shell()]
            self.page.update()
            await self._refresh_all_async()

    # ------------------------------------------------------------------ Navigation & Theme

    def _on_nav_change(self, e: ft.ControlEvent) -> None:
        self.active_nav = int(e.control.selected_index or 0)
        views = [self._build_arduino_view, self._build_sd_view, self._build_plot_view]
        self.content_switcher.content = views[self.active_nav]()
        self.page.update()

    def _on_toggle_theme(self, _e=None) -> None:
        self.theme_mode = "light" if self.theme_mode == "dark" else "dark"
        _save_theme_pref(self.theme_mode)
        self._configure_page_theme()
        muted = self.pal["muted"]
        for lbl in (
            self.lbl_status,
            self.lbl_top_summary,
            self.lbl_ard_cli_sub,
            self.lbl_mon_meta,
            self.lbl_sd_info,
            self.lbl_csv_tile_sub,
            self.lbl_stat_hint,
            self.lbl_geo_info,
        ):
            lbl.color = muted
        self.lbl_mon_val.color = self.pal["ink"]
        self.lbl_venv.color = self.pal["accent"] if not self.btn_setup_venv.visible else self.pal["warn"]
        self.live_chart_img.src = _build_live_chart_svg(self.mon_rows, self.pal)
        self.page.controls = [self._build_shell()]
        self.page.update()

    def _set_busy(self, busy: bool, text: str = "", *, done: bool = False, cancellable: bool = False) -> None:
        self.busy = busy
        self.status_bar.value = None if busy else (1.0 if done else 0.0)
        self.btn_cancel.disabled = not (busy and cancellable)
        if text:
            self.lbl_status.value = text
            self.lbl_status.color = self.pal["accent"] if done else self.pal["muted"]
        self.page.update()

    def _on_cancel(self, _e=None) -> None:
        self.stop_event.set()
        self.lbl_status.value = "Menghentikan proses..."
        self.lbl_status.color = self.pal["warn"]
        self.page.update()

    # ------------------------------------------------------------------ Refresh All

    async def _refresh_all_async(self, preferred_wb: str = "", preferred_plot: str = "") -> None:
        csv_files = await asyncio.to_thread(runner.list_csv_files)
        self.workbooks = await asyncio.to_thread(runner.list_workbooks)
        self.plot_dirs = await asyncio.to_thread(runner.list_plot_dirs)
        ard = await asyncio.to_thread(runner.get_arduino_status)
        venv_ok = await asyncio.to_thread(runner.check_venv_ready)
        self.sd_drives = await asyncio.to_thread(runner.detect_sd_drives)

        cli_txt = "Arduino CLI: siap" if ard["cli_ready"] else "Arduino CLI: perlu persiapan"
        self.lbl_top_summary.value = (
            f"{cli_txt}   |   CSV: {len(csv_files)}   |   Excel: {len(self.workbooks)}   |   Plot: {len(self.plot_dirs)}"
        )

        # Arduino state
        self.boards = ard["boards"]
        self.room_presets = ard["room_presets"]
        self.dd_ard_board.options = [ft.dropdown.Option(key=f, text=n) for n, f in self.boards]
        self.dd_ard_board.value = ard["settings"].get("fqbn") or (self.boards[0][1] if self.boards else None)
        self.dd_ard_room.options = [
            ft.dropdown.Option(key=str(i), text=f"{lbl} ({desc})") for i, (_, lbl, desc, _) in enumerate(self.room_presets)
        ]
        if not self.dd_ard_room.value and len(self.room_presets) >= 2:
            self.dd_ard_room.value = "1"
        if not self.tf_ard_port.value and ard["settings"].get("port"):
            self.tf_ard_port.value = ard["settings"]["port"]
        self.tf_ard_warmup.value = str(ard["settings"].get("warmup_s", 180))
        self.tf_ard_sens.value = str(ard["settings"].get("dust_sensitivity", 170.0))
        self.tf_ard_interval.value = str(ard["settings"].get("output_interval_ms", 1000))
        self.lbl_ard_cli_sub.value = (
            "Status: Siap (arduino-cli, AVR, RTClib, SD terpasang)"
            if ard["cli_ready"]
            else "Status: Belum siap - klik untuk memasang otomatis"
        )
        cal_rows = []
        for u in range(1, 5):
            c = ard["calibrations"].get(u)
            if not c:
                cal_rows.append(
                    ft.DataRow(cells=[ft.DataCell(ft.Text(x, size=11)) for x in (f"Unit {u:02d}", "Belum ada", "-", "-", "-", "Belum Tercatat")])
                )
            else:
                src = "Pengguna" if c.get("source") == "user" else "Bawaan"
                up_state = c.get("upload_status", "unknown")
                if up_state == "uploaded":
                    up_label, up_col = "Sudah Upload", self.pal["accent"]
                elif up_state == "outdated":
                    up_label, up_col = "Perlu Upload", self.pal["warn"]
                else:
                    up_label, up_col = "Belum Tercatat", self.pal["muted"]
                cal_rows.append(
                    ft.DataRow(
                        cells=[
                            ft.DataCell(ft.Text(f"Unit {u:02d}", size=11)),
                            ft.DataCell(ft.Text(src, size=11)),
                            ft.DataCell(ft.Text(str(c.get("median_adc", "-")), size=11)),
                            ft.DataCell(ft.Text(f"{c.get('voc', 0.0):.4f}", size=11)),
                            ft.DataCell(ft.Text(str(c.get("date", "-")), size=11)),
                            ft.DataCell(
                                ft.Text(
                                    up_label,
                                    size=11,
                                    weight=ft.FontWeight.W_600 if up_state != "unknown" else ft.FontWeight.NORMAL,
                                    color=up_col,
                                )
                            ),
                        ]
                    )
                )
        self.tbl_cal.rows = cal_rows

        # SD drives
        self.dd_sd_drive.options = [ft.dropdown.Option(key=d["path"], text=f"{d['label']} - {d['path']}") for d in self.sd_drives]
        if self.sd_drives and not self.dd_sd_drive.value:
            self.dd_sd_drive.value = self.sd_drives[0]["path"]
            self.lbl_sd_info.value = f"Terdeteksi {len(self.sd_drives)} drive removable."
        elif not self.sd_drives:
            self.lbl_sd_info.value = "Belum ada kartu SD terdeteksi otomatis. Colok SD atau klik Pilih Folder."

        # Workbooks & Plot dirs
        wb_names = [w["name"] for w in self.workbooks]
        self.dd_workbook.options = [ft.dropdown.Option(n) for n in wb_names]
        if wb_names:
            chosen = preferred_wb if preferred_wb in wb_names else (
                self.dd_workbook.value if self.dd_workbook.value in wb_names else wb_names[0]
            )
            self.dd_workbook.value = chosen
            self.lbl_csv_tile_sub.value = f"{len(wb_names)} workbook tersedia | {len(csv_files)} file CSV"
        else:
            chosen = ""
            self.dd_workbook.value = None
            self.lbl_csv_tile_sub.value = f"Belum ada workbook. Tersedia {len(csv_files)} CSV, klik untuk gabungkan."

        self.lbl_venv.value = "Pustaka plot: siap" if venv_ok else "Pustaka plot belum siap"
        self.lbl_venv.color = self.pal["accent"] if venv_ok else self.pal["warn"]
        self.btn_setup_venv.visible = not venv_ok

        plot_names = [p["name"] for p in self.plot_dirs]
        self.dd_plot_dir.options = [ft.dropdown.Option(n) for n in plot_names]
        if plot_names:
            chosen_plot = preferred_plot if preferred_plot in plot_names else (
                self.dd_plot_dir.value if self.dd_plot_dir.value in plot_names else plot_names[0]
            )
            self.dd_plot_dir.value = chosen_plot
            self._load_plot_dir(chosen_plot)

        if venv_ok and chosen:
            await self._load_geometry_async()
        self.page.update()

    # ------------------------------------------------------------------ Tab 1 Handlers

    def _set_port_from_dd(self, val: str | None) -> None:
        if val:
            self.tf_ard_port.value = val
            self.page.update()

    def _selected_unit_num(self) -> int:
        try:
            return int((self.dd_ard_unit.value or "Unit 01").split()[-1])
        except ValueError:
            return 1

    async def _refresh_ports_async(self) -> None:
        self._set_busy(True, "Memindai port COM/USB Arduino...")
        res = await asyncio.to_thread(runner.list_serial_ports)
        if not res.get("ok"):
            self._set_busy(False, "Gagal memindai port.")
            self._notify(res.get("error", "Gagal memindai port."), error=True)
            return
        ports = res.get("ports") or []
        self.dd_ard_port.options = [ft.dropdown.Option(key=p["address"], text=p["address"]) for p in ports]
        if ports:
            likely = [p["address"] for p in ports if p.get("likely")]
            chosen = likely[0] if likely else ports[0]["address"]
            self.dd_ard_port.value = chosen
            self.tf_ard_port.value = chosen
            self._set_busy(False, f"Terdeteksi {len(ports)} port serial.", done=True)
        else:
            self._set_busy(False, "Tidak ada Arduino terdeteksi. Cek kabel USB data.")

    async def _setup_arduino_async(self) -> None:
        if self.busy:
            return
        self._set_busy(True, "Memasang arduino-cli, AVR, RTClib, dan SD...")
        res = await asyncio.to_thread(runner.run_arduino_setup)
        self.last_log = res.get("log") or res.get("error") or ""
        if not res.get("ok"):
            self._set_busy(False, "Persiapan Arduino CLI gagal.")
            self._notify(res.get("error", "Persiapan gagal."), error=True)
            return
        self._set_busy(False, "Persiapan Arduino CLI selesai.", done=True)
        await self._refresh_all_async()

    def _on_save_ard_cfg(self, _e=None) -> None:
        try:
            warmup = int((self.tf_ard_warmup.value or "180").strip())
            sens = float((self.tf_ard_sens.value or "170").strip())
            interval = int((self.tf_ard_interval.value or "1000").strip())
        except ValueError:
            self._notify("Warmup, sensitivitas, dan interval harus berupa angka.", error=True)
            return
        res = runner.save_arduino_settings(
            fqbn=self.dd_ard_board.value or "arduino:avr:uno",
            port=(self.tf_ard_port.value or "").strip(),
            warmup_s=warmup,
            dust_sensitivity=sens,
            output_interval_ms=interval,
        )
        if not res.get("ok"):
            self._notify(res.get("error", "Gagal menyimpan pengaturan."), error=True)
            return
        self._notify("Pengaturan Arduino disimpan.")
        self.page.run_task(self._refresh_all_async)

    def _on_del_cal(self, _e=None) -> None:
        unit = self._selected_unit_num()
        res = runner.delete_unit_calibration(unit)
        if not res.get("ok"):
            self._notify(res.get("error", "Tidak ada kalibrasi pengguna."), error=True)
            return
        self._notify(f"Kalibrasi pengguna Unit {unit:02d} dihapus.")
        self.page.run_task(self._refresh_all_async)

    async def _calibrate_async(self) -> None:
        port = (self.tf_ard_port.value or "").strip()
        if not port:
            self._notify("Pilih atau ketik port COM/USB Arduino dulu.", error=True)
            return
        unit = self._selected_unit_num()
        try:
            warmup = int((self.tf_ard_warmup.value or "180").strip())
            room_idx = int((self.dd_ard_room.value or "1").strip())
        except ValueError:
            self._notify("Warmup harus berupa angka bulat yang valid.", error=True)
            return
        self.stop_event.clear()
        self._set_busy(True, f"Kalibrasi Unit {unit:02d} sedang berjalan...", cancellable=True)
        loop = asyncio.get_running_loop()

        def on_prog(msg: str, pct: float) -> None:
            def _apply() -> None:
                self.status_bar.value = max(0.0, min(1.0, pct / 100.0))
                self.lbl_status.value = msg
                self.page.update()

            loop.call_soon_threadsafe(_apply)

        res = await asyncio.to_thread(
            runner.run_arduino_calibration,
            unit=unit,
            port=port,
            fqbn=self.dd_ard_board.value or "arduino:avr:uno",
            room_idx=room_idx,
            warmup_s=warmup,
            stop_event=self.stop_event,
            on_progress=on_prog,
        )
        if not res.get("ok"):
            self._set_busy(False, res.get("error", "Kalibrasi gagal."))
            if not res.get("cancelled"):
                self._notify(res.get("error", "Kalibrasi gagal."), error=True)
            return

        rec = res["record"]
        self._set_busy(False, f"Kalibrasi Unit {unit:02d} selesai.", done=True)
        summary = (
            f"Median ADC: {rec['median_adc']}\n"
            f"Tegangan terukur: {rec['measured_voltage']:.4f} V\n"
            f"Tegangan nol (Voc): {rec['voltage']:.4f} V\n"
            f"Ruangan: {rec['room_label']}"
        )
        if res.get("bad"):
            summary += "\n\nMasalah serius:\n" + "\n".join(res["bad"])

        def save_and_close(_e) -> None:
            runner.save_unit_calibration(unit, rec)
            self.page.pop_dialog()
            self._notify(f"Kalibrasi Unit {unit:02d} disimpan.")
            self.page.run_task(self._refresh_all_async)

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Simpan Kalibrasi Unit {unit:02d}?"),
            content=ft.Text(summary),
            actions=[
                ft.OutlinedButton("Batal", style=ft.ButtonStyle(shape=BTN_SHAPE), on_click=lambda _e: self.page.pop_dialog()),
                ft.FilledButton("Simpan", style=ft.ButtonStyle(shape=BTN_SHAPE), on_click=save_and_close),
            ],
        )
        self.page.show_dialog(dlg)

    async def _upload_async(self) -> None:
        port = (self.tf_ard_port.value or "").strip()
        if not port:
            self._notify("Pilih atau ketik port COM/USB Arduino dulu.", error=True)
            return
        unit = self._selected_unit_num()
        self._set_busy(True, f"Mengompilasi & mengunggah firmware Unit {unit:02d}...")
        res = await asyncio.to_thread(
            runner.run_arduino_upload,
            unit=unit,
            port=port,
            fqbn=self.dd_ard_board.value or "arduino:avr:uno",
        )
        self.last_log = res.get("log") or res.get("error") or ""
        if not res.get("ok"):
            self._set_busy(False, f"Upload Unit {unit:02d} gagal.")
            self._notify(res.get("error", "Upload gagal."), error=True)
            return
        self._set_busy(False, f"SELESAI: Unit {unit:02d} berhasil diunggah (Voc {res['voc']:.4f} V).", done=True)
        self._notify(f"Unit {unit:02d} berhasil diunggah.")
        await self._refresh_all_async()

    def _on_clear_monitor(self, _e=None) -> None:
        self.mon_rows.clear()
        self.tbl_mon.rows = []
        self.lbl_mon_val.value = "- ug/m3"
        self.lbl_mon_val.color = self.pal["ink"]
        self.lbl_mon_meta.value = "Data monitor dibersihkan."
        self.mon_meter.value = 0
        self.live_chart_img.src = _build_live_chart_svg(self.mon_rows, self.pal)
        self.page.update()

    def _on_toggle_monitor(self, _e=None) -> None:
        if self.monitoring:
            self.stop_event.set()
            return
        self.page.run_task(self._monitor_async)

    async def _monitor_async(self) -> None:
        port = (self.tf_ard_port.value or "").strip()
        if not port:
            self._notify("Pilih port COM/USB Arduino terlebih dahulu.", error=True)
            return
        self.monitoring = True
        self.stop_event.clear()
        self.btn_ard_monitor.content = "Hentikan"
        self.btn_ard_monitor.icon = ft.Icons.STOP
        self._set_busy(True, f"Monitor serial aktif di {port}...", cancellable=True)
        loop = asyncio.get_running_loop()

        def on_row(sec: int, ts: str, uid: str, val: float) -> None:
            def _apply() -> None:
                self.lbl_mon_val.value = f"{val:.1f} ug/m3  ({uid})"
                self.lbl_mon_val.color = self.pal["err"] if val >= 450.0 else self.pal["ink"]
                self.lbl_mon_meta.value = f"Waktu: {ts}  |  Detik ke-{sec}" + ("  |  JENUH (>450)" if val >= 450 else "")
                self.mon_meter.value = min(1.0, max(0.0, val / 500.0))
                self.mon_rows.insert(0, (sec, ts, uid, val))
                self.mon_rows = self.mon_rows[:60]
                self.tbl_mon.rows = [
                    ft.DataRow(cells=[ft.DataCell(ft.Text(str(x), size=11)) for x in (r[0], r[1], r[2], f"{r[3]:.1f}")])
                    for r in self.mon_rows[:40]
                ]
                self.live_chart_img.src = _build_live_chart_svg(self.mon_rows, self.pal)
                self.page.update()

            loop.call_soon_threadsafe(_apply)

        def on_note(msg: str) -> None:
            def _apply() -> None:
                self.lbl_status.value = msg
                self.lbl_status.color = self.pal["warn"]
                self.page.update()

            loop.call_soon_threadsafe(_apply)

        res = await asyncio.to_thread(
            runner.stream_arduino_monitor,
            port=port,
            fqbn=self.dd_ard_board.value or "arduino:avr:uno",
            stop_event=self.stop_event,
            on_row=on_row,
            on_note=on_note,
        )
        self.monitoring = False
        self.btn_ard_monitor.content = "Monitor"
        self.btn_ard_monitor.icon = ft.Icons.SENSORS
        if not res.get("ok"):
            self._set_busy(False, res.get("error", "Monitor terputus."))
            self._notify(res.get("error", "Monitor serial gagal."), error=True)
            return
        self._set_busy(False, "Monitor serial dihentikan.")

    # ------------------------------------------------------------------ Tab 2 Handlers

    def _on_refresh_sd(self, _e=None) -> None:
        self.sd_drives = runner.detect_sd_drives()
        self.dd_sd_drive.options = [ft.dropdown.Option(key=d["path"], text=f"{d['label']} - {d['path']}") for d in self.sd_drives]
        if self.sd_drives:
            self.dd_sd_drive.value = self.sd_drives[0]["path"]
            self.page.run_task(self._scan_sd_async)
        else:
            self.dd_sd_drive.value = None
            self.lbl_sd_info.value = "Belum ada kartu SD terdeteksi. Gunakan Pilih Folder."
            self.page.update()

    async def _browse_sd_async(self) -> None:
        chosen = await self.file_picker.get_directory_path(dialog_title="Pilih Folder Kartu SD")
        if chosen:
            existing_keys = {o.key for o in (self.dd_sd_drive.options or [])}
            if chosen not in existing_keys:
                self.dd_sd_drive.options.append(ft.dropdown.Option(key=chosen, text=chosen))
            self.dd_sd_drive.value = chosen
            await self._scan_sd_async()

    async def _scan_sd_async(self) -> None:
        folder = self.dd_sd_drive.value or ""
        if not folder:
            return
        self._set_busy(True, f"Memindai file CSV logger di {folder}...")
        res = await asyncio.to_thread(runner.scan_sd_folder, folder)
        self.sd_files = res.get("files") or [] if res.get("ok") else []
        self.tbl_sd.rows = [
            ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text(f["name"], size=12)),
                    ft.DataCell(ft.Text(f["unit"], size=12)),
                    ft.DataCell(ft.Text(f"{f['size'] / 1024.0:.1f} KB", size=12)),
                ]
            )
            for f in self.sd_files
        ]
        if self.sd_files:
            self.lbl_sd_info.value = f"Ditemukan {len(self.sd_files)} file CSV logger di {folder}."
            self._set_busy(False, f"Ditemukan {len(self.sd_files)} file CSV siap disalin.", done=True)
        else:
            self.lbl_sd_info.value = res.get("error") or f"Tidak ditemukan file CSV logger di {folder}."
            self._set_busy(False, "Tidak ditemukan file CSV logger.")

    async def _copy_sd_async(self) -> None:
        if not self.sd_files:
            self._notify("Pindai kartu SD atau pilih folder berisi CSV terlebih dahulu.", error=True)
            return
        self._set_busy(True, f"Menyalin {len(self.sd_files)} file CSV ke data/csv_data...")
        res = await asyncio.to_thread(runner.copy_sd_csvs, [f["path"] for f in self.sd_files])
        msg = f"Impor selesai: {len(res['copied'])} baru, {len(res['renamed'])} nama baru, {len(res['skipped'])} identik."
        self.last_log = msg
        self._set_busy(False, msg, done=res["ok"])
        self._notify(msg, error=not res["ok"])
        await self._refresh_all_async()

    # ------------------------------------------------------------------ Tab 3 Handlers (Session Picker, Floating Grid, Plot)

    async def _setup_venv_async(self) -> None:
        self._set_busy(True, "Menyiapkan pustaka plot (openpyxl, matplotlib, numpy)...")
        ok, msg = await asyncio.to_thread(runner.ensure_venv_ready)
        self._set_busy(False, msg, done=ok)
        self._notify(msg, error=not ok)
        await self._refresh_all_async()

    async def _load_geometry_async(self) -> None:
        wb = self.dd_workbook.value or ""
        if not wb:
            return
        res = await asyncio.to_thread(runner.read_excel_geometry, wb)
        if not res.get("ok"):
            self.lbl_geo_info.value = res.get("error", "Gagal baca Excel.")
            self.lbl_geo_info.color = self.pal["err"]
            self.page.update()
            return
        area = res.get("area", {})
        for k, tf in self.tf_geo.items():
            val = area.get(k)
            if k in ("Dust_Source_W_m", "Dust_Source_H_m"):
                tf.value = "0" if val is None else f"{val:g}"
            else:
                tf.value = "" if val is None else str(val)
        sw = float(area.get("Dust_Source_W_m") or 0.0)
        sh = float(area.get("Dust_Source_H_m") or 0.0)
        self.source_mode = "Area" if (sw > 0 and sh > 0) else "Titik"
        sensors = res.get("sensors", {})
        for u, (tx, ty) in self.tf_units.items():
            c = sensors.get(u, {})
            tx.value = "" if c.get("X_m") is None else str(c["X_m"])
            ty.value = "" if c.get("Y_m") is None else str(c["Y_m"])
        self.lbl_geo_info.value = "Koordinat dimuat dari Excel."
        self.lbl_geo_info.color = self.pal["accent"]
        self.page.update()

    def _collect_geometry(self) -> dict[str, Any]:
        def _num(raw: str | None) -> float | None:
            txt = (raw or "").strip()
            return None if not txt else float(txt)

        area = {k: _num(tf.value) for k, tf in self.tf_geo.items()}
        if self.source_mode != "Area":
            area["Dust_Source_W_m"] = 0.0
            area["Dust_Source_H_m"] = 0.0
        sensors = {u: {"X_m": _num(tx.value), "Y_m": _num(ty.value)} for u, (tx, ty) in self.tf_units.items()}
        return {"area": area, "sensors": sensors}

    async def _save_geo_async(self) -> bool:
        wb = self.dd_workbook.value or ""
        if not wb:
            self._notify("Pilih atau buat workbook Excel terlebih dahulu.", error=True)
            return False
        try:
            payload = self._collect_geometry()
        except ValueError:
            self._notify("Pastikan semua koordinat berupa angka valid.", error=True)
            return False
        self._set_busy(True, "Menyimpan koordinat ke Excel...")
        res = await asyncio.to_thread(runner.save_excel_geometry, wb, payload)
        if not res.get("ok"):
            self._set_busy(False, "Gagal menyimpan koordinat.")
            self._notify(res.get("error", "Gagal menyimpan."), error=True)
            return False
        self.lbl_geo_info.value = "Tersimpan ke Excel."
        self.lbl_geo_info.color = self.pal["accent"]
        self._set_busy(False, "Koordinat tersimpan ke Excel.", done=True)
        return True

    async def _open_session_picker_async(self) -> None:
        if self.busy:
            return
        self._set_busy(True, "Memindai tanggal & sesi beririsan di data/csv_data...")
        res = await asyncio.to_thread(runner.list_csv_sessions)
        self._set_busy(False, "SIAP")
        if not res.get("ok"):
            self._notify(res.get("error", "Gagal memindai sesi CSV."), error=True)
            return
        sessions = res.get("sessions") or []
        if not sessions:
            self._notify("Tidak ditemukan sesi beririsan di 4 alat.", error=True)
            return

        selected_idx = {"val": sessions[0]["index"]}
        lbl_detail_hdr = ft.Text(
            f"Detail File CSV & Timestamp Beririsan (Sesi #{sessions[0]['index']}):",
            size=12,
            weight=ft.FontWeight.W_600,
        )
        tbl_files = ft.DataTable(
            column_spacing=14,
            heading_row_height=30,
            data_row_min_height=28,
            data_row_max_height=30,
            columns=[
                ft.DataColumn(ft.Text("Unit", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("File CSV", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Timestamp File", size=11, weight=ft.FontWeight.W_600)),
                ft.DataColumn(ft.Text("Timestamp Beririsan", size=11, weight=ft.FontWeight.W_600)),
            ],
            rows=[],
        )

        tile_cards: dict[int, tuple[ft.Container, ft.Icon]] = {}

        def _build_rows(sess: dict[str, Any]) -> list[ft.DataRow]:
            rows = []
            for f in sess["files"]:
                fspan = f"{f['start'][11:]} - {f['end'][11:]}" if f["start"][:10] == f["end"][:10] else f"{f['start']} - {f['end']}"
                ospan = (
                    f"{f['overlap_start'][11:]} - {f['overlap_end'][11:]}"
                    if f["overlap_start"][:10] == f["overlap_end"][:10]
                    else f"{f['overlap_start']} - {f['overlap_end']}"
                )
                rows.append(
                    ft.DataRow(cells=[ft.DataCell(ft.Text(x, size=11)) for x in (f["unit_id"], f["name"], fspan, ospan)])
                )
            return rows

        def populate_files(sess: dict[str, Any], *, update_ui: bool = True) -> None:
            idx = sess["index"]
            selected_idx["val"] = idx
            lbl_detail_hdr.value = f"Detail File CSV & Timestamp Beririsan (Sesi #{idx} | {sess['date']}):"
            tbl_files.rows = _build_rows(sess)
            for s_idx, (card, trail_ic) in tile_cards.items():
                is_sel = s_idx == idx
                card.border = ft.Border.all(2 if is_sel else 1, self.pal["primary"] if is_sel else self.pal["border"])
                card.bgcolor = ft.Colors.with_opacity(0.10, self.pal["primary"]) if is_sel else self.pal["header"]
                trail_ic.icon = ft.Icons.CHECK_CIRCLE if is_sel else ft.Icons.CHEVRON_RIGHT
                trail_ic.color = self.pal["accent"] if is_sel else self.pal["muted"]
            if update_ui:
                dlg_content.update()

        def _expected_wb_name(sess: dict[str, Any]) -> str:
            t1 = str(sess.get("start", "")).replace("-", "").replace(":", "").replace(" ", "T")
            t2 = str(sess.get("end", "")).replace("-", "").replace(":", "").replace(" ", "T")
            return f"dust_monitoring_{t1}_{t2}.xlsx" if (t1 and t2) else ""

        sessions_by_idx = {s["index"]: s for s in sessions}
        tile_controls: list[ft.Control] = []
        for s in sessions:
            exp_name = _expected_wb_name(s)
            already_exists = bool(exp_name and (runner.EXCEL_DIR / exp_name).is_file())
            sub_txt = f"Irisan: {s['time_range']}  ({s['duration_s']} detik)"
            if already_exists:
                sub_txt += "  |  Sudah ada di data/excel"
            trail = ft.Icon(ft.Icons.CHEVRON_RIGHT, size=18, color=self.pal["muted"])
            card = ft.Container(
                bgcolor=self.pal["header"],
                border=ft.Border.all(1, self.pal["border"]),
                border_radius=ft.BorderRadius.all(8),
                content=ft.ListTile(
                    dense=True,
                    leading=ft.Icon(
                        ft.Icons.TASK_ALT if already_exists else ft.Icons.EVENT_AVAILABLE,
                        color=self.pal["warn"] if already_exists else self.pal["accent"],
                        size=18,
                    ),
                    title=ft.Text(f"Sesi #{s['index']}  |  Tanggal {s['date']}", size=12, weight=ft.FontWeight.W_600),
                    subtitle=ft.Text(sub_txt, size=11),
                    trailing=trail,
                    on_click=lambda _e, sess=s: populate_files(sess),
                ),
            )
            tile_cards[s["index"]] = (card, trail)
            tile_controls.append(card)

        sess_tiles = ft.Container(
            height=min(185, max(72, len(sessions) * 64)),
            content=ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, controls=tile_controls),
        )

        dlg_content = ft.Container(
            width=740,
            height=430,
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Text(f"Ditemukan {len(sessions)} sesi beririsan dari {res.get('total_csvs', 0)} file CSV.", size=12),
                    sess_tiles,
                    ft.Divider(height=1),
                    lbl_detail_hdr,
                    ft.Container(
                        expand=True,
                        content=ft.Column([tbl_files], scroll=ft.ScrollMode.AUTO, expand=True),
                    ),
                ],
            ),
        )
        populate_files(sessions[0], update_ui=False)

        async def _run_export(idx: int, *, overwrite: bool = False) -> None:
            self._set_busy(True, f"Menggabungkan {'semua file' if idx == 0 else f'sesi #{idx}'} ke Excel...")
            b_res = await asyncio.to_thread(runner.build_excel_from_csv, overwrite, idx)
            self.last_log = (b_res.get("stdout") or "") + "\n" + (b_res.get("stderr") or "")
            if not b_res.get("ok"):
                self._set_busy(False, "Gagal membuat Excel.")
                self._notify(b_res.get("stderr") or "Gagal membuat Excel.", error=True)
                return
            wb_name = b_res.get("workbook_name") or ""
            self._set_busy(False, f"Excel siap: {wb_name}", done=True)
            self._notify(f"Workbook disimpan: {wb_name}")
            await self._refresh_all_async(preferred_wb=wb_name)

        async def do_export(idx: int) -> None:
            self.page.pop_dialog()
            sess = sessions_by_idx.get(idx)
            exp_name = _expected_wb_name(sess) if sess else ""
            if exp_name and (runner.EXCEL_DIR / exp_name).is_file():
                async def _use_existing(_e=None) -> None:
                    self.page.pop_dialog()
                    self._notify(f"Memakai file yang sudah ada: {exp_name}")
                    await self._refresh_all_async(preferred_wb=exp_name)

                async def _overwrite_existing(_e=None) -> None:
                    self.page.pop_dialog()
                    await _run_export(idx, overwrite=True)

                warn_dlg = ft.AlertDialog(
                    modal=True,
                    title=ft.Text("File Excel Sudah Ada", size=15, weight=ft.FontWeight.BOLD),
                    content=ft.Text(
                        f"File '{exp_name}' sudah ada di folder data/excel.\n\n"
                        "Pilih 'Pakai yang Ada' agar file tidak ganda, atau 'Timpa File' untuk membuat ulang menimpa file lama.",
                        size=12,
                    ),
                    actions=[
                        self._btn_secondary("Batal", None, lambda _e: self.page.pop_dialog()),
                        self._btn_secondary("Timpa File", ft.Icons.SAVE_AS, lambda _e: self.page.run_task(_overwrite_existing)),
                        self._btn_primary("Pakai yang Ada", ft.Icons.CHECK, lambda _e: self.page.run_task(_use_existing)),
                    ],
                )
                self.page.show_dialog(warn_dlg)
                return
            await _run_export(idx, overwrite=False)

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Pilih Sesi Pengambilan Data (4 Alat)", size=15, weight=ft.FontWeight.BOLD),
            content=dlg_content,
            actions=[
                self._btn_secondary("Export Semua File", None, lambda _e: self.page.run_task(do_export, 0)),
                self._btn_primary("Export Sesi Terpilih", ft.Icons.CHECK, lambda _e: self.page.run_task(do_export, selected_idx["val"])),
                self._btn_secondary("Batal", None, lambda _e: self.page.pop_dialog()),
            ],
        )
        self.page.show_dialog(dlg)

    def _ensure_positions_populated(self) -> tuple[float, float]:
        try:
            ax = float(self.tf_geo["Area_X_m"].value or 0)
            if not math.isfinite(ax) or ax <= 0:
                raise ValueError
        except ValueError:
            ax = 10.0
            self.tf_geo["Area_X_m"].value = "10"
        try:
            ay = float(self.tf_geo["Area_Y_m"].value or 0)
            if not math.isfinite(ay) or ay <= 0:
                raise ValueError
        except ValueError:
            ay = 10.0
            self.tf_geo["Area_Y_m"].value = "10"

        if not (self.tf_geo["Dust_Source_X_m"].value or "").strip():
            self.tf_geo["Dust_Source_X_m"].value = f"{round(ax * 0.5, 2):g}"
        if not (self.tf_geo["Dust_Source_Y_m"].value or "").strip():
            self.tf_geo["Dust_Source_Y_m"].value = f"{round(ay * 0.5, 2):g}"
        defaults = {
            "Unit 01": (round(ax * 0.2, 2), round(ay * 0.2, 2)),
            "Unit 02": (round(ax * 0.8, 2), round(ay * 0.2, 2)),
            "Unit 03": (round(ax * 0.2, 2), round(ay * 0.8, 2)),
            "Unit 04": (round(ax * 0.8, 2), round(ay * 0.8, 2)),
        }
        for u, (dx, dy) in defaults.items():
            tx, ty = self.tf_units[u]
            if not (tx.value or "").strip():
                tx.value = f"{dx:g}"
            if not (ty.value or "").strip():
                ty.value = f"{dy:g}"
        return ax, ay

    def _open_grid_dialog(self) -> None:
        # Snapshot state before opening so "Batal / Keluar" reverts any unsaved edits
        snap_source_mode = self.source_mode
        snap_grid = self.snap_grid
        snap_geo = {k: tf.value for k, tf in self.tf_geo.items()}
        snap_units = {u: (tx.value, ty.value) for u, (tx, ty) in self.tf_units.items()}

        self._ensure_positions_populated()
        grid_w, grid_h = 560.0, 410.0
        pad = 32.0
        p = self.pal
        active_target: dict[str, str | None] = {"key": None}
        drag_state: dict[str, str | None] = {"key": None}
        lbl_grid_status = ft.Text(
            "Seret titik U1-U4 / Sumber di grid, atau klik item di kiri lalu klik grid.",
            size=11,
            color=p["muted"],
        )
        pal_col = ft.Column(spacing=6, width=180)

        # Dedicated dialog TextFields (avoids mounting same Control in both Tab 3 and Dialog)
        dlg_ax = ft.TextField(label="Area X (m)", value=self.tf_geo["Area_X_m"].value, dense=True, width=95)
        dlg_ay = ft.TextField(label="Area Y (m)", value=self.tf_geo["Area_Y_m"].value, dense=True, width=95)
        dlg_sw = ft.TextField(label="Lebar (m)", value=self.tf_geo["Dust_Source_W_m"].value, dense=True, width=95)
        dlg_sh = ft.TextField(label="Panjang (m)", value=self.tf_geo["Dust_Source_H_m"].value, dense=True, width=95)

        def _sync_from_dialog() -> None:
            self.tf_geo["Area_X_m"].value = dlg_ax.value
            self.tf_geo["Area_Y_m"].value = dlg_ay.value
            self.tf_geo["Dust_Source_W_m"].value = dlg_sw.value
            self.tf_geo["Dust_Source_H_m"].value = dlg_sh.value

        def get_area() -> tuple[float, float]:
            ax = _safe_float(dlg_ax.value, 10.0)
            ay = _safe_float(dlg_ay.value, 10.0)
            return (ax if ax > 0 else 10.0), (ay if ay > 0 else 10.0)

        def _metrics() -> tuple[float, float, float, float, float]:
            ax, ay = get_area()
            usable_w, usable_h = grid_w - 2 * pad, grid_h - 2 * pad
            scale = min(usable_w / ax, usable_h / ay)
            ox = pad + (usable_w - ax * scale) / 2.0
            oy = pad + (usable_h - ay * scale) / 2.0
            return ax, ay, scale, ox, oy

        def to_px(x: float, y: float) -> tuple[float, float]:
            _, ay, scale, ox, oy = _metrics()
            return ox + x * scale, oy + (ay - y) * scale

        def snap_val(val: float, ax: float, ay: float) -> float:
            step = (0.1 if min(ax, ay) <= 3.0 else 0.5) if self.snap_grid else 0.05
            return round(round(val / step) * step, 2)

        def to_world(px: float, py: float) -> tuple[float, float]:
            ax, ay, scale, ox, oy = _metrics()
            wx = max(0.0, min(ax, (px - ox) / max(scale, 1e-6)))
            wy = max(0.0, min(ay, ay - (py - oy) / max(scale, 1e-6)))
            return snap_val(wx, ax, ay), snap_val(wy, ax, ay)

        # Persistent visual controls inside ONE Stack (never destroyed during drag!)
        bg_layer = ft.Container(
            width=grid_w,
            height=grid_h,
            bgcolor=p["surface"],
            border=ft.Border.all(1, p["border"]),
            border_radius=ft.BorderRadius.all(8),
            ignore_interactions=True,
        )
        grid_lines_layer = ft.Stack(width=grid_w, height=grid_h, controls=[])
        area_box = ft.Container(
            left=pad,
            top=pad,
            width=100,
            height=100,
            border=ft.Border.all(1.5, p["ink"]),
            bgcolor=ft.Colors.with_opacity(0.03, p["primary"]),
            ignore_interactions=True,
        )
        lbl_zero = ft.Container(left=pad, top=pad, content=ft.Text("0", size=10, color=p["muted"]), ignore_interactions=True)
        lbl_xmax_txt = ft.Text("", size=10, color=p["muted"])
        lbl_xmax = ft.Container(left=pad, top=pad, content=lbl_xmax_txt, ignore_interactions=True)
        lbl_ymax_txt = ft.Text("", size=10, color=p["muted"])
        lbl_ymax = ft.Container(left=pad, top=pad, content=lbl_ymax_txt, ignore_interactions=True)

        src_area_box = ft.Container(
            visible=False,
            left=0,
            top=0,
            width=10,
            height=10,
            bgcolor=ft.Colors.with_opacity(0.22, p["err"]),
            border=ft.Border.all(2, p["err"]),
            border_radius=ft.BorderRadius.all(4),
            ignore_interactions=True,
        )
        src_resize_handle = ft.Container(
            visible=False,
            left=0,
            top=0,
            width=16,
            height=16,
            bgcolor=p["err"],
            border=ft.Border.all(1.5, "#FFFFFF"),
            border_radius=ft.BorderRadius.all(3),
            ignore_interactions=True,
        )
        src_marker = ft.Container(
            left=0,
            top=0,
            width=28,
            height=28,
            bgcolor=p["err"],
            border=ft.Border.all(2, "#FFFFFF"),
            border_radius=ft.BorderRadius.all(14),
            alignment=ft.Alignment(0, 0),
            content=ft.Icon(ft.Icons.CLOSE, size=14, color="#FFFFFF"),
            ignore_interactions=True,
        )
        unit_markers: dict[str, ft.Container] = {}
        for u in UNIT_IDS:
            short = u.replace("Unit 0", "U")
            col = p["primary"] if self.cb_units[u].value else p["muted"]
            unit_markers[u] = ft.Container(
                left=0,
                top=0,
                width=30,
                height=30,
                bgcolor=col,
                border=ft.Border.all(2, "#FFFFFF"),
                border_radius=ft.BorderRadius.all(15),
                alignment=ft.Alignment(0, 0),
                content=ft.Text(short, size=10, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                ignore_interactions=True,
            )

        def _rebuild_grid_lines() -> None:
            ax, ay, scale, ox, oy = _metrics()
            lines: list[ft.Control] = []
            step = 1.0 if max(ax, ay) <= 15 else (2.0 if max(ax, ay) <= 30 else 5.0)
            gx = step
            while gx < ax:
                px_x, _ = to_px(gx, 0)
                lines.append(ft.Container(left=px_x, top=oy, width=1, height=ay * scale, bgcolor=p["grid"]))
                gx += step
            gy = step
            while gy < ay:
                _, px_y = to_px(0, gy)
                lines.append(ft.Container(left=ox, top=px_y, width=ax * scale, height=1, bgcolor=p["grid"]))
                gy += step
            grid_lines_layer.controls = lines
            area_box.left, area_box.top, area_box.width, area_box.height = ox, oy, ax * scale, ay * scale
            lbl_zero.left, lbl_zero.top = ox, oy + ay * scale + 4
            lbl_xmax_txt.value = f"{ax:g}m"
            lbl_xmax.left, lbl_xmax.top = ox + ax * scale - 24, oy + ay * scale + 4
            lbl_ymax_txt.value = f"{ay:g}m"
            lbl_ymax.left, lbl_ymax.top = max(2, ox - 28), oy - 6

        def _update_positions(*, refresh_lines: bool = False) -> None:
            _sync_from_dialog()
            if refresh_lines:
                _rebuild_grid_lines()
            ax, ay, scale, _, _ = _metrics()
            sx = _safe_float(self.tf_geo["Dust_Source_X_m"].value, ax * 0.5)
            sy = _safe_float(self.tf_geo["Dust_Source_Y_m"].value, ay * 0.5)
            sw = max(0.0, _safe_float(dlg_sw.value, 0.0))
            sh = max(0.0, _safe_float(dlg_sh.value, 0.0))
            spx, spy = to_px(sx, sy)
            src_marker.left = spx - 14
            src_marker.top = spy - 14

            if self.source_mode == "Area" and sw > 0 and sh > 0:
                rx0, ry0 = to_px(sx - sw / 2.0, sy + sh / 2.0)
                rw_px, rh_px = max(10.0, sw * scale), max(10.0, sh * scale)
                src_area_box.visible = True
                src_area_box.left, src_area_box.top, src_area_box.width, src_area_box.height = rx0, ry0, rw_px, rh_px
                src_resize_handle.visible = True
                src_resize_handle.left = rx0 + rw_px - 8
                src_resize_handle.top = ry0 + rh_px - 8
            else:
                src_area_box.visible = False
                src_resize_handle.visible = False

            for u in UNIT_IDS:
                tx, ty = self.tf_units[u]
                ux, uy = _safe_float(tx.value, 0.0), _safe_float(ty.value, 0.0)
                upx, upy = to_px(ux, uy)
                unit_markers[u].left = upx - 15
                unit_markers[u].top = upy - 15

            pal_items = []
            for key, title in (
                ("SOURCE", f"Sumber ({sx:g}, {sy:g})"),
                *[(u, f"{u} ({self.tf_units[u][0].value}, {self.tf_units[u][1].value})") for u in UNIT_IDS],
            ):
                is_act = active_target["key"] == key
                btn = (
                    ft.FilledButton(content=title, style=ft.ButtonStyle(shape=BTN_SHAPE), on_click=lambda _e, k=key: toggle_pal(k))
                    if is_act
                    else ft.OutlinedButton(content=title, style=ft.ButtonStyle(shape=BTN_SHAPE), on_click=lambda _e, k=key: toggle_pal(k))
                )
                pal_items.append(btn)
            pal_col.controls = [
                ft.Text("Pilih & Tempatkan", size=12, weight=ft.FontWeight.W_600),
                ft.Text("Klik lalu klik lokasi di grid", size=10, color=p["muted"]),
                *pal_items,
            ]
            self.page.update()

        def set_pos(key: str, wx: float, wy: float) -> None:
            if key == "SOURCE":
                self.tf_geo["Dust_Source_X_m"].value = f"{wx:g}"
                self.tf_geo["Dust_Source_Y_m"].value = f"{wy:g}"
            else:
                tx, ty = self.tf_units[key]
                tx.value = f"{wx:g}"
                ty.value = f"{wy:g}"
            lbl_grid_status.value = f"Posisi {key}: ({wx:g}, {wy:g}) m"
            _update_positions()

        def hit_test(px: float, py: float) -> str | None:
            if src_resize_handle.visible:
                hx = float(src_resize_handle.left or 0) + 8
                hy = float(src_resize_handle.top or 0) + 8
                if math.hypot(px - hx, py - hy) <= 20:
                    return "RESIZE_AREA"
            for u in reversed(UNIT_IDS):
                ux = float(unit_markers[u].left or 0) + 15
                uy = float(unit_markers[u].top or 0) + 15
                if math.hypot(px - ux, py - uy) <= 22:
                    return u
            sx_px = float(src_marker.left or 0) + 14
            sy_px = float(src_marker.top or 0) + 14
            if math.hypot(px - sx_px, py - sy_px) <= 22:
                return "SOURCE"
            return active_target["key"]

        def on_tap_down(e: ft.TapEvent) -> None:
            if active_target["key"] and e.local_position is not None:
                wx, wy = to_world(e.local_position.x, e.local_position.y)
                k = active_target["key"]
                active_target["key"] = None
                set_pos(k, wx, wy)

        def on_pan_start(e: ft.DragStartEvent) -> None:
            if e.local_position is None:
                return
            drag_state["key"] = hit_test(e.local_position.x, e.local_position.y)

        def on_pan_update(e: ft.DragUpdateEvent) -> None:
            key = drag_state["key"]
            if not key or e.local_position is None:
                return
            ax, ay = get_area()
            wx, wy = to_world(e.local_position.x, e.local_position.y)
            if key == "RESIZE_AREA":
                sx = _safe_float(self.tf_geo["Dust_Source_X_m"].value, ax * 0.5)
                sy = _safe_float(self.tf_geo["Dust_Source_Y_m"].value, ay * 0.5)
                new_w = max(0.2, min(ax, snap_val(abs(wx - sx) * 2.0, ax, ay)))
                new_h = max(0.2, min(ay, snap_val(abs(wy - sy) * 2.0, ax, ay)))
                dlg_sw.value = f"{new_w:g}"
                dlg_sh.value = f"{new_h:g}"
                lbl_grid_status.value = f"Ukuran Area Sumber: {new_w:g} x {new_h:g} m"
                _update_positions()
            else:
                set_pos(key, wx, wy)

        def on_pan_end(_e: ft.DragEndEvent) -> None:
            drag_state["key"] = None

        grid_canvas = ft.GestureDetector(
            mouse_cursor=ft.MouseCursor.MOVE,
            drag_interval=16,
            on_tap_down=on_tap_down,
            on_pan_start=on_pan_start,
            on_pan_update=on_pan_update,
            on_pan_end=on_pan_end,
            content=ft.Stack(
                width=grid_w,
                height=grid_h,
                controls=[
                    bg_layer,
                    grid_lines_layer,
                    area_box,
                    lbl_zero,
                    lbl_xmax,
                    lbl_ymax,
                    src_area_box,
                    src_resize_handle,
                    src_marker,
                    *unit_markers.values(),
                ],
            ),
        )

        def clamp_inside() -> None:
            ax, ay = get_area()
            defaults = {
                "Unit 01": (round(ax * 0.2, 2), round(ay * 0.2, 2)),
                "Unit 02": (round(ax * 0.8, 2), round(ay * 0.2, 2)),
                "Unit 03": (round(ax * 0.2, 2), round(ay * 0.8, 2)),
                "Unit 04": (round(ax * 0.8, 2), round(ay * 0.8, 2)),
            }
            sx = _safe_float(self.tf_geo["Dust_Source_X_m"].value, -1.0)
            sy = _safe_float(self.tf_geo["Dust_Source_Y_m"].value, -1.0)
            if not (0 <= sx <= ax and 0 <= sy <= ay):
                self.tf_geo["Dust_Source_X_m"].value = f"{round(ax * 0.5, 2):g}"
                self.tf_geo["Dust_Source_Y_m"].value = f"{round(ay * 0.5, 2):g}"
            for u, (dx, dy) in defaults.items():
                tx, ty = self.tf_units[u]
                ux = _safe_float(tx.value, -1.0)
                uy = _safe_float(ty.value, -1.0)
                if not (0 <= ux <= ax and 0 <= uy <= ay):
                    tx.value = f"{dx:g}"
                    ty.value = f"{dy:g}"
            _update_positions(refresh_lines=True)

        def toggle_pal(key: str) -> None:
            active_target["key"] = None if active_target["key"] == key else key
            if active_target["key"]:
                lbl_grid_status.value = f"Klik atau seret di grid untuk menempatkan {key}."
            _update_positions()

        dd_src_mode = ft.Dropdown(
            label="Bentuk Sumber",
            value=self.source_mode,
            dense=True,
            width=140,
            options=[ft.dropdown.Option("Titik"), ft.dropdown.Option("Area")],
            on_select=lambda e: _set_src_mode(e.control.value or "Titik"),
        )
        size_row = ft.Row(
            visible=self.source_mode == "Area",
            spacing=6,
            controls=[
                dlg_sw,
                dlg_sh,
                self._btn_secondary("Terapkan Ukuran", None, lambda _e: _update_positions()),
            ],
        )
        cb_snap = ft.Checkbox(
            label="Snap grid",
            value=self.snap_grid,
            on_change=lambda e: setattr(self, "snap_grid", bool(e.control.value)),
        )

        def _set_src_mode(val: str) -> None:
            self.source_mode = val
            if val == "Area":
                if _safe_float(dlg_sw.value, 0.0) <= 0:
                    dlg_sw.value = "1"
                if _safe_float(dlg_sh.value, 0.0) <= 0:
                    dlg_sh.value = "1"
                size_row.visible = True
            else:
                dlg_sw.value = "0"
                dlg_sh.value = "0"
                size_row.visible = False
            _update_positions()

        def _reset_defaults(_e=None) -> None:
            ax, ay = get_area()
            self.tf_geo["Dust_Source_X_m"].value = f"{round(ax * 0.5, 2):g}"
            self.tf_geo["Dust_Source_Y_m"].value = f"{round(ay * 0.5, 2):g}"
            for u, (dx, dy) in {
                "Unit 01": (round(ax * 0.2, 2), round(ay * 0.2, 2)),
                "Unit 02": (round(ax * 0.8, 2), round(ay * 0.2, 2)),
                "Unit 03": (round(ax * 0.2, 2), round(ay * 0.8, 2)),
                "Unit 04": (round(ax * 0.8, 2), round(ay * 0.8, 2)),
            }.items():
                self.tf_units[u][0].value = f"{dx:g}"
                self.tf_units[u][1].value = f"{dy:g}"
            _update_positions(refresh_lines=True)

        def _cancel_and_close(_e=None) -> None:
            self.source_mode = snap_source_mode
            self.snap_grid = snap_grid
            for k, val in snap_geo.items():
                self.tf_geo[k].value = val
            for u, (vx, vy) in snap_units.items():
                self.tf_units[u][0].value = vx
                self.tf_units[u][1].value = vy
            self.page.pop_dialog()
            self.page.update()

        clamp_inside()

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Atur Posisi Sensor & Sumber Debu (Grid Interaktif)", size=15, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                width=780,
                height=540,
                content=ft.Column(
                    spacing=8,
                    controls=[
                        ft.Row(
                            spacing=8,
                            controls=[
                                dlg_ax,
                                dlg_ay,
                                self._btn_secondary("Terapkan & Masuk Area", ft.Icons.FIT_SCREEN, lambda _e: clamp_inside()),
                                self._btn_secondary("Tata Default", ft.Icons.GRID_VIEW, _reset_defaults),
                                cb_snap,
                            ],
                        ),
                        ft.Row(spacing=8, controls=[dd_src_mode, size_row]),
                        ft.Row(spacing=12, vertical_alignment=ft.CrossAxisAlignment.START, controls=[pal_col, grid_canvas]),
                        lbl_grid_status,
                    ],
                ),
            ),
            actions=[
                self._btn_secondary("Batal / Keluar", ft.Icons.CLOSE, _cancel_and_close),
                self._btn_secondary("Simpan ke Excel", ft.Icons.SAVE, lambda _e: self.page.run_task(self._save_geo_async)),
                self._btn_primary("Selesai", ft.Icons.CHECK, lambda _e: (self.page.pop_dialog(), self.page.update())),
            ],
        )
        self.page.show_dialog(dlg)

    def _on_stat_change(self, _e=None) -> None:
        key = self.dd_stat.value or "median"
        for k, _, desc in STAT_CHOICES:
            if k == key:
                self.lbl_stat_hint.value = desc
                self.page.update()
                return

    async def _run_plot_async(self) -> None:
        wb = self.dd_workbook.value or ""
        if not wb:
            self._notify("Pilih workbook Excel terlebih dahulu.", error=True)
            return
        if not await self._save_geo_async():
            return
        try:
            gc = int((self.tf_grid_cells.value or "60").strip())
            cr = float((self.tf_core_radius.value or "1.0").strip())
            dr = (self.tf_decay_exp.value or "").strip()
            de = None if not dr else float(dr)
        except ValueError:
            self._notify("Periksa angka pada Opsi Lanjutan Model.", error=True)
            return

        stat = self.dd_stat.value or "median"
        win_m = int(self.dd_win.value or "0")
        opts = {
            "grid_cells": gc,
            "core_radius": cr,
            "decay_exponent": de,
            "exclude_units": [u for u, cb in self.cb_units.items() if not cb.value],
            "statistic": stat,
            "window_minutes": win_m,
            "generate_previews": True,
        }
        win_txt = f"per {win_m} menit" if win_m > 0 else "keseluruhan data"
        self._set_busy(True, f"Membuat peta kontur ({stat}, {win_txt})...")
        res = await asyncio.to_thread(runner.run_main_script, wb, opts)
        if not res.get("ok"):
            self._set_busy(False, "Pembuatan plot gagal.")
            self.last_log = res.get("error") or res.get("stderr") or ""
            self._notify(self.last_log[:220] or "Gagal menjalankan main.py.", error=True)
            return
        out_name = res.get("output_dir_name", "")
        self.last_log = res.get("stdout") or ""
        self._set_busy(False, f"SELESAI: hasil tersimpan di data/plot/{out_name}", done=True)
        self._notify(f"Plot selesai: data/plot/{out_name}")
        await self._refresh_all_async(preferred_wb=wb, preferred_plot=out_name)

    # ------------------------------------------------------------------ Preview Viewer

    def _discover_segments(self, plot_dir_name: str) -> list[tuple[str, str]]:
        folder = runner.PLOT_DIR / plot_dir_name
        if not folder.is_dir():
            return [("", "Keseluruhan")]
        svgs = sorted(p.stem for p in folder.glob("dust_map_2d*.svg"))
        segs: list[tuple[str, str]] = []
        for stem in svgs:
            suffix = stem[len("dust_map_2d"):]
            if not suffix:
                segs.append(("", "Keseluruhan"))
            else:
                parts = suffix.lstrip("_").split("_")
                if len(parts) == 3 and len(parts[1]) == 6 and len(parts[2]) == 6:
                    t1 = f"{parts[1][:2]}:{parts[1][2:4]}:{parts[1][4:]}"
                    t2 = f"{parts[2][:2]}:{parts[2][2:4]}:{parts[2][4:]}"
                    segs.append((suffix, f"Segmen {parts[0]} ({t1}-{t2})"))
                else:
                    segs.append((suffix, f"Segmen {suffix.lstrip('_')}"))
        return segs or [("", "Keseluruhan")]

    def _sync_segment_nav(self) -> None:
        is_line_plot = self.active_plot_tab == "dust_readings_3d_lines"
        has_multi = (not is_line_plot) and len(self.plot_segments) > 1
        self.dd_plot_seg.visible = has_multi
        self.btn_seg_prev.visible = has_multi
        self.btn_seg_next.visible = has_multi
        if has_multi:
            keys = [s for s, _ in self.plot_segments]
            cur = self.dd_plot_seg.value if self.dd_plot_seg.value in keys else keys[0]
            idx = keys.index(cur)
            self.btn_seg_prev.disabled = idx <= 0
            self.btn_seg_next.disabled = idx >= len(keys) - 1

    def _step_segment(self, delta: int) -> None:
        if self.active_plot_tab == "dust_readings_3d_lines" or len(self.plot_segments) <= 1:
            return
        keys = [s for s, _ in self.plot_segments]
        cur = self.dd_plot_seg.value if self.dd_plot_seg.value in keys else keys[0]
        new_idx = max(0, min(len(keys) - 1, keys.index(cur) + delta))
        if keys[new_idx] != self.dd_plot_seg.value:
            self.dd_plot_seg.value = keys[new_idx]
            self._sync_segment_nav()
            self._render_preview()

    def _load_plot_dir(self, plot_dir_name: str) -> None:
        self.plot_segments = self._discover_segments(plot_dir_name)
        self.dd_plot_seg.options = [ft.dropdown.Option(key=s, text=lbl) for s, lbl in self.plot_segments]
        self.dd_plot_seg.value = self.plot_segments[0][0]
        self._sync_segment_nav()
        self._render_preview()

    def _switch_plot_tab(self, key: str) -> None:
        self.active_plot_tab = key
        self.plot_tab_row.controls = [
            ft.FilledButton(content=title, style=ft.ButtonStyle(shape=BTN_SHAPE), on_click=lambda _e, k=k: self._switch_plot_tab(k))
            if k == self.active_plot_tab
            else ft.OutlinedButton(content=title, style=ft.ButtonStyle(shape=BTN_SHAPE), on_click=lambda _e, k=k: self._switch_plot_tab(k))
            for k, title in PLOT_TABS
        ]
        self._sync_segment_nav()
        self._render_preview()

    def _render_preview(self) -> None:
        plot_dir = self.dd_plot_dir.value or ""
        if not plot_dir:
            return
        suffix = "" if self.active_plot_tab == "dust_readings_3d_lines" else (self.dd_plot_seg.value or "")
        stem = f"{self.active_plot_tab}{suffix}"
        png_path = runner.PLOT_DIR / plot_dir / ".preview" / f"{stem}.png"
        svg_path = runner.PLOT_DIR / plot_dir / f"{stem}.svg"
        target = png_path if png_path.is_file() else (svg_path if svg_path.is_file() else None)
        if target is not None:
            self.preview_img_holder.content = ft.Image(src=str(target), fit=ft.BoxFit.CONTAIN)
        else:
            self.preview_img_holder.content = ft.Text(
                f"File {stem}.svg belum tersedia.\nKlik MULAI untuk membuat peta.",
                color=self.pal["muted"],
            )
        self.page.update()

    async def _zoom_preview_async(self, factor: float) -> None:
        await self.interactive_viewer.zoom(factor)

    async def _reset_preview_async(self) -> None:
        await self.interactive_viewer.reset(200)

    def _on_open_svg(self, _e=None) -> None:
        plot_dir = self.dd_plot_dir.value or ""
        if not plot_dir:
            return
        suffix = "" if self.active_plot_tab == "dust_readings_3d_lines" else (self.dd_plot_seg.value or "")
        svg_path = runner.PLOT_DIR / plot_dir / f"{self.active_plot_tab}{suffix}.svg"
        if svg_path.is_file():
            open_in_os(svg_path)
        else:
            self._notify(f"File {svg_path.name} tidak ditemukan.", error=True)

    def _on_open_plot_folder(self, _e=None) -> None:
        plot_dir = self.dd_plot_dir.value or ""
        open_in_os(runner.PLOT_DIR / plot_dir if plot_dir else runner.PLOT_DIR)

    def _open_log_dialog(self, _e=None) -> None:
        dlg = ft.AlertDialog(
            title=ft.Text("Log & Ringkasan Aktivitas", size=15, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                width=560,
                height=300,
                content=ft.Column([ft.Text(self.last_log, font_family="Consolas", size=11, selectable=True)], scroll=ft.ScrollMode.AUTO),
            ),
            actions=[self._btn_primary("Tutup", ft.Icons.CLOSE, lambda _e: self.page.pop_dialog())],
        )
        self.page.show_dialog(dlg)


async def main(page: ft.Page) -> None:
    app = OrbitFletApp(page)
    await app.start()


if __name__ == "__main__":
    ft.run(main)
