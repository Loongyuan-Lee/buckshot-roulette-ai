"""Bilingual (ZH / EN) localization dictionary & formatters for Buckshot Roulette AI HUD."""

from __future__ import annotations

from typing import Dict, Tuple

from .items import ITEMS

LANG_ZH = "zh"
LANG_EN = "en"

# Item names by game internal lowercase string -> (zh, en)
GAME_ITEM_LABELS: Dict[str, Tuple[str, str]] = {
    "magnifying glass": ("放大镜", "Magnifying Glass"),
    "beer": ("啤酒", "Beer"),
    "cigarettes": ("香烟", "Cigarettes"),
    "handcuffs": ("手铐", "Handcuffs"),
    "handsaw": ("手锯", "Handsaw"),
    "burner phone": ("手机", "Burner Phone"),
    "inverter": ("逆转器", "Inverter"),
    "adrenaline": ("肾上腺素", "Adrenaline"),
    "expired medicine": ("过期药", "Expired Meds"),
}

# Short item names for tight HUD chips by item idx -> (zh, en)
ITEM_SHORT_EN: Tuple[str, ...] = (
    "Glass",
    "Beer",
    "Cigs",
    "Cuffs",
    "Saw",
    "Phone",
    "Inverter",
    "Adren.",
    "Meds",
)


def item_name(idx: int, lang: str = LANG_ZH) -> str:
    if lang == LANG_EN:
        return ITEM_SHORT_EN[idx]
    return ITEMS[idx].short_zh


def game_item_name(raw_name: str, lang: str = LANG_ZH) -> str:
    key = raw_name.strip().lower()
    pair = GAME_ITEM_LABELS.get(key)
    if pair is None:
        return raw_name
    return pair[0] if lang == LANG_ZH else pair[1]


# UI Strings: key -> (zh, en)
STRINGS: Dict[str, Tuple[str, str]] = {
    "app_title": ("Buckshot Roulette · AI 策略视窗", "Buckshot Roulette · AI Tactical HUD"),
    "launcher_title": ("选择启动形态", "Choose Workspace Mode"),
    "launcher_sub": ("单人模式实时同步 · Expectimax 最优解 · 支持随时热切换形态", "Single-Player Live Sync · Expectimax Solver · Switch Mode Anytime"),
    "mode_unified_title": ("融合视窗", "Unified View"),
    "mode_unified_sub": ("单一大窗口统一承载游戏画面与右侧 AI HUD，移动、缩放、最小化一体化。", "Single unified window hosting the game on the left and the AI HUD on the right."),
    "mode_unified_cta": ("以融合视窗启动", "Launch Unified View"),
    "mode_floating_title": ("独立浮窗", "Floating HUD"),
    "mode_floating_sub": ("经典置顶半透明悬浮窗，支持 F9 精简角标，适合先开游戏或多屏玩家。", "Always-on-top translucent overlay with F9 compact bar. Ideal for multi-monitor setups."),
    "mode_floating_cta": ("以独立浮窗启动", "Launch Floating HUD"),
    "status_disconnected": ("未连接单人局", "Not Connected"),
    "status_launching": ("正在启动游戏等待直连...", "Launching game..."),
    "status_in_game": ("已直连单人局", "Live Single-Player"),
    "status_menu": ("已连接 · 主菜单", "Connected · Menu"),
    "status_mp": ("多人私房 · 已自动静默", "Multiplayer · Auto-Paused"),
    "btn_launch": ("▶ 启动游戏", "▶ Launch Game"),
    "btn_steam_opt": ("Steam启动项", "Steam Flag"),
    "btn_compact": ("精简 F9", "Mini F9"),
    "btn_expand": ("展开", "Expand"),
    "btn_to_unified": ("融合视窗", "Unified"),
    "btn_to_floating": ("独立浮窗", "Floating"),
    "btn_pin_on": ("置顶:开", "Pin:ON"),
    "btn_pin_off": ("置顶:关", "Pin:OFF"),
    "lbl_alpha": ("透明", "Alpha"),
    "intel_deductive": ("推理模式", "Deductive"),
    "intel_god": ("GOD模式", "GOD Mode"),
    "ap_start": ("▶ 开启全程自动托管 (F10)", "▶ Start Autopilot (F10)"),
    "ap_stop": ("■ 停止自动托管 [运行中]", "■ Stop Autopilot [ACTIVE]"),
    "ap_mini_on": ("托管中", "Auto:ON"),
    "ap_mini_off": ("托管", "Auto"),
    "ap_entry_double": ("进:无尽加倍", "Enter:Endless"),
    "ap_entry_classic": ("进:经典模式", "Enter:Classic"),
    "ap_auto_cont": ("自动续局/加倍", "Auto Continue"),
    "ap_standby": ("全程接管待命 · 从主菜单/洗手间/生死状/抽放道具到战斗按 F10 即接手", "Standby · Press F10 at any screen (menu, waiver, items, combat) to take over"),
    "ap_paused": ("托管已暂停 · 随时按 F10 立即接管", "Autopilot paused · Press F10 anytime to resume"),
    "ap_started": ("全程自动托管已开启 · 实时侦测当前画面...", "Autopilot active · Tracking live game phase..."),
    "sec_rec": ("最优推荐", "OPTIMAL MOVE"),
    "sec_arena": ("对局实时状态", "LIVE ARENA STATE"),
    "sec_coach": ("概率与策略解析", "PROBABILITY & STRATEGY"),
    "lbl_exact": ("精确解", "Exact"),
    "lbl_deep": ("深度搜索", "Deep"),
    "lbl_win_100": ("100% 必胜", "100% WIN"),
    "lbl_best": ("最优", "Best"),
    "lbl_wait_game": ("等待进入单人局", "Waiting for Single-Player"),
    "lbl_wait_hint": ("点击「▶ 启动游戏」，进入单人模式后自动实时同步；随时按 F10 自动托管。", "Click 'Launch Game' to connect automatically, or press F10 for full autopilot."),
    "lbl_menu_hint": ("当前在主菜单。按 F10 开启全程自动托管可直接自动进入单人局。", "In main menu. Press F10 to let autopilot enter single-player automatically."),
    "lbl_mp_hint": ("检测到多人私房，本工具仅在单人模式生效，已自动静默。", "Multiplayer lobby detected. Tool is strictly single-player and auto-paused."),
    "lbl_victory": ("本局胜利", "Round Won"),
    "lbl_defeat": ("本局阵亡", "Round Lost"),
    "lbl_reloading": ("换弹阶段", "Reloading"),
    "lbl_wait_next": ("等待进入下一阶段...", "Waiting for next phase..."),
    "lbl_wait_dealer": ("等待恶魔结算本回合...", "Waiting for Dealer turn..."),
    "lbl_no_actions": ("当前无候选战斗动作", "No combat actions available"),
    "lbl_p_hp": ("我方生命", "PLAYER HP"),
    "lbl_d_hp": ("恶魔生命", "DEALER HP"),
    "lbl_wires_cut": (" [断线]", " [CUT]"),
    "lbl_chamber_wait": ("实时弹仓：等待进入对局", "Chamber: Waiting for match"),
    "lbl_chamber_empty": ("实时弹仓：已打空（等待装填）", "Chamber: Empty (reloading)"),
    "lbl_shell_empty_box": ("弹仓为空 · 等待新一轮装填", "Magazine empty · Waiting for reload"),
    "lbl_live": ("实弹", "LIVE"),
    "lbl_blank": ("空弹", "BLANK"),
    "lbl_p_items": ("我方道具", "Player Items"),
    "lbl_d_items": ("恶魔道具", "Dealer Items"),
    "lbl_no_items": ("暂无道具", "None"),
    "lbl_cash": ("当前金额", "Cash"),
    "badge_saw": ("手锯 ×2", "Saw ×2"),
    "badge_inv": ("逆转", "Inverted"),
    "badge_d_cuff": ("恶魔受铐", "Dealer Cuffed"),
    "badge_bonus": ("奖励回合", "Bonus Turn"),
    "badge_p_cuff": ("我方受铐", "Player Cuffed"),
    "host_wait_title": ("融合视窗 · 等待游戏画面", "Unified View · Waiting for Game"),
    "host_wait_sub": ("点击下方按钮启动《恶魔轮盘》，或若游戏已在运行则点击「自动吸附游戏窗口」。", "Launch Buckshot Roulette below, or dock an already-running single-player window."),
    "host_btn_launch": ("▶ 启动《恶魔轮盘》并自动嵌入", "▶ Launch & Dock Buckshot Roulette"),
    "host_btn_dock": ("吸附已运行的游戏窗口", "Dock Running Game Window"),
}


def tr(key: str, lang: str = LANG_ZH) -> str:
    pair = STRINGS.get(key)
    if pair is None:
        return key
    return pair[0] if lang == LANG_ZH else pair[1]


# Phase display labels: phase -> (zh, en, color_kind)
PHASE_META: Dict[str, Tuple[str, str, str]] = {
    "booted": ("刚启动", "Booted", "muted"),
    "menu_intro": ("开场动画", "Splash", "amber"),
    "menu_ready": ("主菜单", "Main Menu", "amber"),
    "menu": ("主菜单", "Menu", "muted"),
    "bathroom_choice": ("洗手间选模式", "Bathroom", "blue"),
    "bathroom_door": ("洗手间出门", "Exit Restroom", "blue"),
    "pill_choice": ("药丸确认", "Pills Prompt", "violet"),
    "backroom_door": ("进入赌桌", "Backroom Door", "blue"),
    "waiver_pickup": ("拿起生死状", "Pickup Waiver", "blue"),
    "waiver_sign": ("生死状签字", "Signing Waiver", "blue"),
    "grab_item": ("抽取道具", "Grabbing Item", "blue"),
    "place_grid": ("放入道具格", "Placing Item", "blue"),
    "combat": ("我方回合", "Your Turn", "green"),
    "shoot_target": ("瞄准开枪", "Aiming", "amber"),
    "stealing": ("偷取恶魔道具", "Stealing Item", "violet"),
    "double_choice": ("加倍抉择", "Double Prompt", "amber"),
    "briefcase_latch_l": ("开启左锁", "Latch Left", "green"),
    "briefcase_latch_r": ("开启右锁", "Latch Right", "green"),
    "briefcase_lid": ("开启奖金箱", "Open Briefcase", "green"),
    "ending_wait": ("通关结算", "Victory Screen", "green"),
    "heaven_door": ("重生之门", "Heaven Door", "red"),
    "heaven_retry": ("死亡重开", "Retry", "red"),
    "multiplayer_paused": ("联机静默", "MP Paused", "blue"),
    "busy": ("动画/恶魔回合", "Busy / Dealer", "muted"),
}


def phase_text(phase: str, lang: str = LANG_ZH) -> Tuple[str, str]:
    meta = PHASE_META.get(phase, (phase, phase, "muted"))
    return (meta[0] if lang == LANG_ZH else meta[1]), meta[2]


def format_exec_event(code: str, arg: str, lang: str = LANG_ZH) -> str:
    """Format structured Godot autopilot execution log cleanly in ZH or EN."""
    if not code:
        return ""
    item_lbl = game_item_name(arg, lang) if arg else ""
    if lang == LANG_EN:
        mapping = {
            "menu_skip": "Skipped intro splash",
            "menu_start": "Started Single-Player",
            "take_pills": "Picked up Endless pills",
            "pill_yes": "Took pills (Endless mode)",
            "pill_no": "Declined pills (Classic)",
            "bathroom_door": "Kicked open bathroom door",
            "backroom_door": "Entered table room",
            "waiver_pickup": "Picked up waiver",
            "waiver_type": f"Signed letter: {arg}",
            "waiver_enter": "Confirmed signature (AI)",
            "grab_item": "Grabbed item from box",
            "place_grid": f"Placed item in slot #{arg}",
            "aim_dealer": "Aiming at Dealer",
            "aim_self": "Aiming at Self",
            "shoot_dealer": "Shot -> Dealer",
            "shoot_self": "Shot -> Self",
            "use_item": f"Used: {item_lbl}",
            "adrenaline": f"Adrenaline -> stealing {item_lbl}",
            "steal_item": f"Stole: {item_lbl}",
            "double_yes": "Chose Double or Nothing",
            "double_no": "Cashed out",
            "latch_l": "Opened left latch",
            "latch_r": "Opened right latch",
            "briefcase_lid": "Opened briefcase",
            "ending_exit": "Returned to menu",
            "heaven_door": "Entered heaven door",
            "heaven_retry": "Restarted match",
        }
        return mapping.get(code, code)

    mapping_zh = {
        "menu_skip": "跳过开场动画",
        "menu_start": "自动进入单人模式",
        "take_pills": "拿起无尽加倍药瓶",
        "pill_yes": "服用药丸（无尽加倍）",
        "pill_no": "拒绝药丸（经典模式）",
        "bathroom_door": "踢开洗手间门",
        "backroom_door": "推开后门进入赌桌",
        "waiver_pickup": "拿起生死状",
        "waiver_type": f"签字输入：{arg}",
        "waiver_enter": "确认签字 (AI)",
        "grab_item": "自动抽取道具",
        "place_grid": f"放入桌面格 #{arg}",
        "aim_dealer": "举枪瞄准恶魔",
        "aim_self": "举枪瞄准自己",
        "shoot_dealer": "开枪 -> 恶魔",
        "shoot_self": "开枪 -> 自己",
        "use_item": f"使用道具：{item_lbl}",
        "adrenaline": f"注射肾上腺素 -> 偷取 {item_lbl}",
        "steal_item": f"偷取恶魔道具：{item_lbl}",
        "double_yes": "选择：继续加倍",
        "double_no": "选择：带走奖金",
        "latch_l": "打开奖金箱左锁",
        "latch_r": "打开奖金箱右锁",
        "briefcase_lid": "掀开奖金箱盖",
        "ending_exit": "结算完毕返回主菜单",
        "heaven_door": "推开重生之门",
        "heaven_retry": "自动重新挑战",
    }
    return mapping_zh.get(code, code)


def format_cash(amount: int) -> str:
    return f"${max(0, int(amount)):,}"
