# -*- coding: utf-8 -*-
"""F0 집계(f0_aggregate.py) · F0 재계산(f0_recompute.py)이 함께 쓰는 통계 함수 — 담당 F · 2026-11-14.

이 모듈은 파일을 읽지 않는다(자료 · 라벨 · 영상 모두). 배열을 받아 수를 돌려줄 뿐이다.
식의 출처(재설계서 v0.4):
  - Krippendorff α: 8-1(647행) «결측 없는 이진 꼴은 α = 1 − (n.. − 1)·o01 / (n0·n1) · o01 = Σ_u n1u·n0u/(m−1)».
    결측 허용 · 서열 거리는 Krippendorff 의 일치 행렬 정의(m_u 를 단위마다 쓴다)를 따른다.
  - 군집 하한: 8-2(660행) «군집 SE + t(K−1) — 수행자 쪽은 수행자 군집 부트스트랩 SE».
  - 급내상관: 일원 분산분석 추정량(고르지 않은 군집 · n0 보정) — 규칙 8 «수행자 안 라벨 급내상관»(196행)의 계산 꼴은
    설계서에 없다(이 담당의 선택 · 구현_대조표에 적음).
  - 모형 맞춤(σ · π · ρy · a): `Y_02` 의 모형(잠재 z = √ρy·b_k + √(1−ρy)·w · 평가자 = z + σε 를 √(1+σ²)·Φ⁻¹(1−π) 와 견줌)을
    해석 식으로 푼다. 3인 이진 α 의 큰 표본 값 = 1 − E[p(1−p)]/(π(1−π)) (p(z) = Φ((z − 문턱)/σ)).
"""
import hashlib
import math

import numpy as np
from scipy import special, stats

# ---------------------------------------------------------------- t 분포
def t_quantile(p, df):
    return float(stats.t.ppf(p, df))


def t_sf(x, df):
    return float(stats.t.sf(x, df))


# ---------------------------------------------------------------- 난수 — (시드, 꼬리표)마다 따로 선 흐름
def rng_for(seed, tag):
    """같은 (seed, tag) 는 언제나 같은 흐름 — 계산 차례가 바뀌어도 통계마다 결과가 같다."""
    h = int(hashlib.sha256(str(tag).encode("utf-8")).hexdigest()[:15], 16)
    return np.random.default_rng([int(seed) % (2 ** 63), h])


def multinomial_weights(rng, B, K):
    """군집(또는 단위) 다시 뽑기의 횟수 행렬 W(B×K) — Y_02 boot_weights 와 같은 꼴(정수 뽑기 → bincount)."""
    kd = rng.integers(0, K, (B, K))
    W = np.bincount((np.arange(B)[:, None] * K + kd).ravel(), minlength=B * K).reshape(B, K).astype(float)
    return W


# ---------------------------------------------------------------- Krippendorff α
def binary_unit_terms(x):
    """x: (N, R) — 1.0(양성) · 0.0(음성) · nan(결측). 단위 항 (N, 3) = [m_u, n1_u, o01_u] · 짝을 못 이루는 단위(m_u < 2)는 0."""
    x = np.asarray(x, dtype=float)
    valid = ~np.isnan(x)
    m = valid.sum(1).astype(float)
    n1 = np.where(valid, x, 0.0).sum(1)
    ok = m >= 2
    o01 = np.zeros_like(m)
    o01[ok] = n1[ok] * (m[ok] - n1[ok]) / (m[ok] - 1.0)
    return np.stack([np.where(ok, m, 0.0), np.where(ok, n1, 0.0), o01], axis=1)


def alpha_binary_from_terms(S):
    """S[..., 0] = n.. · S[..., 1] = n1 · S[..., 2] = Σ o01 → α. 기대 불일치가 0 이면 nan."""
    S = np.asarray(S, dtype=float)
    nn, n1, o01 = S[..., 0], S[..., 1], S[..., 2]
    n0 = nn - n1
    den = n0 * n1
    with np.errstate(divide="ignore", invalid="ignore"):
        a = 1.0 - (nn - 1.0) * o01 / den
    return np.where(den > 0, a, np.nan)


def alpha_binary(x):
    return float(alpha_binary_from_terms(binary_unit_terms(x).sum(0)))


def coincidence_unit_terms(cat, C):
    """cat: (N, R) 정수 범주 0..C−1 · 결측은 음수. 단위마다 일치 행렬 o_u (N, C, C).
    o_u[c, k] = n_uc·(n_uk − [c=k]) / (m_u − 1) · m_u < 2 이면 0."""
    cat = np.asarray(cat)
    N = cat.shape[0]
    cnt = np.zeros((N, C))
    for c in range(C):
        cnt[:, c] = (cat == c).sum(1)
    m = cnt.sum(1)
    ok = m >= 2
    o = np.zeros((N, C, C))
    for c in range(C):
        for k in range(C):
            pair = cnt[:, c] * (cnt[:, k] - (1.0 if c == k else 0.0))
            o[:, c, k] = np.where(ok, pair / np.where(ok, m - 1.0, 1.0), 0.0)
    return o


def _delta2(nc, metric):
    C = nc.shape[-1]
    out = np.zeros(nc.shape[:-1] + (C, C))
    for c in range(C):
        for k in range(C):
            if c == k:
                continue
            if metric == "nominal":
                out[..., c, k] = 1.0
            elif metric == "ordinal":
                lo, hi = min(c, k), max(c, k)
                s = np.zeros(nc.shape[:-1])
                for g in range(lo, hi + 1):
                    s = s + nc[..., g]
                out[..., c, k] = (s - (nc[..., c] + nc[..., k]) / 2.0) ** 2
            else:
                raise ValueError(metric)
    return out


def alpha_from_coincidence(O, metric):
    """O: (..., C, C) — 단위 일치 행렬의 합. α = 1 − (n.. − 1)·Σ o·δ² / Σ n_c·n_k·δ²."""
    O = np.asarray(O, dtype=float)
    nc = O.sum(-1)
    nn = nc.sum(-1)
    d2 = _delta2(nc, metric)
    do = (O * d2).sum((-1, -2))
    de = (nc[..., :, None] * nc[..., None, :] * d2).sum((-1, -2))
    with np.errstate(divide="ignore", invalid="ignore"):
        a = 1.0 - (nn - 1.0) * do / de
    return np.where(de > 0, a, np.nan)


def alpha_categorical(cat, C, metric):
    return float(alpha_from_coincidence(coincidence_unit_terms(cat, C).sum(0), metric))


# ---------------------------------------------------------------- 부트스트랩(영상 단위 · 수행자 군집)
def boot_alpha_binary(unit_terms, cl, K, rng, B, chunk=5000):
    """단위 항(N, 3)을 군집 cl(0..K−1)마다 더해 군집 다시 뽑기 B 번 → α_b(B,). cl 이 0..N−1 이면 영상 단위."""
    Tk = np.zeros((K, 3))
    np.add.at(Tk, cl, unit_terms)
    out = np.empty(B)
    for s in range(0, B, chunk):
        b = min(chunk, B - s)
        W = multinomial_weights(rng, b, K)
        out[s:s + b] = alpha_binary_from_terms(W @ Tk)
    return out


def boot_alpha_categorical(o_units, cl, K, rng, B, metric, chunk=2000):
    C = o_units.shape[1]
    Ok = np.zeros((K, C * C))
    np.add.at(Ok, cl, o_units.reshape(len(o_units), C * C))
    out = np.empty(B)
    for s in range(0, B, chunk):
        b = min(chunk, B - s)
        W = multinomial_weights(rng, b, K)
        out[s:s + b] = alpha_from_coincidence((W @ Ok).reshape(b, C, C), metric)
    return out


def summarize_boot(est, draws, K, level=0.975):
    """8-2 의 꼴: 하한 = 점추정 − t(level, K−1)·SE(부트스트랩 표준편차 · ddof 1). 백분위 2.5% 도 함께(기술)."""
    d = draws[np.isfinite(draws)]
    se = float(np.std(d, ddof=1)) if d.size > 1 else float("nan")
    tq = t_quantile(level, K - 1) if K > 1 else float("nan")
    return {
        "est": float(est),
        "se": se,
        "t": tq,
        "lb_t": float(est - tq * se) if math.isfinite(se) else float("nan"),
        "ub_t": float(est + tq * se) if math.isfinite(se) else float("nan"),
        "pct_2_5": float(np.percentile(d, 2.5)) if d.size else float("nan"),
        "pct_97_5": float(np.percentile(d, 97.5)) if d.size else float("nan"),
        "B": int(draws.size),
        "nan_draws": int(draws.size - d.size),
        "K": int(K),
    }


# ---------------------------------------------------------------- 급내상관(일원 분산분석 · 고르지 않은 군집)
def icc_from_cluster_stats(nk, sk, qk, W=None):
    """nk · sk · qk: 군집마다 편수 · 합 · 제곱합. W(B×K) 가 있으면 다시 뽑은 군집 수만큼 겹쳐 센다(겹친 군집은 따로 센다).
    ICC = (MSB − MSW) / (MSB + (n0 − 1)·MSW) · n0 = (N − Σ n_k²/N)/(K − 1)."""
    nk = np.asarray(nk, float); sk = np.asarray(sk, float); qk = np.asarray(qk, float)
    if W is None:
        W = np.ones((1, nk.size))
        single = True
    else:
        single = False
    mk = np.where(nk > 0, sk / np.where(nk > 0, nk, 1), 0.0)
    ssw_k = qk - nk * mk ** 2                     # 군집 안 제곱합
    Kb = W.sum(1)
    N = W @ nk
    S = W @ sk
    gm = S / N
    ssb = W @ (nk * mk ** 2) - N * gm ** 2        # Σ n_k (m_k − gm)²
    ssw = W @ ssw_k
    sum_n2 = W @ (nk ** 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        msb = ssb / (Kb - 1)
        msw = ssw / (N - Kb)
        n0 = (N - sum_n2 / N) / (Kb - 1)
        icc = (msb - msw) / (msb + (n0 - 1) * msw)
    icc = np.where(np.isfinite(icc), icc, np.nan)
    return float(icc[0]) if single else icc


def cluster_stats(y, cl, K):
    y = np.asarray(y, float)
    nk = np.bincount(cl, minlength=K).astype(float)
    sk = np.bincount(cl, weights=y, minlength=K)
    qk = np.bincount(cl, weights=y * y, minlength=K)
    return nk, sk, qk


def icc_anova(y, cl, K):
    return icc_from_cluster_stats(*cluster_stats(y, cl, K))


# ---------------------------------------------------------------- AUC 커널(모의용 · Y_02 auc_w · cidx_w 와 같은 식)
def auc_w(s, yref, fail, W):
    """짝 규칙: 실패 영상이 낀 양성–음성 짝 = 0.5(6-3 · 412행). W(B×N) 가 있으면 다시 뽑기 무게."""
    P = np.flatnonzero(yref == 1)
    Q = np.flatnonzero(yref == 0)
    if P.size == 0 or Q.size == 0:
        return np.nan if W is None else np.full(W.shape[0], np.nan)
    sp = s[P][:, None]
    sq = s[Q][None, :]
    Kp = (sp > sq).astype(float) + 0.5 * (sp == sq)
    if fail is not None:
        Kp = np.where(fail[P][:, None] | fail[Q][None, :], 0.5, Kp)
    if W is None:
        return float(Kp.mean())
    WP = W[:, P]
    WQ = W[:, Q]
    with np.errstate(divide="ignore", invalid="ignore"):
        return ((WP @ Kp) * WQ).sum(1) / (WP.sum(1) * WQ.sum(1))


def cidx_w(s, D, fail, W):
    G = D[:, None] > D[None, :]
    Kc = (s[:, None] > s[None, :]).astype(float) + 0.5 * (s[:, None] == s[None, :])
    if fail is not None:
        Kc = np.where(fail[:, None] | fail[None, :], 0.5, Kc)
    M = np.where(G, Kc, 0.0)
    Gf = G.astype(float)
    if W is None:
        g = Gf.sum()
        return float(M.sum() / g) if g > 0 else float("nan")
    with np.errstate(divide="ignore", invalid="ignore"):
        return ((W @ M) * W).sum(1) / ((W @ Gf) * W).sum(1)


# ---------------------------------------------------------------- 모형 맞춤(해석 식 · 가우스–에르미트 적분)
_GH_X, _GH_W = np.polynomial.hermite_e.hermegauss(120)
_GH_W = _GH_W / math.sqrt(2 * math.pi)            # E[f(Z)] = Σ w_i f(x_i), Z ~ N(0, 1)


def _thr(sig, pi):
    return math.sqrt(1.0 + sig * sig) * float(special.ndtri(1.0 - pi))


def rater_p(z, sig, pi):
    """한 평가자가 양성(값 < 1)이라 할 확률 — 평가자 = z + σε 가 √(1+σ²)·Φ⁻¹(1−π) 를 넘음(Y_02 의 꼴)."""
    return special.ndtr((z - _thr(sig, pi)) / sig)


def alpha3_model(sig, pi):
    """3인 이진 α 의 큰 표본 값(평가자 문턱 차 없음) = 1 − E[p(1−p)] / (π(1−π))."""
    p = rater_p(_GH_X, sig, pi)
    return float(1.0 - np.sum(_GH_W * p * (1 - p)) / (pi * (1 - pi)))


def calib_sigma(target_alpha, pi):
    """α 는 σ 에 대해 줄어든다 — 이분법. Y_02 calib_sigma(모의 20만 단위)를 해석 식으로 바꾼 것."""
    lo, hi = 1e-3, 8.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if alpha3_model(mid, pi) > target_alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def majority_rate_model(sig, pi):
    p = rater_p(_GH_X, sig, pi)
    g = 3 * p ** 2 - 2 * p ** 3
    return float(np.sum(_GH_W * g))


def calib_pi_latent(target_rate, sig):
    """다수결 양성 비율 = target 이 되는 잠재 π(σ 고정) — 단조 증가 · 이분법."""
    lo, hi = 1e-4, 1 - 1e-4
    for _ in range(80):
        mid = (lo + hi) / 2
        if majority_rate_model(sig, mid) < target_rate:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def calib_sigma_pi(target_alpha, target_rate, iters=12):
    """σ(α 에 맞춤)와 잠재 π(관찰 다수결 양성 비율에 맞춤)를 함께 — 고정점 되풀이."""
    pi = min(max(target_rate, 1e-3), 1 - 1e-3)
    sig = calib_sigma(target_alpha, pi)
    for _ in range(iters):
        pi = calib_pi_latent(target_rate, sig)
        sig = calib_sigma(target_alpha, pi)
    return sig, pi


def _cond_mean_pair(fun, rho):
    """E[f(z_i) f(z_j)] · E[f(z)] — z_i, z_j 는 상관 ρ 인 표준정규(같은 수행자). 1차원 적분 두 번."""
    sr, s1 = math.sqrt(max(rho, 0.0)), math.sqrt(max(1.0 - rho, 0.0))
    z = sr * _GH_X[:, None] + s1 * _GH_X[None, :]           # (b, w)
    G = (fun(z) * _GH_W[None, :]).sum(1)                    # E_w[f | b]
    return float(np.sum(_GH_W * G * G)), float(np.sum(_GH_W * G))


def icc_binary_label_model(rho, sig, pi):
    """3인 다수결 라벨의 수행자 안 급내상관(모형 · 군집이 무한히 클 때의 값)."""
    def g(z):
        p = rater_p(z, sig, pi)
        return 3 * p ** 2 - 2 * p ** 3
    egg, eg = _cond_mean_pair(g, rho)
    var = eg * (1 - eg)
    return (egg - eg * eg) / var if var > 0 else float("nan")


def ordinal_value_probs(z, sig, t1, t2):
    """한 평가자의 값: 1(obs ≤ t1) · 0.5(t1 < obs ≤ t2) · 0(obs > t2) — Y_02 d_one 의 꼴(obs = z + σε)."""
    p1 = special.ndtr((t1 - z) / sig)
    p_half = special.ndtr((t2 - z) / sig) - p1
    p0 = 1 - p1 - p_half
    return p1, p_half, p0


def icc_ordinal_sum_model(rho, sig, t1, t2):
    """3인 문항값 합(0~3)의 수행자 안 급내상관(모형)."""
    def mean_sum(z):
        p1, ph, _ = ordinal_value_probs(z, sig, t1, t2)
        return 3 * (p1 + 0.5 * ph)
    def var_sum_given_z(z):
        p1, ph, _ = ordinal_value_probs(z, sig, t1, t2)
        m = p1 + 0.5 * ph
        e2 = p1 + 0.25 * ph
        return 3 * (e2 - m * m)
    egg, eg = _cond_mean_pair(mean_sum, rho)
    ev = float(np.sum(_GH_W * var_sum_given_z(_GH_X)))
    cov = egg - eg * eg
    var_between = float(np.sum(_GH_W * mean_sum(_GH_X) ** 2)) - eg * eg
    tot = ev + var_between
    return cov / tot if tot > 0 else float("nan")


def calib_rho(target_icc, icc_fun, lo=0.0, hi=0.99):
    """관찰 급내상관에 맞는 잠재 ρy — 단조 증가 가정 · 이분법. 관찰값이 모형의 [0, 0.99] 범위 밖이면 끝에 붙인다."""
    f_lo, f_hi = icc_fun(lo), icc_fun(hi)
    if not math.isfinite(target_icc):
        return float("nan"), "관찰 급내상관 없음"
    if target_icc <= f_lo:
        return lo, "관찰값 ≤ 모형 하한 → ρy = %.2f 로 붙임" % lo
    if target_icc >= f_hi:
        return hi, "관찰값 ≥ 모형 상한 → ρy = %.2f 로 붙임" % hi
    for _ in range(60):
        mid = (lo + hi) / 2
        if icc_fun(mid) < target_icc:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2, "맞춤"


def sha256_file(path, n=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    d = h.hexdigest()
    return d if n is None else d[:n]


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()
