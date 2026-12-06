#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F0 재계산 — 재설계서 v0.4 3-2 규칙 9(197행) · 590행(G-R 을 함께 건 판) · 752행(보정 통과 확률). 담당 F · 2026-11-14.

읽는 것: f0_aggregate.py 의 결과 JSON(집계만) · rules.json. 라벨 CSV · 영상은 읽지 않는다.
하는 것: 실제 n · K · 수행자당 편수 · 양성 비율 π · 수행자 안 라벨 급내상관으로 `Y_02`/`Y_08`(C · D) · `p7_14`(G-M R3 꼴) ·
  `Y_09`(G-R) · `Y_X01`(E 칸) · `S_02`(보정) 의 모형을 같은 시드로 다시 돌려 최소 검출 차 · 구간 폭 · E 칸 확률(사전 A · B) ·
  G-R 을 함께 건 E 칸 · 보정 통과 확률(지금 규칙 · 1바퀴 기본)을 낸다.
모형(Y_02 와 같음): z = √ρy·b_k + √(1−ρy)·w · 참 결손 y = 1[z > Φ⁻¹(1−π)] · 참조 라벨 = 3인 다수결(z + σε > √(1+σ²)Φ⁻¹(1−π)) ·
  점수 s = μ·y + c_k + e(VC 0.25 · e 상관 0.5) · μ = √(2+2VC)·Φ⁻¹(AUC) · 짝 규칙(배포 쪽 실패가 낀 짝 0.5) ·
  판정 = 수행자 군집 부트스트랩 SE + t(0.975, K−1).
맞춤(F0 입력 → 모형 모수 · 이 담당의 해석 — 구현_대조표):
  σ · 잠재 π: 3인 잡음 α 칸(0.45 · 0.60 · 관찰 α)과 관찰 다수결 양성 비율에 함께 맞춤(해석 식).
  ρy: 관찰 수행자 안 급내상관(이진 주 라벨 → C · 순서형 합 → D)을 모형 급내상관의 역으로.
  D 의 둘째 문턱: 관찰 평가자 값에서 «1 미만 가운데 0 의 몫»(Y_02 는 0.5 가정).
실행: ~/.venvs/f1b-analysis/bin/python -I f0_recompute.py --agg <f0_aggregate_결과.json> --out <폴더>
종료 코드: 0 끝 · 2 입력 오류 · 3 끝점 문항 없음(X3 — --item 으로 참고 재계산만)
"""
import argparse
import datetime
import json
import math
import os
import platform
import sys
import time

import numpy as np
import scipy
from scipy import special

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import f0_stats as S  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))
PHI_INV = special.ndtri


def val(node):
    return node["값"] if isinstance(node, dict) and "값" in node else node


# ====================================================================== C 모형(이진 끝점 · Y_02 h3_one)
def mu_for(auc, VC):
    return math.sqrt(2 + 2 * VC) * float(PHI_INV(auc))


def c_cell(rng, sizes, pi, sig, rho, ref, delta, fail_rate, R, B, VC, RHO_E, tq, delta_e2):
    """한 칸(참조 AUC · Δ · 실패율)을 R 번. 반복마다 Δ(짝 규칙) · 완전 사례 Δ_cc · 참조 AUC(G-R)를 같은 부트스트랩 무게로 낸다."""
    sizes = np.asarray(sizes, int)
    K = sizes.size
    cl = np.repeat(np.arange(K), sizes)
    N = cl.size
    thr = float(PHI_INV(1 - pi))
    mu_r, mu_d = mu_for(ref, VC), mu_for(ref - delta, VC)
    sr, s1 = math.sqrt(rho), math.sqrt(1 - rho)
    rec = np.full((R, 8), np.nan)    # est, se, est_cc, se_cc, gr_est, gr_se, pos, fail_pair_share
    for r in range(R):
        z = sr * rng.standard_normal(K)[cl] + s1 * rng.standard_normal(N)
        y = (z > thr).astype(float)
        if sig is None:
            yref = y.astype(int)
        else:
            v = (z[:, None] + sig * rng.standard_normal((N, 3))) > math.sqrt(1 + sig * sig) * thr
            yref = (v.sum(1) >= 2).astype(int)
        c = math.sqrt(VC) * rng.standard_normal(K)[cl]
        e1 = rng.standard_normal(N)
        e2 = RHO_E * e1 + math.sqrt(1 - RHO_E ** 2) * rng.standard_normal(N)
        s_ref = mu_r * y + c + e1
        s_dep = mu_d * y + c + e2
        fail = (rng.random(N) < fail_rate) if fail_rate > 0 else None
        W = S.multinomial_weights(rng, B, K)[:, cl]
        ar_b = S.auc_w(s_ref, yref, None, W)
        ad_b = S.auc_w(s_dep, yref, fail, W)
        db = ar_b - ad_b
        db = db[np.isfinite(db)]
        ar = S.auc_w(s_ref, yref, None, None)
        ad = S.auc_w(s_dep, yref, fail, None)
        rec[r, 0] = ar - ad
        rec[r, 1] = float(db.std(ddof=1)) if db.size > 1 else np.nan
        g = ar_b[np.isfinite(ar_b)]
        rec[r, 4] = ar
        rec[r, 5] = float(g.std(ddof=1)) if g.size > 1 else np.nan
        rec[r, 6] = yref.sum()
        if fail is not None:
            ok = ~fail
            Wc = W[:, ok]
            dc = S.auc_w(s_ref[ok], yref[ok], None, Wc) - S.auc_w(s_dep[ok], yref[ok], None, Wc)
            dc = dc[np.isfinite(dc)]
            rec[r, 2] = S.auc_w(s_ref[ok], yref[ok], None, None) - S.auc_w(s_dep[ok], yref[ok], None, None)
            rec[r, 3] = float(dc.std(ddof=1)) if dc.size > 1 else np.nan
            n1, n0 = int((yref == 1).sum()), int((yref == 0).sum())
            s1_, s0_ = int(((yref == 1) & ok).sum()), int(((yref == 0) & ok).sum())
            rec[r, 7] = 1.0 - (s1_ * s0_) / (n1 * n0) if n1 and n0 else np.nan
        else:
            rec[r, 2], rec[r, 3], rec[r, 7] = rec[r, 0], rec[r, 1], 0.0
    est, se, ecc, scc, gre, grs = rec[:, 0], rec[:, 1], rec[:, 2], rec[:, 3], rec[:, 4], rec[:, 5]
    with np.errstate(invalid="ignore"):
        lb = est - tq * se
        ub = est + tq * se
        lbc = ecc - tq * scc
        e1p = (se > 0) & (lb > 0)
        e1 = e1p & (scc > 0) & (lbc > 0)
        e2 = (~e1p) & (ub < delta_e2)
        e3 = ~(e1 | e2)
        x2a05 = (~e1p) & (ub < 0.05)
        gr_fail = ~((grs > 0) & (gre - tq * grs > 0.5))
    ok = ~gr_fail
    f = lambda m: float(np.mean(m))
    return {"R": R, "B": B, "E1": f(e1), "E1_pair_only": f(e1p), "E2": f(e2), "E3": f(e3), "X2a_delta0.05": f(x2a05),
            "GR_fail": f(gr_fail), "E1_and_GRok": f(e1 & ok), "E2_and_GRok": f(e2 & ok), "E3_and_GRok": f(e3 & ok),
            "mean_est": float(np.nanmean(est)), "mean_se": float(np.nanmean(se)), "mean_est_cc": float(np.nanmean(ecc)),
            "mean_pos": float(np.nanmean(rec[:, 6])), "mean_fail_pair_share": float(np.nanmean(rec[:, 7])),
            "mean_ref_auc": float(np.nanmean(gre)), "nan_se": int(np.sum(~np.isfinite(se)))}


# ====================================================================== D 모형(연속 심각도 · Y_02 d_one)
def calib_a(target, pi, VC, seed, cache, N=400000):
    key = (round(target, 6), round(pi, 6))
    if key in cache:
        return cache[key]
    if target <= 0.5:
        cache[key] = 0.0
        return 0.0
    rng = S.rng_for(seed, "calib_a|N=%d" % N)          # 같은 표본(공통 난수) — 결정적
    ZC = rng.standard_normal(N)
    CC = math.sqrt(VC) * rng.standard_normal(N)
    EC = rng.standard_normal(N)
    y = ZC > float(PHI_INV(1 - pi))
    P = int(y.sum())
    lo, hi = 0.0, 12.0
    for _ in range(36):
        a = (lo + hi) / 2
        s = a * ZC + CC + EC
        order = np.argsort(s, kind="stable")
        rk = np.empty(N)
        rk[order] = np.arange(1, N + 1)
        auc = (rk[y].sum() - P * (P + 1) / 2) / (P * (N - P))
        if auc < target:
            lo = a
        else:
            hi = a
    cache[key] = (lo + hi) / 2
    return cache[key]


def d_cell(rng, sizes, pi, sig, rho, a_ref, a_dep, R, B, VC, RHO_E, tq, r0):
    sizes = np.asarray(sizes, int)
    K = sizes.size
    cl = np.repeat(np.arange(K), sizes)
    N = cl.size
    sg = 0.0 if sig is None else sig
    t1 = math.sqrt(1 + sg ** 2) * float(PHI_INV(1 - pi))
    t2 = math.sqrt(1 + sg ** 2) * float(PHI_INV(1 - pi * r0)) if r0 > 0 else np.inf
    sr, s1 = math.sqrt(rho), math.sqrt(1 - rho)
    hit = {"binary_AUC": 0, "ordinal_C": 0}
    est_sum = {"binary_AUC": 0.0, "ordinal_C": 0.0}
    se_sum = {"binary_AUC": 0.0, "ordinal_C": 0.0}
    for _ in range(R):
        z = sr * rng.standard_normal(K)[cl] + s1 * rng.standard_normal(N)
        obs = z[:, None] + sg * rng.standard_normal((N, 3))
        v = np.where(obs <= t1, 1.0, np.where(obs <= t2, 0.5, 0.0))
        ybin = ((v < 1).sum(1) >= 2).astype(int)
        D = 3 - v.sum(1)
        c = math.sqrt(VC) * rng.standard_normal(K)[cl]
        e1 = rng.standard_normal(N)
        e2 = RHO_E * e1 + math.sqrt(1 - RHO_E ** 2) * rng.standard_normal(N)
        s_ref = a_ref * z + c + e1
        s_dep = a_dep * z + c + e2
        W = S.multinomial_weights(rng, B, K)[:, cl]
        for name, fn in (("binary_AUC", lambda s, w: S.auc_w(s, ybin, None, w)), ("ordinal_C", lambda s, w: S.cidx_w(s, D, None, w))):
            db = fn(s_ref, W) - fn(s_dep, W)
            db = db[np.isfinite(db)]
            est = fn(s_ref, None) - fn(s_dep, None)
            se = float(db.std(ddof=1)) if db.size > 1 else float("nan")
            hit[name] += bool(se > 0 and est / se > tq)
            est_sum[name] += est if math.isfinite(est) else 0.0
            se_sum[name] += se if math.isfinite(se) else 0.0
    return {k: {"E1": hit[k] / R, "mean_est": est_sum[k] / R, "mean_se": se_sum[k] / R} for k in hit} | {"R": R, "B": B, "t2_inf": bool(not np.isfinite(t2))}


# ====================================================================== G-M 모형(p7_14 R3 꼴)
def gm_cell(rng, sizes, pi, sig, rho, R, B, tq, amin=0.40, pmin=30, nmin=30):
    sizes = np.asarray(sizes, int)
    K = sizes.size
    cl = np.repeat(np.arange(K), sizes)
    N = cl.size
    thr = math.sqrt(1 + sig ** 2) * float(PHI_INV(1 - pi))
    sr, s1 = math.sqrt(rho), math.sqrt(1 - rho)
    ok = cnt = 0
    al = []
    for _ in range(R):
        z = sr * rng.standard_normal(K)[cl] + s1 * rng.standard_normal(N)
        v = (z[:, None] + sig * rng.standard_normal((N, 3))) > thr
        n1 = v.sum(1).astype(float)
        P = int((n1 >= 2).sum())
        c_ok = P >= pmin and N - P >= nmin
        terms = np.stack([np.full(N, 3.0), n1, n1 * (3 - n1) / 2.0], 1)
        est = float(S.alpha_binary_from_terms(terms.sum(0)))
        b = S.boot_alpha_binary(terms, cl, K, rng, B)
        b = b[np.isfinite(b)]
        se = float(b.std(ddof=1)) if b.size > 1 else float("nan")
        lb = est - tq * se
        cnt += c_ok
        ok += bool(c_ok and math.isfinite(lb) and lb >= amin)
        if math.isfinite(est):
            al.append(est)
    return {"pass": ok / R, "count_ok": cnt / R, "alpha_mean": float(np.mean(al)) if al else None, "R": R, "B": B}


# ====================================================================== 보정(S_02 2절 · 지금 규칙)
def gen_votes(rng, n_units, m, sigma, tau, pi):
    z = rng.standard_normal(n_units)
    t0 = math.sqrt(1 + sigma ** 2) * float(PHI_INV(1 - pi))
    thr = t0 + tau * rng.standard_normal(m)
    return (z[:, None] + sigma * rng.standard_normal((n_units, m))) > thr[None, :]


def calib_sigma_tau(target, pi, tau, seed, N=30000, m=7, draws=8):
    """S_02 calibrate_sigma 와 같은 식(모의 · 7명 · 문턱 차 τ 포함 평균). 공통 난수로 결정적."""
    lo, hi = 0.01, 4.0
    for it in range(24):
        mid = (lo + hi) / 2
        rng = S.rng_for(seed, "calsig|pi=%.3f|tau=%.3f" % (pi, tau))
        a = np.mean([S.alpha_binary(gen_votes(rng, N, m, mid, tau, pi).astype(float)) for _ in range(draws)])
        if a > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cal_round_old(rng, n_units, m, sigma, pi, tau, items=6):
    """S_02 cal_round(옛 규칙): 문항 6개를 쌓은 α ≥ 0.40 · 모든 평가자의 양성 비율이 패널 중앙값 ±0.20."""
    rows, rates = [], []
    for _ in range(items):
        y = gen_votes(rng, n_units, m, sigma, tau, pi)
        rows.append(y.astype(float))
        rates.append(y.mean(0))
    a = S.alpha_binary(np.concatenate(rows))
    r = np.mean(rates, 0)
    return (a >= 0.40) and bool(np.all(np.abs(r - np.median(r)) <= 0.20))


def cal_round_new(rng, m, sigma, pi, tau, u, u_sd, arm_units=6, knee_units=6, arm_items=3, knee_items=4, amin=0.40, band=0.20, level="unit"):
    """지금 규칙(308행): 팔 G-J · E0a · E0c / 무릎 G-J · E0a · E0b · E0d 를 쌓은 α ≥ 0.40 이고 모든 평가자의 양성 비율과
    판정 불가 비율이 각각 패널 중앙값 ±0.20. 판정 불가(설계 가정 — 설계서에 단위가 없다):
      level="unit" = 평가자가 단위(영상) 전체를 판정 불가로 둠(그 단위의 문항 값 결측 · 비율 = 12 단위 가운데)
      level="item" = 평가자가 (단위 × 문항)마다 따로 판정 불가로 둠(비율 = 42 칸 가운데)."""
    n_units = arm_units + knee_units
    ur = np.clip(u + u_sd * rng.standard_normal(m), 0.0, 0.95) if u_sd > 0 else np.full(m, u)
    unj = rng.random((n_units, m)) < ur[None, :] if level == "unit" else None
    rows, unj_rows = [], []
    for units, items, off in ((arm_units, arm_items, 0), (knee_units, knee_items, arm_units)):
        for _ in range(items):
            y = gen_votes(rng, units, m, sigma, tau, pi).astype(float)
            if level == "unit":
                y[unj[off:off + units]] = np.nan
            else:
                ui = rng.random((units, m)) < ur[None, :]
                y[ui] = np.nan
                unj_rows.append(ui)
            rows.append(y)
    X = np.concatenate(rows)
    a = S.alpha_binary(X)
    judged = (~np.isnan(X)).sum(0)
    pos = np.where(judged > 0, np.nansum(X, 0) / np.maximum(judged, 1), np.nan)   # 평가자마다 판정한 값 가운데 양성 비율
    ur_obs = unj.mean(0) if level == "unit" else np.concatenate(unj_rows).mean(0)
    a_ok = bool(np.isfinite(a) and a >= amin)
    pos_ok = bool(np.all(np.isfinite(pos)) and np.all(np.abs(pos - np.nanmedian(pos)) <= band))
    unj_ok = bool(np.all(np.abs(ur_obs - np.median(ur_obs)) <= band))
    return a_ok and pos_ok and unj_ok, a_ok, pos_ok, unj_ok


# ====================================================================== 보조
def mdd_from_grid(deltas, power, target=0.80):
    """검정력(E1 확률)이 target 에 처음 닿는 Δ — 격자 사이는 선형 보간. 닿지 않으면 None."""
    for i, (d, p) in enumerate(zip(deltas, power)):
        if p >= target:
            if i == 0:
                return d
            d0, p0 = deltas[i - 1], power[i - 1]
            return d0 + (target - p0) * (d - d0) / (p - p0) if p > p0 else d
    return None


def delta_grid(ref, step):
    top = round(ref - 0.5, 10)
    n = int(math.floor(top / step + 1e-9))
    return [round(k * step, 10) for k in range(n + 1)]


def prior_weighted(cells, prior, key):
    return sum(float(w) * cells[float(d)][key] for d, w in prior.items())


# ====================================================================== 본 실행
def branch_inputs(agg, bk, item):
    b = agg["branches"][bk]
    ts = agg["test_sets"][bk]
    r = b["endpoint_candidates"][item]
    rp = r["rating_props"]
    lt1 = (rp["p0"] or 0) + (rp["p_half"] or 0)
    return {"이름": b["이름"], "n": b["n"], "K": b["K"], "sizes": ts["sizes_desc"], "pi_obs": r["pi_main_label"],
            "alpha_obs": r["alpha_lt1"]["cluster"]["est"], "icc_binary_obs": r["icc_binary_main"]["est"],
            "icc_ordinal_obs": r["icc_ordinal_sum"]["est"], "rating_props": rp,
            "r0_obs": (rp["p0"] / lt1) if lt1 > 0 else None, "pos": r["dichotomy_main"]["pos"], "neg": r["dichotomy_main"]["neg"],
            "GM_observed": b["GM"][item]["pass"], "GM_lb_observed": b["GM"][item]["lb"]}


def fit_cell(inp, alpha_target):
    sig, pi_lat = S.calib_sigma_pi(alpha_target, inp["pi_obs"])
    thr_note = {}
    icc_b = inp["icc_binary_obs"]
    if icc_b is None or not math.isfinite(icc_b):
        rho_c, note_c = 0.0, "관찰 이진 급내상관 없음 → ρy 0"
    else:
        rho_c, note_c = S.calib_rho(icc_b, lambda rr: S.icc_binary_label_model(rr, sig, pi_lat))
    r0 = inp["r0_obs"] if inp["r0_obs"] is not None else 0.5
    t1 = math.sqrt(1 + sig ** 2) * float(PHI_INV(1 - pi_lat))
    t2 = math.sqrt(1 + sig ** 2) * float(PHI_INV(1 - pi_lat * r0)) if r0 > 0 else np.inf
    icc_o = inp["icc_ordinal_obs"]
    if icc_o is None or not math.isfinite(icc_o):
        rho_d, note_d = 0.0, "관찰 순서형 급내상관 없음 → ρy 0"
    else:
        rho_d, note_d = S.calib_rho(icc_o, lambda rr: S.icc_ordinal_sum_model(rr, sig, t1, t2))
    thr_note.update({"t1": t1, "t2": (t2 if np.isfinite(t2) else "inf")})
    return {"alpha_cell": alpha_target, "sigma": sig, "pi_latent": pi_lat, "model_majority_rate": S.majority_rate_model(sig, pi_lat),
            "model_alpha": S.alpha3_model(sig, pi_lat), "rho_C": rho_c, "rho_C_note": note_c,
            "model_icc_binary_at_rho": S.icc_binary_label_model(rho_c, sig, pi_lat), "rho_D": rho_d, "rho_D_note": note_d,
            "r0": r0, "thresholds_D": thr_note}


def run(a):
    t0 = time.time()
    rules_raw = open(a.rules, "rb").read()
    rules = json.loads(rules_raw.decode("utf-8"))
    agg_raw = open(a.agg, "rb").read()
    agg = json.loads(agg_raw.decode("utf-8"))
    rc = rules["recompute"]
    if agg.get("head", {}).get("mode") != "full":
        print("멈춤: 집계 JSON 이 full 모드가 아니다(names-only 결과로는 재계산할 수 없다)", file=sys.stderr)
        return 2
    item = agg["endpoint_selection"]["endpoint_item"]
    reference_only = False
    if item is None:
        if not a.item:
            print("멈춤(종료 3): G-M 이 문항 5–7 모두 실패(X3) — H3 은 2차 기술이다. 참고 재계산은 --item 으로 문항을 골라 돌린다.", file=sys.stderr)
            return 3
        item, reference_only = str(a.item), True
    elif a.item and str(a.item) != item:
        print("멈춤: --item 이 집계의 끝점 문항과 다르다(끝점은 규칙 4 로 정해진다)", file=sys.stderr)
        return 2
    seeds = rc["seeds"]
    VC, RHO_E = rc["model_constants"]["VC"], rc["model_constants"]["RHO_E"]
    R = a.reps or int(val(rc["reps"]))
    B = a.B or int(val(rc["inner_bootstrap_B"]))
    refs = [float(x) for x in val(rc["ref_auc"])]
    alphas = [float(x) for x in val(rc["noise_alpha"])]
    eds = [float(x) for x in val(rc["e_cell_deltas"])]
    step = float(val(rc["mdd_delta_step"]))
    pw = float(val(rc["mdd_power"]))
    dE2 = float(val(rc["delta_E2"]))
    fails = [float(x) for x in val(rc["fail_rates"])]
    priors = {k: {float(d): float(w) for d, w in val(v).items()} for k, v in rc["priors"].items()}
    branches = a.branches.split(",")
    out = {"head": {"만든 것": "f0_recompute.py — F0 재계산(규칙 9 · 590행 · 752행)", "센 시각": datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST"),
                    "agg_sha256": S.sha256_bytes(agg_raw), "agg_head": {k: agg["head"].get(k) for k in ("rules_sha256", "labels_sha256", "seed", "센 시각", "fake_input")},
                    "rules_sha256": S.sha256_bytes(rules_raw),
                    "script_sha256": {"f0_recompute.py": S.sha256_file(os.path.abspath(__file__)), "f0_stats.py": S.sha256_file(os.path.join(HERE, "f0_stats.py"))},
                    "seeds": seeds, "R": R, "B": B, "endpoint_item": item, "reference_only": reference_only,
                    "e01_definition_branch": agg["endpoint_selection"].get("e01_definition_branch"),
                    "env": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__}},
           "branches": {}}
    if out["head"]["e01_definition_branch"] == "②":
        out["head"]["note"] = "E01 정의 갈래 ② — 외부 시험을 하지 않는다(189행). 이 재계산은 참고다."
    acache = {}
    for bk in branches:
        inp = branch_inputs(agg, bk, item)
        K = int(inp["K"])
        tq = S.t_quantile(0.975, K - 1)
        t80 = S.t_quantile(0.80, K - 1)
        BR = {"inputs": inp, "t0975": tq, "t080": t80, "cells": {}}
        pi_obs = inp["pi_obs"]
        if pi_obs is None or not (0 < pi_obs < 1):
            BR["skipped"] = "관찰 양성 비율이 0 또는 1 — 모형을 맞출 수 없다"
            out["branches"][bk] = BR
            continue
        acells = [("α %.2f" % x, x) for x in alphas]
        ao = inp["alpha_obs"]
        if a.with_observed_alpha and ao is not None and 0.05 < ao < 0.98:
            acells.append(("관찰 α %.3f" % ao, ao))
        for an, at in acells:
            fit = fit_cell(inp, at)
            sig, pil = fit["sigma"], fit["pi_latent"]
            cells = {"fit": fit, "C": {}, "D": {}, "GM_model": None}
            # ---- C: 실패 0 · MDD 격자(E 칸 Δ 포함) / 실패 10% · E 칸 Δ 만
            for ref in refs:
                grid = sorted(set(delta_grid(ref, step)) | {d for d in eds if d <= ref - 0.5 + 1e-9})
                for fr in fails:
                    ds = grid if fr == 0 else [d for d in eds if d <= ref - 0.5 + 1e-9]
                    for d in ds:
                        tag = "C|%s|%s|ref=%.3f|d=%.4f|f=%.3f|n=%d" % (bk, an, ref, d, fr, inp["n"])
                        cells["C"][tag] = c_cell(S.rng_for(seeds["C_D"], tag), inp["sizes"], pil, sig, fit["rho_C"], ref, d, fr, R, B, VC, RHO_E, tq, dE2)
                        cells["C"][tag].update({"ref": ref, "delta": d, "fail": fr})
            # ---- D(2차): 순서형 C 지수 대 이진 AUC
            if not a.skip_ordinal:
                for ref in refs:
                    for d in [x for x in eds if x <= ref - 0.5 + 1e-9]:
                        tag = "D|%s|%s|ref=%.3f|d=%.4f|n=%d" % (bk, an, ref, d, inp["n"])
                        ar_ = calib_a(ref, pil, VC, seeds["C_D"], acache)
                        ad_ = calib_a(ref - d, pil, VC, seeds["C_D"], acache)
                        cells["D"][tag] = d_cell(S.rng_for(seeds["C_D"], tag), inp["sizes"], pil, sig, fit["rho_D"], ar_, ad_, R, B, VC, RHO_E, tq, fit["r0"])
                        cells["D"][tag].update({"ref": ref, "delta": d, "a_ref": ar_, "a_dep": ad_})
            # ---- G-M 모형(R3 꼴 · 관찰 결과와 견줄 참고)
            tag = "GM|%s|%s|n=%d" % (bk, an, inp["n"])
            cells["GM_model"] = gm_cell(S.rng_for(seeds["C_D"], tag), inp["sizes"], pil, sig, fit["rho_C"], R, 600, tq)
            BR["cells"][an] = cells
            print("  %s · %s 끝(누적 %.0f s)" % (inp["이름"], an, time.time() - t0), flush=True)
        BR["summary"] = summarize_branch(BR, refs, eds, fails, priors, pw, step, tq, t80)
        out["branches"][bk] = BR
    # ---- 보정 통과 확률(지금 규칙 · 1바퀴 기본 · 못 넘으면 2바퀴)
    if not a.skip_calibration:
        out["calibration"] = run_calibration(rules, seeds["calibration"], a.cal_reps)
    out["head"]["seconds"] = round(time.time() - t0, 1)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "f0_recompute_결과.json"), "w", encoding="utf-8") as f:
        json.dump(_clean(out), f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "f0_recompute_결과.md"), "w", encoding="utf-8") as f:
        f.write(render_md(out, refs, eds, priors))
    print("F0 재계산 끝 — %.0f s · %s" % (out["head"]["seconds"], os.path.join(a.out, "f0_recompute_결과.md")))
    return 0


def summarize_branch(BR, refs, eds, fails, priors, pw, step, tq, t80):
    S_ = {}
    for an, cells in BR["cells"].items():
        C = cells["C"]
        rows = {}
        for ref in refs:
            g0 = sorted([c for c in C.values() if c["ref"] == ref and c["fail"] == 0], key=lambda c: c["delta"])
            deltas = [c["delta"] for c in g0]
            power = [c["E1"] for c in g0]
            md = mdd_from_grid(deltas, power, pw)
            se0 = next(c["mean_se"] for c in g0 if c["delta"] == 0)
            ecell = {c["delta"]: c for c in g0 if any(abs(c["delta"] - d) < 1e-9 for d in eds)}
            pr = {}
            for pn, p in priors.items():
                pr[pn] = {k: prior_weighted(ecell, p, k) for k in ("E1", "E2", "E3", "GR_fail", "E1_and_GRok", "E2_and_GRok", "E3_and_GRok")}
            f10 = {c["delta"]: c for c in C.values() if c["ref"] == ref and c["fail"] > 0}
            rows[str(ref)] = {
                "MDD_power080": md, "MDD_note": None if md is not None else "Δ %.3f 까지 검정력 0.80 에 닿지 않음" % max(deltas),
                "MDD_analytic": (tq + t80) * se0, "SE_at_delta0": se0, "half_width_t_SE": tq * se0, "full_width_2t_SE": 2 * tq * se0,
                "power_curve": {"%.3f" % d: p for d, p in zip(deltas, power)},
                "E_cells_by_delta": {"%.2f" % d: {k: ecell[d][k] for k in ("E1", "E2", "E3", "GR_fail", "E1_and_GRok", "E2_and_GRok", "E3_and_GRok", "mean_est", "mean_pos")} for d in sorted(ecell)},
                "E_cells_prior": pr,
                "fail10": {"%.2f" % d: {k: f10[d][k] for k in ("E1", "E1_pair_only", "E2", "E3", "mean_est", "mean_est_cc", "mean_fail_pair_share")} for d in sorted(f10)},
            }
        S_[an] = rows
    return S_


def run_calibration(rules, seed, reps):
    cs = rules["calibration_sim"]
    R = reps or int(val(cs["reps"]))
    tau, pi = float(val(cs["tau"])), float(val(cs["pi_item"]))
    out = {"R": R, "tau": tau, "pi_item": pi, "sigma": {}, "new_rule": {}, "old_rule_S02": {}}
    for ta in [float(x) for x in val(cs["true_alpha"])]:
        out["sigma"]["%.2f" % ta] = calib_sigma_tau(ta, pi, tau, seed)
    # 옛 규칙 재현(S_02 2절 · 12 단위 × 0.8 = 10 판정가능 · 5명 · 문항 6) — 양성 대조
    for ta in [float(x) for x in val(cs["true_alpha"])]:
        rng = S.rng_for(seed, "cal_old|a=%.2f" % ta)
        p1 = float(np.mean([cal_round_old(rng, 10, 5, out["sigma"]["%.2f" % ta], pi, tau) for _ in range(R)]))
        out["old_rule_S02"]["%.2f" % ta] = {"P1": p1, "within2": 1 - (1 - p1) ** 2}
    for lv in val(cs["unjudgeable_level"]):
        for m in [int(x) for x in val(cs["panel_sizes"])]:
            for ta in [float(x) for x in val(cs["true_alpha"])]:
                for u in [float(x) for x in val(cs["unjudgeable_rate"])]:
                    for usd in [float(x) for x in val(cs["unjudgeable_rater_sd"])]:
                        key = "lv=%s|m=%d|a=%.2f|u=%.2f|usd=%.2f" % (lv, m, ta, u, usd)
                        rng = S.rng_for(seed, "cal_new|" + key)
                        res = np.array([cal_round_new(rng, m, out["sigma"]["%.2f" % ta], pi, tau, u, usd,
                                                      cs["units_per_round"]["arm"], cs["units_per_round"]["knee"],
                                                      len(cs["items"]["arm"]), len(cs["items"]["knee"]),
                                                      float(val(cs["alpha_min"])), float(val(cs["band"])), lv) for _ in range(R)])
                        p1 = float(res[:, 0].mean())
                        out["new_rule"][key] = {
                            "level": lv, "m": m, "true_alpha": ta, "u": u, "u_sd": usd, "P1": p1, "within2": 1 - (1 - p1) ** 2,
                            "fail_alpha": float(1 - res[:, 1].mean()), "fail_pos_band": float(1 - res[:, 2].mean()), "fail_unj_band": float(1 - res[:, 3].mean())}
    return out


# ====================================================================== 출력
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(x) for x in o]
    if isinstance(o, np.floating):
        o = float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def f3(x):
    return "—" if x is None or (isinstance(x, float) and not math.isfinite(x)) else "%.3f" % x


def render_md(out, refs, eds, priors):
    h = out["head"]
    L = ["# F0 재계산 결과(F1a 재료 · 모형 값)", "",
         "> 재설계서 v0.4 3-2 규칙 9(197행) · 590행 · 752행. 모두 가정 모형의 값이다 — 관찰이 아니다. H3 은 사전 지정 추정(Holm m=2 고정).", "",
         "| 칸 | 값 |", "|---|---|"]
    for k in ("센 시각", "agg_sha256", "rules_sha256", "endpoint_item", "reference_only", "e01_definition_branch", "R", "B", "seconds", "note"):
        if k in h:
            L.append("| %s | %s |" % (k, h[k]))
    L.append("| 스크립트 sha256 | %s |" % " · ".join("%s %s" % (k, v[:16]) for k, v in h["script_sha256"].items()))
    L.append("| 집계 머리 | %s |" % json.dumps(h["agg_head"], ensure_ascii=False))
    L.append("| 시드 | %s |" % json.dumps(h["seeds"], ensure_ascii=False))
    for bk, BR in out["branches"].items():
        inp = BR["inputs"]
        L += ["", "## 갈래 %s — n %d · K %d · t0.975(%d) %.4f" % (inp["이름"], inp["n"], inp["K"], inp["K"] - 1, BR["t0975"]), "",
              "입력(집계): 양성 %s · 음성 %s · π(다수결) %s · 관찰 α %s · 급내상관 이진 %s · 순서형 %s · 1 미만 가운데 0 의 몫 %s · 관찰 G-M %s(하한 %s)" % (
                  inp["pos"], inp["neg"], f3(inp["pi_obs"]), f3(inp["alpha_obs"]), f3(inp["icc_binary_obs"]), f3(inp["icc_ordinal_obs"]), f3(inp["r0_obs"]),
                  "통과" if inp["GM_observed"] else "실패", f3(inp["GM_lb_observed"]))]
        if BR.get("skipped"):
            L += ["", "**건너뜀**: " + BR["skipped"]]
            continue
        L += ["", "### 맞춘 모수", "", "| 잡음 칸 | σ | 잠재 π | 모형 다수결 비율 | ρy(C) | ρy(D) | D 문턱 t1 · t2 | G-M 통과(모형 · R3 꼴) |", "|---|---|---|---|---|---|---|---|"]
        for an, cells in BR["cells"].items():
            fit = cells["fit"]
            g = cells["GM_model"]
            L.append("| %s | %.3f | %.3f | %.3f | %.3f (%s) | %.3f (%s) | %s | %s (수 조건 %s) |" % (
                an, fit["sigma"], fit["pi_latent"], fit["model_majority_rate"], fit["rho_C"], fit["rho_C_note"], fit["rho_D"], fit["rho_D_note"],
                json.dumps(fit["thresholds_D"], ensure_ascii=False), f3(g["pass"]), f3(g["count_ok"])))
        Sm = BR["summary"]
        L += ["", "### 최소 검출 차(검정력 0.80 · E1 확률) · 구간 폭(Δ 0) — 실패 0", "",
              "| 잡음 칸 | 참조 AUC | MDD(모의 · 보간) | MDD(해석 (t0.975+t0.80)·SE) | SE | 반폭 t·SE | 폭 2t·SE |", "|---|---|---|---|---|---|---|"]
        for an, rows in Sm.items():
            for ref, r in rows.items():
                L.append("| %s | %s | %s | %s | %s | %s | %s |" % (an, ref, f3(r["MDD_power080"]) if r["MDD_power080"] is not None else r["MDD_note"],
                                                         f3(r["MDD_analytic"]), f3(r["SE_at_delta0"]), f3(r["half_width_t_SE"]), f3(r["full_width_2t_SE"])))
        L += ["", "### E 칸(Δ 마다 · 실패 0) — E1/E2/E3 · [G-R 실패 XR · G-R 을 함께 건 E1/E2/E3]", "",
              "| 잡음 칸 | 참조 AUC | " + " | ".join("Δ %.2f" % d for d in eds) + " |", "|---|---|" + "---|" * len(eds)]
        for an, rows in Sm.items():
            for ref, r in rows.items():
                cells_s = []
                for d in eds:
                    c = r["E_cells_by_delta"].get("%.2f" % d)
                    cells_s.append("—" if c is None else "%s/%s/%s [XR %s · %s/%s/%s]" % (f3(c["E1"]), f3(c["E2"]), f3(c["E3"]), f3(c["GR_fail"]), f3(c["E1_and_GRok"]), f3(c["E2_and_GRok"]), f3(c["E3_and_GRok"])))
                L.append("| %s | %s | %s |" % (an, ref, " | ".join(cells_s)))
        L += ["", "### 사전 가중 E 칸(실패 0) — G-R 따로 걸지 않은 값 / G-R 을 함께 건 값(XR 따로)", "",
              "| 사전 | 잡음 칸 | 참조 AUC | E1 | E2 | E3 | XR | E1∧G-R | E2∧G-R | E3∧G-R |", "|---|---|---|---|---|---|---|---|---|---|"]
        for pn in priors:
            for an, rows in Sm.items():
                for ref, r in rows.items():
                    p = r["E_cells_prior"][pn]
                    L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (pn, an, ref, f3(p["E1"]), f3(p["E2"]), f3(p["E3"]), f3(p["GR_fail"]), f3(p["E1_and_GRok"]), f3(p["E2_and_GRok"]), f3(p["E3_and_GRok"])))
        L += ["", "### 검출 실패 10% — 실패 몫(413행 · E1 은 완전 사례 판에 조건부)", "",
              "| 잡음 칸 | 참조 AUC | Δ | E1(두 하한) | E1(짝 규칙만) | E2 | 관찰 Δ 평균 | 완전 사례 Δ_cc 평균 | 실패 낀 짝 몫 |", "|---|---|---|---|---|---|---|---|---|"]
        for an, rows in Sm.items():
            for ref, r in rows.items():
                for d, c in r["fail10"].items():
                    L.append("| %s | %s | %s | %s | %s | %s | %+.3f | %+.3f | %s |" % (an, ref, d, f3(c["E1"]), f3(c["E1_pair_only"]), f3(c["E2"]), c["mean_est"], c["mean_est_cc"], f3(c["mean_fail_pair_share"])))
        D_rows = [(an, c) for an, cells in BR["cells"].items() for c in cells["D"].values()]
        if D_rows:
            L += ["", "### D(2차) — 연속 심각도 모형 · 이진 AUC 대 순서형 C 지수 · 마지막 단계 «하한 > 0» 확률", "",
                  "| 잡음 칸 | 참조 AUC | Δ | 이진 AUC | 순서형 C |", "|---|---|---|---|---|"]
            for an, c in D_rows:
                L.append("| %s | %.2f | %.2f | %s | %s |" % (an, c["ref"], c["delta"], f3(c["binary_AUC"]["E1"]), f3(c["ordinal_C"]["E1"])))
    cal = out.get("calibration")
    if cal:
        L += ["", "## 보정 통과 확률 — 지금 규칙(308행) · 바퀴당 12 단위(팔 6 · 무릎 6) · 1바퀴 기본(압축 변경표 2번)", "",
              "> 판정 불가 = 평가자가 단위 전체를 판정 불가로 둠(설계 가정) · u_sd = 평가자 사이 판정 불가 성향의 표준편차(가정). τ %.2f · 문항 π %.2f · 반복 %d." % (cal["tau"], cal["pi_item"], cal["R"]), "",
              "σ(참 α 에 맞춤 · S_02 식): " + " · ".join("α %s → %.3f" % (k, v) for k, v in cal["sigma"].items()), "",
              "옛 규칙 재현(S_02 2절 · 12(10) 줄 · 두 바퀴 안): " + " · ".join("α %s → %.3f" % (k, v["within2"]) for k, v in cal["old_rule_S02"].items()) + " (S_02 출력: 0.115 · 0.731 · 0.999 · 1.000)", "",
              "| 판정 불가 단위 | 평가자 수 | 참 α | 판정 불가율 u | u_sd | 1바퀴 통과 | 두 바퀴 안 통과 | 1바퀴 실패 까닭: α · 양성 비율 · 판정 불가 비율 |", "|---|---|---|---|---|---|---|---|"]
        for k, c in cal["new_rule"].items():
            L.append("| %s | %d | %.2f | %.2f | %.2f | %s | %s | %s · %s · %s |" % ("영상" if c["level"] == "unit" else "칸(영상×문항)", c["m"], c["true_alpha"], c["u"], c["u_sd"], f3(c["P1"]), f3(c["within2"]), f3(c["fail_alpha"]), f3(c["fail_pos_band"]), f3(c["fail_unj_band"])))
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="F0 재계산(규칙 9) — 집계 JSON 에서 모형 모수를 맞춰 다시 돌린다")
    ap.add_argument("--agg", required=True, help="f0_aggregate_결과.json")
    ap.add_argument("--rules", default=os.path.join(HERE, "rules.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--item", default=None, help="끝점 문항이 없을 때(X3) 참고 재계산할 문항")
    ap.add_argument("--branches", default="main,sensitivity")
    ap.add_argument("--reps", type=int, default=None, help="반복 수(기본 rules.json · 2000)")
    ap.add_argument("--B", type=int, default=None, help="모형 안 부트스트랩(기본 rules.json · 500)")
    ap.add_argument("--cal-reps", type=int, default=None)
    ap.add_argument("--skip-ordinal", action="store_true")
    ap.add_argument("--skip-calibration", action="store_true")
    ap.add_argument("--no-observed-alpha", dest="with_observed_alpha", action="store_false", help="관찰 α 칸을 빼고 0.45 · 0.60 칸만")
    a = ap.parse_args(argv)
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
