"""F1b — 라벨 불확실성 칸과 세 상태를 H1 · H2 밖의 결과에(F1a 추가 쪽지 2 §12 «알려진 구현 빈 곳»을 본문대로 채운다).

근거(본문이 정본):
  F1a ¶4.6  "Every principal result carries the label-uncertainty columns ① … ⑨; H3 has its own set (A-5.8)."
  재설계서 8-4 679–692 — 칸마다 붙는 곳: ② ③ → H1 · H2 · C1 · S1 · S3 · ④ ⑧ → H1 · H2 · S1 · S3 · ⑤ → 전부 ·
             ⑥ → 확증 · 2차 전부 · ⑦ → 탐색 · ⑨ → H1 · C1 · S1 · S3.
  F1a ¶3.7 · A-5.5 — 조정 라벨(⑥)은 «모든 확증 · 2차 결과 옆에» · 60편 상한에 걸린 영상은 원 다수결 그대로 + 미조정 수.
  F1a 표 2 D25 · 재설계서 7-2 553 — 세 상태(H1 · H2 · S1 · S3): (가) ② ③ ⑤ ⑥ 가운데 하나라도 방향이 뒤집히면
             reference-dependent(③ 은 과반의 판 · k/m) (나) 아니면 ⑧ 결론이 같으면 held (다) ⑧ 결론이 사라졌고 ⑧ 값이 ④ 띠
             (2.5–97.5) 안이면 inconclusive · 밖이면 reference-dependent (라) ⑧ 을 셀 수 없으면 inconclusive.
  쪽지 2 §13 «함께 적는 것» — ② 에 0.5 로 들어간 단위 수(동률 · m_u 1–2 · m_u 0) · size-matched = 크기 + 양성 · 음성 수.
  F1a 추가 쪽지 5 §2 32행(2026-11-17) — 조정을 하지 않는다: ⑥ 은 모든 결과에서 «not done»(note5.col6) · D25 (가) 는 ② ③ ⑤.

이 파일의 함수는 «라벨 벡터 → 값»(stat)과 «라벨 벡터 · 부분집합 → 결론»(conclude)만 받는다 — 결과마다의 식은 부르는 쪽
(stages · secondary)에 있다. H1 · H2 칸(uncertainty.h1_columns · h2_columns)은 쪽지 5 의 ⑥ · D25 말고는 바꾸지 않는다(같은 규칙 · 같은 출력).
"""
import numpy as np

from .codes import L_UNC, L_UNJ, MISSING, NEG, POS
from .consensus import label_to_binary, leave_one_out, majority, prob_label, two_stage
from .note5 import D25_FIRST, col6
from .seeds import stream
from .uncertainty import HELD, INCONC, REFDEP, subsample_band, unanimous_mask

ALL_COLS = ("①", "②", "③", "④", "⑤", "⑥", "⑧", "⑨")


def labels(votes, cfg):
    lab = majority(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    return lab, label_to_binary(lab)


def prob_with_half(votes, cfg):
    """② 의 q_u — 판정 가능 단위(1단계가 «판정 불가»가 아닌 단위)만 · 분모 m_u.
    prob_label_uncertain = half 면 2단계 «불확실»(동률 · m_u < 3 · m_u 0) 단위에 0.5(쪽지 2 §13 · ¶3.6 «0.5 in sensitivity»).
    돌려주는 것: q(판정 불가 단위 = nan) · 0.5 로 들어간 단위 수(까닭별)."""
    lab, _unc_j, _m, mu, _pos, _na = two_stage(votes, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
    q, _ = prob_label(votes)
    q = np.where(lab == L_UNJ, np.nan, q)
    unc = lab == L_UNC
    mj = int(cfg.k["label_min_judges"])
    n_half = {"tie": int((unc & (mu >= mj)).sum()), "m_u_1_2": int((unc & (mu >= 1) & (mu < mj)).sum()),
              "m_u_0": int((unc & (mu == 0)).sum())}
    if cfg.get("prob_label_uncertain") == "half":
        q = np.where(unc, 0.5, q)
    else:
        n_half = {k: 0 for k in n_half}
    return q, n_half


def expected_under_prob(stat, q, rng, reps):
    """② 기대 지표: 라벨을 Bernoulli(q_u) 로 reps 번 뽑아 지표의 평균(prob_label_method = monte_carlo — 쪽지 2 §13).
    q 가 nan 인 단위는 라벨 없음(MISSING)."""
    q = np.asarray(q, float)
    ok = np.isfinite(q)
    vals = np.empty(reps)
    for r in range(reps):
        L = np.full(len(q), MISSING)
        L[ok] = (rng.random(int(ok.sum())) < q[ok]).astype(int)
        vals[r] = stat(L, None)
    good = vals[np.isfinite(vals)]
    return float(good.mean()) if good.size else float("nan")


def expected_plugin(stat_weighted, q):
    """plugin 꼴(prob_label_method = plugin) — 부르는 쪽이 기대 칸 수 식을 줄 때만."""
    return float(stat_weighted(np.asarray(q, float)))


def label_columns(votes, cfg, seed, tag, stat, conclude, side, raters, cols=ALL_COLS, votes2=None, adjud_lab=None,
                  n_not_adjudicated=None, valid=None, B2=2000, loo_votes=None, loo_raters=None):
    """한 결과의 라벨 불확실성 칸.

    loo_votes · loo_raters(F1b 홀수 규칙 고침 · 11-22): 홀수 규칙으로 뺀 사람이 있으면 ③ 만 이 표(같은 행 · 주 패널 + 뺀 사람)에서
    한 명씩 뺀다(odd_rule.loo_votes). 없으면(None) ③ 은 votes · raters 그대로.

    votes   : 결과의 단위 × 평가자 표(주 문턱) — 행 차례가 stat · conclude 의 라벨 벡터 차례다.
    stat(lab, idx)          → 값(lab = 0/1/MISSING · idx = 부분집합 첨자 또는 None).
    conclude(lab, idx, tag) → (값, 결론 bool 또는 None) — 주 분석과 같은 구간 판정을 부분집합에서.
    side(값)                → 방향(bool) 또는 None(값이 없음) — 귀무 경계의 어느 쪽인가(7-2 553 «방향»).
    valid   : 단위마다 그 결과에 쓸 수 있나(예 원 라벨이 있음 · 점수 행이 있음) — ⑧ · ④ · ⑨ 의 풀.
    """
    votes = np.asarray(votes)
    n = votes.shape[0]
    valid = np.ones(n, bool) if valid is None else np.asarray(valid, bool)
    lab, lb = labels(votes, cfg)
    v1 = stat(lb, None)
    d1 = side(v1)
    out = {"①": {"value": v1, "direction": d1}}

    def flip(v):
        d = side(v)
        return None if (d is None or d1 is None) else bool(d != d1)

    if "②" in cols:
        q, n_half = prob_with_half(votes, cfg)
        if cfg.get("prob_label_method") == "plugin":
            v2 = float("nan")
            why = "plugin 꼴은 지표마다 기대 칸 수 식이 따로 있어야 한다 — 이 결과에는 monte_carlo 만"
        else:
            v2 = expected_under_prob(stat, np.where(valid, q, np.nan), stream(seed, "col2", tag), 2000)
            why = None
        out["②"] = {"value": v2, "direction": side(v2), "flip": flip(v2), "n_half": n_half,
                    "method": cfg.get("prob_label_method"), "uncertain": cfg.get("prob_label_uncertain")}
        if why:
            out["②"]["why"] = why
    if "③" in cols:
        v3, r3 = (votes, raters) if loo_votes is None else (np.asarray(loo_votes), list(loo_raters))
        loo = leave_one_out(v3, r3, cfg.get("m_rule"), int(cfg.k["label_min_judges"]))
        per, k = {}, 0
        for r, l2 in loo.items():
            v = stat(label_to_binary(l2), None)
            f = flip(v)
            per[r] = {"value": v, "direction": side(v)}
            if f is None or f:
                k += 1
        out["③"] = {"versions": per, "k_flipped": k, "m": len(loo), "flip": bool(2 * k > len(loo))}
        if loo_votes is not None:
            from .odd_rule import BASIS, NOTE
            out["③"]["raters"] = {"basis": BASIS, "raters_n": len(r3), "note": NOTE}
    if "⑤" in cols:
        if votes2 is None:
            out["⑤"] = {"applicable": False}
        else:
            _l5, lb5 = labels(votes2, cfg)
            v5 = stat(lb5, None)
            out["⑤"] = {"applicable": True, "value": v5, "direction": side(v5), "flip": flip(v5)}
    if "⑥" in cols:
        # 쪽지 5 §2 32행: 조정을 하지 않는다 — ⑥ 은 모든 결과에서 «not done»(adjud_lab · n_not_adjudicated 는 받기만 하고 쓰지 않는다)
        out["⑥"] = col6()
    determinate = ((lb == POS) | (lb == NEG)) & valid
    if "⑧" in cols:
        un = unanimous_mask(votes, cfg.get("unanimous_rule")) & determinate
        idx8 = np.flatnonzero(un)
        if idx8.size >= 2:
            v8, c8 = conclude(lb, idx8, tag + "|col8")
        else:
            v8, c8 = float("nan"), None
        out["⑧"] = {"value": v8, "rejected": c8, "n": int(idx8.size), "n_pos": int((lb[idx8] == POS).sum()),
                    "n_neg": int((lb[idx8] == NEG).sum())}
    if "④" in cols:
        pool = np.flatnonzero(determinate)
        size = int(out.get("⑧", {}).get("n", 0))
        if size >= 2:
            match = cfg.get("subsample_match") == "pos_neg"
            pos_idx = pool[lb[pool] == POS] if match else None
            n_pos = int(out["⑧"]["n_pos"]) if match else None
            out["④"] = subsample_band(lambda s: stat(lb, s), pool, size, pos_idx, n_pos, stream(seed, "col4", tag),
                                      int(cfg.k["random_subsample_reps"]))
            out["④"]["matched"] = "size+pos_neg" if match else "size"
        else:
            out["④"] = {"lo": float("nan"), "hi": float("nan"), "n_defined": 0}
    if "⑨" in cols:
        unj = (lab == L_UNJ) & valid
        out["⑨"] = {}
        for name, val in (("as_incorrect", POS), ("as_correct", NEG)):
            l9 = np.where(unj, val, lb)
            out["⑨"][name] = {"value": stat(l9, None), "n_filled": int(unj.sum())}
    return out


def three_state(cols, main_conclusion, first=D25_FIRST):
    """D25 세 상태(H1 · S1 · S3 꼴 · H2 는 first = ② ③). uncertainty.three_state 와 같은 규칙 — 값 열쇠만 «value».
    (가) 의 열은 쪽지 5 §2 32행 뒤 ② ③ ⑤(⑥ 을 뺐다 — 11-16 판은 ② ③ ⑤ ⑥)."""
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
    val = c8.get("value", float("nan"))
    lo, hi = band.get("lo", float("nan")), band.get("hi", float("nan"))
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return INCONC, "(다) ④ 띠를 낼 수 없음"
    if np.isfinite(val) and lo <= val <= hi:
        return INCONC, "(다) ⑧ 결론 사라짐 · ④ 띠 안"
    return REFDEP, "(다) ⑧ 결론 사라짐 · ④ 띠 밖"


def held_wording(state, rejected, scope):
    """쪽지 2 §13 three_state_scope = tested_only 의 «함께 적는 것»: 기각되지 않은 결론의 held 는
    «전원 일치 부분집합에서도 기각되지 않았다»로만 쓴다(A-5.9)."""
    if state == HELD and not rejected:
        return "held_not_rejected_in_unanimous_subset_only"
    return None


# ------------------------------------------------------------------ Dawid–Skene(⑦ 탐색 · H3 사전 지정 민감도 — A-5.8)
def dawid_skene_binary(votes, max_iter=500, tol=1e-10):
    """이진 Dawid–Skene(1979) EM — 평가자마다 민감도 · 특이도, 단위마다 사후 확률 P(양성).
    votes: 단위 × 평가자 0/1 · 그 밖의 값은 결측. 시작값 = 판정한 표의 양성 비율(다수결 꼴 · 결정론적 — 난수 없음).
    돌려주는 것: {"posterior": (N,) · "prevalence" · "sens" · "spec" · "iterations" · "converged"}.
    통계 모형이다 — 영상을 판정하는 AI 가 아니다(A-5.8)."""
    v = np.asarray(votes)
    obs = (v == POS) | (v == NEG)
    x = (v == POS).astype(float)
    n_obs = obs.sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        T = np.where(n_obs > 0, (x * obs).sum(1) / n_obs, 0.5)
    eps = 1e-6
    it, conv = 0, False
    prev_ll = -np.inf
    for it in range(1, max_iter + 1):
        pi = float(np.clip(T.mean(), eps, 1 - eps))
        se = np.clip(((T[:, None] * x * obs).sum(0) + eps) / ((T[:, None] * obs).sum(0) + 2 * eps), eps, 1 - eps)
        sp = np.clip((((1 - T)[:, None] * (1 - x) * obs).sum(0) + eps) / (((1 - T)[:, None] * obs).sum(0) + 2 * eps), eps, 1 - eps)
        l1 = np.log(pi) + (obs * (x * np.log(se) + (1 - x) * np.log(1 - se))).sum(1)
        l0 = np.log(1 - pi) + (obs * ((1 - x) * np.log(sp) + x * np.log(1 - sp))).sum(1)
        mx = np.maximum(l1, l0)
        ll = float((mx + np.log(np.exp(l1 - mx) + np.exp(l0 - mx))).sum())
        T = 1.0 / (1.0 + np.exp(l0 - l1))
        if abs(ll - prev_ll) < tol:
            conv = True
            break
        prev_ll = ll
    return {"posterior": T, "prevalence": float(T.mean()), "sens": se.tolist(), "spec": sp.tolist(), "iterations": it,
            "converged": conv, "loglik": prev_ll}


def dawid_skene_dichotomized(r, rule="two_below_1"):
    """H3 의 DS 판: MobiPhysio 3인 문항값(0 · 0.5 · 1)을 평가자마다 «1 미만 = 결손(1)»으로 바꿔 이진 DS 에 넣는다.
    rule 은 기록용(이진화 규칙 «평가자마다 1 미만»은 주 이분화의 평가자 단위 꼴 — external.dichotomize 의 바탕)."""
    r = np.asarray(r, float)
    v = np.where(np.isfinite(r), (r < 1).astype(int), MISSING)
    return dawid_skene_binary(v)


# ------------------------------------------------------------------ 군집 크기 표(8-3 671 · A-3)
def cluster_size_table(session, exercise=None):
    """군집 수 · 크기 최소 / 중앙 / 최대 · 변동계수(CV = SD/평균 · 모집단 SD) — 운동별과 전체(건수만 · 이름 없음)."""
    s = np.asarray(session).astype(str)

    def row(mask):
        labs, cnt = np.unique(s[mask], return_counts=True)
        if len(cnt) == 0:
            return {"K": 0}
        return {"K": int(len(cnt)), "n_units": int(cnt.sum()), "min": int(cnt.min()), "median": float(np.median(cnt)),
                "max": int(cnt.max()), "cv": float(np.std(cnt, ddof=0) / np.mean(cnt)), "eldridge_cv_below_0_23": bool(np.std(cnt) / np.mean(cnt) < 0.23)}
    out = {"all": row(np.ones(len(s), bool))}
    if exercise is not None:
        ex = np.asarray(exercise).astype(str)
        for e in sorted(set(ex.tolist())):
            out[e] = row(ex == e)
    return out
