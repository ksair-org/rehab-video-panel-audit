"""닫힌 꼴 구간(8-2): Wilson · Newcombe 혼성 · Clopper–Pearson(n/DE) · 군집 강건 SE + t(K−1) · Mantel–Haenszel 위험 차."""
import math

import numpy as np
from scipy import stats


def z_of(one_sided_level):
    return float(stats.norm.ppf(1.0 - one_sided_level))


def t_ppf(q, df):
    return float(stats.t.ppf(q, df))


def wilson(x, n, z):
    """Wilson 점수 구간(연속성 보정 없음)."""
    if n <= 0:
        return float("nan"), float("nan")
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(max(p * (1 - p) / n + z * z / (4 * n * n), 0.0)) / den
    return c - h, c + h


def newcombe_diff(x1, n1, x2, n2, z):
    """Newcombe 1998 방법 10(혼성 점수 · 연속성 보정 없음): p1 − p2 의 (하한, 상한)."""
    l1, u1 = wilson(x1, n1, z)
    l2, u2 = wilson(x2, n2, z)
    p1, p2 = x1 / n1, x2 / n2
    d = p1 - p2
    lo = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return lo, hi


def invert_lower_to_p(lower_at_level, lo=1e-12, hi=0.5, tol=1e-12, it=200):
    """한쪽 하한 L(a) 가 0 이 되는 수준 a(7-2 543 «구간을 뒤집어 이분 탐색»). L(a) 는 a 가 클수록 커진다.
    L(0.5) ≤ 0 이면(점추정이 0 이하) p = 0.5 로 적는다(«≥ 0.5» — 기각과 무관한 값)."""
    if lower_at_level(hi) <= 0:
        return 0.5
    if lower_at_level(lo) > 0:
        return lo
    a, b = lo, hi
    for _ in range(it):
        mid = 0.5 * (a + b)
        if lower_at_level(mid) > 0:
            b = mid
        else:
            a = mid
        if b - a < tol:
            break
    return 0.5 * (a + b)


def newcombe_p(x1, n1, x2, n2):
    return invert_lower_to_p(lambda a: newcombe_diff(x1, n1, x2, n2, z_of(a))[0])


def clopper_pearson_upper(x, n, level=0.95):
    """한쪽 상한 — x · n 이 정수가 아니어도 된다(유효 표본 n/DE · 사건도 /DE · 6-4)."""
    if n <= 0:
        return float("nan")
    if x >= n:
        return 1.0
    return float(stats.beta.ppf(level, x + 1, n - x))


def crse_diff(y, g, cl, form="CR1"):
    """y(0/1) 를 집단 g(1/0) 에 회귀한 기울기 = p1 − p2 와 그 군집 강건 SE(세션 군집).
    form: CR0(보정 없음) · CR1(K/(K−1)·(N−1)/(N−2) — statsmodels 기본) · CRK(K/(K−1))."""
    y = np.asarray(y, dtype=float)
    g = np.asarray(g, dtype=float)
    cl = np.asarray(cl)
    X = np.column_stack([np.ones_like(g), g])
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    labels, inv = np.unique(cl, return_inverse=True)
    K = len(labels)
    S = np.zeros((K, 2))
    np.add.at(S, inv, X * e[:, None])
    meat = S.T @ S
    V = XtX_inv @ meat @ XtX_inv
    N = len(y)
    if form == "CR1":
        V = V * (K / (K - 1)) * ((N - 1) / (N - 2))
    elif form == "CRK":
        V = V * (K / (K - 1))
    elif form != "CR0":
        raise ValueError(form)
    return float(beta[1]), float(math.sqrt(max(V[1, 1], 0.0))), K


def se_t_lower(est, se, K, one_sided_level):
    return est - t_ppf(1 - one_sided_level, K - 1) * se


def se_t_p_greater0(est, se, K):
    """H0: θ ≤ 0 의 한쪽 p(t(K−1))."""
    if se <= 0 or not np.isfinite(se):
        return 0.0 if est > 0 else 1.0
    return float(stats.t.sf(est / se, K - 1))


def mh_risk_difference(y, g, strata):
    """층화 위험 차(Mantel–Haenszel 가중) + Sato(1989) 분산. 층 안에 두 집단이 다 있어야 그 층이 든다."""
    y = np.asarray(y, dtype=float)
    g = np.asarray(g)
    strata = np.asarray(strata)
    num = den = 0.0
    P = Q = 0.0
    used = 0
    for s in np.unique(strata):
        k = strata == s
        n1 = float((g[k] == 1).sum())
        n0 = float((g[k] == 0).sum())
        if n1 == 0 or n0 == 0:
            continue
        x1 = float(y[k & (g == 1)].sum())
        x0 = float(y[k & (g == 0)].sum())
        N = n1 + n0
        w = n1 * n0 / N
        num += w * (x1 / n1 - x0 / n0)
        den += w
        P += (n1 * n1 * x0 - n0 * n0 * x1 + n1 * n0 * (n0 - n1) / 2.0) / (N * N)
        Q += (x1 * (n0 - x0) + x0 * (n1 - x1)) / (2.0 * N)
        used += 1
    if den == 0:
        return float("nan"), float("nan"), 0
    rd = num / den
    var = (rd * P + Q) / (den * den)
    return rd, math.sqrt(max(var, 0.0)), used


def design_effect_star(theta, se, z):
    """DE* = (θ/(z·SE))² — 결론이 뒤집히는 설계 효과(8-3 674 · C_05 꼴)."""
    if se <= 0:
        return float("inf")
    return (theta / (z * se)) ** 2


def rho_star(de_star, mbar):
    return (de_star - 1.0) / (mbar - 1.0) if mbar > 1 else float("nan")
