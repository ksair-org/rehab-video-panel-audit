"""합의 규칙(4-9 345–351) · 6명 완료 때 1명 빼기(4-1 269) · 한 명씩 빼기 · 확률 라벨.

두 단계 일반식
 1. 판정 가능성: 표를 낸 평가자 m 가운데 판정 불가 표 > m/2 → 판정 불가 · = m/2 → «판정 가능성 불확실»
 2. 라벨: 판정한 사람 m_u 가운데 양성 > m_u/2 → 양성 · = m_u/2 이거나 m_u < 3 → «불확실» · 나머지 음성
 «판정 가능성 불확실»인 단위도 2단계로 간다(1단계 결과가 «판정 불가»가 아니므로) — 그 표시는 따로 남긴다(모호 M-26).
 m 의 뜻(표를 낸 사람 / 패널 크기)은 설정 m_rule(모호 M-08).
"""
import numpy as np

from .codes import (L_NEG, L_NONE, L_POS, L_UNC, L_UNC_J, L_UNJ, MISSING, NA_ITEM, NA_VIDEO, NEG, POS)
from .seeds import seeded_order


def two_stage(votes, m_rule="present", min_judges=3):
    """votes(N×R) → (label(N,), unc_j(N,) bool, m(N,), m_u(N,), pos(N,), na(N,))."""
    v = np.asarray(votes)
    present = v != MISSING
    m = present.sum(1) if m_rule == "present" else np.full(v.shape[0], v.shape[1])
    na = ((v == NA_ITEM) | (v == NA_VIDEO)).sum(1)
    mu = ((v == POS) | (v == NEG)).sum(1)
    pos = (v == POS).sum(1)
    lab = np.full(v.shape[0], L_NONE, dtype=int)
    unc_j = np.zeros(v.shape[0], bool)
    has = present.sum(1) > 0
    unj = has & (2 * na > m)
    unc_j = has & (2 * na == m) & (na > 0)
    st2 = has & ~unj
    lab[unj] = L_UNJ
    small = st2 & (mu < min_judges)
    tie = st2 & ~small & (2 * pos == mu)
    lab[small | tie] = L_UNC
    rest = st2 & ~small & ~tie
    lab[rest & (2 * pos > mu)] = L_POS
    lab[rest & (2 * pos < mu)] = L_NEG
    return lab, unc_j, m, mu, pos, na


def majority(votes, m_rule="present", min_judges=3):
    return two_stage(votes, m_rule, min_judges)[0]


def is_determinate(lab):
    return (lab == L_POS) | (lab == L_NEG)


def odd_panel(complete_raters, f1_seed):
    """완료 평가자가 짝수(6 · 8 …)면 F1a 시드(부록 A-2.10) 순서의 첫 사람을 빼 홀수로(4-1 269). (남는 사람, 뺀 사람 또는 None)"""
    raters = sorted(complete_raters)
    if len(raters) % 2 == 1 or len(raters) < 2:
        return raters, None
    drop = seeded_order(f1_seed, "drop_one_for_odd_panel", raters)[0]
    return [r for r in raters if r != drop], drop


def leave_one_out(votes, raters, m_rule="present", min_judges=3):
    """평가자 j 를 뺀 다수결 — {j: label(N,)}(8-4 ③ · C1 의 M₋ⱼ). 남은 수가 짝수면 동률은 «불확실»(4-9)."""
    out = {}
    for j, r in enumerate(raters):
        keep = [k for k in range(len(raters)) if k != j]
        out[r] = majority(np.asarray(votes)[:, keep], m_rule, min_judges)
    return out


def prob_label(votes):
    """확률 라벨 q_u = 양성 표 / 판정한 사람 m_u(4-9 346 · 8-4 ②) · m_u = 0 이면 nan."""
    v = np.asarray(votes)
    mu = ((v == POS) | (v == NEG)).sum(1)
    pos = (v == POS).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(mu > 0, pos / mu, np.nan), mu


def label_to_binary(lab):
    """다수결 결과 → 0/1(결정된 것만) · 그 밖은 MISSING."""
    return np.where(lab == L_POS, POS, np.where(lab == L_NEG, NEG, MISSING))


def h2_unit_outcome(gj_votes, gj_reason, m_rule="present", reason_set="non_occlusion", count_unc_j=False):
    """H2 의 영상 단위 변수(2-2 122): 다수결이 «판정 불가»이고 그 판정 불가 표 가운데 reason_set 이유가 과반(절반 초과)인 영상 = 1.
    reason_set: non_occlusion(주 — «가림 때문에» 아닌 이유) · any(전부) · occlusion(«가림 때문에»만) · exercise_movement(«처방 운동이 아님 · 움직임 없음»만).
    count_unc_j: 1단계 = m/2(«판정 가능성 불확실»)를 판정 불가로 셀지(주 = 세지 않음 · 민감도 = 양쪽 · 4-9 345)."""
    v = np.asarray(gj_votes)
    rs = np.asarray(gj_reason, dtype=object)
    present = v != MISSING
    m = present.sum(1) if m_rule == "present" else np.full(v.shape[0], v.shape[1])
    unj_votes = v == POS
    na = unj_votes.sum(1)
    is_unj = (2 * na > m) | (count_unc_j & (2 * na == m) & (na > 0))

    def match(x):
        if x is None:
            return False
        if reason_set == "non_occlusion":
            return x != "occlusion"
        if reason_set == "any":
            return True
        if reason_set == "occlusion":
            return x == "occlusion"
        if reason_set == "exercise_movement":
            return x in ("not_exercise", "no_movement")
        raise ValueError(reason_set)
    vm = np.vectorize(match, otypes=[bool])
    hit = (unj_votes & vm(rs)).sum(1)
    if reason_set == "any":
        return is_unj.astype(int)
    return (is_unj & (2 * hit > na)).astype(int)


def vote_margin(votes):
    """판정한 표의 차 |양성 − 음성|(조정 대상 · 4-9 348)."""
    v = np.asarray(votes)
    pos = (v == POS).sum(1)
    neg = (v == NEG).sum(1)
    return np.abs(pos - neg), pos + neg
