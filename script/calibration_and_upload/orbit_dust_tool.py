#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Orbit Dust Monitor Tool
Kalibrasi sensor, atur variabel firmware, dan upload ke Arduino - tanpa menyentuh kode.
Hanya memakai pustaka standar Python (3.8+). Mengurus arduino-cli sendiri.
"""
import datetime
import json
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import tarfile
import textwrap
import threading
import time
import urllib.request
import zipfile

VERSION = "1.0.0"

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _resolve_cal_root():
    """Locate script/calibration_and_upload in both normal Python and frozen .exe modes."""
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        for base in (exe_dir, os.path.dirname(exe_dir), os.getcwd()):
            cand = os.path.join(base, "script", "calibration_and_upload")
            if os.path.isdir(os.path.join(cand, "firmware")):
                return cand
    return os.path.dirname(os.path.abspath(__file__))


ROOT = _resolve_cal_root()
FW_DIR = os.path.join(ROOT, "firmware")
WORK_DIR = os.path.join(ROOT, "workspace")
OUT_DIR = os.path.join(ROOT, "output")
DATA_DIR = os.path.join(ROOT, "data")
LOG_DIR = os.path.join(ROOT, "logs")
TOOL_DIR = os.path.join(ROOT, ".orbit")
CAL_FILE = os.path.join(DATA_DIR, "calibration.json")
FACTORY_FILE = os.path.join(DATA_DIR, "factory_calibration.json")
SET_FILE = os.path.join(DATA_DIR, "settings.json")

SCRIPT_BANNER_FILE = os.path.join(os.path.dirname(ROOT), "banner.txt")
ROOT_BANNER_FILE = os.path.join(os.path.dirname(os.path.dirname(ROOT)), "banner.txt")
LOCAL_BANNER_FILE = os.path.join(ROOT, "banner.txt")


def _load_banner():
    for path in (SCRIPT_BANNER_FILE, ROOT_BANNER_FILE, LOCAL_BANNER_FILE):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read().strip("\n")
                if text.strip():
                    return text, "Orbit Agency Studio  |  fighisurya@gmail.com  |  +6282193216142"
        except Exception:
            pass
    return "", ""


BANNER, WATERMARK_SHORT = _load_banner()

BOARDS = [
    ("Arduino Uno", "arduino:avr:uno"),
    ("Arduino Nano (bootloader baru)", "arduino:avr:nano"),
    ("Arduino Nano (bootloader lama / klon CH340)", "arduino:avr:nano:cpu=atmega328old"),
]
DEFAULT_SETTINGS = {
    "fqbn": "arduino:avr:uno", "port": "", "last_unit": 1, "setup_done": False,
    "dust_sensitivity": 170.0, "output_interval_ms": 1000, "warmup_s": 180,
}
SATURATION_UG = 450.0     # di atas ini sensor mendekati batas atas (~500)
SENSOR_MAX_UG = 500.0
CAL_STALE_DAYS = 30
ROOM_PRESETS = [
    ("ac_clean", "Ruangan bersih ber-AC & tertutup", "perkiraan debu latar 8 ug/m3", 8.0),
    ("normal_room", "Ruangan biasa (rumah/kantor, ventilasi alami)", "perkiraan debu latar 22 ug/m3", 22.0),
    ("zero_hepa", "Nol relatif / kotak berfilter HEPA", "titik nol 0 ug/m3 (delta terhadap ruangan)", 0.0),
]

# ============================================================================
#  UI (ANSI, tanpa dependensi)
# ============================================================================
PAL = {
    "accent": (129, 140, 248), "cyan": (56, 189, 248), "green": (52, 211, 153),
    "amber": (251, 191, 36), "red": (251, 113, 133), "muted": (148, 163, 184),
    "white": (226, 232, 240), "violet": (167, 139, 250),
}
COLOR = bool((sys.stdout.isatty() and not os.environ.get("NO_COLOR")) or os.environ.get("ORBIT_FORCE_COLOR"))
INTERACTIVE = bool(sys.stdout.isatty() or os.environ.get("ORBIT_FORCE_COLOR"))
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


SAFE = bool(os.environ.get("ORBIT_SAFE")) or (
    os.name == "nt" and not (os.environ.get("WT_SESSION") or os.environ.get("TERM_PROGRAM")
                             or os.environ.get("ConEmuANSI") or os.environ.get("ORBIT_FANCY")))
_SAFE_MAP = {ord(k): v for k, v in {
    "✔": "√", "✖": "x", "▲": "!", "•": "*", "❯": ">", "◂": "<", "●": "o", "◉": "*",
    "╭": "┌", "╮": "┐", "╰": "└", "╯": "┘", "→": "->", "←": "<-", "…": "...",
    "⠋": "|", "⠙": "/", "⠹": "-", "⠸": "\\", "⠼": "|", "⠴": "/", "⠦": "-", "⠧": "\\", "⠇": "|", "⠏": "/",
    "▁": ".", "▂": ":", "▃": "-", "▄": "=", "▅": "+", "▆": "*", "▇": "#",
}.items()}


class _SafeOut(object):
    """Terjemahkan karakter yang tidak ada di font konsol Windows lama ke padanan sederhana."""

    def __init__(self, stream):
        self._s = stream

    def write(self, text):
        return self._s.write(text.translate(_SAFE_MAP))

    def __getattr__(self, name):
        return getattr(self._s, name)


def _enable_ansi():
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            for h in (-11, -12):
                hd = k.GetStdHandle(h)
                mode = ctypes.c_uint32()
                if k.GetConsoleMode(hd, ctypes.byref(mode)):
                    k.SetConsoleMode(hd, mode.value | 0x0004)
        except Exception:
            pass
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if SAFE and not isinstance(sys.stdout, _SafeOut):
        sys.stdout = _SafeOut(sys.stdout)


def paint(text, color="white", bold=False, dim=False):
    if not COLOR:
        return text
    r, g, b = PAL[color] if isinstance(color, str) else color
    pre = ("\x1b[1m" if bold else "") + ("\x1b[2m" if dim else "") + f"\x1b[38;2;{r};{g};{b}m"
    return f"{pre}{text}\x1b[0m"


def vlen(s):
    return len(ANSI_RE.sub("", s))


def term_size():
    c, r = shutil.get_terminal_size((80, 30))
    return c, r


def width():
    return max(60, min(term_size()[0] - 2, 84))


def lerp(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def banner_lines():
    if not BANNER:
        return []
    lines = BANNER.split("\n")
    w = max(len(x) for x in lines)
    out = []
    for r, line in enumerate(lines):
        row = ""
        for c, ch in enumerate(line):
            if ch == " ":
                row += ch
            else:
                t = (c / max(w, 1)) * 0.75 + (r / max(len(lines), 1)) * 0.25
                row += paint(ch, lerp(PAL["accent"], PAL["cyan"], t))
        out.append(row)
    return out


def clear():
    if INTERACTIVE:
        sys.stdout.write("\x1b[2J\x1b[H")
        sys.stdout.flush()


def clip(s, n):
    """Potong string berwarna ke n karakter terlihat (tanpa merusak kode ANSI)."""
    out, vis, i = "", 0, 0
    while i < len(s) and vis < n:
        m = ANSI_RE.match(s, i)
        if m:
            out += m.group(0)
            i = m.end()
            continue
        out += s[i]
        vis += 1
        i += 1
    return out + ("\x1b[0m" if COLOR else "")


def box(rows, title="", color="accent", w=None):
    w = w or width()
    inner = w - 4
    t = f" {title} " if title else ""
    top = paint("╭─", color) + paint(t, "white", bold=True) + paint("─" * (w - 3 - len(t)) + "╮", color)
    out = [top]
    for row in rows:
        for seg in str(row).split("\n"):
            if vlen(seg) > inner:
                seg = clip(seg, inner)
            out.append(paint("│", color) + " " + seg + " " * max(inner - vlen(seg), 0) + " " + paint("│", color))
    out.append(paint("╰" + "─" * (w - 2) + "╯", color))
    return "\n".join(out)


def wrap(text, indent=0):
    return "\n".join(textwrap.fill(p, width() - 4 - indent, initial_indent="  ",
                                   subsequent_indent="  " + " " * indent) for p in text.split("\n"))


def _emit(sym, msg, color):
    lines = textwrap.wrap(msg, max(width() - 6, 20)) or [""]
    print(f"  {sym} {paint(lines[0], color)}")
    for extra in lines[1:]:
        print("    " + paint(extra, color))


def ok(msg):
    print(f"  {paint('✔', 'green', bold=True)} {msg}")


def warn(msg):
    _emit(paint("▲", "amber", bold=True), msg, "amber")


def fail(msg):
    _emit(paint("✖", "red", bold=True), msg, "red")


def info(msg):
    print(f"  {paint('•', 'accent')} {msg}")


def hint(msg):
    for line in textwrap.wrap(msg, max(width() - 4, 20)) or [""]:
        print("  " + paint(line, "muted"))


def short_header(title):
    clear()
    print()
    brand = paint("◉ ORBIT", "accent", bold=True) + paint("  Dust Sandblasting Monitoring", "white") if BANNER else paint("◉ Dust Sandblasting Monitoring", "accent", bold=True)
    print("  " + brand + paint(f"   v{VERSION}", "muted"))
    if WATERMARK_SHORT:
        print("  " + paint(WATERMARK_SHORT, "muted", dim=True))
    print("  " + paint("─" * (width() - 2), "muted", dim=True))
    print("  " + paint(title.upper(), "cyan", bold=True))
    print()


def full_header(subtitle=""):
    if not BANNER or term_size()[0] < 82:
        short_header("Menu utama")
        if subtitle:
            print("  " + subtitle)
            print()
        return
    clear()
    print()
    for ln in banner_lines():
        print("  " + ln)
    print()
    if subtitle:
        print("  " + subtitle)
        print()


def ask(prompt, default=None):
    d = f" [{default}]" if default not in (None, "") else ""
    try:
        v = input(f"  {paint('❯', 'accent', bold=True)} {prompt}{paint(d, 'muted')} ").strip()
    except EOFError:
        raise KeyboardInterrupt
    return v if v else (default if default is not None else "")


def confirm(prompt, default=True):
    d = "Y/n" if default else "y/N"
    while True:
        v = ask(f"{prompt} ({d})", "").lower()
        if not v:
            return default
        if v in ("y", "ya", "yes", "o"):
            return True
        if v in ("n", "t", "tidak", "no"):
            return False


def _read_key():
    """Baca satu tombol (mendukung panah/escape sequence) di Windows dan POSIX."""
    if os.name == "nt":
        try:
            import msvcrt
        except Exception:
            return None
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            ch2 = msvcrt.getwch()
            return {"H": "\x1b[A", "P": "\x1b[B", "K": "\x1b[D", "M": "\x1b[C"}.get(ch2, "")
        return ch
    try:
        import select as _sel
        import termios as _termios
        import tty as _tty
    except Exception:
        return None
    fd = sys.stdin.fileno()
    old = _termios.tcgetattr(fd)
    try:
        _tty.setraw(fd)
        # Pakai os.read (bukan sys.stdin.read) agar tidak bentrok dengan buffer Python,
        # yang membuat select() salah mengira sequence panah sebagai Esc tunggal.
        ch = os.read(fd, 1)
        if not ch:
            return None
        if ch == b"\x1b":
            # escape sequence (arrow keys, dll.)
            if _sel.select([fd], [], [], 0.15)[0]:
                ch2 = os.read(fd, 1)
                if ch2 == b"[":
                    seq = b""
                    while _sel.select([fd], [], [], 0.15)[0]:
                        c = os.read(fd, 1)
                        if not c:
                            break
                        seq += c
                        if c[:1].isalpha() or c == b"~":
                            break
                    return "\x1b[" + seq.decode("latin-1", "ignore")
                if ch2 == b"O":
                    # beberapa terminal mengirim SS3 (ESC O A/B/C/D)
                    if _sel.select([fd], [], [], 0.15)[0]:
                        c = os.read(fd, 1)
                        return "\x1bO" + c.decode("latin-1", "ignore")
                    return "\x1bO"
                return "\x1b" + ch2.decode("latin-1", "ignore")
            return "\x1b"
        # decode tombol biasa (ASCII: digit, enter, backspace, ctrl-c, dll.)
        try:
            return ch.decode("utf-8")
        except Exception:
            return ch.decode("latin-1", "ignore")
    finally:
        _termios.tcsetattr(fd, _termios.TCSADRAIN, old)


def _choose_interactive(title, options, default=1, allow_back=False, back_label="Kembali"):
    """Selector interaktif: panah atas/bawah + Enter, atau ketik nomor manual."""
    total = len(options)
    if total == 0:
        return -1
    idx = max(0, min(total - 1, default - 1))
    typed = ""  # buffer ketikan angka manual
    # hitung jumlah baris yang dirender agar bisa di-redraw
    def render_lines():
        lines = []
        lines.append("  " + paint(title, "white", bold=True))
        for i, (label, detail) in enumerate(options, 1):
            cur = (i - 1) == idx
            pointer = paint("❯", "accent", bold=True) if cur else " "
            num = paint(str(i), "accent", bold=True)
            if cur:
                label_txt = paint(label, "white", bold=True)
            else:
                label_txt = label
            lines.append(f"  {pointer} {num}  {label_txt}")
            if detail:
                lines.append(f"      {paint(detail, 'muted')}")
        if allow_back:
            back_cur = idx == total  # posisi virtual "kembali"
            pointer = paint("❯", "accent", bold=True) if back_cur else " "
            num = paint("0", "accent", bold=True)
            lbl = paint(back_label, "muted")
            lines.append(f"  {pointer} {num}  {lbl}")
        hint = "↑/↓ pilih • Enter konfirmasi • ketik nomor lalu Enter"
        if typed:
            hint = f"nomor: {typed}  (Enter konfirmasi • Backspace hapus)"
        lines.append("")
        lines.append("  " + paint(hint, "muted", dim=True))
        return lines

    def draw(lines, prev_count):
        # kembalikan kursor ke atas sebanyak baris sebelumnya lalu gambar ulang
        out = ""
        if prev_count > 0:
            out += f"\x1b[{prev_count}A"
        for ln in lines:
            out += "\x1b[2K" + ln + "\n"
        # hapus sisa baris bila render baru lebih pendek
        if prev_count > len(lines):
            for _ in range(prev_count - len(lines)):
                out += "\x1b[2K\n"
            # naik lagi ke posisi akhir render baru
            out += f"\x1b[{prev_count - len(lines)}A"
        sys.stdout.write(out)
        sys.stdout.flush()
        return len(lines)

    # sembunyikan kursor selama memilih
    sys.stdout.write("\x1b[?25l")
    sys.stdout.flush()
    prev = 0
    try:
        prev = draw(render_lines(), 0)
        while True:
            key = _read_key()
            if key is None:
                # gagal baca raw key: fallback
                return None
            if key in ("\r", "\n"):
                if typed:
                    if typed.isdigit():
                        n = int(typed)
                        if allow_back and n == 0:
                            return -1
                        if 1 <= n <= total:
                            return n - 1
                    # nomor tidak valid, reset buffer
                    typed = ""
                    prev = draw(render_lines(), prev)
                    continue
                # Enter pada pilihan saat ini
                if allow_back and idx == total:
                    return -1
                return idx
            elif key in ("\x1b[A", "\x1bOA"):  # up
                typed = ""
                max_idx = total if allow_back else total - 1
                idx = (idx - 1) % (max_idx + 1)
                prev = draw(render_lines(), prev)
            elif key in ("\x1b[B", "\x1bOB"):  # down
                typed = ""
                max_idx = total if allow_back else total - 1
                idx = (idx + 1) % (max_idx + 1)
                prev = draw(render_lines(), prev)
            elif key == "\x03":  # Ctrl-C
                raise KeyboardInterrupt
            elif key == "\x1b":  # Esc: kembali bila ada opsi kembali, selain itu abaikan
                if allow_back:
                    return -1
                typed = ""
                prev = draw(render_lines(), prev)
            elif key in ("\x7f", "\x08"):  # backspace
                if typed:
                    typed = typed[:-1]
                    prev = draw(render_lines(), prev)
            elif key.isdigit():
                typed += key
                # lompat langsung kalau angka sudah pasti (satu digit & dalam range & tidak mungkin digit ke-2)
                # tapi biarkan multi-digit juga; untuk aman tunggu Enter kecuali angka 0 (back) satu digit
                if typed.isdigit():
                    n = int(typed)
                    # highlight sementara pilihan yang cocok
                    if 1 <= n <= total:
                        idx = n - 1
                    elif allow_back and n == 0:
                        idx = total
                prev = draw(render_lines(), prev)
            elif key.lower() == "q" and allow_back and not typed:
                return -1
            # abaikan tombol lain
    finally:
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()


def _can_read_key():
    if not (INTERACTIVE and sys.stdin.isatty()):
        return False
    if os.name == "nt":
        try:
            import msvcrt  # noqa: F401
            return bool(os.environ.get("WT_SESSION") or os.environ.get("TERM_PROGRAM")
                        or os.environ.get("ConEmuANSI") or os.environ.get("ORBIT_FANCY"))
        except Exception:
            return False
    try:
        import select, termios, tty  # noqa: F401
        return True
    except Exception:
        return False


def choose(title, options, default=1, allow_back=False, back_label="Kembali"):
    """options: list of (label, detail). Returns 0-based index, or -1 for back.
    Mendukung panah atas/bawah + Enter, dan tetap bisa ketik nomor manual."""
    if _can_read_key():
        try:
            res = _choose_interactive(title, options, default, allow_back, back_label)
            if res is not None:
                return res
        except Exception:
            # fallback ke mode teks di bawah
            pass

    # fallback: mode ketik nomor (seperti sebelumnya)
    print("  " + paint(title, "white", bold=True))
    for i, (label, detail) in enumerate(options, 1):
        star = paint(" ◂", "accent") if i == default else ""
        print(f"   {paint(str(i), 'accent', bold=True)}  {label}{star}")
        if detail:
            print(f"      {paint(detail, 'muted')}")
    if allow_back:
        print(f"   {paint('0', 'accent', bold=True)}  {paint(back_label, 'muted')}")
    print()
    while True:
        v = ask("Pilih nomor", str(default))
        if v.isdigit():
            n = int(v)
            if allow_back and n == 0:
                return -1
            if 1 <= n <= len(options):
                return n - 1
        warn("Masukkan nomor yang tersedia.")


def pause(msg="Tekan Enter untuk lanjut"):
    ask(paint(msg, "muted"))


def bar(frac, w=30, color="accent"):
    frac = max(0.0, min(1.0, frac))
    n = int(round(frac * w))
    return paint("█" * n, color) + paint("░" * (w - n), "muted", dim=True)


def gauge(value, vmax=SENSOR_MAX_UG, w=40):
    frac = value / vmax
    color = "green" if frac < 0.35 else "amber" if frac < 0.7 else "red"
    return bar(frac, w, color)


def spark(values, w=40):
    if not values:
        return ""
    vals = values[-w:]
    lo, hi = min(vals), max(vals)
    span = max(hi - lo, 1e-9)
    ch = "▁▂▃▄▅▆▇█"
    return paint("".join(ch[min(7, int((v - lo) / span * 7.999))] for v in vals), "cyan")


class Spinner:
    FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, msg):
        self.msg, self.detail, self.good = msg, "", True
        self._stop = threading.Event()
        self._t = None

    def __enter__(self):
        if INTERACTIVE:
            self._t = threading.Thread(target=self._run, daemon=True)
            self._t.start()
        else:
            print(f"  … {self.msg}")
        return self

    def update(self, detail):
        self.detail = detail

    def _run(self):
        i = 0
        while not self._stop.is_set():
            room = max(width() - len(self.msg) - 8, 10)
            det = self.detail.strip()[:room]
            sys.stdout.write("\r\x1b[2K  " + paint(self.FRAMES[i % 10], "accent", bold=True) + " " + self.msg
                             + (paint("  " + det, "muted", dim=True) if det else ""))
            sys.stdout.flush()
            i += 1
            time.sleep(0.08)

    def __exit__(self, et, ev, tb):
        self._stop.set()
        if self._t:
            self._t.join()
            sys.stdout.write("\r\x1b[2K")
        good = self.good and et is None
        (ok if good else fail)(self.msg)
        return False


# ============================================================================
#  Penyimpanan
# ============================================================================
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(load_json(SET_FILE, {}))
    return s


def save_settings(s):
    save_json(SET_FILE, s)


def user_cal():
    return load_json(CAL_FILE, {})


def effective_cal(unit):
    """Kalibrasi hasil pengguna, kalau tidak ada pakai bawaan Orbit, kalau tidak ada None."""
    u = user_cal().get(str(unit))
    if u:
        return dict(u, source="user")
    f = load_json(FACTORY_FILE, {})
    fu = (f.get("units") or {}).get(str(unit))
    if fu:
        return dict(fu, source="factory", date=f.get("date", "?"))
    return None


def log(text):
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "orbit_tool.log"), "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {text}\n")
    except Exception:
        pass


# ============================================================================
#  arduino-cli
# ============================================================================
def cli_path():
    env = os.environ.get("ORBIT_ARDUINO_CLI")
    if env and os.path.exists(env):
        return env
    exe = "arduino-cli.exe" if os.name == "nt" else "arduino-cli"
    local = os.path.join(TOOL_DIR, "bin", exe)
    if os.path.exists(local):
        return local
    return shutil.which("arduino-cli")


def cli_env():
    env = dict(os.environ)
    env["ARDUINO_DIRECTORIES_DATA"] = os.path.join(TOOL_DIR, "data")
    env["ARDUINO_DIRECTORIES_USER"] = os.path.join(TOOL_DIR, "user")
    env["ARDUINO_DIRECTORIES_DOWNLOADS"] = os.path.join(TOOL_DIR, "downloads")
    env["ARDUINO_UPDATER_ENABLE_NOTIFICATION"] = "false"
    # Jangan set ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS ke string kosong:
    # arduino-cli 1.2.2 menafsirkannya sebagai URL "" (Invalid index URL).
    env.pop("ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS", None)
    # Timeout unduhan default arduino-cli bisa terlalu pendek untuk koneksi lambat
    # (paket arduino:avr ~36MB); beri waktu lebih longgar.
    env.setdefault("ARDUINO_NETWORK_CONNECTION_TIMEOUT", "600s")
    return env


def cli_download_url():
    sysname, mach = platform.system(), platform.machine().lower()
    if sysname == "Windows":
        return "https://downloads.arduino.cc/arduino-cli/arduino-cli_latest_Windows_64bit.zip", "zip"
    if sysname == "Darwin":
        name = "macOS_ARM64" if "arm" in mach else "macOS_64bit"
    else:
        name = {"x86_64": "Linux_64bit", "amd64": "Linux_64bit", "aarch64": "Linux_ARM64",
                "arm64": "Linux_ARM64", "armv7l": "Linux_ARMv7", "i686": "Linux_32bit",
                "i386": "Linux_32bit"}.get(mach)
        if not name:
            raise RuntimeError(f"Arsitektur {mach} belum didukung installer otomatis.")
    return f"https://downloads.arduino.cc/arduino-cli/arduino-cli_latest_{name}.tar.gz", "tar.gz"


def download(url, dest, label):
    req = urllib.request.Request(url, headers={"User-Agent": "OrbitDustTool/" + VERSION})
    with urllib.request.urlopen(req, timeout=40) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got, t0 = 0, time.time()
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if INTERACTIVE:
                frac = got / total if total else 0
                sp = got / max(time.time() - t0, 0.01) / 1024
                sys.stdout.write(f"\r\x1b[2K  {label} {bar(frac, 28)} {frac * 100:5.1f}%  {sp:6.0f} KB/s")
                sys.stdout.flush()
    if INTERACTIVE:
        sys.stdout.write("\r\x1b[2K")


def install_cli():
    url, kind = cli_download_url()
    os.makedirs(os.path.join(TOOL_DIR, "bin"), exist_ok=True)
    os.makedirs(os.path.join(TOOL_DIR, "downloads"), exist_ok=True)
    arc = os.path.join(TOOL_DIR, "downloads", "arduino-cli." + kind)
    info("Mengunduh arduino-cli (alat resmi Arduino)…")
    download(url, arc, "arduino-cli")
    exe = "arduino-cli.exe" if os.name == "nt" else "arduino-cli"
    dest = os.path.join(TOOL_DIR, "bin", exe)
    if kind == "zip":
        with zipfile.ZipFile(arc) as z:
            with z.open(exe) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
    else:
        with tarfile.open(arc) as t:
            m = t.getmember("arduino-cli")
            with t.extractfile(m) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
    os.chmod(dest, 0o755)
    os.remove(arc)
    ok("arduino-cli terpasang")


def run_cli(args, msg=None, spin=True):
    """Jalankan arduino-cli. Mengembalikan (returncode, output)."""
    exe = cli_path()
    if not exe:
        return 127, "arduino-cli belum terpasang"
    cmd = [exe] + args
    log("RUN " + " ".join(cmd))
    kw = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=cli_env(), cwd=ROOT,
              universal_newlines=True, encoding="utf-8", errors="replace")
    lines = []
    if spin and msg:
        sp = Spinner(msg)
        with sp:
            p = subprocess.Popen(cmd, **kw)
            try:
                for line in p.stdout:
                    line = line.rstrip()
                    lines.append(line)
                    if line.strip():
                        sp.update(line)
                rc = p.wait()
            except BaseException:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=3)
                    except Exception:
                        p.kill()
                raise
            sp.good = rc == 0
    else:
        p = subprocess.Popen(cmd, **kw)
        try:
            out, _ = p.communicate()
        except BaseException:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except Exception:
                    p.kill()
            raise
        lines = out.splitlines()
        rc = p.returncode
    text = "\n".join(lines)
    log(f"rc={rc}\n{text[-3000:]}")
    return rc, text


def error_box(title, output, tips=()):
    tail = [l for l in output.splitlines() if l.strip()][-14:]
    rows = [paint(l[:width() - 6], "red") for l in tail] or [paint("(tidak ada keluaran)", "muted")]
    print(box(rows, title, "red"))
    for t in tips:
        warn(t)


def diagnose(output):
    o = output.lower()
    tips = []
    if "permission denied" in o and ("tty" in o or "port" in o):
        tips.append("Linux: tambahkan akun Anda ke grup 'dialout' → sudo usermod -aG dialout $USER, lalu logout/login ulang.")
    if "access is denied" in o or "could not open port" in o or "resource busy" in o or "device or resource busy" in o:
        tips.append("Port sedang dipakai program lain (Serial Monitor Arduino IDE, PuTTY, dll). Tutup lalu coba lagi.")
    if "not in sync" in o or "stk500" in o or "programmer is not responding" in o:
        tips.append("Arduino tidak merespons. Cek jenis papan di Pengaturan (Nano klon biasanya 'bootloader lama'), cabut-colok kabel USB.")
    if "no such file or directory" in o and "sd.h" in o:
        tips.append("Library SD belum ada.")
    if "no device found" in o or "can't open device" in o:
        tips.append("Papan tidak terdeteksi. Coba kabel USB lain (harus kabel data, bukan kabel charger saja).")
    return tips


# ---- Persiapan -----------------------------------------------------------------
def do_setup(interactive=True):
    short_header("Persiapan")
    print(wrap("Langkah ini memasang alat yang dibutuhkan untuk mengunggah program ke Arduino. "
               "Hanya perlu dilakukan sekali dan membutuhkan internet."))
    print()
    if not cli_path():
        try:
            install_cli()
        except Exception as e:
            fail(f"Gagal mengunduh arduino-cli: {e}")
            hint("Cek koneksi internet, atau pasang arduino-cli manual lalu letakkan di PATH.")
            return False
    else:
        ok(f"arduino-cli ditemukan  {paint(cli_path(), 'muted')}")
    rc, out = run_cli(["version"], spin=False)
    m = re.search(r"Version:\s*([\w.\-]+)", out)
    if m:
        ok(f"arduino-cli versi {m.group(1)}")
    steps = [
        (["core", "update-index"], "Memperbarui daftar papan"),
        (["core", "install", "arduino:avr"], "Memasang paket Arduino AVR (pertama kali agak lama)"),
        (["lib", "install", "RTClib"], "Memasang library RTClib (jam RTC)"),
        (["lib", "install", "SD"], "Memasang library SD (kartu memori)"),
    ]
    for args, msg in steps:
        rc, out = run_cli(args, msg)
        if rc != 0:
            error_box("Gagal", out, ["Pastikan internet aktif lalu jalankan Persiapan lagi."])
            return False
    if platform.system() == "Linux":
        try:
            groups = subprocess.run(["id", "-nG"], stdout=subprocess.PIPE, universal_newlines=True).stdout.split()
            if not ({"dialout", "uucp"} & set(groups)):
                warn("Akun Anda belum masuk grup 'dialout' - upload bisa ditolak.")
                hint("Jalankan: sudo usermod -aG dialout $USER   lalu logout dan login lagi.")
        except Exception:
            pass
    s = settings()
    s["setup_done"] = True
    save_settings(s)
    print()
    print(box([paint("Persiapan selesai. Anda siap kalibrasi dan upload.", "green", bold=True)], "Selesai", "green"))
    if interactive:
        print()
        pause()
    return True


def ensure_setup():
    if cli_path() and settings().get("setup_done"):
        return True
    return do_setup(interactive=False)


# ---- Port & papan -----------------------------------------------------------------
ARDUINO_VIDS = {"0x2341", "0x2A03", "0x1A86", "0x0403", "0x10C4", "0x1B4F"}


def parse_ports(js):
    try:
        data = json.loads(js)
    except Exception:
        return []
    items = data.get("detected_ports", []) if isinstance(data, dict) else data
    ports = []
    for it in items or []:
        p = it.get("port") or {}
        if p.get("protocol", "serial") != "serial":
            continue
        addr = p.get("address")
        if not addr:
            continue
        boards = [b.get("name", "") for b in (it.get("matching_boards") or it.get("boards") or [])]
        vid = str((p.get("properties") or {}).get("vid", "")).upper().replace("0X", "0x")
        likely = bool(boards) or vid in {v.upper().replace("0X", "0x") for v in ARDUINO_VIDS}
        ports.append({"address": addr, "boards": boards, "vid": vid, "likely": likely})
    real = [p for p in ports if not p["address"].startswith("/dev/ttyS")]
    ports = real or ports
    ports.sort(key=lambda p: (not p["likely"], p["address"]))
    return ports


def pick_port(force_menu=False):
    s = settings()
    while True:
        rc, out = run_cli(["board", "list", "--format", "json"], spin=False)
        ports = parse_ports(out) if rc == 0 else []
        likely = [p for p in ports if p["likely"]]
        if not force_menu and len(likely) == 1:
            ok(f"Arduino terdeteksi di {paint(likely[0]['address'], 'cyan', bold=True)}"
               + (f"  ({likely[0]['boards'][0]})" if likely[0]["boards"] else ""))
            s["port"] = likely[0]["address"]
            save_settings(s)
            return s["port"]
        if ports:
            opts = [(p["address"] + (paint("  ← Arduino", "green") if p["likely"] else ""),
                     ", ".join(p["boards"]) or "perangkat serial") for p in ports]
            opts.append(("Ketik nama port manual", ""))
            opts.append(("Cari ulang", ""))
            i = choose("Pilih port Arduino", opts, default=1)
            if i == len(ports):
                v = ask("Nama port (contoh COM3 atau /dev/ttyUSB0)")
                if v:
                    s["port"] = v
                    save_settings(s)
                    return v
            elif i == len(ports) + 1:
                continue
            else:
                s["port"] = ports[i]["address"]
                save_settings(s)
                return s["port"]
        else:
            fail("Arduino tidak terdeteksi.")
            for t in ("Colok kabel USB ke Arduino dan komputer.",
                      "Pakai kabel USB data (kabel charger saja tidak bisa).",
                      "Windows: klon Arduino/Nano biasanya butuh driver CH340.",
                      "Linux: pastikan akun masuk grup 'dialout'."):
                hint("- " + t)
            print()
            c = choose("Apa yang ingin dilakukan?", [("Cari ulang", ""), ("Ketik port manual", ""), ("Batal", "")])
            if c == 0:
                continue
            if c == 1:
                v = ask("Nama port (contoh COM3 atau /dev/ttyUSB0)")
                if v:
                    s["port"] = v
                    save_settings(s)
                    return v
            return None


def pick_board():
    s = settings()
    cur = [i for i, (_, f) in enumerate(BOARDS) if f == s["fqbn"]]
    i = choose("Jenis papan Arduino", [(n, f) for n, f in BOARDS], default=(cur[0] + 1 if cur else 1))
    s["fqbn"] = BOARDS[i][1]
    save_settings(s)
    return s["fqbn"]


# ============================================================================
#  Patch firmware
# ============================================================================
class PatchError(Exception):
    pass


def _sub1(pattern, repl, text, what, flags=0):
    new, n = re.subn(pattern, repl, text, count=1, flags=flags)
    if n != 1:
        raise PatchError(f"Bagian '{what}' tidak ditemukan di main.ino - versi firmware berbeda dari yang diharapkan.")
    return new


def effective_zero_voltage(cal, sensitivity=170.0):
    """Hitung tegangan nol (Voc) dari tegangan terukur & perkiraan debu ruangan."""
    ambient = float(cal.get("ambient_ug", 0.0) or 0.0)
    if "measured_voltage" in cal:
        raw_v = float(cal["measured_voltage"])
        return round(max(0.0, raw_v - ambient / float(sensitivity)), 4)
    return round(float(cal["voltage"]), 4)


def build_cal_arrays(cal_by_unit, sensitivity=170.0):
    volts, flags = [], []
    for u in range(1, 5):
        c = cal_by_unit.get(u)
        if c:
            amb = float(c.get("ambient_ug", 0.0) or 0.0)
            amb_note = f", room ~{amb:g} ug/m3" if amb > 0 else ""
            note = f"median ADC {c['median_adc']}{amb_note}, calibrated {c['date']}."
            volts.append((effective_zero_voltage(c, sensitivity), note))
            flags.append(True)
        else:
            volts.append((0.0, "belum dikalibrasi."))
            flags.append(False)
    lines = []
    for i, (v, note) in enumerate(volts):
        lines.append(f"  {v:.4f}{',' if i < 3 else ' '}     // Unit {i + 1:02d}: {note}")
    return ("const float sensorZeroVoltages[] = {\n" + "\n".join(lines) + "\n};",
            "const bool sensorCalibratedByUnit[] = {" + ", ".join("true" if f else "false" for f in flags) + "};")


def patch_main(src, unit, cal_by_unit, sensitivity, interval_ms, stamp):
    block, flags = build_cal_arrays(cal_by_unit, sensitivity)
    src = _sub1(r"(const\s+uint8_t\s+monitorUnitId\s*=\s*)\d+(\s*;)",
                lambda m: f"{m.group(1)}{unit}{m.group(2)}", src, "monitorUnitId")
    src = _sub1(r"const\s+float\s+sensorZeroVoltages\[\]\s*=\s*\{.*?\};", lambda m: block, src,
                "sensorZeroVoltages", re.S)
    src = _sub1(r"const\s+bool\s+sensorCalibratedByUnit\[\]\s*=\s*\{[^}]*\};", lambda m: flags, src,
                "sensorCalibratedByUnit")
    src = _sub1(r"(const\s+float\s+dustSensitivity\s*=\s*)[0-9.]+(\s*;)",
                lambda m: f"{m.group(1)}{float(sensitivity):.1f}{m.group(2)}", src, "dustSensitivity")
    src = _sub1(r"(const\s+unsigned\s+long\s+outputInterval\s*=\s*)\d+(\s*;)",
                lambda m: f"{m.group(1)}{int(interval_ms)}{m.group(2)}", src, "outputInterval")
    mark = BANNER.replace("*/", "* /")
    banner_hdr = ("/*\n" + mark + "\n*/\n") if mark else ""
    head = (banner_hdr
            + f"// ORBIT-BUILD unit={unit:02d} time={stamp} tool={VERSION}\n"
            + "// File ini dihasilkan otomatis oleh Orbit Dust Monitor Tool. Ubah lewat tool, bukan manual.\n\n")
    return head + src


def patch_calibration(src, warmup_s):
    return _sub1(r"(const\s+unsigned\s+long\s+warmupSeconds\s*=\s*)\d+(\s*;)",
                 lambda m: f"{m.group(1)}{int(warmup_s)}{m.group(2)}", src, "warmupSeconds")


def prepare_sketch(name, transform):
    """Salin firmware/<name> ke workspace/<name> dan terapkan transform ke <name>.ino."""
    srcdir = os.path.join(FW_DIR, name)
    dst = os.path.join(WORK_DIR, name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(srcdir, dst)
    ino = os.path.join(dst, name + ".ino")
    with open(ino, encoding="utf-8") as f:
        text = f.read()
    new = transform(text)
    with open(ino, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    return dst


# ============================================================================
#  Compile & upload
# ============================================================================
def compile_and_upload(sketch_dir, fqbn, port, label):
    build = os.path.join(WORK_DIR, "build_" + os.path.basename(sketch_dir))
    args = ["compile", "--fqbn", fqbn, "--clean", "--warnings", "none", "--build-path", build, sketch_dir]
    rc, out = run_cli(args, f"Mengompilasi {label}")
    if rc != 0 and re.search(r"SD\.h", out):
        rc2, _ = run_cli(["lib", "install", "SD"], "Memasang library SD")
        if rc2 == 0:
            rc, out = run_cli(args, f"Mengompilasi ulang {label}")
    if rc != 0:
        error_box("Kompilasi gagal", out, diagnose(out))
        return False
    m = re.search(r"Sketch uses (\d+) bytes.*?\((\d+)%\)", out, re.S)
    if m:
        hint(f"Ukuran program: {m.group(1)} byte ({m.group(2)}% dari memori flash)")
    rc, out = run_cli(["upload", "-p", port, "--fqbn", fqbn, "--input-dir", build, sketch_dir],
                      f"Mengunggah {label} ke Arduino")
    if rc != 0:
        error_box("Upload gagal", out, diagnose(out))
        return False
    return True


# ============================================================================
#  Monitor serial (lewat arduino-cli monitor)
# ============================================================================
class SerialStream:
    def __init__(self, port, fqbn):
        self.q = queue.Queue()
        self.p = None
        self.port, self.fqbn = port, fqbn

    def open(self):
        exe = cli_path()
        cmd = [exe, "monitor", "-p", self.port, "-b", self.fqbn, "-c", "baudrate=9600", "--quiet"]
        for _ in range(6):
            q = queue.Queue()
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 env=cli_env(), cwd=ROOT, universal_newlines=True, encoding="utf-8",
                                 errors="replace")
            threading.Thread(target=self._reader, args=(p, q), daemon=True).start()
            time.sleep(1.5)
            if p.poll() is None:
                self.p = p
                self.q = q
                return True
            time.sleep(1.0)
        return False

    def _reader(self, proc, target_q):
        try:
            for line in proc.stdout:
                target_q.put(line.rstrip("\r\n"))
        finally:
            target_q.put(None)

    def lines(self, timeout):
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                raise TimeoutError
            try:
                ln = self.q.get(timeout=min(left, 0.5))
            except queue.Empty:
                continue
            if ln is None:
                raise ConnectionError("Koneksi serial terputus")
            yield ln

    def close(self):
        try:
            if self.p and self.p.poll() is None:
                self.p.terminate()
                self.p.wait(timeout=3)
        except Exception:
            try:
                self.p.kill()
            except Exception:
                pass


# ============================================================================
#  Kalibrasi
# ============================================================================
def choose_unit(title="Unit monitor yang sedang tersambung"):
    s = settings()
    uc = user_cal()
    opts = []
    for u in range(1, 5):
        if str(u) in uc:
            st = paint(f"dikalibrasi {uc[str(u)]['date']}", "green")
        elif effective_cal(u):
            st = paint("pakai kalibrasi bawaan Orbit", "amber")
        else:
            st = paint("belum dikalibrasi", "red")
        opts.append((f"Unit {u:02d}", st))
    i = choose(title, opts, default=int(s.get("last_unit", 1)))
    s["last_unit"] = i + 1
    save_settings(s)
    return i + 1


def evaluate(samples, median):
    """Kembalikan (daftar peringatan, daftar masalah fatal)."""
    warns, bad = [], []
    if median <= 1 or median >= 1020:
        bad.append("Nilai ADC ekstrem. Cek kabel sensor (Vo ke A0, LED ke pin 7, VCC 5V, GND).")
    elif median > 300:
        bad.append("Baseline terlalu tinggi (>1,46 V). Sensor kotor atau terkena asap/debu, atau kabel salah.")
    if samples and len(samples) >= 10:
        spread = max(samples) - min(samples)
        if spread > 8:
            warns.append(f"Bacaan tidak stabil (selisih {spread} hitungan ADC). Pastikan udara tenang dan tidak ada debu/asap.")
    return warns, bad


def run_calibration(unit, port, fqbn, warmup_s):
    short_header(f"Kalibrasi sensor - Unit {unit:02d}")
    print(box([
        "1. Pastikan perangkat fisik yang tercolok di " + paint(port, "cyan", bold=True) + " adalah "
        + paint(f"Unit {unit:02d}", "amber", bold=True) + " (cek label nomor unit).",
        "2. Sensor tersambung ke Arduino (Vo→A0, LED→pin 7, VCC 5V, GND).",
        "3. Taruh di ruangan " + paint("bersih", "white", bold=True) + ": tanpa debu, asap, uap, atau kipas langsung.",
        "4. Jangan sentuh/geser sensor selama proses berjalan.",
        "5. Sensor dipanaskan dulu agar hasilnya stabil, lalu diukur 60 detik.",
    ], "Sebelum mulai", "cyan"))
    print()
    room_idx = choose(
        "Kondisi ruangan tempat kalibrasi",
        [(label, desc) for _, label, desc, _ in ROOM_PRESETS],
        default=2,
    )
    room_key, room_label, _, ambient_ug = ROOM_PRESETS[room_idx]
    print()
    mins = warmup_s / 60.0
    print(wrap(f"Perkiraan waktu: pemanasan {warmup_s} detik + pengukuran 60 detik (sekitar {mins + 1:.1f} menit)."))
    print()
    if not confirm(f"Pastikan alat yang tercolok benar-benar Unit {unit:02d}. Siap mulai kalibrasi Unit {unit:02d}?"):
        return None
    sketch = prepare_sketch("calibration", lambda t: patch_calibration(t, warmup_s))
    if not compile_and_upload(sketch, fqbn, port, "program kalibrasi"):
        pause()
        return None
    ss = SerialStream(port, fqbn)
    with Spinner("Membuka koneksi serial") as sp:
        opened = ss.open()
        sp.good = opened
    if not opened:
        fail("Tidak bisa membuka port serial.")
        pause()
        return None
    live, final, result = [], [], {}
    t0 = time.time()
    try:
        total_to = warmup_s + 60 + 60
        for ln in ss.lines(total_to):
            if ln.startswith("WARMUP,"):
                try:
                    rem = int(ln.split(",")[1])
                except (ValueError, IndexError):
                    continue
                frac = 1 - rem / max(warmup_s, 1)
                sys.stdout.write(f"\r\x1b[2K  {paint('Pemanasan', 'amber', bold=True)}  {bar(frac, 30, 'amber')} "
                                 f"{rem:4d} dtk lagi")
                sys.stdout.flush()
            elif ln.startswith("LIVE,"):
                try:
                    _, i, v = ln.split(",")
                    idx_i, val_v = int(i), int(v)
                except (ValueError, IndexError):
                    continue
                live.append(val_v)
                sys.stdout.write(f"\r\x1b[2K  {paint('Mengukur  ', 'cyan', bold=True)}  {bar(idx_i / 60, 30, 'cyan')} "
                                 f"{idx_i:2d}/60  ADC {val_v:4d}  {spark(live, 20)}")
                sys.stdout.flush()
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
                print()
                fail("Arduino melaporkan error: " + ln)
                return None
    except TimeoutError:
        print()
        fail("Waktu habis menunggu hasil dari Arduino.")
        hint("Cabut-colok USB lalu coba lagi. Pastikan tidak ada program lain memakai port.")
        pause()
        return None
    except (ConnectionError, KeyboardInterrupt):
        print()
        warn("Kalibrasi dihentikan.")
        return None
    finally:
        ss.close()
    print("\r\x1b[2K", end="")
    if "median" not in result:
        fail("Hasil tidak lengkap.")
        return None
    samples = final or live
    median = result["median"]
    measured_v = round(median * 5.0 / 1024.0, 4)
    sens = float(settings()["dust_sensitivity"])
    raw_zero_v = measured_v - (ambient_ug / sens)
    volt = round(max(0.0, raw_zero_v), 4)
    warns, bad = evaluate(samples, median)
    if raw_zero_v < 0:
        warns.append("Tegangan terukur terlalu rendah untuk offset ruangan ini; tegangan nol (Voc) dibatasi ke 0.0000 V.")
    rows = [
        f"Kondisi ruangan     {paint(room_label, 'white', bold=True)}",
        f"Perkiraan ruangan   {paint(f'{ambient_ug:g} ug/m3', 'cyan', bold=True)}",
        f"Median ADC          {paint(str(median), 'white', bold=True)}",
        f"Tegangan terukur    {measured_v:.4f} V",
        f"Tegangan nol (Voc)  {paint(f'{volt:.4f} V', 'white', bold=True)}",
    ]
    if samples:
        mean = sum(samples) / len(samples)
        rows.append(f"Rentang sampel      {min(samples)} - {max(samples)}  (rata-rata {mean:.1f})")
        rows.append(f"Kestabilan          {spark(samples, 40)}")
    rows.append(f"Durasi total        {time.time() - t0:.0f} detik")
    print()
    print(box(rows, f"Hasil kalibrasi - Unit {unit:02d}", "red" if bad else "amber" if warns else "green"))
    print()
    for b in bad:
        fail(b)
    for w in warns:
        warn(w)
    if bad:
        print()
        hint("Hasil ini tidak disarankan untuk disimpan. Perbaiki penyebabnya lalu ulangi.")
    print()
    if confirm("Simpan hasil ini sebagai kalibrasi Unit %02d?" % unit, default=not bad and not warns):
        uc = user_cal()
        uc[str(unit)] = {"median_adc": median, "voltage": volt,
                         "measured_voltage": measured_v,
                         "ambient_ug": ambient_ug,
                         "room_preset": room_key,
                         "room_label": room_label,
                         "date": datetime.date.today().isoformat(),
                         "warmup_s": warmup_s, "samples": samples,
                         "saved_at": datetime.datetime.now().isoformat(timespec="seconds")}
        save_json(CAL_FILE, uc)
        ok(f"Kalibrasi Unit {unit:02d} disimpan.")
        return dict(uc[str(unit)], source="user")
    return None


def do_calibration():
    if not ensure_setup():
        pause()
        return
    short_header("Kalibrasi sensor")
    unit = choose_unit()
    print()
    port = pick_port()
    if not port:
        return
    fqbn = settings()["fqbn"]
    print()
    run_calibration(unit, port, fqbn, int(settings()["warmup_s"]))
    print()
    pause()


# ============================================================================
#  Upload program utama
# ============================================================================
def cal_age_days(c):
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(c["date"])).days
    except Exception:
        return 0


def do_upload(unit=None, guided=False):
    if not ensure_setup():
        pause()
        return False
    short_header("Upload program utama")
    if unit is None:
        unit = choose_unit("Unit yang akan diprogram")
    cal = effective_cal(unit)
    print()
    if cal is None:
        fail(f"Unit {unit:02d} belum punya data kalibrasi.")
        if confirm("Kalibrasi sekarang?"):
            port = pick_port()
            if not port:
                return False
            cal = run_calibration(unit, port, settings()["fqbn"], int(settings()["warmup_s"]))
        if not cal:
            return False
        short_header("Upload program utama")
    elif cal["source"] == "factory":
        warn(f"Unit {unit:02d} memakai kalibrasi bawaan Orbit ({cal['date']}).")
        hint("Sensor yang sama dengan saat dikalibrasi Orbit? Kalau sensor diganti/dipindah, kalibrasi ulang.")
        if confirm("Kalibrasi ulang sekarang?", default=False):
            port = pick_port()
            if not port:
                return False
            new = run_calibration(unit, port, settings()["fqbn"], int(settings()["warmup_s"]))
            cal = new or cal
            short_header("Upload program utama")
    elif cal_age_days(cal) > CAL_STALE_DAYS:
        warn(f"Kalibrasi Unit {unit:02d} sudah {cal_age_days(cal)} hari ({cal['date']}).")
        hint("Baseline sensor bisa bergeser (debu pada lensa, suhu). Kalibrasi ulang berkala disarankan.")
        if confirm("Kalibrasi ulang sekarang?", default=False):
            port = pick_port()
            if not port:
                return False
            new = run_calibration(unit, port, settings()["fqbn"], int(settings()["warmup_s"]))
            cal = new or cal
            short_header("Upload program utama")

    s = settings()
    print()
    port = pick_port()
    if not port:
        return False
    fqbn = s["fqbn"]
    now = datetime.datetime.now().astimezone()
    print()
    print(box([
        f"Jam komputer saat ini:  {paint(now.strftime('%Y-%m-%d  %H:%M:%S  (UTC%z)'), 'white', bold=True)}",
        "Jam RTC pada alat akan diatur dari jam komputer ini (hanya jika RTC",
        "baru/mati atau tertinggal). Pastikan tanggal, jam, dan zona waktu benar.",
    ], "Cek jam", "amber"))
    print()
    if not confirm("Jam komputer sudah benar?"):
        hint("Perbaiki jam/zona waktu komputer, lalu jalankan Upload lagi.")
        pause()
        return False

    cals = {u: effective_cal(u) for u in range(1, 5)}
    cals[unit] = cal
    stamp = now.strftime("%Y-%m-%d %H:%M:%S")
    try:
        sketch = prepare_sketch("main", lambda t: patch_main(t, unit, cals, s["dust_sensitivity"],
                                                             s["output_interval_ms"], stamp))
    except PatchError as e:
        fail(str(e))
        pause()
        return False
    eff_v = effective_zero_voltage(cal, s["dust_sensitivity"])
    base_v = "%.4f V" % eff_v
    amb_ug = float(cal.get("ambient_ug", 0.0) or 0.0)
    amb_txt = f", ref ~{amb_ug:g} ug/m3" if amb_ug > 0 else ""
    base_src = "hasil Anda" if cal["source"] == "user" else "bawaan Orbit"
    print()
    print(box([
        f"Unit               {paint(f'Unit {unit:02d}', 'white', bold=True)}  ->  file log U{unit}MMDDNN.CSV (unit+tanggal+urut)",
        "Baseline nol (Voc) " + paint(base_v, "white", bold=True) + f"  (ADC {cal['median_adc']}{amb_txt}, {base_src}, {cal['date']})",
        f"Sensitivitas       {s['dust_sensitivity']:.1f} ug/m3 per volt",
        f"Interval catat     {s['output_interval_ms']} ms",
        f"Papan / port       {fqbn.split(':')[-1] if fqbn.count(':') == 2 else fqbn} / {port}",
    ], "Ringkasan yang akan diunggah", "accent"))
    print()
    if not confirm("Lanjut kompilasi dan upload?"):
        return False
    print()
    if not compile_and_upload(sketch, fqbn, port, "program utama"):
        pause()
        return False
    out = os.path.join(OUT_DIR, f"Unit{unit:02d}_{now:%Y%m%d_%H%M%S}")
    os.makedirs(out, exist_ok=True)
    shutil.copy(os.path.join(sketch, "main.ino"), os.path.join(out, "main.ino"))
    with open(os.path.join(out, "BUILD_INFO.txt"), "w", encoding="utf-8") as f:
        if BANNER:
            f.write(BANNER + "\n\n")
        f.write(f"Unit: {unit:02d}\nWaktu build: {stamp}\nTool: {VERSION}\nPapan: {fqbn}\nPort: {port}\n")
        f.write(f"Baseline Voc: {eff_v:.4f} V (ADC {cal['median_adc']}{amb_txt}, {cal['source']}, {cal['date']})\n")
        f.write(f"Sensitivitas: {s['dust_sensitivity']:.1f}\nInterval: {s['output_interval_ms']} ms\n")
    print()
    print(box([paint(f"Unit {unit:02d} berhasil diprogram.", "green", bold=True),
               paint(f"Salinan build: output{os.sep}{os.path.basename(out)}", "muted")], "Selesai", "green"))
    print()
    if guided or confirm("Lihat data langsung dari alat untuk memastikan berjalan?"):
        do_monitor(port=port, unit=unit)
    return True


# ============================================================================
#  Monitor langsung
# ============================================================================
CSV_HEADER = "Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3"
ROW_RE = re.compile(r"^(\d+),([^,]+),([^,]+),(-?\d+(?:\.\d+)?)$")


def draw_monitor(state):
    w = width()
    v = state["rows"][-1][3] if state["rows"] else None
    vals = [r[3] for r in state["rows"]]
    head = (paint("● LIVE", "green", bold=True) + paint(f"  {state['port']}", "muted")
            + paint(f"   {datetime.datetime.now():%H:%M:%S}", "muted"))
    body = []
    if v is None:
        body.append(paint("Menunggu data dari alat…", "muted"))
        body.append("")
    else:
        sat = v >= SATURATION_UG
        col = "red" if sat else "white"
        body.append(f"Indeks debu   {paint(f'{v:8.1f}', col, bold=True)} ug/m3   "
                    + paint(f"({state['rows'][-1][2]})", "muted"))
        body.append(f"{gauge(v, w=min(44, w - 24))}  0─{int(SENSOR_MAX_UG)}")
        body.append(spark(vals, min(60, w - 8)))
        body.append(paint("▲ Mendekati batas sensor (~500). Jauhkan dari sumber debu.", "red", bold=True)
                    if sat else paint("Dalam rentang sensor.", "green"))
    out = ["", "  " + head, ""]
    out += ["  " + l for l in box(body, "Konsentrasi (indeks relatif)", "cyan").split("\n")]
    out.append("")
    out.append("  " + paint("Data terakhir", "white", bold=True))
    out.append("  " + paint(f"{'detik':>7}  {'waktu':<20}{'unit':<9}{'ug/m3':>8}", "muted"))
    for r in state["rows"][-6:][::-1]:
        out.append(f"  {r[0]:>7}  {r[1]:<20}{r[2]:<9}{r[3]:>8.1f}")
    for _ in range(6 - min(6, len(state["rows"]))):
        out.append("")
    out.append("")
    for m in state["notes"][-3:]:
        out.append("  " + m)
    out.append("  " + paint("Tekan Ctrl+C untuk berhenti", "muted") + "   " + paint(WATERMARK_SHORT, "muted", dim=True))
    sys.stdout.write("\x1b[H" + "\n".join(l + "\x1b[K" for l in out) + "\n\x1b[J")
    sys.stdout.flush()


def do_monitor(port=None, unit=None):
    if not ensure_setup():
        pause()
        return
    short_header("Monitor langsung")
    port = port or pick_port()
    if not port:
        return
    fqbn = settings()["fqbn"]
    ss = SerialStream(port, fqbn)
    with Spinner("Membuka koneksi serial") as sp:
        opened = ss.open()
        sp.good = opened
    if not opened:
        fail("Tidak bisa membuka port serial. Tutup program lain yang memakai port ini.")
        pause()
        return
    state = {"rows": [], "notes": [], "port": port}
    clear()
    draw_monitor(state)
    last_draw = 0
    try:
        while True:
            try:
                for ln in ss.lines(3600):
                    if ln.startswith("Monitor_ID,") or ln.startswith("Elapsed_s,"):
                        if ln.strip() != CSV_HEADER:
                            state["notes"].append(paint("▲ Header CSV berbeda: firmware di alat mungkin versi lama.", "amber"))
                        continue
                    m = ROW_RE.match(ln.strip())
                    if m:
                        state["rows"].append((int(m.group(1)), m.group(2), m.group(3), float(m.group(4))))
                        state["rows"] = state["rows"][-120:]
                        if m.group(2) == "RTC_UNAVAILABLE" and not any("RTC" in n for n in state["notes"]):
                            state["notes"].append(paint("▲ RTC tidak terdeteksi - cek kabel SDA/SCL dan baterai RTC.", "amber"))
                    elif ln.startswith("ERROR"):
                        state["notes"].append(paint("✖ " + ln, "red"))
                    if time.time() - last_draw > 0.25:
                        draw_monitor(state)
                        last_draw = time.time()
            except TimeoutError:
                continue
    except (KeyboardInterrupt, ConnectionError):
        pass
    finally:
        ss.close()
    print()
    ok("Monitor dihentikan.")
    print()
    pause()


# ============================================================================
#  Data kalibrasi & Pengaturan
# ============================================================================
def do_cal_data():
    while True:
        short_header("Data kalibrasi")
        uc = user_cal()
        sens = float(settings()["dust_sensitivity"])
        rows = [paint(f"{'Unit':<8}{'Sumber':<14}{'ADC':>5}  {'Voc':>8}  {'Ref':>7}  Tanggal", "muted")]
        for u in range(1, 5):
            c = effective_cal(u)
            label = "Unit %02d" % u
            if not c:
                rows.append(f"{label:<8}{paint('belum ada', 'red')}")
                continue
            src = paint("hasil Anda", "green") if c["source"] == "user" else paint("bawaan Orbit", "amber")
            voc = effective_zero_voltage(c, sens)
            amb = float(c.get("ambient_ug", 0.0) or 0.0)
            ref_txt = f"~{amb:g}" if amb > 0 else "0"
            rows.append(label.ljust(8) + src + " " * (14 - vlen(src))
                        + f"{c['median_adc']:>5}  {voc:>7.4f}V  {ref_txt:>7}  {c['date']}")
        print(box(rows, "Baseline sensor per unit", "accent"))
        print()
        i = choose("Aksi", [("Hapus kalibrasi hasil Anda untuk satu unit", "kembali memakai bawaan Orbit bila ada")],
                   default=1, allow_back=True)
        if i < 0:
            return
        u = choose_unit("Hapus kalibrasi unit mana?")
        if str(u) in uc and confirm(f"Hapus kalibrasi Unit {u:02d}?", default=False):
            del uc[str(u)]
            save_json(CAL_FILE, uc)
            ok("Dihapus.")
            time.sleep(1)


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(path)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        warn(f"Buka manual: {path}")


def do_settings():
    while True:
        short_header("Pengaturan")
        s = settings()
        brd = next((n for n, f in BOARDS if f == s["fqbn"]), s["fqbn"])
        i = choose("Pengaturan", [
            (f"Jenis papan          {paint(brd, 'cyan')}", ""),
            (f"Port                 {paint(s['port'] or '(otomatis)', 'cyan')}", "pilih ulang dari daftar"),
            (f"Waktu pemanasan      {paint(str(s['warmup_s']) + ' detik', 'cyan')}", "sebelum pengukuran kalibrasi 60 detik"),
            (f"Sensitivitas debu    {paint(str(s['dust_sensitivity']), 'cyan')}", "ug/m3 per volt (lanjutan, bawaan 170)"),
            (f"Interval pencatatan  {paint(str(s['output_interval_ms']) + ' ms', 'cyan')}", "lanjutan, bawaan 1000"),
            ("Buka folder hasil build", ""),
            ("Pasang ulang lingkungan arduino-cli", "hapus folder .orbit lalu Persiapan"),
        ], default=1, allow_back=True)
        if i < 0:
            return
        if i == 0:
            pick_board()
        elif i == 1:
            pick_port(force_menu=True)
        elif i == 2:
            v = ask("Waktu pemanasan (detik, 0-900)", str(s["warmup_s"]))
            if v.isdigit() and 0 <= int(v) <= 900:
                s["warmup_s"] = int(v)
                save_settings(s)
        elif i == 3:
            v = ask("Sensitivitas (ug/m3 per volt, 100-300)", str(s["dust_sensitivity"]))
            try:
                if 100 <= float(v) <= 300:
                    s["dust_sensitivity"] = float(v)
                    save_settings(s)
                else:
                    warn("Di luar 100-300, tidak disimpan.")
                    time.sleep(1.2)
            except ValueError:
                pass
        elif i == 4:
            v = ask("Interval pencatatan (ms, 500-60000)", str(s["output_interval_ms"]))
            if v.isdigit() and 500 <= int(v) <= 60000:
                s["output_interval_ms"] = int(v)
                save_settings(s)
        elif i == 5:
            open_folder(OUT_DIR)
        elif i == 6:
            if confirm("Hapus lingkungan arduino-cli dan pasang ulang?", default=False):
                shutil.rmtree(TOOL_DIR, ignore_errors=True)
                s["setup_done"] = False
                save_settings(s)
                do_setup()


# ============================================================================
#  Menu utama
# ============================================================================
def status_line():
    s = settings()
    uc = user_cal()
    cli = paint("✔ siap", "green") if cli_path() and s.get("setup_done") else paint("✖ perlu Persiapan", "amber")
    cal = f"{len(uc)}/4 unit dikalibrasi sendiri"
    return (paint("Alat: ", "muted") + cli + paint("   Port: ", "muted") + (s["port"] or "-")
            + paint("   Kalibrasi: ", "muted") + cal)


def guided():
    short_header("Mode panduan")
    print(wrap("Panduan akan menjalankan: Persiapan → Kalibrasi → Upload → Monitor, "
               "langkah demi langkah. Anda cukup mengikuti petunjuk di layar."))
    print()
    if not confirm("Mulai?"):
        return
    if not ensure_setup():
        pause()
        return
    short_header("Mode panduan · langkah 1/3 · Kalibrasi")
    unit = choose_unit()
    print()
    port = pick_port()
    if not port:
        return
    if confirm("Pilih jenis papan sekarang? (Uno bawaan)", default=False):
        pick_board()
    fqbn = settings()["fqbn"]
    c = run_calibration(unit, port, fqbn, int(settings()["warmup_s"]))
    if not c:
        warn("Kalibrasi tidak disimpan. Panduan dihentikan.")
        pause()
        return
    print()
    pause("Tekan Enter untuk lanjut ke Upload")
    do_upload(unit=unit, guided=True)


def main_menu():
    first = True
    while True:
        if first or term_size()[1] >= 42:
            full_header(status_line())
        else:
            short_header("Menu utama")
            print("  " + status_line())
            print()
        first = False
        items = [
            ("Mode panduan  " + paint("(disarankan untuk pemula)", "green"), "persiapan → kalibrasi → upload → monitor"),
            ("Persiapan", "pasang alat Arduino (sekali saja)"),
            ("Kalibrasi sensor", "ukur baseline sensor di udara bersih"),
            ("Upload program utama", "atur nomor unit & kalibrasi, lalu unggah ke Arduino"),
            ("Monitor langsung", "lihat data debu secara real-time"),
            ("Data kalibrasi", "lihat / hapus"),
            ("Pengaturan", "papan, port, pemanasan, lanjutan"),
        ]
        i = choose("Menu utama", items, default=1, allow_back=True, back_label="Keluar")
        try:
            if i < 0:
                print()
                print("  " + paint("Terima kasih. ", "white") + paint(WATERMARK_SHORT, "muted"))
                print()
                return
            [guided, do_setup, do_calibration, do_upload, do_monitor, do_cal_data, do_settings][i]()
        except KeyboardInterrupt:
            print()
            warn("Dibatalkan. Kembali ke menu.")
            time.sleep(1)


def main():
    _enable_ansi()
    for d in (DATA_DIR, LOG_DIR, WORK_DIR, OUT_DIR):
        os.makedirs(d, exist_ok=True)
    if "--version" in sys.argv:
        print(f"Orbit Dust Monitor Tool {VERSION}")
        return
    if sys.version_info < (3, 8):
        print("Butuh Python 3.8 atau lebih baru.")
        return
    try:
        main_menu()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
