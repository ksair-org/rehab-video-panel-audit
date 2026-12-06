"""F1b 홀수 규칙 고침(2026-11-22 · 완료 6 대비) — 홀수 규칙으로 뺀 평가자를 «한 명씩 빼기»(③)와 민감도에 넣는다.

등록 글(이 고침이 맞추는 줄):
  F1a ¶3.1(F1a_본문_en.md 33행): "If six complete, one is removed by the F1a seed for an odd majority and enters leave-one-out
          and sensitivity analyses." · ko 33행 «뺀 사람은 한 명씩 빼기 · 민감도에 든다».
  재설계서 v0.4 269행: «뺀 사람의 판정은 «한 명씩 빼기» 칸과 민감도에 들어가고, 6명 전부의 확률 라벨 판은 민감도로 둔다.»
  재설계서 v0.4 121행(H1 줄): «6명이 끝내면 F1 시드로 1명 빼 홀수 다수결(뺀 사람은 민감도)».
  재설계서 v0.4 685행(8-4 ③): 붙는 곳 H1 · H2 · C1 · S1 · S3 · 결론은 과반의 판 · 뒤집힌 판 수 k/m.
  재설계서 v0.4 684행(8-4 ②): 확률 라벨 = 양성 표 / 판정한 사람 m_u(H2 는 가림 아닌 이유의 판정 불가 표 / 완료 평가자 m).
  쪽지 2 22행: 홀수 규칙은 끝낸 사람이 짝수면(6 · 8 …) 언제나 쓰인다 — 이 고침도 «뺀 사람이 있을 때»로 건다(6 에 묶지 않는다).
고치기 전(A/code · 11-18 판): ③ 은 주 패널(홀수 규칙 뒤)로만 셌고 뺀 사람은 m 에 없었다 · 민감도 판 even_all_complete 는
  E0a α · H1 κ · H2 차를 다수결(짝수 · 동률 = 불확실)로만 냈고 확률 라벨 판이 없었다(11-22 실구성 예행 R2 · U3/결과.json 813–822).

이 고침이 하는 것 — U1 구성의 dropped_for_odd 가 있을 때만. 없으면(완료 홀수 · 제외 뒤 홀수 · 뺀 사람이 제외됨) 아무것도 바꾸지 않는다:
 (가) ③ 의 평가자 = 주 패널 + 뺀 사람. 판마다 그 가운데 한 명을 뺀 다수결(완료 6 이면 판 6개 · 판마다 5명 = 홀수).
      뺀 사람을 뺀 판은 주 분석과 같은 표다. H1 · H2 · C1 · S1 · S3 의 ③ 모두. H1 ③ 의 «판정 불가를 두 배 넘게 쓴 평가자»도
      같은 평가자 집합으로 센다(그 표시는 ③ 의 어느 판을 따로 짚을지를 말하므로). H1 보고 묶음의 다수결 안정도
      (hypotheses.h1_bundle «share_changed_any_leave_one_out» · 한 명씩 빼기 기술값)도 같은 집합에서 — 메인 결정 11-22 18시대.
 (나) 민감도 판 even_all_complete(주 패널 + 뺀 사람)에 «확률 라벨 판»을 더한다 — H1 ② κ · H2 ② 차(주 분석 ② 와 같은 식 ·
      같은 0.5 규칙 · 같은 방법 칸). 찍힌 민감도 판의 범위(E0a α · H1 · H2 — D_분석코드 stages.py 310–327)를 넘지 않는다.
바꾸지 않는 것: 주 분석 패널과 ① · ② ④ ⑤ ⑥ ⑧ ⑨ · C1 의 정의(M₋ⱼ 는 주 패널 안 — secondary.c1) · H1 보고 묶음의 다른 값 ·
 공저 판 · U1 · U2 결과 · 문장 번호(쓰는 문장은 원고 몫 — 끝_보고 · 부록C_문장_초안.md).
"""
import numpy as np

from .codes import L_UNC, L_UNJ, MAIN, MISSING, NEG, POS
from .consensus import prob_label, two_stage
from .io_tool import InputError

BASIS = "main_plus_dropped_for_odd"
NOTE = ("F1b odd-rule fix (2026-11-22): the rater removed by the F1a seed for an odd majority enters leave-one-out "
        "(F1a ¶3.1 · redesign v0.4 269)")


def loo_raters(comp):
    """U1 구성 → ③ 평가자(주 패널 + 홀수 규칙으로 뺀 사람). 뺀 사람이 없으면 None(고치기 전 길 그대로 — 주 패널)."""
    d = comp.get("dropped_for_odd")
    if d is None:
        return None
    return sorted(list(comp["main"]) + [d])


def loo_panel(ctx, comp, p):
    """③ 패널(주 패널 + 뺀 사람) 또는 None. 단위 차례가 주 패널 p 와 같아야 한다 — 다르면 멈춘다(rc 2)."""
    rs = loo_raters(comp)
    if rs is None:
        return None
    pl = ctx.panel(MAIN, rs)
    if pl is None or not np.array_equal(pl.units, p.units):
        raise InputError("③ 평가자(주 패널 + 홀수 규칙으로 뺀 사람)의 단위 차례가 주 패널과 다르다 — 열쇠 표의 본 판정 행을 확인한다")
    return pl


def loo_votes(pl, p, item, threshold="primary"):
    """그 결과의 행(주 패널 p 의 votes 행 차례)과 같은 행으로 ③ 패널의 표와 평가자. pl 이 None 이면 (None, None)."""
    if pl is None:
        return None, None
    v, m = pl.votes(item, threshold)
    _, m0 = p.votes(item, threshold)
    if not np.array_equal(m, m0):
        raise InputError(f"③ 패널의 {item} 행이 주 패널과 다르다")
    return v, list(pl.raters)


def basis(pl):
    """결과 파일에 남기는 ③ 의 평가자 근거(뺀 사람이 있을 때만 쓴다 — 없으면 결과에 칸을 더하지 않는다)."""
    return {"basis": BASIS, "raters_n": len(pl.raters), "note": NOTE}


def h1_prob_kappa(panel, orig_vec, cfg, rng):
    """H1 ② 와 같은 식(uncertainty.h1_columns 117–124행): 판정 가능 단위만 · 분모 m_u · 0.5 규칙 · kappa_prob."""
    from .uncertainty import kappa_prob
    votes, mask = panel.votes("E0a")
    o = np.asarray(orig_vec)[mask]
    lab = two_stage(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))[0]
    q, _ = prob_label(votes)
    use = lab != L_UNJ
    if cfg.get("prob_label_uncertain") == "half":
        q = np.where((lab == L_UNC), 0.5, q)
    return kappa_prob(o[use], q[use], cfg.get("prob_label_method"), rng)


def h2_prob_diff(panel, orig_vec, cfg):
    """H2 ② 와 같은 식(uncertainty.h2_columns 179–187행): 영상마다 «가림 아닌 이유의 판정 불가» 표 비율(분모 m) · 원 라벨 두 군의 차."""
    vv, mask = panel.votes("G-J")
    reasons = panel.gj_reason[mask]
    g = np.asarray(orig_vec)[mask]
    ok = (g == POS) | (g == NEG)
    present = vv != MISSING
    m_all = present.sum(1) if cfg.get("m_rule") == "present" else np.full(vv.shape[0], vv.shape[1])
    hit = ((vv == POS) & np.vectorize(lambda x: x is not None and x != "occlusion", otypes=[bool])(reasons)).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        q = np.where(m_all > 0, hit / m_all, np.nan)
    qq, gg = q[ok], g[ok]
    return float(np.nanmean(qq[gg == 1]) - np.nanmean(qq[gg == 0]))


def prob_label_version(panel, orig_vec, cfg, seed, name, e0a_state):
    """민감도 판(완료 전원)의 확률 라벨 판 — 재설계서 269 «6명 전부의 확률 라벨 판은 민감도로». H1 은 E0a «낮음 확인»이면 내지 않는다
    (찍힌 민감도 판의 H1 κ 와 같은 조건 · stages.sensitivity_panels)."""
    from .columns import prob_with_half
    from .seeds import stream
    out = {"label": "probability-label version over all completers (sensitivity · F1a ¶3.1 · redesign v0.4 269)",
           "method": cfg.get("prob_label_method"), "uncertain": cfg.get("prob_label_uncertain")}
    if e0a_state != "low_confirmed":
        k2 = h1_prob_kappa(panel, orig_vec, cfg, stream(seed, "col2", "H1", "sens", name))
        _, nh = prob_with_half(panel.votes("E0a")[0], cfg)
        out["H1_kappa_prob"] = k2
        out["H1_below_gate"] = bool(k2 < cfg.gate) if np.isfinite(k2) else None
        out["H1_n_half"] = int(sum(nh.values()))
        out["H1_n_half_by_reason"] = nh
    d2 = h2_prob_diff(panel, orig_vec, cfg)
    out["H2_diff_prob"] = d2
    out["H2_positive"] = bool(d2 > 0) if np.isfinite(d2) else None
    return out
