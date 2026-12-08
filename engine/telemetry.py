"""Live single-player telemetry receiver, dual-mode synchronizer, and autopilot command sender.

Communicates over localhost UDP with `bridge/telemetry_tree.gd` running inside the
unmodified Steam `Buckshot Roulette.exe`:
- Inbound  127.0.0.1:19876 <- real-time single-player JSON state snapshots.
- Outbound 127.0.0.1:19877 -> optional single-player autopilot actions.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from .items import (
    EMPTY_INV,
    IDX_ADRENALINE,
    IDX_BEER,
    IDX_CIG,
    IDX_CUFF,
    IDX_GLASS,
    IDX_INVERTER,
    IDX_MEDICINE,
    IDX_PHONE,
    IDX_SAW,
    inv_add,
)
from .state import (
    CUFF_FREE,
    GameState,
    SHELL_BLANK,
    SHELL_LIVE,
    SHELL_UNKNOWN,
    ShellTracker,
    TURN_DEALER,
    TURN_PLAYER,
)

TELEMETRY_HOST = "127.0.0.1"
TELEMETRY_PORT = 19876
COMMAND_PORT = 19877

# Exact lowercase itemName strings used in Buckshot Roulette v2.2.0.6
GAME_ITEM_NAME_TO_IDX: Dict[str, int] = {
    "magnifying glass": IDX_GLASS,
    "beer": IDX_BEER,
    "cigarettes": IDX_CIG,
    "handcuffs": IDX_CUFF,
    "handsaw": IDX_SAW,
    "burner phone": IDX_PHONE,
    "inverter": IDX_INVERTER,
    "adrenaline": IDX_ADRENALINE,
    "expired medicine": IDX_MEDICINE,
}

IDX_TO_GAME_ITEM_NAME: Dict[int, str] = {v: k for k, v in GAME_ITEM_NAME_TO_IDX.items()}


def find_buckshot_exe() -> Optional[str]:
    """Auto-locate Steam's `Buckshot Roulette.exe` via Windows Registry & Steam libraryfolders.vdf."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
    except ImportError:
        return None

    steam_paths: List[str] = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for sub in (r"Software\Valve\Steam", r"SOFTWARE\WOW6432Node\Valve\Steam"):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    for val in ("SteamPath", "InstallPath"):
                        try:
                            p, _ = winreg.QueryValueEx(k, val)
                            if p and os.path.isdir(p):
                                norm = os.path.normpath(p)
                                if norm.lower() not in [x.lower() for x in steam_paths]:
                                    steam_paths.append(norm)
                        except OSError:
                            pass
            except OSError:
                pass

    libs = list(steam_paths)
    for sp in steam_paths:
        vdf = os.path.join(sp, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(vdf):
            try:
                with open(vdf, "r", encoding="utf-8", errors="ignore") as fh:
                    txt = fh.read()
                for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                    p = os.path.normpath(m.group(1).replace("\\\\", "\\"))
                    if os.path.isdir(p) and p.lower() not in [x.lower() for x in libs]:
                        libs.append(p)
            except OSError:
                pass

    for lib in libs:
        cand = os.path.join(
            lib,
            "steamapps",
            "common",
            "Buckshot Roulette",
            "Buckshot Roulette_windows",
            "Buckshot Roulette.exe",
        )
        if os.path.isfile(cand):
            return cand
    return None


def _persistent_bridge_dir() -> str:
    """Return a stable, writable directory for extracted bridge scripts when frozen."""
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        return os.path.join(local_app, "BuckshotRouletteAI", "bridge")
    return os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "bridge")


def get_app_icon_path() -> Optional[str]:
    """Return path to `docs/assets/app.ico` in source or frozen PyInstaller bundles."""
    candidates: List[str] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "docs", "assets", "app.ico"))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "docs", "assets", "app.ico"))
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates.append(os.path.join(base_dir, "docs", "assets", "app.ico"))
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def get_bridge_script_path() -> str:
    """Return an absolute, persistent path to `bridge/telemetry_tree.gd`.

    Supports source checkouts, portable builds, and single-file PyInstaller `.exe`
    (auto-syncs bundled script to `%LOCALAPPDATA%/BuckshotRouletteAI/bridge/telemetry_tree.gd`
    so Godot & Steam Launch Options keep a valid non-temporary path across restarts).
    """
    if getattr(sys, "frozen", False):
        exe_side = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "bridge", "telemetry_tree.gd")
        if os.path.isfile(exe_side):
            return exe_side
        meipass = getattr(sys, "_MEIPASS", "")
        bundled = os.path.join(meipass, "bridge", "telemetry_tree.gd") if meipass else ""
        if bundled and os.path.isfile(bundled):
            target_dir = _persistent_bridge_dir()
            target = os.path.join(target_dir, "telemetry_tree.gd")
            try:
                os.makedirs(target_dir, exist_ok=True)
                with open(bundled, "rb") as src_f:
                    data = src_f.read()
                need_write = True
                if os.path.isfile(target):
                    try:
                        with open(target, "rb") as dst_f:
                            need_write = dst_f.read() != data
                    except OSError:
                        need_write = True
                if need_write:
                    with open(target, "wb") as dst_f:
                        dst_f.write(data)
                return target
            except OSError:
                return bundled
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, "bridge", "telemetry_tree.gd")


def get_steam_launch_option_str() -> str:
    """Return exact string users can paste into Steam -> Properties -> Launch Options."""
    return f'--script "{get_bridge_script_path()}"'


def launch_game_with_bridge(exe_path: Optional[str] = None) -> Tuple[bool, str]:
    """Launch unmodified Steam Buckshot Roulette with our single-player bridge script."""
    exe = exe_path or find_buckshot_exe()
    if not exe or not os.path.isfile(exe):
        return False, "未自动检测到 Steam《恶魔轮盘》安装路径，请确认已安装游戏。"
    script = get_bridge_script_path()
    if not os.path.isfile(script):
        return False, f"找不到桥接脚本：{script}"
    try:
        subprocess.Popen([exe, "--script", script], cwd=os.path.dirname(exe))
        return True, f"已启动：{os.path.basename(exe)}"
    except Exception as exc:
        return False, f"启动失败：{exc}"


def _items_list_to_inv(names: List[str]) -> Tuple[int, ...]:
    inv = EMPTY_INV
    for raw in names:
        idx = GAME_ITEM_NAME_TO_IDX.get(str(raw).strip().lower())
        if idx is not None:
            inv = inv_add(inv, idx, 1)
    return inv


def action_to_bridge_command(action: Tuple) -> Optional[dict]:
    """Convert a solver `Action` tuple into a bridge UDP command payload."""
    kind = action[0]
    if kind == "shoot_opponent":
        return {"cmd": "shoot_opponent"}
    if kind == "shoot_self":
        return {"cmd": "shoot_self"}
    if kind == "use_item":
        name = IDX_TO_GAME_ITEM_NAME.get(action[1])
        return {"cmd": "use_item", "item": name} if name else None
    if kind == "adrenaline":
        target = IDX_TO_GAME_ITEM_NAME.get(action[1])
        return {"cmd": "adrenaline", "target": target} if target else None
    return None


@dataclass
class TelemetrySnapshot:
    status: str  # "disconnected", "booted", "menu", "multiplayer_paused", "in_game"
    timestamp: float
    phase: str = "menu"
    fair_state: Optional[GameState] = None
    full_state: Optional[GameState] = None
    raw_sequence: Tuple[int, ...] = ()
    pending_steal: str = ""
    last_exec_code: str = ""
    last_exec_arg: str = ""
    current_round: int = 0
    batch_index: int = 0
    don_rounds_beat: int = 0
    current_cash: int = 0


class DualModeSynchronizer:
    """Maintains synchronized Fair (hidden unrevealed shells) & Full-Sequence states."""

    def __init__(self) -> None:
        self._fair_shells: ShellTracker = ShellTracker.new_load(0, 0)
        self._prev_seq: Tuple[int, ...] = ()
        self._prev_turn_items: set[str] = set()
        self._prev_anim: str = ""
        self._prev_phone_slot: int = -1
        self._prev_batch_round: Tuple[bool, int, int] = (False, -1, -1)

    def reset(self) -> None:
        self._fair_shells = ShellTracker.new_load(0, 0)
        self._prev_seq = ()
        self._prev_turn_items = set()
        self._prev_anim = ""
        self._prev_phone_slot = -1
        self._prev_batch_round = (False, -1, -1)

    def process_packet(self, data: dict, now: Optional[float] = None) -> TelemetrySnapshot:
        ts = now if now is not None else time.time()
        status = str(data.get("status", "menu"))
        phase = str(data.get("phase", status))
        exec_code = str(data.get("last_exec_code", ""))
        exec_arg = str(data.get("last_exec_arg", ""))

        if status != "in_game":
            if status in ("menu", "multiplayer_paused"):
                self.reset()
            return TelemetrySnapshot(
                status=status,
                timestamp=ts,
                phase=phase,
                last_exec_code=exec_code,
                last_exec_arg=exec_arg,
            )

        endless = bool(data.get("endless", False))
        batch_idx = int(data.get("batch_index", 0))
        cur_round = int(data.get("current_round", 0))
        don_rounds = int(data.get("don_rounds_beat", 0))
        mode = "double" if endless else ("classic_r1", "classic_r2", "classic_r3")[max(0, min(2, batch_idx))]

        raw_seq_str = data.get("sequence") or []
        seq = tuple(SHELL_LIVE if str(s).lower() == "live" else SHELL_BLANK for s in raw_seq_str)
        cur_live = sum(1 for x in seq if x == SHELL_LIVE)
        cur_blank = len(seq) - cur_live
        turn = TURN_PLAYER if bool(data.get("is_player_turn", True)) else TURN_DEALER

        self._update_fair_shells(
            seq=seq,
            cur_live=cur_live,
            cur_blank=cur_blank,
            batch_round=(endless, batch_idx, cur_round),
            turn_items=set(str(x).lower() for x in (data.get("player_turn_items") or [])),
            player_anim=str(data.get("player_anim", "")),
            phone_slot=int(data.get("phone_slot", -1)),
        )

        full_shells = ShellTracker(
            orig_live=cur_live,
            orig_blank=cur_blank,
            known=seq,
            current_inverted=False,
        ).canonicalize()

        p_hp = max(0, int(data.get("player_hp", 0)))
        d_hp = max(0, int(data.get("dealer_hp", 0)))
        max_hp = max(2, int(data.get("max_hp", 4)), p_hp, d_hp)
        items_per_load = max(0, int(data.get("items_per_load", 4)))
        p_inv = _items_list_to_inv(data.get("player_items") or [])
        d_inv = _items_list_to_inv(data.get("dealer_items") or [])
        turn = TURN_PLAYER if bool(data.get("is_player_turn", True)) else TURN_DEALER

        d_knows = bool(data.get("dealer_knows_shell", False))
        d_known_str = str(data.get("dealer_known_shell", "")).lower()
        dealer_knows_current = (
            SHELL_LIVE if (d_knows and d_known_str == "live")
            else (SHELL_BLANK if (d_knows and d_known_str == "blank") else SHELL_UNKNOWN)
        )

        d_cuff = int(data.get("dealer_cuff", CUFF_FREE))
        p_cuff = int(data.get("player_cuff", CUFF_FREE))

        common = dict(
            player_hp=p_hp,
            dealer_hp=d_hp,
            max_hp=max_hp,
            player_inv=p_inv,
            dealer_inv=d_inv,
            turn=turn,
            saw_active=bool(data.get("saw_active", False)),
            dealer_cuff=d_cuff if d_cuff in (0, 1, 2) else CUFF_FREE,
            player_cuff=p_cuff if p_cuff in (0, 1, 2) else CUFF_FREE,
            mode=mode,
            player_wires_cut=bool(data.get("player_wires_cut", False)),
            dealer_wires_cut=bool(data.get("dealer_wires_cut", False)),
            dealer_knows_current=dealer_knows_current,
            items_per_load=items_per_load,
        )

        return TelemetrySnapshot(
            status="in_game",
            timestamp=ts,
            phase=phase,
            fair_state=GameState(shells=self._fair_shells, **common),
            full_state=GameState(shells=full_shells, **common),
            raw_sequence=seq,
            pending_steal=str(data.get("pending_steal", "")),
            last_exec_code=exec_code,
            last_exec_arg=exec_arg,
            current_round=cur_round,
            batch_index=batch_idx,
            don_rounds_beat=don_rounds,
            current_cash=max(0, int(data.get("current_cash", 0))),
        )

    def _update_fair_shells(
        self,
        seq: Tuple[int, ...],
        cur_live: int,
        cur_blank: int,
        batch_round: Tuple[bool, int, int],
        turn_items: set[str],
        player_anim: str,
        phone_slot: int,
    ) -> None:
        prev_len = len(self._prev_seq)
        cur_len = len(seq)

        if cur_len == 0:
            self._fair_shells = ShellTracker.new_load(0, 0)
        elif prev_len == 0 or cur_len > prev_len or batch_round != self._prev_batch_round:
            self._fair_shells = ShellTracker.new_load(cur_live, cur_blank)
        elif cur_len < prev_len:
            for k in range(prev_len - cur_len):
                if k < len(self._prev_seq):
                    self._fair_shells = self._fair_shells.pop_current(self._prev_seq[k])
            if self._fair_shells.total != cur_len:
                self._fair_shells = ShellTracker.new_load(cur_live, cur_blank)
        elif cur_len == prev_len and cur_len > 0:
            if seq[0] != self._prev_seq[0] and seq[1:] == self._prev_seq[1:]:
                self._fair_shells = self._fair_shells.invert_current()

        if (
            cur_len > 0
            and not self._fair_shells.current_inverted
            and (self._fair_shells.orig_live != cur_live or self._fair_shells.orig_blank != cur_blank)
        ):
            self._fair_shells = ShellTracker.new_load(cur_live, cur_blank)

        if cur_len > 0:
            glass_triggered = (
                ("magnifying glass" in turn_items and "magnifying glass" not in self._prev_turn_items)
                or (player_anim == "player use magnifier" and self._prev_anim != "player use magnifier")
            )
            if glass_triggered:
                self._fair_shells = self._fair_shells.reveal_current(seq[0])

            if 1 <= phone_slot < cur_len and phone_slot != self._prev_phone_slot:
                self._fair_shells = self._fair_shells.reveal_future(phone_slot, seq[phone_slot])

        self._prev_seq = seq
        self._prev_turn_items = turn_items
        self._prev_anim = player_anim
        self._prev_phone_slot = phone_slot
        self._prev_batch_round = batch_round


class TelemetryBridgeClient:
    """Bidirectional localhost UDP bridge (inbound telemetry + outbound autopilot commands)."""

    def __init__(
        self,
        on_snapshot: Callable[[TelemetrySnapshot], None],
        host: str = TELEMETRY_HOST,
        telemetry_port: int = TELEMETRY_PORT,
        command_port: int = COMMAND_PORT,
    ) -> None:
        self._on_snapshot = on_snapshot
        self._host = host
        self._telemetry_port = telemetry_port
        self._command_port = command_port
        self._sync = DualModeSynchronizer()
        self._running = False
        self._sock: Optional[socket.socket] = None
        self._cmd_sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._cmd_seq: int = 0
        self.last_packet_time: float = 0.0
        self.last_status: str = "disconnected"
        self.bind_error: Optional[str] = None

    def start(self) -> bool:
        if self._running:
            return True
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self._host, self._telemetry_port))
            sock.settimeout(0.4)
            self._sock = sock
            self._cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.bind_error = None
        except OSError as exc:
            self.bind_error = str(exc)
            return False

        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        for s in (self._sock, self._cmd_sock):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
        self._sock = None
        self._cmd_sock = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def send_command(self, payload: dict) -> bool:
        """Send a single-player autopilot command packet to Godot."""
        if not self._running or self._cmd_sock is None:
            return False
        self._cmd_seq += 1
        pkt = dict(payload)
        pkt["seq"] = self._cmd_seq
        try:
            raw = json.dumps(pkt, ensure_ascii=False).encode("utf-8")
            self._cmd_sock.sendto(raw, (self._host, self._command_port))
            return True
        except OSError:
            return False

    def _loop(self) -> None:
        while self._running and self._sock is not None:
            try:
                raw, _addr = self._sock.recvfrom(65535)
            except socket.timeout:
                if self.last_status != "disconnected" and (time.time() - self.last_packet_time) > 4.0:
                    self.last_status = "disconnected"
                    self._sync.reset()
                    try:
                        self._on_snapshot(TelemetrySnapshot(status="disconnected", timestamp=time.time()))
                    except Exception:
                        pass
                continue
            except OSError:
                break

            try:
                data = json.loads(raw.decode("utf-8", errors="replace"))
            except Exception:
                continue

            now = time.time()
            self.last_packet_time = now
            snap = self._sync.process_packet(data, now=now)
            self.last_status = snap.status
            try:
                self._on_snapshot(snap)
            except Exception:
                pass
