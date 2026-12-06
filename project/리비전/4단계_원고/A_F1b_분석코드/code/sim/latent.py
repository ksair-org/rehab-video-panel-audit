"""잠재 모형(6-8 · S_02 · V_05 · V_03 · B_h1_ceiling · V_v02_03 의 꼴) — 참값을 아는 가짜 패널 판정.

영상 i 의 잠재 z_i ~ N(0,1)(세션 군집 ρ: z = √ρ·η_k + √(1−ρ)·ε_i).
평가자 j 의 지각 v_ij = z_i + σ·e_ij · 양성 판정 = v_ij > thr_j.
문턱 thr_j 의 두 꼴(근거 파일마다 다르다 — 둘 다 둔다):
  tau_scale="raw"          thr_j = s·Φ⁻¹(1−π) + τ·b_j         (V_05 · S_02 — τ 가 v 척도)
  tau_scale="standardized" thr_j = s·(Φ⁻¹(1−π) + τ·b_j)       (B_panel_alpha_sim · V_03 · B_h1_ceiling — τ 가 표준화 척도)
  s = √(1+σ²) · b_j ~ N(0,1).
판정 불가(문항): mode "ambig" = |v − thr| < δ(문턱 근처에 몰림 · V_05) · "mcar" = 확률 q 로 무작위.
σ 는 목표 α 에 맞춘다: fit_at="tau"(τ 를 넣은 모집단 α · V_05 · S_02) 또는 "tau0"(τ=0 에서 · V_03 · B_panel).
"""
import math

import numpy as np
from scipy.stats import norm

POS, NEG, NA = 1, 0, -1


def alpha_binary_counts(Y):
    """Y: (..., N, m) 0/1 · 결측 −1 → 명목 이진 α(값 2개 이상 단위만 · V_05 alpha_missing 과 같은 식)."""
    Y = np.asarray(Y)
    v = Y >= 0
    mu = v.sum(-1)
    k1 = ((Y == 1) & v).sum(-1).astype(float)
    k0 = mu - k1
    ok = mu >= 2
    n1 = np.where(ok, k1, 0).sum(-1)
    n0 = np.where(ok, k0, 0).sum(-1)
    nn = n1 + n0
    with np.errstate(divide="ignore", invalid="ignore"):
        o01 = np.where(ok, k1 * k0 / np.maximum(mu - 1, 1), 0).sum(-1)
        a = 1 - (nn - 1) * o01 / (n0 * n1)
    return np.where((n0 > 0) & (n1 > 0), a, np.nan)


def cluster_sizes(rng, N, K, uneven=False, sizes=None):
    """군집 이름(N,). sizes 가 있으면 그 크기 그대로(F0 실제 크기 · 합 = N 이 아니면 비례로 맞춘다)."""
    if sizes is not None:
        s = np.asarray(sizes, float)
        s = np.maximum(1, np.round(s / s.sum() * N)).astype(int)
        while s.sum() > N:
            s[np.argmax(s)] -= 1
        while s.sum() < N:
            s[np.argmin(s)] += 1
        lab = np.repeat(np.arange(len(s)), s)
        rng.shuffle(lab)
        return lab
    if uneven:
        w = rng.gamma(1.0, 1.0, K)
        return rng.choice(K, size=N, p=w / w.sum())
    return rng.integers(0, K, N)


def latent(rng, N, cl=None, rho=0.0):
    if cl is None or rho == 0:
        return rng.standard_normal(N)
    K = int(np.max(cl)) + 1
    eta = rng.standard_normal(K)
    return math.sqrt(rho) * eta[cl] + math.sqrt(1 - rho) * rng.standard_normal(N)


def thresholds(rng, m, sigma, pi, tau, tau_scale="raw", b=None):
    s = math.sqrt(1 + sigma ** 2)
    c = norm.ppf(1 - pi)
    b = rng.standard_normal(m) if b is None else np.asarray(b, float)
    if tau_scale == "raw":
        return s * c + tau * b
    if tau_scale == "standardized":
        return s * (c + tau * b)
    raise ValueError(tau_scale)


def rate_binary(rng, z, thr, sigma, na_mode="none", na_param=0.0):
    """z(N,) · thr(m,) → 판정(N×m) 1/0/−1 과 지각 v."""
    v = z[:, None] + sigma * rng.standard_normal((len(z), len(thr)))
    Y = (v > thr[None, :]).astype(int)
    if na_mode == "ambig" and na_param > 0:
        Y[np.abs(v - thr[None, :]) < na_param] = NA
    elif na_mode == "mcar" and na_param > 0:
        Y[rng.random(Y.shape) < na_param] = NA
    return Y, v


def fit_sigma(target, pi, tau, m=5, tau_scale="raw", fit_at="tau", N=20000, draws=32, seed=1, iters=30):
    """목표 α 에 맞는 σ(이분법 · 같은 난수(z · e · b)를 모든 σ 에 써서 단조 · 같은 seed 면 같은 값).
    τ 가 있으면 패널마다 α 가 흔들리므로 draws 개 패널의 평균 α 를 목표에 맞춘다."""
    rng = np.random.default_rng(seed)
    tt = tau if fit_at == "tau" else 0.0
    Z = rng.standard_normal((draws, N))
    E = rng.standard_normal((draws, N, m))
    Bj = rng.standard_normal((draws, m))
    c = norm.ppf(1 - pi)

    def mean_alpha(sig):
        s_ = math.sqrt(1 + sig ** 2)
        thr = (s_ * c + tt * Bj) if tau_scale == "raw" else s_ * (c + tt * Bj)
        Y = (Z[:, :, None] + sig * E > thr[:, None, :]).astype(int)
        return float(np.nanmean(alpha_binary_counts(Y)))

    lo, hi = 0.01, 6.0
    for _ in range(iters):
        mid = (lo + hi) / 2
        if mean_alpha(mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def delta_for_rate(rate, sigma, pi, tau, m=5, tau_scale="raw", N=20000, draws=16, seed=2, iters=30):
    """«문턱 근처 몰림» 판정 불가 비율이 rate 가 되는 δ(같은 난수로 이분법)."""
    if rate <= 0:
        return 0.0
    rng = np.random.default_rng(seed)
    s_ = math.sqrt(1 + sigma ** 2)
    c = norm.ppf(1 - pi)
    Z = rng.standard_normal((draws, N))
    E = rng.standard_normal((draws, N, m))
    Bj = rng.standard_normal((draws, m))
    thr = (s_ * c + tau * Bj) if tau_scale == "raw" else s_ * (c + tau * Bj)
    gap = np.abs(Z[:, :, None] + sigma * E - thr[:, None, :])
    lo, hi = 0.0, 3.0
    for _ in range(iters):
        mid = (lo + hi) / 2
        if (gap < mid).mean() < rate:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def grade3(v, thr, gap):
    """세 등급(none/slight/marked): slight 이상 = v > thr · marked = v > thr + gap."""
    g = np.zeros(v.shape, int)
    g[v > thr[None, :]] = 1
    g[v > (thr + gap)[None, :]] = 2
    return g
