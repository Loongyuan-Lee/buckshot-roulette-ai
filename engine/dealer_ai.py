"""Model of the Steam single-player Dealer AI (`DealerIntelligence`) in Buckshot Roulette.

Returns a probability distribution over actions `List[Tuple[float, Action]]` that the
Dealer takes in a given GameState, strictly using information visible to the Dealer
(public remaining shell counts + Dealer's own Magnifying Glass peeks, NEVER peeking
at the player's private Magnifying Glass / Burner Phone knowledge).
"""

from __future__ import annotations

from typing import List, Tuple

from .items import (
    IDX_ADRENALINE,
    IDX_BEER,
    IDX_CIG,
    IDX_CUFF,
    IDX_GLASS,
    IDX_INVERTER,
    IDX_MEDICINE,
    IDX_SAW,
)
from .state import (
    CUFF_FREE,
    GameState,
    TURN_DEALER,
)

# Action tuple format:
#   ("shoot_opponent",)       -> actor shoots the other player
#   ("shoot_self",)           -> actor shoots themselves
#   ("use_item", item_idx)    -> actor uses item from own inventory
#   ("adrenaline", item_idx)  -> actor steals & immediately uses opponent's item_idx
Action = Tuple


def dealer_policy(state: GameState) -> List[Tuple[float, Action]]:
    """Return weighted actions [(prob, action), ...] reflecting Steam Dealer AI logic."""
    inv = state.dealer_inv
    p_inv = state.player_inv
    p_live = state.shells.dealer_public_prob_live(state.dealer_knows_current)
    n = state.shells.total
    knows_live = p_live >= 1.0 - 1e-9
    knows_blank = p_live <= 1e-9
    knows_exact = knows_live or knows_blank

    # 1. Opportunistic healing (Cigarettes first, then Expired Medicine when HP >= 2)
    if state.can_heal(TURN_DEALER):
        if inv[IDX_CIG] > 0:
            return [(1.0, ("use_item", IDX_CIG))]
        if inv[IDX_ADRENALINE] > 0 and p_inv[IDX_CIG] > 0:
            return [(1.0, ("adrenaline", IDX_CIG))]
        if inv[IDX_MEDICINE] > 0 and state.dealer_hp >= 2:
            return [(1.0, ("use_item", IDX_MEDICINE))]

    # 2. Information gathering when current chamber is unknown to Dealer
    if not knows_exact:
        if inv[IDX_GLASS] > 0:
            return [(1.0, ("use_item", IDX_GLASS))]
        if inv[IDX_ADRENALINE] > 0 and p_inv[IDX_GLASS] > 0:
            return [(1.0, ("adrenaline", IDX_GLASS))]

    # 3. Handcuffs (tempo lock when player isn't cuffed and at least 2 shells remain or lethal chain)
    if state.player_cuff == CUFF_FREE and n >= 2:
        if inv[IDX_CUFF] > 0 and (knows_live or p_live >= 0.5):
            return [(1.0, ("use_item", IDX_CUFF))]
        if inv[IDX_ADRENALINE] > 0 and p_inv[IDX_CUFF] > 0 and (knows_live or p_live >= 0.5):
            return [(1.0, ("adrenaline", IDX_CUFF))]

    # 4. Known BLANK -> convert to Live with Inverter if available, otherwise shoot self
    if knows_blank:
        if inv[IDX_INVERTER] > 0:
            return [(1.0, ("use_item", IDX_INVERTER))]
        if inv[IDX_ADRENALINE] > 0 and p_inv[IDX_INVERTER] > 0:
            return [(1.0, ("adrenaline", IDX_INVERTER))]
        return [(1.0, ("shoot_self",))]

    # 5. Known LIVE -> amplify with Handsaw if helpful, then shoot Player
    if knows_live:
        if not state.saw_active and state.player_hp > 1:
            if inv[IDX_SAW] > 0:
                return [(1.0, ("use_item", IDX_SAW))]
            if inv[IDX_ADRENALINE] > 0 and p_inv[IDX_SAW] > 0:
                return [(1.0, ("adrenaline", IDX_SAW))]
        return [(1.0, ("shoot_opponent",))]

    # 6. Unknown shell without Magnifying Glass: Beer / Saw / Adrenaline heuristics
    if inv[IDX_BEER] > 0 and n > 1 and p_live <= 0.5:
        return [(1.0, ("use_item", IDX_BEER))]

    if inv[IDX_ADRENALINE] > 0:
        if p_inv[IDX_BEER] > 0 and n > 1 and p_live <= 0.5:
            return [(1.0, ("adrenaline", IDX_BEER))]
        if p_inv[IDX_SAW] > 0 and not state.saw_active and state.player_hp > 1 and p_live > 0.5:
            return [(1.0, ("adrenaline", IDX_SAW))]

    if inv[IDX_SAW] > 0 and not state.saw_active and state.player_hp > 1 and p_live > 0.5:
        return [(1.0, ("use_item", IDX_SAW))]

    # 7. Final shooting target when unknown (matches Steam v2.2.0.6 DealerIntelligence.gd CoinFlip):
    # - Classic Story Mode (!endless): ALWAYS flips a 50/50 coin when shell is unknown!
    # - Double or Nothing (endless): targets majority shell, 50/50 if tied.
    if state.mode.startswith("classic"):
        return [(0.5, ("shoot_opponent",)), (0.5, ("shoot_self",))]
    if p_live > 0.5 + 1e-9:
        return [(1.0, ("shoot_opponent",))]
    if p_live < 0.5 - 1e-9:
        return [(1.0, ("shoot_self",))]
    return [(0.5, ("shoot_opponent",)), (0.5, ("shoot_self",))]
