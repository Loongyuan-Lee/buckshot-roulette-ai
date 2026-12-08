"""Fast Buckshot Roulette round simulator & Monte Carlo win-rate benchmark.

Allows measuring true empirical win rates of:
- `OptimalSolver` (our Expectimax AI)
- `SimpleHeuristicPlayer` (average human-like baseline)
against the Steam Dealer AI across realistic multi-reload rounds with hidden shells!
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from typing import Callable, List, Optional, Tuple

from .dealer_ai import Action, dealer_policy
from .items import (
    EMPTY_INV,
    IDX_BEER,
    IDX_CIG,
    IDX_CUFF,
    IDX_GLASS,
    IDX_INVERTER,
    IDX_MEDICINE,
    IDX_PHONE,
    IDX_SAW,
    MAX_INVENTORY,
    NUM_ITEMS,
    inv_add,
)
from .solver import OptimalSolver
from .state import (
    CUFF_FREE,
    GameState,
    SHELL_BLANK,
    SHELL_LIVE,
    SHELL_UNKNOWN,
    ShellTracker,
    TURN_PLAYER,
)


# Realistic shell load distributions matching Buckshot Roulette
LOAD_POOL: Tuple[Tuple[int, int], ...] = (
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

CLASSIC_ITEMS = (IDX_GLASS, IDX_BEER, IDX_CIG, IDX_CUFF, IDX_SAW)
DOUBLE_ITEMS = tuple(range(NUM_ITEMS))


def _deal_items(rng: random.Random, inv: Tuple[int, ...], count: int, pool: Tuple[int, ...]) -> Tuple[int, ...]:
    cur = inv
    for _ in range(count):
        if sum(cur) >= MAX_INVENTORY:
            break
        cur = inv_add(cur, rng.choice(pool), 1)
    return cur


def simple_human_policy(state: GameState) -> Action:
    """Reasonable baseline heuristic player (what an average human does without Expectimax)."""
    inv = state.player_inv
    p_live = state.shells.current_prob_live
    knows = (p_live <= 1e-9) or (p_live >= 1.0 - 1e-9)

    if state.can_heal(TURN_PLAYER) and inv[IDX_CIG] > 0:
        return ("use_item", IDX_CIG)
    if not knows and inv[IDX_GLASS] > 0:
        return ("use_item", IDX_GLASS)
    if p_live <= 1e-9 and inv[IDX_INVERTER] > 0:
        return ("use_item", IDX_INVERTER)
    if p_live >= 1.0 - 1e-9:
        if inv[IDX_CUFF] > 0 and state.dealer_cuff == CUFF_FREE and state.dealer_hp > state.shot_damage:
            return ("use_item", IDX_CUFF)
        if inv[IDX_SAW] > 0 and not state.saw_active and state.dealer_hp > 1:
            return ("use_item", IDX_SAW)
        return ("shoot_opponent",)
    if p_live >= 0.5:
        return ("shoot_opponent",)
    return ("shoot_self",)


def simulate_one_round(
    player_policy: Callable[[GameState], Action],
    mode: str = "double",
    max_hp: int = 4,
    items_per_load: int = 4,
    seed: Optional[int] = None,
) -> bool:
    """Simulate one full round (across reloads until someone reaches 0 HP). Returns True if Player wins."""
    rng = random.Random(seed)
    item_pool = CLASSIC_ITEMS if mode.startswith("classic") else DOUBLE_ITEMS

    state = GameState(
        player_hp=max_hp,
        dealer_hp=max_hp,
        max_hp=max_hp,
        shells=ShellTracker.new_load(0, 0),
        player_inv=EMPTY_INV,
        dealer_inv=EMPTY_INV,
        turn=TURN_PLAYER,
        mode=mode,
        items_per_load=items_per_load,
    )

    true_shells: List[int] = []
    safety_steps = 0

    while not state.is_terminal and safety_steps < 400:
        safety_steps += 1
        if state.is_reload:
            live, blank = rng.choice(LOAD_POOL)
            true_shells = [SHELL_LIVE] * live + [SHELL_BLANK] * blank
            rng.shuffle(true_shells)
            p_inv = _deal_items(rng, state.player_inv, items_per_load, item_pool)
            d_inv = _deal_items(rng, state.dealer_inv, items_per_load, item_pool)
            state = replace(
                state,
                shells=ShellTracker.new_load(live, blank),
                player_inv=p_inv,
                dealer_inv=d_inv,
                turn=TURN_PLAYER,
                saw_active=False,
                dealer_cuff=CUFF_FREE,
                player_cuff=CUFF_FREE,
                dealer_knows_current=SHELL_UNKNOWN,
            )
            continue

        actor = state.turn
        if actor == TURN_PLAYER:
            act = player_policy(state)
        else:
            dist = dealer_policy(state)
            r = rng.random()
            cum = 0.0
            act = dist[-1][1]
            for prob, cand in dist:
                cum += prob
                if r <= cum:
                    act = cand
                    break

        kind = act[0]
        if kind in ("shoot_opponent", "shoot_self"):
            actual = true_shells.pop(0)
            state = state.apply_shot_outcome(actor, target_self=(kind == "shoot_self"), actual_shell=actual)
            continue

        via_adr = (kind == "adrenaline")
        idx = act[1]

        if idx == IDX_CIG:
            state = state.apply_cigarette(actor, via_adrenaline=via_adr)
        elif idx == IDX_MEDICINE:
            healed = rng.random() < 0.5
            state = state.apply_medicine_outcome(actor, healed=healed, via_adrenaline=via_adr)
        elif idx == IDX_SAW:
            state = state.apply_handsaw(actor, via_adrenaline=via_adr)
        elif idx == IDX_CUFF:
            state = state.apply_handcuffs(actor, via_adrenaline=via_adr)
        elif idx == IDX_INVERTER:
            true_shells[0] = 1 - true_shells[0]
            state = state.apply_inverter(actor, via_adrenaline=via_adr)
        elif idx == IDX_BEER:
            ejected = true_shells.pop(0)
            state = state.apply_beer_outcome(actor, ejected_shell=ejected, via_adrenaline=via_adr)
        elif idx == IDX_GLASS:
            actual = true_shells[0]
            state = state.apply_magnifying_glass_outcome(
                actor,
                observed_shell=actual,
                via_adrenaline=via_adr,
                reveal_to_player=(actor == TURN_PLAYER),
            )
        elif idx == IDX_PHONE:
            if len(true_shells) <= 1:
                state = state.apply_phone_outcome(actor, None, None, via_adrenaline=via_adr)
            else:
                slot = rng.randrange(1, len(true_shells))
                if actor == TURN_PLAYER:
                    state = state.apply_phone_outcome(actor, slot, true_shells[slot], via_adrenaline=via_adr)
                else:
                    state = state.apply_phone_outcome(actor, None, None, via_adrenaline=via_adr)

    return state.dealer_hp <= 0


@dataclass
class BenchmarkResult:
    games: int
    optimal_wins: int
    baseline_wins: int
    optimal_rate: float
    baseline_rate: float
    mode: str
    max_hp: int
    items_per_load: int


def run_benchmark(
    games: int = 100,
    mode: str = "double",
    max_hp: int = 4,
    items_per_load: int = 3,
    seed: int = 42,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> BenchmarkResult:
    """Run paired-seed Monte Carlo comparison of OptimalSolver vs baseline player against Steam Dealer AI."""
    solver = OptimalSolver(opponent_mode="steam_dealer", max_nodes=20_000, time_limit_s=0.06, max_depth=16)

    def opt_policy(s: GameState) -> Action:
        res = solver.solve(s)
        return res.best_action.action if res.best_action else ("shoot_opponent",)

    opt_wins = 0
    base_wins = 0
    for i in range(games):
        s_seed = seed + i * 7919
        if simulate_one_round(opt_policy, mode=mode, max_hp=max_hp, items_per_load=items_per_load, seed=s_seed):
            opt_wins += 1
        if simulate_one_round(simple_human_policy, mode=mode, max_hp=max_hp, items_per_load=items_per_load, seed=s_seed):
            base_wins += 1
        if progress_cb and ((i + 1) % 5 == 0 or i + 1 == games):
            progress_cb(i + 1, games)

    return BenchmarkResult(
        games=games,
        optimal_wins=opt_wins,
        baseline_wins=base_wins,
        optimal_rate=opt_wins / max(1, games),
        baseline_rate=base_wins / max(1, games),
        mode=mode,
        max_hp=max_hp,
        items_per_load=items_per_load,
    )
