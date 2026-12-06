"""외부 시험(U5): H3 사전 지정 추정 · G-R(2-2 123 · 7-1 507 · 7-2 544 · 7-3 584–588 · 8-4 H3 칸).

입력 = `H3_봉인출력.csv`(입력_규격 2-5) — **봉인: 시험 자료는 이 담당이 열지 않는다(모의 표로만 시험)**.
칸: performer · video_key · r1 · r2 · r3(끝점 문항값 0/0.5/1) · score_ref · score_dep · fail_ref · fail_dep · condition.
주 이분화 = 3인 가운데 2인 이상이 문항값 1 미만 → 결손(1) · 민감도 «1명 이상» · 엄한 쪽 «2인 이상이 0»(2차 기술).
Δ = AUC(참조) − AUC(배포)(짝 규칙) · 한쪽 97.5% 구간 = Δ − t₀.₉₇₅(K−1)·SE(수행자 군집 부트스트랩 SE · K = 실제 수행자 수).
E1 = 하한 > 0 이고 완전 사례 판의 하한 > 0(E1a) · 하한 > 0 · 완전 사례 ≤ 0 → E1b · E2 = 상한 < δ 0.10 · E3 = 그 밖.
G-R = 참조 AUC 의 같은 꼴 하한 > 0.5 — 아니면 XR(E 문장을 쓰지 않는다).
"""
import numpy as np

from . import agreement as ag
from . import intervals as iv
from .seeds import stream


def dichotomize(r, rule="two_below_1"):
    r = np.asarray(r, float)
    if rule == "two_below_1":
        return ((r < 1).sum(1) >= 2).astype(int)
    if rule == "one_below_1":
        return ((r < 1).sum(1) >= 1).astype(int)
    if rule == "two_zero":
        return ((r == 0).sum(1) >= 2).astype(int)
    raise ValueError(rule)


def _aucs(sr, sd, y, fr, fd, mode):
    if mode == "complete":
        ok = ~(fr | fd)
        return ag.auc_pair_rule(sr[ok], y[ok]), ag.auc_pair_rule(sd[ok], y[ok])
    if mode == "adverse":
        # 실패한 양성 = 최솟값 · 실패한 음성 = 최댓값
        lo = min(np.nanmin(sr), np.nanmin(sd)) - 1
        hi = max(np.nanmax(sr), np.nanmax(sd)) + 1
        ar = np.where(fr, np.where(y == 1, lo, hi), sr)
        ad = np.where(fd, np.where(y == 1, lo, hi), sd)
        return ag.auc_pair_rule(ar, y), ag.auc_pair_rule(ad, y)
    return ag.auc_pair_rule(np.where(fr, 0, sr), y, fr), ag.auc_pair_rule(np.where(fd, 0, sd), y, fd)


def h3(rows, cfg, seed, B, K_given=None, mode="pair_rule", dichotomy="two_below_1", tag="H3"):
    perf = np.array([r["performer"] for r in rows])
    rr = np.array([[r["r1"], r["r2"], r["r3"]] for r in rows], float)
    y = dichotomize(rr, dichotomy)
    sr = np.array([np.nan if r["fail_ref"] else r["score_ref"] for r in rows], float)
    sd = np.array([np.nan if r["fail_dep"] else r["score_dep"] for r in rows], float)
    fr = np.array([bool(r["fail_ref"]) for r in rows])
    fd = np.array([bool(r["fail_dep"]) for r in rows])
    a_r, a_d = _aucs(sr, sd, y, fr, fd, mode)
    d0 = a_r - a_d
    labs = np.unique(perf.astype(str))
    K = len(labs) if K_given is None else int(K_given)
    byp = {p: np.flatnonzero(perf.astype(str) == p) for p in labs}
    rng = stream(seed, "boot", tag, mode, dichotomy)
    dd = np.empty(B)
    ar = np.empty(B)
    for b in range(B):
        pick = rng.integers(0, len(labs), len(labs))
        idx = np.concatenate([byp[labs[k]] for k in pick])
        x, z = _aucs(sr[idx], sd[idx], y[idx], fr[idx], fd[idx], mode)
        dd[b], ar[b] = x - z, x
    se = float(np.nanstd(dd, ddof=1))
    se_r = float(np.nanstd(ar, ddof=1))
    t = iv.t_ppf(0.975, K - 1)
    lo, hi = d0 - t * se, d0 + t * se
    mdd = (iv.t_ppf(0.975, K - 1) + iv.t_ppf(float(cfg.k["mdd_power"]), K - 1)) * se
    return {"mode": mode, "dichotomy": dichotomy, "auc_ref": a_r, "auc_dep": a_d, "delta": d0, "se": se, "K": K, "t975": t,
            "lower": lo, "upper": hi, "mdd": mdd, "n_pos": int(y.sum()), "n_neg": int((1 - y).sum()),
            "fails_ref": int(fr.sum()), "fails_dep": int(fd.sum()),
            "gr_lower": a_r - t * se_r, "gr_pass": bool(a_r - t * se_r > 0.5)}


def h3_cell(main, complete, cfg, gm_pass=True):
    if not gm_pass:
        return {"cell": "X3", "sentences": ["X3"]}
    if not main["gr_pass"]:
        return {"cell": "XR", "sentences": ["XR"]}
    delta_e2 = float(cfg.k["delta_e2"])
    if main["lower"] > 0:
        if complete["lower"] > 0:
            return {"cell": "E1", "sentences": ["EM", "E1a", "EP"]}
        return {"cell": "E1", "sentences": ["EM", "E1b", "EP"], "alt": "E1b"}
    if main["upper"] < delta_e2:
        return {"cell": "E2", "sentences": ["EM", "E2", "EP"]}
    return {"cell": "E3", "sentences": ["EM", "E3", "EP"]}


def h3_state(main, columns, complete):
    """H3 세 상태(7-2 553 끝 · F-07): 칸에서 방향이 같고 완전 사례 판에서도 결론이 같으면 held · 방향이 하나라도 뒤집히면 reference-dependent · 그 밖 inconclusive."""
    dir0 = main["delta"] > 0
    if any((c["delta"] > 0) != dir0 for c in columns):
        return "reference-dependent"
    concl = main["lower"] > 0
    if (complete["lower"] > 0) == concl:
        return "held"
    return "inconclusive"
