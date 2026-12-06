"""F1b — 쪽지 2 §12 «알려진 구현 빈 곳»을 본문대로 채운 결과 함수(2026-11-16 · 담당 A).

근거(본문이 정본 — 자리마다 `구현_대조표_F1b.md` 에 «본문 근거 → 코드 자리 → 시험 이름»):
  ¶3.7 · A-5.5  조정 라벨 ⑥ 은 «모든 확증 · 2차 결과 옆에» · 60편 상한에 걸린 영상은 원 다수결 그대로 + 미조정 수.
                → F1a 추가 쪽지 5 §2 32행(2026-11-17): 조정을 하지 않는다 — ⑥ 은 모든 결과에서 «not done»(note5.col6) ·
                  D25 뒤집힘은 ② ③ ⑤(H2 ② ③) · 명부 not_issued 는 rater_flow 의 명부 평가자 수에 세지 않는다.
  ¶4.6 · 8-4    칸이 붙는 곳: ② ③ → H1 · H2 · C1 · S1 · S3 · ④ ⑧ → H1 · H2 · S1 · S3 · ⑤ → 전부(두 문턱이 있는 문항) ·
                ⑥ → 확증 · 2차 전부 · ⑦ → 탐색(X) · ⑨ → H1 · C1 · S1 · S3.
  D25 · 7-2 553 세 상태 — H1 · H2 · S1 · S3(H2 는 ② ③ ⑧ ④ 만).
  D06 · D08     라벨 기반 추정에서 빠지는 자리: E0a → 전체 S1 · S3 · E0b → 허벅지 S1 · S3 · E0c → 팔 S1 · R 팔 · E0d → R 무릎 ·
                E0b 두 단 관문(뚜렷함만 통과 · G-n) → «뚜렷한 들림»의 허벅지 S1.
  A-5.8         H3 칸 · 짝 규칙 몫 나누기 · 조건 층 · «> 0» 운영점.
  A-5.9 · 6-7   S1 · S2 · S3 · S4 규칙.
  2-2 · A-5.6   관문 밖 기술 문항(3의 5 의 다섯 포함) — α · 구간 · 판정 불가 비율(U2.items).
  9-4           U1 «판정 파일 지문 고정» · U6 «탐색(X)».
본문에 없는 선택(TEMP_*)은 가장 보수적인 쪽을 임시로 두고 `어긋남_목록.md` 맨 위 «메인 결정 필요»에 적었다 — 결과 파일에도
`"temp_choice"` 로 표시한다(값을 고르지 않고 자리를 보이게).
"""
import hashlib
import pathlib
import unicodedata

import numpy as np

from . import agreement as ag
from . import bootstrap as bs
from . import intervals as iv
from .codes import GATE_ITEMS, L_UNJ, MISSING, NA_ITEM, NA_VIDEO, NEG, OCCLUSION, POS, item_exercise
from .columns import dawid_skene_binary, dawid_skene_dichotomized, label_columns, prob_with_half, three_state
from .consensus import label_to_binary, leave_one_out, majority, two_stage
from .external import dichotomize, h3
from .gates import alpha_ci, decision_bounds, na_proportion
from .note5 import NOT_ISSUED, col6
from .seeds import stream
from .uncertainty import HELD, INCONC, REFDEP

# ------------------------------------------------------------------ 임시 선택(본문에 없음 — 메인 결정 필요 · 어긋남_목록.md M-1 ~)
# M-1 S1 · S3 의 «방향» 경계(7-2 553 은 H1 0.40 · H2 · H3 0 만 적었다): S1 = AUC 0.5 · S3 = κ(배포 판정, 패널 다수결) 0.
TEMP_S1_BOUNDARY = 0.5
TEMP_S3_BOUNDARY = 0.0
# M-2 패널 문항 ↔ 기계 문항(B 출력의 item_id) 대응 — 담당 B 다른_담당에게.md ② · 첫 값이 있으면 그것을 쓴다.
TEMP_ITEM_KEYS = {"E0a": ("E0a", "M_OVERALL"), "E0b": ("E0b", "M_THIGH"), "E0c": ("E0c", "M_RANGE"), "E0d": ("E0d", "M_RANGE")}
# M-3 S1 민감도 «가림 때문에 판정 불가 영상»: 평가자 하나라도 G-J 이유 · 그 문항 판정 불가 이유가 가림인 단위(가장 넓게 빼는 쪽).
# M-4 S3 의 «배포 판정»: 전체(E0a)는 S3_브라우저_영상.csv 의 app_verdict(화면 판정 · 게이트 미달 = 판정 없음 — B 추천 ①),
#     없으면 S3_브라우저.csv 의 M_OVERALL verdict_js · 허벅지(E0b)는 M_THIGH 의 verdict_js. 판정 없음은 주 셈에서 빼고 따로 센다.
# M-5 H3 한 평가자씩 빼기의 두 사람 이분화: 둘 다 1 미만이면 결손(«3인 가운데 2인 이상»의 과반 꼴을 둘에 그대로).
TEMP_H3_LOO_RULE = "both_below_1"
# M-6 S4 의 «가동범위만 쓰는 규칙»: M_RANGE 의 flag(1차 문턱) — 문턱이 비어 있으면 «입력 없음»으로 둔다.
S1_ITEMS = ("E0a", "E0b", "E0c")          # D06: E0d 는 R 무릎만(S1 에 넣지 않는다 — 찍힌 secondary.s1 은 E0b · E0c · E0d 였다)
S3_ITEMS = ("E0a", "E0b")                 # D06: E0a → 전체 S3 · E0b → 허벅지 S3
PIPELINES = ("mediapipe", "rtmpose")      # 배포 · 참조


def _nanmean(x):
    a = np.asarray(x, float)
    a = a[np.isfinite(a)]
    return float(a.mean()) if a.size else float("nan")


def _side(boundary, greater=True):
    def f(v):
        if v is None or not np.isfinite(v):
            return None
        return bool(v > boundary) if greater else bool(v < boundary)
    return f


# ------------------------------------------------------------------ H1 갈래 기준값 둘(부록 B «H1b AUC 낮음 규칙» · «H1d 흩어짐 폭 규칙»)
# 규칙 글: «… taking the smallest value over the prespecified design cells for the number of raters fixed at U1» ·
#          «… for the number of raters fixed at U1». 값은 F1b 가 찍힌 sim.rules(SPEC 7c1e2466… · F1a 시드)로 낸 것 —
#          출력 `A_F1b_분석코드/_규칙값/출력/규칙값_na_cap_auc_low_spread.json`(sha256 앞 16 ada14811d53ddf9b):
#          auc_low = value_by_alpha_m["a0.4|m<m>"]["0.025"](네 칸 최솟값) · spread = spread["a0.4|m<m>|tau0.5"]["sd"]["median"].
# 설정 칸(h1_auc_low_value · h1_spread_value)은 수 하나라서 계획한 평가자 수 7 의 값을 넣는다(모의칸_결정_F1b.json).
# 설정값이 이 표의 7 값과 같을 때만 U1 평가자 수로 표에서 고른다 — 다른 값(시험 · 민감도 사본)이면 설정값 그대로 쓴다.
H1_RULE_SOURCE = {"file": "_규칙값/출력/규칙값_na_cap_auc_low_spread.json", "sha256_16": "ada14811d53ddf9b",
                  "spec_sha256": "7c1e24660ce4a32b110504a1b686a5d5b249aec63d80ef604dbe804ab376817d", "seed": 9191490412135926129}
H1_RULE_BY_M = {5: {"auc_low": 0.920370136683422, "spread": 0.14697100066053603},
                7: {"auc_low": 0.9459856273783835, "spread": 0.15185096952915791}}
H1_RULE_PLANNED_M = 7


def h1_rule_values(cfg, m):
    """H1b · H1d 갈래 기준값 — U1 에서 정해진 평가자 수 m 의 규칙값(부록 B). 돌려주는 사전은 결과 H1.rule_values_used 로 남는다."""
    a, s = cfg.get("h1_auc_low_value"), cfg.get("h1_spread_value")
    out = {"m_at_U1": int(m), "config": {"auc_low": a, "spread": s}, "rule_source": H1_RULE_SOURCE}
    if a is None or s is None:
        out.update(source="config — 결정 전(모의 · --allow-undecided)", auc_low=a, spread=s)
        return out
    plan = H1_RULE_BY_M[H1_RULE_PLANNED_M]
    if float(a) != plan["auc_low"] or float(s) != plan["spread"]:
        out.update(source="config — F1b 규칙값(m 7)과 다른 설정값을 그대로(시험 · 민감도 사본)", auc_low=float(a), spread=float(s))
        return out
    use = int(m) if int(m) in H1_RULE_BY_M else H1_RULE_PLANNED_M
    out.update(source="F1b 규칙값 표(부록 B — U1 평가자 수의 값)", m_used=use,
               auc_low=H1_RULE_BY_M[use]["auc_low"], spread=H1_RULE_BY_M[use]["spread"])
    if use != int(m):
        out["temp_choice"] = ["M-7 U1 평가자 수가 사전 지정 칸(5 · 7) 밖 — 7 의 값(임시 · 메인 결정 필요)"]
    return out


# ------------------------------------------------------------------ U1 «판정 파일 지문 고정»(9-4) · 보정 기록 파일 대조(G-P)
def judgment_fingerprint(path):
    """판정 파일(서버 폴더 또는 내보내기 폴더)의 파일마다 sha256 을 상대 경로(NFC)와 함께 묶은 지문 · 파일 수."""
    p = pathlib.Path(path)
    if p.is_dir():
        files = sorted((x for x in p.rglob("*") if x.is_file() and x.name != ".DS_Store"),
                       key=lambda x: unicodedata.normalize("NFC", str(x.relative_to(p))))
        rel = lambda x: unicodedata.normalize("NFC", str(x.relative_to(p)))
    elif p.is_file():
        files, rel = [p], (lambda x: unicodedata.normalize("NFC", x.name))
    else:
        return {"files": 0, "sha256": None}
    h = hashlib.sha256()
    for f in files:
        h.update(rel(f).encode("utf-8") + b"\0" + hashlib.sha256(f.read_bytes()).hexdigest().encode() + b"\n")
    return {"files": len(files), "sha256": h.hexdigest()}


def calibration_record_check(run_input, base_dir):
    """실행_입력 calibration_record 에 path 가 있으면 그 파일의 sha256 을 record_sha256 과 맞댄다(없으면 «있음»만 본 사실을 적는다)."""
    cr = run_input.get("calibration_record") or {}
    path = cr.get("path")
    if not path:
        return {"checked": False, "why": "calibration_record.path 없음 — record_sha256 이 있는지만 봤다(composition.gate_gp)"}
    p = pathlib.Path(path)
    if not p.is_absolute():
        p = pathlib.Path(base_dir) / p
    if not p.exists():
        return {"checked": True, "match": False, "why": "보정 기록 파일이 없다"}
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    return {"checked": True, "match": got == cr.get("record_sha256"), "why": "" if got == cr.get("record_sha256") else "지문이 다르다"}


# ------------------------------------------------------------------ 흐름(STARD 19 · 원고 Results A 표) — 열쇠는 더하기만
def unit_flow(p, cfg):
    """U2.flow: 주 패널의 줄 · 단위와, 문항마다 두 단계 다수결(4-9 346 · 설정 m_rule · label_min_judges)의 갈래 수.
    맨 위 n_judgeable · n_unjudgeable · n_uncertain 은 전체 판정(E0a) 단위 수 — by_item 에 네 관문 문항."""
    from .consensus import two_stage
    from .codes import L_UNC, L_UNJ, L_NONE
    mr, mj = cfg.get("m_rule"), int(cfg.k["label_min_judges"])
    out = {"unit": "unit (video after merging byte-identical copies) × item · main panel · two-stage majority (4-9)",
           "n_rows": int(sum(len(p.unit_rows.get(u, [u])) for u in p.units)), "n_units": int(len(p.units)), "by_item": {}}
    for it in GATE_ITEMS:
        if it not in p.codes or it == "G-J":
            continue
        v, _ = p.votes(it)
        lab, unc_j, *_ = two_stage(v, mr, mj)
        e = {"n_units": int(len(lab)), "n_judgeable": int(((lab == POS) | (lab == NEG)).sum()),
             "n_unjudgeable": int((lab == L_UNJ).sum()), "n_uncertain": int((lab == L_UNC).sum()),
             "n_judgeability_uncertain": int(unc_j.sum()), "n_no_votes": int((lab == L_NONE).sum())}
        # 덧붙임(문헌 E 필요한_열쇠 2절 «영상 단위 다수결 동수 수 · 비율»): 동수(uncertain) 단위 / 그 문항의 모든 단위
        e["uncertain_proportion"] = e["n_uncertain"] / e["n_units"] if e["n_units"] else None
        out["by_item"][it] = e
    top = out["by_item"].get("E0a") or {}
    for k in ("n_judgeable", "n_unjudgeable", "n_uncertain", "n_judgeability_uncertain", "uncertain_proportion"):
        out[k] = top.get(k)
    out["uncertain_definition"] = "two-stage majority (4-9) ended without a majority (tie) — n_uncertain / n_units of that item"
    return out


def rater_flow(status, run_input):
    """U1.flow: 판정 자료로 셀 수 있는 평가자 흐름만(동의는 판정 자료에 없다 — F2 운영 기록). 철회 · 제외 · 완료는 U1.composition.
    쪽지 5 §2 34행: 링크를 건네지 않은 기호(not_issued)는 raters_in_roster 에 세지 않고 n_not_issued 로 따로 낸다."""
    real = [s for s in status.values() if s["status"] != NOT_ISSUED]
    pr = (run_input.get("calibration_record") or {}).get("passed_round")
    out = {"raters_in_roster": len(real), "n_not_issued": sum(1 for s in status.values() if s["status"] == NOT_ISSUED),
           "raters_calibration_ended": sum(1 for s in real if s["cal_rounds_ended"] >= 1),
           "raters_passed_calibration": (sum(1 for s in real if s["cal_rounds_ended"] >= int(pr)) if pr else None),
           "passed_calibration_rule": "보정은 패널 단위로 통과한다(4-4 308) — 통과한 바퀴(calibration_record.passed_round)까지 끝낸 평가자 수",
           "raters_consented_why_absent": "동의(평가 도구 첫 화면)는 판정 자료에 없다 — F2(메인 운영 기록)의 열쇠로"}
    # 덧붙임(C 필요한_열쇠 91행 · 11-18): 1바퀴(맞춰 보기) 회차를 끝내(ended) 채택 자료에 남은 평가자 수 — raters_calibration_ended 와
    # 같은 셈(composition.py 44–45행 · 연습으로 돌린 회차는 채택 자료에 없다)을 원고가 부르는 이름으로 함께 낸다
    out["raters_finished_practice"] = out["raters_calibration_ended"]
    out["raters_finished_practice_rule"] = "real raters with at least one ended calibration (practice) round in the adopted export"
    return out


# ------------------------------------------------------------------ ⑥ 조정 라벨(문항마다) — 쪽지 5 §2 32행: 조정을 하지 않는다
def adjud_matrix(ctx, main, p, item, threshold="primary"):
    """쪽지 5 뒤: 조정 자료를 읽지 않고 늘 None(열 ⑥ 은 모든 결과에서 «not done» — note5.col6). 판정 자료에 조정 회차가 있어도
    쓰지 않는다 — 있는지는 U1.amendment_1117 이 센다. (11-16 판은 조정 묶음의 그 문항 표를 냈다.)"""
    return None


def adjud_label(A, cfg):
    if A is None:
        return None
    return label_to_binary(majority(A, cfg.get("m_rule"), int(cfg.k["label_min_judges"])))


def n_not_adjudicated_cap(out_dir):
    """쪽지 5 뒤: 조정 목록을 만들지 않으므로 늘 None(조정 요약 파일을 읽지 않는다). (11-16 판은 60편 상한에 걸린 영상 수를 냈다.)"""
    return None


# ------------------------------------------------------------------ U2 관문 밖 기술 문항(2-2 · A-5.6)
def descriptive_items(p, cfg, seed, B2):
    out = {}
    form = cfg.get("cluster_form")
    for it in p.codes:
        if it in GATE_ITEMS or "@" in it:
            continue
        v, mask = p.votes(it)
        ci = alpha_ci(v, p.session_coarse[mask], p.session_fine[mask], seed, f"items|{it}", B2, form)
        lo, hi, parts = decision_bounds(ci, cfg.get("cluster_for_decision"))
        lab = label_to_binary(majority(v, cfg.get("m_rule"), int(cfg.k["label_min_judges"])))
        out[it] = {"exercise": item_exercise(it), "n_units": int(v.shape[0]), "alpha": ci["point"],
                   "interval_lo": lo, "interval_hi": hi, "interval_parts": parts,
                   "video": {"lo": ci["video"]["lo"], "hi": ci["video"]["hi"]},
                   "coarse": {"lo": (ci.get("coarse") or {}).get("lo"), "hi": (ci.get("coarse") or {}).get("hi")},
                   "na_proportion": na_proportion(v, cfg.get("na_denominator")),
                   "majority_pos": int((lab == POS).sum()), "majority_neg": int((lab == NEG).sum()),
                   "note": "기술(관문 아님) — 판정 · 문장 없음"}
    return out


# ------------------------------------------------------------------ C1 칸(② ③ ⑥ ⑨ — 8-4) · R 칸(⑤ ⑥)
def _bin_rater(col):
    return np.where((col == POS) | (col == NEG), col, MISSING)


def _c1_meanD(o, votes, refs):
    D = [ag.cohen_kappa(o, refs[j]) - ag.cohen_kappa(_bin_rater(votes[:, j]), refs[j]) for j in range(votes.shape[1])]
    return _nanmean(D)


def _kappa_rows(a, L):
    """κ(a, L_r) 를 행마다 — a (N,) · L (R, N) · 0/1 밖은 결측."""
    a = np.asarray(a)
    L = np.asarray(L)
    ok = ((a == 0) | (a == 1))[None, :] & ((L == 0) | (L == 1))
    a1 = (a == 1)[None, :]
    t = np.stack([(ok & a1 & (L == 1)).sum(1), (ok & a1 & (L == 0)).sum(1), (ok & ~a1 & (L == 1)).sum(1),
                  (ok & ~a1 & (L == 0)).sum(1)], 1).astype(float)
    return ag.kappa_from_counts(t)


def c1_columns(votes, o, raters, cfg, seed, point, adjA=None, n_cap=None, reps=2000, loo_votes=None, loo_raters=None):
    """C1(평균 D) 의 라벨 불확실성 칸. 참조 라벨 = 평가자 j 를 뺀 다수결 M₋ⱼ(A-2 7) 이므로 칸은 M₋ⱼ 를 바꾼다:
    ② M₋ⱼ 대신 j 를 뺀 확률 라벨(Bernoulli 기대 · 0.5 규칙은 설정대로) · ③ 평가자 하나를 패널에서 빼고 C1 을 다시 ·
    ⑥ 은 «not done»(쪽지 5 §2 32행 — 조정을 하지 않는다) · ⑨ M₋ⱼ 의 판정 불가를 «부정확» · «정확»으로.
    방향 = 평균 D < 0(D20 의 경계 0).
    loo_votes · loo_raters(F1b 홀수 규칙 고침 · 11-22): 홀수 규칙으로 뺀 사람이 있으면 ③ 만 그 표(같은 행 · 주 패널 + 뺀 사람)에서
    한 사람씩 빼고 C1 을 다시 낸다 — 뺀 사람을 다시 뺀 판이 주 C1 과 같은 표다."""
    side = _side(0.0, greater=False)
    d1 = side(point)
    mr, mj = cfg.get("m_rule"), int(cfg.k["label_min_judges"])
    J = votes.shape[1]
    loo = [majority(np.delete(votes, j, 1), mr, mj) for j in range(J)]
    refs = [label_to_binary(l) for l in loo]
    flip = lambda v: None if side(v) is None or d1 is None else bool(side(v) != d1)
    out = {"①": {"value": point, "direction": d1}}
    # ②
    rng = stream(seed, "col2", "C1")
    acc = np.zeros(reps)
    cnt = np.zeros(reps)
    n_half = {"tie": 0, "m_u_1_2": 0, "m_u_0": 0}
    for j in range(J):
        q, nh = prob_with_half(np.delete(votes, j, 1), cfg)
        for k in n_half:
            n_half[k] += nh[k]
        ok = np.isfinite(q)
        L = np.full((reps, len(q)), MISSING)
        L[:, ok] = (rng.random((reps, int(ok.sum()))) < q[ok][None, :]).astype(int)
        dj = _kappa_rows(o, L) - _kappa_rows(_bin_rater(votes[:, j]), L)
        good = np.isfinite(dj)
        acc[good] += dj[good]
        cnt[good] += 1
    with np.errstate(invalid="ignore", divide="ignore"):
        per = np.where(cnt > 0, acc / cnt, np.nan)
    v2 = _nanmean(per)
    out["②"] = {"value": v2, "direction": side(v2), "flip": flip(v2), "n_half_summed_over_versions": n_half,
                "method": "monte_carlo", "uncertain": cfg.get("prob_label_uncertain")}
    # ③(F1b 홀수 규칙 고침: 뺀 사람이 있으면 주 패널 + 뺀 사람의 표에서 · 없으면 votes · raters 그대로)
    v3, r3 = (votes, raters) if loo_votes is None else (np.asarray(loo_votes), list(loo_raters))
    J3 = v3.shape[1]
    per3, k = {}, 0
    for r_out in range(J3):
        keep = [x for x in range(J3) if x != r_out]
        vv = v3[:, keep]
        refs3 = [label_to_binary(majority(np.delete(vv, j, 1), mr, mj)) for j in range(len(keep))]
        v = _c1_meanD(o, vv, refs3)
        per3[r3[r_out]] = {"value": v, "direction": side(v)}
        f = flip(v)
        if f is None or f:
            k += 1
    out["③"] = {"versions": per3, "k_flipped": k, "m": J3, "flip": bool(2 * k > J3)}
    if loo_votes is not None:
        from .odd_rule import BASIS, NOTE
        out["③"]["raters"] = {"basis": BASIS, "raters_n": J3, "note": NOTE}
    out["⑤"] = {"applicable": False, "why": "E0a 는 등급이 없다(두 문턱 없음)"}
    # ⑥ — 쪽지 5 §2 32행: 모든 결과에서 «not done»(adjA · n_cap 는 받기만 하고 쓰지 않는다)
    out["⑥"] = col6()
    # ⑨
    out["⑨"] = {}
    for name, val in (("as_incorrect", POS), ("as_correct", NEG)):
        refs9 = [np.where(loo[j] == L_UNJ, val, refs[j]) for j in range(J)]
        v9 = _c1_meanD(o, votes, refs9)
        out["⑨"][name] = {"value": v9, "n_filled_summed_over_versions": int(sum(int((loo[j] == L_UNJ).sum()) for j in range(J)))}
    out["scope"] = "8-4: C1 에는 ② ③ ⑤ ⑥ ⑨ — ④ ⑧ 은 붙지 않고 세 상태(D25)도 C1 에는 없다"
    return out


def r_columns(ctx, main, p, o_full, cfg, r_res):
    """R(D29) 의 ⑤(두 문턱) · ⑥(조정 라벨 — 쪽지 5 §2 32행 뒤 «not done») — R 은 세 상태가 없어 값만 싣는다(방향 · 뒤집힘 없음)."""
    out = {}
    mr, mj = cfg.get("m_rule"), int(cfg.k["label_min_judges"])
    for item, ex in (("E0c", "arm"), ("E0d", "knee")):
        if not (r_res.get(item) or {}).get("label_based"):
            out[item] = {"label_based": False}
            continue
        _, mb = p.votes(item)
        vb2, _ = p.votes(item, "secondary")
        va, _ = p.votes("E0a", units_mask=p.exercise == ex)
        lb2 = label_to_binary(majority(vb2, mr, mj))
        la = label_to_binary(majority(va, mr, mj))
        o = np.asarray(o_full)[mb]
        res = {"label_based": True}
        for name, a in (("orig_vs_band", o), ("panel_overall_vs_band", la)):
            res[name] = {"⑤": {"value": ag.cohen_kappa(a, lb2), "threshold": "secondary band_positive"}, "⑥": col6()}
        out[item] = res
    return out


# ------------------------------------------------------------------ 결과마다 칸 + 세 상태(S1 · S3 공통 틀)
def result_columns(votes, cfg, seed, tag, stat, conclude, side, raters, votes2, adj_lab, n_cap, valid, B2, main_conclusion,
                   loo=(None, None)):
    """loo = (표, 평가자) — F1b 홀수 규칙 고침(11-22): 뺀 사람이 있을 때 ③ 의 표(odd_rule.loo_votes) · 없으면 (None, None)."""
    cols = label_columns(votes, cfg, seed, tag, stat, conclude, side, raters, votes2=votes2, adjud_lab=adj_lab,
                         n_not_adjudicated=n_cap, valid=valid, B2=B2, loo_votes=loo[0], loo_raters=loo[1])
    st, why = three_state(cols, main_conclusion)
    return cols, {"state": st, "why": why}


def _interval_lower(point, draws_v, draws_c, form, K, level=0.95):
    sv = bs.summarize(point, draws_v, "percentile", level=level)
    sc = bs.summarize(point, draws_c, form, K=K, level=level) if K and K >= 2 else {"lo": float("nan"), "hi": float("nan")}
    lo = np.nanmin([sv["lo"], sc["lo"]]) if np.isfinite([sv["lo"], sc["lo"]]).any() else float("nan")
    hi = np.nanmax([sv["hi"], sc["hi"]]) if np.isfinite([sv["hi"], sc["hi"]]).any() else float("nan")
    return float(lo), float(hi), sv, sc


def _boot_stat(stat_idx, n, cl, rng_v, rng_c, B):
    """단위 · 군집 부트스트랩으로 stat_idx(첨자) 의 분포 — 두 꼴 다."""
    dv = np.array([stat_idx(rng_v.integers(0, n, n)) for _ in range(B)]) if n else np.array([])
    labs = np.unique(np.asarray(cl).astype(str))
    byc = {c: np.flatnonzero(np.asarray(cl).astype(str) == c) for c in labs}
    dc = np.empty(B)
    for b in range(B):
        pick = rng_c.integers(0, len(labs), len(labs))
        dc[b] = stat_idx(np.concatenate([byc[labs[k]] for k in pick]))
    return dv, dc, len(labs)


# ------------------------------------------------------------------ S1(A-5.9 · 2-2 124 · D06 · D08 · D27)
def _rows_for(rows, item):
    """B 출력에서 이 패널 문항의 기계 줄 열쇠(TEMP_ITEM_KEYS) — 처음으로 줄이 있는 열쇠."""
    for key in TEMP_ITEM_KEYS.get(item, (item,)):
        if any(k[1] == key for k in rows):
            return key
    return None


def fail_counts(fl, lab):
    """→ (라벨 양성 · 음성 단위 가운데 실패 수, 모든 단위 가운데 실패 수). 실패 = 검출 실패 또는 줄 없음(_scores 의 fl)."""
    fl = np.asarray(fl, bool)
    lab = np.asarray(lab)
    return int((fl & ((lab == POS) | (lab == NEG))).sum()), int(fl.sum())


def _scores(rows, rep, key, pl, cond):
    sc = np.full(len(rep), np.nan)
    fl = np.zeros(len(rep), bool)
    missing_row = 0
    blank = 0
    for k, r in enumerate(rep):
        row = rows.get((r, key, pl, cond))
        if row is None:
            fl[k] = True
            missing_row += 1
            continue
        fl[k] = row["fail"]
        if not row["fail"]:
            sc[k] = row["score"]
            if not np.isfinite(row["score"]):
                blank += 1
    return sc, fl, missing_row, blank


def s1_f1b(ctx, main, p, rows, cfg, seed, B2, states, b2_two_stage, loo_panel=None):
    """S1 문항(E0a 전체 · E0b 허벅지 · E0c 팔)마다 두 파이프라인 AUC(짝 규칙) · 영상 + 세션 군집 구간 · 정밀도(D27) · ΔAUC + MDD ·
    DE* · 칸 전부(8-4) · 세 상태(D25) · 민감도 판(A-5.9) · 보기별 AUC(표만).
    loo_panel(F1b 홀수 규칙 고침 · 11-22): 홀수 규칙으로 뺀 사람이 있으면 ③ 은 주 패널 + 뺀 사람에서(odd_rule)."""
    from .odd_rule import loo_votes
    out = {}
    w = float(cfg.k["precision_width"])
    form = cfg.get("cluster_form")
    mr, mj = cfg.get("m_rule"), int(cfg.k["label_min_judges"])
    n_cap = n_not_adjudicated_cap(ctx.out)
    for item in S1_ITEMS:
        thr = "primary"
        if states.get(item) != "pass":
            if item == "E0b" and b2_two_stage:
                thr = "secondary"            # D08 — «뚜렷한 들림»의 허벅지 S1(2차)
            else:
                out[item] = {"label_based": False, "why": f"관문 {states.get(item)} — D06 · D07 로 라벨 기반 추정에서 뺀다"}
                continue
        key = _rows_for(rows, item)
        if key is None:
            out[item] = {"label_based": True, "available": False, "why": "WLU_파이프라인.csv 에 이 문항 줄이 없다(TEMP_ITEM_KEYS)"}
            continue
        v, mask = p.votes(item, thr)
        v2, _ = p.votes(item, "secondary" if thr == "primary" else "primary")
        lab = label_to_binary(majority(v, mr, mj))
        units = p.units[mask]
        rep = [p.rep_row.get(u, u) for u in units]
        cl = p.session_coarse[mask]
        has_grades = item != "E0a"
        A = adjud_label(adjud_matrix(ctx, main, p, item, thr), cfg)
        res = {"label_based": True, "threshold": thr, "machine_item": key, "temp_choice": ["M-2 문항 대응"],
               "n_units": int(len(units)), "n_pos": int((lab == POS).sum()), "n_neg": int((lab == NEG).sum())}
        draws = {}
        for pl in PIPELINES:
            sc, fl, n_missing, n_blank = _scores(rows, rep, key, pl, "main")
            if n_blank:
                res[pl] = {"available": False, "why": f"실패가 아닌 줄에 연속 점수가 빈 칸 {n_blank}개(B 다른_담당에게 ③ — 점수 정의 대기)"}
                continue
            sc0 = np.where(fl, 0.0, sc)
            from .secondary import auc_ci
            a = auc_ci(sc0, lab, fl, cl, seed, f"S1|{item}|{thr}|{pl}", B2, form)
            draws[pl] = a.pop("_draws_v")
            a["precision"] = "estimate" if a["width"] <= w else "not_determinable"
            a["sentence"] = "N0" if a["precision"] == "estimate" else "S1x"
            a["n_missing_rows"] = n_missing
            # 덧붙임(문헌 E 2절 «짝 규칙으로 빠진 검출 실패 수»): AUC 에 드는 단위(라벨 양성 · 음성) 가운데 실패(줄 없음 포함) —
            # 짝 규칙(A-2 6)에서 그 단위가 낀 양성–음성 짝은 0.5 · n_fail_all_units 는 라벨과 무관한 모든 단위
            a["n_fail"], a["n_fail_all_units"] = fail_counts(fl, lab)
            share, succ = ag.auc_failure_share(sc0, lab, fl)
            a["failure_pairs_share"], a["auc_success_pairs"] = share, succ

            def stat(L, idx, sc0=sc0, fl=fl):
                if idx is None:
                    return ag.auc_pair_rule(sc0, L, fl)
                return ag.auc_pair_rule(sc0[idx], np.asarray(L)[idx], fl[idx])

            def conclude(L, idx, tag, sc0=sc0, fl=fl):
                Ls = np.asarray(L)[idx]
                s, f, c = sc0[idx], fl[idx], cl[idx]
                ok = (Ls == POS) | (Ls == NEG)
                s, f, c, Ls = s[ok], f[ok], c[ok], Ls[ok]
                a0 = ag.auc_pair_rule(s, Ls, f)
                if not np.isfinite(a0):
                    return a0, None
                dv, dc, K = _boot_stat(lambda ii: ag.auc_pair_rule(s[ii], Ls[ii], f[ii]), len(s), c,
                                       stream(seed, "boot", tag, "video"), stream(seed, "boot", tag, "cluster"), B2)
                lo, _, _, _ = _interval_lower(a0, dv, dc, form, K)
                return a0, (bool(lo > TEMP_S1_BOUNDARY) if np.isfinite(lo) else None)

            main_concl = bool(a["lo"] > TEMP_S1_BOUNDARY) if np.isfinite(a["lo"]) else False
            valid = np.ones(len(units), bool)
            cols, state = result_columns(v, cfg, seed, f"S1|{item}|{thr}|{pl}", stat, conclude, _side(TEMP_S1_BOUNDARY), main,
                                         v2 if has_grades else None, A, n_cap, valid, B2, main_concl,
                                         loo=loo_votes(loo_panel, p, item, thr))
            a["columns"] = cols
            a["conclusion_lower_above_0_5"] = main_concl
            a["state"] = state
            a["temp_choice"] = ["M-1 방향 경계 AUC 0.5"]
            res[pl] = a
        if all(pl in draws for pl in PIPELINES):
            d = res["rtmpose"]["auc"] - res["mediapipe"]["auc"]
            se = float(np.nanstd(draws["rtmpose"] - draws["mediapipe"], ddof=1))
            res["delta"] = {"rtmpose_minus_mediapipe": d, "se_video": se,
                            "mdd": (iv.z_of(0.025) + iv.z_of(1 - float(cfg.k["mdd_power"]))) * se}
            K = len(np.unique(cl.astype(str)))
            sizes = np.unique(cl.astype(str), return_counts=True)[1]
            from .secondary import de_star_row
            res["DE_star"] = de_star_row(f"S1|{item}", d, se, len(units), K, sizes)
        res["sentences"] = sorted({res[pl]["sentence"] for pl in PIPELINES if isinstance(res.get(pl), dict) and "sentence" in res[pl]})
        if min(res["n_pos"], res["n_neg"]) < int(cfg.k["gn_min"]):
            res["sentences"].append("N1")
        res["sensitivity_versions"] = s1_sensitivity(p, rows, key, item, thr, lab, mask, cl, seed, B2, form)
        res["view_auc_table_only"] = s1_view_table(p, rows, key, lab, mask, rep)
        out[item] = res
    return out


def _auc_version(rows, rep, key, lab, keep, cl, seed, tag, B2, form, cond="main"):
    from .secondary import auc_ci
    out = {}
    for pl in PIPELINES:
        sc, fl, _, n_blank = _scores(rows, [r for r, k in zip(rep, keep) if k], key, pl, cond)
        if n_blank or not keep.any():
            out[pl] = {"available": False, "why": "연속 점수 없음" if n_blank else "남는 단위 없음"}
            continue
        if not any(rows.get((r, key, pl, cond)) is not None for r in rep):
            out[pl] = {"available": False, "why": f"조건 {cond} 줄 없음"}
            continue
        a = auc_ci(np.where(fl, 0.0, sc), lab[keep], fl, cl[keep], seed, tag + "|" + pl, B2, form)
        a.pop("_draws_v", None)
        out[pl] = {"auc": a["auc"], "lo": a["lo"], "hi": a["hi"], "n_pos": a["n_pos"], "n_neg": a["n_neg"]}
    out["n_units"] = int(keep.sum())
    return out


def s1_sensitivity(p, rows, key, item, thr, lab, mask, cl, seed, B2, form):
    rep = [p.rep_row.get(u, u) for u in p.units[mask]]
    out = {}
    # (가) «가림 때문에» 판정 불가 표가 하나라도 있는 단위를 뺀 판(TEMP M-3)
    gj = p.gj_reason[mask]
    ir = p.item_reason.get(item)
    occl = np.array([any(x == OCCLUSION for x in row) for row in gj], bool)
    if ir is not None:
        occl |= np.array([any(x == OCCLUSION for x in row) for row in ir[mask]], bool)
    out["excl_masking_unjudgeable"] = _auc_version(rows, rep, key, lab, ~occl, cl, seed, f"S1s|{item}|occl", B2, form)
    out["excl_masking_unjudgeable"]["n_excluded"] = int(occl.sum())
    out["excl_masking_unjudgeable"]["temp_choice"] = ["M-3"]
    jc = p.attrs.get("occl_joint_cover")
    if jc is None:
        for k in ("excl_joint_cover_over_0_10", "excl_top10pct_masking_burden"):
            out[k] = {"available": False, "why": "영상표에 occl_joint_cover 칸 없음(가림 기록 — 입력_규격 2-2)"}
    else:
        jcm = np.asarray(jc, float)[mask]
        k1 = ~(jcm > 0.10)
        out["excl_joint_cover_over_0_10"] = _auc_version(rows, rep, key, lab, k1, cl, seed, f"S1s|{item}|jc10", B2, form)
        out["excl_joint_cover_over_0_10"]["n_excluded"] = int((~k1).sum())
        fin = jcm[np.isfinite(jcm)]
        cut = np.percentile(fin, 90) if fin.size else np.inf
        k2 = ~(jcm >= cut) if fin.size else np.ones(len(jcm), bool)
        out["excl_top10pct_masking_burden"] = _auc_version(rows, rep, key, lab, k2, cl, seed, f"S1s|{item}|top10", B2, form)
        out["excl_top10pct_masking_burden"]["n_excluded"] = int((~k2).sum())
    refs = p.attrs.get("occl_ref_item")
    if refs is None:
        out["excl_masking_landmark_item"] = {"available": False, "why": "영상표에 occl_ref_item 칸 없음"}
    else:
        rm = np.array([item in str(x).split(";") for x in np.asarray(refs, dtype=object)[mask]], bool)
        out["excl_masking_landmark_item"] = _auc_version(rows, rep, key, lab, ~rm, cl, seed, f"S1s|{item}|ref", B2, form)
        out["excl_masking_landmark_item"]["n_excluded"] = int(rm.sum())
    out["F-c_input"] = _auc_version(rows, rep, key, lab, np.ones(len(rep), bool), cl, seed, f"S1s|{item}|Fc", B2, form, cond="F-c")
    return out


def s1_view_table(p, rows, key, lab, mask, rep):
    """보기별 AUC(표만 · 그림 없음 · A-5.3) — 단위의 보기 = 평가자가 적은 보기 가운데 가장 많은 것(같으면 사전순 첫째)."""
    vw = p.view[mask]
    out = {}
    unit_view = []
    for row in vw:
        vals = [x for x in row if x]
        if not vals:
            unit_view.append("")
            continue
        u, c = np.unique(np.array(vals, dtype=str), return_counts=True)
        unit_view.append(str(u[np.argmax(c)]))
    unit_view = np.array(unit_view)
    for view in sorted(set(unit_view.tolist()) - {""}):
        keep = unit_view == view
        rr = [r for r, k in zip(rep, keep) if k]
        ent = {"n_units": int(keep.sum())}
        for pl in PIPELINES:
            sc, fl, _, n_blank = _scores(rows, rr, key, pl, "main")
            ent[pl] = float("nan") if n_blank else ag.auc_pair_rule(np.where(fl, 0.0, sc), lab[keep], fl)
        out[view] = ent
    return out


# ------------------------------------------------------------------ S2(A-5.9 · 6-4 · D28)
S2_DESCRIPTIVE_ONLY = {"F-c"}                      # 재설계서 425행 «기술로만(순환 금지 규칙 ①)»
S2_VARIANT_BASE = {"mediapipe_image": "mediapipe", "mediapipe_index0": "mediapipe", "rtmpose_realigned": "rtmpose"}   # B s2_flips.py 와 같은 짝


S2_OLD_RULE = "F-a: main ↔ F-a · 그 밖: F-a ↔ 조건(재설계서 423행 · WLU 는 이 연구가 쓴 사본 ↔ F-a)"
S2_TABLE_RULE = ("기준 = 같은 입력 사본의 기본 파이프라인(B WLU_S2_기준.csv 의 baseline 칸 · 메인 11-17 결정 · 어긋남 N-13). "
                 "extra_baseline 이 있는 조건은 첫 구현의 비교(그 기준 조건과 견줌)를 덧칸(extra)으로 함께 낸다 — "
                 "다시 인코딩 효과가 섞인 비교라 요약 셈(*_cells · n_equivalent · n_not_shown · sentences)에 넣지 않는다")


def s2_cells(rows, c, base, by_c, items, row_cl, row_ex, cfg):
    """조건 c 를 기준 조건 base 와 견준 칸들 {"<파이프라인>|<문항>": 칸} — 판정(verdict)까지 붙이고 셈은 부른 쪽이 한다."""
    from .secondary import s2_equivalence
    ent = {}
    for pl in sorted(by_c[c]):
        bp = pl if pl in by_c[base] else S2_VARIANT_BASE.get(pl, "rtmpose")
        for name, it in items:
            key = _rows_for(rows, it)
            if key is None:
                continue
            ex = item_exercise(it)
            flips, cls, fail_c, fail_b, no_flag, not_in_panel, n_rows = [], [], 0, 0, 0, 0, 0
            for (r, k, pl2, cond), row in rows.items():
                if k != key or pl2 != pl or cond != c:
                    continue
                if r not in row_cl:
                    not_in_panel += 1      # 영상표에 없거나(vt) 패널 밖(옛 꼴) · 세션이 빈 줄
                    continue
                if ex is not None and row_ex.get(r) != ex:
                    continue
                b = rows.get((r, key, bp, base))
                if b is None:
                    continue
                n_rows += 1
                if row["fail"]:
                    fail_c += 1
                    continue
                if b["fail"]:
                    fail_b += 1
                    continue
                if row.get("flag") is None or b.get("flag") is None:
                    no_flag += 1
                    continue
                flips.append(int(row["flag"] != b["flag"]))
                cls.append(row_cl[r])
            if not n_rows:
                continue
            if flips:
                e = s2_equivalence(np.array(flips), np.array(cls), cfg)
            else:
                e = {"n": 0, "flips": 0, "equivalent": False, "sentences": ["S2n"], "why": "비교할 판정 없음(flag 칸 · 실패)"}
            e.update({"baseline": base, "vs_baseline_pipeline": bp, "fail_condition": fail_c, "fail_baseline": fail_b, "no_flag": no_flag,
                      "rows_not_in_panel": not_in_panel, "rows": n_rows,
                      "n_clusters": int(len(set(cls))) if flips else 0})
            if c in S2_DESCRIPTIVE_ONLY:
                e["descriptive_only"] = True          # 재설계서 425행 F-c «기술로만(순환 금지 ①)» — 동등 셈에 넣지 않는다
                e["verdict"], e["why_not_judged"] = "not_judged", "descriptive_only(F-c)"
            elif not flips:
                e["verdict"], e["why_not_judged"] = "not_judged", "no_comparable_rows"
            else:
                e["verdict"] = "equivalent" if e["equivalent"] else "not_shown"
            ent[f"{pl}|{name}"] = e
    return ent


def s2_f1b(rows, p, cfg, states, vt=None, baseline=None):
    """조건마다 판정 뒤집힘 · 영상 × 관문 통과 문항(전체 판정 따로) · 처리 실패 따로 · n/DE 의 Clopper–Pearson 한쪽 95% 상한 < 0.05
    → 동등(DE = max(잰 값, 2)).
    기준: baseline(조건 → {"baseline", "extra_baseline", ...} · B 의 WLU_S2_기준.csv · stages.read_s2_baseline)을 주면 그 표대로
    (같은 입력 사본의 기본 파이프라인 · extra_baseline 은 덧칸) — 개봉 실행은 늘 이 길이다(표가 없으면 U4 가 rc 2).
    baseline=None 은 옛 한 줄 규칙(F-a 는 main ↔ F-a · 그 밖은 F-a ↔ 조건) — B 의 tests/s2_cross_a.py 가 이 서명으로 부른다(지우지 않는다).
    범위 = WLU 212(재설계서 125행 «WLU 212 + MobiPhysio(기계만)») — vt(영상표 전체)를 주면 영상표의 모든 줄 · 안 주면 패널 단위만(옛 꼴)."""
    row_cl, row_ex = {}, {}
    no_session = set()
    if vt:
        for r, v in vt.items():
            c = str(v.get("session_coarse") or "").strip()
            if not c:
                no_session.add(r)
                continue
            row_cl[r] = c
            row_ex[r] = str(v.get("exercise") or "")
    else:
        for i, u in enumerate(p.units):
            for r in p.unit_rows.get(u, [u]):
                row_cl[r] = str(p.session_coarse[i])
                row_ex[r] = str(p.exercise[i])
    by_c = {}
    for k in rows:
        by_c.setdefault(k[3], set()).add(k[2])
    conds = sorted(set(by_c) - {"main"})
    items = [("overall", "E0a")] + [(it, it) for it in ("E0b", "E0c", "E0d") if states.get(it) == "pass"]
    out = {"by_condition": {}, "baseline_rule": S2_TABLE_RULE if baseline is not None else S2_OLD_RULE,
           "pipeline_pairing": "같은 파이프라인 이름이 기준 조건에 있으면 그것 · 없으면 " + str(S2_VARIANT_BASE) + " · 그 밖 rtmpose(B s2_flips 와 같은 짝)",
           "descriptive_only_conditions": sorted(S2_DESCRIPTIVE_ONLY), "temp_choice": ["M-2 문항 대응"]}
    if baseline is not None:
        out["baseline_table"] = {c: {"baseline": (baseline.get(c) or {}).get("baseline") or None,
                                     "extra_baseline": (baseline.get(c) or {}).get("extra_baseline") or None} for c in conds}
    n_eq = n_not = 0
    # 덧붙임(B 출력_규격.md 8절 칸 이름과 같게 — 더하기만): 칸 = (조건 · 파이프라인 · 문항) · 전체 판정(overall)은 따로 센다
    cells = {"item": {"equivalent": 0, "not_shown": 0, "not_judged": 0}, "overall": {"equivalent": 0, "not_shown": 0, "not_judged": 0}}
    not_judged_by_why = {}
    extra_sum = {"n_conditions": 0, "n_cells": 0, "n_verdict_differs": 0, "differs": [], "counts_in_summary": False}

    def _not_judged_all(c, why):
        for pl in sorted(by_c[c]):
            for name, it in items:
                if _rows_for(rows, it) is not None:
                    cells["overall" if name == "overall" else "item"]["not_judged"] += 1
                    not_judged_by_why[why] = not_judged_by_why.get(why, 0) + 1

    for c in conds:
        if baseline is None:
            base, extra = ("main" if c == "F-a" else "F-a"), None
        else:
            rule = baseline.get(c)
            if not rule or not rule.get("baseline"):
                out["by_condition"][c] = {"available": False, "why": f"S2 기준 표(WLU_S2_기준.csv)에 조건 {c} 의 baseline 이 없다"}
                _not_judged_all(c, "no_baseline_rule")
                continue
            base, extra = rule["baseline"], (rule.get("extra_baseline") or None)
        if base not in by_c:
            out["by_condition"][c] = {"available": False, "why": f"기준 조건 {base} 줄이 WLU_파이프라인.csv 에 없다"}
            _not_judged_all(c, "no_baseline_rows")
            continue
        ent = s2_cells(rows, c, base, by_c, items, row_cl, row_ex, cfg)
        for k, e in ent.items():
            kind = "overall" if k.endswith("|overall") else "item"
            cells[kind][e["verdict"]] += 1
            if e["verdict"] == "not_judged":
                not_judged_by_why[e["why_not_judged"]] = not_judged_by_why.get(e["why_not_judged"], 0) + 1
            if c in S2_DESCRIPTIVE_ONLY:
                continue
            n_eq += int(bool(e["equivalent"]))
            n_not += int(not e["equivalent"])
        if extra:
            # 덧칸(메인 11-17 · B WLU_S2_뒤집힘.csv comparison «extra_vs_F-a_first_impl» 와 같은 이름): 요약 셈에 넣지 않는다
            comp = f"extra_vs_{extra}_first_impl"
            if extra not in by_c:
                ent["extra"] = {"available": False, "why": f"덧기준 조건 {extra} 줄이 WLU_파이프라인.csv 에 없다", "comparison": comp,
                                "counts_in_summary": False}
            else:
                ex_ent = s2_cells(rows, c, extra, by_c, items, row_cl, row_ex, cfg)
                for k, e in ex_ent.items():
                    e["comparison"], e["counts_in_summary"] = comp, False
                    extra_sum["n_cells"] += 1
                    pe = ent.get(k)
                    if pe is not None and pe.get("verdict") != e.get("verdict"):
                        extra_sum["n_verdict_differs"] += 1
                        extra_sum["differs"].append(f"{c}|{k}")
                ent["extra"] = ex_ent
                extra_sum["n_conditions"] += 1
        out["by_condition"][c] = ent
    out["n_equivalent"], out["n_not_shown"] = n_eq, n_not
    # 칸 셈(B 8절 이름): 분모 n_judged_cells = 동등 + 못 보임(관문 통과 문항 칸 · 전체 판정 칸은 overall_cells 에 따로)
    ci = cells["item"]
    out["n_equivalent_cells"], out["n_not_shown_cells"] = ci["equivalent"], ci["not_shown"]
    out["n_judged_cells"] = ci["equivalent"] + ci["not_shown"]
    out["n_not_judged_cells"] = ci["not_judged"]
    co = cells["overall"]
    out["overall_cells"] = {"n_judged_cells": co["equivalent"] + co["not_shown"], "n_equivalent_cells": co["equivalent"],
                            "n_not_shown_cells": co["not_shown"], "n_not_judged_cells": co["not_judged"]}
    out["not_judged_by_why"] = not_judged_by_why
    if baseline is not None:
        # C 필요한_열쇠 «U4.S2.extra.n_verdict_differs» — 같은 칸(조건 · 파이프라인 · 문항)에서 주 비교와 덧칸의 판정(verdict)이 다른 수.
        # 덧칸이 하나도 없으면 0(갈릴 칸이 없다) · n_cells 로 함께 낸다
        extra_sum["rule"] = ("same cell (condition x pipeline x item, overall included) judged against the table baseline and against "
                             "extra_baseline; counted when the two verdicts differ (equivalent / not_shown / not_judged)")
        out["extra"] = extra_sum
    else:
        out["extra"] = {"available": False, "why": "옛 규칙으로 불렀다(기준 표 없음) — 덧칸 없음", "n_verdict_differs": None}
    out["cell_count_rule"] = ("cell = condition x pipeline x gate-passing item (E0b-E0d with gate pass); the overall verdict "
                              "(E0a vs M_OVERALL) is counted apart in overall_cells; not_judged = F-c (descriptive only) or no comparable rows; "
                              "n_equivalent / n_not_shown (older keys) count item and overall cells together, F-c excluded; "
                              "extra cells (by_condition.<c>.extra) are not counted")
    out["unit"] = "영상 × 관문 통과 문항(전체 판정 따로) · 문항마다 판정(묶음 판정 없음)"
    out["scope"] = ("WLU 212 — 영상표 전체(재설계서 125행)" if vt else "패널 단위만(vt 없음 — 옛 꼴)")
    out["n_rows_in_scope"] = int(len(row_cl))
    out["rows_without_session"] = int(len(no_session))
    out["count_unit"] = ("조건 × 파이프라인 × 문항(전체 판정 = E0a 줄 · 관문 통과 문항) — B 의 B_S2.json 은 11-16 22시 판까지 조건 × 파이프라인"
                         "(M_OVERALL 만) · B 출력_규격 8절의 칸 단위로 바뀔 예정(같은 이름 *_cells 를 여기서도 낸다)")
    out["sentences"] = sorted(({"S2e"} if n_eq else set()) | ({"S2n"} if n_not else set()))
    return out


# ------------------------------------------------------------------ S3(A-5.9 · 6-5 (나) · D06 · D25)
def s3_f1b(ctx, main, p, s3_rows, s3_video, cfg, seed, B2, states, loo_panel=None):
    """loo_panel(F1b 홀수 규칙 고침 · 11-22): 홀수 규칙으로 뺀 사람이 있으면 ③ 은 주 패널 + 뺀 사람에서(odd_rule)."""
    from .odd_rule import loo_votes
    form = cfg.get("cluster_form")
    mr, mj = cfg.get("m_rule"), int(cfg.k["label_min_judges"])
    n_cap = n_not_adjudicated_cap(ctx.out)
    out = {"items": {}, "temp_choice": ["M-1 방향 경계 κ 0", "M-4 배포 판정 칸"]}
    z = iv.z_of(0.025)
    for item in S3_ITEMS:
        if states.get(item) != "pass":
            out["items"][item] = {"label_based": False, "why": f"관문 {states.get(item)} — D06 · D07"}
            continue
        key = _rows_for(s3_rows, item)
        v, mask = p.votes(item)
        v2, _ = p.votes(item, "secondary")
        lab = label_to_binary(majority(v, mr, mj))
        units = p.units[mask]
        rep = [p.rep_row.get(u, u) for u in units]
        cl = p.session_coarse[mask]
        ver = np.full(len(units), MISSING)
        src = "none"
        for k, r in enumerate(rep):
            if item == "E0a" and s3_video:
                vr = s3_video.get(r)
                if vr is not None and vr.get("app_verdict") in (0, 1):
                    ver[k] = vr["app_verdict"]
                src = "S3_브라우저_영상.csv app_verdict"
            elif key is not None:
                row = s3_rows.get((r, key))
                if row is not None and row.get("verdict_js") in (0, 1) and not row.get("fail"):
                    ver[k] = row["verdict_js"]
                src = f"S3_브라우저.csv {key} verdict_js"
        ok = (ver != MISSING) & ((lab == POS) | (lab == NEG))
        tp = int(((ver == 1) & (lab == POS) & ok).sum())
        fn = int(((ver == 0) & (lab == POS) & ok).sum())
        tn = int(((ver == 0) & (lab == NEG) & ok).sum())
        fp = int(((ver == 1) & (lab == NEG) & ok).sum())
        n_noverdict = int(((ver == MISSING) & ((lab == POS) | (lab == NEG))).sum())

        def boot_ci(stat_idx, tag):
            idx = np.flatnonzero(ok)
            dv, dc, K = _boot_stat(lambda ii: stat_idx(idx[ii]), len(idx), cl[idx], stream(seed, "boot", tag, "video"),
                                   stream(seed, "boot", tag, "cluster"), B2)
            return dv, dc, K

        sens_f = lambda ii: (((ver[ii] == 1) & (lab[ii] == POS)).sum() / max(1, (lab[ii] == POS).sum())) if (lab[ii] == POS).any() else np.nan
        spec_f = lambda ii: (((ver[ii] == 0) & (lab[ii] == NEG)).sum() / max(1, (lab[ii] == NEG).sum())) if (lab[ii] == NEG).any() else np.nan
        agr_f = lambda ii: float(np.mean(ver[ii] == lab[ii])) if len(ii) else np.nan
        res = {"label_based": True, "verdict_source": src, "n_units": int(len(units)), "n_compared": int(ok.sum()),
               "n_no_verdict": n_noverdict, "tp": tp, "fn": fn, "tn": tn, "fp": fp}
        for name, f in (("agreement", agr_f), ("sensitivity", sens_f), ("specificity", spec_f)):
            pt = f(np.flatnonzero(ok))
            dv, dc, K = boot_ci(f, f"S3|{item}|{name}")
            sc = bs.summarize(pt, dc, form, K=K) if K >= 2 else {"lo": float("nan"), "hi": float("nan")}
            res[name] = {"value": float(pt) if np.isfinite(pt) else float("nan"), "cluster": {"lo": sc["lo"], "hi": sc["hi"], "form": form}}
        res["sensitivity"]["wilson"] = list(iv.wilson(tp, tp + fn, z)) if tp + fn else [float("nan"), float("nan")]
        res["specificity"]["wilson"] = list(iv.wilson(tn, tn + fp, z)) if tn + fp else [float("nan"), float("nan")]
        # 판정 없음을 «어긋남»으로 센 보수 판(민감도)
        okc = (lab == POS) | (lab == NEG)
        res["agreement_no_verdict_as_disagreement"] = float(np.mean(np.where(ver[okc] == MISSING, False, ver[okc] == lab[okc]))) if okc.any() else float("nan")
        # 칸 · 세 상태(κ(배포 판정, 라벨) · 경계 TEMP 0)
        verb = np.where(ver == MISSING, MISSING, ver)

        def stat(L, idx):
            L = np.asarray(L)
            return ag.cohen_kappa(verb if idx is None else verb[idx], L if idx is None else L[idx])

        def conclude(L, idx, tag):
            L = np.asarray(L)[idx]
            vv, c = verb[idx], cl[idx]
            k0 = ag.cohen_kappa(vv, L)
            if not np.isfinite(k0):
                return k0, None
            dv, dc, K = _boot_stat(lambda ii: ag.cohen_kappa(vv[ii], L[ii]), len(vv), c, stream(seed, "boot", tag, "video"),
                                   stream(seed, "boot", tag, "cluster"), B2)
            lo, _, _, _ = _interval_lower(k0, dv, dc, form, K)
            return k0, (bool(lo > TEMP_S3_BOUNDARY) if np.isfinite(lo) else None)

        k_main, concl = conclude(lab, np.arange(len(lab)), f"S3|{item}|main")
        A = adjud_label(adjud_matrix(ctx, main, p, item), cfg)
        cols, state = result_columns(v, cfg, seed, f"S3|{item}", stat, conclude, _side(TEMP_S3_BOUNDARY), main,
                                     v2 if item != "E0a" else None, A, n_cap, ver != MISSING, B2, bool(concl),
                                     loo=loo_votes(loo_panel, p, item))
        res["kappa"] = k_main
        res["conclusion_lower_above_0"] = concl
        res["columns"] = cols
        res["state"] = state
        K = len(np.unique(cl.astype(str)))
        sizes = np.unique(cl.astype(str), return_counts=True)[1]
        se_k = None
        idx = np.flatnonzero(ok)
        if idx.size >= 2:
            dv, dc, Kc = _boot_stat(lambda ii: ag.cohen_kappa(verb[idx][ii], lab[idx][ii]), len(idx), cl[idx],
                                    stream(seed, "boot", f"S3|{item}|de", "video"), stream(seed, "boot", f"S3|{item}|de", "cluster"), B2)
            g = dc[np.isfinite(dc)]
            se_k = float(np.std(g, ddof=1)) if g.size > 1 else None
        if se_k:
            from .secondary import de_star_row
            res["DE_star"] = de_star_row(f"S3|{item}", k_main - TEMP_S3_BOUNDARY, se_k, int(ok.sum()), K, sizes)
        out["items"][item] = res
    # 기계 쪽(라벨 없이): JS–Python 허용 차 · 문턱 뒤집힘 · 처리 프레임 비율
    diffs, within, flips, n_feat, tie_flips = [], [], 0, 0, 0
    for (r, k), row in s3_rows.items():
        if row.get("feat_js") is None or row.get("feat_py") is None:
            continue
        n_feat += 1
        d = abs(row["feat_js"] - row["feat_py"])
        diffs.append(d)
        if row.get("tol") is not None:
            within.append(d <= row["tol"])
        if row.get("verdict_js") in (0, 1) and row.get("verdict_py") in (0, 1):
            fl = int(row["verdict_js"] != row["verdict_py"])
            flips += fl
            thr, tol = row.get("threshold"), row.get("tol")
            # 기술 덧칸(셈을 바꾸지 않는다): 두 값이 모두 문턱에서 허용 차 안 — 문턱과 같은 값의 동점에서 난 뒤집힘(B 끝_보고 S3 절)
            if fl and thr is not None and tol is not None and abs(row["feat_py"] - thr) <= tol and abs(row["feat_js"] - thr) <= tol:
                tie_flips += 1
    tot = done = 0
    per_video = []
    for r, row in (s3_video or {}).items():
        if row.get("frames_total"):
            tot += row["frames_total"]
            done += row.get("frames_done") or 0
            per_video.append((row.get("frames_done") or 0) / row["frames_total"])
    if not s3_video:
        for (r, k), row in s3_rows.items():
            if k in ("M_OVERALL",) and row.get("frames_total"):
                tot += row["frames_total"]
                done += row.get("frames_done") or 0
    out.update({"max_js_py_diff": float(max(diffs)) if diffs else float("nan"), "js_py_within_tol": float(np.mean(within)) if within else float("nan"),
                "n_feature_rows": n_feat, "threshold_flips": int(flips), "threshold_flips_zero": flips == 0,
                "frame_ratio": (done / tot) if tot else float("nan"),
                "frame_ratio_definition": "sum(frames_done) / sum(frames_total) over videos (B 필요한_열쇠 12행과 같음 · 등록 글은 모음 꼴을 정하지 않았다 — 어긋남_목록)",
                "frame_ratio_median_per_video": float(np.median(per_video)) if per_video else float("nan"),
                "frame_ratio_min_per_video": float(np.min(per_video)) if per_video else float("nan"),
                "threshold_flips_within_tol_of_threshold": int(tie_flips),
                "n_opened": int(sum(1 for r in (s3_video or {}).values() if r.get("opened") == 1)) if s3_video else None,
                "n_gate_failed": int(sum(1 for r in (s3_video or {}).values() if r.get("app_gate") == 0)) if s3_video else None})
    e0a = out["items"].get("E0a") or {}
    for k in ("agreement", "sensitivity", "specificity"):
        out[k] = (e0a.get(k) or {}).get("value") if e0a.get("label_based") else None
    out["scope"] = "deployed verdict end-to-end, JavaScript agreement and frame stability (latency and memory are not measured)"
    return out


# ------------------------------------------------------------------ S4(A-5.9 · 6-7)
def _op_metrics(pred, y):
    y = np.asarray(y)
    pred = np.asarray(pred, bool)
    ok = (y == POS) | (y == NEG)
    pred, y = pred[ok], y[ok]
    tp, fp = int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum())
    fn, tn = int((~pred & (y == 1)).sum()), int((~pred & (y == 0)).sum())
    n = len(y)
    return {"n": n, "prevalence": float(np.mean(y == 1)) if n else float("nan"),
            "sensitivity": tp / (tp + fn) if tp + fn else float("nan"), "specificity": tn / (tn + fp) if tn + fp else float("nan"),
            "ppv": tp / (tp + fp) if tp + fp else float("nan"), "npv": tn / (tn + fn) if tn + fn else float("nan"),
            "false_alarms_per_100": 100 * fp / n if n else float("nan"), "agreement": (tp + tn) / n if n else float("nan"),
            "positive_rate": float(np.mean(pred)) if n else float("nan")}


def adjudicated_op_metrics(pred, lab, A, n_cap=None):
    """S4 의 ⑥ — 쪽지 5 §2 32행 뒤 «not done»(조정 라벨 A 를 받아도 쓰지 않는다 · 모든 결과에서 같은 꼴)."""
    return col6()


def _spec_at_sens(score, y, target):
    s = np.asarray(score, float)
    y = np.asarray(y)
    pos = np.sort(s[(y == POS) & np.isfinite(s)])
    neg = s[(y == NEG) & np.isfinite(s)]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    k = int(np.floor((1 - target) * len(pos)))
    t = pos[k]
    return float(np.mean(neg < t))


def s4_f1b(p, rows, orig_full, cfg, states, adj=None, n_cap=None):
    """주 운영점 = 1차 Youden 임계(B 출력의 flag — 특징 ≥ 문턱 · 1차 cv.py 와 같은 «>=») · 지표 · 기준선 넷 · post hoc 운영점.
    adj = {문항: 조정 라벨(p.votes(문항) 의 행 차례 · 조정 안 된 단위 MISSING)} — ⑥(A-5.5 «beside every confirmatory and secondary
    result»): 조정 라벨이 있는 단위는 그 라벨 · 나머지는 다수결 그대로 둔 라벨로 같은 운영점 지표를 다시 낸다."""
    mr, mj = cfg.get("m_rule"), int(cfg.k["label_min_judges"])
    out = {"items": {}, "name": "technical false-alarm burden under deployment conditions", "temp_choice": ["M-2 문항 대응", "M-6 가동범위 규칙"]}
    thr_seen = sorted({(k[1], row.get("threshold")) for k, row in rows.items() if k[3] == "main" and row.get("threshold") is not None})
    out["threshold_fingerprint"] = hashlib.sha256(repr(thr_seen).encode()).hexdigest()
    for item in S1_ITEMS:
        if states.get(item) != "pass":
            out["items"][item] = {"label_based": False}
            continue
        key = _rows_for(rows, item)
        if key is None:
            out["items"][item] = {"label_based": True, "available": False, "why": "기계 줄 없음"}
            continue
        v, mask = p.votes(item)
        lab = label_to_binary(majority(v, mr, mj))
        rep = [p.rep_row.get(u, u) for u in p.units[mask]]
        res = {"label_based": True, "machine_item": key}
        for pl in PIPELINES:
            flag = np.full(len(rep), -1)
            score = np.full(len(rep), np.nan)
            fail = np.zeros(len(rep), bool)
            for k, r in enumerate(rep):
                row = rows.get((r, key, pl, "main"))
                if row is None or row["fail"]:
                    fail[k] = True
                    continue
                if row.get("flag") is not None:
                    flag[k] = row["flag"]
                score[k] = row["score"]
            if (flag[~fail] < 0).any() or not (~fail).any():
                res[pl] = {"available": False, "why": "flag 칸(1차 문턱 판정)이 없다"}
                continue
            pred = np.where(fail, False, flag == 1)      # 실패 = 판정 없음 → «고칠 점 없음»으로 보이는 화면과 같은 쪽(보수 아님 — 따로 셈)
            m = _op_metrics(pred, lab)
            m["n_fail"] = int(fail.sum())
            m["⑥"] = adjudicated_op_metrics(pred, lab, (adj or {}).get(item), n_cap)
            for t in (0.80, 0.90):
                m[f"spec_at_sens_{t:.2f}"] = _spec_at_sens(np.where(fail, np.nan, score), lab, t)
            q = m["positive_rate"]
            prev = m["prevalence"]
            base = {"always_correct": _op_metrics(np.zeros(len(lab), bool), lab),
                    "random_same_positive_rate": {"sensitivity": q, "specificity": 1 - q, "ppv": prev, "npv": 1 - prev,
                                                  "false_alarms_per_100": 100 * q * (1 - prev), "agreement": q * prev + (1 - q) * (1 - prev)}}
            o = np.asarray(orig_full)[mask] if orig_full is not None else None
            base["published_label"] = _op_metrics(o == POS, lab) if o is not None else {"available": False}
            if item in ("E0c", "E0d"):
                base["range_only_rule"] = {"available": False, "why": "이 문항이 가동범위 자체다"}
            else:
                exs = p.exercise[mask]
                rkeys = {"arm": _rows_for(rows, "E0c"), "knee": _rows_for(rows, "E0d")}
                rf = [None if rkeys.get(e) is None else (rows.get((r, rkeys[e], pl, "main")) or {}).get("flag") for r, e in zip(rep, exs)]
                if any(x is None for x in rf):
                    base["range_only_rule"] = {"available": False,
                                               "why": f"가동범위 줄의 flag 가 빈 단위 {sum(x is None for x in rf)}개(문턱 미정 · B 출력 — F1 고정 대기)"}
                else:
                    base["range_only_rule"] = _op_metrics(np.array(rf, int) == 1, lab)
            m["baselines"] = base
            # post hoc: 새 패널 라벨로 다시 고른 Youden 운영점(2차 · post hoc 표시)
            okk = (~fail) & ((lab == POS) | (lab == NEG)) & np.isfinite(score)
            if okk.sum() >= 2 and (lab[okk] == POS).any() and (lab[okk] == NEG).any():
                cand = np.unique(score[okk])
                best, bt = -9.0, None
                for t in cand:
                    pr = score[okk] >= t
                    se_ = np.mean(pr[lab[okk] == POS])
                    sp_ = np.mean(~pr[lab[okk] == NEG])
                    if se_ + sp_ - 1 > best + 1e-15:
                        best, bt = se_ + sp_ - 1, float(t)
                m["post_hoc_youden"] = {"threshold": bt, "youden": best, "label": "post hoc",
                                        **_op_metrics(np.where(fail, False, score >= bt), lab)}
            else:
                m["post_hoc_youden"] = {"available": False}
            res[pl] = m
        out["items"][item] = res
    return out


# ------------------------------------------------------------------ H3 칸(A-5.8 · 8-4 H3 칸 · D26) · U5
def _h3_arrays(rows):
    rr = np.array([[r["r1"], r["r2"], r["r3"]] for r in rows], float)
    sr = np.array([np.nan if r["fail_ref"] else r["score_ref"] for r in rows], float)
    sd = np.array([np.nan if r["fail_dep"] else r["score_dep"] for r in rows], float)
    fr = np.array([bool(r["fail_ref"]) for r in rows])
    fd = np.array([bool(r["fail_dep"]) for r in rows])
    return rr, sr, sd, fr, fd


def _delta_with_labels(y, sr, sd, fr, fd):
    return ag.auc_pair_rule(np.where(fr, 0, sr), y, fr) - ag.auc_pair_rule(np.where(fd, 0, sd), y, fd)


def _expected_delta(q, sr, sd, fr, fd, rng, reps=2000):
    q = np.asarray(q, float)
    vals = np.empty(reps)
    for b in range(reps):
        y = (rng.random(len(q)) < q).astype(int)
        vals[b] = _delta_with_labels(y, sr, sd, fr, fd)
    g = vals[np.isfinite(vals)]
    return float(g.mean()) if g.size else float("nan")


def h3_columns(rows, cfg, seed, main):
    rr, sr, sd, fr, fd = _h3_arrays(rows)
    cols = {}
    q = (rr < 1).mean(1)
    cols["prob_label_mean3"] = {"delta": _expected_delta(q, sr, sd, fr, fd, stream(seed, "H3col", "prob"))}
    for k in range(3):
        keep = [x for x in range(3) if x != k]
        y = ((rr[:, keep] < 1).sum(1) >= 2).astype(int)     # TEMP M-5 둘 다 1 미만
        cols[f"leave_out_r{k + 1}"] = {"delta": _delta_with_labels(y, sr, sd, fr, fd), "rule": TEMP_H3_LOO_RULE, "temp_choice": ["M-5"]}
    cols["dichotomy_one_below_1"] = {"delta": _delta_with_labels(dichotomize(rr, "one_below_1"), sr, sd, fr, fd)}
    ds = dawid_skene_dichotomized(rr)
    cols["dawid_skene"] = {"delta": _expected_delta(ds["posterior"], sr, sd, fr, fd, stream(seed, "H3col", "ds")),
                           "converged": ds["converged"], "iterations": ds["iterations"], "prevalence": ds["prevalence"],
                           "note": "prespecified sensitivity; a statistical model, not an AI rating videos"}
    strict = {"delta": _delta_with_labels(dichotomize(rr, "two_zero"), sr, sd, fr, fd), "outside_state_rule": True}
    vals = [c["delta"] for c in cols.values() if np.isfinite(c["delta"])]
    return cols, strict, {"min": float(min(vals)) if vals else float("nan"), "max": float(max(vals)) if vals else float("nan"),
                          "includes_main": True, "main": main["delta"]}


def h3_extras(rows, cfg, seed, B2, main):
    rr, sr, sd, fr, fd = _h3_arrays(rows)
    y = dichotomize(rr, "two_below_1")
    perf = np.array([r["performer"] for r in rows]).astype(str)
    out = {}
    sh_r, succ_r = ag.auc_failure_share(np.where(fr, 0, sr), y, fr)
    sh_d, succ_d = ag.auc_failure_share(np.where(fd, 0, sd), y, fd)
    part_succ = (1 - sh_r) * succ_r - (1 - sh_d) * succ_d if np.isfinite([succ_r, succ_d]).all() else float("nan")
    out["delta_split"] = {"from_pairs_without_failure": part_succ, "from_pairs_with_failure": 0.5 * (sh_r - sh_d),
                          "share_failure_pairs_ref": sh_r, "share_failure_pairs_dep": sh_d}
    out["failures"] = {"ref": int(fr.sum()), "dep": int(fd.sum()), "n": int(len(rows))}
    conds = np.array([r.get("condition", "") for r in rows]).astype(str)
    strata = {}
    for c in sorted(set(conds.tolist())):
        m = conds == c
        strata[c] = {"n": int(m.sum()), "fail_rate_ref": float(fr[m].mean()), "fail_rate_dep": float(fd[m].mean()),
                     "landmark_availability": {"available": False, "why": "H3_봉인출력.csv 에 칸 없음"}}
    out["condition_strata"] = strata
    if "O" in strata:
        keep = [r for r, c in zip(rows, conds) if c != "O"]
        if keep:
            m2 = h3(keep, cfg, seed, B2, tag="H3|noO")
            out["without_O"] = {"delta": m2["delta"], "lower": m2["lower"], "upper": m2["upper"], "n": len(keep)}
    out["other_eaaq_items_5_7"] = {"available": False, "why": "H3_봉인출력.csv 에 끝점 밖 문항 칸이 없다(입력 규격 밖)"}
    # «≥ 0» 운영점(이미 고정 — 새로 고르지 않음 · 압축 변경표 24: 재설계서의 «> 0» 은 모두 «≥ 0» — 1차 cv.py 77 «>=») · 두 파이프라인 · 수행자 군집 구간
    labs = np.unique(perf)
    byp = {pp: np.flatnonzero(perf == pp) for pp in labs}
    for name, s, f in (("reference", sr, fr), ("deployed", sd, fd)):
        pred = (~f) & (np.nan_to_num(s, nan=-np.inf) >= 0)
        m = _op_metrics(pred, y)
        rng = stream(seed, "boot", "H3op", name)
        draws = {"sensitivity": [], "specificity": [], "false_alarms_per_100": []}
        for _ in range(B2):
            pick = rng.integers(0, len(labs), len(labs))
            idx = np.concatenate([byp[labs[k]] for k in pick])
            mm = _op_metrics(pred[idx], y[idx])
            for k in draws:
                draws[k].append(mm[k])
        ent = {"n": m["n"]}
        for k in draws:
            d = np.array(draws[k], float)
            g = d[np.isfinite(d)]
            ent[k] = {"value": m[k], "lo": float(np.percentile(g, 2.5)) if g.size else float("nan"),
                      "hi": float(np.percentile(g, 97.5)) if g.size else float("nan")}
        ent["rule"] = "score >= 0(압축 변경표 24)"
        out[f"op_score_ge_0_{name}"] = ent
    return out


# ------------------------------------------------------------------ ⑦ Dawid–Skene(탐색 · U6)
def ds_expected_kappa(votes, o, seed, tag, reps=2000):
    ds = dawid_skene_binary(votes)
    q = ds["posterior"]
    rng = stream(seed, "col7", tag)
    L = (rng.random((reps, len(q))) < q[None, :]).astype(int)
    k = _kappa_rows(o, L)
    g = k[np.isfinite(k)]
    return {"value": float(g.mean()) if g.size else float("nan"), "converged": ds["converged"], "iterations": ds["iterations"],
            "prevalence": ds["prevalence"], "label": "exploratory (X)"}


def ds_expected_auc(votes, score, fail, seed, tag, reps=2000):
    ds = dawid_skene_binary(votes)
    q = ds["posterior"]
    rng = stream(seed, "col7", tag)
    vals = np.empty(reps)
    for b in range(reps):
        y = (rng.random(len(q)) < q).astype(int)
        vals[b] = ag.auc_pair_rule(score, y, fail)
    g = vals[np.isfinite(vals)]
    return {"value": float(g.mean()) if g.size else float("nan"), "converged": ds["converged"], "label": "exploratory (X)"}


# ------------------------------------------------------------------ 군집 크기 표(8-3 671 · A-3)
def cluster_sizes(p):
    from .columns import cluster_size_table
    out = {"coarse": cluster_size_table(p.session_coarse, p.exercise)}
    if np.any(np.asarray(p.session_fine).astype(str) != ""):
        out["fine"] = cluster_size_table(p.session_fine, p.exercise)
    return out
