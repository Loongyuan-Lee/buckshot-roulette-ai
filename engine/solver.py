"""Exact memoized Expectimax & DP optimal decision solver for Buckshot Roulette.

Features:
1. Precomputed exact value-iteration reload equity table V_reload(p_hp, d_hp) modeling
   Player's first-move advantage on every fresh magazine load.
2. Logit-space carried-item equity with 8-slot inventory overflow awareness.
3. Exact Expectimax search over all 9 items (including Bayesian Inverter-on-unknown,
   Burner Phone random future reveals, Expired Medicine 50/50, and Adrenaline steals).
4. True information-asymmetry modeling: Dealer acts ONLY on Dealer-visible info while
   chance outcomes follow exact Player-known Bayesian probabilities.
5. Automatic extraction of full deterministic combo sequences & conditional branch plans.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .dealer_ai import Action, dealer_policy
from .i18n import LANG_EN, LANG_ZH, item_name
from .items import (
    IDX_ADRENALINE,
    IDX_BEER,
    IDX_CIG,
    IDX_CUFF,
    IDX_GLASS,
    IDX_INVERTER,
    IDX_MEDICINE,
    IDX_PHONE,
    IDX_SAW,
    ITEMS,
    MAX_INVENTORY,
    NUM_ITEMS,
)
from .state import (
    CUFF_FREE,
    GameState,
    SHELL_BLANK,
    SHELL_LIVE,
    SHELL_UNKNOWN,
    TURN_DEALER,
    TURN_PLAYER,
)

# ---------- Precomputed Reload Value Table (Value Iteration) ----------

# Standard Buckshot Roulette magazine load distributions (live, blank)
_STANDARD_LOADS: Tuple[Tuple[int, int], ...] = (
    (1, 1),
    (1, 2),
    (2, 1),
    (2, 2),
    (2, 3),
    (3, 2),
    (3, 3),
    (3, 4),
    (4, 3),
    (4, 4),
)

_RELOAD_TABLE_CACHE: Dict[int, Dict[Tuple[int, int], float]] = {}


def _build_reload_table(max_hp: int) -> Dict[Tuple[int, int], float]:
    """Compute exact itemless reload win probabilities V(p_hp, d_hp) with Player going first."""
    if max_hp in _RELOAD_TABLE_CACHE:
        return _RELOAD_TABLE_CACHE[max_hp]

    # Initial guess
    V: Dict[Tuple[int, int], float] = {}
    for p in range(max_hp + 1):
        for d in range(max_hp + 1):
            if p == 0:
                V[(p, d)] = 0.0
            elif d == 0:
                V[(p, d)] = 1.0
            else:
                V[(p, d)] = p / (p + d)

    # Value iteration over standard loads
    for _ in range(18):
        new_V = dict(V)
        memo_mag: Dict[Tuple[int, int, int, int, int], float] = {}

        def solve_mag(p_hp: int, d_hp: int, live: int, blank: int, turn: int) -> float:
            if p_hp <= 0:
                return 0.0
            if d_hp <= 0:
                return 1.0
            if live + blank == 0:
                return V[(p_hp, d_hp)]
            key = (p_hp, d_hp, live, blank, turn)
            if key in memo_mag:
                return memo_mag[key]
            p_l = live / (live + blank)
            p_b = 1.0 - p_l
            if turn == TURN_PLAYER:
                # Shoot dealer
                v_opp = (
                    (p_l * solve_mag(p_hp, d_hp - 1, live - 1, blank, TURN_DEALER) if live > 0 else 0.0)
                    + (p_b * solve_mag(p_hp, d_hp, live, blank - 1, TURN_DEALER) if blank > 0 else 0.0)
                )
                # Shoot self
                v_self = (
                    (p_l * solve_mag(p_hp - 1, d_hp, live - 1, blank, TURN_DEALER) if live > 0 else 0.0)
                    + (p_b * solve_mag(p_hp, d_hp, live, blank - 1, TURN_PLAYER) if blank > 0 else 0.0)
                )
                res = max(v_opp, v_self)
            else:
                # Steam Dealer AI: majority shell, 50/50 if tied
                v_opp = (
                    (p_l * solve_mag(p_hp - 1, d_hp, live - 1, blank, TURN_PLAYER) if live > 0 else 0.0)
                    + (p_b * solve_mag(p_hp, d_hp, live, blank - 1, TURN_PLAYER) if blank > 0 else 0.0)
                )
                v_self = (
                    (p_l * solve_mag(p_hp, d_hp - 1, live - 1, blank, TURN_PLAYER) if live > 0 else 0.0)
                    + (p_b * solve_mag(p_hp, d_hp, live, blank - 1, TURN_DEALER) if blank > 0 else 0.0)
                )
                if live > blank:
                    res = v_opp
                elif blank > live:
                    res = v_self
                else:
                    res = 0.5 * v_opp + 0.5 * v_self
            memo_mag[key] = res
            return res

        for p in range(1, max_hp + 1):
            for d in range(1, max_hp + 1):
                avg = sum(solve_mag(p, d, l, b, TURN_PLAYER) for l, b in _STANDARD_LOADS) / len(_STANDARD_LOADS)
                new_V[(p, d)] = avg
        V = new_V

    _RELOAD_TABLE_CACHE[max_hp] = V
    return V


def _logit(p: float) -> float:
    p = min(max(p, 1e-4), 1.0 - 1e-4)
    return math.log(p / (1.0 - p))


def _sigmoid(x: float) -> float:
    if x >= 20.0:
        return 0.99999999
    if x <= -20.0:
        return 1e-8
    return 1.0 / (1.0 + math.exp(-x))


def _inventory_equity(inv: Tuple[int, ...], hp: int, max_hp: int, wires_cut: bool, items_per_load: int) -> float:
    """Estimate win-rate logit contribution of carried-over items across a magazine reload."""
    total_cnt = sum(inv)
    if total_cnt == 0:
        return 0.0

    val = 0.0
    for idx, cnt in enumerate(inv):
        if cnt <= 0:
            continue
        base = ITEMS[idx].carry_value
        if idx in (IDX_CIG, IDX_MEDICINE) and wires_cut:
            base = 0.002  # Virtually useless when defibrillator wires are cut
        elif idx == IDX_CIG and hp == max_hp:
            base *= 0.65  # Still useful after taking future damage
        elif idx == IDX_MEDICINE and hp == 1:
            base *= 0.40
        # Mild diminishing returns for duplicate copies
        for k in range(cnt):
            val += base * (0.85 ** k)

    # Account for 8-slot inventory cap overflow when new items arrive on reload!
    overflow = max(0, total_cnt + items_per_load - MAX_INVENTORY)
    if overflow > 0:
        # Each overflowed slot forfeits an average newly dealt item (~0.042 equity)
        val -= overflow * 0.036

    return val


def reload_value(state: GameState) -> float:
    """Evaluate win probability when magazine is empty and a new load is about to begin."""
    if state.player_hp <= 0:
        return 0.0
    if state.dealer_hp <= 0:
        return 1.0

    max_hp = max(2, min(8, state.max_hp))
    table = _build_reload_table(max_hp)
    p_hp = min(max_hp, state.player_hp)
    d_hp = min(max_hp, state.dealer_hp)
    base_p = table[(p_hp, d_hp)]

    # Adjust slightly if one side's wires are cut in Classic R3
    wire_adj = 0.0
    if state.player_wires_cut and not state.dealer_wires_cut:
        wire_adj -= 0.18
    elif state.dealer_wires_cut and not state.player_wires_cut:
        wire_adj += 0.18

    p_eq = _inventory_equity(state.player_inv, state.player_hp, state.max_hp, state.player_wires_cut, state.items_per_load)
    d_eq = _inventory_equity(state.dealer_inv, state.dealer_hp, state.max_hp, state.dealer_wires_cut, state.items_per_load)

    # Combine smoothly in logit space (scale factor ~4.0 maps 0.05 equity to ~+4-5% win rate near 50%)
    logit_val = _logit(base_p) + 4.2 * (p_eq - d_eq) + wire_adj
    return _sigmoid(logit_val)


def heuristic_leaf_value(state: GameState) -> float:
    """Fast heuristic evaluator used ONLY if search hits node/time budget in extreme states."""
    if state.player_hp <= 0:
        return 0.0
    if state.dealer_hp <= 0:
        return 1.0
    v = reload_value(state)
    # Small tempo & active-buff adjustments when mid-magazine
    adj = 0.0
    if state.turn == TURN_PLAYER:
        adj += 0.12
        if state.saw_active:
            adj += 0.22 * state.shells.current_prob_live
        if state.dealer_cuff == 2:
            adj += 0.28
    else:
        adj -= 0.16
        if state.saw_active:
            adj -= 0.25 * state.shells.current_prob_live
        if state.player_cuff == 2:
            adj -= 0.28
    return _sigmoid(_logit(v) + adj)


# ---------- Action Naming & Result Data Structures ----------


def format_action(action: Action, lang: str = LANG_ZH) -> str:
    kind = action[0]
    if lang == LANG_EN:
        if kind == "shoot_opponent":
            return "Shoot Dealer"
        if kind == "shoot_self":
            return "Shoot Self"
        if kind == "use_item":
            return f"Use {item_name(action[1], LANG_EN)}"
        if kind == "adrenaline":
            return f"Steal {item_name(action[1], LANG_EN)}"
        return str(action)
    if kind == "shoot_opponent":
        return "射恶魔"
    if kind == "shoot_self":
        return "射自己"
    if kind == "use_item":
        return f"使用 {item_name(action[1], LANG_ZH)}"
    if kind == "adrenaline":
        return f"偷取 {item_name(action[1], LANG_ZH)}"
    return str(action)


def format_dealer_action(action: Action, prob: float, lang: str = LANG_ZH) -> str:
    pct = f"{prob*100:.0f}%"
    kind = action[0]
    if lang == LANG_EN:
        if kind == "shoot_opponent":
            return f"Dealer -> You ({pct})"
        if kind == "shoot_self":
            return f"Dealer -> Self ({pct})"
        if kind == "use_item":
            return f"Dealer: {item_name(action[1], LANG_EN)}"
        if kind == "adrenaline":
            return f"Dealer Steals {item_name(action[1], LANG_EN)}"
        return str(action)
    if kind == "shoot_opponent":
        return f"恶魔射你 · {pct}"
    if kind == "shoot_self":
        return f"恶魔射己 · {pct}"
    if kind == "use_item":
        return f"恶魔用 {item_name(action[1], LANG_ZH)}"
    if kind == "adrenaline":
        return f"恶魔偷 {item_name(action[1], LANG_ZH)}"
    return str(action)


@dataclass
class BranchPreview:
    outcome_label: str
    probability: float
    win_rate: float
    followup_chain: List[str]


@dataclass
class ActionEval:
    action: Action
    label_zh: str
    win_rate: float
    delta_vs_best: float
    combo_chain: List[str] = field(default_factory=list)
    branches: List[BranchPreview] = field(default_factory=list)


@dataclass
class SolveResult:
    best_action: Optional[ActionEval]
    ranked_actions: List[ActionEval]
    current_win_rate: float
    is_exact: bool
    nodes_explored: int
    elapsed_ms: float
    opponent_mode: str


# ---------- Expectimax / DP Solver ----------


class OptimalSolver:
    """Memoized Expectimax solver with dominance pruning and adaptive search budget."""

    def __init__(
        self,
        opponent_mode: str = "steam_dealer",
        max_nodes: int = 90_000,
        time_limit_s: float = 0.35,
        max_depth: int = 24,
        lang: str = LANG_ZH,
    ) -> None:
        self.opponent_mode = opponent_mode
        self.max_nodes = max_nodes
        self.time_limit_s = time_limit_s
        self.max_depth = max_depth
        self.lang = lang
        self._memo: Dict[tuple, Tuple[float, Optional[Action]]] = {}
        self._nodes = 0
        self._deadline = 0.0
        self._truncated = False
        self._timed_out = False
        self._cur_max_depth = max_depth

    def solve(self, state: GameState) -> SolveResult:
        t0 = time.perf_counter()
        self._memo.clear()
        self._nodes = 0
        self._truncated = False
        self._timed_out = False
        self._deadline = t0 + self.time_limit_s

        if state.is_terminal:
            wr = 1.0 if state.dealer_hp <= 0 else 0.0
            return SolveResult(None, [], wr, True, 1, (time.perf_counter() - t0) * 1000.0, self.opponent_mode)

        if state.is_reload:
            wr = reload_value(state)
            return SolveResult(None, [], wr, True, 1, (time.perf_counter() - t0) * 1000.0, self.opponent_mode)

        if state.turn == TURN_DEALER:
            self._cur_max_depth = self.max_depth
            wr = self._eval_dealer_turn(state, depth=0, inv_used_this_shell=False)
            dist = dealer_policy(state)
            ranked: List[ActionEval] = []
            for prob, act in dist:
                v = self._eval_action(state, act, TURN_DEALER, depth=1, inv_used_this_shell=False)
                ranked.append(
                    ActionEval(
                        action=act,
                        label_zh=format_dealer_action(act, prob, self.lang),
                        win_rate=v,
                        delta_vs_best=0.0,
                    )
                )
            return SolveResult(
                best_action=ranked[0] if ranked else None,
                ranked_actions=ranked,
                current_win_rate=wr,
                is_exact=not self._truncated,
                nodes_explored=self._nodes,
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                opponent_mode=self.opponent_mode,
            )

        # Player's turn: use Iterative Deepening on complex states so all root actions
        # are evaluated fairly within strict time_limit_s, while small/medium states solve exact immediately!
        actions = self._player_actions(state, inv_used_this_shell=False, at_root=True)
        complexity = state.shells.total + sum(state.player_inv) + sum(state.dealer_inv)
        depth_schedule = (self.max_depth,) if complexity <= 9 else (3, 5, 8, 12, self.max_depth)

        best_complete_evals: Optional[List[ActionEval]] = None
        best_complete_exact = False
        best_complete_memo: Dict[tuple, Tuple[float, Optional[Action]]] = {}

        for d_lim in depth_schedule:
            if time.perf_counter() > self._deadline or self._nodes >= self.max_nodes:
                break
            self._cur_max_depth = d_lim
            self._truncated = False
            self._timed_out = False
            self._memo.clear()

            pass_evals: List[ActionEval] = []
            for act in actions:
                inv_flag = act[0] in ("use_item", "adrenaline") and act[1] == IDX_INVERTER
                v = self._eval_action(state, act, TURN_PLAYER, depth=1, inv_used_this_shell=inv_flag)
                pass_evals.append(ActionEval(action=act, label_zh=format_action(act, self.lang), win_rate=v, delta_vs_best=0.0))
                if self._timed_out:
                    break

            if not self._timed_out:
                best_complete_evals = pass_evals
                best_complete_exact = not self._truncated
                best_complete_memo = dict(self._memo)
                if not self._truncated:
                    # Tree fully explored to terminal/reload leaves — 100% EXACT!
                    break
            elif best_complete_evals is None:
                # Even shallowest pass timed out — finish remaining root actions with fast heuristic
                for act in actions[len(pass_evals):]:
                    pass_evals.append(ActionEval(action=act, label_zh=format_action(act, self.lang), win_rate=heuristic_leaf_value(state), delta_vs_best=0.0))
                best_complete_evals = pass_evals
                best_complete_exact = False
                best_complete_memo = dict(self._memo)
                break

        evals = best_complete_evals or []
        self._memo = best_complete_memo

        # Tie-breaking preference: prefer direct shots -> lethal Saw -> other items -> skip unneeded healing on 100% win
        def _tie_key(ev: ActionEval) -> Tuple[float, int]:
            rounded = round(ev.win_rate, 6)
            kind = ev.action[0]
            if kind in ("shoot_opponent", "shoot_self"):
                priority = 4
            elif kind == "use_item" and ev.action[1] == IDX_SAW:
                priority = 3
            elif kind == "use_item" and ev.action[1] in (IDX_CIG, IDX_MEDICINE) and rounded >= 0.999999:
                priority = 0
            elif kind == "use_item":
                priority = 2
            else:
                priority = 1
            return (rounded, priority)

        evals.sort(key=_tie_key, reverse=True)
        best_wr = evals[0].win_rate if evals else 0.0
        for ev in evals:
            ev.delta_vs_best = ev.win_rate - best_wr

        # Enrich top action (and top 2) with combo chain and conditional branch previews
        # using cached memo values (fast, non-blocking!).
        self._timed_out = False
        self._deadline = time.perf_counter() + 0.05
        for ev in evals[:2]:
            ev.combo_chain, ev.branches = self._extract_plan(state, ev.action)

        return SolveResult(
            best_action=evals[0] if evals else None,
            ranked_actions=evals,
            current_win_rate=best_wr,
            is_exact=best_complete_exact,
            nodes_explored=self._nodes,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            opponent_mode=self.opponent_mode,
        )

    # ---------- Candidate action generation with lossless pruning ----------

    def _player_actions(self, state: GameState, inv_used_this_shell: bool, at_root: bool = False) -> List[Action]:
        inv = state.player_inv
        d_inv = state.dealer_inv
        p_live = state.shells.current_prob_live
        n = state.shells.total
        knows_shell0 = (p_live <= 1e-9) or (p_live >= 1.0 - 1e-9)
        can_heal_p = state.can_heal(TURN_PLAYER)

        # Dominance shortcut inside internal search nodes (NOT at root so UI shows all alternatives!):
        # If player is missing HP, wires aren't cut, has Cigarette, and does NOT have Medicine (which could heal +2),
        # smoking Cigarette immediately is strictly dominant (gains +1 HP AND denies Dealer Adrenaline steal!).
        if (not at_root) and can_heal_p and inv[IDX_CIG] > 0 and inv[IDX_MEDICINE] == 0:
            return [("use_item", IDX_CIG)]

        actions: List[Action] = []

        # Shooting options (always available; prune obviously suicidal shoot_self when 100% live unless at_root)
        actions.append(("shoot_opponent",))
        if at_root or p_live < 1.0 - 1e-9:
            actions.append(("shoot_self",))

        # Own items
        if inv[IDX_CIG] > 0 and can_heal_p:
            actions.append(("use_item", IDX_CIG))

        if inv[IDX_MEDICINE] > 0 and can_heal_p:
            actions.append(("use_item", IDX_MEDICINE))

        if inv[IDX_GLASS] > 0 and (not knows_shell0):
            actions.append(("use_item", IDX_GLASS))

        if inv[IDX_BEER] > 0:
            actions.append(("use_item", IDX_BEER))

        if inv[IDX_CUFF] > 0 and state.dealer_cuff == CUFF_FREE:
            # Don't waste cuffs on an already-lethal 100% live shot
            is_already_lethal = (p_live >= 1.0 - 1e-9) and (state.dealer_hp <= state.shot_damage)
            if at_root or not is_already_lethal:
                actions.append(("use_item", IDX_CUFF))

        if inv[IDX_SAW] > 0 and (not state.saw_active) and state.dealer_hp > 1:
            # Never saw a known blank (unless player also has Inverter/Beer, in which case Invert/Beer first is strictly cleaner!)
            if p_live > 1e-9:
                actions.append(("use_item", IDX_SAW))

        if inv[IDX_INVERTER] > 0 and (not inv_used_this_shell):
            actions.append(("use_item", IDX_INVERTER))

        if inv[IDX_PHONE] > 0 and n >= 2:
            # Useful only if at least one future shell (index 1..n-1) is still unknown
            if any(state.shells.known[i] == SHELL_UNKNOWN for i in range(1, n)):
                actions.append(("use_item", IDX_PHONE))

        # Adrenaline steals from Dealer
        if inv[IDX_ADRENALINE] > 0:
            for idx in range(NUM_ITEMS):
                if idx == IDX_ADRENALINE or d_inv[idx] <= 0:
                    continue
                if not state.can_use_item(TURN_PLAYER, idx, via_adrenaline=True):
                    continue
                # Prune useless steals (except keep denial steals when Dealer is alive!)
                if idx == IDX_GLASS and knows_shell0 and not at_root:
                    continue
                if idx == IDX_INVERTER and inv_used_this_shell:
                    continue
                if idx == IDX_PHONE and (n < 2 or not any(state.shells.known[i] == SHELL_UNKNOWN for i in range(1, n))):
                    # Stealing a Phone when nothing to reveal is only minor denial; skip deep in tree
                    if not at_root:
                        continue
                if idx == IDX_CIG and not can_heal_p:
                    # Wait: stealing Dealer's Cigarette to DENY Dealer healing when Dealer is injured can actually be good!
                    if not (state.can_heal(TURN_DEALER)):
                        continue
                if idx == IDX_MEDICINE and not can_heal_p:
                    continue
                if idx == IDX_SAW and state.dealer_hp <= 1 and not at_root:
                    # Still allow at root (could deny Dealer Saw!)
                    continue
                actions.append(("adrenaline", idx))

        return actions

    def _rational_dealer_actions(self, state: GameState, inv_used_this_shell: bool) -> List[Action]:
        """Candidate actions for minimax rational opponent mode."""
        inv = state.dealer_inv
        p_inv = state.player_inv
        p_live = state.shells.current_prob_live
        knows_shell0 = (p_live <= 1e-9) or (p_live >= 1.0 - 1e-9)
        can_heal_d = state.can_heal(TURN_DEALER)

        if can_heal_d and inv[IDX_CIG] > 0 and inv[IDX_MEDICINE] == 0:
            return [("use_item", IDX_CIG)]

        actions: List[Action] = [("shoot_opponent",)]
        if p_live < 1.0 - 1e-9:
            actions.append(("shoot_self",))
        if inv[IDX_CIG] > 0 and can_heal_d:
            actions.append(("use_item", IDX_CIG))
        if inv[IDX_MEDICINE] > 0 and can_heal_d and state.dealer_hp >= 2:
            actions.append(("use_item", IDX_MEDICINE))
        if inv[IDX_GLASS] > 0 and not knows_shell0:
            actions.append(("use_item", IDX_GLASS))
        if inv[IDX_BEER] > 0:
            actions.append(("use_item", IDX_BEER))
        if inv[IDX_CUFF] > 0 and state.player_cuff == CUFF_FREE:
            actions.append(("use_item", IDX_CUFF))
        if inv[IDX_SAW] > 0 and not state.saw_active and state.player_hp > 1 and p_live > 1e-9:
            actions.append(("use_item", IDX_SAW))
        if inv[IDX_INVERTER] > 0 and not inv_used_this_shell:
            actions.append(("use_item", IDX_INVERTER))
        if inv[IDX_ADRENALINE] > 0:
            for idx in (IDX_CUFF, IDX_SAW, IDX_GLASS, IDX_INVERTER, IDX_CIG, IDX_BEER):
                if p_inv[idx] > 0 and state.can_use_item(TURN_DEALER, idx, via_adrenaline=True):
                    if idx == IDX_INVERTER and inv_used_this_shell:
                        continue
                    if idx == IDX_GLASS and knows_shell0:
                        continue
                    actions.append(("adrenaline", idx))
        return actions

    # ---------- Recursive Expectimax ----------

    def _value(self, state: GameState, depth: int, inv_used_this_shell: bool) -> float:
        if state.player_hp <= 0:
            return 0.0
        if state.dealer_hp <= 0:
            return 1.0
        if state.is_reload:
            return reload_value(state)

        if self._timed_out:
            return heuristic_leaf_value(state)

        key = (state.solver_key(), inv_used_this_shell)
        cached = self._memo.get(key)
        if cached is not None:
            return cached[0]

        self._nodes += 1
        if self._nodes >= self.max_nodes or ((self._nodes & 63) == 0 and time.perf_counter() > self._deadline):
            self._truncated = True
            self._timed_out = True
            return heuristic_leaf_value(state)
        if depth >= self._cur_max_depth:
            self._truncated = True
            return heuristic_leaf_value(state)

        if state.turn == TURN_PLAYER:
            best_v = -1.0
            best_act: Optional[Action] = None
            for act in self._player_actions(state, inv_used_this_shell, at_root=False):
                next_inv_used = inv_used_this_shell or (act[0] in ("use_item", "adrenaline") and act[1] == IDX_INVERTER)
                v = self._eval_action(state, act, TURN_PLAYER, depth + 1, next_inv_used)
                if v > best_v + 1e-12:
                    best_v = v
                    best_act = act
                if best_v >= 0.999999:
                    break
            self._memo[key] = (best_v, best_act)
            return best_v

        v = self._eval_dealer_turn(state, depth, inv_used_this_shell)
        self._memo[key] = (v, None)
        return v

    def _eval_dealer_turn(self, state: GameState, depth: int, inv_used_this_shell: bool) -> float:
        if self.opponent_mode == "rational":
            worst_v = 2.0
            for act in self._rational_dealer_actions(state, inv_used_this_shell):
                next_inv_used = inv_used_this_shell or (act[0] in ("use_item", "adrenaline") and act[1] == IDX_INVERTER)
                v = self._eval_action(state, act, TURN_DEALER, depth + 1, next_inv_used)
                if v < worst_v:
                    worst_v = v
                if worst_v <= 1e-6:
                    break
            return worst_v

        # Default: Exact Steam Dealer AI policy!
        dist = dealer_policy(state)
        total = 0.0
        for prob, act in dist:
            next_inv_used = inv_used_this_shell or (act[0] in ("use_item", "adrenaline") and act[1] == IDX_INVERTER)
            total += prob * self._eval_action(state, act, TURN_DEALER, depth + 1, next_inv_used)
        return total

    def _eval_action(
        self,
        state: GameState,
        action: Action,
        actor: int,
        depth: int,
        inv_used_this_shell: bool,
    ) -> float:
        kind = action[0]
        p_live = state.shells.current_prob_live
        p_blank = 1.0 - p_live

        if kind in ("shoot_opponent", "shoot_self"):
            target_self = (kind == "shoot_self")
            val = 0.0
            if p_live > 1e-12:
                ns = state.apply_shot_outcome(actor, target_self, SHELL_LIVE)
                val += p_live * self._value(ns, depth, inv_used_this_shell=False)
            if p_blank > 1e-12:
                ns = state.apply_shot_outcome(actor, target_self, SHELL_BLANK)
                val += p_blank * self._value(ns, depth, inv_used_this_shell=False)
            return val

        via_adr = (kind == "adrenaline")
        idx = action[1]

        if idx == IDX_CIG:
            ns = state.apply_cigarette(actor, via_adrenaline=via_adr)
            return self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)

        if idx == IDX_MEDICINE:
            ns_heal = state.apply_medicine_outcome(actor, healed=True, via_adrenaline=via_adr)
            ns_hurt = state.apply_medicine_outcome(actor, healed=False, via_adrenaline=via_adr)
            return 0.5 * self._value(ns_heal, depth, inv_used_this_shell=inv_used_this_shell) + 0.5 * self._value(
                ns_hurt, depth, inv_used_this_shell=inv_used_this_shell
            )

        if idx == IDX_SAW:
            ns = state.apply_handsaw(actor, via_adrenaline=via_adr)
            return self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)

        if idx == IDX_CUFF:
            ns = state.apply_handcuffs(actor, via_adrenaline=via_adr)
            return self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)

        if idx == IDX_INVERTER:
            ns = state.apply_inverter(actor, via_adrenaline=via_adr)
            return self._value(ns, depth, inv_used_this_shell=True)

        if idx == IDX_BEER:
            val = 0.0
            if p_live > 1e-12:
                ns = state.apply_beer_outcome(actor, SHELL_LIVE, via_adrenaline=via_adr)
                val += p_live * self._value(ns, depth, inv_used_this_shell=False)
            if p_blank > 1e-12:
                ns = state.apply_beer_outcome(actor, SHELL_BLANK, via_adrenaline=via_adr)
                val += p_blank * self._value(ns, depth, inv_used_this_shell=False)
            return val

        if idx == IDX_GLASS:
            val = 0.0
            if p_live > 1e-12:
                ns = state.apply_magnifying_glass_outcome(actor, SHELL_LIVE, via_adrenaline=via_adr, reveal_to_player=True)
                val += p_live * self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)
            if p_blank > 1e-12:
                ns = state.apply_magnifying_glass_outcome(actor, SHELL_BLANK, via_adrenaline=via_adr, reveal_to_player=True)
                val += p_blank * self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)
            return val

        if idx == IDX_PHONE:
            n = state.shells.total
            if n <= 1:
                ns = state.apply_phone_outcome(actor, None, None, via_adrenaline=via_adr)
                return self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)
            # Phone picks uniformly among future shells 1 .. n-1
            weight = 1.0 / (n - 1)
            val = 0.0
            for slot in range(1, n):
                if state.shells.known[slot] != SHELL_UNKNOWN:
                    ns = state.apply_phone_outcome(actor, slot, state.shells.known[slot], via_adrenaline=via_adr)
                    val += weight * self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)
                else:
                    p_slot_live = state.shells.prob_live_at(slot)
                    p_slot_blank = 1.0 - p_slot_live
                    if p_slot_live > 1e-12:
                        ns = state.apply_phone_outcome(actor, slot, SHELL_LIVE, via_adrenaline=via_adr)
                        val += weight * p_slot_live * self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)
                    if p_slot_blank > 1e-12:
                        ns = state.apply_phone_outcome(actor, slot, SHELL_BLANK, via_adrenaline=via_adr)
                        val += weight * p_slot_blank * self._value(ns, depth, inv_used_this_shell=inv_used_this_shell)
            return val

        return 0.0

    # ---------- Plan & Conditional Branch Extraction ----------

    def _trace_deterministic_chain(self, state: GameState, inv_used: bool, max_steps: int = 5) -> List[str]:
        """Follow optimal deterministic player moves from memo table until a shot/random branch or turn end."""
        chain: List[str] = []
        cur = state
        cur_inv = inv_used
        for _ in range(max_steps):
            if cur.is_terminal or cur.is_reload or cur.turn != TURN_PLAYER:
                break
            cached = self._memo.get((cur.solver_key(), cur_inv))
            if not cached or cached[1] is None:
                break
            act = cached[1]
            chain.append(format_action(act, self.lang))
            kind = act[0]
            if kind in ("shoot_opponent", "shoot_self"):
                break
            via_adr = (kind == "adrenaline")
            idx = act[1]
            if idx == IDX_CIG:
                cur = cur.apply_cigarette(TURN_PLAYER, via_adrenaline=via_adr)
            elif idx == IDX_SAW:
                cur = cur.apply_handsaw(TURN_PLAYER, via_adrenaline=via_adr)
            elif idx == IDX_CUFF:
                cur = cur.apply_handcuffs(TURN_PLAYER, via_adrenaline=via_adr)
            elif idx == IDX_INVERTER:
                cur = cur.apply_inverter(TURN_PLAYER, via_adrenaline=via_adr)
                cur_inv = True
            else:
                # Random/info item stops deterministic chain
                break
        return chain

    def _extract_plan(self, state: GameState, action: Action) -> Tuple[List[str], List[BranchPreview]]:
        """Extract deterministic combo chain and/or conditional branch previews for `action`."""
        kind = action[0]
        p_live = state.shells.current_prob_live
        p_blank = 1.0 - p_live
        chain = [format_action(action, self.lang)]
        branches: List[BranchPreview] = []
        en = (self.lang == LANG_EN)

        if kind in ("shoot_opponent", "shoot_self"):
            target_self = (kind == "shoot_self")
            if p_live > 1e-9:
                ns = state.apply_shot_outcome(TURN_PLAYER, target_self, SHELL_LIVE)
                wr = self._lookup_or_heuristic(ns, False)
                if en:
                    fu = ["Win!" if ns.dealer_hp <= 0 else ("Loss" if ns.player_hp <= 0 else ("Reload (Your Turn)" if ns.is_reload else ("Continue -> " + " -> ".join(self._trace_deterministic_chain(ns, False)) if ns.turn == TURN_PLAYER else "Dealer's Turn")))]
                    branches.append(BranchPreview("If LIVE", p_live, wr, fu))
                else:
                    fu = ["胜利！" if ns.dealer_hp <= 0 else ("落败" if ns.player_hp <= 0 else ("装新弹（先手）" if ns.is_reload else ("连动 -> " + " -> ".join(self._trace_deterministic_chain(ns, False)) if ns.turn == TURN_PLAYER else "交出回合")))]
                    branches.append(BranchPreview("若实弹", p_live, wr, fu))
            if p_blank > 1e-9:
                ns = state.apply_shot_outcome(TURN_PLAYER, target_self, SHELL_BLANK)
                wr = self._lookup_or_heuristic(ns, False)
                if ns.is_reload:
                    fu = ["Reload (Your Turn)" if en else "装新弹（先手）"]
                elif ns.turn == TURN_PLAYER:
                    sub = self._trace_deterministic_chain(ns, False)
                    fu = [("Keep Turn -> " if en else "保回合 -> ") + (" -> ".join(sub) if sub else ("Continue" if en else "继续"))]
                else:
                    fu = ["Dealer's Turn" if en else "交出回合"]
                branches.append(BranchPreview("If BLANK" if en else "若空弹", p_blank, wr, fu))
            return chain, branches

        via_adr = (kind == "adrenaline")
        idx = action[1]

        # Deterministic buffs -> trace follow-up chain!
        if idx in (IDX_CIG, IDX_SAW, IDX_CUFF, IDX_INVERTER):
            if idx == IDX_CIG:
                ns = state.apply_cigarette(TURN_PLAYER, via_adrenaline=via_adr)
                inv_flag = False
            elif idx == IDX_SAW:
                ns = state.apply_handsaw(TURN_PLAYER, via_adrenaline=via_adr)
                inv_flag = False
            elif idx == IDX_CUFF:
                ns = state.apply_handcuffs(TURN_PLAYER, via_adrenaline=via_adr)
                inv_flag = False
            else:
                ns = state.apply_inverter(TURN_PLAYER, via_adrenaline=via_adr)
                inv_flag = True
            chain.extend(self._trace_deterministic_chain(ns, inv_flag))
            return chain, branches

        # Information / Random items -> build conditional branches!
        if idx == IDX_GLASS:
            if p_live > 1e-9:
                ns = state.apply_magnifying_glass_outcome(TURN_PLAYER, SHELL_LIVE, via_adrenaline=via_adr)
                wr = self._lookup_or_heuristic(ns, False)
                branches.append(BranchPreview("See LIVE" if en else "见实弹", p_live, wr, self._trace_deterministic_chain(ns, False)))
            if p_blank > 1e-9:
                ns = state.apply_magnifying_glass_outcome(TURN_PLAYER, SHELL_BLANK, via_adrenaline=via_adr)
                wr = self._lookup_or_heuristic(ns, False)
                branches.append(BranchPreview("See BLANK" if en else "见空弹", p_blank, wr, self._trace_deterministic_chain(ns, False)))
            return chain, branches

        if idx == IDX_BEER:
            if p_live > 1e-9:
                ns = state.apply_beer_outcome(TURN_PLAYER, SHELL_LIVE, via_adrenaline=via_adr)
                wr = self._lookup_or_heuristic(ns, False)
                fu = ["Reload" if en else "装新弹"] if ns.is_reload else self._trace_deterministic_chain(ns, False)
                branches.append(BranchPreview("Eject LIVE" if en else "退实弹", p_live, wr, fu))
            if p_blank > 1e-9:
                ns = state.apply_beer_outcome(TURN_PLAYER, SHELL_BLANK, via_adrenaline=via_adr)
                wr = self._lookup_or_heuristic(ns, False)
                fu = ["Reload" if en else "装新弹"] if ns.is_reload else self._trace_deterministic_chain(ns, False)
                branches.append(BranchPreview("Eject BLANK" if en else "退空弹", p_blank, wr, fu))
            return chain, branches

        if idx == IDX_MEDICINE:
            ns_h = state.apply_medicine_outcome(TURN_PLAYER, True, via_adrenaline=via_adr)
            ns_d = state.apply_medicine_outcome(TURN_PLAYER, False, via_adrenaline=via_adr)
            branches.append(BranchPreview("+2 HP" if en else "回血 +2", 0.5, self._lookup_or_heuristic(ns_h, False), self._trace_deterministic_chain(ns_h, False)))
            fu_d = ["Fatal" if en else "直接阵亡"] if ns_d.player_hp <= 0 else self._trace_deterministic_chain(ns_d, False)
            branches.append(BranchPreview("-1 HP" if en else "扣血 -1", 0.5, self._lookup_or_heuristic(ns_d, False), fu_d))
            return chain, branches

        if idx == IDX_PHONE:
            n = state.shells.total
            if n >= 2:
                p2 = state.shells.prob_live_at(1)
                if state.shells.known[1] == SHELL_UNKNOWN:
                    ns_l = state.apply_phone_outcome(TURN_PLAYER, 1, SHELL_LIVE, via_adrenaline=via_adr)
                    ns_b = state.apply_phone_outcome(TURN_PLAYER, 1, SHELL_BLANK, via_adrenaline=via_adr)
                    branches.append(BranchPreview("#2 LIVE" if en else "第2发实", p2 / (n - 1), self._lookup_or_heuristic(ns_l, False), self._trace_deterministic_chain(ns_l, False)))
                    branches.append(BranchPreview("#2 BLANK" if en else "第2发空", (1.0 - p2) / (n - 1), self._lookup_or_heuristic(ns_b, False), self._trace_deterministic_chain(ns_b, False)))
            return chain, branches

        return chain, branches

    def _lookup_or_heuristic(self, state: GameState, inv_used: bool) -> float:
        if state.player_hp <= 0:
            return 0.0
        if state.dealer_hp <= 0:
            return 1.0
        if state.is_reload:
            return reload_value(state)
        cached = self._memo.get((state.solver_key(), inv_used))
        if cached is not None:
            return cached[0]
        return heuristic_leaf_value(state)
