"""부트스트랩(8-2 · 8-3) — 영상 단위 · 세션 군집 · 영상 × 평가자 두 방향.

선형 항(단위마다 더하는 통계)은 무게 행렬(B × N, 다항 표집)과 곱해 한 번에 낸다.
군집 쪽 구간의 꼴은 «percentile»(백분위) 또는 «se_t»(군집 부트스트랩 SE + t(K−1)) — 8-3 672 전환 규칙의 결과(설정 cluster_form).
"""
import numpy as np

from . import intervals


def unit_weights(rng, n, B):
    return rng.multinomial(n, np.full(n, 1.0 / n), size=B)


def cluster_sums(terms, cl):
    """단위 항(N×p) → 군집 합(K×p) · 군집 이름(정렬)."""
    labels, inv = np.unique(np.asarray(cl).astype(str), return_inverse=True)
    S = np.zeros((len(labels),) + terms.shape[1:])
    np.add.at(S, inv, terms)
    return S, labels


def boot_linear(terms, rng, B, cl=None):
    """선형 항의 재표본 합(B×p). cl 이 있으면 군집을 다시 뽑는다."""
    T = np.asarray(terms, dtype=float)
    if cl is not None:
        T, _ = cluster_sums(T, cl)
    W = unit_weights(rng, T.shape[0], B).astype(float)
    flat = T.reshape(T.shape[0], -1)
    return (W @ flat).reshape((B,) + T.shape[1:])


def summarize(point, draws, form="percentile", K=None, level=0.95):
    """두쪽 level 구간 · 꼴(백분위 / SE + t(K−1)) · 정의되지 않은 재표본 수."""
    d = np.asarray(draws, dtype=float)
    good = d[np.isfinite(d)]
    a = (1 - level) / 2
    out = {"point": float(point), "B": int(d.size), "n_undefined": int(d.size - good.size), "form": form}
    if good.size < 2 or not np.isfinite(point):
        out.update(lo=float("nan"), hi=float("nan"), se=float("nan"))
        return out
    se = float(np.std(good, ddof=1))
    out["se"] = se
    if form == "percentile":
        lo, hi = np.percentile(good, [100 * a, 100 * (1 - a)])
    elif form == "se_t":
        if K is None or K < 2:
            raise ValueError("se_t 꼴은 군집 수 K 가 필요하다")
        t = intervals.t_ppf(1 - a, K - 1)
        lo, hi = point - t * se, point + t * se
    else:
        raise ValueError(form)
    out.update(lo=float(lo), hi=float(hi))
    if K is not None:
        out["K"] = int(K)
    return out


def one_sided_upper(point, draws, a, form="percentile", K=None):
    d = np.asarray(draws, dtype=float)
    good = d[np.isfinite(d)]
    if good.size < 2 or not np.isfinite(point):
        return float("nan")
    if form == "percentile":
        return float(np.percentile(good, 100 * (1 - a)))
    se = float(np.std(good, ddof=1))
    return float(point + intervals.t_ppf(1 - a, K - 1) * se)


def p_upper_below(draws, boundary, point=None, form="percentile", K=None):
    """H0: θ ≥ boundary 의 p(7-2 542): 백분위 꼴은 (1 + #{θ*_b ≥ boundary}) / (B + 1)(정의되지 않은 재표본은 ≥ 쪽으로 센다 — 보수 · 모호 M-29),
    se_t 꼴은 t(K−1) 의 아래쪽 꼬리 확률 P(T ≤ (θ̂ − boundary)/SE)."""
    d = np.asarray(draws, dtype=float)
    if form == "percentile":
        hit = int(np.sum(~np.isfinite(d)) + np.sum(d[np.isfinite(d)] >= boundary))
        return (1 + hit) / (d.size + 1)
    good = d[np.isfinite(d)]
    se = float(np.std(good, ddof=1)) if good.size > 1 else float("nan")
    if not np.isfinite(se) or se <= 0 or point is None or not np.isfinite(point):
        return 1.0
    from scipy import stats
    return float(stats.t.cdf((point - boundary) / se, K - 1))


def two_way_indices(rng, n_units, n_raters, B):
    """영상 × 평가자 두 방향(8-2 662): 단위와 평가자를 함께 다시 뽑는 첨자(B×N · B×R)."""
    U = rng.integers(0, n_units, size=(B, n_units))
    R = rng.integers(0, n_raters, size=(B, n_raters))
    return U, R
