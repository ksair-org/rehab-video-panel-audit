# -*- coding: utf-8 -*-
"""S2 — 칸 단위 판정 뒤집힘 · 등가 판정 (담당 B · 2026-11-16 · 11-17 칸 단위로 고침 · 11-17 기준을 조건표에서 읽음 · 사람 라벨 없음).

원고의 S2 수는 분석 코드의 `U4.S2.*_cells` 한 곳에서 읽는다(메인 결정 11-17). 이 파일의 셈은 같은 칸 · 같은 수인지 맞대는 대조다.
그래서 칸 규칙을 분석 코드 `f1b.s2_f1b`(A_F1b_분석코드/code/analysis/f1b.py)와 같게 둔다:
  칸 하나 = (조건 · 파이프라인 · 문항). 문항 = 전체 판정(E0a ↔ M_OVERALL · 늘 · overall_cells 에 따로) + 관문 통과 문항(E0b · E0c · E0d 가운데
    관문 상태 «pass» 인 것 · 기계 문항은 분석 코드 f1b.TEMP_ITEM_KEYS · 운동은 codes.ITEM_EXERCISE — 두 상수를 그 파일에서 읽는다(사본 없음)).
  기준(11-17 메인 결정 · 기계실험_S2기준_전달_1117.md 2): 그 조건과 같은 입력 사본에서 돈 기본 파이프라인. 정본은 conditions.json 의
    조건마다 «S2_baseline».<접두>(input_copy · baseline · extra_baseline · why) — 여기에 상수로 박지 않는다.
    WLU: F-a ↔ main · F-b · F-c · F-d1 · F-d2 · F-e · F-k ↔ F-a · F-g · F-h1 · F-i · F-j ↔ main(이 연구 사본의 출력에서 셈했다).
    MOBI: F-a ↔ received · 그 밖(F-i 포함 — F-a 입력에서 돈다) ↔ F-a. 접두 칸이 없는 조건은 셈하지 않고 «기준 규칙 없음»으로 남긴다.
    첫 구현(11-17 아침 · 모든 조건 F-a ↔ 조건)은 F-a 가 아닌 기준을 받은 조건에서 «덧비교»(extra_baseline = F-a)로 함께 낸다 —
    B_S2.json 의 conditions.<조건>.extra · 뒤집힘 표의 comparison = extra_vs_F-a_first_impl. 요약 열쇠(*_cells)는 주 비교만 센다.
  파이프라인 짝: 같은 이름이 기준 조건에 있으면 그것 · 없으면 f1b.S2_VARIANT_BASE · 그 밖 rtmpose.
  뒤집힘: 둘 다 실패 아님 · 둘 다 flag 있음일 때 flag 가 다르면 1. 실패 · flag 없음은 따로 센다(짝 규칙 A-2.6).
  판정: 뒤집힘이 하나라도 있는 칸 → s2_equivalence(분석 코드 secondary.py 의 함수 그대로 · n/DE 의 CP 한쪽 95% 상한 < 0.05)
    → equivalent · not_shown. 비교할 판정이 없거나(no_comparable_rows) F-c(descriptive_only(F-c) · 순환 금지 ①)면 not_judged.
  세션 군집 표(--clusters · 칸 vid,cluster)가 없으면 판정을 하지 않는다(*_cells 값 null · 까닭 clusters_missing — 뒤집힘 수 표는 낸다).
  관문 상태(--gates)가 없으면 관문 문항 칸을 만들지 않는다(n_*_cells null · 까닭 gate_states_missing · overall_cells 는 낸다).
출력: <out>/<머리>_S2.json(WLU 는 B_S2.json — 11-16 판과 같은 이름) · <out>/<머리>_S2_뒤집힘.csv(줄 = 조건 × 비교 × 영상 × 파이프라인 × 기계 문항 —
  MobiPhysio U5 의 선택 입력 꼴 · 출력_규격.md 8절) · <out>/<머리>_S2_기준.csv(조건표의 기준 규칙 · 분석 코드가 읽는다). 화면에는 수만.
환경: ~/.venvs/f1b-analysis/bin/python(분석 코드 환경 · numpy · scipy) — PYTHONDONTWRITEBYTECODE=1 · -B.
쓰는 법: python s2_flips.py [--out <폴더>] [--clusters <csv>] [--gates <json>] [--prefix WLU|MOBI]
  --gates: {"E0b": "pass", …} 꼴 · 또는 분석 코드 U2 결과(칸 states 또는 gates.<문항>.state).
"""
import argparse
import ast
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b_common as BC  # noqa: E402

A_CODE = os.path.join(BC.NEW, "리비전", "4단계_원고", "A_F1b_분석코드", "code")
GATE_CANDIDATES = ("E0b", "E0c", "E0d")
PREFIXES = ("MOBI", "WLU")
PRIMARY, EXTRA = "primary", "extra_vs_F-a_first_impl"
EXTRA_LABEL = ("first implementation (11-17 morning): compared with F-a although the condition was computed from another input copy - "
               "the re-encoding effect is mixed in; reported alongside, not counted in *_cells (main decision 11-17)")
BASE_COLS = ["condition", "input_copy", "baseline", "extra_baseline", "why"]
FLIP_COLS = ["condition", "comparison", "baseline", "vid", "pipeline", "vs_baseline_pipeline", "item_id", "flag", "flag_baseline",
             "fail", "fail_baseline", "flip"]


class _Cfg:
    def __init__(self, k):
        self.k = k


def a_constants():
    """분석 코드 파일에서 상수 넷을 읽는다(import 하지 않는다 — 모듈의 다른 import 없이 같은 값)."""
    want = {"f1b.py": ("TEMP_ITEM_KEYS", "S2_VARIANT_BASE", "S2_DESCRIPTIVE_ONLY"), "codes.py": ("ITEM_EXERCISE",)}
    out = {}
    for fn, names in want.items():
        tree = ast.parse(open(os.path.join(A_CODE, "analysis", fn), encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", None) in names:
                out[node.targets[0].id] = ast.literal_eval(node.value)
    miss = [n for v in want.values() for n in v if n not in out]
    if miss:
        raise SystemExit(f"⛔ 분석 코드 상수를 못 읽음: {miss}")
    return out


def load_gates(p):
    if not p:
        return None
    g = json.load(open(p, encoding="utf-8"))
    if isinstance(g.get("U2"), dict):
        g = g["U2"]
    if isinstance(g.get("states"), dict):
        return {k: str(v) for k, v in g["states"].items()}
    if isinstance(g.get("gates"), dict):
        return {k: str(v.get("state")) for k, v in g["gates"].items() if isinstance(v, dict)}
    return {k: str(v) for k, v in g.items() if isinstance(v, str)}


def s2_rules(prefix, conds=None):
    """conditions.json 의 «S2_baseline».<접두> — {조건: {input_copy, baseline, extra_baseline, why}} (차례 = 조건표 차례)."""
    conds = conds if conds is not None else BC.load_conditions()
    return {c: dict(v["S2_baseline"][prefix]) for c, v in conds.items()
            if isinstance(v, dict) and prefix in (v.get("S2_baseline") or {})}


def first_baseline(rules):
    f = [c for c, r in rules.items() if r["baseline"] is None]
    if len(f) != 1:
        raise SystemExit(f"⛔ 조건표의 첫 기준(baseline null)이 하나가 아니다: {f}")
    return f[0]


def load_rows(out_dir, prefix, cond):
    p = os.path.join(out_dir, f"{prefix}_기계_{cond}.csv")
    if not os.path.exists(p):
        return None
    return {(r["vid"], r["pipeline"], r["item_id"]): r for r in csv.DictReader(open(p, encoding="utf-8"))}


def machine_key(R, item, K):
    for k in K["TEMP_ITEM_KEYS"].get(item, (item,)):
        if any(kk[2] == k for kk in R):
            return k
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--clusters")
    ap.add_argument("--gates")
    ap.add_argument("--prefix", default="WLU", choices=PREFIXES)
    a = ap.parse_args()
    K = a_constants()
    order = list(BC.load_conditions().keys())
    rules = s2_rules(a.prefix)
    files = {os.path.basename(p)[len(f"{a.prefix}_기계_"):-4] for p in glob.glob(os.path.join(a.out, f"{a.prefix}_기계_*.csv"))}
    first = first_baseline(rules)
    rows = {c: load_rows(a.out, a.prefix, c) for c in files}
    conds = [c for c in order if c in files and c != first] + sorted(c for c in files if c not in order and c != first)
    gates = load_gates(a.gates)
    items = [("overall", "E0a")] + [(it, it) for it in GATE_CANDIDATES if gates is not None and gates.get(it) == "pass"]
    cl = eqf = cfg = None
    if a.clusters:
        # 칸 vid,cluster(출력_규격 8절) · 또는 분석 코드가 내는 U4/S2_세션군집표.csv(row_id,cluster — row_id = vid 일 때)
        cl = {(r.get("vid") or r.get("row_id")): r["cluster"] for r in csv.DictReader(open(a.clusters, encoding="utf-8"))
              if (r.get("cluster") or "").strip()}
        sys.dont_write_bytecode = True
        sys.path.insert(0, A_CODE)
        from analysis.secondary import s2_equivalence as eqf  # noqa: E402  (분석 코드 함수 그대로)
        k = json.load(open(os.path.join(A_CODE, "분석_설정.json"), encoding="utf-8"))
        cfg = _Cfg(k["기준값_7-4"])
    res = {"prefix": a.prefix, "first_baseline": first,
           "baseline_rule": "baseline = the default pipeline run on the same input copy as the condition (main decision 11-17); "
                            "source = conditions.json S2_baseline." + a.prefix + " (also written to " + a.prefix + "_S2_기준.csv)",
           "baselines": {c: rules[c] for c in rules},
           "extra_comparison": EXTRA_LABEL,
           "rule": "cell = condition x pipeline x gate-passing item (E0b-E0d with gate pass); "
           "the overall verdict (E0a vs M_OVERALL) is counted apart in overall_cells; not_judged = F-c (descriptive only) or no comparable rows; "
           "equivalence = one-sided 95% CP upper bound on n/DE < 0.05, DE = max(measured, 2) (analysis code s2_equivalence)",
           "role": "대조 — 원고 수는 분석 코드 U4.S2.*_cells 에서 읽는다(메인 결정 11-17)",
           "constants_from_analysis_code": {k: (sorted(v) if isinstance(v, set) else v) for k, v in K.items()},
           "gate_states": gates, "conditions": {}}
    cells = {"item": {"equivalent": 0, "not_shown": 0, "not_judged": 0}, "overall": {"equivalent": 0, "not_shown": 0, "not_judged": 0}}
    why_nj = {}
    flip_rows = []
    def compare(c, base, comparison, R, Bt):
        """비교 하나(조건 c ↔ 기준 base) — 칸 사전과 뒤집힘 표 줄. 칸 규칙은 분석 코드 f1b.s2_f1b 와 같다."""
        bpipes = {k[1] for k in Bt}
        frs = []
        for (vid, pl, key), r in sorted(R.items()):             # 뒤집힘 표 — 모든 기계 문항(관문과 무관 · 선택 입력 꼴)
            bp = pl if pl in bpipes else K["S2_VARIANT_BASE"].get(pl, "rtmpose")
            b = Bt.get((vid, bp, key))
            if b is None:
                continue
            ok = r["fail"] == "0" and b["fail"] == "0" and r["flag"] != "" and b["flag"] != ""
            frs.append({"condition": c, "comparison": comparison, "baseline": base, "vid": vid, "pipeline": pl, "vs_baseline_pipeline": bp,
                        "item_id": key, "flag": r["flag"], "flag_baseline": b["flag"], "fail": r["fail"], "fail_baseline": b["fail"],
                        "flip": int(r["flag"] != b["flag"]) if ok else ""})
        ent = {}
        for pl in sorted({k[1] for k in R}):
            bp = pl if pl in bpipes else K["S2_VARIANT_BASE"].get(pl, "rtmpose")
            for name, it in items:
                key = machine_key(R, it, K)
                if key is None:
                    continue
                ex = K["ITEM_EXERCISE"].get(it)
                flips, vids, fail_c, fail_b, no_flag, no_cl, n_rows = [], [], 0, 0, 0, 0, 0
                for (vid, pl2, k2), r in sorted(R.items()):
                    if k2 != key or pl2 != pl or (ex is not None and r["ex"] != ex):
                        continue
                    b = Bt.get((vid, bp, key))
                    if b is None:
                        continue
                    flip = int(r["flag"] != b["flag"]) if (r["fail"] == "0" and b["fail"] == "0" and r["flag"] != "" and b["flag"] != "") else ""
                    if cl is not None and vid not in cl:          # 분석 코드와 같은 차례: 군집 없는 줄은 셈 밖(rows_without_cluster)
                        no_cl += 1
                        continue
                    n_rows += 1
                    if r["fail"] == "1":
                        fail_c += 1
                    elif b["fail"] == "1":                        # 조건 쪽이 실패하지 않은 줄 가운데 기준 쪽 실패(출력_규격 8절)
                        fail_b += 1
                    elif flip == "":
                        no_flag += 1
                    else:
                        flips.append(flip)
                        vids.append(vid)
                if not n_rows:
                    continue
                e = {"item": it, "machine_item": key, "baseline": base, "vs_baseline_pipeline": bp, "rows": n_rows, "n": len(flips),
                     "flips": sum(flips), "fail_condition": fail_c, "fail_baseline": fail_b, "no_flag": no_flag,
                     "rows_without_cluster": no_cl}
                if c in K["S2_DESCRIPTIVE_ONLY"]:
                    e["verdict"], e["why_not_judged"] = "not_judged", "descriptive_only(F-c)"
                elif not flips:
                    e["verdict"], e["why_not_judged"] = "not_judged", "no_comparable_rows"
                elif eqf is None:
                    e["verdict"], e["why_not_judged"] = None, "clusters_missing"
                else:
                    import numpy as np                            # 분석 코드 환경 — 분석 코드가 부르는 꼴(배열) 그대로
                    q = eqf(np.array(flips), np.array([cl[v] for v in vids]), cfg)
                    e.update({"de_measured": q["de_measured"], "de_used": q["de_used"], "upper": q["upper"],
                              "n_clusters": len({cl[v] for v in vids})})
                    e["verdict"] = "equivalent" if q["equivalent"] else "not_shown"
                ent[f"{pl}|{name}"] = (e, "overall" if name == "overall" else "item")
        return ent, frs

    for c in conds:
        rule = rules.get(c)
        if rule is None:
            res["conditions"][c] = {"available": False, "why": f"기준 규칙 없음 — conditions.json 의 {c}.S2_baseline.{a.prefix} 가 없다(셈하지 않음)"}
            continue
        base, extra = rule["baseline"], rule["extra_baseline"]
        R, Bt = rows[c], rows.get(base)
        if Bt is None:
            res["conditions"][c] = {"available": False, "why": f"기준 조건 {base} 의 요약이 없다"}
            continue
        ent, frs = compare(c, base, PRIMARY, R, Bt)
        flip_rows += frs
        for e, kind in ent.values():                              # 요약 열쇠는 주 비교만
            if e["verdict"] is not None:
                cells[kind][e["verdict"]] += 1
            if e["verdict"] == "not_judged":
                why_nj[e["why_not_judged"]] = why_nj.get(e["why_not_judged"], 0) + 1
        res["conditions"][c] = {"available": True, "input_copy": rule["input_copy"], "baseline": base, "cells": {k: v[0] for k, v in ent.items()}}
        if extra:
            Bx = rows.get(extra)
            if Bx is None:
                res["conditions"][c]["extra"] = {"available": False, "baseline": extra, "label": EXTRA_LABEL, "why": f"덧비교 기준 {extra} 의 요약이 없다"}
            else:
                ent2, frs2 = compare(c, extra, EXTRA, R, Bx)
                flip_rows += frs2
                res["conditions"][c]["extra"] = {"available": True, "baseline": extra, "comparison": EXTRA, "label": EXTRA_LABEL,
                                                 "counts_in_summary": False, "cells": {k: v[0] for k, v in ent2.items()}}

    def block(ci):
        return {"n_judged_cells": ci["equivalent"] + ci["not_shown"], "n_equivalent_cells": ci["equivalent"],
                "n_not_shown_cells": ci["not_shown"], "n_not_judged_cells": ci["not_judged"]}
    S2 = {}
    if eqf is None:
        S2.update({k: None for k in ("n_judged_cells", "n_equivalent_cells", "n_not_shown_cells", "n_not_judged_cells", "overall_cells")})
        S2["why"] = "clusters_missing — 세션 군집 표(--clusters) 없음 · DE 를 잴 수 없어 판정하지 않았다(뒤집힘 수는 칸 표에 있다)"
    else:
        if gates is None:
            S2.update({k: None for k in ("n_judged_cells", "n_equivalent_cells", "n_not_shown_cells", "n_not_judged_cells")})
            S2["why"] = "gate_states_missing — 관문 상태(--gates) 없음 · 관문 문항 칸을 만들지 않았다(overall_cells 는 있다)"
        else:
            S2.update(block(cells["item"]))
        S2["overall_cells"] = block(cells["overall"])
    S2["not_judged_by_why"] = why_nj
    res["S2"] = S2
    name = "B_S2.json" if a.prefix == "WLU" else f"{a.prefix}_S2.json"
    with open(os.path.join(a.out, name + ".part"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    os.replace(os.path.join(a.out, name + ".part"), os.path.join(a.out, name))
    bp_ = os.path.join(a.out, f"{a.prefix}_S2_기준.csv")
    with open(bp_ + ".part", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=BASE_COLS)
        w.writeheader()
        for c, r in rules.items():
            w.writerow({"condition": c, "input_copy": r["input_copy"], "baseline": r["baseline"] or "", "extra_baseline": r["extra_baseline"] or "",
                        "why": r["why"]})
    os.replace(bp_ + ".part", bp_)
    fp = os.path.join(a.out, f"{a.prefix}_S2_뒤집힘.csv")
    with open(fp + ".part", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FLIP_COLS)
        w.writeheader()
        w.writerows(flip_rows)
    os.replace(fp + ".part", fp)
    print(f"S2 · {a.prefix} · 조건 {len(conds)} · 칸 판정 {S2.get('n_judged_cells')} · 동등 {S2.get('n_equivalent_cells')} · "
          f"못 보임 {S2.get('n_not_shown_cells')} · 판정 안 함 {S2.get('n_not_judged_cells')} · 전체 판정 칸 {S2.get('overall_cells')} · 뒤집힘 표 {len(flip_rows)}줄"
          f"(덧비교 {sum(1 for r in flip_rows if r['comparison'] == EXTRA)}) · 기준 표 {len(rules)}줄")
    return 0


if __name__ == "__main__":
    sys.exit(main())
