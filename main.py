"""Entry point for Buckshot Roulette Optimal Strategy Overlay & Coach."""

from __future__ import annotations

import os
import sys


def _run_selftest() -> int:
    """Verify frozen/source runtime resources, solver, and bilingual coach."""
    from engine.coach import generate_coach_report
    from engine.i18n import LANG_EN, LANG_ZH
    from engine.items import EMPTY_INV, IDX_SAW, inv_add
    from engine.solver import OptimalSolver
    from engine.state import GameState, ShellTracker
    from engine.telemetry import get_app_icon_path, get_bridge_script_path

    bridge = get_bridge_script_path()
    if not os.path.isfile(bridge):
        raise RuntimeError(f"Missing bridge script: {bridge}")
    ico = get_app_icon_path()
    if not ico or not os.path.isfile(ico):
        raise RuntimeError(f"Missing app icon: {ico}")

    st = GameState(
        player_hp=2,
        dealer_hp=2,
        max_hp=4,
        shells=ShellTracker.new_load(1, 0),
        player_inv=inv_add(EMPTY_INV, IDX_SAW),
    )
    res = OptimalSolver().solve(st)
    assert res.best_action is not None and res.best_action.action == ("use_item", IDX_SAW)
    assert res.best_action.win_rate >= 0.999
    assert generate_coach_report(st, res, LANG_ZH)
    assert generate_coach_report(st, res, LANG_EN)
    if sys.stdout is not None:
        print(f"SELFTEST OK | bridge={bridge} | icon={ico}")
    return 0


def main() -> None:
    if "--selftest" in sys.argv[1:]:
        raise SystemExit(_run_selftest())
    from ui.overlay import launch_overlay

    launch_overlay()


if __name__ == "__main__":
    main()
