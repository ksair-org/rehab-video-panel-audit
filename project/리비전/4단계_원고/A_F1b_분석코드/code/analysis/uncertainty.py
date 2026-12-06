"""라벨 불확실성 칸(8-4 679–695)과 결론 세 상태(7-2 553).

칸: ① 다수결 · ② 확률 라벨 · ③ 한 명씩 빼기 · ④ 같은 크기 무작위 축소 1,000번 · ⑤ 두 문턱 · ⑥ 조정 라벨 · ⑦ Dawid–Skene(탐색) ·
⑧ 전원 일치 부분집합 · ⑨ 판정 불가 채우기.
세 상태(H1 · H2 · S1 · S3 · 이 파일은 H1 · H2 와 S1 의 공통 틀):
 (가) ② ③ ⑤ ⑥ 가운데 하나라도 방향이 뒤집히면 reference-dependent(③ 은 과반의 판 기준 · 뒤집힌 판 수 k/m 함께)
 (나) 아니면 ⑧ 에서 결론이 같으면 held
 (다) ⑧ 에서 결론이 사라졌고 ⑧ 의 값이 ④ 띠(2.5–97.5) 안이면 inconclusive · 밖이면 reference-dependent
 (라) ⑧ 을 계산할 수 없으면 inconclusive
H2 는 ② ③ ⑧ ④ 만(⑤ ⑥ ⑨ 는 H2 의 변수를 바꾸지 않는다 · 553).
F1b · F1a 추가 쪽지 5 §2 32행(2026-11-17): 조정을 하지 않는다 — ⑥ 은 «not done»(note5.col6)이고 (가) 의 열은 ② ③ ⑤ 다.
"""
import numpy as np

from . import agreement as ag
from . import bootstrap as bs
from . import intervals as iv
from .codes import L_NEG, L_POS, L_UNC, L_UNJ, MISSING, NA_ITEM, NA_VIDEO, NEG, POS
from .consensus import h2_unit_outcome, label_to_binary, leave_one_out, majority, prob_label, two_stage
from .note5 import D25_FIRST, D25_FIRST_H2, col6
from .seeds import stream

HELD, INCONC, REFDEP = "held", "inconclusive", "reference-dependent"


def unanimous_mask(votes, rule="all_present_same"):
    """⑧(8-4 690): 완료 평가자 전원이 같은 판정. 설정 unanimous_rule(모호 M-16)."""
    v = np.asarray(votes)
    present = v != MISSING
    judged = (v == POS) | (v == NEG)
    pos = (v == POS).sum(1)
    neg = (v == NEG).sum(1)
    if rule == "all_present_same":
        allj = (present.sum(1) > 0) & (judged.sum(1) == present.sum(1))
        return allj & ((pos == 0) | (neg == 0))
    if rule == "judged_same":
        return (judged.sum(1) > 0) & ((pos == 0) | (neg == 0))
    raise ValueError(rule)


def kappa_prob(o, q, method="monte_carlo", rng=None, reps=2000):
    """② 확률 라벨 κ: 라벨을 Bernoulli(q_u) 로 뽑은 κ 의 평균(monte_carlo) 또는 기대 칸 수의 κ(plugin)(모호 M-12)."""
    o = np.asarray(o)
    q = np.asarray(q, float)
    ok = np.isfinite(q) & ((o == POS) | (o == NEG))
    o, q = o[ok], q[ok]
    if len(o) == 0:
        return float("nan")
    if method == "plugin":
        t = np.array([q[o == 1].sum(), (1 - q[o == 1]).sum(), q[o == 0].sum(), (1 - q[o == 0]).sum()])
        return float(ag.kappa_from_counts(t))
    L = (rng.random((reps, len(q))) < q[None, :]).astype(int)
    n11 = ((L == 1) & (o[None, :] == 1)).sum(1)
    n10 = ((L == 0) & (o[None, :] == 1)).sum(1)
    n01 = ((L == 1) & (o[None, :] == 0)).sum(1)
    n00 = ((L == 0) & (o[None, :] == 0)).sum(1)
    k = ag.kappa_from_counts(np.stack([n11, n10, n01, n00], 1).astype(float))
    return float(np.nanmean(k))


def _h1_decision(o, lab_bin, cl, seed, tag, B, level, gate, form):
    """H1 결론(높은 상한 < 0.40) 한 판 — ⑧ · ③ 의 «결론»에 쓴다."""
    cells = ag.cell_index(o, lab_bin)
    ok = cells >= 0
    if ok.sum() < 2:
        return {"kappa": float("nan"), "upper": float("nan"), "rejected": None, "n": int(ok.sum())}
    T = np.zeros((ok.sum(), 4))
    T[np.arange(ok.sum()), cells[ok]] = 1
    k0 = float(ag.kappa_from_counts(T.sum(0)))
    dv = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "boot", tag, "video"), B))
    up = bs.one_sided_upper(k0, dv, level, "percentile")
    if cl is not None:
        clk = np.asarray(cl)[ok]
        K = len(np.unique(clk.astype(str)))
        dc = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "boot", tag, "cluster"), B, cl=clk))
        up = max(up, bs.one_sided_upper(k0, dc, level, form, K))
    rej = bool(np.isfinite(up) and up < gate) if np.isfinite(k0) else None
    return {"kappa": k0, "upper": float(up), "rejected": rej, "n": int(ok.sum())}


def subsample_band(stat_fn, pool_idx, size, pos_idx=None, n_pos=None, rng=None, reps=1000):
    """④ 같은 크기 무작위 축소: pool 에서 size 개(양성 · 음성 수를 맞추면 pos_idx 에서 n_pos 개)를 뽑아 통계량 분포의 2.5–97.5."""
    vals = np.empty(reps)
    pool_idx = np.asarray(pool_idx)
    for r in range(reps):
        if pos_idx is not None:
            neg_pool = np.setdiff1d(pool_idx, pos_idx)
            n_neg = size - n_pos
            if n_pos > len(pos_idx) or n_neg > len(neg_pool):
                vals[r] = np.nan
                continue
            s = np.concatenate([rng.choice(pos_idx, n_pos, replace=False), rng.choice(neg_pool, n_neg, replace=False)])
        else:
            if size > len(pool_idx):
                vals[r] = np.nan
                continue
            s = rng.choice(pool_idx, size, replace=False)
        vals[r] = stat_fn(s)
    good = vals[np.isfinite(vals)]
    if good.size < 2:
        return {"lo": float("nan"), "hi": float("nan"), "n_defined": int(good.size), "reps": reps}
    lo, hi = np.percentile(good, [2.5, 97.5])
    return {"lo": float(lo), "hi": float(hi), "n_defined": int(good.size), "reps": reps}


def h1_columns(panel, orig_vec, cfg, seed, h1, level, raters=None, adjud_labels=None, B2=2000, loo_panel=None):
    """H1(E0a)의 8-4 칸 — h1 은 hypotheses.h1_main 의 결과.
    loo_panel(F1b 홀수 규칙 고침 · 11-22): 홀수 규칙으로 뺀 사람이 있으면 ③ 은 그 패널(주 패널 + 뺀 사람)에서 한 명씩 뺀다(odd_rule)."""
    rs = raters or panel.raters
    votes, mask = panel.votes("E0a", raters=rs)
    o = np.asarray(orig_vec)[mask]
    cl = panel.session_coarse[mask]
    lab, unc_j, m, mu, pos, na = two_stage(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    gate = cfg.gate
    form = cfg.get("cluster_form")
    main_dir = h1["kappa"] < gate
    out = {"①": {"kappa": h1["kappa"], "below_gate": bool(main_dir)}}
    # ② 확률 라벨(판정 가능 단위만 · 분모 m_u)
    q, _ = prob_label(votes)
    use = lab != L_UNJ
    if cfg.get("prob_label_uncertain") == "half":
        q = np.where((lab == L_UNC), 0.5, q)
    k2 = kappa_prob(o[use], q[use], cfg.get("prob_label_method"), stream(seed, "col2", "H1"))
    out["②"] = {"kappa": k2, "below_gate": bool(k2 < gate) if np.isfinite(k2) else None,
                "flip": bool(np.isfinite(k2) and ((k2 < gate) != main_dir))}
    # ③ 한 명씩 빼기 — 과반의 판 기준(F1b 홀수 규칙 고침: 뺀 사람이 있으면 주 패널 + 뺀 사람에서 · 없으면 주 패널 그대로)
    if loo_panel is not None:
        from .odd_rule import basis, loo_votes
        v3, r3 = loo_votes(loo_panel, panel, "E0a")
    else:
        v3, r3 = votes, rs
    loo = leave_one_out(v3, r3, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    flips, per = 0, {}
    for r, l2 in loo.items():
        k = ag.cohen_kappa(o, label_to_binary(l2))
        d = bool(k < gate) if np.isfinite(k) else None
        per[r] = {"kappa": k, "below_gate": d}
        if d is None or d != main_dir:
            flips += 1
    out["③"] = {"versions": per, "k_flipped": flips, "m": len(loo), "flip": flips * 2 > len(loo)}
    if loo_panel is not None:
        out["③"]["raters"] = basis(loo_panel)
    # 판정 불가를 두 배 넘게 쓴 평가자를 뺀 판은 따로 짚는다(4-1 271 · 8-4 ③) — ③ 과 같은 평가자로 센다
    nas = []
    for j in range(v3.shape[1]):
        col = v3[:, j]
        pres = (col != MISSING).sum()
        nas.append(((col == NA_ITEM) | (col == NA_VIDEO)).sum() / pres if pres else np.nan)
    med = float(np.nanmedian(nas)) if len(nas) else float("nan")
    out["③"]["heavy_unjudgeable_raters"] = [r3[j] for j, x in enumerate(nas) if np.isfinite(x) and med > 0 and x > float(cfg.k["na_double"]) * med]
    # ⑤ 두 문턱 — E0a 는 등급이 없어 해당 없음
    out["⑤"] = {"applicable": False}
    # ⑥ 조정 라벨 — F1b · 쪽지 5 §2 32행: 조정을 하지 않는다 → 모든 결과에서 «not done»(adjud_labels 는 받기만 하고 쓰지 않는다)
    out["⑥"] = col6()
    # ⑧ 전원 일치 · ④ 같은 크기 무작위 축소
    un = unanimous_mask(votes, cfg.get("unanimous_rule")) & ((o == POS) | (o == NEG))
    lb = label_to_binary(lab)
    d8 = _h1_decision(o[un], lb[un], cl[un], seed, "col8|H1", B2, level, gate, form) if un.sum() else {"kappa": float("nan"), "rejected": None, "n": 0}
    out["⑧"] = d8
    pool = np.flatnonzero(((lb == POS) | (lb == NEG)) & ((o == POS) | (o == NEG)))
    size = int(un.sum())
    if size >= 2:
        pos_idx = pool[lb[pool] == POS] if cfg.get("subsample_match") == "pos_neg" else None
        n_pos = int((lb[un] == POS).sum()) if pos_idx is not None else None
        out["④"] = subsample_band(lambda s: ag.cohen_kappa(o[s], lb[s]), pool, size, pos_idx, n_pos,
                                  stream(seed, "col4", "H1"), int(cfg.k["random_subsample_reps"]))
    else:
        out["④"] = {"lo": float("nan"), "hi": float("nan"), "n_defined": 0}
    # ⑨ 판정 불가 채우기
    unj = (lab == L_UNJ) & ((o == POS) | (o == NEG))
    for name, val in (("as_incorrect", POS), ("as_correct", NEG)):
        l9 = np.where(unj, val, lb)
        out.setdefault("⑨", {})[name] = {"kappa": ag.cohen_kappa(o, l9), "n_filled": int(unj.sum())}
    return out


def h2_columns(panel, orig_vec, cfg, seed, h2, level, raters=None, B2=2000, loo_panel=None):
    """H2 의 8-4 칸(② ③ ⑧ ④). loo_panel(F1b 홀수 규칙 고침 · 11-22): 있으면 ③ 은 그 패널(주 패널 + 뺀 사람)에서 한 명씩 뺀다."""
    from .hypotheses import h2_main
    rs = raters or panel.raters
    vv, mask = panel.votes("G-J", raters=rs)
    reasons = panel.gj_reason[mask][:, [panel.raters.index(r) for r in rs]]
    g = np.asarray(orig_vec)[mask]
    ok = (g == POS) | (g == NEG)
    main_dir = h2["diff"] > 0
    out = {"①": {"diff": h2["diff"], "positive": bool(main_dir)}}
    # ② 영상마다 «가림 아닌 이유의 판정 불가» 표 비율(분모 = 완료 평가자 m · 8-4 684)
    present = vv != MISSING
    m_all = present.sum(1) if cfg.get("m_rule") == "present" else np.full(vv.shape[0], vv.shape[1])
    hit = ((vv == POS) & np.vectorize(lambda x: x is not None and x != "occlusion", otypes=[bool])(reasons)).sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        q = np.where(m_all > 0, hit / m_all, np.nan)
    qq, gg = q[ok], g[ok]
    d2 = float(np.nanmean(qq[gg == 1]) - np.nanmean(qq[gg == 0]))
    out["②"] = {"diff": d2, "positive": bool(d2 > 0), "flip": bool((d2 > 0) != main_dir)}
    # ③(F1b 홀수 규칙 고침: 뺀 사람이 있으면 주 패널 + 뺀 사람에서 · 단위 차례는 odd_rule.loo_panel 이 주 패널과 맞댔다)
    p3, r3 = (loo_panel, list(loo_panel.raters)) if loo_panel is not None else (panel, rs)
    flips, per = 0, {}
    for r in r3:
        keep = [x for x in r3 if x != r]
        rr = h2_main(p3, orig_vec, cfg, seed, "pass", raters=keep, tag=f"H2|loo|{r}")
        d = rr["diff"] > 0
        per[r] = {"diff": rr["diff"], "positive": bool(d)}
        if d != main_dir:
            flips += 1
    out["③"] = {"versions": per, "k_flipped": flips, "m": len(r3), "flip": flips * 2 > len(r3)}
    if loo_panel is not None:
        from .odd_rule import basis
        out["③"]["raters"] = basis(loo_panel)
    # ⑧ 판정 가능 여부에 전원이 일치한 영상(이유는 주 분석 규칙대로)
    un = unanimous_mask(vv, cfg.get("unanimous_rule")) & ok
    y_all = h2_unit_outcome(vv, reasons, cfg.get("m_rule"))
    if un.sum() >= 2 and len(np.unique(g[un])) == 2:
        # 부분집합으로 다시(주 분석과 같은 식 · 같은 Holm 수준)
        y8, g8, cl8 = y_all[un], g[un], panel.session_coarse[mask][un]
        x1, n1 = float(y8[g8 == 1].sum()), float((g8 == 1).sum())
        x2, n2 = float(y8[g8 == 0].sum()), float((g8 == 0).sum())
        ln = iv.newcombe_diff(x1, n1, x2, n2, iv.z_of(level))[0]
        dc, se, K = iv.crse_diff(y8, g8, cl8, cfg.get("crse_form"))
        lc = iv.se_t_lower(dc, se, K, level) if K >= 2 else float("nan")
        low = min(ln, lc) if np.isfinite(lc) else ln
        d8 = x1 / n1 - x2 / n2
        out["⑧"] = {"diff": d8, "lower": low, "rejected": bool(low > 0), "n": int(un.sum())}
    else:
        out["⑧"] = {"diff": float("nan"), "rejected": None, "n": int(un.sum())}
    # ④
    pool = np.flatnonzero(ok)
    size = int(un.sum())
    if size >= 2:
        def stat(s):
            gs, ys = g[s], y_all[s]
            if (gs == 1).sum() == 0 or (gs == 0).sum() == 0:
                return np.nan
            return ys[gs == 1].mean() - ys[gs == 0].mean()
        pos_idx = pool[y_all[pool] == 1] if cfg.get("subsample_match") == "pos_neg" else None
        n_pos = int(y_all[un].sum()) if pos_idx is not None else None
        out["④"] = subsample_band(stat, pool, size, pos_idx, n_pos, stream(seed, "col4", "H2"), int(cfg.k["random_subsample_reps"]))
    else:
        out["④"] = {"lo": float("nan"), "hi": float("nan"), "n_defined": 0}
    return out


def three_state(cols, main_conclusion, kind="H1"):
    """7-2 553 의 세 상태. main_conclusion = 주 분석의 결론(기각 True/False).
    (가) 의 열: F1b · 쪽지 5 §2 32행 뒤 H1 = ② ③ ⑤(⑥ 을 뺐다 · H1 의 ⑤ 는 해당 없음이라 실제로는 ② ③) · H2 = ② ③(그대로)."""
    first = list(D25_FIRST) if kind != "H2" else list(D25_FIRST_H2)
    for c in first:
        x = cols.get(c) or {}
        if x.get("flip"):
            return REFDEP, f"(가) {c} 방향 뒤집힘"
    c8 = cols.get("⑧") or {}
    if c8.get("rejected") is None:
        return INCONC, "(라) ⑧ 을 계산할 수 없음"
    if bool(c8["rejected"]) == bool(main_conclusion):
        return HELD, "(나) ⑧ 결론 같음"
    band = cols.get("④") or {}
    val = c8.get("kappa", c8.get("diff"))
    if np.isfinite(band.get("lo", np.nan)) and np.isfinite(val) and band["lo"] <= val <= band["hi"]:
        return INCONC, "(다) ⑧ 결론 사라짐 · ④ 띠 안"
    if not np.isfinite(band.get("lo", np.nan)):
        return INCONC, "(다) ④ 띠를 낼 수 없음"
    return REFDEP, "(다) ⑧ 결론 사라짐 · ④ 띠 밖"
