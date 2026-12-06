"""X 다중 우주(탐색 · U6) — F1b X 칸(11-18).

등록 근거
- F1a 본문 59행 «Exploratory | X: Dawid–Skene; 1,080-branch multiverse | none | "exploratory"».
- 재설계서 v0.4 §8-8(723–725행) «안 B 의 1,080 갈래를 탐색으로만 돌려 분포(specification curve)를 보인다. 주장에 쓰지 않는다».
- 안 B §8-8(675–690행): 선택 일곱(이분 문턱 2 · 참조 정의 5 · 항목 판정불가 3 · 동률 3 · 평가자 포함 2 · 구간 3 · 바이트 동일 쌍 2)
  = 1,080 갈래 · H3 사이 사건 3 × 참조(3인 다수 · 확률) 2 = 6 갈래. «확증 판단은 주 갈래 하나로만 하고, 나머지는 결론이 유지되는
  갈래의 비율과 갈래별 값의 분포로 보고한다».

F1b 가 정한 칸(덜 정해진 곳 — 값 · 결과를 보기 전에 코드로 고정 · F1b_초안 «X 다중 우주» 표와 같은 번호)
 X-1 WLU 결과 = H1 의 κ(원 라벨, 참조 라벨 · 문항 E0a) 하나. H2 · S1 은 넣지 않는다(H2 의 변수는 판정 가능성이라 참조 · 항목 판정불가 ·
     동률 · 이분 문턱 네 선택이 정의되지 않는다 · S1 은 2차).
 X-2 갈래 결론 = 한쪽 97.5% 상한 < 관문(설정 gate 0.40) 인가(«κ < 0.40 을 보였다»). 주 갈래도 같은 함수 · 같은 B 로 다시 셈 —
     «결론 유지» = 주 갈래와 결론이 같은 갈래. 확증 H1(Holm · B_confirm)과는 따로 둔다(탐색 · 문장 없음).
 X-3 이분 문턱: 주 = 패널 codes(«약간 이상») · 둘째 = codes2(«뚜렷함만»). E0a 는 두 범주라 두 갈래 값이 같다(셈으로 보임 · 1,080 을 그대로 돈다).
 X-4 참조 정의: 엄격 다수 = 두 단계 다수결(consensus.two_stage) · 확률 라벨 = 양성 표 / 판정한 표(판정 불가 단위 제외) ·
     LORO 최소 · 최대 = 한 명씩 뺀 다수결의 κ 가운데 가장 작은 · 큰 것(그 사람을 뺀 라벨로 구간) · Dawid–Skene = 이진 DS 사후 확률.
     확률 · DS 의 κ 는 기대 칸 수 표의 κ(plug-in · 재표본도 같은 꼴) — U6 ⑦(몬테카를로 평균)과 다른 꼴이다.
 X-5 항목 판정불가: NA_ITEM 표만 바꾼다(제외 = 그대로 두 단계 규칙 · 양성 = 1 · 음성 = 0). NA_VIDEO(영상 단위 «판정하기 어렵다»)는 바꾸지 않는다.
 X-6 동률 = 판정한 표가 label_min_judges 이상이고 양성 = 음성인 단위(m_u < label_min_judges 는 늘 제외).
     제외 = 라벨 없음 · 양성 = 1 · 음성 = 0. 확률 라벨에서는 q = 0.5 단위에 같은 규칙. DS 에는 동률이 없다(그 셋의 값이 같다).
 X-7 평가자 포함: 주 = U1 composition.main(완료 · 홀수 규칙 · 제외 사유 뺌) · 전원 = 명부 real · active · 제외 사유 없음 · 본 판정 E0a 표가
     하나라도 있는 사람(완료 여부 · 홀수 규칙 무관). 그만둔 사람 · 건네지 않은 기호는 들지 않는다.
 X-8 구간: 영상 단위 = 영상 재표본 백분위 · 세션 군집 = session_coarse 군집 재표본(설정 cluster_form · K) · LOSO = 세션 하나씩 뺀 잭나이프
     SE(√((K−1)/K Σ(θ₋ₛ − θ̄)²)) + t(K−1).
 X-9 바이트 동일 쌍: 한 단위 = 분석의 단위(io.unit_map) · 두 단위 = 본 판정 줄마다 따로(그 줄의 원 라벨 · 그 줄의 판정).
 X-10 B = 설정 B_secondary · 난수 = stream(F2 시드, "X", 평가자 포함, 바이트 동일 쌍, 구간 꼴) — 공통 난수: 같은 원천의 갈래는 같은 재표본
     무게를 쓰고, 쓸 수 없는 단위(라벨 없음)는 0 줄로 둔다(영상 재표본은 모든 단위를 다시 뽑는다 · 군집 K 는 쓸 수 있는 단위가 있는 세션 수).
 X-11 H3 6 갈래: 사이 사건(정보 없음 = pair_rule · 완전 사례 = complete · 실패 = 결손 쪽 = adverse) × 참조(3인 다수 = two_below_1 ·
     확률 = 평가자마다 «1 미만» 비율의 기대 Δ — 몬테카를로 2,000). 3인 다수 셋은 h3() 의 구간을 함께 적고, 확률 셋은 점만.
     결론 칸은 두지 않는다(g_m false → H3 는 2차 기술 X3).
"""
import itertools

import numpy as np

from . import agreement as ag
from . import bootstrap as bs
from . import intervals
from .codes import E0A, L_NEG, L_POS, L_UNC, L_UNJ, MAIN, MISSING, NA_ITEM, NEG, POS
from .consensus import two_stage
from .columns import dawid_skene_binary
from .seeds import stream

DIMS = [("threshold", ["primary", "secondary"]),
        ("reference", ["strict_majority", "prob_label", "loro_min", "loro_max", "dawid_skene"]),
        ("item_na", ["exclude", "positive", "negative"]),
        ("tie", ["exclude", "positive", "negative"]),
        ("raters", ["main_complete", "all"]),
        ("interval", ["video", "session_cluster", "loso"]),
        ("dup_pair", ["one_unit", "two_units"])]
MAIN_BRANCH = {k: v[0] for k, v in DIMS}
N_BRANCHES = int(np.prod([len(v) for _, v in DIMS]))          # 1,080 — 안 B 690행
H3_EVENTS = ["pair_rule", "complete", "adverse"]
H3_REFS = ["three_rater_majority", "prob_label"]
LEVEL = 0.025


def branches():
    names = [k for k, _ in DIMS]
    for combo in itertools.product(*[v for _, v in DIMS]):
        yield dict(zip(names, combo))


def _recode_na(v, how):
    v = np.array(v, copy=True)
    if how == "positive":
        v[v == NA_ITEM] = POS
    elif how == "negative":
        v[v == NA_ITEM] = NEG
    return v


def _binary_labels(v, cfg, tie):
    """두 단계 다수결 → 단위 라벨 0/1 · MISSING(판정 불가 · m_u 작음 · 동률 제외)."""
    mj = int(cfg.k["label_min_judges"])
    lab, _uj, _m, mu, pos, _na = two_stage(v, cfg.get("m_rule"), mj)
    out = np.where(lab == L_POS, POS, np.where(lab == L_NEG, NEG, MISSING))
    is_tie = (lab == L_UNC) & (mu >= mj) & (2 * pos == mu)
    if tie == "positive":
        out[is_tie] = POS
    elif tie == "negative":
        out[is_tie] = NEG
    return out, int(is_tie.sum())


def _prob_labels(v, cfg, tie):
    mj = int(cfg.k["label_min_judges"])
    lab, _uj, _m, mu, pos, _na = two_stage(v, cfg.get("m_rule"), mj)
    with np.errstate(divide="ignore", invalid="ignore"):
        q = np.where((mu > 0) & (lab != L_UNJ), pos / mu, np.nan)
    is_tie = np.isfinite(q) & (q == 0.5) & (mu >= mj)
    if tie == "exclude":
        q = np.where(is_tie, np.nan, q)
    elif tie == "positive":
        q = np.where(is_tie, 1.0, q)
    elif tie == "negative":
        q = np.where(is_tie, 0.0, q)
    return q, int(is_tie.sum())


def _terms_binary(o, lab):
    cells = ag.cell_index(o, lab)
    ok = cells >= 0
    T = np.zeros((len(o), 4))
    T[np.flatnonzero(ok), cells[ok]] = 1.0
    return T, ok


def _terms_prob(o, q):
    """기대 칸 수: 단위마다 (원 라벨, 참조 1) 칸에 q · (원 라벨, 참조 0) 칸에 1 − q."""
    o = np.asarray(o)
    ok = np.isfinite(q) & ((o == POS) | (o == NEG))
    T = np.zeros((len(o), 4))
    qq = np.where(ok, q, 0.0)
    # 칸 번호(ag.cell_index): n11 = (원 1, 참조 1) · n10 = (원 1, 참조 0) · n01 = (원 0, 참조 1) · n00 = (원 0, 참조 0)
    T[:, 0] = np.where(ok & (o == POS), qq, 0)
    T[:, 1] = np.where(ok & (o == POS), 1 - qq, 0)
    T[:, 2] = np.where(ok & (o == NEG), qq, 0)
    T[:, 3] = np.where(ok & (o == NEG), 1 - qq, 0)
    return T, ok


def _kappa(T):
    return float(ag.kappa_from_counts(T.sum(0)))


def _upper(T, ok, cl, how, seed, skey, B, cfg):
    """한쪽 97.5% 상한. 재표본은 공통 난수(X-10): 같은 (평가자 포함, 바이트 동일 쌍, 구간)이면 같은 무게 — 쓸 수 없는 단위는 0 줄로 둔다
    (갈래 사이의 차이가 몬테카를로 잡음이 아니라 선택에서 오게)."""
    point = _kappa(T)
    clk = np.asarray(cl)[ok]
    if not np.isfinite(point) or int(ok.sum()) < 2:
        return point, float("nan"), None
    K = len(np.unique(clk.astype(str)))
    if how == "video":
        d = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "X", *skey, "video"), B))
        return point, bs.one_sided_upper(point, d, LEVEL, "percentile"), K
    if how == "session_cluster":
        if K < 2:
            return point, float("nan"), K
        d = ag.kappa_from_counts(bs.boot_linear(T, stream(seed, "X", *skey, "cluster"), B, cl=np.asarray(cl)))
        return point, bs.one_sided_upper(point, d, LEVEL, cfg.get("cluster_form"), K), K
    Tk = T[ok]
    labs = np.unique(clk.astype(str))
    if len(labs) < 2:
        return point, float("nan"), K
    tot = Tk.sum(0)
    th = np.array([float(ag.kappa_from_counts(tot - Tk[clk.astype(str) == s].sum(0))) for s in labs])
    th = th[np.isfinite(th)]
    if th.size < 2:
        return point, float("nan"), K
    se = float(np.sqrt((th.size - 1) / th.size * ((th - th.mean()) ** 2).sum()))
    return point, float(point + intervals.t_ppf(1 - LEVEL, len(labs) - 1) * se), K


def wlu_branch(br, src, cfg, seed, bid, B):
    """한 갈래 → 값 사전. src[(raters, dup_pair)] = (votes 사전(threshold → N×R), 원 라벨, 군집)."""
    votes_by_t, o, cl = src[(br["raters"], br["dup_pair"])]
    v = _recode_na(votes_by_t[br["threshold"]], br["item_na"])
    ref = br["reference"]
    n_tie, extra = 0, {}
    if ref == "strict_majority":
        lab, n_tie = _binary_labels(v, cfg, br["tie"])
        T, ok = _terms_binary(o, lab)
    elif ref == "prob_label":
        q, n_tie = _prob_labels(v, cfg, br["tie"])
        T, ok = _terms_prob(o, q)
    elif ref in ("loro_min", "loro_max"):
        best = None
        for j in range(v.shape[1]):
            keep = [k for k in range(v.shape[1]) if k != j]
            lab, nt = _binary_labels(v[:, keep], cfg, br["tie"])
            Tj, okj = _terms_binary(o, lab)
            kj = _kappa(Tj)
            if not np.isfinite(kj):
                continue
            if best is None or (kj < best[0] if ref == "loro_min" else kj > best[0]):
                best = (kj, Tj, okj, nt, j)
        if best is None:
            return {"kappa": float("nan"), "upper": float("nan"), "n": 0, "K": None, "n_tie": 0, "conclusion": None}
        _, T, ok, n_tie, jj = best
        extra["left_out_index"] = int(jj)
    else:
        ds = dawid_skene_binary(v)
        T, ok = _terms_prob(o, ds["posterior"])
        extra["ds_converged"] = bool(ds["converged"])
    point, up, K = _upper(T, ok, cl, br["interval"], seed, (br["raters"], br["dup_pair"]), B, cfg)
    concl = None if not np.isfinite(up) else bool(up < cfg.gate)
    return {"kappa": point, "upper": up, "n": int(ok.sum()), "K": K, "n_tie": n_tie, "conclusion": concl, **extra}


def wlu_sources(ctx, comp, status):
    """(평가자 포함, 바이트 동일 쌍) 넷마다 E0a 표 · 원 라벨 · 군집."""
    from . import io_tool as io
    main = list(comp["main"])
    roster = ctx.roster
    allr = sorted(r for r, s in status.items() if roster.get(r, {}).get("kind") == "real" and s.get("status") == "active"
                  and not s.get("exclude_reason"))
    p_all0 = ctx.panel(MAIN, allr) if allr else None
    if p_all0 is not None:
        v0, _ = p_all0.votes(E0A)
        has = [r for j, r in enumerate(allr) if (v0[:, j] != MISSING).any()]
    else:
        has = []
    rater_sets = {"main_complete": main, "all": has}
    ident = {r["row_id"]: r["row_id"] for r in ctx.key_rows if r["kind"] == MAIN}
    src, info = {}, {}
    for rk, raters in rater_sets.items():
        for dk in ("one_unit", "two_units"):
            if not raters:
                continue
            if dk == "one_unit":
                p = ctx.panel(MAIN, raters)
            else:
                p, _lg = io.build_panel(MAIN, ctx.final, ctx.key, ident, ctx.video_table, list(raters), ctx.cfg, ctx.items)
            vp, m = p.votes(E0A, threshold="primary")
            vs, _ = p.votes(E0A, threshold="secondary")
            o = np.asarray(ctx.orig_vector("U6", p.units))[m]
            src[(rk, dk)] = ({"primary": vp, "secondary": vs}, o, p.session_coarse[m])
            info[f"{rk}|{dk}"] = {"n_raters": len(raters), "n_units": int(m.sum())}
    return src, info


def run_wlu(ctx, comp, status, B=None):
    B = int(ctx.cfg.k["B_secondary"]) if B is None else int(B)
    src, info = wlu_sources(ctx, comp, status)
    rows = []
    for bid, br in enumerate(branches()):
        if (br["raters"], br["dup_pair"]) not in src:
            rows.append({**br, "branch": bid, "kappa": float("nan"), "upper": float("nan"), "n": 0, "K": None, "n_tie": 0, "conclusion": None,
                         "why": "평가자 집합이 비었다"})
            continue
        rows.append({**br, "branch": bid, **wlu_branch(br, src, ctx.cfg, ctx.f2_seed, bid, B)})
    return summarize_wlu(rows, B, info)


def summarize_wlu(rows, B, info=None):
    main = next(r for r in rows if all(r[k] == v for k, v in MAIN_BRANCH.items()))
    mc = main["conclusion"]
    defined = [r for r in rows if r["conclusion"] is not None]
    keep = [r for r in defined if r["conclusion"] == mc] if mc is not None else []
    k = np.array([r["kappa"] for r in rows], float)
    g = k[np.isfinite(k)]
    by_dim = {}
    for name, levels in DIMS:
        by_dim[name] = {}
        for lv in levels:
            sub = [r for r in defined if r[name] == lv]
            by_dim[name][lv] = {"n_defined": len(sub), "share_same_as_main": (sum(1 for r in sub if r["conclusion"] == mc) / len(sub))
                                if (sub and mc is not None) else None}
    # 이분 문턱 쌍(나머지 여섯이 같은 두 갈래)에서 κ 가 같은 쌍의 수 — E0a 는 두 범주라 모두 같아야 한다(X-3)
    pair = {}
    for r in rows:
        key = tuple(r[n] for n, _ in DIMS if n != "threshold")
        pair.setdefault(key, []).append(r["kappa"])
    same_pairs = sum(1 for v in pair.values() if len(v) == 2 and (v[0] == v[1] or (np.isnan(v[0]) and np.isnan(v[1]))))
    return {"label": "exploratory (X) — 다중 우주 · 문장 없음 · 주장에 쓰지 않는다(재설계서 v0.4 §8-8)",
            "outcome": "H1 kappa (E0a) — X-1", "rule": "conclusion = one-sided 97.5% upper < gate — X-2", "B": B,
            "n_branches": len(rows), "n_defined": len(defined), "main_branch": {k2: main[k2] for k2 in ("kappa", "upper", "n", "K", "conclusion")},
            "share_same_conclusion": (len(keep) / len(defined)) if (defined and mc is not None) else None,
            "kappa_distribution": ({"min": float(g.min()), "p05": float(np.percentile(g, 5)), "median": float(np.median(g)),
                                    "p95": float(np.percentile(g, 95)), "max": float(g.max())} if g.size else None),
            "by_dimension": by_dim, "threshold_pairs_identical": same_pairs, "threshold_pairs": len(pair),
            "sources": info or {}, "rows": rows}


def run_h3(rows, cfg, seed, B):
    """H3 6 갈래(X-11)."""
    from .external import _aucs, h3
    rr = np.array([[r["r1"], r["r2"], r["r3"]] for r in rows], float)
    sr = np.array([np.nan if r["fail_ref"] else r["score_ref"] for r in rows], float)
    sd = np.array([np.nan if r["fail_dep"] else r["score_dep"] for r in rows], float)
    fr = np.array([bool(r["fail_ref"]) for r in rows])
    fd = np.array([bool(r["fail_dep"]) for r in rows])
    q = (rr < 1).mean(1)
    out = []
    for ev in H3_EVENTS:
        m = h3(rows, cfg, seed, B, mode=ev, tag=f"X|H3|{ev}")
        out.append({"event": ev, "reference": "three_rater_majority", "delta": m["delta"], "lower": m["lower"], "upper": m["upper"]})
        rng = stream(seed, "X", "H3", ev, "prob")
        vals = []
        for _ in range(2000):
            y = (rng.random(len(q)) < q).astype(int)
            a, b = _aucs(sr, sd, y, fr, fd, ev)
            vals.append(a - b)
        v = np.array(vals, float)
        v = v[np.isfinite(v)]
        out.append({"event": ev, "reference": "prob_label", "delta": float(v.mean()) if v.size else float("nan"),
                    "lower": None, "upper": None})
    d = np.array([r["delta"] for r in out], float)
    g = d[np.isfinite(d)]
    return {"label": "exploratory (X) — H3 6 갈래 · 결론 칸 없음(X3 2차 기술)", "n_branches": len(out),
            "main_branch": out[0], "delta_range": {"min": float(g.min()), "max": float(g.max())} if g.size else None, "rows": out}
