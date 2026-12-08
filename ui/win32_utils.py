"""Windows native helpers: DPI awareness, DWM dark titlebar, Win32 topmost,
safe game-window embedding (`WindowDocker`), and F8/F9/F10 global hotkeys.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import sys
import threading
from typing import Callable, Dict, Optional, Tuple


def enable_dpi_awareness() -> None:
    """Enable crisp Per-Monitor / System DPI rendering on Windows."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _hex_to_colorref(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b << 16) | (g << 8) | r


def _get_toplevel_hwnd(tk_window) -> int:
    tk_window.update_idletasks()
    wid = tk_window.winfo_id()
    parent = ctypes.windll.user32.GetParent(wid)
    return int(parent) if parent else int(wid)


def apply_dark_titlebar(
    tk_window,
    caption_hex: str = "#080b10",
    border_hex: str = "#1f2a3c",
    text_hex: str = "#f1f5f9",
) -> None:
    """Force dark non-client titlebar via Win32 DWM so unfocused windows never turn glaring white."""
    if sys.platform != "win32":
        return
    try:
        hwnd = _get_toplevel_hwnd(tk_window)
        dwmapi = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32

        # DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 2004+ = 20, older Win10 = 19)
        dark = ctypes.c_int(1)
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark), ctypes.sizeof(dark))

        # Windows 11 explicit caption, text, and border colors (persist even when unfocused!)
        cap = ctypes.c_uint32(_hex_to_colorref(caption_hex))
        txt = ctypes.c_uint32(_hex_to_colorref(text_hex))
        brd = ctypes.c_uint32(_hex_to_colorref(border_hex))
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))  # DWMWA_CAPTION_COLOR
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt), ctypes.sizeof(txt))  # DWMWA_TEXT_COLOR
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(brd), ctypes.sizeof(brd))  # DWMWA_BORDER_COLOR

        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
    except Exception:
        pass


def set_window_topmost(tk_window, topmost: bool = True) -> None:
    """Enforce topmost flag via both Tkinter and native Win32 SetWindowPos."""
    try:
        tk_window.attributes("-topmost", bool(topmost))
    except Exception:
        pass
    if sys.platform != "win32":
        return
    try:
        hwnd = _get_toplevel_hwnd(tk_window)
        ctypes.windll.user32.SetWindowPos(
            hwnd,
            -1 if topmost else -2,
            0,
            0,
            0,
            0,
            0x0002 | 0x0001 | 0x0010,
        )
    except Exception:
        pass


# ---------- Win32 Unified View Game Window Docker ----------

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_CLIPSIBLINGS = 0x04000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000
WS_BORDER = 0x00800000
WS_DLGFRAME = 0x00400000
WS_EX_DLGMODALFRAME = 0x00000001
WS_EX_WINDOWEDGE = 0x00000100
WS_EX_CLIENTEDGE = 0x00000200
WS_EX_STATICEDGE = 0x00020000

_STRIP_MASK = WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU | WS_POPUP | WS_BORDER | WS_DLGFRAME
_STRIP_EX_MASK = WS_EX_DLGMODALFRAME | WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_STATICEDGE


def compute_aspect_fit(pane_w: int, pane_h: int, aspect: float = 16.0 / 9.0) -> Tuple[int, int, int, int]:
    """Compute centered `(x, y, w, h)` that fills `(pane_w, pane_h)` without stretching."""
    if pane_w <= 1 or pane_h <= 1:
        return 0, 0, max(1, pane_w), max(1, pane_h)
    if (pane_w / pane_h) > aspect:
        fit_h = pane_h
        fit_w = max(1, int(round(pane_h * aspect)))
    else:
        fit_w = pane_w
        fit_h = max(1, int(round(pane_w / aspect)))
    off_x = (pane_w - fit_w) // 2
    off_y = (pane_h - fit_h) // 2
    return off_x, off_y, fit_w, fit_h


class WindowDocker:
    """Safely embeds a running single-player Buckshot Roulette window inside a Tk host Frame."""

    def __init__(self) -> None:
        self.game_hwnd: int = 0
        self.host_hwnd: int = 0
        self._orig_style: int = 0
        self._orig_exstyle: int = 0
        self._orig_rect: Tuple[int, int, int, int] = (100, 100, 1280, 720)
        self._last_fit: Tuple[int, int, int, int] = (0, 0, 0, 0)

    def is_attached_alive(self) -> bool:
        if sys.platform != "win32" or not self.game_hwnd:
            return False
        user32 = ctypes.windll.user32
        if not user32.IsWindow(self.game_hwnd):
            self.game_hwnd = 0
            self.host_hwnd = 0
            return False
        return True

    def find_game_hwnd(self, title_exact: str = "Buckshot Roulette") -> int:
        """Find visible top-level Buckshot Roulette game HWND (excluding our own Python process)."""
        if sys.platform != "win32":
            return 0
        user32 = ctypes.windll.user32
        my_pid = os.getpid()
        found: list[int] = []

        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == my_pid:
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if title == title_exact or (title_exact.lower() in title.lower() and "hud" not in title.lower() and "ai" not in title.lower()):
                found.append(int(hwnd))
                return False
            return True

        user32.EnumWindows(WNDENUMPROC(callback), 0)
        return found[0] if found else 0

    def attach(self, game_hwnd: int, host_widget) -> bool:
        if sys.platform != "win32" or not game_hwnd:
            return False
        user32 = ctypes.windll.user32
        if not user32.IsWindow(game_hwnd):
            return False

        host_widget.update_idletasks()
        host_hwnd = int(host_widget.winfo_id())
        w = max(320, host_widget.winfo_width())
        h = max(240, host_widget.winfo_height())

        # Save original style & geometry for lossless detach
        rect = wintypes.RECT()
        user32.GetWindowRect(game_hwnd, ctypes.byref(rect))
        self._orig_rect = (
            rect.left,
            rect.top,
            max(640, rect.right - rect.left),
            max(480, rect.bottom - rect.top),
        )
        self._orig_style = int(user32.GetWindowLongW(game_hwnd, GWL_STYLE))
        self._orig_exstyle = int(user32.GetWindowLongW(game_hwnd, GWL_EXSTYLE))

        self.game_hwnd = game_hwnd
        self.host_hwnd = host_hwnd
        self._last_fit = (0, 0, 0, 0)
        self._enforce_child_borderless(w, h, do_set_parent=True)
        return True

    def _enforce_child_borderless(self, pane_w: int, pane_h: int, do_set_parent: bool = False) -> None:
        if sys.platform != "win32" or not self.game_hwnd:
            return
        user32 = ctypes.windll.user32
        off_x, off_y, fit_w, fit_h = compute_aspect_fit(pane_w, pane_h, 16.0 / 9.0)
        cur_style = int(user32.GetWindowLongW(self.game_hwnd, GWL_STYLE))
        cur_ex = int(user32.GetWindowLongW(self.game_hwnd, GWL_EXSTYLE))
        want_style = (cur_style & ~_STRIP_MASK) | WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS
        want_ex = cur_ex & ~_STRIP_EX_MASK
        need_reparent = do_set_parent or (self.host_hwnd and int(user32.GetParent(self.game_hwnd)) != self.host_hwnd)
        style_changed = (cur_style != want_style) or (cur_ex != want_ex) or need_reparent

        if not style_changed and (off_x, off_y, fit_w, fit_h) == self._last_fit:
            return

        if cur_style != want_style:
            user32.SetWindowLongW(self.game_hwnd, GWL_STYLE, want_style)
        if cur_ex != want_ex:
            user32.SetWindowLongW(self.game_hwnd, GWL_EXSTYLE, want_ex)
        if need_reparent and self.host_hwnd:
            user32.SetParent(self.game_hwnd, self.host_hwnd)

        # SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_ASYNCWINDOWPOS (non-blocking drag!)
        flags = 0x0004 | 0x0010 | 0x0040 | 0x4000
        if style_changed:
            flags |= 0x0020  # SWP_FRAMECHANGED
        user32.SetWindowPos(self.game_hwnd, 0, int(off_x), int(off_y), int(fit_w), int(fit_h), flags)
        self._last_fit = (off_x, off_y, fit_w, fit_h)

    def resize(self, pane_w: int, pane_h: int) -> None:
        if not self.is_attached_alive():
            return
        if pane_w > 50 and pane_h > 50:
            self._enforce_child_borderless(pane_w, pane_h, do_set_parent=False)

    def detach(self) -> None:
        """Cleanly restore game window to top-level desktop without terminating it."""
        if sys.platform != "win32" or not self.game_hwnd:
            self.game_hwnd = 0
            self.host_hwnd = 0
            return
        user32 = ctypes.windll.user32
        if user32.IsWindow(self.game_hwnd):
            try:
                user32.SetParent(self.game_hwnd, 0)
                if self._orig_style:
                    user32.SetWindowLongW(self.game_hwnd, GWL_STYLE, self._orig_style)
                if self._orig_exstyle:
                    user32.SetWindowLongW(self.game_hwnd, GWL_EXSTYLE, self._orig_exstyle)
                x, y, w, h = self._orig_rect
                user32.SetWindowPos(
                    self.game_hwnd,
                    0,
                    x,
                    y,
                    w,
                    h,
                    0x0004 | 0x0020 | 0x0040,
                )
            except Exception:
                pass
        self.game_hwnd = 0
        self.host_hwnd = 0

    def close_embedded(self) -> None:
        """Gracefully close the embedded game window when closing Unified View."""
        if sys.platform != "win32" or not self.game_hwnd:
            self.game_hwnd = 0
            self.host_hwnd = 0
            return
        user32 = ctypes.windll.user32
        if user32.IsWindow(self.game_hwnd):
            try:
                WM_CLOSE = 0x0010
                user32.PostMessageW(self.game_hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        self.game_hwnd = 0
        self.host_hwnd = 0


# ---------- Global Hotkeys (F8 / F9 / F10) ----------

MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

VK_F8 = 0x77   # Hide / Show overlay
VK_F9 = 0x78   # Compact / Full HUD (Floating mode)
VK_F10 = 0x79  # Toggle Autopilot ON / OFF


class GlobalHotkeyManager:
    """Lightweight Windows global hotkey listener (F8/F9/F10)."""

    def __init__(self, dispatch_fn: Callable[[Callable[[], None]], None]) -> None:
        self._dispatch = dispatch_fn
        self._bindings: Dict[int, Tuple[int, int, Callable[[], None]]] = {}
        self._thread: Optional[threading.Thread] = None
        self._thread_id: int = 0
        self._running = False
        self._ready = threading.Event()
        self._registered_ids: list[int] = []

    def add_hotkey(self, hotkey_id: int, modifiers: int, vk: int, callback: Callable[[], None]) -> None:
        self._bindings[hotkey_id] = (modifiers | MOD_NOREPEAT, vk, callback)

    def start(self) -> bool:
        if sys.platform != "win32" or self._running:
            return False
        self._running = True
        self._ready.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.5)
        return self._running

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if sys.platform == "win32" and self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = 0

    def _loop(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()
        self._registered_ids = []

        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        for hk_id, (mods, vk, _) in self._bindings.items():
            if user32.RegisterHotKey(None, hk_id, mods, vk):
                self._registered_ids.append(hk_id)

        self._ready.set()

        while self._running:
            res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if res <= 0:
                break
            if msg.message == WM_HOTKEY:
                entry = self._bindings.get(int(msg.wParam))
                if entry is not None:
                    try:
                        self._dispatch(entry[2])
                    except Exception:
                        pass

        for hk_id in self._registered_ids:
            try:
                user32.UnregisterHotKey(None, hk_id)
            except Exception:
                pass
        self._registered_ids = []
