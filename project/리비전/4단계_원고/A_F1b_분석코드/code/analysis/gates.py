"""관문(7-1 498–536): G-α(E0a · E0b · E0c · E0d) · G-J · G-n · 옆 칸 · 깃발 · 낱말 · E0b 두 단.
G-P 는 composition.py(U1), G-M 은 입력(F0 결과), G-R 은 external.py(U5).

세 갈래
  통과        = min(영상 하한, 군집 하한) ≥ 0.40 이고 문항 판정 불가 비율 ≤ 상한
  낮음 확인   = max(영상 상한, 군집 상한) < 0.40
  판정 보류   = 그 밖(판정 불가가 상한을 넘은 문항 포함 — 설정 na_cap_vs_low · 모호 M-27)
"""
import numpy as np

from . import agreement as ag
from . import bootstrap as bs
from .codes import MISSING, NA_ITEM, NA_VIDEO, NEG, POS
from .consensus import is_determinate, label_to_binary, majority
from .seeds import stream

PASS, LOW, INDET = "pass", "low_confirmed", "indeterminate"


def alpha_ci(votes, cl_coarse, cl_fine, seed, tag, B, cluster_form, level=0.95):
    """명목 이진 α 와 영상 · 거친 군집 · 가는 군집 두쪽 95% 구간."""
    T = ag.binary_unit_terms(votes)
    point = float(ag.alpha_binary_from_sums(T.sum(0)))
    out = {"point": point, "n_units_pairable": int((T[:, 0] >= 2).sum()), "n_pairable_values": int(T[:, 0].sum())}
    dv = ag.alpha_binary_from_sums(bs.boot_linear(T, stream(seed, "boot", tag, "video"), B))
    out["video"] = bs.summarize(point, dv, "percentile", level=level)
    for name, cl in (("coarse", cl_coarse), ("fine", cl_fine)):
        if cl is None or any(str(c) == "" for c in cl):
            out[name] = {"available": False}
            continue
        K = len(np.unique(np.asarray(cl).astype(str)))
        dc = ag.alpha_binary_from_sums(bs.boot_linear(T, stream(seed, "boot", tag, name), B, cl=cl))
        out[name] = bs.summarize(point, dc, cluster_form, K=K, level=level)
        out[name]["available"] = True
    return out


def decision_bounds(ci, cluster_for_decision):
    """결정에 쓰는 낮은 하한 · 높은 상한(영상 + 군집 쪽 · 설정 cluster_for_decision · 모호 M-06)."""
    parts = [ci["video"]]
    if cluster_for_decision == "coarse":
        if ci["coarse"].get("available"):
            parts.append(ci["coarse"])
    elif cluster_for_decision == "min_both":
        for k in ("coarse", "fine"):
            if ci[k].get("available"):
                parts.append(ci[k])
    else:
        raise ValueError(cluster_for_decision)
    lo = min(p["lo"] for p in parts)
    hi = max(p["hi"] for p in parts)
    return lo, hi, len(parts)


def three_way(lo, hi, na_prop, cap, gate, cap_vs_low="cap_overrides"):
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return INDET, "alpha_undefined"
    over = na_prop > cap
    if over and cap_vs_low == "cap_overrides":
        return INDET, "na_above_cap"
    if lo >= gate and not over:
        return PASS, None
    if hi < gate:
        return LOW, ("na_above_cap" if over else None)
    return INDET, ("na_above_cap" if over else "imprecise")


def na_proportion(votes, denominator="all_votes"):
    v = np.asarray(votes)
    if denominator == "all_votes":
        den = (v != MISSING).sum()
        num = ((v == NA_ITEM) | (v == NA_VIDEO)).sum()
    elif denominator == "item_only":
        den = ((v == POS) | (v == NEG) | (v == NA_ITEM)).sum()
        num = (v == NA_ITEM).sum()
    else:
        raise ValueError(denominator)
    return float(num / den) if den else float("nan")


def rater_proportions(votes, raters, denominator="all_votes"):
    v = np.asarray(votes)
    out = {}
    for j, r in enumerate(raters):
        col = v[:, j]
        judged = ((col == POS) | (col == NEG)).sum()
        out[r] = {"positive": float((col == POS).sum() / judged) if judged else float("nan"),
                  "unjudgeable": na_proportion(col[:, None], denominator), "n_judged": int(judged)}
    return out


def impute_versions(votes, tie="skip"):
    """양쪽 대치(7-1 509): 판정이 갈린 단위(판정 표와 판정 불가 표가 함께 있음)의 판정 불가 표를 양성 · 음성 · 다수결 반대 값으로."""
    v = np.asarray(votes).copy()
    na = (v == NA_ITEM) | (v == NA_VIDEO)
    judged = (v == POS) | (v == NEG)
    split = na.any(1) & judged.any(1)
    out = {}
    for name in ("as_positive", "as_negative", "opposite_majority"):
        w = v.copy()
        if name == "as_positive":
            w[na & split[:, None]] = POS
        elif name == "as_negative":
            w[na & split[:, None]] = NEG
        else:
            pos = (v == POS).sum(1)
            neg = (v == NEG).sum(1)
            opp = np.where(pos > neg, NEG, np.where(neg > pos, POS, MISSING))
            if tie == "pos":
                opp = np.where(pos == neg, POS, opp)
            elif tie == "neg":
                opp = np.where(pos == neg, NEG, opp)
            fill = np.broadcast_to(opp[:, None], v.shape)
            mask = na & split[:, None] & (fill != MISSING)
            w[mask] = fill[mask]
        out[name] = w
    return out, int(split.sum())


def three_category_alpha(votes):
    v = np.asarray(votes)
    w = np.where((v == NA_ITEM) | (v == NA_VIDEO), 2, v)
    return ag.alpha_general(w, [0, 1, 2], "nominal")


def gate_item(panel, item, cfg, seed, B, threshold="primary", raters=None, threshold_second=None):
    """한 관문 문항(G-α 넷 · G-J)의 전부: 구간 · 세 갈래 · 옆 칸 · 깃발 · 낱말 문장 번호.
    threshold_second = 쪽지 4 둘째 길 문턱 round(0.40 + δ, 2)(None = 둘째 길 없음 · 처음 고정한 규칙만).
    난수는 꼬리표로 정해지므로(gate|문항|판 · …|imp|판 이름) 계산 차례를 바꿔도 값은 같다."""
    votes, mask = panel.votes(item, threshold, raters=raters)
    rs = raters or panel.raters
    cl_c = panel.session_coarse[mask]
    cl_f = panel.session_fine[mask]
    form = cfg.get("cluster_form")
    ci = alpha_ci(votes, cl_c, cl_f, seed, f"gate|{item}|{threshold}", B, form)
    lo, hi, nparts = decision_bounds(ci, cfg.get("cluster_for_decision"))
    denom = cfg.get("na_denominator")
    na_prop = na_proportion(votes, denom) if item != "G-J" else 0.0
    cap = float(cfg.get("na_cap"))
    state1, why1 = three_way(lo, hi, na_prop, cap, cfg.gate, cfg.get("na_cap_vs_low"))
    state, why, route = state1, why1, (1 if state1 == PASS else None)
    res = {"item": item, "threshold": threshold, "n_units": int(votes.shape[0]), "alpha": ci, "decision_lo": lo, "decision_hi": hi,
           "decision_parts": nparts, "na_proportion": na_prop, "na_cap": cap, "state": state, "why": why,
           "state_first_rule": state1, "why_first_rule": why1, "route": route, "threshold_second": threshold_second}
    # 결론이 두 군집 판에서 다 서나(8-3 670)
    if ci["fine"].get("available") and ci["coarse"].get("available"):
        lo_f = min(ci["video"]["lo"], ci["fine"]["lo"])
        hi_f = max(ci["video"]["hi"], ci["fine"]["hi"])
        res["state_fine_version"] = three_way(lo_f, hi_f, na_prop, cap, cfg.gate, cfg.get("na_cap_vs_low"))[0]
        res["state_fine_version_first_rule"] = res["state_fine_version"]
    # 옆 칸(통과 여부를 바꾸지 않는다 · 7-1 509)
    side = {}
    if item != "G-J":
        side["alpha_3cat"] = three_category_alpha(votes)
        imps, n_split = impute_versions(votes, cfg.get("impute_tie"))
        side["n_split_units"] = n_split
        side["impute"] = {}
        for name, w in imps.items():
            c2 = alpha_ci(w, cl_c, cl_f, seed, f"gate|{item}|{threshold}|imp|{name}", B, form)
            l2, h2, _ = decision_bounds(c2, cfg.get("cluster_for_decision"))
            lf2 = min(c2["video"]["lo"], c2["fine"]["lo"]) if c2["fine"].get("available") else float("nan")
            side["impute"][name] = {"point": c2["point"], "decision_lo": l2, "lower_fine": lf2}
        lowest = min(side["impute"].items(), key=lambda kv: (kv[1]["point"] if np.isfinite(kv[1]["point"]) else -9))
        side["conservative"] = {"version": lowest[0], "point": lowest[1]["point"], "lower": lowest[1]["decision_lo"],
                                "lower_fine": lowest[1]["lower_fine"]}
        # 쪽지 4 §2 둘째 길: (i) 결정 하한이 유한하고 ≥ 0.40 · (ii) 보수 하한 ≥ round(0.40 + δ, 2) 이면 상한을 넘어도 PASS
        # (delta_gate.pass_prob 의 ok & (na <= cap | second) 와 같은 식 — 상한 안이면 첫 길이 이미 PASS)
        if threshold_second is not None:
            ok = bool(np.isfinite(lo) and lo >= cfg.gate)
            cons = side["conservative"]["lower"]
            second = bool(np.isfinite(cons) and cons >= threshold_second)
            if state1 != PASS and ok and na_prop > cap and second:
                state, why, route = PASS, "second_route_conservative_bound", 2
                res.update({"state": state, "why": why, "route": route})
            if "state_fine_version" in res:
                lo_f = min(ci["video"]["lo"], ci["fine"]["lo"])
                cf = side["conservative"]["lower_fine"]
                ok_f = bool(np.isfinite(lo_f) and lo_f >= cfg.gate)
                if res["state_fine_version"] != PASS and ok_f and na_prop > cap and bool(np.isfinite(cf) and cf >= threshold_second):
                    res["state_fine_version"] = PASS
        # ¶7.5 결정 경계 0.0009 안: 표시만(다시 돌리기는 찍힌 코드에 관문 쪽이 없다 — 어긋남 목록 N-8)
        cons_now = side["conservative"]["lower"]
        res["near_boundary"] = {
            "first": bool(np.isfinite(lo) and abs(lo - cfg.gate) <= 0.0009),
            "second": bool(threshold_second is not None and np.isfinite(cons_now) and abs(cons_now - threshold_second) <= 0.0009)}
    ppos, pneg = ag.specific_agreement(votes)
    side["ppos"], side["pneg"] = ppos, pneg
    side["per_rater"] = rater_proportions(votes, rs, denom)
    fk, fk_n = ag.fleiss_kappa(votes)
    side["fleiss_kappa_complete_units"] = {"kappa": fk, "n_units": fk_n}
    if item in panel.ordinal:
        ov, _ = panel.ordinal[item][mask], None
        if raters is not None:
            ov = ov[:, [panel.raters.index(r) for r in raters]]
        side["alpha_ordinal_3grade"] = ag.alpha_general(ov, [0, 1, 2], "ordinal")
    res["side"] = side
    # 깃발(7-1 510)
    flags = []
    if state == PASS:
        nas = [p["unjudgeable"] for p in side["per_rater"].values() if np.isfinite(p["unjudgeable"])]
        if nas:
            med = float(np.median(nas))
            band = float(cfg.k["flag_band"])
            out_r = [r for r, p in side["per_rater"].items() if np.isfinite(p["unjudgeable"]) and abs(p["unjudgeable"] - med) > band]
            if out_r:
                flags.append({"kind": "rater_unjudgeable_outside_median_band", "n_raters": len(out_r), "median": med})
        if route == 1 and "conservative" in side and (not np.isfinite(side["conservative"]["lower"]) or side["conservative"]["lower"] < cfg.gate):
            flags.append({"kind": "conservative_lower_below_gate"})
    res["flags"] = flags
    res["sentences"] = wording(item, state, ci["point"], bool(flags), cfg, route)
    res["sentences_first_rule"] = wording(item, state1, ci["point"], bool(flags) if route == 1 else False, cfg)
    return res


def wording(item, state, point, flagged, cfg, route=1):
    """낱말 규칙(7-1 512–522) → 문장 번호(A 담당 부록 다). route 2(쪽지 4 둘째 길) = 늘 W1 + (W5) + (W6) + W8 + W7."""
    if item == "G-J":
        return {PASS: ["W1" if (flagged or point < cfg.k["word_reference"]) else "W2"], LOW: ["J1"], INDET: ["J2"]}[state] + ["W7"]
    if state == PASS and route == 2:
        s = ["W1"]
        if point < cfg.k["word_discount"]:
            s.append("W5")
        if flagged:
            s.append("W6")
        return s + ["W8", "W7"]
    if state == PASS:
        s = ["W1"] if (flagged or point < cfg.k["word_reference"]) else ["W2"]
        if point < cfg.k["word_discount"]:
            s.append("W5")
        if flagged:
            s.append("W6")
        return s + ["W7"]
    if state == LOW:
        return ["W3", "W7"]
    return ["W4", "W7"]


def two_way_alpha_interval(votes, seed, tag, B, level=0.95):
    """영상 × 평가자 두 방향 구간(8-2 662) — W2 의 «평가자 일반» · W3x 조건."""
    v = np.asarray(votes)
    U, R = bs.two_way_indices(stream(seed, "boot", tag, "twoway"), v.shape[0], v.shape[1], B)
    draws = np.empty(B)
    for b in range(B):
        draws[b] = ag.alpha_binary(v[U[b]][:, R[b]])
    return bs.summarize(ag.alpha_binary(v), draws, "percentile", level=level)


def gate_n(panel, item, threshold, cfg, raters=None):
    """G-n(7-1 505): 판정 가능 단위의 다수결 양성 ≥ 15 · 음성 ≥ 15."""
    votes, _ = panel.votes(item, threshold, raters=raters)
    lab = majority(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    b = label_to_binary(lab)
    npos, nneg = int((b == POS).sum()), int((b == NEG).sum())
    k = int(cfg.k["gn_min"])
    return {"item": item, "threshold": threshold, "n_pos": npos, "n_neg": nneg, "pass": npos >= k and nneg >= k,
            "n_uncertain": int((~is_determinate(lab) & (lab != -1) & (lab != -9)).sum())}
