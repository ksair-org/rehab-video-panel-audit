"""확증 가설(7-2 540–555 · 8-5 700): H1 · H2 · Holm(m=2 고정).

H1  κ(원 라벨, 패널 다수결) — H0: κ ≥ 0.40 · p = max(p_영상, p_군집) · p_* = (1 + #{κ*_b ≥ 0.40})/(B + 1)
H2  가림 아닌 이유의 판정 불가 비율 차(원 «부정확» − 원 «정확») — H0: 차 ≤ 0
    하한 = min(Newcombe 혼성, 세션 군집 강건 SE + t(K−1)) · p = 두 p 가운데 큰 쪽(구간을 뒤집어 낸 Newcombe p · t(K−1) p)
Holm  두 p 를 작은 순으로 0.0125 · 0.025 와 견준다 · 관문에 걸린 가설은 p = 1.
"""
import numpy as np

from . import agreement as ag
from . import bootstrap as bs
from . import intervals as iv
from .codes import L_UNJ, MISSING, NEG, POS
from .consensus import h2_unit_outcome, label_to_binary, leave_one_out, majority, prob_label, two_stage
from .seeds import stream


def _onehot(cells):
    c = np.asarray(cells)
    T = np.zeros((len(c), 4))
    T[np.arange(len(c)), c] = 1.0
    return T


def kappa_boot(orig, panel_bin, cl, seed, tag, B, cluster_form):
    """κ 와 영상 · 군집 재표본 κ*(H1 · C1 · S5 가 같이 쓴다)."""
    cells = ag.cell_index(orig, panel_bin)
    ok = cells >= 0
    T = _onehot(cells[ok])
    point = float(ag.kappa_from_counts(T.sum(0)))
    dv = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "boot", tag, "video"), B))
    out = {"point": point, "n": int(ok.sum()), "table": T.sum(0).tolist(), "draws_video": dv}
    if cl is not None:
        clk = np.asarray(cl)[ok]
        K = len(np.unique(clk.astype(str)))
        out["draws_cluster"] = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "boot", tag, "cluster"), B, cl=clk))
        out["K"] = K
    out["form"] = cluster_form
    return out


def h1_test(kb, gate, levels, cluster_form):
    """p 와 Holm 수준마다의 높은 상한(7-2 542)."""
    pv = bs.p_upper_below(kb["draws_video"], gate)
    pc = bs.p_upper_below(kb["draws_cluster"], gate, kb["point"], cluster_form, kb.get("K")) if "draws_cluster" in kb else pv
    ub = {}
    for a in levels:
        uv = bs.one_sided_upper(kb["point"], kb["draws_video"], a, "percentile")
        uc = bs.one_sided_upper(kb["point"], kb["draws_cluster"], a, cluster_form, kb.get("K")) if "draws_cluster" in kb else uv
        ub[f"{a:.4f}"] = {"video": uv, "cluster": uc, "high": max(uv, uc)}
    return {"p_video": pv, "p_cluster": pc, "p": max(pv, pc), "upper": ub}


def near_boundary(p, levels, window):
    return any(abs(p - a) < window for a in levels)


def h1_main(panel, orig_vec, cfg, seed, B, raters=None, labels=None, tag="H1"):
    """H1 한 판(주 분석이면 labels=None — 다수결을 낸다)."""
    votes, mask = panel.votes("E0a", raters=raters)
    if labels is None:
        labels = majority(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    pb = label_to_binary(labels)
    o = np.asarray(orig_vec)[mask]
    cl = panel.session_coarse[mask]
    kb = kappa_boot(o, pb, cl, seed, tag, B, cfg.get("cluster_form"))
    test = h1_test(kb, cfg.gate, cfg.holm_levels(), cfg.get("cluster_form"))
    rerun = False
    if near_boundary(test["p"], cfg.holm_levels(), float(cfg.k["boundary_window"])):
        kb = kappa_boot(o, pb, cl, seed, tag + "|B50000", int(cfg.k["B_boundary"]), cfg.get("cluster_form"))
        test = h1_test(kb, cfg.gate, cfg.holm_levels(), cfg.get("cluster_form"))
        rerun = True
    rep = ag.kappa_report(np.array(kb["table"]))
    return {"kappa": kb["point"], "n": kb["n"], "K": kb.get("K"), "test": test, "near_boundary_rerun": rerun,
            "B": int(cfg.k["B_boundary"]) if rerun else B, "report": rep,
            "video_ci95": bs.summarize(kb["point"], kb["draws_video"], "percentile"),
            "cluster_ci95": bs.summarize(kb["point"], kb["draws_cluster"], cfg.get("cluster_form"), K=kb.get("K")) if "draws_cluster" in kb else None,
            "_draws": kb}


def threshold_free_auc(q, o, use, cl, seed, B2, cluster_form, tag="H1|auc"):
    """문턱 무관 AUC(점수 = 패널 확률 라벨 · 기준 = 원 라벨)와 영상 · 군집 재표본 구간.
    상한 = 두 구간 상한 가운데 높은 쪽(7-2 550 «AUC 상한»). sim/rules.py 의 H1 «낮음» 값 모의도 이 함수를 부른다.
    재표본 첨자는 한 번에 뽑고(같은 흐름 · 고리로 하나씩 뽑은 값과 같다) 무게 행렬로 AUC 를 낸다(ag.auc_weighted)."""
    idx = np.flatnonzero(use)
    qs, os_ = q[idx], o[idx]
    a0 = ag.auc_pair_rule(qs, os_)
    n = len(idx)
    rv = stream(seed, "boot", tag, "video")
    rc = stream(seed, "boot", tag, "cluster")
    D = rv.integers(0, n, size=(B2, n))
    Wv = np.zeros((B2, n))
    np.add.at(Wv, (np.repeat(np.arange(B2), n), D.ravel()), 1.0)
    av = ag.auc_weighted(qs, os_, Wv)
    labels_cl, inv = np.unique(np.asarray(cl)[idx].astype(str), return_inverse=True)
    K = len(labels_cl)
    P = rc.integers(0, K, size=(B2, K))
    Ck = np.zeros((B2, K))
    np.add.at(Ck, (np.repeat(np.arange(B2), K), P.ravel()), 1.0)
    ac = ag.auc_weighted(qs, os_, Ck[:, inv])
    sa = bs.summarize(a0, av)
    sca = bs.summarize(a0, ac, cluster_form, K=K)
    return {"auc": a0, "n": int(n), "upper": max(sa["hi"], sca["hi"]), "lower": min(sa["lo"], sca["lo"])}


def h1_bundle(panel, orig_vec, cfg, seed, B2, raters=None, res_main=None, loo_panel=None):
    """H1 보고 묶음(7-2 547) — 2차 횟수(2,000)로. loo_panel: 홀수 규칙으로 뺀 사람을 더한 패널(odd_rule.loo_panel · 다수결 안정도만)."""
    votes, mask = panel.votes("E0a", raters=raters)
    rs = raters or panel.raters
    lab = majority(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    pb = label_to_binary(lab)
    o = np.asarray(orig_vec)[mask]
    cl = panel.session_coarse[mask]
    ex = panel.exercise[mask]
    out = {}
    # 두 주변 비율과 그 차(짝지은 비율 차 = (n10 − n01)/n)의 구간(모호 M-18: 영상 · 군집 백분위의 넓은 쪽)
    cells = ag.cell_index(o, pb)
    ok = cells >= 0
    T = _onehot(cells[ok])
    def mdiff(S):
        S = np.asarray(S)
        return (S[..., 1] - S[..., 2]) / S.sum(-1)
    d0 = float(mdiff(T.sum(0)))
    dv = mdiff(bs.boot_linear(T, stream(seed, "boot", "H1|margdiff", "video"), B2))
    dc = mdiff(bs.boot_linear(T, stream(seed, "boot", "H1|margdiff", "cluster"), B2, cl=cl[ok]))
    sv = bs.summarize(d0, dv)
    sc = bs.summarize(d0, dc, cfg.get("cluster_form"), K=len(np.unique(cl[ok].astype(str))))
    lo, hi = min(sv["lo"], sc["lo"]), max(sv["hi"], sc["hi"])
    out["marginal_difference"] = {"orig_minus_panel": d0, "lo": lo, "hi": hi, "excludes_0": bool(lo > 0 or hi < 0)}
    # 문턱 무관 AUC — 패널 확률 라벨을 점수로 · 원 라벨을 기준으로
    q, mu = prob_label(votes)
    st1 = two_stage(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))[0]
    use = np.isfinite(q) & (st1 != L_UNJ) & ((o == POS) | (o == NEG))
    out["threshold_free_auc"] = threshold_free_auc(q, o, use, cl, seed, B2, cfg.get("cluster_form"))
    # 운동별 κ
    out["by_exercise"] = {}
    for e in ("arm", "knee"):
        k = ex == e
        out["by_exercise"][e] = {"kappa": ag.cohen_kappa(o[k], pb[k]), "n": int(((ag.cell_index(o[k], pb[k])) >= 0).sum())}
    ka, kk = out["by_exercise"]["arm"]["kappa"], out["by_exercise"]["knee"]["kappa"]
    out["exercise_directions_differ"] = bool(np.isfinite(ka) and np.isfinite(kk) and ((ka < cfg.gate) != (kk < cfg.gate)))
    # 3범주 κ(정확 · 부정확 · 판정 불가)
    p3 = np.where(lab == L_UNJ, 2, pb)
    ok3 = (p3 != MISSING) & ((o == POS) | (o == NEG))
    out["kappa_3cat"] = _kappa_multi(o[ok3], p3[ok3], [0, 1, 2])
    # 다수결 안정도 — 한 명씩 뺄 때 다수결이 바뀌는 영상 비율
    # F1b 홀수 규칙 고침(11-22 · F1a ¶3.1 «enters leave-one-out»): 홀수 규칙으로 뺀 사람이 있으면(loo_panel) 주 패널 + 뺀 사람에서
    # 한 명씩 뺀다(뺀 사람을 뺀 판 = lab). 없으면(None) 고치기 전 길 그대로 — 주 패널 안에서.
    if loo_panel is not None and raters is None:
        from .odd_rule import basis, loo_votes
        v3, r3 = loo_votes(loo_panel, panel, "E0a")
    else:
        v3, r3 = votes, rs
    loo = leave_one_out(v3, r3, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    changed = np.zeros(len(lab), bool)
    for r, l2 in loo.items():
        changed |= (l2 != lab)
    out["majority_stability"] = {"share_changed_any_leave_one_out": float(changed.mean())}
    if loo_panel is not None and raters is None:
        out["majority_stability"]["raters"] = basis(loo_panel)
    # 평가자별 양성 비율의 흩어짐
    rp = []
    for j in range(votes.shape[1]):
        col = votes[:, j]
        n = ((col == POS) | (col == NEG)).sum()
        if n:
            rp.append((col == POS).sum() / n)
    rp = np.array(rp)
    out["rater_positive_spread"] = {"sd": float(np.std(rp, ddof=1)) if len(rp) > 1 else float("nan"),
                                    "range": float(rp.max() - rp.min()) if len(rp) else float("nan"),
                                    "iqr": float(np.subtract(*np.percentile(rp, [75, 25]))) if len(rp) else float("nan"),
                                    "n_raters": int(len(rp))}
    # 두 방향 구간(영상 × 평가자) — 다수결을 다시 뽑은 평가자로 다시 낸다
    U, R = bs.two_way_indices(stream(seed, "boot", "H1|twoway"), votes.shape[0], votes.shape[1], B2)
    tw = np.empty(B2)
    for b in range(B2):
        vv = votes[U[b]][:, R[b]]
        lb = label_to_binary(majority(vv, cfg.get("m_rule"), int(cfg.k["label_min_judges"])))
        tw[b] = ag.cohen_kappa(o[U[b]], lb)
    out["two_way"] = bs.summarize(ag.cohen_kappa(o, pb), tw)
    return out


def _kappa_multi(a, b, cats):
    a = np.asarray(a)
    b = np.asarray(b)
    n = len(a)
    if n == 0:
        return float("nan")
    po = float(np.mean(a == b))
    pe = sum(float(np.mean(a == c)) * float(np.mean(b == c)) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def h1_sentences(state_e0a, h1, bundle, rejected, cfg, rule_values=None):
    """D15–D18(A 담당 부록 가) → 문장 번호.

    H1w(548 «모든 H1 문장에 «with this panel»») 는 D15 에만 번호로 붙는다(한 장 표) — H1f · H1g · H1h 는 문장 안에
    이미 «with this panel» 이 있다. 548 이 실제로 지켜졌는지는 sentences.check_h1w() 가 출력 글자에서 잰다.
    """
    if state_e0a == "low_confirmed":
        return ["W3", "N0"]
    if state_e0a == "indeterminate":
        return ["H1h"]
    if rejected:
        s = ["H1e"]
        # F1b: rule_values(f1b.h1_rule_values — 부록 B «for the number of raters fixed at U1»)가 있으면 그 값 · 없으면 설정값(옛 꼴)
        rv = rule_values or {}
        spread_v = rv.get("spread", cfg.get("h1_spread_value"))
        auc_v = rv.get("auc_low", cfg.get("h1_auc_low_value"))
        spread = bundle["rater_positive_spread"][cfg.get("spread_measure")]
        wide = spread_v is not None and np.isfinite(spread) and spread > float(spread_v)
        if bundle["marginal_difference"]["excludes_0"]:
            s.append("H1d" if wide else "H1a")
        else:
            if wide:
                s.append("H1d")
            if auc_v is not None and bundle["threshold_free_auc"]["upper"] < float(auc_v):
                s.append("H1b")
        s += ["H1c", "H1w"]
        if spread_v is None or auc_v is None:
            s.append("[[F1b:H1 갈래 기준값 — 결정 전]]")
        return s
    return ["H1f"] if h1["kappa"] < cfg.gate else ["H1g"]


def h2_main(panel, orig_vec, cfg, seed, gj_state, reason_set="non_occlusion", count_unc_j=False, raters=None, y=None, tag="H2"):
    """H2 한 판. gj_state 가 pass 가 아니면 p = 1(«기각하지 않음» · 7-1 504)."""
    vv, mask = panel.votes("G-J", raters=raters)
    rs = panel.gj_reason[mask]
    if raters is not None:
        rs = rs[:, [panel.raters.index(r) for r in raters]]
    if y is None:
        y = h2_unit_outcome(vv, rs, cfg.get("m_rule"), reason_set, count_unc_j)
    g = np.asarray(orig_vec)[mask]
    ok = (g == POS) | (g == NEG)
    y, g, cl = y[ok], g[ok], panel.session_coarse[mask][ok]
    x1, n1 = float(y[g == 1].sum()), float((g == 1).sum())
    x2, n2 = float(y[g == 0].sum()), float((g == 0).sum())
    d = x1 / n1 - x2 / n2
    pN = iv.newcombe_p(x1, n1, x2, n2)
    dc, se, K = iv.crse_diff(y, g, cl, cfg.get("crse_form"))
    pC = iv.se_t_p_greater0(dc, se, K)
    levels = cfg.holm_levels()
    lower = {}
    for a in levels:
        ln = iv.newcombe_diff(x1, n1, x2, n2, iv.z_of(a))[0]
        lc = iv.se_t_lower(dc, se, K, a)
        lower[f"{a:.4f}"] = {"newcombe": ln, "cluster": lc, "low": min(ln, lc)}
    n95 = iv.newcombe_diff(x1, n1, x2, n2, iv.z_of(0.025))
    c95 = (dc - iv.t_ppf(0.975, K - 1) * se, dc + iv.t_ppf(0.975, K - 1) * se)
    se_bin = float(np.sqrt((x1 / n1) * (1 - x1 / n1) / n1 + (x2 / n2) * (1 - x2 / n2) / n2))
    zsum = iv.z_of(0.025) + iv.z_of(1 - float(cfg.k["mdd_power"]))
    if cfg.get("mdd_form") == "t_sum_se":
        mdd = (iv.t_ppf(0.975, K - 1) + iv.t_ppf(float(cfg.k["mdd_power"]), K - 1)) * max(se, se_bin)
    else:
        mdd = zsum * max(se, se_bin)
    gated = gj_state != "pass"
    return {"reason_set": reason_set, "count_unc_j": count_unc_j, "x1": x1, "n1": n1, "x2": x2, "n2": n2, "p1": x1 / n1, "p2": x2 / n2,
            "diff": d, "p_newcombe": pN, "p_cluster": pC, "p": 1.0 if gated else max(pN, pC), "p_ungated": max(pN, pC),
            "gated_by_GJ": gated, "cluster_se": se, "K": K, "lower": lower, "ci95": {"newcombe": n95, "cluster": c95,
            "wide": (min(n95[0], c95[0]), max(n95[1], c95[1]))}, "mdd": mdd, "_y": y, "_g": g, "_cl": cl}


def h2_sensitivity(panel, orig_vec, cfg, seed, gj_state, raters=None):
    """H2 덧붙임(7-2 555): MH 층화(운동 × 세션 대리) · 이유별 판 · m/2 를 양쪽으로."""
    out = {}
    base = h2_main(panel, orig_vec, cfg, seed, gj_state, raters=raters)
    vv, mask = panel.votes("G-J", raters=raters)
    g = np.asarray(orig_vec)[mask]
    ok = (g == POS) | (g == NEG)
    strata = np.char.add(np.char.add(panel.exercise[mask].astype(str), "|"), panel.session_coarse[mask].astype(str))[ok]
    rd, se, used = iv.mh_risk_difference(base["_y"], base["_g"], strata)
    out["mantel_haenszel"] = {"rd": rd, "se": se, "strata_used": used, "ci95": (rd - 1.959963984540054 * se, rd + 1.959963984540054 * se)}
    for rset in ("any", "occlusion", "exercise_movement"):
        r = h2_main(panel, orig_vec, cfg, seed, gj_state, reason_set=rset, raters=raters)
        out[f"reasons_{rset}"] = _strip(r)
    for both in (True,):
        r = h2_main(panel, orig_vec, cfg, seed, gj_state, count_unc_j=both, raters=raters)
        out["unc_j_counted_unjudgeable"] = _strip(r)
    return out


def _strip(d):
    return {k: v for k, v in d.items() if not k.startswith("_")}


def holm(pvals, levels):
    """Holm(m=2 고정 · 8-5 700). pvals: {이름: p} — 관문에 걸린 가설은 이미 p = 1 로 넣는다."""
    order = sorted(pvals.items(), key=lambda kv: (kv[1], kv[0]))
    res = {}
    stop = False
    for i, (h, p) in enumerate(order):
        a = levels[i]
        rej = (not stop) and p <= a
        res[h] = {"p": p, "rank": i + 1, "level": a, "rejected": bool(rej)}
        if not rej:
            stop = True
    return res
