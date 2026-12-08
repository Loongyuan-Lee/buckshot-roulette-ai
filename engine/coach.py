"""Bilingual (ZH / EN) Probability & Strategy Coach for Buckshot Roulette."""

from __future__ import annotations

from typing import List

from .i18n import LANG_EN, LANG_ZH
from .items import (
    IDX_BEER,
    IDX_CIG,
    IDX_CUFF,
    IDX_GLASS,
    IDX_INVERTER,
    IDX_MEDICINE,
    IDX_PHONE,
    IDX_SAW,
)
from .solver import ActionEval, SolveResult
from .state import (
    CUFF_ACTIVE,
    CUFF_BONUS_LOCK,
    GameState,
    SHELL_BLANK,
    SHELL_LIVE,
    SHELL_UNKNOWN,
    TURN_DEALER,
)


def generate_coach_report(
    state: GameState,
    result: SolveResult,
    intel_mode: str = "fair",
    lang: str = LANG_ZH,
) -> str:
    """Return a concise, mathematically grounded ZH or EN explanation for the current state."""
    en = (lang == LANG_EN)
    lines: List[str] = []

    if state.is_terminal:
        if state.dealer_hp <= 0:
            return "Round won. Waiting for next stage." if en else "本局已获胜，等待进入下一阶段。"
        return "Round lost. Waiting for restart." if en else "本局已阵亡，等待重新开始。"

    if state.is_reload:
        wr = result.current_win_rate * 100.0
        return (
            f"Magazine empty. You act first on reload (expected win rate {wr:.1f}%)."
            if en
            else f"弹仓已打空，下轮我方固定先手（残局理论胜率 {wr:.1f}%）。"
        )

    sh = state.shells
    p_live = sh.current_prob_live
    p_blank = 1.0 - p_live

    if intel_mode == "full" and all(x != SHELL_UNKNOWN for x in sh.known):
        seq_vis = " -> ".join(("L" if en else "实") if x == SHELL_LIVE else ("B" if en else "空") for x in sh.known)
        lines.append(f"[GOD Mode] Sequence: {seq_vis}" if en else f"[GOD模式] 完整弹序：{seq_vis}")

    # 1. Exact Bayesian chamber odds
    if sh.current_known_actual == SHELL_LIVE:
        lines.append("• Chambered shell is 100% LIVE." if en else "• 当前枪膛已 100% 确定为【实弹】。")
    elif sh.current_known_actual == SHELL_BLANK:
        lines.append("• Chambered shell is 100% BLANK." if en else "• 当前枪膛已 100% 确定为【空包弹】。")
    else:
        naive_p = sh.orig_live / sh.total
        ul, ub = sh.unknown_counts()
        future_known = [
            (f"#{i+1}={'L' if sh.known[i] == SHELL_LIVE else 'B'}" if en else f"第{i+1}发={'实' if sh.known[i] == SHELL_LIVE else '空'}")
            for i in range(1, sh.total)
            if sh.known[i] != SHELL_UNKNOWN
        ]
        if future_known:
            if en:
                lines.append(
                    f"• Pool {sh.orig_live}L/{sh.orig_blank}B (raw {naive_p*100:.1f}%), known {', '.join(future_known)} "
                    f"-> {ul}L/{ub}B unknown -> True Live odds {p_live*100:.1f}%."
                )
            else:
                lines.append(
                    f"• 弹仓 {sh.orig_live}实/{sh.orig_blank}空（表面 {naive_p*100:.1f}%），已知 {'、'.join(future_known)} "
                    f"-> 未知池 {ul}实/{ub}空 -> 真实实弹率 {p_live*100:.1f}%。"
                )
        elif sh.current_inverted:
            if en:
                lines.append(f"• Inverter active: unknown pool flipped {(1-p_live)*100:.1f}% -> {p_live*100:.1f}% LIVE.")
            else:
                lines.append(f"• 已启用逆转器：未知池实弹率由 {(1-p_live)*100:.1f}% 翻转为 {p_live*100:.1f}%。")
        else:
            if en:
                lines.append(f"• Unknown pool {ul}L/{ub}B -> Live {p_live*100:.1f}%, Blank {p_blank*100:.1f}%.")
            else:
                lines.append(f"• 当前未知池 {ul}实/{ub}空 -> 实弹率 {p_live*100:.1f}%，空弹率 {p_blank*100:.1f}%。")

    # 2. Turn reasoning
    if state.turn == TURN_DEALER:
        d_pub_p = sh.dealer_public_prob_live(state.dealer_knows_current)
        if en:
            lines.append(f"• Dealer's turn (Dealer sees {d_pub_p*100:.1f}% Live). Your win rate: {result.current_win_rate*100:.1f}%.")
        else:
            lines.append(f"• 恶魔回合（恶魔视角实弹率 {d_pub_p*100:.1f}%），我方预期胜率 {result.current_win_rate*100:.1f}%。")
        for ev in result.ranked_actions[:2]:
            lines.append(f"  - {ev.label_zh} -> {ev.win_rate*100:.1f}%")
        return "\n".join(lines)

    best = result.best_action
    if best is None:
        return "\n".join(lines)

    if best.win_rate >= 0.999:
        lines.append(
            f"• Forced win line locked: '{best.label_zh}' secures 100.0% win rate."
            if en
            else f"• 锁定必胜路线：「{best.label_zh}」可将胜率拉满至 100.0%。"
        )
    elif len(result.ranked_actions) >= 2:
        second = result.ranked_actions[1]
        diff = (best.win_rate - second.win_rate) * 100.0
        if diff >= 0.1:
            lines.append(
                f"• '{best.label_zh}' ({best.win_rate*100:.1f}%) beats '{second.label_zh}' by +{diff:.1f}%."
                if en
                else f"• 「{best.label_zh}」胜率 {best.win_rate*100:.1f}%，领先次优「{second.label_zh}」+{diff:.1f}%。"
            )

    lines.extend(_explain_specific_action(state, best, result.ranked_actions, en))

    if len(best.combo_chain) > 1:
        lines.append(("• Combo: " if en else "• 推荐连招：") + " -> ".join(best.combo_chain))
    elif best.branches:
        for br in best.branches[:2]:
            fu = " -> ".join(br.followup_chain[:3]) if br.followup_chain else ("Continue" if en else "继续")
            lines.append(
                f"• Branch [{br.outcome_label} {br.probability*100:.0f}%]: {fu} ({br.win_rate*100:.1f}%)"
                if en
                else f"• 分支 [{br.outcome_label} {br.probability*100:.0f}%]：{fu}（胜率 {br.win_rate*100:.1f}%）"
            )

    for note in _dealer_threat_notes(state, en):
        lines.append(f"• {note}")

    return "\n".join(lines)


def _explain_specific_action(state: GameState, best: ActionEval, ranked: List[ActionEval], en: bool) -> List[str]:
    notes: List[str] = []
    act = best.action
    kind = act[0]
    p_live = state.shells.current_prob_live
    p_blank = 1.0 - p_live
    shoot_self = next((e for e in ranked if e.action == ("shoot_self",)), None)

    if kind == "shoot_self":
        if p_blank >= 0.999:
            notes.append("• Guaranteed blank: zero-risk self-shot keeps your turn." if en else "• 确定空包弹：射自己零风险保回合（且不消耗恶魔手铐）。")
        else:
            notes.append(
                f"• {p_blank*100:.1f}% blank odds: self-shot preserves tempo and raises next live odds."
                if en
                else f"• 空弹率 {p_blank*100:.1f}%，射自己可高概率保回合并提高下发实弹率。"
            )
    elif kind == "shoot_opponent":
        if p_live >= 0.999:
            dmg = state.shot_damage
            notes.append(
                f"• Confirmed live shell for {dmg} damage" + (" (lethal)." if state.dealer_hp <= dmg else ".")
                if en
                else f"• 确定实弹输出 {dmg} 点伤害" + ("，直接斩杀。" if state.dealer_hp <= dmg else "。")
            )
        elif p_live < 0.5 - 1e-6:
            gap = ((best.win_rate - shoot_self.win_rate) * 100.0) if shoot_self else 0.0
            notes.append(
                f"• Counter-intuitive optimal: despite {p_blank*100:.1f}% blank odds, shooting Dealer beats self-shot by +{gap:.1f}%."
                if en
                else f"• 反直觉最优：虽空弹率 {p_blank*100:.1f}% 更高，但射自己易掉入对称劣势（如 1实1空），直接射恶魔胜率反而高 +{gap:.1f}%。"
            )
    elif kind in ("use_item", "adrenaline"):
        idx = act[1]
        if idx == IDX_GLASS:
            no_info = max((e.win_rate for e in ranked if e.action[0] in ("shoot_opponent", "shoot_self")), default=0.0)
            notes.append(
                f"• Value of info: Magnifying Glass adds +{(best.win_rate - no_info)*100:.1f}% over blind shooting."
                if en
                else f"• 信息价值：先看弹消除盲猜，比直接开枪胜率高 +{(best.win_rate - no_info)*100:.1f}%。"
            )
        elif idx == IDX_INVERTER:
            notes.append(
                f"• Flips live odds from {p_live*100:.1f}% to {(1-p_live)*100:.1f}%."
                if en
                else f"• 极性转换：实弹率由 {p_live*100:.1f}% 翻转为 {(1-p_live)*100:.1f}%。"
            )
        elif idx == IDX_CUFF:
            notes.append("• Tempo lock: skips Dealer's next turn for back-to-back pressure." if en else "• 控场锁回合：跳过恶魔下回合，确保连续行动权。")
        elif idx == IDX_SAW:
            notes.append("• Doubles next live shot to 2 damage." if en else "• 伤害翻倍：下发实弹伤害提至 2 点。")
        elif idx == IDX_BEER:
            if state.shells.total == 1:
                notes.append("• Ejects final shell to force reload with your first-move advantage." if en else "• 跳弹重装：安全退掉末发，直接进入下轮拿回先手权。")
            else:
                notes.append("• Safely ejects shell while keeping your turn." if en else "• 安全排雷：退弹获取确定信息且保留回合。")
        elif idx == IDX_CIG:
            notes.append("• Risk-free +1 HP sustain." if en else "• 稳定续航：无副作用恢复 +1 HP。")
        elif idx == IDX_MEDICINE:
            notes.append("• Positive-EV gamble (50% +2 HP / 50% -1 HP)." if en else "• 正期望博弈：50% +2 HP / 50% -1 HP 期望更优。")
        elif idx == IDX_PHONE:
            notes.append("• Reveals a future shell and updates current Bayesian odds." if en else "• 提前布控：透视后续弹位并优化当前条件概率。")

    return notes


def _dealer_threat_notes(state: GameState, en: bool) -> List[str]:
    notes: List[str] = []
    if state.dealer_cuff == CUFF_ACTIVE:
        notes.append("Dealer is cuffed: you keep turn on next pass." if en else "恶魔当前受铐：下次交权时恶魔将被跳过。")
    elif state.dealer_cuff == CUFF_BONUS_LOCK:
        notes.append("Bonus turn active: cannot re-cuff yet." if en else "手铐奖励回合中：本回合不可再次上手铐。")
    if state.player_wires_cut:
        notes.append("Warning: wires cut — healing items disabled." if en else "警示：除颤器已断线，香烟/过期药无法回血。")
    if state.player_hp <= 2 and state.dealer_inv[IDX_SAW] > 0:
        notes.append("Danger: Dealer holds Handsaw (2-dmg lethal threat)." if en else "高危：恶魔持有手锯，我方处于一枪双倍斩杀线。")
    return notes
