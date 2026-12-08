"""v0.2 Bilingual Tactical HUD & Single-Player Autopilot for Buckshot Roulette.

Key improvements in v0.2:
- Centered dark Launcher Modal to choose `融合视窗 (Unified View)` or `独立浮窗 (Floating HUD)`
- Win32 DWM dark titlebar locked in both focused and unfocused states (no glaring white bar)
- Zero-overlap 3-column ranking grid + generous Canvas spacing + stable non-jumping card heights
- Real-time Round/Stage progress (`1/3 ~ 3/3`) & live Cash tracker
- Renamed modes: `推理模式 (Deductive)` & `GOD模式 (GOD Mode)` + live `ZH / EN` switcher
- Full-lifecycle AFK Autopilot (splash -> menu -> bathroom -> waiver -> items -> combat -> ending)
"""

from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox
from typing import List, Optional, Tuple

from engine.coach import generate_coach_report
from engine.i18n import (
    LANG_EN,
    LANG_ZH,
    format_cash,
    format_exec_event,
    item_name,
    phase_text,
    tr,
)
from engine.items import MAX_INVENTORY
from engine.solver import OptimalSolver, SolveResult
from engine.state import (
    CUFF_ACTIVE,
    CUFF_BONUS_LOCK,
    GameState,
    SHELL_BLANK,
    SHELL_LIVE,
    TURN_PLAYER,
)
from engine.telemetry import (
    TelemetryBridgeClient,
    TelemetrySnapshot,
    action_to_bridge_command,
    get_app_icon_path,
    get_steam_launch_option_str,
    launch_game_with_bridge,
)
from ui.win32_utils import (
    GlobalHotkeyManager,
    VK_F8,
    VK_F9,
    VK_F10,
    WindowDocker,
    apply_dark_titlebar,
    enable_dpi_awareness,
    set_window_topmost,
)

# ---------- Palette (Obsidian Tactical HUD) ----------

BG_ROOT = "#080b10"
BG_HOST = "#05070a"
BG_CARD = "#101620"
BG_INNER = "#151d2a"
BG_HOVER = "#1e293b"
BORDER = "#1f2a3c"
BORDER_BRIGHT = "#334155"

FG_MAIN = "#f1f5f9"
FG_SUB = "#94a3b8"
FG_DIM = "#64748b"

RED = "#ef4444"
RED_BG = "#2b1317"
BLUE = "#3b82f6"
BLUE_BG = "#12213c"
GREEN = "#10b981"
GREEN_BG = "#0d2b22"
AMBER = "#f59e0b"
AMBER_BG = "#2e200a"
VIOLET = "#a855f7"
VIOLET_BG = "#26143a"
GOLD = "#fbbf24"
GOLD_BG = "#2d230a"

F_TITLE = ("Microsoft YaHei UI", 10, "bold")
F_LAUNCH_H1 = ("Microsoft YaHei UI", 14, "bold")
F_HERO = ("Microsoft YaHei UI", 14, "bold")
F_BOLD = ("Microsoft YaHei UI", 9, "bold")
F_SMALL = ("Microsoft YaHei UI", 8)
F_MONO = ("Consolas", 9, "bold")
F_MONO_SM = ("Consolas", 8, "bold")
F_MONO_LG = ("Consolas", 12, "bold")


def _wr_colors(wr: float) -> Tuple[str, str]:
    if wr >= 0.70:
        return GREEN, GREEN_BG
    if wr >= 0.45:
        return AMBER, AMBER_BG
    return RED, RED_BG


def _kind_colors(kind: str) -> Tuple[str, str]:
    return {
        "green": (GREEN_BG, GREEN),
        "amber": (AMBER_BG, AMBER),
        "blue": (BLUE_BG, BLUE),
        "violet": (VIOLET_BG, "#d8b4fe"),
        "red": (RED_BG, RED),
    }.get(kind, (BG_INNER, FG_SUB))


def _apply_window_icon(win: tk.Tk) -> None:
    ico = get_app_icon_path()
    if ico:
        try:
            win.iconbitmap(default=ico)
        except Exception:
            pass


# ---------- Centered Elegant Launch Mode Selector ----------


def show_launcher_dialog(initial_lang: str = LANG_ZH) -> Optional[Tuple[str, str]]:
    """Show centered dark launcher modal to select Unified View or Floating HUD.

    Returns `(view_mode, lang)` where `view_mode` is `"unified"` or `"floating"`,
    or `None` if user closed the dialog.
    """
    choice: dict = {"mode": None, "lang": initial_lang}

    dlg = tk.Tk()
    dlg.configure(bg=BG_ROOT)
    dlg.resizable(False, False)
    _apply_window_icon(dlg)

    def _select(mode: str) -> None:
        choice["mode"] = mode
        dlg.destroy()

    def _toggle_lang() -> None:
        choice["lang"] = LANG_EN if choice["lang"] == LANG_ZH else LANG_ZH
        _refresh_texts()

    outer = tk.Frame(dlg, bg=BG_ROOT, padx=22, pady=18)
    outer.pack(fill="both", expand=True)

    # Top header
    hdr = tk.Frame(outer, bg=BG_ROOT)
    hdr.pack(fill="x")
    lbl_title = tk.Label(hdr, text="", bg=BG_ROOT, fg=FG_MAIN, font=F_LAUNCH_H1, anchor="w")
    lbl_title.pack(side="left")

    btn_lang = tk.Button(
        hdr,
        text="EN",
        command=_toggle_lang,
        bg=BG_INNER,
        fg=FG_SUB,
        activebackground=BG_HOVER,
        activeforeground=FG_MAIN,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER_BRIGHT,
        font=F_SMALL,
        padx=10,
        pady=3,
        cursor="hand2",
    )
    btn_lang.pack(side="right")

    lbl_sub = tk.Label(outer, text="", bg=BG_ROOT, fg=FG_SUB, font=F_SMALL, anchor="w")
    lbl_sub.pack(fill="x", pady=(4, 16))

    # Two mode cards
    cards = tk.Frame(outer, bg=BG_ROOT)
    cards.pack(fill="both", expand=True)
    cards.columnconfigure(0, weight=1, uniform="mcard")
    cards.columnconfigure(1, weight=1, uniform="mcard")

    def _make_mode_card(col: int, accent: str, accent_bg: str, mode_key: str) -> Tuple[tk.Label, tk.Label, tk.Button]:
        card = tk.Frame(
            cards,
            bg=BG_CARD,
            padx=16,
            pady=16,
            highlightbackground=BORDER_BRIGHT,
            highlightthickness=1,
        )
        card.grid(row=0, column=col, sticky="nsew", padx=(0, 8) if col == 0 else (8, 0))

        bar = tk.Frame(card, bg=accent, height=3)
        bar.pack(fill="x", pady=(0, 12))

        t_lbl = tk.Label(card, text="", bg=BG_CARD, fg=FG_MAIN, font=("Microsoft YaHei UI", 12, "bold"), anchor="w")
        t_lbl.pack(fill="x")

        d_lbl = tk.Label(
            card,
            text="",
            bg=BG_CARD,
            fg=FG_SUB,
            font=F_SMALL,
            anchor="nw",
            justify="left",
            wraplength=245,
            height=4,
        )
        d_lbl.pack(fill="x", pady=(8, 14))

        cta = tk.Button(
            card,
            text="",
            command=lambda: _select(mode_key),
            bg=accent_bg,
            fg=accent,
            activebackground=accent,
            activeforeground=BG_ROOT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=accent,
            font=F_BOLD,
            padx=12,
            pady=6,
            cursor="hand2",
        )
        cta.pack(fill="x")

        def _hover_in(_e):
            card.config(highlightbackground=accent)

        def _hover_out(_e):
            card.config(highlightbackground=BORDER_BRIGHT)

        card.bind("<Enter>", _hover_in)
        card.bind("<Leave>", _hover_out)
        return t_lbl, d_lbl, cta

    u_title, u_desc, u_cta = _make_mode_card(0, GREEN, GREEN_BG, "unified")
    f_title, f_desc, f_cta = _make_mode_card(1, BLUE, BLUE_BG, "floating")

    def _refresh_texts() -> None:
        lg = choice["lang"]
        dlg.title(tr("app_title", lg))
        lbl_title.config(text=tr("launcher_title", lg))
        lbl_sub.config(text=tr("launcher_sub", lg))
        btn_lang.config(text="中文" if lg == LANG_EN else "EN")
        u_title.config(text=tr("mode_unified_title", lg))
        u_desc.config(text=tr("mode_unified_sub", lg))
        u_cta.config(text=tr("mode_unified_cta", lg))
        f_title.config(text=tr("mode_floating_title", lg))
        f_desc.config(text=tr("mode_floating_sub", lg))
        f_cta.config(text=tr("mode_floating_cta", lg))

    _refresh_texts()
    dlg.update_idletasks()
    w = max(620, outer.winfo_reqwidth() + 12)
    h = outer.winfo_reqheight() + 12
    sx = (dlg.winfo_screenwidth() - w) // 2
    sy = (dlg.winfo_screenheight() - h) // 2
    dlg.geometry(f"{w}x{h}+{max(0, sx)}+{max(0, sy)}")
    apply_dark_titlebar(dlg, BG_ROOT, BORDER_BRIGHT, FG_MAIN)
    set_window_topmost(dlg, True)

    dlg.mainloop()
    if choice["mode"] is None:
        return None
    return choice["mode"], choice["lang"]


# ---------- Main Tactical HUD Application (Unified View & Floating HUD) ----------


class BuckshotHUDApp:
    """v0.2 Bilingual HUD supporting both Unified View (embedded game) and Floating HUD."""

    def __init__(self, root: tk.Tk, view_mode: str = "floating", lang: str = LANG_ZH) -> None:
        self.root = root
        self.view_mode: str = view_mode if view_mode in ("unified", "floating") else "floating"
        self.lang: str = lang if lang in (LANG_ZH, LANG_EN) else LANG_ZH
        self.root.configure(bg=BG_ROOT)
        _apply_window_icon(self.root)

        # Core telemetry & solver state
        self.state: Optional[GameState] = None
        self._solved_state: Optional[GameState] = None
        self.last_result: Optional[SolveResult] = None
        self._solve_seq: int = 0
        self._latest_snap: Optional[TelemetrySnapshot] = None
        self.telemetry_status: str = "disconnected"
        self.current_phase: str = "menu"

        # Live cash tracking
        self.current_cash: int = 0

        # Strategy & autopilot state
        self.intel_mode: str = "fair"       # "fair" (推理模式) | "full" (GOD模式)
        self.auto_game_mode: str = "double" # "double" | "classic"
        self.autopilot_enabled: bool = False
        self.auto_continue_var = tk.BooleanVar(value=True)
        self._last_ap_status_msg: str = ""

        # Autopilot anti-stuck state
        self._last_cmd_sent_ts: float = 0.0
        self._last_combat_key: Optional[tuple] = None
        self._combat_retry_idx: int = 0
        self._combat_wait_since: float = 0.0

        # Window & docking state
        self.topmost_enabled: bool = (self.view_mode == "floating")
        self.alpha_var = tk.DoubleVar(value=0.96)
        self.compact_mode: bool = False
        self.fullscreen_unified: bool = False
        self.hidden_by_hotkey: bool = False
        self._saved_floating_geo: str = ""
        self.docker = WindowDocker()
        self._auto_dock_pending: bool = (self.view_mode == "unified")
        self._dock_preparing_hwnd: int = 0

        # Bidirectional UDP bridge
        self.bridge = TelemetryBridgeClient(
            lambda snap: self.root.after(0, lambda s=snap: self._on_telemetry(s))
        )
        self.bridge.start()

        # Global hotkeys (F8 hide, F9 compact, F10 autopilot)
        self.hotkeys = GlobalHotkeyManager(lambda cb: self.root.after(0, cb))
        self.hotkeys.add_hotkey(1, 0, VK_F8, self.toggle_visibility)
        self.hotkeys.add_hotkey(2, 0, VK_F9, self.toggle_compact)
        self.hotkeys.add_hotkey(3, 0, VK_F10, self.toggle_autopilot)
        self.hotkeys.start()

        # Main workspace container (hosts optional Left Game Pane + Right HUD Pane)
        self.workspace_frame = tk.Frame(self.root, bg=BG_ROOT)
        self.compact_frame = tk.Frame(self.root, bg=BG_ROOT, highlightbackground=BORDER_BRIGHT, highlightthickness=1)

        # Left pane (Unified View game embed host)
        self.game_host_pane = tk.Frame(self.workspace_frame, bg=BG_HOST)
        self._build_game_host_placeholder()
        self.game_host_pane.bind("<Configure>", self._on_host_pane_resize)

        # Right pane (Main HUD panel — fixed stable width!)
        self.hud_panel = tk.Frame(self.workspace_frame, bg=BG_ROOT)
        self._build_hud_panel()
        self._build_compact_ui()

        self.workspace_frame.pack(fill="both", expand=True)
        self._apply_view_mode_layout(initial=True)
        self._apply_language()
        self._render_idle()

        # Apply Win32 dark titlebar (keeps titlebar obsidian even when unfocused!)
        apply_dark_titlebar(self.root, BG_ROOT, BORDER_BRIGHT, FG_MAIN)
        self._apply_topmost()
        self._apply_opacity()
        self.root.bind("<F11>", lambda _e: self.toggle_unified_fullscreen())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Background UI loops: autopilot (220ms) + unified window docker watcher (500ms)
        self.root.after(220, self._autopilot_tick)
        self.root.after(500, self._docker_watch_tick)

    # ---------- Widget Factories ----------

    def _pill_btn(
        self,
        parent,
        text: str,
        command,
        bg: str = BG_INNER,
        fg: str = FG_MAIN,
        border: str = BORDER,
        font=F_SMALL,
        padx: int = 8,
        pady: int = 3,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=BG_HOVER,
            activeforeground=FG_MAIN,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=border,
            font=font,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )

    def _card(self, parent, padx: int = 10, pady: int = 7, border: str = BORDER) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=BG_CARD,
            padx=padx,
            pady=pady,
            highlightbackground=border,
            highlightthickness=1,
        )

    # ---------- Left Game Host Placeholder (Unified View) ----------

    def _build_game_host_placeholder(self) -> None:
        self.host_placeholder = tk.Frame(self.game_host_pane, bg=BG_HOST)
        self.host_placeholder.place(relx=0.5, rely=0.5, anchor="center")

        self.host_wait_title_lbl = tk.Label(
            self.host_placeholder,
            text="",
            bg=BG_HOST,
            fg=FG_MAIN,
            font=("Microsoft YaHei UI", 13, "bold"),
        )
        self.host_wait_title_lbl.pack(pady=(0, 6))

        self.host_wait_sub_lbl = tk.Label(
            self.host_placeholder,
            text="",
            bg=BG_HOST,
            fg=FG_SUB,
            font=F_SMALL,
            wraplength=420,
            justify="center",
        )
        self.host_wait_sub_lbl.pack(pady=(0, 16))

        btn_row = tk.Frame(self.host_placeholder, bg=BG_HOST)
        btn_row.pack()

        self.host_launch_btn = self._pill_btn(
            btn_row,
            "",
            self._launch_game,
            bg=GREEN_BG,
            fg=GREEN,
            border=GREEN,
            font=F_BOLD,
            padx=14,
            pady=7,
        )
        self.host_launch_btn.pack(side="left", padx=(0, 8))

        self.host_dock_btn = self._pill_btn(
            btn_row,
            "",
            self._try_attach_game_window,
            bg=BLUE_BG,
            fg=BLUE,
            border=BLUE,
            font=F_BOLD,
            padx=14,
            pady=7,
        )
        self.host_dock_btn.pack(side="left")

    # ---------- Right HUD Panel Construction (Zero-Overlap, Constant Height!) ----------

    def _build_hud_panel(self) -> None:
        px = 9

        # 1. HEADER CARD
        hdr = self._card(self.hud_panel, padx=10, pady=7)
        hdr.pack(fill="x", padx=px, pady=(8, 5))

        h_top = tk.Frame(hdr, bg=BG_CARD)
        h_top.pack(fill="x")

        self.status_dot = tk.Label(h_top, text="●", bg=BG_CARD, fg=FG_DIM, font=("Segoe UI", 10))
        self.status_dot.pack(side="left")

        self.status_lbl = tk.Label(h_top, text="", bg=BG_CARD, fg=FG_MAIN, font=F_TITLE, anchor="w")
        self.status_lbl.pack(side="left", padx=(4, 6), fill="x", expand=True)

        self.lang_btn = self._pill_btn(h_top, "EN", self.toggle_language, fg=FG_SUB, padx=6, pady=2)
        self.lang_btn.pack(side="right", padx=(4, 0))

        self.view_switch_btn = self._pill_btn(h_top, "", self.toggle_view_mode, bg=BLUE_BG, fg=BLUE, border=BLUE, padx=7, pady=2)
        self.view_switch_btn.pack(side="right", padx=(4, 0))

        self.compact_btn = self._pill_btn(h_top, "", self.toggle_compact, padx=7, pady=2)
        self.compact_btn.pack(side="right", padx=(4, 0))

        self.launch_btn = self._pill_btn(h_top, "", self._launch_game, bg=GREEN_BG, fg=GREEN, border=GREEN, font=F_BOLD, padx=8, pady=2)
        self.launch_btn.pack(side="right")

        h_bot = tk.Frame(hdr, bg=BG_CARD)
        h_bot.pack(fill="x", pady=(6, 0))

        # Segmented Info Mode: 推理模式 | GOD模式
        seg = tk.Frame(h_bot, bg=BG_ROOT, padx=2, pady=2, highlightbackground=BORDER, highlightthickness=1)
        seg.pack(side="left")

        self.btn_mode_fair = tk.Button(
            seg,
            text="",
            command=lambda: self.set_intel_mode("fair"),
            bg=GREEN_BG,
            fg=GREEN,
            activebackground=GREEN_BG,
            activeforeground=GREEN,
            relief="flat",
            bd=0,
            font=F_BOLD,
            padx=10,
            pady=2,
            cursor="hand2",
        )
        self.btn_mode_fair.pack(side="left")

        self.btn_mode_full = tk.Button(
            seg,
            text="",
            command=lambda: self.set_intel_mode("full"),
            bg=BG_ROOT,
            fg=FG_SUB,
            activebackground=VIOLET_BG,
            activeforeground="#d8b4fe",
            relief="flat",
            bd=0,
            font=F_SMALL,
            padx=10,
            pady=2,
            cursor="hand2",
        )
        self.btn_mode_full.pack(side="left")

        self.steam_opt_btn = self._pill_btn(h_bot, "", self._copy_steam_opt, fg=FG_SUB, padx=7, pady=2)
        self.steam_opt_btn.pack(side="right")

        self.alpha_scale = tk.Scale(
            h_bot,
            from_=0.55,
            to=1.0,
            resolution=0.05,
            orient="horizontal",
            variable=self.alpha_var,
            command=lambda _: self._apply_opacity(),
            showvalue=False,
            length=58,
            bg=BG_CARD,
            troughcolor=BG_ROOT,
            highlightthickness=0,
            bd=0,
            sliderlength=11,
        )
        self.alpha_scale.pack(side="right", padx=(2, 6))
        self.alpha_lbl = tk.Label(h_bot, text="", bg=BG_CARD, fg=FG_DIM, font=F_SMALL)
        self.alpha_lbl.pack(side="right", padx=(6, 1))

        self.pin_btn = self._pill_btn(h_bot, "", self.toggle_topmost, bg=BLUE_BG, fg=BLUE, border=BLUE, padx=7, pady=2)
        self.pin_btn.pack(side="right")

        # 2. AUTOPILOT BAR (Fixed Height)
        ap = self._card(self.hud_panel, padx=10, pady=7)
        ap.pack(fill="x", padx=px, pady=(0, 5))
        self.ap_card = ap

        ap_top = tk.Frame(ap, bg=BG_CARD)
        ap_top.pack(fill="x")

        self.ap_btn = self._pill_btn(
            ap_top,
            "",
            self.toggle_autopilot,
            bg=BG_INNER,
            fg=FG_MAIN,
            border=BORDER_BRIGHT,
            font=F_BOLD,
            padx=10,
            pady=3,
        )
        self.ap_btn.pack(side="left")

        self.auto_cont_cb = tk.Checkbutton(
            ap_top,
            text="",
            variable=self.auto_continue_var,
            bg=BG_CARD,
            fg=FG_SUB,
            selectcolor=BG_ROOT,
            activebackground=BG_CARD,
            activeforeground=FG_MAIN,
            font=F_SMALL,
        )
        self.auto_cont_cb.pack(side="right")

        self.auto_mode_btn = self._pill_btn(
            ap_top,
            "",
            self.toggle_auto_game_mode,
            bg=VIOLET_BG,
            fg="#d8b4fe",
            border=VIOLET,
            padx=7,
            pady=2,
        )
        self.auto_mode_btn.pack(side="right", padx=(0, 6))

        self.ap_log_lbl = tk.Label(ap, text="", bg=BG_CARD, fg=FG_DIM, font=F_SMALL, anchor="w", height=1)
        self.ap_log_lbl.pack(fill="x", pady=(5, 0))

        # 3. OPTIMAL RECOMMENDATION CARD (Zero-Overlap 3-Col Grid + Fixed Non-Jumping Height!)
        hero = self._card(self.hud_panel, padx=11, pady=8, border=BORDER_BRIGHT)
        hero.pack(fill="x", padx=px, pady=(0, 5))
        self.hero_card = hero

        hero_hdr = tk.Frame(hero, bg=BG_CARD)
        hero_hdr.pack(fill="x")
        self.sec_rec_lbl = tk.Label(hero_hdr, text="", bg=BG_CARD, fg=FG_DIM, font=F_SMALL)
        self.sec_rec_lbl.pack(side="left")
        self.solve_meta_lbl = tk.Label(hero_hdr, text="", bg=BG_CARD, fg=FG_DIM, font=F_SMALL)
        self.solve_meta_lbl.pack(side="right")

        hero_main = tk.Frame(hero, bg=BG_CARD)
        hero_main.pack(fill="x", pady=(2, 2))

        self.hero_action_lbl = tk.Label(hero_main, text="", bg=BG_CARD, fg=FG_SUB, font=F_HERO, anchor="w")
        self.hero_action_lbl.pack(side="left", fill="x", expand=True)

        self.hero_wr_pill = tk.Label(hero_main, text="--%", bg=BG_INNER, fg=FG_SUB, font=F_MONO_LG, padx=9, pady=2)
        self.hero_wr_pill.pack(side="right")

        # Fixed 2-line preview so height NEVER jitters!
        self.hero_plan_lbl = tk.Label(
            hero,
            text="",
            bg=BG_CARD,
            fg=FG_SUB,
            font=F_SMALL,
            anchor="nw",
            justify="left",
            wraplength=510,
            height=2,
        )
        self.hero_plan_lbl.pack(fill="x", pady=(2, 5))

        # Strict 3-Column Non-Overlapping Candidate Action Ranking (3 fixed rows!)
        self.rank_frame = tk.Frame(hero, bg=BG_INNER, padx=8, pady=5, highlightbackground=BORDER, highlightthickness=1)
        self.rank_frame.pack(fill="x")
        self.rank_frame.columnconfigure(0, weight=0)
        self.rank_frame.columnconfigure(1, weight=1)
        self.rank_frame.columnconfigure(2, weight=0)

        self.rank_rows: List[Tuple[tk.Label, tk.Canvas, tk.Label]] = []
        for r in range(3):
            lbl_act = tk.Label(self.rank_frame, text="", bg=BG_INNER, fg=FG_SUB, font=F_SMALL, width=19, anchor="w")
            lbl_act.grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            bar_cv = tk.Canvas(self.rank_frame, height=10, width=110, bg=BG_ROOT, highlightthickness=0)
            bar_cv.grid(row=r, column=1, sticky="ew", padx=4, pady=2)
            lbl_pct = tk.Label(self.rank_frame, text="", bg=BG_INNER, fg=FG_DIM, font=F_MONO_SM, width=16, anchor="e")
            lbl_pct.grid(row=r, column=2, sticky="e", padx=(8, 0), pady=2)
            self.rank_rows.append((lbl_act, bar_cv, lbl_pct))
        self.rank_frame.bind("<Configure>", lambda _e: self.last_result and self._render_rank_rows(self.last_result))

        # Constant-Height Scrollable Coach Box (zero window height jitter!)
        coach_hdr = tk.Frame(hero, bg=BG_CARD)
        coach_hdr.pack(fill="x", pady=(6, 2))
        self.sec_coach_lbl = tk.Label(coach_hdr, text="", bg=BG_CARD, fg=FG_DIM, font=F_SMALL, anchor="w")
        self.sec_coach_lbl.pack(side="left")

        coach_wrap = tk.Frame(hero, bg=BG_INNER, highlightbackground=BORDER, highlightthickness=1)
        coach_wrap.pack(fill="x")
        self.coach_text = tk.Text(
            coach_wrap,
            height=4,
            bg=BG_INNER,
            fg=FG_SUB,
            font=F_SMALL,
            wrap="word",
            relief="flat",
            bd=0,
            padx=8,
            pady=5,
            state="disabled",
            cursor="arrow",
        )
        self.coach_text.pack(fill="x", expand=True)

        # 4. LIVE ARENA STATE CARD (Round/Turn + Cash + HP + Shells + Both Sides' Items)
        arena = self._card(self.hud_panel, padx=11, pady=8)
        arena.pack(fill="both", expand=True, padx=px, pady=(0, 8))

        # Row A: Section Title + Round/Turn & Buff Badges
        ar_top = tk.Frame(arena, bg=BG_CARD)
        ar_top.pack(fill="x")
        self.sec_arena_lbl = tk.Label(ar_top, text="", bg=BG_CARD, fg=FG_DIM, font=F_SMALL)
        self.sec_arena_lbl.pack(side="left")
        self.badges_frame = tk.Frame(ar_top, bg=BG_CARD)
        self.badges_frame.pack(side="right")

        # Row B: Round/Turn Progress & Cash Tracker Strip
        meta_bar = tk.Frame(arena, bg=BG_INNER, padx=8, pady=4, highlightbackground=BORDER, highlightthickness=1)
        meta_bar.pack(fill="x", pady=(5, 6))

        self.round_progress_lbl = tk.Label(meta_bar, text="--", bg=BG_INNER, fg=FG_MAIN, font=F_BOLD, anchor="w")
        self.round_progress_lbl.pack(side="left")

        self.cash_lbl = tk.Label(meta_bar, text="", bg=GOLD_BG, fg=GOLD, font=F_MONO_SM, padx=7, pady=1, anchor="e")
        self.cash_lbl.pack(side="right")

        # Row C: Generously Spaced HP Charge Bars Canvas
        self.hp_canvas = tk.Canvas(arena, width=510, height=46, bg=BG_CARD, highlightthickness=0)
        self.hp_canvas.pack(fill="x", pady=(0, 6))
        self.hp_canvas.bind("<Configure>", lambda _e: self.state and self._draw_hp_bars(self.state))

        # Row D: Live Shotgun Chamber Strip (Generous Spacing — No Overlap!)
        ch_hdr = tk.Frame(arena, bg=BG_CARD)
        ch_hdr.pack(fill="x")
        self.chamber_lbl = tk.Label(ch_hdr, text="", bg=BG_CARD, fg=FG_MAIN, font=F_BOLD, anchor="w")
        self.chamber_lbl.pack(side="left")
        self.chamber_prob_lbl = tk.Label(ch_hdr, text="", bg=BG_CARD, fg=AMBER, font=F_MONO, anchor="e")
        self.chamber_prob_lbl.pack(side="right")

        self.shell_canvas = tk.Canvas(arena, width=510, height=62, bg=BG_INNER, highlightthickness=0)
        self.shell_canvas.pack(fill="x", pady=(4, 8))
        self.shell_canvas.bind("<Configure>", lambda _e: self.state and self._draw_shells(self.state))

        # Row E: Both Sides' Real-Time Table Items (DPI-Measured Constant Height for 3 Rows!)
        chip_line_h = tkfont.Font(font=F_SMALL).metrics("linespace")
        hdr_line_h = tkfont.Font(font=F_BOLD).metrics("linespace")
        item_box_h = hdr_line_h + 3 * (chip_line_h + 10) + 18

        items_row = tk.Frame(arena, bg=BG_CARD)
        items_row.pack(fill="x")
        items_row.columnconfigure(0, weight=1, uniform="ibox")
        items_row.columnconfigure(1, weight=1, uniform="ibox")

        p_box = tk.Frame(items_row, bg=BG_INNER, padx=8, pady=6, height=item_box_h, highlightbackground=BORDER, highlightthickness=1)
        p_box.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        p_box.pack_propagate(False)
        self.p_items_hdr = tk.Label(p_box, text="", bg=BG_INNER, fg=GREEN, font=F_BOLD, anchor="w")
        self.p_items_hdr.pack(fill="x", pady=(0, 4))
        self.p_chips_frame = tk.Frame(p_box, bg=BG_INNER)
        self.p_chips_frame.pack(fill="both", expand=True)

        d_box = tk.Frame(items_row, bg=BG_INNER, padx=8, pady=6, height=item_box_h, highlightbackground=BORDER, highlightthickness=1)
        d_box.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        d_box.pack_propagate(False)
        self.d_items_hdr = tk.Label(d_box, text="", bg=BG_INNER, fg=RED, font=F_BOLD, anchor="w")
        self.d_items_hdr.pack(fill="x", pady=(0, 4))
        self.d_chips_frame = tk.Frame(d_box, bg=BG_INNER)
        self.d_chips_frame.pack(fill="both", expand=True)

    # ---------- Compact Floating Bar (F9) ----------

    def _build_compact_ui(self) -> None:
        top = tk.Frame(self.compact_frame, bg=BG_CARD, padx=9, pady=5)
        top.pack(fill="x")

        self.cmp_dot = tk.Label(top, text="●", bg=BG_CARD, fg=FG_DIM, font=("Segoe UI", 9))
        self.cmp_dot.pack(side="left")
        self.cmp_info_lbl = tk.Label(top, text="", bg=BG_CARD, fg=FG_SUB, font=F_SMALL, anchor="w")
        self.cmp_info_lbl.pack(side="left", padx=(4, 6), fill="x", expand=True)

        self.cmp_wr_lbl = tk.Label(top, text="--%", bg=BG_INNER, fg=FG_SUB, font=F_MONO, padx=6, pady=1)
        self.cmp_wr_lbl.pack(side="left", padx=(0, 4))

        self.cmp_mode_btn = self._pill_btn(top, "", self.toggle_intel_mode, bg=GREEN_BG, fg=GREEN, border=GREEN, padx=6, pady=1)
        self.cmp_mode_btn.pack(side="left", padx=(0, 4))

        self.cmp_ap_btn = self._pill_btn(top, "", self.toggle_autopilot, padx=6, pady=1)
        self.cmp_ap_btn.pack(side="left", padx=(0, 4))

        self.cmp_expand_btn = self._pill_btn(top, "", self.toggle_compact, bg=BLUE_BG, fg=BLUE, border=BLUE, padx=6, pady=1)
        self.cmp_expand_btn.pack(side="right")

        bot = tk.Frame(self.compact_frame, bg=BG_ROOT, padx=10, pady=6)
        bot.pack(fill="x")
        self.cmp_action_lbl = tk.Label(bot, text="", bg=BG_ROOT, fg=FG_MAIN, font=("Microsoft YaHei UI", 12, "bold"), anchor="w")
        self.cmp_action_lbl.pack(side="left", fill="x", expand=True)
        self.cmp_sub_lbl = tk.Label(bot, text="F10", bg=BG_ROOT, fg=FG_DIM, font=F_SMALL, anchor="e")
        self.cmp_sub_lbl.pack(side="right")

    # ---------- View Mode Layout (Unified View vs Floating HUD) ----------

    def _apply_view_mode_layout(self, initial: bool = False) -> None:
        self.game_host_pane.pack_forget()
        self.hud_panel.pack_forget()

        self.root.update_idletasks()
        scr_w = self.root.winfo_screenwidth()
        scr_h = self.root.winfo_screenheight()

        if self.view_mode == "unified":
            if self.compact_mode:
                self.compact_frame.pack_forget()
                self.workspace_frame.pack(fill="both", expand=True)
                self.compact_mode = False

            # HUD right panel gets its exact natural required width; left pane fills the rest!
            self.hud_panel.pack(side="right", fill="y")
            self.game_host_pane.pack(side="left", fill="both", expand=True)
            self.root.update_idletasks()

            hud_w = max(540, self.hud_panel.winfo_reqwidth() + 8)
            hud_h = self.hud_panel.winfo_reqheight() + 14
            # Target a crisp 16:9 left pane matching HUD height!
            target_h = min(scr_h - 60, max(hud_h, 720))
            ideal_game_w = int(round(target_h * 16.0 / 9.0))
            game_w = max(720, min(ideal_game_w, scr_w - hud_w - 40))
            total_w = min(scr_w - 24, game_w + hud_w)
            total_h = target_h

            sx = max(10, (scr_w - total_w) // 2)
            sy = max(10, (scr_h - total_h) // 2)
            # Keep minsize generous & flexible so user can freely drag-resize smaller OR larger!
            self.root.minsize(hud_w + 360, min(hud_h, scr_h - 80))
            self.root.resizable(True, True)
            self.root.geometry(f"{total_w}x{total_h}+{sx}+{sy}")

            self.topmost_enabled = False
            self.fullscreen_unified = False
            self.root.attributes("-fullscreen", False)
            self.compact_btn.pack_forget()
            self._auto_dock_pending = True
            self._dock_preparing_hwnd = 0
            self.root.after(150, self._try_attach_game_window)
        else:
            # Detach embedded game cleanly back to desktop if currently docked
            self.fullscreen_unified = False
            self.root.attributes("-fullscreen", False)
            if self.docker.is_attached_alive():
                self.bridge.send_command({"cmd": "end_dock"})
            self.docker.detach()
            self._auto_dock_pending = False
            self._dock_preparing_hwnd = 0
            self.hud_panel.pack(fill="both", expand=True)
            self.root.update_idletasks()

            hud_w = max(555, self.hud_panel.winfo_reqwidth() + 12)
            hud_h = self.hud_panel.winfo_reqheight() + 14
            final_w = min(hud_w, scr_w - 40)
            final_h = min(hud_h, scr_h - 60)

            self.root.minsize(min(500, final_w), min(final_h, scr_h - 70))
            if self._saved_floating_geo and not initial:
                pos = self._saved_floating_geo.split("+", 1)
                pos_str = ("+" + pos[1]) if len(pos) > 1 else f"+{max(16, scr_w - final_w - 24)}+24"
            else:
                pos_str = f"+{max(16, scr_w - final_w - 24)}+24"
            self.root.geometry(f"{final_w}x{final_h}{pos_str}")
            self.topmost_enabled = True
            if not self.compact_btn.winfo_ismapped():
                self.compact_btn.pack(side="right", padx=(4, 0))

        self._apply_topmost()
        self._apply_opacity()
        self._refresh_window_control_labels()
        apply_dark_titlebar(self.root, BG_ROOT, BORDER_BRIGHT, FG_MAIN)

    def toggle_unified_fullscreen(self) -> None:
        if self.view_mode != "unified":
            return
        self.fullscreen_unified = not self.fullscreen_unified
        self.root.attributes("-fullscreen", self.fullscreen_unified)
        self.root.after(80, self._sync_docked_size)

    def toggle_view_mode(self) -> None:
        if self.view_mode == "floating":
            self._saved_floating_geo = self.root.geometry()
            self.view_mode = "unified"
        else:
            self.view_mode = "floating"
        self._apply_view_mode_layout(initial=False)

    def _on_host_pane_resize(self, event) -> None:
        if self.view_mode == "unified" and self.docker.is_attached_alive():
            self.docker.resize(event.width, event.height)

    def _try_attach_game_window(self) -> bool:
        if self.view_mode != "unified":
            return False
        if self.docker.is_attached_alive():
            self.host_placeholder.place_forget()
            self.docker.resize(self.game_host_pane.winfo_width(), self.game_host_pane.winfo_height())
            return True
        hwnd = self.docker.find_game_hwnd("Buckshot Roulette")
        if not hwnd:
            return False

        # Two-stage clean dock:
        # Stage 1: Tell Godot to switch to resizable borderless windowed ONCE *before* SetParent,
        #          so Godot never wipes WS_CHILD or resets coordinates afterwards!
        if self._dock_preparing_hwnd != hwnd:
            self._dock_preparing_hwnd = hwnd
            self.bridge.send_command({"cmd": "prepare_dock"})
            self.root.after(200, lambda h=hwnd: self._complete_attach(h))
            return True
        return False

    def _complete_attach(self, hwnd: int) -> None:
        if self.view_mode != "unified":
            self._dock_preparing_hwnd = 0
            return
        if self.docker.is_attached_alive():
            self._dock_preparing_hwnd = 0
            return
        ok = self.docker.attach(hwnd, self.game_host_pane)
        self._dock_preparing_hwnd = 0
        if ok:
            self.host_placeholder.place_forget()
            self._auto_dock_pending = False
            self.root.after(120, self._sync_docked_size)
            self.root.after(400, self._sync_docked_size)

    def _sync_docked_size(self) -> None:
        if self.view_mode == "unified" and self.docker.is_attached_alive():
            self.root.update_idletasks()
            self.docker.resize(self.game_host_pane.winfo_width(), self.game_host_pane.winfo_height())

    def _docker_watch_tick(self) -> None:
        try:
            if self.view_mode == "unified":
                if self.docker.is_attached_alive():
                    self.host_placeholder.place_forget()
                    self.docker.resize(self.game_host_pane.winfo_width(), self.game_host_pane.winfo_height())
                else:
                    if not self.host_placeholder.winfo_ismapped():
                        self.host_placeholder.place(relx=0.5, rely=0.5, anchor="center")
                    if self._auto_dock_pending or self.telemetry_status in ("booted", "menu", "in_game"):
                        self._try_attach_game_window()
        finally:
            self.root.after(500, self._docker_watch_tick)

    # ---------- Language & Control Updates ----------

    def toggle_language(self) -> None:
        self.lang = LANG_EN if self.lang == LANG_ZH else LANG_ZH
        self._apply_language()
        if self.state is not None:
            self._render_arena_state()
            self._trigger_solve()
        else:
            self._render_idle()

    def _apply_language(self) -> None:
        lg = self.lang
        self.root.title(tr("app_title", lg))
        self.lang_btn.config(text="中文" if lg == LANG_EN else "EN")
        self.launch_btn.config(text=tr("btn_launch", lg))
        self.steam_opt_btn.config(text=tr("btn_steam_opt", lg))
        self.compact_btn.config(text=tr("btn_compact", lg))
        self.cmp_expand_btn.config(text=tr("btn_expand", lg))
        self.alpha_lbl.config(text=tr("lbl_alpha", lg))
        self.btn_mode_fair.config(text=tr("intel_deductive", lg))
        self.btn_mode_full.config(text=tr("intel_god", lg))
        self.auto_cont_cb.config(text=tr("ap_auto_cont", lg))
        self.sec_rec_lbl.config(text=tr("sec_rec", lg))
        self.sec_coach_lbl.config(text=tr("sec_coach", lg))
        self.sec_arena_lbl.config(text=tr("sec_arena", lg))
        self.host_wait_title_lbl.config(text=tr("host_wait_title", lg))
        self.host_wait_sub_lbl.config(text=tr("host_wait_sub", lg))
        self.host_launch_btn.config(text=tr("host_btn_launch", lg))
        self.host_dock_btn.config(text=tr("host_btn_dock", lg))

        self._refresh_window_control_labels()
        self._refresh_intel_mode_buttons()
        self._refresh_autopilot_buttons()
        self._refresh_cash_label()

    def _refresh_window_control_labels(self) -> None:
        lg = self.lang
        self.view_switch_btn.config(text=tr("btn_to_floating", lg) if self.view_mode == "unified" else tr("btn_to_unified", lg))
        if self.topmost_enabled:
            self.pin_btn.config(text=tr("btn_pin_on", lg), bg=BLUE_BG, fg=BLUE, highlightbackground=BLUE)
        else:
            self.pin_btn.config(text=tr("btn_pin_off", lg), bg=BG_INNER, fg=FG_DIM, highlightbackground=BORDER)

    def _refresh_intel_mode_buttons(self) -> None:
        lg = self.lang
        if self.intel_mode == "fair":
            self.btn_mode_fair.config(bg=GREEN_BG, fg=GREEN, font=F_BOLD)
            self.btn_mode_full.config(bg=BG_ROOT, fg=FG_SUB, font=F_SMALL)
            self.cmp_mode_btn.config(text=tr("intel_deductive", lg), bg=GREEN_BG, fg=GREEN, highlightbackground=GREEN)
        else:
            self.btn_mode_fair.config(bg=BG_ROOT, fg=FG_SUB, font=F_SMALL)
            self.btn_mode_full.config(bg=VIOLET_BG, fg="#d8b4fe", font=F_BOLD)
            self.cmp_mode_btn.config(text=tr("intel_god", lg), bg=VIOLET_BG, fg="#d8b4fe", highlightbackground=VIOLET)

    def _refresh_autopilot_buttons(self) -> None:
        lg = self.lang
        if self.auto_game_mode == "double":
            self.auto_mode_btn.config(text=tr("ap_entry_double", lg), bg=VIOLET_BG, fg="#d8b4fe", highlightbackground=VIOLET)
        else:
            self.auto_mode_btn.config(text=tr("ap_entry_classic", lg), bg=BLUE_BG, fg=BLUE, highlightbackground=BLUE)

        if self.autopilot_enabled:
            self.ap_btn.config(text=tr("ap_stop", lg), bg=GREEN_BG, fg=GREEN, highlightbackground=GREEN)
            self.ap_card.config(highlightbackground=GREEN)
            self.cmp_ap_btn.config(text=tr("ap_mini_on", lg), bg=GREEN_BG, fg=GREEN, highlightbackground=GREEN)
            if not self._last_ap_status_msg:
                self._set_ap_status(tr("ap_started", lg))
        else:
            self.ap_btn.config(text=tr("ap_start", lg), bg=BG_INNER, fg=FG_MAIN, highlightbackground=BORDER_BRIGHT)
            self.ap_card.config(highlightbackground=BORDER)
            self.cmp_ap_btn.config(text=tr("ap_mini_off", lg), bg=BG_INNER, fg=FG_MAIN, highlightbackground=BORDER)
            self._set_ap_status(tr("ap_standby", lg))

    def _refresh_cash_label(self) -> None:
        lg = self.lang
        self.cash_lbl.config(text=f"{tr('lbl_cash', lg)} {format_cash(self.current_cash)}")

    # ---------- Window & Mode Toggles ----------

    def _apply_topmost(self) -> None:
        set_window_topmost(self.root, self.topmost_enabled)

    def _apply_opacity(self) -> None:
        try:
            # CRITICAL: Never set alpha < 1.0 (WS_EX_LAYERED) in Unified View,
            # otherwise Windows DWM mis-clips/freezes embedded hardware Vulkan child windows!
            val = 1.0 if self.view_mode == "unified" else float(self.alpha_var.get())
            self.root.attributes("-alpha", val)
        except Exception:
            pass

    def toggle_topmost(self) -> None:
        self.topmost_enabled = not self.topmost_enabled
        self._apply_topmost()
        self._refresh_window_control_labels()

    def toggle_compact(self) -> None:
        if self.view_mode == "unified":
            return
        if not self.compact_mode:
            self._saved_floating_geo = self.root.geometry()
            self.workspace_frame.pack_forget()
            self.compact_frame.pack(fill="both", expand=True)
            self.root.update_idletasks()
            cw = max(440, self.compact_frame.winfo_reqwidth() + 12)
            ch = max(92, self.compact_frame.winfo_reqheight() + 6)
            self.root.minsize(380, ch)
            pos = self._saved_floating_geo.split("+", 1)
            pos_str = ("+" + pos[1]) if len(pos) > 1 else "+24+24"
            self.root.geometry(f"{cw}x{ch}{pos_str}")
            self.compact_mode = True
        else:
            self.compact_frame.pack_forget()
            self.workspace_frame.pack(fill="both", expand=True)
            self.compact_mode = False
            self._apply_view_mode_layout(initial=False)
        self._apply_topmost()
        apply_dark_titlebar(self.root, BG_ROOT, BORDER_BRIGHT, FG_MAIN)

    def toggle_visibility(self) -> None:
        if self.hidden_by_hotkey:
            self.root.deiconify()
            apply_dark_titlebar(self.root, BG_ROOT, BORDER_BRIGHT, FG_MAIN)
            self._apply_topmost()
            self.hidden_by_hotkey = False
        else:
            self.root.withdraw()
            self.hidden_by_hotkey = True

    def set_intel_mode(self, mode: str) -> None:
        if mode not in ("fair", "full"):
            return
        self.intel_mode = mode
        self._refresh_intel_mode_buttons()
        if self._latest_snap and self._latest_snap.status == "in_game":
            target = self._latest_snap.fair_state if mode == "fair" else self._latest_snap.full_state
            if target is not None:
                self.state = target
                self._solved_state = None
                self._render_arena_state()
                self._trigger_solve()

    def toggle_intel_mode(self) -> None:
        self.set_intel_mode("full" if self.intel_mode == "fair" else "fair")

    def toggle_auto_game_mode(self) -> None:
        self.auto_game_mode = "classic" if self.auto_game_mode == "double" else "double"
        self._refresh_autopilot_buttons()

    def toggle_autopilot(self) -> None:
        self.autopilot_enabled = not self.autopilot_enabled
        self._combat_retry_idx = 0
        self._last_combat_key = None
        self._last_ap_status_msg = ""
        self._refresh_autopilot_buttons()
        if not self.autopilot_enabled:
            self._set_ap_status(tr("ap_paused", self.lang))

    def _launch_game(self) -> None:
        ok, msg = launch_game_with_bridge()
        if ok:
            self.status_dot.config(fg=AMBER)
            self.status_lbl.config(text=tr("status_launching", self.lang))
            if self.view_mode == "unified":
                self._auto_dock_pending = True
        else:
            messagebox.showwarning("Launch", msg, parent=self.root)

    def _copy_steam_opt(self) -> None:
        opt = get_steam_launch_option_str()
        self.root.clipboard_clear()
        self.root.clipboard_append(opt)
        self.root.update()
        if self.lang == LANG_EN:
            msg = f"Copied to clipboard:\n\n{opt}\n\nPaste into Steam -> Buckshot Roulette -> Properties -> Launch Options."
            title = "Steam Launch Option Copied"
        else:
            msg = f"已复制到剪贴板：\n\n{opt}\n\n在 Steam 右键【Buckshot Roulette】->【属性】->【启动选项】粘贴即可。\n不修改原版 .exe 任何文件，随时清空启动项即可还原。"
            title = "已复制 Steam 启动选项"
        messagebox.showinfo(title, msg, parent=self.root)

    def _on_close(self) -> None:
        self.autopilot_enabled = False
        if self.view_mode == "unified" and self.docker.is_attached_alive():
            self.bridge.send_command({"cmd": "quit_game"})
            self.docker.close_embedded()
        else:
            self.docker.detach()
        self.hotkeys.stop()
        self.bridge.stop()
        self.root.destroy()

    # ---------- Telemetry Handling ----------

    def _on_telemetry(self, snap: TelemetrySnapshot) -> None:
        self._latest_snap = snap
        self.telemetry_status = snap.status
        self.current_phase = snap.phase

        lg = self.lang
        p_lbl, _ = phase_text(snap.phase, lg)
        exec_str = format_exec_event(snap.last_exec_code, snap.last_exec_arg, lg)

        if snap.status == "in_game":
            self.status_dot.config(fg=GREEN)
            self.cmp_dot.config(fg=GREEN)
            mode_tag = tr("intel_deductive", lg) if self.intel_mode == "fair" else tr("intel_god", lg)
            self.status_lbl.config(text=f"{tr('status_in_game', lg)} · {mode_tag}")

            if snap.current_cash != self.current_cash:
                self.current_cash = snap.current_cash
                self._refresh_cash_label()

            if self.autopilot_enabled and exec_str:
                self._set_ap_status(f"{p_lbl}  |  {exec_str}")

            target = snap.fair_state if self.intel_mode == "fair" else snap.full_state
            if target is not None and target != self.state:
                self.state = target
                self._solved_state = None
                self._render_arena_state()
                self._trigger_solve()
            else:
                self._render_phase_badges()
                self._render_round_progress()
        elif snap.status in ("booted", "menu"):
            self.status_dot.config(fg=AMBER)
            self.cmp_dot.config(fg=AMBER)
            self.status_lbl.config(text=f"{tr('status_menu', lg)} · {p_lbl}")
            self.state = None
            self._solved_state = None
            if self.autopilot_enabled and exec_str:
                self._set_ap_status(f"{p_lbl}  |  {exec_str}")
            self._render_idle(tr("lbl_menu_hint", lg))
        elif snap.status == "multiplayer_paused":
            self.status_dot.config(fg=BLUE)
            self.cmp_dot.config(fg=BLUE)
            self.status_lbl.config(text=tr("status_mp", lg))
            self.state = None
            self._solved_state = None
            self._render_idle(tr("lbl_mp_hint", lg))
        else:
            self.status_dot.config(fg=FG_DIM)
            self.cmp_dot.config(fg=FG_DIM)
            self.status_lbl.config(text=tr("status_disconnected", lg))
            self.state = None
            self._solved_state = None
            self._render_idle()

    # ---------- Async Expectimax Solver ----------

    def _trigger_solve(self) -> None:
        if self.state is None:
            return
        self._solve_seq += 1
        seq = self._solve_seq
        snap_state = self.state
        intel_mode = self.intel_mode
        lang = self.lang

        def worker() -> None:
            solver = OptimalSolver(opponent_mode="steam_dealer", max_nodes=90_000, time_limit_s=0.30, max_depth=24, lang=lang)
            res = solver.solve(snap_state)
            coach_txt = generate_coach_report(snap_state, res, intel_mode=intel_mode, lang=lang)
            self.root.after(0, lambda: self._on_solve_done(seq, snap_state, res, coach_txt))

        threading.Thread(target=worker, daemon=True).start()

    def _on_solve_done(self, seq: int, solved_state: GameState, res: SolveResult, coach_txt: str) -> None:
        if seq != self._solve_seq or solved_state != self.state:
            return
        self._solved_state = solved_state
        self.last_result = res

        lg = self.lang
        wr = res.current_win_rate
        wr_pct = wr * 100.0
        col, col_bg = _wr_colors(wr)

        tag = tr("lbl_exact", lg) if res.is_exact else tr("lbl_deep", lg)
        self.solve_meta_lbl.config(text=f"{tag} · {res.elapsed_ms:.0f}ms")
        self.hero_card.config(highlightbackground=col)
        wr_text = tr("lbl_win_100", lg) if wr >= 0.999 else f"{wr_pct:.1f}%"
        self.hero_wr_pill.config(text=wr_text, fg=col, bg=col_bg)
        self.cmp_wr_lbl.config(text=f"{wr_pct:.1f}%", fg=col, bg=col_bg)

        if solved_state.is_terminal:
            act_txt = tr("lbl_victory", lg) if solved_state.dealer_hp <= 0 else tr("lbl_defeat", lg)
            plan_txt = tr("lbl_wait_next", lg)
        elif solved_state.is_reload:
            p_lbl, _ = phase_text(self.current_phase, lg)
            act_txt = f"{tr('lbl_reloading', lg)} · {p_lbl}"
            plan_txt = (
                f"You act first on reload ({wr_pct:.1f}% win rate)."
                if lg == LANG_EN
                else f"下轮我方固定先手，当前残局理论胜率 {wr_pct:.1f}%。"
            )
        elif solved_state.turn != TURN_PLAYER:
            act_txt = res.best_action.label_zh if res.best_action else tr("lbl_wait_dealer", lg)
            plan_txt = tr("lbl_wait_dealer", lg)
        elif res.best_action is not None:
            best = res.best_action
            act_txt = best.label_zh
            if len(best.combo_chain) > 1:
                prefix = "Combo: " if lg == LANG_EN else "连招："
                plan_txt = prefix + " -> ".join(best.combo_chain)
            elif best.branches:
                parts = []
                for br in best.branches[:2]:
                    fu = "->".join(br.followup_chain[:3]) if br.followup_chain else ("Continue" if lg == LANG_EN else "继续")
                    parts.append(f"{br.outcome_label}({br.probability*100:.0f}%) => {fu} [{br.win_rate*100:.0f}%]")
                plan_txt = "  |  ".join(parts)
            else:
                plan_txt = ""
        else:
            act_txt = tr("lbl_wait_game", lg)
            plan_txt = ""

        self.hero_action_lbl.config(text=act_txt, fg=col)
        self.hero_plan_lbl.config(text=plan_txt)
        self.cmp_action_lbl.config(text=act_txt, fg=col)

        self._set_coach_text(coach_txt)
        self._render_rank_rows(res)

    def _set_coach_text(self, text: str) -> None:
        self.coach_text.configure(state="normal")
        self.coach_text.delete("1.0", "end")
        self.coach_text.insert("1.0", text)
        self.coach_text.configure(state="disabled")

    # ---------- Full-Lifecycle Real-Time Autopilot ----------

    def _autopilot_tick(self) -> None:
        try:
            self._run_autopilot_step()
        finally:
            self.root.after(220, self._autopilot_tick)

    def _run_autopilot_step(self) -> None:
        if not self.autopilot_enabled:
            return
        if self.telemetry_status in ("disconnected", "multiplayer_paused"):
            return

        now = time.time()
        phase = self.current_phase
        min_gap = 0.32 if phase in ("waiver_sign", "place_grid", "grab_item") else 0.72
        if (now - self._last_cmd_sent_ts) < min_gap:
            return

        lg = self.lang

        if phase == "menu_intro":
            self._dispatch_cmd({"cmd": "menu_skip"}, format_exec_event("menu_skip", "", lg), now)
            return
        if phase == "menu_ready":
            self._dispatch_cmd({"cmd": "menu_start"}, format_exec_event("menu_start", "", lg), now)
            return
        if phase == "bathroom_choice":
            if self.auto_game_mode == "double":
                self._dispatch_cmd({"cmd": "take_pills"}, format_exec_event("take_pills", "", lg), now)
            else:
                self._dispatch_cmd({"cmd": "bathroom_door"}, format_exec_event("bathroom_door", "", lg), now)
            return
        if phase == "pill_choice":
            cmd_k = "pill_yes" if self.auto_game_mode == "double" else "pill_no"
            self._dispatch_cmd({"cmd": cmd_k}, format_exec_event(cmd_k, "", lg), now)
            return
        if phase == "bathroom_door":
            self._dispatch_cmd({"cmd": "bathroom_door"}, format_exec_event("bathroom_door", "", lg), now)
            return
        if phase == "backroom_door":
            self._dispatch_cmd({"cmd": "backroom_door"}, format_exec_event("backroom_door", "", lg), now)
            return
        if phase == "waiver_pickup":
            self._dispatch_cmd({"cmd": "waiver_pickup"}, format_exec_event("waiver_pickup", "", lg), now)
            return
        if phase == "waiver_sign":
            self._dispatch_cmd({"cmd": "waiver_sign"}, format_exec_event("waiver_enter", "", lg), now)
            return
        if phase == "place_grid":
            self._dispatch_cmd({"cmd": "place_grid"}, format_exec_event("place_grid", "", lg), now)
            return
        if phase == "grab_item":
            self._dispatch_cmd({"cmd": "grab_item"}, format_exec_event("grab_item", "", lg), now)
            return
        if phase == "double_choice":
            if self.auto_continue_var.get():
                self._dispatch_cmd({"cmd": "double_yes"}, format_exec_event("double_yes", "", lg), now)
            return
        if phase == "briefcase_latch_l":
            self._dispatch_cmd({"cmd": "briefcase_latch_l"}, format_exec_event("latch_l", "", lg), now)
            return
        if phase == "briefcase_latch_r":
            self._dispatch_cmd({"cmd": "briefcase_latch_r"}, format_exec_event("latch_r", "", lg), now)
            return
        if phase == "briefcase_lid":
            self._dispatch_cmd({"cmd": "briefcase_lid"}, format_exec_event("briefcase_lid", "", lg), now)
            return
        if phase == "ending_wait":
            if self.auto_continue_var.get():
                self._dispatch_cmd({"cmd": "ending_exit"}, format_exec_event("ending_exit", "", lg), now)
            return
        if phase == "heaven_door":
            if self.auto_continue_var.get():
                self._dispatch_cmd({"cmd": "heaven_door"}, format_exec_event("heaven_door", "", lg), now)
            return
        if phase == "heaven_retry":
            if self.auto_continue_var.get():
                self._dispatch_cmd({"cmd": "heaven_retry"}, format_exec_event("heaven_retry", "", lg), now)
            return
        if phase == "stealing":
            snap = self._latest_snap
            target = snap.pending_steal if snap else ""
            if not target and self.state is not None:
                for idx, cnt in enumerate(self.state.dealer_inv):
                    if cnt > 0 and idx != 7:
                        cmd = action_to_bridge_command(("adrenaline", idx))
                        if cmd:
                            target = cmd.get("target", "")
                            break
            if target:
                self._dispatch_cmd({"cmd": "steal_item", "target": target}, format_exec_event("steal_item", target, lg), now)
            return

        if phase == "combat":
            if (
                self.state is None
                or self._solved_state != self.state
                or self.last_result is None
                or self.state.is_terminal
                or self.state.is_reload
                or self.state.turn != TURN_PLAYER
                or not self.last_result.ranked_actions
            ):
                return

            ckey = self.state.solver_key()
            if ckey != self._last_combat_key:
                self._last_combat_key = ckey
                self._combat_retry_idx = 0
                self._combat_wait_since = now
            elif (now - self._combat_wait_since) > 2.4:
                self._combat_retry_idx = min(self._combat_retry_idx + 1, len(self.last_result.ranked_actions) - 1)
                self._combat_wait_since = now

            ev = self.last_result.ranked_actions[self._combat_retry_idx]
            cmd_payload = action_to_bridge_command(ev.action)
            if cmd_payload is not None:
                self._dispatch_cmd(cmd_payload, ev.label_zh, now)
            return

        self._last_combat_key = None
        self._combat_retry_idx = 0

    def _dispatch_cmd(self, payload: dict, desc: str, now: float) -> None:
        self.bridge.send_command(payload)
        self._last_cmd_sent_ts = now
        self._set_ap_status(desc)

    def _set_ap_status(self, text: str) -> None:
        self._last_ap_status_msg = text
        self.ap_log_lbl.config(text=text, fg=GREEN if self.autopilot_enabled else FG_DIM)
        self.cmp_sub_lbl.config(text=text[:15], fg=GREEN if self.autopilot_enabled else FG_DIM)

    # ---------- Rendering (Strict Zero-Overlap & Fixed Heights) ----------

    def _render_idle(self, msg: Optional[str] = None) -> None:
        lg = self.lang
        self.hero_card.config(highlightbackground=BORDER_BRIGHT)
        self.hero_action_lbl.config(text=tr("lbl_wait_game", lg), fg=FG_SUB)
        self.hero_wr_pill.config(text="--%", bg=BG_INNER, fg=FG_DIM)
        self.hero_plan_lbl.config(text=msg if msg is not None else tr("lbl_wait_hint", lg))
        self.solve_meta_lbl.config(text="")
        self._clear_rank_rows()
        self._set_coach_text(msg if msg is not None else tr("lbl_wait_hint", lg))

        self.hp_canvas.delete("all")
        self.shell_canvas.delete("all")
        self.chamber_lbl.config(text=tr("lbl_chamber_wait", lg))
        self.chamber_prob_lbl.config(text="")
        self.round_progress_lbl.config(text="--")
        self._refresh_cash_label()
        self.p_items_hdr.config(text=f"{tr('lbl_p_items', lg)} (0/{MAX_INVENTORY})")
        self.d_items_hdr.config(text=f"{tr('lbl_d_items', lg)} (0/{MAX_INVENTORY})")
        self._render_phase_badges()
        self._render_item_chips(self.p_chips_frame, (), GREEN_BG, GREEN)
        self._render_item_chips(self.d_chips_frame, (), RED_BG, "#fca5a5")
        self.cmp_info_lbl.config(text=tr("lbl_wait_game", lg))
        self.cmp_wr_lbl.config(text="--%", bg=BG_INNER, fg=FG_DIM)
        self.cmp_action_lbl.config(text=tr("lbl_wait_game", lg), fg=FG_SUB)

    def _clear_rank_rows(self) -> None:
        for lbl_act, bar_cv, lbl_pct in self.rank_rows:
            lbl_act.config(text="")
            bar_cv.delete("all")
            lbl_pct.config(text="")

    def _render_rank_rows(self, res: SolveResult) -> None:
        lg = self.lang
        items = res.ranked_actions[:3]
        for idx, (lbl_act, bar_cv, lbl_pct) in enumerate(self.rank_rows):
            bar_cv.delete("all")
            if idx >= len(items):
                lbl_act.config(text=tr("lbl_no_actions", lg) if (idx == 0 and not items) else "", fg=FG_DIM, font=F_SMALL)
                lbl_pct.config(text="")
                continue

            ev = items[idx]
            col, _ = _wr_colors(ev.win_rate)
            prefix = "★ " if idx == 0 else f"{idx + 1}. "
            raw_lbl = prefix + ev.label_zh
            if len(raw_lbl) > 18:
                raw_lbl = raw_lbl[:17] + "…"

            lbl_act.config(text=raw_lbl, fg=FG_MAIN if idx == 0 else FG_SUB, font=F_BOLD if idx == 0 else F_SMALL)

            bar_cv.update_idletasks()
            bw = max(60, bar_cv.winfo_width())
            fill_w = max(3, int(bw * max(0.0, min(1.0, ev.win_rate))))
            bar_cv.create_rectangle(0, 1, fill_w, 9, fill=col if idx == 0 else BORDER_BRIGHT, outline="")

            delta = tr("lbl_best", lg) if idx == 0 else f"{ev.delta_vs_best*100:+.1f}%"
            lbl_pct.config(text=f"{ev.win_rate*100:5.1f}% ({delta})", fg=col if idx == 0 else FG_DIM)

    def _render_round_progress(self) -> None:
        if self.state is None:
            self.round_progress_lbl.config(text="--")
            return
        lg = self.lang
        snap = self._latest_snap
        # Each Double-or-Nothing set & Classic game has exactly 3 rounds (batch_index = 0, 1, 2 -> 1/3, 2/3, 3/3)
        stage = min(3, max(1, (snap.batch_index + 1) if snap else 1))

        if self.state.mode == "double":
            set_n = (snap.don_rounds_beat + 1) if snap else 1
            if lg == LANG_EN:
                txt = f"Endless · Set {set_n} · Round {stage}/3"
            else:
                txt = f"无尽加倍 · 第 {set_n} 轮 · 第 {stage}/3 回合"
        else:
            if lg == LANG_EN:
                txt = f"Classic · Round {stage}/3"
            else:
                txt = f"经典模式 · 第 {stage}/3 回合"
        self.round_progress_lbl.config(text=txt)

    def _render_phase_badges(self) -> None:
        for w in self.badges_frame.winfo_children():
            w.destroy()
        lg = self.lang
        ptxt, pkind = phase_text(self.current_phase, lg)
        pbg, pfg = _kind_colors(pkind)

        if self.state is not None:
            s = self.state
            self._add_badge(self.badges_frame, ptxt, pbg, pfg)
            if s.saw_active:
                self._add_badge(self.badges_frame, tr("badge_saw", lg), AMBER_BG, AMBER)
            if s.shells.current_inverted:
                self._add_badge(self.badges_frame, tr("badge_inv", lg), VIOLET_BG, "#d8b4fe")
            if s.dealer_cuff == CUFF_ACTIVE:
                self._add_badge(self.badges_frame, tr("badge_d_cuff", lg), AMBER_BG, AMBER)
            elif s.dealer_cuff == CUFF_BONUS_LOCK:
                self._add_badge(self.badges_frame, tr("badge_bonus", lg), BG_INNER, AMBER)
            if s.player_cuff == CUFF_ACTIVE:
                self._add_badge(self.badges_frame, tr("badge_p_cuff", lg), RED_BG, RED)
        elif self.telemetry_status != "disconnected":
            self._add_badge(self.badges_frame, ptxt, pbg, pfg)

    def _add_badge(self, parent, text: str, bg: str, fg: str) -> None:
        tk.Label(parent, text=text, bg=bg, fg=fg, font=F_SMALL, padx=6, pady=1).pack(side="left", padx=(4, 0))

    def _render_arena_state(self) -> None:
        if self.state is None:
            return
        lg = self.lang
        s = self.state
        self._render_phase_badges()
        self._render_round_progress()
        self._refresh_cash_label()
        self._draw_hp_bars(s)
        self._draw_shells(s)
        self.p_items_hdr.config(text=f"{tr('lbl_p_items', lg)} ({sum(s.player_inv)}/{MAX_INVENTORY})")
        self.d_items_hdr.config(text=f"{tr('lbl_d_items', lg)} ({sum(s.dealer_inv)}/{MAX_INVENTORY})")
        self._render_item_chips(self.p_chips_frame, s.player_inv, GREEN_BG, GREEN)
        self._render_item_chips(self.d_chips_frame, s.dealer_inv, RED_BG, "#fca5a5")

        sh = s.shells
        if sh.is_empty:
            self.chamber_lbl.config(text=tr("lbl_chamber_empty", lg))
            self.chamber_prob_lbl.config(text="")
            self.cmp_info_lbl.config(text=f"{tr('lbl_reloading', lg)} | HP {s.player_hp}:{s.dealer_hp}")
        else:
            p_pct = sh.current_prob_live * 100.0
            if lg == LANG_EN:
                self.chamber_lbl.config(text=f"Chamber: {sh.total} shells ({sh.orig_live}L / {sh.orig_blank}B)")
                self.chamber_prob_lbl.config(text=f"Live {p_pct:.0f}%", fg=RED if p_pct >= 65 else (BLUE if p_pct <= 35 else AMBER))
                self.cmp_info_lbl.config(text=f"{sh.orig_live}L/{sh.orig_blank}B ({p_pct:.0f}%) | HP {s.player_hp}:{s.dealer_hp}")
            else:
                self.chamber_lbl.config(text=f"实时弹仓：共 {sh.total} 发（{sh.orig_live} 实 / {sh.orig_blank} 空）")
                self.chamber_prob_lbl.config(text=f"当前实弹 {p_pct:.0f}%", fg=RED if p_pct >= 65 else (BLUE if p_pct <= 35 else AMBER))
                self.cmp_info_lbl.config(text=f"实{sh.orig_live}/空{sh.orig_blank} ({p_pct:.0f}%) | HP {s.player_hp}:{s.dealer_hp}")

    def _draw_hp_bars(self, s: GameState) -> None:
        cv = self.hp_canvas
        cv.delete("all")
        cv.update_idletasks()
        w = max(460, cv.winfo_width())
        half = (w - 18) // 2
        lg = self.lang

        def draw_side(x0: int, label: str, hp: int, max_hp: int, color: str, wires_cut: bool) -> None:
            cv.create_text(x0, 10, text=label, fill=color, font=F_BOLD, anchor="w")
            status = f"{hp}/{max_hp}" + (tr("lbl_wires_cut", lg) if wires_cut else "")
            cv.create_text(x0 + half, 10, text=status, fill=AMBER if wires_cut else FG_MAIN, font=F_MONO, anchor="e")
            cells = max(1, max_hp)
            gap = 4
            cw = max(8, (half - gap * (cells - 1)) / cells)
            for i in range(cells):
                cx = x0 + i * (cw + gap)
                lit = i < hp
                cv.create_rectangle(cx, 25, cx + cw, 41, fill=color if lit else BG_INNER, outline=color if lit else BORDER, width=1)

        draw_side(0, tr("lbl_p_hp", lg), s.player_hp, s.max_hp, GREEN, s.player_wires_cut)
        draw_side(half + 18, tr("lbl_d_hp", lg), s.dealer_hp, s.max_hp, RED, s.dealer_wires_cut)

    def _draw_shells(self, s: GameState) -> None:
        cv = self.shell_canvas
        cv.delete("all")
        cv.update_idletasks()
        w = max(460, cv.winfo_width())
        sh = s.shells
        lg = self.lang

        if sh.is_empty:
            cv.create_text(w / 2, 31, text=tr("lbl_shell_empty_box", lg), fill=FG_DIM, font=F_SMALL)
            return

        n = sh.total
        pad = 8
        gap = 6
        sw = min(78, (w - pad * 2 - gap * (n - 1)) / n)
        total_w = n * sw + (n - 1) * gap
        start_x = (w - total_w) / 2

        for i in range(n):
            x = start_x + i * (sw + gap)
            actual = sh.current_known_actual if i == 0 else sh.known[i]
            p_i = sh.prob_live_at(i)

            if actual == SHELL_LIVE:
                body_col, rim_col, txt, txt_col = RED_BG, RED, tr("lbl_live", lg), "#fca5a5"
            elif actual == SHELL_BLANK:
                body_col, rim_col, txt, txt_col = BLUE_BG, BLUE, tr("lbl_blank", lg), "#93c5fd"
            else:
                body_col, rim_col, txt, txt_col = BG_CARD, BORDER_BRIGHT, f"{p_i*100:.0f}%", FG_MAIN

            border_col = AMBER if i == 0 else rim_col
            bw = 2 if i == 0 else 1
            cv.create_rectangle(x, 6, x + sw, 56, fill=body_col, outline=border_col, width=bw)
            cv.create_rectangle(x + 1, 48, x + sw - 1, 55, fill="#b45309" if actual == SHELL_LIVE else ("#334155" if actual == SHELL_BLANK else "#1e293b"), outline="")
            cv.create_text(x + sw / 2, 16, text=f"#{i+1}", fill=AMBER if i == 0 else FG_DIM, font=("Consolas", 7, "bold"))
            cv.create_text(x + sw / 2, 34, text=txt, fill=txt_col, font=("Microsoft YaHei UI", 8, "bold"))

    def _render_item_chips(self, container: tk.Frame, inv: Tuple[int, ...], bg: str, fg: str) -> None:
        for w in container.winfo_children():
            w.destroy()
        lg = self.lang
        present = [(idx, cnt) for idx, cnt in enumerate(inv) if cnt > 0]
        if not present:
            tk.Label(container, text=tr("lbl_no_items", lg), bg=BG_INNER, fg=FG_DIM, font=F_SMALL).grid(row=0, column=0, sticky="w")
            return
        for pos, (idx, cnt) in enumerate(present):
            r, c = divmod(pos, 3)
            nm = item_name(idx, lg)
            txt = f"{nm} ×{cnt}" if cnt > 1 else nm
            tk.Label(
                container,
                text=txt,
                bg=bg,
                fg=fg,
                font=F_SMALL,
                padx=6,
                pady=2,
            ).grid(row=r, column=c, sticky="w", padx=(0, 4), pady=(0, 4))


def launch_overlay() -> None:
    enable_dpi_awareness()
    selection = show_launcher_dialog(initial_lang=LANG_ZH)
    if selection is None:
        return
    view_mode, lang = selection
    root = tk.Tk()
    BuckshotHUDApp(root, view_mode=view_mode, lang=lang)
    root.mainloop()
