"""일치도 통계 — 직접 구현(8-1). 같은 값을 라이브러리로 다시 내는 짝은 tests/test_two_paths.py.

모든 함수는 numpy 배열 위에서 돌고, 부트스트랩이 쓰도록 «단위마다 더할 수 있는 항»(선형 항) 꼴을 함께 낸다.
"""
import numpy as np
from scipy.stats import rankdata

from .codes import NEG, POS


# ---------------------------------------------------------------- Krippendorff α
def binary_unit_terms(votes):
    """이진 명목 α 의 단위 항(N×3): [m_u, n1u, o01_u] — m_u < 2 인 단위는 0(짝을 이룰 수 없다).
    votes 는 정규 표 값(1 · 0 · 판정 불가 · 결측) — 0/1 만 짝을 이룬다(판정 불가 = 결측 · 8-7 717)."""
    v = np.asarray(votes)
    judged = (v == POS) | (v == NEG)
    m = judged.sum(1).astype(float)
    n1 = (v == POS).sum(1).astype(float)
    ok = m >= 2
    mm = np.where(ok, m, 0.0)
    nn1 = np.where(ok, n1, 0.0)
    o01 = np.where(ok, nn1 * (mm - nn1) / np.maximum(mm - 1.0, 1.0), 0.0)
    return np.stack([mm, nn1, o01], axis=-1)


def alpha_binary_from_sums(s):
    """s[..., 0] = n.. · s[..., 1] = n1 · s[..., 2] = o01 → α = 1 − (n..−1)·o01/(n0·n1)(8-1 647)."""
    s = np.asarray(s, dtype=float)
    nn, n1, o01 = s[..., 0], s[..., 1], s[..., 2]
    den = n1 * (nn - n1)
    with np.errstate(divide="ignore", invalid="ignore"):
        a = 1.0 - (nn - 1.0) * o01 / den
    return np.where(den > 0, a, np.nan)


def alpha_binary(votes):
    return float(alpha_binary_from_sums(binary_unit_terms(votes).sum(0)))


def category_counts(values, categories):
    """values(N×R, 정수 범주 값 · 그 밖의 값은 결측) → 단위 × 범주 수(N×C)."""
    v = np.asarray(values)
    return np.stack([(v == c).sum(1) for c in categories], axis=1).astype(float)


def coincidence_unit_terms(counts):
    """일반 Krippendorff α 의 단위 항: 일치 행렬 o_u(C×C)와 n_uc(C) — 모두 단위에 대해 더할 수 있다."""
    n = np.asarray(counts, dtype=float)
    m = n.sum(1)
    ok = m >= 2
    denom = np.where(ok, m - 1.0, 1.0)
    o = n[:, :, None] * n[:, None, :]
    idx = np.arange(n.shape[1])
    o[:, idx, idx] -= n                                  # o_cc = n_c(n_c − 1)/(m − 1)
    o = o / denom[:, None, None]
    o[~ok] = 0.0
    nc = np.where(ok[:, None], n, 0.0)
    return o, nc


def _delta2(nc, metric):
    """δ² 행렬(…×C×C). 명목: 다르면 1. 서열: (Σ_{g=c..k} n_g − (n_c+n_k)/2)²(Krippendorff 서열 거리)."""
    C = nc.shape[-1]
    if metric == "nominal":
        d = 1.0 - np.eye(C)
        return np.broadcast_to(d, nc.shape[:-1] + (C, C))
    if metric == "ordinal":
        cum = np.cumsum(nc, axis=-1)
        out = np.zeros(nc.shape[:-1] + (C, C))
        for c in range(C):
            for k in range(C):
                lo, hi = min(c, k), max(c, k)
                tot = cum[..., hi] - (cum[..., lo - 1] if lo > 0 else 0.0)
                out[..., c, k] = (tot - (nc[..., c] + nc[..., k]) / 2.0) ** 2
        return out
    raise ValueError(metric)


def alpha_from_coincidence(o, nc, metric="nominal"):
    """o(…×C×C) · nc(…×C) 합 → α(…). 정의되지 않으면(기대 불일치 0) nan."""
    o = np.asarray(o, dtype=float)
    nc = np.asarray(nc, dtype=float)
    nn = nc.sum(-1)
    d2 = _delta2(nc, metric)
    do = (o * d2).sum((-1, -2))
    de = (nc[..., :, None] * nc[..., None, :] * d2).sum((-1, -2))
    with np.errstate(divide="ignore", invalid="ignore"):
        a = 1.0 - (nn - 1.0) * do / de
    return np.where(de > 0, a, np.nan)


def alpha_general(values, categories, metric="nominal"):
    o, nc = coincidence_unit_terms(category_counts(values, categories))
    return float(alpha_from_coincidence(o.sum(0), nc.sum(0), metric))


# ---------------------------------------------------------------- 두 평가자 · 다수결 대 라벨
def table_counts(a, b):
    """두 이진 열(0/1 · 그 밖은 결측)의 2×2 칸 [n11, n10, n01, n00] — 둘 다 0/1 인 단위만."""
    a = np.asarray(a)
    b = np.asarray(b)
    ok = ((a == 0) | (a == 1)) & ((b == 0) | (b == 1))
    a = a[ok]
    b = b[ok]
    return np.array([np.sum((a == 1) & (b == 1)), np.sum((a == 1) & (b == 0)),
                     np.sum((a == 0) & (b == 1)), np.sum((a == 0) & (b == 0))], dtype=float)


def cell_index(a, b):
    """단위마다 칸 번호 0..3(n11 · n10 · n01 · n00) · 쓸 수 없는 단위는 −1."""
    a = np.asarray(a)
    b = np.asarray(b)
    ok = ((a == 0) | (a == 1)) & ((b == 0) | (b == 1))
    idx = np.where(a == 1, np.where(b == 1, 0, 1), np.where(b == 1, 2, 3))
    return np.where(ok, idx, -1)


def kappa_from_counts(t):
    """Cohen κ — t[..., 0:4] = n11, n10, n01, n00."""
    t = np.asarray(t, dtype=float)
    n = t.sum(-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        po = (t[..., 0] + t[..., 3]) / n
        pa = (t[..., 0] + t[..., 1]) / n
        pb = (t[..., 0] + t[..., 2]) / n
        pe = pa * pb + (1 - pa) * (1 - pb)
        k = (po - pe) / (1 - pe)
    return np.where((n > 0) & (pe < 1 - 1e-12), k, np.nan)


def cohen_kappa(a, b):
    return float(kappa_from_counts(table_counts(a, b)))


def kappa_report(t):
    """H1 보고 묶음의 칸(7-2 547): 2×2 · 두 주변 비율 · Byrt 편향 · 유병 지수 · PABAK · κ 최댓값."""
    t = np.asarray(t, dtype=float)
    n = t.sum()
    n11, n10, n01, n00 = t
    if n == 0:
        return {"n": 0}
    po = (n11 + n00) / n
    pa = (n11 + n10) / n
    pb = (n11 + n01) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    pomax = min(pa, pb) + min(1 - pa, 1 - pb)
    kmax = (pomax - pe) / (1 - pe) if pe < 1 else float("nan")
    return {
        "n": int(n), "n11": int(n11), "n10": int(n10), "n01": int(n01), "n00": int(n00),
        "p_first": pa, "p_second": pb, "po": po, "pe": pe,
        "kappa": float(kappa_from_counts(t)),
        "pabak": 2 * po - 1,
        "bias_index": (n10 - n01) / n,           # Byrt 1993 BI = (b − c)/n
        "prevalence_index": (n11 - n00) / n,     # PI = (a − d)/n
        "kappa_max": kmax,
    }


def fleiss_kappa(votes):
    """Fleiss κ — 모든 평가자가 0/1 로 판정한 단위만(같은 수의 판정이 필요하다)."""
    v = np.asarray(votes)
    judged = (v == 0) | (v == 1)
    full = judged.all(1)
    v = v[full]
    if v.shape[0] == 0:
        return float("nan"), 0
    m = v.shape[1]
    n1 = (v == 1).sum(1).astype(float)
    n0 = m - n1
    p1 = n1.sum() / (v.shape[0] * m)
    pj = np.array([1 - p1, p1])
    Pi = (n1 * (n1 - 1) + n0 * (n0 - 1)) / (m * (m - 1))
    pbar = Pi.mean()
    pe = (pj ** 2).sum()
    k = (pbar - pe) / (1 - pe) if pe < 1 else float("nan")
    return float(k), int(v.shape[0])


def specific_agreement(votes):
    """ppos · pneg(여러 평가자 꼴 — 짝마다의 특이 일치를 모음 · Uebersax):
    ppos = Σ n1u(n1u−1) / Σ n1u(m_u−1) · pneg = Σ n0u(n0u−1) / Σ n0u(m_u−1)."""
    v = np.asarray(votes)
    judged = (v == 0) | (v == 1)
    m = judged.sum(1).astype(float)
    n1 = (v == 1).sum(1).astype(float)
    n0 = m - n1
    ok = m >= 2
    with np.errstate(divide="ignore", invalid="ignore"):
        ppos = (n1 * (n1 - 1))[ok].sum() / (n1 * (m - 1))[ok].sum()
        pneg = (n0 * (n0 - 1))[ok].sum() / (n0 * (m - 1))[ok].sum()
    return float(ppos), float(pneg)


# ---------------------------------------------------------------- AUC(짝 규칙 6-3)
def auc_pair_rule(score, y, fail=None):
    """검출 실패가 낀 양성–음성 짝은 0.5(6-3 412). 성공 짝은 Mann–Whitney(동점 0.5)."""
    s = np.asarray(score, dtype=float)
    y = np.asarray(y)
    f = np.zeros(len(s), bool) if fail is None else np.asarray(fail, bool)
    pos = y == 1
    neg = y == 0
    n1, n0 = int(pos.sum()), int(neg.sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    sp = s[pos & ~f]
    sn = s[neg & ~f]
    if len(sp) and len(sn):
        r = rankdata(np.concatenate([sp, sn]))
        u = r[: len(sp)].sum() - len(sp) * (len(sp) + 1) / 2.0
    else:
        u = 0.0
    return float((u + 0.5 * (n1 * n0 - len(sp) * len(sn))) / (n1 * n0))


def auc_weighted(score, y, W):
    """재표본 AUC 를 무게(B×n · 단위가 뽑힌 횟수)로 한 번에 — 검출 실패 없는 짝 규칙(동점 0.5).
    AUC*_b = Σ_i∈양성 Σ_j∈음성 W_bi W_bj M_ij / (Σ W_b,양성 · Σ W_b,음성) · M_ij = 1[s_i > s_j] + 0.5·1[s_i = s_j].
    뽑힌 단위를 이어 붙여 auc_pair_rule 을 부른 값과 같다(Mann–Whitney 꼴 · tests/test_two_paths.py)."""
    s = np.asarray(score, dtype=float)
    y = np.asarray(y)
    W = np.asarray(W, dtype=float)
    pos, neg = y == 1, y == 0
    sp, sn = s[pos], s[neg]
    M = (sp[:, None] > sn[None, :]).astype(float) + 0.5 * (sp[:, None] == sn[None, :])
    Wp, Wn = W[:, pos], W[:, neg]
    num = np.einsum("bi,ij,bj->b", Wp, M, Wn)
    den = Wp.sum(1) * Wn.sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, num / den, np.nan)


def auc_failure_share(score, y, fail):
    """Δ 를 나누는 데 쓰는 두 몫: 실패가 낀 짝의 비율과 성공 짝만의 AUC."""
    s = np.asarray(score, dtype=float)
    y = np.asarray(y)
    f = np.asarray(fail, bool)
    n1, n0 = int((y == 1).sum()), int((y == 0).sum())
    s1, s0 = int(((y == 1) & ~f).sum()), int(((y == 0) & ~f).sum())
    share_fail_pairs = 1.0 - (s1 * s0) / (n1 * n0) if n1 and n0 else float("nan")
    succ = auc_pair_rule(s[~f], y[~f]) if s1 and s0 else float("nan")
    return share_fail_pairs, succ
