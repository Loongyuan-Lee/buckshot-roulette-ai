"""Comprehensive automated test suite for Buckshot Roulette Engine, Solver, Coach, and Overlay UI."""

from __future__ import annotations

import time
import tkinter as tk
import unittest

from engine.coach import generate_coach_report
from engine.items import (
    EMPTY_INV,
    IDX_BEER,
    IDX_CUFF,
    IDX_GLASS,
    IDX_INVERTER,
    IDX_SAW,
    MAX_INVENTORY,
    inv_add,
    inv_from_dict,
)
from engine.simulator import run_benchmark
from engine.solver import OptimalSolver, _build_reload_table
from engine.state import (
    CUFF_ACTIVE,
    CUFF_BONUS_LOCK,
    CUFF_FREE,
    GameState,
    SHELL_BLANK,
    SHELL_LIVE,
    SHELL_UNKNOWN,
    ShellTracker,
    TURN_DEALER,
    TURN_PLAYER,
    preset_state,
)


class TestShellTrackerMath(unittest.TestCase):
    def test_inverter_on_unknown_exact_bayesian_update(self) -> None:
        # 2 Live, 1 Blank -> invert shell 0 -> prob_live becomes 1/3
        sh = ShellTracker.new_load(2, 1)
        self.assertAlmostEqual(sh.current_prob_live, 2.0 / 3.0)

        inv_sh = sh.invert_current()
        self.assertTrue(inv_sh.current_inverted)
        self.assertAlmostEqual(inv_sh.current_prob_live, 1.0 / 3.0)

        # Observe actual LIVE after firing -> pre-inversion shell 0 MUST have been BLANK!
        # Therefore BOTH remaining shells must be 100% LIVE!
        after = inv_sh.pop_current(SHELL_LIVE)
        self.assertEqual(after.orig_live, 2)
        self.assertEqual(after.orig_blank, 0)
        self.assertEqual(after.known, (SHELL_LIVE, SHELL_LIVE))
        self.assertAlmostEqual(after.current_prob_live, 1.0)
        self.assertFalse(after.current_inverted)

    def test_inverter_plus_magnifying_glass_deduces_other_shell(self) -> None:
        # 1 Live, 1 Blank -> invert -> Magnifying Glass sees LIVE
        # => original shell 0 was BLANK => shell 1 MUST be LIVE => both are now LIVE!
        sh = ShellTracker.new_load(1, 1).invert_current().reveal_current(SHELL_LIVE)
        self.assertEqual(sh.orig_live, 2)
        self.assertEqual(sh.orig_blank, 0)
        self.assertEqual(sh.known, (SHELL_LIVE, SHELL_LIVE))
        self.assertFalse(sh.current_inverted)

    def test_double_inverter_cancels_out(self) -> None:
        sh = ShellTracker.new_load(2, 3)
        sh2 = sh.invert_current().invert_current()
        self.assertEqual(sh, sh2)

    def test_burner_phone_bayesian_conditioning(self) -> None:
        # 3 Live, 2 Blank (naive 60%). Phone reveals 3rd shell (idx=2) is LIVE.
        # Remaining 4 unknown slots contain 2 Live, 2 Blank -> current prob = 50.0%!
        sh = ShellTracker.new_load(3, 2).reveal_future(2, SHELL_LIVE)
        self.assertAlmostEqual(sh.current_prob_live, 0.5)
        self.assertAlmostEqual(sh.prob_live_at(2), 1.0)

        # If Phone also reveals 4th and 5th shells are LIVE -> shells 0 and 1 deduced BLANK!
        sh2 = sh.reveal_future(3, SHELL_LIVE).reveal_future(4, SHELL_LIVE)
        self.assertEqual(sh2.known, (SHELL_BLANK, SHELL_BLANK, SHELL_LIVE, SHELL_LIVE, SHELL_LIVE))
        self.assertAlmostEqual(sh2.current_prob_live, 0.0)


class TestGameRules(unittest.TestCase):
    def test_handcuffs_three_state_and_blank_self_shot(self) -> None:
        st = GameState(
            player_hp=4,
            dealer_hp=4,
            max_hp=4,
            shells=ShellTracker.new_load(2, 2),
            player_inv=inv_from_dict({"handcuffs": 2}),
        )
        # Apply handcuffs -> dealer_cuff = CUFF_ACTIVE
        s1 = st.apply_handcuffs(TURN_PLAYER)
        self.assertEqual(s1.dealer_cuff, CUFF_ACTIVE)
        self.assertFalse(s1.can_use_item(TURN_PLAYER, IDX_CUFF))

        # Blank self-shot keeps turn AND does NOT consume cuffs!
        s2 = s1.apply_shot_outcome(TURN_PLAYER, target_self=True, actual_shell=SHELL_BLANK)
        self.assertEqual(s2.turn, TURN_PLAYER)
        self.assertEqual(s2.dealer_cuff, CUFF_ACTIVE)

        # Shooting Dealer triggers cuff skip -> Player keeps turn, enters CUFF_BONUS_LOCK (cannot re-cuff!)
        s3 = s2.apply_shot_outcome(TURN_PLAYER, target_self=False, actual_shell=SHELL_LIVE)
        self.assertEqual(s3.turn, TURN_PLAYER)
        self.assertEqual(s3.dealer_cuff, CUFF_BONUS_LOCK)
        self.assertFalse(s3.can_use_item(TURN_PLAYER, IDX_CUFF))

        # Bonus shot passes turn to Dealer -> cuff resets to CUFF_FREE
        s4 = s3.apply_shot_outcome(TURN_PLAYER, target_self=False, actual_shell=SHELL_BLANK)
        self.assertEqual(s4.turn, TURN_DEALER)
        self.assertEqual(s4.dealer_cuff, CUFF_FREE)

    def test_classic_r3_wires_cut_blocks_healing(self) -> None:
        st = preset_state("classic_r3", live=2, blank=2)
        st = GameState(
            player_hp=3,
            dealer_hp=4,
            max_hp=6,
            shells=ShellTracker.new_load(2, 2),
            player_inv=inv_from_dict({"cigarette": 2}),
            mode="classic_r3",
        )
        self.assertFalse(st.player_wires_cut)
        # Take 1 damage -> drops to 2 HP -> wires cut automatically!
        s1 = st.apply_shot_outcome(TURN_DEALER, target_self=False, actual_shell=SHELL_LIVE)
        self.assertEqual(s1.player_hp, 2)
        self.assertTrue(s1.player_wires_cut)
        # Smoking Cigarette does NOT heal!
        s2 = s1.apply_cigarette(TURN_PLAYER)
        self.assertEqual(s2.player_hp, 2)

    def test_inventory_cap_is_8(self) -> None:
        inv = EMPTY_INV
        for _ in range(12):
            inv = inv_add(inv, IDX_BEER, 1)
        self.assertEqual(sum(inv), MAX_INVENTORY)

    def test_beer_last_shell_reloads_with_player_first(self) -> None:
        st = GameState(
            player_hp=2,
            dealer_hp=2,
            max_hp=4,
            shells=ShellTracker.new_load(1, 0),
            dealer_inv=inv_from_dict({"beer": 1}),
            turn=TURN_DEALER,
        )
        ns = st.apply_beer_outcome(TURN_DEALER, SHELL_LIVE)
        self.assertTrue(ns.is_reload)
        self.assertEqual(ns.turn, TURN_PLAYER)


class TestOptimalSolver(unittest.TestCase):
    def test_reload_table_first_move_advantage(self) -> None:
        tbl = _build_reload_table(4)
        self.assertGreater(tbl[(1, 1)], 0.55)
        self.assertGreater(tbl[(4, 4)], 0.65)
        self.assertGreater(tbl[(3, 2)], tbl[(2, 2)])

    def test_guaranteed_saw_lethal(self) -> None:
        st = GameState(
            player_hp=1,
            dealer_hp=2,
            max_hp=4,
            shells=ShellTracker.new_load(1, 0),
            player_inv=inv_from_dict({"handsaw": 1}),
        )
        res = OptimalSolver().solve(st)
        self.assertIsNotNone(res.best_action)
        self.assertEqual(res.best_action.action, ("use_item", IDX_SAW))
        self.assertAlmostEqual(res.current_win_rate, 1.0, places=5)

    def test_blank_to_inverter_saw_lethal(self) -> None:
        st = GameState(
            player_hp=1,
            dealer_hp=2,
            max_hp=4,
            shells=ShellTracker.new_load(0, 1),
            player_inv=inv_from_dict({"inverter": 1, "handsaw": 1}),
        )
        res = OptimalSolver().solve(st)
        self.assertEqual(res.best_action.action, ("use_item", IDX_INVERTER))
        self.assertAlmostEqual(res.current_win_rate, 1.0, places=5)
        self.assertIn("射恶魔", res.best_action.combo_chain)

    def test_adrenaline_steal_saw_for_lethal(self) -> None:
        st = GameState(
            player_hp=1,
            dealer_hp=2,
            max_hp=4,
            shells=ShellTracker.new_load(1, 0),
            player_inv=inv_from_dict({"adrenaline": 1}),
            dealer_inv=inv_from_dict({"handsaw": 1}),
        )
        res = OptimalSolver().solve(st)
        self.assertEqual(res.best_action.action, ("adrenaline", IDX_SAW))
        self.assertAlmostEqual(res.current_win_rate, 1.0, places=5)

    def test_counterintuitive_1live_2blank_prefers_shoot_dealer(self) -> None:
        # Famous Buckshot Roulette game-theory theorem:
        # On 1 Live, 2 Blanks (itemless, 2v2 HP), shooting Dealer yields 2/3 chance of (2,1)
        # while shooting self yields only 1/3 chance of (2,1) because 1L 1B is symmetric!
        st = GameState(
            player_hp=2,
            dealer_hp=2,
            max_hp=2,
            shells=ShellTracker.new_load(1, 2),
        )
        res = OptimalSolver().solve(st)
        self.assertEqual(res.best_action.action, ("shoot_opponent",))
        report = generate_coach_report(st, res)
        self.assertIn("反直觉", report)

    def test_unknown_shell_prefers_shoot_self_when_2nd_shell_is_known_live_with_saw(self) -> None:
        # 2 Live, 2 Blank; Phone says 2nd shell is LIVE; Player has Saw (D_HP=2).
        # Unknown pool for shell 0 is 1 Live, 2 Blanks (33% Live, 67% Blank).
        # Shooting self keeps turn on 67% Blank -> immediate Saw + Shoot Dealer lethal!
        st = GameState(
            player_hp=2,
            dealer_hp=2,
            max_hp=4,
            shells=ShellTracker.new_load(2, 2).reveal_future(1, SHELL_LIVE),
            player_inv=inv_from_dict({"handsaw": 1}),
        )
        res = OptimalSolver().solve(st)
        self.assertEqual(res.best_action.action, ("shoot_self",))

    def test_known_blank_no_items_prefers_shoot_self(self) -> None:
        st = GameState(
            player_hp=2,
            dealer_hp=2,
            max_hp=4,
            shells=ShellTracker.new_load(1, 1).reveal_current(SHELL_BLANK),
        )
        res = OptimalSolver().solve(st)
        self.assertEqual(res.best_action.action, ("shoot_self",))

    def test_extreme_large_state_respects_time_budget(self) -> None:
        # 8 shells + 8 items vs 8 items -> must stay responsive within time budget!
        st = GameState(
            player_hp=4,
            dealer_hp=4,
            max_hp=4,
            shells=ShellTracker.new_load(4, 4),
            player_inv=inv_from_dict(
                {"magnifying_glass": 1, "beer": 1, "cigarette": 1, "handcuffs": 1, "handsaw": 1, "phone": 1, "inverter": 1, "adrenaline": 1}
            ),
            dealer_inv=inv_from_dict(
                {"magnifying_glass": 1, "beer": 1, "cigarette": 1, "handcuffs": 1, "handsaw": 1, "phone": 1, "inverter": 1, "medicine": 1}
            ),
        )
        t0 = time.perf_counter()
        res = OptimalSolver(time_limit_s=0.35).solve(st)
        dt = time.perf_counter() - t0
        self.assertIsNotNone(res.best_action)
        self.assertLess(dt, 1.5)

    def test_rational_opponent_mode_and_coach(self) -> None:
        st = GameState(
            player_hp=3,
            dealer_hp=3,
            max_hp=4,
            shells=ShellTracker.new_load(2, 2).reveal_future(1, SHELL_LIVE),
            player_inv=inv_from_dict({"magnifying_glass": 1, "beer": 1}),
            dealer_inv=inv_from_dict({"handsaw": 1}),
        )
        res = OptimalSolver(opponent_mode="rational").solve(st)
        self.assertIsNotNone(res.best_action)
        report = generate_coach_report(st, res)
        self.assertIn("未知池", report)
        self.assertTrue(len(report) > 20)


class TestHUDSmokeAndAutopilot(unittest.TestCase):
    def test_hud_v02_bilingual_cash_turn_fixed_height_and_autopilot(self) -> None:
        from engine.i18n import LANG_EN, LANG_ZH, format_exec_event, tr
        from engine.telemetry import DualModeSynchronizer, action_to_bridge_command
        from ui.overlay import BuckshotHUDApp
        from ui.win32_utils import compute_aspect_fit

        # Verify 16:9 zero-stretch aspect fit calculations
        self.assertEqual(compute_aspect_fit(1600, 720), (160, 0, 1280, 720))
        self.assertEqual(compute_aspect_fit(800, 900), (0, 225, 800, 450))
        self.assertEqual(compute_aspect_fit(1920, 1080), (0, 0, 1920, 1080))

        # Verify action_to_bridge_command mapping & bilingual exec formatting
        self.assertEqual(action_to_bridge_command(("shoot_opponent",)), {"cmd": "shoot_opponent"})
        self.assertEqual(action_to_bridge_command(("shoot_self",)), {"cmd": "shoot_self"})
        self.assertEqual(action_to_bridge_command(("use_item", IDX_SAW)), {"cmd": "use_item", "item": "handsaw"})
        self.assertEqual(action_to_bridge_command(("adrenaline", IDX_CUFF)), {"cmd": "adrenaline", "target": "handcuffs"})
        self.assertEqual(format_exec_event("use_item", "magnifying glass", LANG_ZH), "使用道具：放大镜")
        self.assertEqual(format_exec_event("use_item", "magnifying glass", LANG_EN), "Used: Magnifying Glass")
        self.assertEqual(tr("intel_deductive", LANG_ZH), "推理模式")
        self.assertEqual(tr("intel_god", LANG_ZH), "GOD模式")

        root = tk.Tk()
        root.withdraw()
        try:
            app = BuckshotHUDApp(root, view_mode="floating", lang=LANG_ZH)
            sent_cmds = []
            app.bridge.send_command = lambda payload: (sent_cmds.append(payload) or True)

            root.update_idletasks()
            initial_h = int(root.geometry().split("+")[0].split("x")[1])

            sync = DualModeSynchronizer()
            snap_combat = sync.process_packet({
                "status": "in_game",
                "phase": "combat",
                "endless": True,
                "batch_index": 1,
                "current_round": 2,
                "don_rounds_beat": 2,
                "current_cash": 140000,
                "player_hp": 3,
                "dealer_hp": 2,
                "max_hp": 4,
                "sequence": ["live", "blank"],
                "live_count": 1,
                "blank_count": 1,
                "player_items": ["handsaw", "magnifying glass", "beer", "cigarettes", "inverter", "handcuffs", "expired medicine"],
                "dealer_items": ["cigarettes", "handsaw", "beer", "handcuffs", "burner phone", "inverter"],
                "is_player_turn": True,
                "last_exec_code": "use_item",
                "last_exec_arg": "magnifying glass",
            })

            # Switch to GOD Mode -> guaranteed saw lethal + verify cash & round/turn tracking!
            app.set_intel_mode("full")
            app._on_telemetry(snap_combat)
            self.assertEqual(app.current_cash, 140000)
            self.assertIn("第 3 轮 · 第 2/3 回合", app.round_progress_lbl.cget("text"))
            self.assertEqual(app.cash_lbl.cget("text"), "当前金额 $140,000")

            # Verify height stays constant even with 7/8 items on both sides!
            root.update_idletasks()
            after_items_h = int(root.geometry().split("+")[0].split("x")[1])
            self.assertEqual(initial_h, after_items_h)

            # Synchronously solve & verify coach + rank rows in ZH and EN
            res = OptimalSolver(lang=LANG_ZH).solve(app.state)
            app._on_solve_done(app._solve_seq, app.state, res, generate_coach_report(app.state, res, "full", LANG_ZH))
            self.assertEqual(res.best_action.action, ("use_item", IDX_SAW))

            # Switch to EN live and verify UI & coach translate cleanly
            app.toggle_language()
            self.assertEqual(app.lang, LANG_EN)
            self.assertEqual(app.btn_mode_fair.cget("text"), "Deductive")
            self.assertEqual(app.btn_mode_full.cget("text"), "GOD Mode")
            res_en = OptimalSolver(lang=LANG_EN).solve(app.state)
            app._on_solve_done(app._solve_seq, app.state, res_en, generate_coach_report(app.state, res_en, "full", LANG_EN))
            self.assertIn("Saw", res_en.best_action.label_zh)

            # Enable autopilot & verify combat + lifecycle dispatch
            app.toggle_autopilot()
            self.assertTrue(app.autopilot_enabled)
            app._last_cmd_sent_ts = 0.0
            app._run_autopilot_step()
            self.assertEqual(sent_cmds[-1], {"cmd": "use_item", "item": "handsaw"})

            lifecycle_checks = [
                ("grab_item", {"cmd": "grab_item"}),
                ("place_grid", {"cmd": "place_grid"}),
                ("menu_intro", {"cmd": "menu_skip"}),
                ("menu_ready", {"cmd": "menu_start"}),
                ("bathroom_choice", {"cmd": "take_pills"}),
                ("pill_choice", {"cmd": "pill_yes"}),
                ("bathroom_door", {"cmd": "bathroom_door"}),
                ("backroom_door", {"cmd": "backroom_door"}),
                ("waiver_pickup", {"cmd": "waiver_pickup"}),
                ("waiver_sign", {"cmd": "waiver_sign"}),
                ("briefcase_latch_l", {"cmd": "briefcase_latch_l"}),
                ("briefcase_latch_r", {"cmd": "briefcase_latch_r"}),
                ("briefcase_lid", {"cmd": "briefcase_lid"}),
                ("ending_wait", {"cmd": "ending_exit"}),
                ("heaven_door", {"cmd": "heaven_door"}),
                ("heaven_retry", {"cmd": "heaven_retry"}),
            ]
            app.telemetry_status = "menu"
            for phase_name, expected_cmd in lifecycle_checks:
                app.current_phase = phase_name
                app._last_cmd_sent_ts = 0.0
                app._run_autopilot_step()
                self.assertEqual(sent_cmds[-1], expected_cmd)

            # Verify classic mode skips pills
            app.toggle_auto_game_mode()
            self.assertEqual(app.auto_game_mode, "classic")
            app.current_phase = "bathroom_choice"
            app._last_cmd_sent_ts = 0.0
            app._run_autopilot_step()
            self.assertEqual(sent_cmds[-1], {"cmd": "bathroom_door"})

            # Test Unified View <-> Floating HUD switch & compact mode
            app.toggle_view_mode()
            self.assertEqual(app.view_mode, "unified")
            app.toggle_view_mode()
            self.assertEqual(app.view_mode, "floating")
            app.toggle_compact()
            self.assertTrue(app.compact_mode)
            app.toggle_compact()
            self.assertFalse(app.compact_mode)

            root.update_idletasks()
            app.docker.detach()
            app.hotkeys.stop()
            app.bridge.stop()
        finally:
            root.destroy()


class TestLiveTelemetrySync(unittest.TestCase):
    def test_dual_mode_fair_vs_full_and_legal_reveals(self) -> None:
        from engine.telemetry import DualModeSynchronizer

        sync = DualModeSynchronizer()
        base_pkt = {
            "status": "in_game",
            "endless": True,
            "batch_index": 0,
            "current_round": 0,
            "player_hp": 4,
            "dealer_hp": 4,
            "max_hp": 4,
            "items_per_load": 4,
            "player_wires_cut": False,
            "dealer_wires_cut": False,
            "saw_active": False,
            "dealer_cuff": 0,
            "player_cuff": 0,
            "is_player_turn": True,
            "player_items": ["magnifying glass", "burner phone", "inverter", "handsaw"],
            "dealer_items": ["beer", "cigarettes"],
            "sequence": ["blank", "live", "live"],
            "live_count": 2,
            "blank_count": 1,
            "dealer_knows_shell": False,
            "dealer_known_shell": "",
            "player_turn_items": [],
            "player_anim": "",
            "phone_slot": -1,
        }

        # 1. Fresh load: Fair hides order, Full exposes exact order
        s1 = sync.process_packet(base_pkt)
        self.assertEqual(s1.status, "in_game")
        self.assertEqual(s1.fair_state.shells.known, (SHELL_UNKNOWN, SHELL_UNKNOWN, SHELL_UNKNOWN))
        self.assertAlmostEqual(s1.fair_state.shells.current_prob_live, 2.0 / 3.0)
        self.assertEqual(s1.full_state.shells.known, (SHELL_BLANK, SHELL_LIVE, SHELL_LIVE))
        self.assertEqual(s1.fair_state.player_inv[IDX_GLASS], 1)
        self.assertEqual(s1.fair_state.player_inv[IDX_INVERTER], 1)
        self.assertEqual(s1.fair_state.dealer_inv[IDX_BEER], 1)

        # 2. Burner Phone reveals 3rd shell (idx=2 -> LIVE) => Fair updates shell 2, Bayesian prob drops 66.7% -> 50%!
        pkt2 = dict(base_pkt, player_items=["magnifying glass", "inverter", "handsaw"], player_turn_items=["burner phone"], phone_slot=2)
        s2 = sync.process_packet(pkt2)
        self.assertEqual(s2.fair_state.shells.known, (SHELL_UNKNOWN, SHELL_UNKNOWN, SHELL_LIVE))
        self.assertAlmostEqual(s2.fair_state.shells.current_prob_live, 0.5)

        # 3. Magnifying Glass reveals shell 0 (BLANK) => Fair deduces shell 1 MUST be LIVE!
        pkt3 = dict(pkt2, player_items=["inverter", "handsaw"], player_turn_items=["burner phone", "magnifying glass"], player_anim="player use magnifier", phone_slot=-1)
        s3 = sync.process_packet(pkt3)
        self.assertEqual(s3.fair_state.shells.known, (SHELL_BLANK, SHELL_LIVE, SHELL_LIVE))

        # 4. Inverter flips shell 0 BLANK -> LIVE
        pkt4 = dict(pkt3, player_items=["handsaw"], sequence=["live", "live", "live"], live_count=3, blank_count=0, player_anim="player use inverter")
        s4 = sync.process_packet(pkt4)
        self.assertEqual(s4.fair_state.shells.known, (SHELL_LIVE, SHELL_LIVE, SHELL_LIVE))

        # 5. Multiplayer packet immediately pauses & resets
        s5 = sync.process_packet({"status": "multiplayer_paused"})
        self.assertEqual(s5.status, "multiplayer_paused")
        self.assertIsNone(s5.fair_state)
        self.assertIsNone(s5.full_state)

    def test_blind_inverter_then_shot_deduction(self) -> None:
        from engine.telemetry import DualModeSynchronizer

        sync = DualModeSynchronizer()
        p1 = {
            "status": "in_game",
            "endless": True,
            "player_hp": 4,
            "dealer_hp": 4,
            "max_hp": 4,
            "sequence": ["blank", "live", "live"],
            "live_count": 2,
            "blank_count": 1,
            "player_items": ["inverter"],
            "dealer_items": [],
        }
        sync.process_packet(p1)

        # Blind Inverter flips blank -> live
        p2 = dict(p1, sequence=["live", "live", "live"], live_count=3, blank_count=0, player_items=[])
        s2 = sync.process_packet(p2)
        self.assertTrue(s2.fair_state.shells.current_inverted)
        self.assertAlmostEqual(s2.fair_state.shells.current_prob_live, 1.0 / 3.0)

        # Shot fires actual LIVE -> original shell 0 was BLANK -> both remaining deduced LIVE!
        p3 = dict(p2, sequence=["live", "live"], live_count=2, blank_count=0, dealer_hp=3)
        s3 = sync.process_packet(p3)
        self.assertEqual(s3.fair_state.shells.known, (SHELL_LIVE, SHELL_LIVE))

    def test_auto_locate_buckshot_exe(self) -> None:
        from engine.telemetry import find_buckshot_exe, get_bridge_script_path
        import os

        self.assertTrue(os.path.isfile(get_bridge_script_path()))
        if os.environ.get("CI") == "true":
            self.skipTest("Steam game installation is not present on CI runner")
        exe = find_buckshot_exe()
        self.assertIsNotNone(exe)
        self.assertTrue(os.path.isfile(exe))

    def test_frozen_bridge_extraction_and_icon(self) -> None:
        import os
        import shutil
        import sys
        import tempfile
        from unittest import mock

        from engine.telemetry import get_app_icon_path, get_bridge_script_path

        self.assertIsNotNone(get_app_icon_path())
        with tempfile.TemporaryDirectory() as tmp:
            bundle_dir = os.path.join(tmp, "meipass")
            local_app = os.path.join(tmp, "localapp")
            fake_exe = os.path.join(tmp, "portable", "BuckshotRouletteAI.exe")
            os.makedirs(os.path.join(bundle_dir, "bridge"), exist_ok=True)
            os.makedirs(os.path.join(bundle_dir, "docs", "assets"), exist_ok=True)
            os.makedirs(os.path.dirname(fake_exe), exist_ok=True)
            shutil.copy2(get_bridge_script_path(), os.path.join(bundle_dir, "bridge", "telemetry_tree.gd"))
            shutil.copy2(get_app_icon_path(), os.path.join(bundle_dir, "docs", "assets", "app.ico"))

            with (
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "_MEIPASS", bundle_dir, create=True),
                mock.patch.object(sys, "executable", fake_exe),
                mock.patch.dict(os.environ, {"LOCALAPPDATA": local_app}, clear=False),
            ):
                extracted = get_bridge_script_path()
                self.assertTrue(os.path.isfile(extracted))
                self.assertTrue(os.path.abspath(extracted).startswith(os.path.abspath(local_app)))
                ico = get_app_icon_path()
                self.assertIsNotNone(ico)
                self.assertTrue(os.path.abspath(ico).startswith(os.path.abspath(bundle_dir)))


class TestBenchmarkDominance(unittest.TestCase):
    def test_optimal_beats_baseline_in_simulation(self) -> None:
        bm = run_benchmark(games=30, mode="double", max_hp=4, items_per_load=3, seed=101)
        self.assertGreater(bm.optimal_rate, bm.baseline_rate)
        self.assertGreaterEqual(bm.optimal_rate, 0.75)


if __name__ == "__main__":
    unittest.main(verbosity=2)
