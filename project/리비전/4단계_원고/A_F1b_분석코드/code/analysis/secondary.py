"""2차 · 기술(2-2 124–131 · 7-2 554 · 8-6) — C1 · R · S1 · S2 · S3 · S4 · S5 · S6 · SC5 · 머문 시간 · DE* 표 · MDD.

S1 · S2 · S3 · S4 · S6 은 다른 갈래가 낼 표(입력_규격 2-5)를 읽는다 — 이 담당은 모의 표로만 시험한다.
"""
import datetime as dt

import numpy as np

from . import agreement as ag
from . import bootstrap as bs
from . import intervals as iv
from .codes import L_UNJ, MISSING, NA_ITEM, NA_VIDEO, NEG, POS
from .consensus import label_to_binary, leave_one_out, majority
from .seeds import stream


def _onehot(cells, n_cat=4):
    T = np.zeros((len(cells), n_cat))
    ok = cells >= 0
    T[np.flatnonzero(ok), cells[ok]] = 1
    return T


# ------------------------------------------------------------------ C1(2-2 131 · 7-2 554)
def c1(panel, orig_vec, cfg, seed, B, e0a_state, raters=None):
    rs = raters or panel.raters
    votes, mask = panel.votes("E0a", raters=rs)
    o = np.asarray(orig_vec)[mask]
    cl = panel.session_coarse[mask]
    loo = leave_one_out(votes, rs, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    terms = []
    for j, r in enumerate(rs):
        mj = label_to_binary(loo[r])
        rj = np.where((votes[:, j] == POS) | (votes[:, j] == NEG), votes[:, j], MISSING)
        terms.append(np.stack([_onehot(ag.cell_index(o, mj)), _onehot(ag.cell_index(rj, mj))], 1))
    T = np.stack(terms, 1)                                   # N × J × 2 × 4

    def meanD(S):
        S = np.asarray(S)
        k = ag.kappa_from_counts(S)                           # (..., J, 2)
        return np.nanmean(k[..., 0] - k[..., 1], axis=-1)
    S0 = T.sum(0)
    kk = ag.kappa_from_counts(S0)
    D = kk[:, 0] - kk[:, 1]
    d0 = float(np.nanmean(D))
    lvl = float(cfg.get("c1_level"))
    dv = meanD(bs.boot_linear(T, stream(seed, "boot", "C1", "video"), B))
    dc = meanD(bs.boot_linear(T, stream(seed, "boot", "C1", "cluster"), B, cl=cl))
    K = len(np.unique(cl.astype(str)))
    sv = bs.summarize(d0, dv, "percentile", level=lvl)
    sc = bs.summarize(d0, dc, cfg.get("cluster_form"), K=K, level=lvl)
    upper = max(sv["hi"], sc["hi"])
    sent = []
    if np.isfinite(upper) and upper < 0:
        sent = ["C1a"] + (["C1b"] if e0a_state != "pass" else [])
    else:
        sent = ["N0"]
    rater_k = kk[:, 1]
    return {"mean_D": d0, "video": sv, "cluster": sc, "upper": upper, "sentences": sent, "m": len(rs),
            "orig_kappa_mean": float(np.nanmean(kk[:, 0])),
            "rater_kappa_summary": {"min": float(np.nanmin(rater_k)), "median": float(np.nanmedian(rater_k)), "max": float(np.nanmax(rater_k))},
            "orig_below_all_raters": bool(np.nanmean(kk[:, 0]) < np.nanmin(rater_k)),
            "orig_percentile_among_raters": float(np.mean(rater_k < np.nanmean(kk[:, 0])))}


# ------------------------------------------------------------------ R(2-2 130)
def r_range(panel, orig_vec, cfg, seed, B, gate_states, raters=None):
    out = {}
    for item, ex, ra in (("E0c", "arm", "RA1"), ("E0d", "knee", "RA2")):
        if gate_states.get(item) != "pass":
            out[item] = {"label_based": False, "sentences": [ra]}
            continue
        vb, mb = panel.votes(item, raters=raters)
        va, _ = panel.votes("E0a", units_mask=panel.exercise == ex, raters=raters)
        lb = label_to_binary(majority(vb, cfg.get("m_rule"), int(cfg.k["label_min_judges"])))
        la = label_to_binary(majority(va, cfg.get("m_rule"), int(cfg.k["label_min_judges"])))
        o = np.asarray(orig_vec)[mb]
        cl = panel.session_coarse[mb]
        res = {"label_based": True, "sentences": ["N0"]}
        for name, a in (("orig_vs_band", o), ("panel_overall_vs_band", la)):
            cells = ag.cell_index(a, lb)
            T = _onehot(cells)
            T = T[cells >= 0]
            k0 = float(ag.kappa_from_counts(T.sum(0)))
            dv = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "boot", "R", item, name, "video"), B))
            dc = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "boot", "R", item, name, "cluster"), B, cl=cl[cells >= 0]))
            res[name] = {"kappa": k0, "n": int(len(T)), "video": bs.summarize(k0, dv), "cluster": bs.summarize(k0, dc, cfg.get("cluster_form"),
                                                                                                              K=len(np.unique(cl[cells >= 0].astype(str))))}
        out[item] = res
    return out


# ------------------------------------------------------------------ S5(2-2 128 · 압축 1)
def _parse(t):
    if not t:
        return None
    return dt.datetime.strptime(t.replace("Z", "+0000")[:19] + "+0000", "%Y-%m-%dT%H:%M:%S%z")


def s5_rerating(main, retest, cfg, items=("G-J", "E0a", "E0b", "E0c", "E0d")):
    """평가자 내 짧은 간격 재판정: 평가자별 κ(첫 판정, 다시 판정) · 패널 평균 · 범위 · 실제 간격(일)."""
    if retest is None:
        return {"available": False}
    uidx = {u: i for i, u in enumerate(main.units)}
    out = {"items": {}, "intervals": {}}
    for it in items:
        per = {}
        for r in retest.raters:
            if r not in main.raters:
                continue
            j0, j1 = main.raters.index(r), retest.raters.index(r)
            a, b = [], []
            v1all, m1 = retest.votes(it)
            units = retest.units[m1]
            for k, u in enumerate(units):
                if u not in uidx:
                    continue
                x0 = main.codes[it][uidx[u], j0]
                x1 = v1all[k, j1]
                if x0 in (POS, NEG) and x1 in (POS, NEG):
                    a.append(x0)
                    b.append(x1)
            per[r] = {"kappa": ag.cohen_kappa(np.array(a), np.array(b)) if a else float("nan"), "n_pairs": len(a)}
        ks = np.array([p["kappa"] for p in per.values()], float)
        out["items"][it] = {"per_rater": per, "panel_mean": float(np.nanmean(ks)) if np.isfinite(ks).any() else float("nan"),
                            "min": float(np.nanmin(ks)) if np.isfinite(ks).any() else float("nan"),
                            "max": float(np.nanmax(ks)) if np.isfinite(ks).any() else float("nan")}
    # 실제 간격(평가자–단위 쌍 · 일)
    allpairs, per_r = [], {}
    for r in retest.raters:
        if r not in main.raters:
            continue
        j0, j1 = main.raters.index(r), retest.raters.index(r)
        d = []
        for k, u in enumerate(retest.units):
            if u not in uidx:
                continue
            t0, t1 = _parse(main.t_finished[uidx[u], j0]), _parse(retest.t_finished[k, j1])
            if t0 and t1:
                d.append((t1 - t0).total_seconds() / 86400)
        if d:
            per_r[r] = float(np.median(d))
            allpairs += d
    if cfg.get("s5_interval_summary") == "per_rater_median":
        vals = np.array(list(per_r.values()))
    else:
        vals = np.array(allpairs)
    out["intervals"] = {"summary": cfg.get("s5_interval_summary"), "median_days": float(np.median(vals)) if len(vals) else float("nan"),
                        "min_days": float(np.min(vals)) if len(vals) else float("nan"), "max_days": float(np.max(vals)) if len(vals) else float("nan"),
                        "per_rater_median_days": per_r}
    out["name"] = "short-interval re-rating"
    out["available"] = True
    return out


# ------------------------------------------------------------------ SC5 · 머문 시간(8-6 끝)
def sc5_and_dwell(panel, cfg):
    flagged = int(panel.face_flag.sum())
    pairs = int(panel.N * panel.R)
    share = flagged / pairs if pairs else float("nan")
    d = panel.dwell_ms[np.isfinite(panel.dwell_ms)]
    return {"flag_pairs": flagged, "pairs": pairs, "share": share, "SC5": bool(share >= float(cfg.k["sc5_share"])),
            "sentences": ["SC5", "ETH1"] if share >= float(cfg.k["sc5_share"]) else ["ETH1"],
            "dwell_ms": {"median": float(np.median(d)) if len(d) else float("nan"),
                         "q1": float(np.percentile(d, 25)) if len(d) else float("nan"),
                         "q3": float(np.percentile(d, 75)) if len(d) else float("nan")}}


# ------------------------------------------------------------------ S1(2-2 124) — 파이프라인 점수(다른 갈래의 표)
def auc_ci(score, y, fail, cl, seed, tag, B, form):
    ok = (y == POS) | (y == NEG)
    s, yy, ff, cc = score[ok], y[ok], fail[ok], cl[ok]
    a0 = ag.auc_pair_rule(s, yy, ff)
    rv, rc = stream(seed, "boot", tag, "video"), stream(seed, "boot", tag, "cluster")
    n = len(s)
    av = np.array([ag.auc_pair_rule(s[i], yy[i], ff[i]) for i in rv.integers(0, n, (B, n))]) if n else np.array([])
    labs = np.unique(cc.astype(str))
    byc = {c: np.flatnonzero(cc.astype(str) == c) for c in labs}
    ac = np.empty(B)
    for b in range(B):
        pick = rc.integers(0, len(labs), len(labs))
        idx = np.concatenate([byc[labs[k]] for k in pick])
        ac[b] = ag.auc_pair_rule(s[idx], yy[idx], ff[idx])
    sv = bs.summarize(a0, av)
    sc = bs.summarize(a0, ac, form, K=len(labs))
    lo, hi = min(sv["lo"], sc["lo"]), max(sv["hi"], sc["hi"])
    return {"auc": a0, "lo": lo, "hi": hi, "width": hi - lo, "n_pos": int((yy == POS).sum()), "n_neg": int((yy == NEG).sum()),
            "fail_share": float(ff.mean()) if n else float("nan"), "video": sv, "cluster": sc, "_draws_v": av}


def s1(panel, pipe_rows, cfg, seed, B, gate_states, raters=None, label_override=None):
    out = {}
    w = float(cfg.k["precision_width"])
    for item in ("E0b", "E0c", "E0d"):
        if gate_states.get(item) != "pass":
            out[item] = {"label_based": False}
            continue
        v, mask = panel.votes(item, raters=raters)
        lab = label_to_binary(majority(v, cfg.get("m_rule"), int(cfg.k["label_min_judges"])))
        if label_override is not None:
            lab = label_override[item]
        units = panel.units[mask]
        rep = [panel.rep_row.get(u, u) for u in units]
        res = {"label_based": True}
        for pl in ("mediapipe", "rtmpose"):
            sc = np.full(len(units), np.nan)
            fl = np.zeros(len(units), bool)
            for k, r in enumerate(rep):
                row = pipe_rows.get((r, item, pl, "main"))
                if row is None:
                    fl[k] = True
                    continue
                fl[k] = row["fail"]
                if not row["fail"]:
                    sc[k] = row["score"]
            sc = np.where(fl, 0.0, sc)
            res[pl] = auc_ci(sc, lab, fl, panel.session_coarse[mask], seed, f"S1|{item}|{pl}", B, cfg.get("cluster_form"))
            res[pl]["precision"] = "estimate" if res[pl]["width"] <= w else "not_determinable"
        a, b = res["rtmpose"], res["mediapipe"]
        d = a["auc"] - b["auc"]
        dd = a["_draws_v"] - b["_draws_v"]
        se = float(np.nanstd(dd, ddof=1))
        res["delta"] = {"rtmpose_minus_mediapipe": d, "se_video": se,
                        "mdd": (iv.z_of(0.025) + iv.z_of(1 - float(cfg.k["mdd_power"]))) * se}
        res["sentences"] = ["N0"] if all(res[p]["precision"] == "estimate" for p in ("mediapipe", "rtmpose")) else ["S1x"]
        if min(a["n_pos"], a["n_neg"]) < int(cfg.k["gn_min"]):
            res["sentences"].append("N1")
        for p in ("mediapipe", "rtmpose"):
            res[p].pop("_draws_v", None)
        out[item] = res
    return out


# ------------------------------------------------------------------ S2(2-2 125 · 6-4)
def de_measured(y, cl):
    """한 방향 분산분석 ICC 로 잰 설계 효과 1 + (m̄ − 1)ρ̂(군집 크기 평균 m̄)."""
    y = np.asarray(y, float)
    labs, inv = np.unique(np.asarray(cl).astype(str), return_inverse=True)
    K = len(labs)
    n = len(y)
    if K < 2 or n <= K:
        return float("nan"), float("nan")
    sizes = np.bincount(inv)
    means = np.bincount(inv, weights=y) / sizes
    grand = y.mean()
    msb = np.sum(sizes * (means - grand) ** 2) / (K - 1)
    msw = np.sum((y - means[inv]) ** 2) / (n - K)
    n0 = (n - np.sum(sizes ** 2) / n) / (K - 1)
    rho = (msb - msw) / (msb + (n0 - 1) * msw) if (msb + (n0 - 1) * msw) > 0 else 0.0
    rho = max(0.0, float(rho))
    return 1 + (sizes.mean() - 1) * rho, rho


def s2_equivalence(flips, cl, cfg):
    """판정 뒤집힘(0/1) · 유효 표본 n/DE 의 Clopper–Pearson 한쪽 95% 상한 < 0.05 → «동등»."""
    f = np.asarray(flips, float)
    de, rho = de_measured(f, cl)
    de_used = max(de if np.isfinite(de) else 0.0, float(cfg.k["de_floor_s2"]))
    n_eff = len(f) / de_used
    x_eff = f.sum() / de_used
    up = iv.clopper_pearson_upper(x_eff, n_eff, 0.95)
    eq = bool(up < float(cfg.k["equiv_margin"]))
    return {"n": int(len(f)), "flips": int(f.sum()), "de_measured": de, "de_used": de_used, "upper": up, "equivalent": eq,
            "sentences": ["S2e"] if eq else ["S2n"]}


# ------------------------------------------------------------------ S3(2-2 126)
def s3_browser(rows, panel_labels, cl_of, cfg):
    """rows: (row_id, item) → {verdict_js, verdict_py, feat_js, feat_py, tol, frames_total, frames_done}."""
    out = {}
    for item in sorted({k[1] for k in rows}):
        ks = [k for k in rows if k[1] == item]
        js = np.array([rows[k]["verdict_js"] for k in ks], float)
        py = np.array([rows[k]["verdict_py"] for k in ks], float)
        lab = np.array([panel_labels.get(k, MISSING) for k in ks])
        ok = np.isfinite(js) & ((lab == POS) | (lab == NEG))
        agree = float(np.mean(js[ok] == lab[ok])) if ok.any() else float("nan")
        tp = int(((js == 1) & (lab == POS) & ok).sum())
        fn = int(((js == 0) & (lab == POS) & ok).sum())
        tn = int(((js == 0) & (lab == NEG) & ok).sum())
        fp = int(((js == 1) & (lab == NEG) & ok).sum())
        z = iv.z_of(0.025)
        tolok = [abs(rows[k]["feat_js"] - rows[k]["feat_py"]) <= rows[k]["tol"] for k in ks if rows[k]["feat_js"] is not None and rows[k]["feat_py"] is not None]
        flips = int(np.sum(np.isfinite(js) & np.isfinite(py) & (js != py)))
        fr = np.array([rows[k]["frames_done"] / rows[k]["frames_total"] for k in ks if rows[k]["frames_total"]], float)
        out[item] = {"agreement": agree, "sensitivity": tp / (tp + fn) if tp + fn else float("nan"),
                     "sens_wilson": iv.wilson(tp, tp + fn, z) if tp + fn else (float("nan"), float("nan")),
                     "specificity": tn / (tn + fp) if tn + fp else float("nan"),
                     "spec_wilson": iv.wilson(tn, tn + fp, z) if tn + fp else (float("nan"), float("nan")),
                     "js_py_within_tol": float(np.mean(tolok)) if tolok else float("nan"), "threshold_flips": flips,
                     "threshold_flips_zero": flips == 0, "processed_frame_ratio_median": float(np.median(fr)) if len(fr) else float("nan")}
    return out


# ------------------------------------------------------------------ S4(2-2 127)
def s4_operating(score, y, thr, fail=None):
    s = np.asarray(score, float)
    y = np.asarray(y)
    f = np.zeros(len(s), bool) if fail is None else np.asarray(fail, bool)
    ok = (y == POS) | (y == NEG)
    s, y, f = s[ok], y[ok], f[ok]
    pred = (~f) & (s > thr)
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum())
    tn = int((~pred & (y == 0)).sum())
    prev = float(np.mean(y == 1)) if len(y) else float("nan")
    out = {"prevalence": prev, "sensitivity": tp / (tp + fn) if tp + fn else float("nan"),
           "specificity": tn / (tn + fp) if tn + fp else float("nan"), "ppv": tp / (tp + fp) if tp + fp else float("nan"),
           "npv": tn / (tn + fn) if tn + fn else float("nan"), "false_alarms_per_100": 100 * fp / len(y) if len(y) else float("nan")}
    sv = s[~f]
    yv = y[~f]
    for target in (0.80, 0.90):
        pos = np.sort(sv[yv == 1])
        if len(pos) == 0:
            out[f"spec_at_sens_{target:.2f}"] = float("nan")
            continue
        k = int(np.floor((1 - target) * len(pos)))
        t = pos[k] - 1e-12
        out[f"spec_at_sens_{target:.2f}"] = float(np.mean(sv[yv == 0] <= t)) if (yv == 0).any() else float("nan")
    out["baseline_always_correct"] = {"agreement": float(np.mean(y == 0)) if len(y) else float("nan")}
    return out


# ------------------------------------------------------------------ DE* 표(8-3 674)
def de_star_row(name, theta, se, n_units, n_clusters, sizes=None, two_sided_z=None):
    z = two_sided_z if two_sided_z is not None else iv.z_of(0.025)
    de = iv.design_effect_star(theta, se, z)
    mbar = n_units / n_clusters if n_clusters else float("nan")
    cv = float(np.std(sizes, ddof=0) / np.mean(sizes)) if sizes is not None and len(sizes) else float("nan")
    return {"result": name, "theta": theta, "se": se, "DE_star": de, "per_cluster": mbar, "rho_star": iv.rho_star(de, mbar), "size_cv": cv}
