"""Reusable modern Tkinter widgets & animation helpers for Orbit Dust Monitor.

Pure standard-library tkinter components following a Swiss-Minimalist industrial
instrument design system (Light & Dark modes):
- RoundedButton: rounded-rectangle button with smooth RGB hover/press fade & keyboard focus.
- ChevronRow: clickable list row with geometric symbol, title/subtitle, and right chevron (›).
- ChevronSection: collapsible accordion section with animated chevron state (▸ / ▾).
- SmoothProgressBar: rounded-track progress bar with smooth value easing and indeterminate sweep.
- fade_window: smooth alpha fade-in / fade-out helper for splash & floating dialogs.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def lerp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    r = int(round(r1 + (r2 - r1) * t))
    g = int(round(g1 + (g2 - g1) * t))
    b = int(round(b1 + (b2 - b1) * t))
    return f"#{r:02x}{g:02x}{b:02x}"


def draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs,
) -> int:
    """Draw a crisp rounded rectangle polygon on a Tkinter Canvas."""
    r = max(0.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=12, **kwargs)


def fade_window(
    win: tk.Misc,
    start: float = 0.0,
    end: float = 1.0,
    duration_ms: int = 200,
    steps: int = 10,
    on_done: Callable[[], None] | None = None,
) -> None:
    """Smoothly fade a Tk/Toplevel window's alpha (gracefully no-ops if unsupported)."""
    try:
        win.attributes("-alpha", start)
    except tk.TclError:
        if on_done:
            on_done()
        return

    interval = max(12, duration_ms // max(steps, 1))

    def _step(idx: int) -> None:
        if not win.winfo_exists():
            return
        t = idx / max(steps, 1)
        alpha = start + (end - start) * t
        try:
            win.attributes("-alpha", max(0.0, min(1.0, alpha)))
        except tk.TclError:
            if on_done:
                on_done()
            return
        if idx < steps:
            win.after(interval, lambda: _step(idx + 1))
        elif on_done:
            on_done()

    _step(1)


class RoundedButton(tk.Canvas):
    """Rounded-corner button with smooth RGB hover transition, symbol, and keyboard focus."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None] | None = None,
        *,
        symbol: str = "",
        variant: str = "secondary",  # "primary" | "secondary" | "accent" | "danger" | "ghost"
        radius: int = 8,
        height: int = 32,
        padx: int = 14,
        font: tuple = ("DejaVu Sans", 9),
        width: int | None = None,
        palette: dict[str, str] | None = None,
    ) -> None:
        self._text = text
        self._symbol = symbol
        self._command = command
        self._variant = variant
        self._radius = radius
        self._height = height
        self._padx = padx
        self._font = font
        self._fixed_width = width
        self._disabled = False
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._anim_t = 0.0
        self._anim_job: str | None = None
        self._pal = palette or {
            "bg": "#F8FAFC",
            "surface": "#FFFFFF",
            "border": "#CBD5E1",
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
            "err": "#DC2626",
            "err_hover": "#B91C1C",
            "ring": "#2563EB",
        }

        calc_w = width if width is not None else self._estimate_width()
        super().__init__(
            parent,
            width=calc_w,
            height=height,
            bg=self._pal["bg"],
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Return>", lambda _e: self._trigger())
        self.bind("<space>", lambda _e: self._trigger())
        self._redraw()

    def _display_label(self) -> str:
        return f"{self._symbol}  {self._text}" if self._symbol else self._text

    def _estimate_width(self) -> int:
        return max(68, len(self._display_label()) * 7 + self._padx * 2 + 6)

    def apply_palette(self, palette: dict[str, str], parent_bg: str | None = None) -> None:
        self._pal = palette
        bg = parent_bg or palette["bg"]
        super().configure(bg=bg)
        self._redraw()

    def set_text(self, text: str, symbol: str | None = None) -> None:
        self._text = text
        if symbol is not None:
            self._symbol = symbol
        if self._fixed_width is None:
            super().configure(width=self._estimate_width())
        self._redraw()

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self._redraw()

    def set_state(self, state: str) -> None:
        self._disabled = state == "disabled"
        super().configure(cursor="" if self._disabled else "hand2", takefocus=0 if self._disabled else 1)
        if self._disabled:
            self._hovered = False
            self._pressed = False
            self._anim_t = 0.0
        self._redraw()

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        if "state" in kw:
            self.set_state(kw.pop("state"))
        if "text" in kw:
            self.set_text(kw.pop("text"))
        if "symbol" in kw:
            self._symbol = kw.pop("symbol")
            self._redraw()
        if "variant" in kw:
            self.set_variant(kw.pop("variant"))
        if kw or cnf:
            return super().configure(cnf, **kw)
        return None

    config = configure

    def cget(self, key: str):  # type: ignore[override]
        if key == "text":
            return self._text
        if key == "state":
            return "disabled" if self._disabled else "normal"
        return super().cget(key)

    def _colors(self) -> tuple[str, str, str, str]:
        p = self._pal
        if self._disabled:
            return p["btn_bg"], p["btn_bg"], p["border"], p["muted"]
        if self._variant == "primary":
            return p["primary"], p["primary_hover"], p["primary"], p["primary_fg"]
        if self._variant == "accent":
            return p["accent"], p["accent_hover"], p["accent"], p["accent_fg"]
        if self._variant == "danger":
            return p["err"], p["err_hover"], p["err"], "#FFFFFF"
        if self._variant == "ghost":
            return p["bg"], p["btn_hover"], p["bg"], p["ink"]
        return p["btn_bg"], p["btn_hover"], p["border"], p["ink"]

    def _animate_to(self, target: float) -> None:
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None

        def _tick() -> None:
            if not self.winfo_exists():
                return
            diff = target - self._anim_t
            if abs(diff) < 0.08:
                self._anim_t = target
                self._anim_job = None
                self._redraw()
                return
            self._anim_t += diff * 0.38
            self._redraw()
            self._anim_job = self.after(18, _tick)

        _tick()

    def _on_enter(self, _event=None) -> None:
        if self._disabled:
            return
        self._hovered = True
        self._animate_to(1.0)

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        self._pressed = False
        self._animate_to(0.0)

    def _on_press(self, _event=None) -> None:
        if self._disabled:
            return
        self._pressed = True
        self._redraw()

    def _on_release(self, event) -> None:
        if self._disabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._trigger()

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _trigger(self) -> None:
        if not self._disabled and self._command is not None:
            self._command()

    def _redraw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        w = max(self.winfo_width(), int(super().cget("width")))
        h = max(self.winfo_height(), self._height)
        base_bg, hover_bg, border_c, fg = self._colors()
        fill = lerp_hex(base_bg, hover_bg, self._anim_t)
        if self._pressed:
            fill = lerp_hex(fill, "#000000", 0.12)
        outline = self._pal["ring"] if self._focused else border_c
        lw = 2 if self._focused else 1
        pad = 2 if self._focused else 1
        draw_rounded_rect(self, pad, pad, w - pad, h - pad, self._radius, fill=fill, outline=outline, width=lw)
        self.create_text(
            w / 2,
            h / 2 + (1 if self._pressed else 0),
            text=self._display_label(),
            fill=fg,
            font=self._font,
            anchor="center",
        )


class ChevronRow(tk.Canvas):
    """Clickable chevron list row with symbol, title, subtitle, and right chevron (›)."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        subtitle: str = "",
        *,
        symbol: str = "▪",
        command: Callable[[], None] | None = None,
        font_title: tuple = ("DejaVu Sans", 9, "bold"),
        font_sub: tuple = ("DejaVu Sans", 8),
        height: int = 44,
        palette: dict[str, str] | None = None,
    ) -> None:
        self._title = title
        self._subtitle = subtitle
        self._symbol = symbol
        self._command = command
        self._font_title = font_title
        self._font_sub = font_sub
        self._height = height
        self._hovered = False
        self._focused = False
        self._anim_t = 0.0
        self._anim_job: str | None = None
        self._pal = palette or {
            "bg": "#F8FAFC",
            "surface": "#FFFFFF",
            "btn_hover": "#F1F5F9",
            "border": "#CBD5E1",
            "ink": "#0F172A",
            "muted": "#475569",
            "accent": "#059669",
            "ring": "#2563EB",
        }
        super().__init__(
            parent,
            height=height,
            bg=self._pal["surface"],
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", lambda _e: self._trigger())
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Return>", lambda _e: self._trigger())
        self.bind("<space>", lambda _e: self._trigger())
        self._redraw()

    def apply_palette(self, palette: dict[str, str], parent_bg: str | None = None) -> None:
        self._pal = palette
        super().configure(bg=parent_bg or palette["surface"])
        self._redraw()

    def set_content(self, title: str | None = None, subtitle: str | None = None) -> None:
        if title is not None:
            self._title = title
        if subtitle is not None:
            self._subtitle = subtitle
        self._redraw()

    def _animate_to(self, target: float) -> None:
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None

        def _tick() -> None:
            if not self.winfo_exists():
                return
            diff = target - self._anim_t
            if abs(diff) < 0.08:
                self._anim_t = target
                self._anim_job = None
                self._redraw()
                return
            self._anim_t += diff * 0.38
            self._redraw()
            self._anim_job = self.after(18, _tick)

        _tick()

    def _on_enter(self, _e=None) -> None:
        self._hovered = True
        self._animate_to(1.0)

    def _on_leave(self, _e=None) -> None:
        self._hovered = False
        self._animate_to(0.0)

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _trigger(self) -> None:
        if self._command:
            self._command()

    def _redraw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        w = max(self.winfo_width(), 260)
        h = max(self.winfo_height(), self._height)
        p = self._pal
        fill = lerp_hex(p["surface"], p["btn_hover"], self._anim_t)
        outline = p["ring"] if self._focused else p["border"]
        draw_rounded_rect(self, 1, 1, w - 1, h - 1, 8, fill=fill, outline=outline, width=2 if self._focused else 1)

        # Symbol pill on the left
        self.create_text(20, h / 2, text=self._symbol, fill=p["accent"], font=self._font_title, anchor="center")

        if self._subtitle:
            self.create_text(38, h * 0.34, text=self._title, fill=p["ink"], font=self._font_title, anchor="w")
            self.create_text(38, h * 0.69, text=self._subtitle, fill=p["muted"], font=self._font_sub, anchor="w")
        else:
            self.create_text(38, h / 2, text=self._title, fill=p["ink"], font=self._font_title, anchor="w")

        # Animated chevron nudge on hover
        chev_x = w - 16 + self._anim_t * 3.0
        self.create_text(chev_x, h / 2, text="›", fill=p["muted"], font=(self._font_title[0], 13, "bold"), anchor="center")


class ChevronSection(tk.Frame):
    """Collapsible Swiss-style chevron section (▸ collapsed / ▾ expanded)."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        *,
        subtitle: str = "",
        expanded: bool = False,
        font_title: tuple = ("DejaVu Sans", 9, "bold"),
        font_sub: tuple = ("DejaVu Sans", 8),
        palette: dict[str, str] | None = None,
    ) -> None:
        self._title = title
        self._subtitle = subtitle
        self._expanded = expanded
        self._font_title = font_title
        self._font_sub = font_sub
        self._pal = palette or {
            "bg": "#F8FAFC",
            "surface": "#FFFFFF",
            "btn_hover": "#F1F5F9",
            "border": "#CBD5E1",
            "ink": "#0F172A",
            "muted": "#475569",
            "ring": "#2563EB",
        }
        self._hovered = False
        super().__init__(parent, bg=self._pal["surface"])
        self.columnconfigure(0, weight=1)

        self._hdr = tk.Canvas(
            self,
            height=30,
            bg=self._pal["surface"],
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self._hdr.grid(row=0, column=0, sticky="ew")
        self._hdr.bind("<Configure>", lambda _e: self._draw_header())
        self._hdr.bind("<Enter>", lambda _e: self._set_hover(True))
        self._hdr.bind("<Leave>", lambda _e: self._set_hover(False))
        self._hdr.bind("<ButtonRelease-1>", lambda _e: self.toggle())
        self._hdr.bind("<Return>", lambda _e: self.toggle())
        self._hdr.bind("<space>", lambda _e: self.toggle())

        self.body = tk.Frame(self, bg=self._pal["surface"])
        if self._expanded:
            self.body.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self._draw_header()

    @property
    def expanded(self) -> bool:
        return self._expanded

    def toggle(self, force: bool | None = None) -> None:
        target = (not self._expanded) if force is None else force
        if target == self._expanded:
            return
        self._expanded = target
        if self._expanded:
            self.body.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        else:
            self.body.grid_forget()
        self._draw_header()

    def apply_palette(self, palette: dict[str, str], parent_bg: str | None = None) -> None:
        self._pal = palette
        bg = parent_bg or palette["surface"]
        super().configure(bg=bg)
        self._hdr.configure(bg=bg)
        self.body.configure(bg=bg)
        self._draw_header()

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        self._draw_header()

    def _draw_header(self) -> None:
        c = self._hdr
        if not c.winfo_exists():
            return
        c.delete("all")
        w = max(c.winfo_width(), 220)
        h = 30
        p = self._pal
        fill = p["btn_hover"] if self._hovered else p["surface"]
        draw_rounded_rect(c, 1, 1, w - 1, h - 1, 7, fill=fill, outline=p["border"], width=1)
        chev = "▾" if self._expanded else "▸"
        c.create_text(14, h / 2, text=chev, fill=p["ink"], font=self._font_title, anchor="center")
        c.create_text(28, h / 2, text=self._title, fill=p["ink"], font=self._font_title, anchor="w")
        if self._subtitle:
            c.create_text(w - 10, h / 2, text=self._subtitle, fill=p["muted"], font=self._font_sub, anchor="e")


class SmoothProgressBar(tk.Canvas):
    """Rounded-track progress bar with smooth easing and indeterminate sweep."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        maximum: float = 100.0,
        height: int = 10,
        palette: dict[str, str] | None = None,
    ) -> None:
        self._max = max(1.0, float(maximum))
        self._value = 0.0
        self._target = 0.0
        self._height = height
        self._mode = "determinate"
        self._sweep_pos = 0.0
        self._job: str | None = None
        self._pal = palette or {
            "bg": "#F8FAFC",
            "trough": "#E2E8F0",
            "accent": "#059669",
            "primary": "#1E3A5F",
            "border": "#CBD5E1",
        }
        super().__init__(parent, height=height, bg=self._pal["bg"], highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def apply_palette(self, palette: dict[str, str], parent_bg: str | None = None) -> None:
        self._pal = palette
        super().configure(bg=parent_bg or palette["bg"])
        self._redraw()

    def set_value(self, value: float) -> None:
        self._mode = "determinate"
        self._target = max(0.0, min(self._max, float(value)))
        self._ensure_anim()

    def start_indeterminate(self) -> None:
        self._mode = "indeterminate"
        self._ensure_anim()

    def stop_indeterminate(self, value: float = 0.0) -> None:
        self._mode = "determinate"
        self._target = max(0.0, min(self._max, float(value)))
        self._value = self._target
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self._redraw()

    def _ensure_anim(self) -> None:
        if self._job is not None:
            return

        def _tick() -> None:
            if not self.winfo_exists():
                self._job = None
                return
            if self._mode == "indeterminate":
                self._sweep_pos = (self._sweep_pos + 0.035) % 1.35
                self._redraw()
                self._job = self.after(22, _tick)
                return
            diff = self._target - self._value
            if abs(diff) < 0.25:
                self._value = self._target
                self._job = None
                self._redraw()
                return
            self._value += diff * 0.28
            self._redraw()
            self._job = self.after(20, _tick)

        _tick()

    def _redraw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        w = max(self.winfo_width(), 120)
        h = max(self.winfo_height(), self._height)
        r = h / 2.0
        p = self._pal
        draw_rounded_rect(self, 0, 0, w, h, r, fill=p["trough"], outline=p["border"], width=1)
        if self._mode == "indeterminate":
            seg_w = max(36.0, w * 0.28)
            x1 = (self._sweep_pos - 0.3) * w
            x2 = x1 + seg_w
            cx1, cx2 = max(1.0, x1), min(w - 1.0, x2)
            if cx2 > cx1 + 4:
                draw_rounded_rect(self, cx1, 1, cx2, h - 1, r, fill=p["primary"], outline="")
        elif self._value > 0:
            frac = max(0.0, min(1.0, self._value / self._max))
            fw = max(h, frac * (w - 2))
            draw_rounded_rect(self, 1, 1, min(w - 1, 1 + fw), h - 1, r, fill=p["accent"], outline="")
