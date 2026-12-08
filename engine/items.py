"""Item definitions and carry-over equity weights for Buckshot Roulette."""

from dataclasses import dataclass
from typing import Dict, Tuple


IDX_GLASS = 0       # 放大镜 (Magnifying Glass)
IDX_BEER = 1        # 啤酒 (Beer)
IDX_CIG = 2         # 香烟 (Cigarettes)
IDX_CUFF = 3        # 手铐 (Handcuffs)
IDX_SAW = 4         # 手锯 (Handsaw)
IDX_PHONE = 5       # 一次性手机 (Burner Phone)
IDX_INVERTER = 6    # 逆转器 (Inverter)
IDX_ADRENALINE = 7  # 肾上腺素 (Adrenaline)
IDX_MEDICINE = 8    # 过期药 (Expired Medicine)

NUM_ITEMS = 9
MAX_INVENTORY = 8
EMPTY_INV: Tuple[int, ...] = (0,) * NUM_ITEMS


@dataclass(frozen=True)
class ItemInfo:
    idx: int
    key: str
    short_zh: str
    name_en: str
    carry_value: float


ITEMS: Tuple[ItemInfo, ...] = (
    ItemInfo(IDX_GLASS, "magnifying_glass", "放大镜", "Magnifying Glass", 0.055),
    ItemInfo(IDX_BEER, "beer", "啤酒", "Beer", 0.032),
    ItemInfo(IDX_CIG, "cigarette", "香烟", "Cigarettes", 0.048),
    ItemInfo(IDX_CUFF, "handcuffs", "手铐", "Handcuffs", 0.072),
    ItemInfo(IDX_SAW, "handsaw", "手锯", "Handsaw", 0.060),
    ItemInfo(IDX_PHONE, "phone", "手机", "Burner Phone", 0.035),
    ItemInfo(IDX_INVERTER, "inverter", "逆转器", "Inverter", 0.058),
    ItemInfo(IDX_ADRENALINE, "adrenaline", "肾上腺素", "Adrenaline", 0.068),
    ItemInfo(IDX_MEDICINE, "medicine", "过期药", "Expired Medicine", 0.022),
)

ITEM_BY_KEY: Dict[str, ItemInfo] = {item.key: item for item in ITEMS}


def inv_add(inv: Tuple[int, ...], idx: int, delta: int = 1) -> Tuple[int, ...]:
    """Return updated inventory tuple respecting [0, MAX_INVENTORY]."""
    total = sum(inv)
    if delta > 0:
        delta = min(delta, MAX_INVENTORY - total)
    else:
        delta = max(delta, -inv[idx])
    if delta == 0:
        return inv
    lst = list(inv)
    lst[idx] += delta
    return tuple(lst)


def inv_from_dict(counts: Dict[str, int]) -> Tuple[int, ...]:
    """Build inventory tuple from item key -> count mapping."""
    inv = EMPTY_INV
    for key, cnt in counts.items():
        if key in ITEM_BY_KEY and cnt > 0:
            inv = inv_add(inv, ITEM_BY_KEY[key].idx, cnt)
    return inv
