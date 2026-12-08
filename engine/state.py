"""Exact game state and combinatorial Bayesian shell tracker for Buckshot Roulette.

Key mathematical invariant for `ShellTracker`:
- `orig_live` and `orig_blank` count the ORIGINAL (pre-inversion) shells remaining
  in the shotgun magazine.
- `known` is a tuple of length `N = orig_live + orig_blank`, where `known[i]` stores
  the ORIGINAL (pre-inversion) identity of shell `i`:
    -1 = unknown, 0 = BLANK, 1 = LIVE.
- `current_inverted` (bool) tracks whether the chambered shell (index 0) has been
  flipped an odd number of times by an Inverter while its original identity is unknown.
- Whenever `known[0]` IS known (!= -1), `current_inverted` is immediately folded
  into `known[0]` and `orig_live`/`orig_blank` during canonicalization, keeping
  `current_inverted == False` whenever shell 0 is known!

This representation preserves 100% exact Bayesian correlation when an Inverter is used
on an unknown shell and later observed via firing, Beer, or Magnifying Glass.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Tuple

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
    ITEMS,
    inv_add,
)

SHELL_UNKNOWN = -1
SHELL_BLANK = 0
SHELL_LIVE = 1

TURN_PLAYER = 0
TURN_DEALER = 1

# Handcuff 3-state machine matching Buckshot Roulette's anti-stunlock rule:
# 0 = free (can be cuffed)
# 2 = cuffed (opponent's next turn will be skipped; blank self-shot does not consume)
# 1 = bonus turn after cuff triggered (opponent just skipped; cannot re-cuff yet!)
CUFF_FREE = 0
CUFF_BONUS_LOCK = 1
CUFF_ACTIVE = 2


@dataclass(frozen=True)
class ShellTracker:
    """Immutable, canonicalized combinatorial tracker for remaining shells."""

    orig_live: int
    orig_blank: int
    known: Tuple[int, ...]
    current_inverted: bool = False

    @staticmethod
    def new_load(live: int, blank: int) -> "ShellTracker":
        live = max(0, int(live))
        blank = max(0, int(blank))
        n = live + blank
        tracker = ShellTracker(
            orig_live=live,
            orig_blank=blank,
            known=(SHELL_UNKNOWN,) * n,
            current_inverted=False,
        )
        return tracker.canonicalize()

    @property
    def total(self) -> int:
        return self.orig_live + self.orig_blank

    @property
    def is_empty(self) -> bool:
        return self.orig_live + self.orig_blank == 0

    def canonicalize(self) -> "ShellTracker":
        """Apply exact logical deduction and fold `current_inverted` if shell 0 is known."""
        orig_live = self.orig_live
        orig_blank = self.orig_blank
        known = list(self.known)
        inverted = self.current_inverted
        n = orig_live + orig_blank

        if n == 0:
            return ShellTracker(0, 0, (), False)

        # Ensure length consistency
        if len(known) != n:
            if len(known) < n:
                known.extend([SHELL_UNKNOWN] * (n - len(known)))
            else:
                known = known[:n]

        # Logical deduction on original (pre-inversion) pool
        known_live = sum(1 for x in known if x == SHELL_LIVE)
        known_blank = sum(1 for x in known if x == SHELL_BLANK)
        unk_live = orig_live - known_live
        unk_blank = orig_blank - known_blank

        if unk_live <= 0:
            for i in range(n):
                if known[i] == SHELL_UNKNOWN:
                    known[i] = SHELL_BLANK
        elif unk_blank <= 0:
            for i in range(n):
                if known[i] == SHELL_UNKNOWN:
                    known[i] = SHELL_LIVE

        # Fold `current_inverted` directly if shell 0's original identity is now known!
        if inverted and known[0] != SHELL_UNKNOWN:
            if known[0] == SHELL_LIVE:
                known[0] = SHELL_BLANK
                orig_live -= 1
                orig_blank += 1
            else:
                known[0] = SHELL_LIVE
                orig_blank -= 1
                orig_live += 1
            inverted = False

        return ShellTracker(orig_live, orig_blank, tuple(known), inverted)

    def unknown_counts(self) -> Tuple[int, int]:
        """Return (unknown_orig_live, unknown_orig_blank)."""
        known_live = sum(1 for x in self.known if x == SHELL_LIVE)
        known_blank = sum(1 for x in self.known if x == SHELL_BLANK)
        return (
            max(0, self.orig_live - known_live),
            max(0, self.orig_blank - known_blank),
        )

    def prob_live_at(self, idx: int) -> float:
        """Exact conditional probability that shell at index `idx` (0=current) is ACTUALLY Live."""
        n = self.total
        if idx < 0 or idx >= n:
            return 0.0
        val = self.known[idx]
        if val == SHELL_LIVE:
            p_orig = 1.0
        elif val == SHELL_BLANK:
            p_orig = 0.0
        else:
            ul, ub = self.unknown_counts()
            u = ul + ub
            p_orig = (ul / u) if u > 0 else 0.0

        if idx == 0 and self.current_inverted:
            return 1.0 - p_orig
        return p_orig

    @property
    def current_prob_live(self) -> float:
        return self.prob_live_at(0)

    @property
    def current_known_actual(self) -> int:
        """Return SHELL_LIVE, SHELL_BLANK, or SHELL_UNKNOWN for current chambered shell."""
        if self.is_empty:
            return SHELL_UNKNOWN
        val = self.known[0]
        if val == SHELL_UNKNOWN:
            return SHELL_UNKNOWN
        if self.current_inverted:
            return SHELL_BLANK if val == SHELL_LIVE else SHELL_LIVE
        return val

    def invert_current(self) -> "ShellTracker":
        """Apply Inverter to shell 0."""
        if self.is_empty:
            return self
        return ShellTracker(
            self.orig_live,
            self.orig_blank,
            self.known,
            not self.current_inverted,
        ).canonicalize()

    def reveal_current(self, actual_shell: int) -> "ShellTracker":
        """Record actual identity (SHELL_LIVE or SHELL_BLANK) of shell 0 (e.g. Magnifying Glass)."""
        if self.is_empty or actual_shell not in (SHELL_BLANK, SHELL_LIVE):
            return self
        orig_shell = (1 - actual_shell) if self.current_inverted else actual_shell
        # Consistency check: if already known differently, adjust counts safely for manual UI corrections
        known = list(self.known)
        orig_live = self.orig_live
        orig_blank = self.orig_blank
        prev = known[0]
        if prev != SHELL_UNKNOWN and prev != orig_shell:
            if orig_shell == SHELL_LIVE:
                orig_live += 1
                orig_blank = max(0, orig_blank - 1)
            else:
                orig_blank += 1
                orig_live = max(0, orig_live - 1)
        elif prev == SHELL_UNKNOWN:
            ul, ub = self.unknown_counts()
            if orig_shell == SHELL_LIVE and ul <= 0:
                orig_live += 1
                orig_blank = max(0, orig_blank - 1)
            elif orig_shell == SHELL_BLANK and ub <= 0:
                orig_blank += 1
                orig_live = max(0, orig_live - 1)
        known[0] = orig_shell
        return ShellTracker(orig_live, orig_blank, tuple(known), self.current_inverted).canonicalize()

    def reveal_future(self, idx: int, shell: int) -> "ShellTracker":
        """Record Burner Phone info at 0-based index `idx` (idx >= 1, so 2nd shell = idx 1)."""
        n = self.total
        if idx < 0 or idx >= n or shell not in (SHELL_BLANK, SHELL_LIVE):
            return self
        if idx == 0:
            return self.reveal_current(shell)
        known = list(self.known)
        orig_live = self.orig_live
        orig_blank = self.orig_blank
        prev = known[idx]
        if prev != SHELL_UNKNOWN and prev != shell:
            if shell == SHELL_LIVE:
                orig_live += 1
                orig_blank = max(0, orig_blank - 1)
            else:
                orig_blank += 1
                orig_live = max(0, orig_live - 1)
        elif prev == SHELL_UNKNOWN:
            ul, ub = self.unknown_counts()
            if shell == SHELL_LIVE and ul <= 0:
                orig_live += 1
                orig_blank = max(0, orig_blank - 1)
            elif shell == SHELL_BLANK and ub <= 0:
                orig_blank += 1
                orig_live = max(0, orig_live - 1)
        known[idx] = shell
        return ShellTracker(orig_live, orig_blank, tuple(known), self.current_inverted).canonicalize()

    def pop_current(self, actual_shell: int) -> "ShellTracker":
        """Consume shell 0 (fired or Beer-ejected) after observing `actual_shell` (LIVE or BLANK)."""
        if self.is_empty:
            return self
        # First reconcile observation to ensure consistent counts even if user made a prior mistake
        reconciled = self.reveal_current(actual_shell)
        # After canonicalize(), reconciled.current_inverted is guaranteed False and known[0] == actual_shell
        new_live = reconciled.orig_live - (1 if actual_shell == SHELL_LIVE else 0)
        new_blank = reconciled.orig_blank - (1 if actual_shell == SHELL_BLANK else 0)
        new_known = reconciled.known[1:]
        return ShellTracker(max(0, new_live), max(0, new_blank), new_known, False).canonicalize()

    def dealer_public_prob_live(self, dealer_knows_current: int = SHELL_UNKNOWN) -> float:
        """Probability that shell 0 is Live from the Dealer's perspective (ignoring player's private peeks)."""
        if self.is_empty:
            return 0.0
        if dealer_knows_current == SHELL_LIVE:
            return 1.0
        if dealer_knows_current == SHELL_BLANK:
            return 0.0
        # Public information: remaining orig_live / orig_blank, plus visible current_inverted
        n = self.total
        p_orig = self.orig_live / n
        return (1.0 - p_orig) if self.current_inverted else p_orig


@dataclass(frozen=True)
class GameState:
    """Complete immutable state of a Buckshot Roulette round."""

    player_hp: int
    dealer_hp: int
    max_hp: int
    shells: ShellTracker
    player_inv: Tuple[int, ...] = EMPTY_INV
    dealer_inv: Tuple[int, ...] = EMPTY_INV
    turn: int = TURN_PLAYER
    saw_active: bool = False
    # Cuff state of the NON-active opponent, tracked independently for clarity:
    dealer_cuff: int = CUFF_FREE   # 0=free, 2=cuffed by player, 1=bonus-turn lock
    player_cuff: int = CUFF_FREE   # 0=free, 2=cuffed by dealer, 1=bonus-turn lock
    # Sudden death wire-cut (Classic Round 3 when HP <= 2: cannot heal anymore)
    mode: str = "double"           # "classic_r1", "classic_r2", "classic_r3", "double"
    player_wires_cut: bool = False
    dealer_wires_cut: bool = False
    # Tracks whether Dealer explicitly peeked shell 0 (Magnifying Glass)
    dealer_knows_current: int = SHELL_UNKNOWN
    # Expected number of new items dealt per reload (helps evaluate 8-slot overflow!)
    items_per_load: int = 4

    @property
    def is_terminal(self) -> bool:
        return self.player_hp <= 0 or self.dealer_hp <= 0

    @property
    def is_reload(self) -> bool:
        return (not self.is_terminal) and self.shells.is_empty

    @property
    def shot_damage(self) -> int:
        return 2 if self.saw_active else 1

    def with_wire_check(self) -> "GameState":
        """Auto-cut defibrillator wires in Classic Round 3 once HP drops to <= 2."""
        if self.mode != "classic_r3":
            return self
        pw = self.player_wires_cut or (self.player_hp <= 2)
        dw = self.dealer_wires_cut or (self.dealer_hp <= 2)
        if pw == self.player_wires_cut and dw == self.dealer_wires_cut:
            return self
        return replace(self, player_wires_cut=pw, dealer_wires_cut=dw)

    def solver_key(self) -> tuple:
        """Compact hashable key for Expectimax memoization."""
        return (
            self.player_hp,
            self.dealer_hp,
            self.max_hp,
            self.shells.orig_live,
            self.shells.orig_blank,
            self.shells.known,
            self.shells.current_inverted,
            self.player_inv,
            self.dealer_inv,
            self.turn,
            self.saw_active,
            self.dealer_cuff,
            self.player_cuff,
            self.player_wires_cut,
            self.dealer_wires_cut,
            self.dealer_knows_current,
        )

    # ---------- Legal checks ----------

    def can_heal(self, actor: int) -> bool:
        if actor == TURN_PLAYER:
            return (not self.player_wires_cut) and (self.player_hp < self.max_hp)
        return (not self.dealer_wires_cut) and (self.dealer_hp < self.max_hp)

    def can_use_item(self, actor: int, item_idx: int, via_adrenaline: bool = False) -> bool:
        if self.is_terminal or self.is_reload:
            return False
        inv = self.dealer_inv if via_adrenaline else (self.player_inv if actor == TURN_PLAYER else self.dealer_inv)
        if via_adrenaline:
            # Stealing from opponent's inventory
            opp_inv = self.dealer_inv if actor == TURN_PLAYER else self.player_inv
            if item_idx == IDX_ADRENALINE or opp_inv[item_idx] <= 0:
                return False
        else:
            if inv[item_idx] <= 0:
                return False

        if item_idx == IDX_SAW:
            return not self.saw_active
        if item_idx == IDX_CUFF:
            opp_cuff = self.dealer_cuff if actor == TURN_PLAYER else self.player_cuff
            return opp_cuff == CUFF_FREE
        if item_idx == IDX_ADRENALINE:
            if via_adrenaline:
                return False
            opp_inv = self.dealer_inv if actor == TURN_PLAYER else self.player_inv
            return any(
                i != IDX_ADRENALINE and opp_inv[i] > 0 and self.can_use_item(actor, i, via_adrenaline=True)
                for i in range(len(ITEMS))
            )
        if item_idx == IDX_GLASS:
            return not self.shells.is_empty
        if item_idx == IDX_BEER:
            return not self.shells.is_empty
        if item_idx == IDX_INVERTER:
            return not self.shells.is_empty
        if item_idx == IDX_PHONE:
            return not self.shells.is_empty
        if item_idx == IDX_CIG:
            return True  # Physically usable in-game even at full HP (just wastes it); solver prunes
        if item_idx == IDX_MEDICINE:
            return True
        return False

    # ---------- Deterministic & outcome-conditioned transitions ----------

    def consume_item(self, actor: int, item_idx: int, via_adrenaline: bool = False) -> "GameState":
        if via_adrenaline:
            if actor == TURN_PLAYER:
                return replace(
                    self,
                    player_inv=inv_add(self.player_inv, IDX_ADRENALINE, -1),
                    dealer_inv=inv_add(self.dealer_inv, item_idx, -1),
                )
            return replace(
                self,
                dealer_inv=inv_add(self.dealer_inv, IDX_ADRENALINE, -1),
                player_inv=inv_add(self.player_inv, item_idx, -1),
            )
        if actor == TURN_PLAYER:
            return replace(self, player_inv=inv_add(self.player_inv, item_idx, -1))
        return replace(self, dealer_inv=inv_add(self.dealer_inv, item_idx, -1))

    def apply_cigarette(self, actor: int, via_adrenaline: bool = False) -> "GameState":
        s = self.consume_item(actor, IDX_CIG, via_adrenaline)
        if actor == TURN_PLAYER:
            if not s.player_wires_cut:
                s = replace(s, player_hp=min(s.max_hp, s.player_hp + 1))
        else:
            if not s.dealer_wires_cut:
                s = replace(s, dealer_hp=min(s.max_hp, s.dealer_hp + 1))
        return s

    def apply_medicine_outcome(self, actor: int, healed: bool, via_adrenaline: bool = False) -> "GameState":
        """Apply Expired Medicine outcome: healed=True (+2 HP capped, unless wires cut), False (-1 HP)."""
        s = self.consume_item(actor, IDX_MEDICINE, via_adrenaline)
        if healed:
            if actor == TURN_PLAYER:
                if not s.player_wires_cut:
                    s = replace(s, player_hp=min(s.max_hp, s.player_hp + 2))
            else:
                if not s.dealer_wires_cut:
                    s = replace(s, dealer_hp=min(s.max_hp, s.dealer_hp + 2))
        else:
            if actor == TURN_PLAYER:
                s = replace(s, player_hp=max(0, s.player_hp - 1))
            else:
                s = replace(s, dealer_hp=max(0, s.dealer_hp - 1))
        return s.with_wire_check()

    def apply_handsaw(self, actor: int, via_adrenaline: bool = False) -> "GameState":
        s = self.consume_item(actor, IDX_SAW, via_adrenaline)
        return replace(s, saw_active=True)

    def apply_handcuffs(self, actor: int, via_adrenaline: bool = False) -> "GameState":
        s = self.consume_item(actor, IDX_CUFF, via_adrenaline)
        if actor == TURN_PLAYER:
            return replace(s, dealer_cuff=CUFF_ACTIVE)
        return replace(s, player_cuff=CUFF_ACTIVE)

    def apply_inverter(self, actor: int, via_adrenaline: bool = False) -> "GameState":
        s = self.consume_item(actor, IDX_INVERTER, via_adrenaline)
        new_dk = s.dealer_knows_current
        if new_dk in (SHELL_BLANK, SHELL_LIVE):
            new_dk = 1 - new_dk
        return replace(s, shells=s.shells.invert_current(), dealer_knows_current=new_dk)

    def apply_magnifying_glass_outcome(
        self,
        actor: int,
        observed_shell: int,
        via_adrenaline: bool = False,
        reveal_to_player: bool = True,
    ) -> "GameState":
        """Apply Magnifying Glass. If Dealer uses it, player does NOT see the result unless inferred."""
        s = self.consume_item(actor, IDX_GLASS, via_adrenaline)
        new_shells = s.shells.reveal_current(observed_shell) if reveal_to_player else s.shells
        new_dk = observed_shell if actor == TURN_DEALER else s.dealer_knows_current
        return replace(s, shells=new_shells, dealer_knows_current=new_dk)

    def apply_phone_outcome(
        self,
        actor: int,
        idx: Optional[int],
        observed_shell: Optional[int],
        via_adrenaline: bool = False,
    ) -> "GameState":
        """Apply Burner Phone. `idx` is 0-based (idx=1 means 2nd shell). None if <=1 shell left."""
        s = self.consume_item(actor, IDX_PHONE, via_adrenaline)
        if idx is None or observed_shell is None:
            return s
        return replace(s, shells=s.shells.reveal_future(idx, observed_shell))

    def apply_beer_outcome(self, actor: int, ejected_shell: int, via_adrenaline: bool = False) -> "GameState":
        """Eject shell 0 via Beer without changing turn. Resets dealer_knows_current; keeps saw until shot?
        Note: In Buckshot Roulette, sawed barrel resets after firing; beer ejects the chambered shell.
        Wait: if magazine empties on Beer, turn resets to player on reload.
        """
        s = self.consume_item(actor, IDX_BEER, via_adrenaline)
        new_shells = s.shells.pop_current(ejected_shell)
        new_saw = False if new_shells.is_empty else s.saw_active
        new_dealer_cuff = CUFF_FREE if new_shells.is_empty else s.dealer_cuff
        new_player_cuff = CUFF_FREE if new_shells.is_empty else s.player_cuff
        new_turn = TURN_PLAYER if new_shells.is_empty else s.turn
        return replace(
            s,
            shells=new_shells,
            saw_active=new_saw,
            dealer_cuff=new_dealer_cuff,
            player_cuff=new_player_cuff,
            turn=new_turn,
            dealer_knows_current=SHELL_UNKNOWN,
        )

    def apply_shot_outcome(self, actor: int, target_self: bool, actual_shell: int) -> "GameState":
        """Resolve a shot fired by `actor` at self or opponent, observing `actual_shell` (LIVE/BLANK)."""
        dmg = self.shot_damage if actual_shell == SHELL_LIVE else 0
        p_hp = self.player_hp
        d_hp = self.dealer_hp

        if actor == TURN_PLAYER:
            if target_self:
                p_hp = max(0, p_hp - dmg)
            else:
                d_hp = max(0, d_hp - dmg)
        else:
            if target_self:
                d_hp = max(0, d_hp - dmg)
            else:
                p_hp = max(0, p_hp - dmg)

        new_shells = self.shells.pop_current(actual_shell)
        new_dealer_cuff = self.dealer_cuff
        new_player_cuff = self.player_cuff

        # Determine next turn
        if p_hp <= 0 or d_hp <= 0:
            next_turn = self.turn
        elif new_shells.is_empty:
            # Magazine empty -> reload! Player ALWAYS goes first on new load; cuffs & saw clear.
            next_turn = TURN_PLAYER
            new_dealer_cuff = CUFF_FREE
            new_player_cuff = CUFF_FREE
        elif target_self and actual_shell == SHELL_BLANK:
            # Shooting self with a blank keeps turn AND does NOT consume opponent's handcuffs!
            next_turn = actor
        else:
            # Normally turn passes to opponent; check opponent's handcuff state!
            if actor == TURN_PLAYER:
                if new_dealer_cuff == CUFF_ACTIVE:
                    # Dealer skips turn! Player gets bonus turn; cuffs transition to BONUS_LOCK.
                    next_turn = TURN_PLAYER
                    new_dealer_cuff = CUFF_BONUS_LOCK
                else:
                    # Turn passes to Dealer; Dealer's cuff lock resets to FREE.
                    next_turn = TURN_DEALER
                    new_dealer_cuff = CUFF_FREE
            else:
                if new_player_cuff == CUFF_ACTIVE:
                    next_turn = TURN_DEALER
                    new_player_cuff = CUFF_BONUS_LOCK
                else:
                    next_turn = TURN_PLAYER
                    new_player_cuff = CUFF_FREE

        return replace(
            self,
            player_hp=p_hp,
            dealer_hp=d_hp,
            shells=new_shells,
            turn=next_turn,
            saw_active=False,
            dealer_cuff=new_dealer_cuff,
            player_cuff=new_player_cuff,
            dealer_knows_current=SHELL_UNKNOWN,
        ).with_wire_check()


def preset_state(mode: str, live: int = 2, blank: int = 2) -> GameState:
    """Create a fresh starting state for a classic round or Double or Nothing."""
    if mode == "classic_r1":
        return GameState(
            player_hp=2, dealer_hp=2, max_hp=2,
            shells=ShellTracker.new_load(live, blank),
            mode="classic_r1", items_per_load=0,
        )
    if mode == "classic_r2":
        return GameState(
            player_hp=4, dealer_hp=4, max_hp=4,
            shells=ShellTracker.new_load(live, blank),
            mode="classic_r2", items_per_load=2,
        )
    if mode == "classic_r3":
        return GameState(
            player_hp=6, dealer_hp=6, max_hp=6,
            shells=ShellTracker.new_load(live, blank),
            mode="classic_r3", items_per_load=4,
        )
    # Default: Double or Nothing (无尽加倍)
    return GameState(
        player_hp=4, dealer_hp=4, max_hp=4,
        shells=ShellTracker.new_load(live, blank),
        mode="double", items_per_load=4,
    )
