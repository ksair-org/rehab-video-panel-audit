"""F1a 규칙 글(제안 · `F1a_규칙글_제안.md`)의 값을 내는 모의 — 재설계서 7-4 638(판정 불가 상한) · 639(H1 문장 갈래 기준값 둘).

입력은 설계 수(7-1 통과 확률 표의 칸 · V_v02_03 A · V_05 · V_03 의 모형)와 시드뿐이다.
판정 자료 · 보정 자료 · 원 라벨은 읽지 않는다(488 «보정 자료는 입력으로 쓰지 않는다»).
분석 코드의 함수를 그대로 부른다 — 관문 = gates.alpha_ci · decision_bounds · na_proportion,
AUC = hypotheses.threshold_free_auc, 흩어짐 = h1_bundle 과 같은 식(sd · range · iqr).

  python -m sim.rules --seed <정수> --out <폴더> [--R-cap 2000 --B-cap 1000 --R-auc 2000 --R-spread 4000 --workers 8]

같은 시드 · 같은 SPEC · 같은 코드면 일꾼 수와 상관없이 같은 값이 나온다(패널마다 시드 흐름을 따로 둔다).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import os
import pathlib
import sys

import numpy as np
from scipy.stats import norm

from analysis import gates
from analysis.config import Config
from analysis.consensus import prob_label
from analysis.hypotheses import threshold_free_auc
from analysis.seeds import stream
from sim import latent as L

GATE = 0.40
R_GRID = [round(0.01 * k, 2) for k in range(31)]          # 판정 불가 비율 0.00 ~ 0.30(6-8 의 10 · 20 · 30% 를 품는다)

# 규칙이 박는 설계 수 — 바꾸면 SPEC 지문이 바뀐다(F1a 에 지문을 적는다).
SPEC = {
    "na_cap": {
        "why": "7-4 638 · 6-8 487 «판정 불가가 문턱 근처에 몰림» · 7-1 524–534 통과 확률 표의 칸",
        "alpha_true": 0.40, "tau": 0.25, "tau_scale": "raw", "fit_at": "tau",     # V_v02_03 A · V_05 와 같은 꼴
        "cells": [  # (문항, 판정가능 N, 세션 군집 K, 군집 꼴, 양성 비율 π) — 7-1 528–534 · E0d 는 E0b 줄(531)
            ["E0a", 145, 25, "even", 0.28], ["E0a", 145, 25, "uneven", 0.28],
            ["E0b", 68, 12, "even", 0.39], ["E0b", 68, 12, "uneven", 0.39], ["E0b", 68, 25, "even", 0.39],
            ["E0c", 77, 12, "even", 0.25], ["E0c", 77, 25, "even", 0.25],
            ["E0c", 77, 12, "even", 0.35], ["E0c", 77, 25, "even", 0.35],
        ],
        "m": [5, 7], "rho": [0.1, 0.3], "r_grid": R_GRID, "c_grid": R_GRID,
        "tradeoff": {"alpha_true": 0.55, "mcar_rates": [0.05, 0.10, 0.20, 0.30]},
    },
    "auc_low": {
        "why": "7-4 639 · 7-2 550 · V_03(문턱만 다른 «완벽한» 원 라벨)",
        "alpha_true": 0.40, "pi_panel": 0.277, "pi_orig": 0.444, "tau": 0.25, "tau_scale": "standardized", "fit_at": "tau0",
        "N": 145, "K": 25, "kinds": ["even", "uneven"], "m": [5, 7], "rho": [0.1, 0.3], "quantiles": [0.025, 0.0375],
        "alpha_alt": 0.55,
    },
    "spread": {
        "why": "7-4 639 «흩어짐은 τ 0.5 에 해당하는 폭을 어림» · V_03 꼴(표준화 τ)",
        "tau": 0.5, "tau_scale": "standardized", "pi": 0.277, "N": 145, "K": 25, "rho": [0.1, 0.3], "m": [5, 7],
        "alpha_true": 0.40, "alpha_alt": 0.55, "design_tau": 0.25,
    },
}


def spec_sha256():
    return hashlib.sha256(json.dumps(SPEC, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def code_sha256():
    h = hashlib.sha256()
    root = pathlib.Path(__file__).resolve().parents[1]
    for f in sorted(list((root / "analysis").glob("*.py")) + list((root / "sim").glob("*.py"))):
        h.update(f.parent.name.encode() + b"/" + f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


# ------------------------------------------------------------------ 판정 불가 상한
def _panel_raw(g, N, K, kind, rho, m, sigma, pi, tau, tau_scale):
    cl = L.cluster_sizes(g, N, K, uneven=(kind == "uneven"))
    z = L.latent(g, N, cl, rho)
    thr = L.thresholds(g, m, sigma, pi, tau, tau_scale)
    v = z[:, None] + sigma * g.standard_normal((N, m))
    return cl, z, v, thr


def _cap_cell(args):
    """한 칸(문항 꼴 × m × ρ): 패널마다 같은 잠재 · 지각으로 판정 불가 비율 r 만 바꿔 관문 하한과 관찰 판정 불가 비율을 낸다."""
    (key, N, K, kind, pi, m, rho, sigma, deltas, R, B, seed, cform, cfd, denom, mode, rates) = args
    sp = SPEC["na_cap"]
    lo = np.empty((R, len(rates)))
    na = np.empty((R, len(rates)))
    for rep in range(R):
        g = stream(seed, "rule", "na_cap", mode, key, rep)
        cl, z, v, thr = _panel_raw(g, N, K, kind, rho, m, sigma, pi, sp["tau"], sp["tau_scale"])
        Y0 = (v > thr[None, :]).astype(int)
        if mode == "ambig":
            gap = np.abs(v - thr[None, :])
        else:
            u = g.random(Y0.shape)
        for k, r in enumerate(rates):
            Y = Y0.copy()
            if mode == "ambig" and deltas[k] > 0:
                Y[gap < deltas[k]] = L.NA
            elif mode == "mcar" and r > 0:
                Y[u < r] = L.NA
            ci = gates.alpha_ci(Y, cl, None, seed, f"rule|na_cap|{mode}|{key}|{rep}|{k}", B, cform)
            lo[rep, k] = gates.decision_bounds(ci, cfd)[0]
            na[rep, k] = gates.na_proportion(Y, denom)
    return key, lo, na


def cap_curve(lo, na, c_grid, gate=GATE):
    """P(c) = max_r P(통과 ∧ 관찰 판정 불가 ≤ c) — c 에 대해 줄지 않는다(사건이 c 와 함께 커진다)."""
    ok = lo >= gate
    return np.array([max(float(np.mean(ok[:, k] & (na[:, k] <= c))) for k in range(lo.shape[1])) for c in c_grid])


def largest_c(P, c_grid, level):
    good = np.flatnonzero(P <= level + 1e-12)
    if len(good) == 0 or good[0] != 0:
        return None                                    # c = 0 에서도 넘는다 — 관문 자체가 명목을 넘는다(8-3 전환이 먼저)
    run = 0
    while run + 1 < len(P) and P[run + 1] <= level + 1e-12:
        run += 1
    return c_grid[run]


def run_na_cap(cfg, seed, R, B, workers, log):
    sp = SPEC["na_cap"]
    cform, cfd, denom = cfg.get("cluster_form"), cfg.get("cluster_for_decision"), cfg.get("na_denominator")
    sig = {}
    for _, _, _, _, pi in sp["cells"]:
        for m in sp["m"]:
            for a in (sp["alpha_true"], sp["tradeoff"]["alpha_true"]):
                if (pi, m, a) not in sig:
                    sig[(pi, m, a)] = L.fit_sigma(a, pi, sp["tau"], m=m, tau_scale=sp["tau_scale"], fit_at=sp["fit_at"])
    dl = {}
    for (pi, m, a), s in sig.items():
        if a == sp["alpha_true"]:
            dl[(pi, m)] = [L.delta_for_rate(r, s, pi, sp["tau"], m=m, tau_scale=sp["tau_scale"]) for r in sp["r_grid"]]
    jobs = []
    for it, N, K, kind, pi in sp["cells"]:
        for m in sp["m"]:
            for rho in sp["rho"]:
                key = f"{it}|N{N}|K{K}|{kind}|pi{pi}|m{m}|rho{rho}"
                jobs.append((key, N, K, kind, pi, m, rho, sig[(pi, m, sp["alpha_true"])], dl[(pi, m)], R, B, seed, cform, cfd,
                             denom, "ambig", sp["r_grid"]))
                jobs.append((key, N, K, kind, pi, m, rho, sig[(pi, m, sp["tradeoff"]["alpha_true"])], None, max(R // 4, 50), B, seed,
                             cform, cfd, denom, "mcar", sp["tradeoff"]["mcar_rates"]))
    res_amb, res_mcar = {}, {}
    with cf.ProcessPoolExecutor(max_workers=workers) as ex:
        for j, out in zip(jobs, ex.map(_cap_cell, jobs)):
            (res_amb if j[15] == "ambig" else res_mcar)[out[0]] = (out[1], out[2])
    cells = {}
    levels = {"A_0.0375": float(cfg.k.get("switch_threshold", 0.0375)), "B_0.025": 0.025}
    for key in sorted(res_amb):
        lo, na = res_amb[key]
        P = cap_curve(lo, na, sp["c_grid"])
        pass_by_r = {f"{r:.2f}": float(np.mean(lo[:, k] >= GATE)) for k, r in enumerate(sp["r_grid"])}
        na_by_r = {f"{r:.2f}": float(np.mean(na[:, k])) for k, r in enumerate(sp["r_grid"])}
        c_three = {}
        for name, lev in levels.items():
            # 갈래 (다): 6-8 의 세 칸(10 · 20 · 30%)만 보는 판 — 0 칸 포함
            idx = [sp["r_grid"].index(x) for x in (0.0, 0.10, 0.20, 0.30)]
            P3 = cap_curve(lo[:, idx], na[:, idx], sp["c_grid"])
            c_three[name] = largest_c(P3, sp["c_grid"], lev)
        cells[key] = {"P_of_c": [float(x) for x in P], "pass_by_r": pass_by_r, "mean_na_by_r": na_by_r,
                      "c_star": {name: largest_c(P, sp["c_grid"], lev) for name, lev in levels.items()},
                      "c_star_three_cells": c_three, "R": int(lo.shape[0])}
        lo2, na2 = res_mcar[key]
        cells[key]["tradeoff_mcar_alpha055"] = {
            f"{r:.2f}": {"pass_no_cap": float(np.mean(lo2[:, k] >= GATE)),
                         "pass_with_cap": {f"{c:.2f}": float(np.mean((lo2[:, k] >= GATE) & (na2[:, k] <= c))) for c in sp["c_grid"]}}
            for k, r in enumerate(sp["tradeoff"]["mcar_rates"])}
        cells[key]["tradeoff_R"] = int(lo2.shape[0])
    summary = {}
    for name in levels:
        vals = [c["c_star"][name] for c in cells.values()]
        v3 = [c["c_star_three_cells"][name] for c in cells.values()]
        summary[name] = {"full_grid": None if any(v is None for v in vals) else min(vals),
                         "three_cells": None if any(v is None for v in v3) else min(v3),
                         "argmin_full_grid": min(cells, key=lambda k: (cells[k]["c_star"][name] if cells[k]["c_star"][name] is not None else -1))}
    log["na_cap_sigma"] = {f"pi{k[0]}|m{k[1]}|a{k[2]}": v for k, v in sig.items()}
    return {"cells": cells, "summary": summary, "levels": levels,
            "switches_used": {"cluster_form": cform, "cluster_for_decision": cfd, "na_denominator": denom}}


# ------------------------------------------------------------------ H1 AUC «낮음»
def _auc_cell(args):
    key, N, K, kind, m, rho, sigma, pi_p, pi_o, tau, tscale, R, B2, seed, cform = args
    ups, aucs = np.empty(R), np.empty(R)
    c_o = norm.ppf(1 - pi_o)
    for rep in range(R):
        g = stream(seed, "rule", "auc_low", key, rep)
        cl, z, v, thr = _panel_raw(g, N, K, kind, rho, m, sigma, pi_p, tau, tscale)
        Y = (v > thr[None, :]).astype(int)
        o = (z > c_o).astype(int)                       # 문턱만 다른 «완벽한» 원 라벨(V_03)
        q, _ = prob_label(Y)
        r = threshold_free_auc(q, o, np.isfinite(q), cl, seed, B2, cform, tag=f"rule|auc|{key}|{rep}")
        ups[rep], aucs[rep] = r["upper"], r["auc"]
    return key, ups, aucs


def run_auc_low(cfg, seed, R, B2, workers):
    sp = SPEC["auc_low"]
    cform = cfg.get("cluster_form")
    out = {}
    for a in (sp["alpha_true"], sp["alpha_alt"]):
        jobs = []
        for m in sp["m"]:
            s = L.fit_sigma(a, sp["pi_panel"], sp["tau"], m=m, tau_scale=sp["tau_scale"], fit_at=sp["fit_at"])
            for rho in sp["rho"]:
                for kind in sp["kinds"]:
                    key = f"a{a}|m{m}|rho{rho}|{kind}"
                    jobs.append((key, sp["N"], sp["K"], kind, m, rho, s, sp["pi_panel"], sp["pi_orig"], sp["tau"], sp["tau_scale"],
                                 R, B2, seed, cform))
        with cf.ProcessPoolExecutor(max_workers=workers) as ex:
            for key, ups, aucs in ex.map(_auc_cell, jobs):
                out[key] = {"upper_quantiles": {f"{q}": float(np.percentile(ups, 100 * q)) for q in sp["quantiles"]},
                            "auc_median": float(np.median(aucs)), "upper_median": float(np.median(ups)), "R": int(R)}
    by_m = {}
    for a in (sp["alpha_true"], sp["alpha_alt"]):
        for m in sp["m"]:
            ks = [k for k in out if k.startswith(f"a{a}|m{m}|")]
            by_m[f"a{a}|m{m}"] = {f"{q}": min(out[k]["upper_quantiles"][f"{q}"] for k in ks) for q in sp["quantiles"]}
    return {"cells": out, "value_by_alpha_m": by_m, "switches_used": {"cluster_form": cform}}


# ------------------------------------------------------------------ 흩어짐 폭
def _spread_draws(seed, key, R, N, K, rho, m, sigma, pi, tau, tscale):
    sd, rg, iq = np.empty(R), np.empty(R), np.empty(R)
    for rep in range(R):
        g = stream(seed, "rule", "spread", key, rep)
        cl, z, v, thr = _panel_raw(g, N, K, "even", rho, m, sigma, pi, tau, tscale)
        p = (v > thr[None, :]).mean(0)                  # 판정 불가 없음 — 평가자별 양성 비율
        sd[rep] = np.std(p, ddof=1)
        rg[rep] = p.max() - p.min()
        iq[rep] = np.subtract(*np.percentile(p, [75, 25]))
    return {"sd": sd, "range": rg, "iqr": iq}


def run_spread(seed, R):
    sp = SPEC["spread"]
    out = {}
    c = norm.ppf(1 - sp["pi"])
    for a in (sp["alpha_true"], sp["alpha_alt"]):
        for m in sp["m"]:
            s = L.fit_sigma(a, sp["pi"], sp["design_tau"], m=m, tau_scale=sp["tau_scale"], fit_at="tau0")
            for tau, tname in ((sp["tau"], "tau0.5"), (sp["design_tau"], "tau0.25")):
                pooled = {"sd": [], "range": [], "iqr": []}
                for rho in sp["rho"]:
                    d = _spread_draws(seed, f"a{a}|m{m}|rho{rho}|{tname}", R, sp["N"], sp["K"], rho, m, s, sp["pi"], tau, sp["tau_scale"])
                    for k in pooled:
                        pooled[k].append(d[k])
                cell = {}
                for k, arrs in pooled.items():
                    x = np.concatenate(arrs)
                    cell[k] = {"median": float(np.median(x)), "p975": float(np.percentile(x, 97.5)), "p025": float(np.percentile(x, 2.5))}
                out[f"a{a}|m{m}|{tname}"] = cell
    # 해석값(모집단 · 표본 잡음 없음): 양성 비율 p_j = 1 − Φ(c + τ b_j) 의 SD ≈ φ(c)·τ (델타 법)
    phi_c = float(norm.pdf(c))
    out["analytic_population_sd_tau0.5"] = phi_c * sp["tau"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sim.rules")
    ap.add_argument("--seed", type=int, required=True, help="F1a 시드(부록 A-2.10 — F1a 지문 ‖ 다음 블록 해시에서 낸 정수의 10진수 · 가짜 실행은 아무 정수)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--R-cap", type=int, default=2000)
    ap.add_argument("--B-cap", type=int, default=1000)
    ap.add_argument("--R-auc", type=int, default=2000)
    ap.add_argument("--B-auc", type=int, default=2000)
    ap.add_argument("--R-spread", type=int, default=4000)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--only", choices=["na_cap", "auc_low", "spread"], action="append")
    a = ap.parse_args(argv)
    cfg = Config.load(a.config)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = {}
    res = {"spec_sha256": spec_sha256(), "code_sha256": code_sha256(), "config_sha256": cfg.sha256(), "seed": a.seed,
           "R": {"cap": a.R_cap, "B_cap": a.B_cap, "auc": a.R_auc, "B_auc": a.B_auc, "spread": a.R_spread}}
    todo = a.only or ["na_cap", "auc_low", "spread"]
    if "spread" in todo:
        res["spread"] = run_spread(a.seed, a.R_spread)
        print("흩어짐 끝", flush=True)
    if "auc_low" in todo:
        res["auc_low"] = run_auc_low(cfg, a.seed, a.R_auc, a.B_auc, a.workers)
        print("AUC 끝", flush=True)
    if "na_cap" in todo:
        res["na_cap"] = run_na_cap(cfg, a.seed, a.R_cap, a.B_cap, a.workers, log)
        print("판정 불가 상한 끝", flush=True)
    res["log"] = log
    from analysis.stages import dump
    name = "규칙값_" + "_".join(todo) + ".json"
    sha = dump(res, out / name)
    print(f"{name} sha256 {sha[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
