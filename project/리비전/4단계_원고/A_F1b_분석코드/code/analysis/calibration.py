"""보정(4-4 302–310): 통과 규칙 · 익명 되먹임 수 · «최소 들림» 두 수준 고르기.

통과 규칙(4-4 308): 묶음 α(보정 단위의 운동에 해당하는 관문 문항 — 팔 G-J · E0a · E0c / 무릎 G-J · E0a · E0b · E0d — 을
쌓은 점추정) ≥ 0.40 이고 모든 평가자의 양성 비율과 판정 불가 비율이 각각 패널 중앙값 ±0.20 안.
  «쌓은» = (단위, 문항) 한 쌍을 α 의 한 단위로 본다.
  양성 비율에 G-J(«판정 불가»가 양성)를 넣나는 설정 calib_rate_items(모호 M-32):
    judgment_items : E0a · E0b · E0c · E0d 의 판정한 표에서 양성 비율 · 판정 불가 비율은 같은 문항의 표(영상 단위 판정 불가 포함)에서
    all_stacked    : 쌓은 표 전부(G-J 포함 — G-J 의 «판정 불가»가 양성으로 들어간다)
«최소 들림» 두 수준(4-4 306): 보정 1바퀴의 무릎 단위에서 E0b@L1 · E0b@L2 의 α 를 견주어 높은 쪽 · 동률이거나 α 를 낼 수 없으면
기본 수준 L1(루브릭 v2 초안의 첫 정의). 동률의 뜻과 «낼 수 없으면»이 한쪽인지 둘 다인지는 설정 min_lift_tie(모호 M-31).
"""
import numpy as np

from . import agreement as ag
from .codes import MISSING, NA_ITEM, NA_VIDEO, NEG, POS

CAL_GATE_ITEMS = {"arm": ["G-J", "E0a", "E0c"], "knee": ["G-J", "E0a", "E0b", "E0d"]}


def stacked_votes(panel, raters=None):
    rows, items = [], []
    for ex, its in CAL_GATE_ITEMS.items():
        for it in its:
            mask = panel.exercise == ex
            if not mask.any():
                continue
            v = panel.codes[it][mask]
            if raters is not None:
                v = v[:, [panel.raters.index(r) for r in raters]]
            rows.append(v)
            items += [it] * v.shape[0]
    if not rows:
        return np.zeros((0, len(raters or panel.raters)), int), []
    return np.vstack(rows), items


def rater_rates(stacked, items, rate_items="judgment_items"):
    v = np.asarray(stacked)
    it = np.asarray(items)
    use = it != "G-J" if rate_items == "judgment_items" else np.ones(len(it), bool)
    out = []
    for j in range(v.shape[1]):
        col = v[use, j]
        judged = ((col == POS) | (col == NEG)).sum()
        present = (col != MISSING).sum()
        na = ((col == NA_ITEM) | (col == NA_VIDEO)).sum()
        if rate_items == "all_stacked":
            # G-J 줄의 «판정 불가»(양성)는 판정 불가 비율에도 센다
            gj = v[it == "G-J", j]
            na = na + (gj == POS).sum()
        out.append({"positive": float((col == POS).sum() / judged) if judged else float("nan"),
                    "unjudgeable": float(na / present) if present else float("nan")})
    return out


def pass_rule(panel, cfg, raters=None):
    rs = raters or panel.raters
    st, items = stacked_votes(panel, rs)
    a = float(ag.alpha_binary(st)) if len(st) else float("nan")
    rates = rater_rates(st, items, cfg.get("calib_rate_items"))
    band = float(cfg.k["flag_band"])
    pos = np.array([r["positive"] for r in rates])
    una = np.array([r["unjudgeable"] for r in rates])
    med_p, med_u = float(np.nanmedian(pos)), float(np.nanmedian(una))
    dev_p = pos - med_p
    dev_u = una - med_u
    inside = (np.abs(dev_p) <= band) & (np.abs(dev_u) <= band)
    ok_alpha = np.isfinite(a) and a >= float(cfg.k["calib_alpha"])
    passed = bool(ok_alpha and inside.all())
    feedback = {r: {"positive_minus_median": float(dev_p[j]), "unjudgeable_minus_median": float(dev_u[j])} for j, r in enumerate(rs)}
    return {"alpha_stacked": a, "n_stacked_rows": int(len(st)), "alpha_ok": bool(ok_alpha), "n_raters_outside_band": int((~inside).sum()),
            "passed": passed, "median_positive": med_p, "median_unjudgeable": med_u, "feedback_by_rater": feedback,
            "rate_items": cfg.get("calib_rate_items")}


def min_lift_choice(panel, cfg, raters=None):
    rule = cfg.get("min_lift_tie")
    al = {}
    for lv in ("E0b@L1", "E0b@L2"):
        if lv not in panel.codes:
            return {"choice": "L1", "why": "two_level_columns_absent", "alpha": {}}
        v, _ = panel.votes(lv, raters=raters)
        al[lv] = float(ag.alpha_binary(v))
    a1, a2 = al["E0b@L1"], al["E0b@L2"]
    f1, f2 = np.isfinite(a1), np.isfinite(a2)
    either_rule = rule in ("exact|either", "round3|either")
    if (not f1 or not f2) and (either_rule or (not f1 and not f2)):
        return {"choice": "L1", "why": "alpha_undefined", "alpha": al}
    if not f1:
        return {"choice": "L2", "why": "only_L2_defined", "alpha": al}
    if not f2:
        return {"choice": "L1", "why": "only_L1_defined", "alpha": al}
    if rule.startswith("round3"):
        r1, r2 = round(a1, 3), round(a2, 3)
    else:
        r1, r2 = a1, a2
    if r1 == r2:
        return {"choice": "L1", "why": "tie", "alpha": al}
    return {"choice": "L1" if r1 > r2 else "L2", "why": "higher", "alpha": al}
