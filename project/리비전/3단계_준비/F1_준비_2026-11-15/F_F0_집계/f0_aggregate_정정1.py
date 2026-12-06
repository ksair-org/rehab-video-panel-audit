#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F0 로컬 집계 — 재설계서 v0.4 3-2 규칙 8(196행) · 관문 G-M(506행) · 규칙 4 의 끝점 순서(192행). 담당 F · 2026-11-14.

지키는 것
- 읽는 것: 라벨 CSV · Dataverse 공개 파일 목록(이미 받아 둔 JSON) · 표본 폴더의 «파일 이름»(영상은 열지 않는다)뿐이다.
  파이프라인을 돌리지 않는다(규칙 6 · 194행).
- 화면 · json · md 에는 집계만 싣는다 — 영상 이름 · 수행자 번호 · 평가자 칸의 글 · 줄 내용 · 줄 번호를 찍지 않는다
  (공통 지킬 것 3 · 196행 «대화에는 집계만»). 입력 CSV 파일 이름에 FAKE 가 든 시험에서만 --debug 가 자세한 것을 찍는다.
- rules.json 의 필수 칸(끝점 순서 · E01 정의 갈래 · 시드 · 표본)이 비어 있으면 라벨 값을 읽지 않고 멈춘다
  (192행 «이 규칙은 G-M 을 세기 전에 F0 에 고정한다»). --names-only 는 0번 칸(영상 이름)만 세고 값 칸은 읽지 않는다.

종료 코드: 0 끝 · 2 입력 · 규칙 오류 · 3 필수 규칙 칸이 비어 멈춤 · 4 읽기 꼴(행 구조 · 머리 줄) 이상으로 멈춤 · 5 기대 수와 다름으로 멈춤 · 6 결측 처리 규칙 없음으로 멈춤
실행: ~/.venvs/f1b-analysis/bin/python -I f0_aggregate.py --labels <csv> --filelist <목록 폴더> --sample-dir <표본 폴더> --out <출력 폴더>
"""
import argparse
import csv
import datetime
import hashlib
import io
import json
import math
import os
import platform
import re
import statistics
import sys
import time
from collections import Counter, defaultdict

import numpy as np
import scipy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import f0_stats as S  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))
EXIT_INPUT, EXIT_RULES_NULL, EXIT_FORMAT, EXIT_COUNT, EXIT_MISSING = 2, 3, 4, 5, 6


class Stop(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code
        self.msg = msg


# ====================================================================== 규칙
def load_rules(path):
    raw = open(path, "rb").read()
    try:
        rules = json.loads(raw.decode("utf-8"))
    except Exception:
        raise Stop(EXIT_INPUT, "rules.json 을 JSON 으로 읽지 못했다")
    return rules, S.sha256_bytes(raw)


def val(node):
    """규칙 칸의 값 — {"값": …} 꼴이면 그 값, 아니면 그대로."""
    if isinstance(node, dict) and "값" in node:
        return node["값"]
    return node


def required_nulls(rules, cli_seed, cli_sample_dir):
    """라벨 값을 읽기 전에 채워져 있어야 하는 칸 가운데 빈 것."""
    miss = []
    order = val(rules["endpoint"]["order"])
    cands = [str(x) for x in val(rules["endpoint"]["candidates"])]
    if not order:
        miss.append("endpoint.order(끝점 문항 순서 · 192행)")
    else:
        o = [str(x) for x in order]
        # 11-15 메인: 결정표 4-2 가(끝점 자격 = 1차 특징이 대응하는 문항 · 담당 H 대응표)면 order 는 후보 셋의 일부(지금은 ["6"])다.
        # 그래서 «셋을 한 번씩» 이 아니라 «후보 안에서 겹치지 않게» 를 본다. G-M 은 order 와 상관없이 후보 문항 모두 센다(기술).
        if any(x not in cands for x in o) or len(set(o)) != len(o):
            raise Stop(EXIT_INPUT, "endpoint.order 는 후보 문항 %s 가운데서 겹치지 않게 고른 목록이어야 한다(결정표 4-2 가 면 [\"6\"])" % cands)
    br = val(rules["test_set"]["e01_definition_branch"])
    if br is None:
        miss.append("test_set.e01_definition_branch(E01 정의 갈래 ①②③ · 189행)")
    elif br not in ("①", "②", "③"):
        raise Stop(EXIT_INPUT, "e01_definition_branch 는 ① · ② · ③ 가운데 하나")
    if val(rules["bootstrap"]["seed"]) is None and cli_seed is None:
        miss.append("bootstrap.seed(F0 집계 시드 — 설계서에 없음 · 명령 줄 --seed 로도 줄 수 있다)")
    if val(rules["test_set"]["sample"]["sample_dir"]) is None and cli_sample_dir is None:
        miss.append("test_set.sample.sample_dir(표본 폴더 — 명령 줄 --sample-dir 로도 줄 수 있다)")
    return miss


# ====================================================================== 이름
class NameParser:
    def __init__(self, rules):
        self.pat = re.compile(rules["name_pattern"]["regex"], re.I)
        self.pmax = int(val(rules["name_pattern"]["expert_max_P"]))

    def parse(self, s):
        s = (s or "").strip()
        m = self.pat.match(s)
        if not m:
            return None
        stem = s[:-4] if s.lower().endswith(".mp4") else s
        return {"key": stem.upper(), "E": int(m.group(1)), "P": int(m.group(2)), "A": m.group(3).upper(),
                "V": m.group(4).upper(), "G": m.group(5).upper()}

    # 목록에는 변이 코드가 일곱(FL ML LL LJ HJ O LR) 밖인 mp4 가 한 편 있다(185행 «합 3,685 — 남은 한 편은 변이 코드가 이 일곱에 없는 파일»).
    # 186행의 방향 · 번호 무리 수(F 1520 · 번호 26 이상 F 509)는 그 한 편까지 센 값이다 → 목록 셈에서는 운동 · 수행자 · 방향을 느슨한 꼴로 읽고
    # 조건 층 셈에서만 빼서 «cond_other» 로 따로 센다(2026-11-14 진짜 목록 사본으로 잰 양성 대조에서 1 차이를 찾고 고침).
    LOOSE = re.compile(r"^E(\d{2})_P(\d{2})_A([FLR])_V([A-Z]{1,3})_G([MF])(?:\.mp4)?$", re.I)

    def parse_loose(self, s):
        r = self.parse(s)
        if r:
            return r
        s = (s or "").strip()
        m = self.LOOSE.match(s)
        if not m:
            return None
        stem = s[:-4] if s.lower().endswith(".mp4") else s
        return {"key": stem.upper(), "E": int(m.group(1)), "P": int(m.group(2)), "A": m.group(3).upper(),
                "V": m.group(4).upper(), "G": m.group(5).upper(), "v_unknown": True}

    def group(self, p):
        if p <= self.pmax:
            return "P<=%d" % self.pmax
        if p >= self.pmax + 2:
            return "P>=%d" % (self.pmax + 2)
        return "P=%d(문서에 없는 번호)" % p


def shape_token(s):
    return re.sub(r"[A-Za-z]", "A", re.sub(r"\d", "9", s))


# ====================================================================== 파일 목록 · 표본 이름
def read_filelist(paths, NP):
    files, fps = [], {}
    for p in paths:
        raw = open(p, "rb").read()
        fps[os.path.basename(p)] = S.sha256_bytes(raw)[:16]
        d = json.loads(raw.decode("utf-8"))
        data = d.get("data", d) if isinstance(d, dict) else d
        for it in data:
            df = it.get("dataFile", {}) if isinstance(it, dict) else {}
            fn = df.get("filename") or it.get("label") or ""
            files.append({"filename": fn, "size": df.get("filesize"), "md5": df.get("md5")})
    out = {"pages": fps, "items": len(files)}
    parsed, other_shapes = [], Counter()
    for f in files:
        if f["filename"].lower().endswith(".mp4"):
            r = NP.parse_loose(f["filename"])
            if r:
                parsed.append(r)
            else:
                other_shapes[shape_token(f["filename"])] += 1
        else:
            other_shapes["(mp4 아님)" + os.path.splitext(f["filename"])[1].lower()] += 1
    out["mp4"] = sum(1 for f in files if f["filename"].lower().endswith(".mp4"))
    out["mp4_name_ok"] = sum(1 for r in parsed if not r.get("v_unknown"))
    out["mp4_name_v_unknown"] = sum(1 for r in parsed if r.get("v_unknown"))
    out["other_shapes"] = dict(other_shapes)
    out["md5_present"] = sum(1 for f in files if f.get("md5"))
    out["dup_names"] = len(parsed) - len({r["key"] for r in parsed})
    return parsed, out


def read_sample_names(sample_dir, NP):
    """표본 폴더(하위 폴더 포함)의 *.mp4 파일 이름만 읽는다 — 영상은 열지 않는다. 같은 이름이 두 번 나오면 한 번만 센다."""
    names, bad, seen, dup = [], 0, set(), 0
    for root, dirs, fs in os.walk(sample_dir):
        dirs.sort()
        for fn in sorted(fs):
            if not fn.lower().endswith(".mp4"):
                continue
            r = NP.parse(fn)
            if not r:
                bad += 1
            elif r["key"] in seen:
                dup += 1
            else:
                seen.add(r["key"])
                names.append(r)
    fp = S.sha256_bytes("\n".join(sorted(r["key"] for r in names)).encode("utf-8"))[:16]
    return names, (bad, dup), fp


# ====================================================================== 라벨 CSV
def is_blank(row):
    return all((c or "").strip() == "" for c in row)


def parse_num(s):
    s = (s or "").strip()
    if s == "":
        return float("nan"), "empty"
    try:
        v = float(s)
    except ValueError:
        return float("nan"), "text"
    if not math.isfinite(v):
        return float("nan"), "text"
    return v, "num"


def classify_item_value(item, v, kind, rules):
    """'ok' · 'empty' · 'text' · 'range'(숫자이나 허용 값 밖)."""
    if kind != "num":
        return kind
    cont = set(str(x) for x in rules["label_csv"]["allowed_values"]["continuous_items"])
    if item in cont:
        return "ok" if -1e-9 <= v <= 1 + 1e-9 else "range"
    allowed = rules["label_csv"]["allowed_values"]["discrete"]
    return "ok" if any(abs(v - a) < 1e-6 for a in allowed) else "range"


def read_label_csv(path, rules, NP, names_only):
    """반환: 영상 목록(이름 정보 + 평가자 줄의 값) · 구조 통계. 줄 내용은 밖으로 내보내지 않는다."""
    cols = rules["label_csv"]["columns"]
    items = sorted(cols["items"].keys(), key=int)
    raw = open(path, "rb").read()
    # MB_02b 는 b"\n" 로 줄을 나눴다(마지막 빈 조각은 뺌) — csv 의 줄 수와 다르면 칸 안 줄바꿈이 있다는 뜻이라 알린다.
    nl_lines = raw.count(b"\n") + (0 if raw.endswith(b"\n") or not raw else 1)
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    del raw
    if not rows:
        raise Stop(EXIT_FORMAT, "라벨 CSV 가 비었다")
    header = [c.strip() for c in rows[0]]
    exp = [c.strip() for c in rules["label_csv"]["expected_header"]]
    st = {"rows_total": len(rows), "newline_split_lines": nl_lines, "csv_rows_equal_newline_lines": len(rows) == nl_lines,
          "header_ok": header == exp, "header_cols": len(header)}
    if header != exp:
        raise Stop(EXIT_FORMAT, "머리 줄이 rules.json 의 expected_header 와 다르다(칸 수 %d · 기대 %d) — 칸 대응을 다시 확인해야 한다" % (len(header), len(exp)))
    ncol = len(exp)
    body = [list(r) + [""] * (ncol - len(r)) for r in rows[1:]]
    del rows
    vn = cols["video_name"]
    named = []
    for i, r in enumerate(body):
        p = NP.parse(r[vn])
        if p:
            named.append((i, p))
    nonempty_bad = sum(1 for r in body if r[vn].strip() and not NP.parse(r[vn]))
    # 0번 칸 묶음 길이(MB_02b 와 같은 셈: 이름 줄에서 다음 이름 줄 앞까지)
    runs = []
    for k, (i, _) in enumerate(named):
        j = named[k + 1][0] if k + 1 < len(named) else len(body)
        runs.append(j - i)
    lead = named[0][0] if named else len(body)
    st.update({"body_rows": len(body), "named_rows": len(named), "col0_nonmatching_nonempty": nonempty_bad,
               "col0_empty_rows": sum(1 for r in body if not r[vn].strip()),
               "run_lengths": {str(k): v for k, v in sorted(Counter(runs).items())},
               "leading_rows_before_first_name": lead})
    names_seen = Counter(p["key"] for _, p in named)
    st["duplicate_names"] = sum(1 for v in names_seen.values() if v > 1)
    if names_only:
        # 0번 칸 말고는 보지 않는다(빈 줄 셈도 하지 않는다 — 값 칸이 비었는지를 보는 일이라서).
        del body
        vids = [{"name": p, "rows": None} for _, p in named]
        return vids, st
    st["blank_rows"] = sum(1 for r in body if is_blank(r))

    # ---------- 값 칸: 줄마다 문항 칸의 꼴
    def row_profile(r):
        ok = bad = empty = 0
        for it in items:
            v, kind = parse_num(r[cols["items"][it]])
            c = classify_item_value(it, v, kind, rules)
            if c == "ok":
                ok += 1
            elif c == "empty":
                empty += 1
            else:
                bad += 1
        return ok, bad, empty

    # ---------- 행 구조
    want = val(rules["label_csv"]["row_structure"])
    lead_prof = [row_profile(body[i]) for i in range(lead)]
    st["leading_row_profiles"] = [{"valid_item_cells": a, "invalid_item_cells": b, "empty_item_cells": c} for a, b, c in lead_prof]
    if lead != 1:
        raise Stop(EXIT_FORMAT, "첫 이름 줄 앞의 줄이 %d 개다(셈 문서는 1) — 행 구조를 판별할 수 없다" % lead)
    a, b, _ = lead_prof[0]
    if b == 0 and a >= 4:
        detected = "name_middle_row"
    elif b >= 1 or a == 0:
        detected = "name_first_row"
    else:
        raise Stop(EXIT_FORMAT, "첫 이름 줄 앞의 줄이 부머리인지 평가자 줄인지 가를 수 없다(유효 칸 %d · 무효 칸 %d)" % (a, b))
    st["row_structure_detected"] = detected
    if want not in ("auto", detected):
        raise Stop(EXIT_FORMAT, "행 구조가 rules.json(%s)과 다르다 — 판별 %s" % (want, detected))
    structure = detected

    # ---------- 영상마다 평가자 줄 3
    named_idx = {i for i, _ in named}
    assigned = set()
    vids = []
    for k, (i, p) in enumerate(named):
        nxt = named[k + 1][0] if k + 1 < len(named) else len(body)
        if structure == "name_first_row":
            cand = [j for j in range(i, nxt) if not is_blank(body[j])][:3]
        else:
            cand = [j for j in (i - 1, i, i + 1) if 0 <= j < len(body) and (j == i or (j not in named_idx and j not in assigned))
                    and not is_blank(body[j])]
        assigned.update(cand)
        vids.append({"name": p, "rows": cand})
    sub = {0} if structure == "name_first_row" else set()
    leftovers = [j for j in range(len(body)) if j not in assigned and j not in sub and not is_blank(body[j])]
    # 남은 줄을 이어진 덩어리로
    groups, cur = [], []
    for j in leftovers:
        if cur and j != cur[-1] + 1:
            groups.append(cur)
            cur = []
        cur.append(j)
    if cur:
        groups.append(cur)

    def item_vals(j):
        out = []
        for it in items:
            v, kind = parse_num(body[j][cols["items"][it]])
            out.append(v if classify_item_value(it, v, kind, rules) == "ok" else float("nan"))
        return out

    dup = orphan = 0
    by_end = {}
    for v in vids:
        if v["rows"]:
            by_end[max(v["rows"])] = v
    for g in groups:
        prev = by_end.get(g[0] - 1)
        same = False
        if prev is not None and len(g) == len(prev["rows"]):
            same = all(np.allclose(item_vals(a_), item_vals(b_), equal_nan=True) for a_, b_ in zip(g, prev["rows"]))
        if same:
            dup += 1
        else:
            orphan += 1
        if prev is not None:
            prev["extra_rows_after"] = True
    st["leftover_row_groups"] = {"groups": len(groups), "rows": len(leftovers),
                                 "group_sizes": {str(k): v for k, v in sorted(Counter(len(g) for g in groups).items())},
                                 "same_values_as_previous_video(중복 입력으로 보임)": dup,
                                 "different_values(이름 없는 영상의 줄로 보임)": orphan}
    # 값 읽기
    jcol = cols["judge"]
    prof_bad = Counter()
    for v in vids:
        vals, judges = [], []
        raw = []  # 정정1(11-15): 범위를 거르지 않은 원래 값 — 양성 대조만 쓴다(11-11 셈과 같은 꼴)
        for j in v["rows"]:
            vals.append(item_vals(j))
            raw.append([parse_num(body[j][cols["items"][it]])[0] for it in items])
            judges.append(hashlib.sha256(body[j][jcol].strip().encode("utf-8")).hexdigest()[:12])
            for it in items:
                x, kind = parse_num(body[j][cols["items"][it]])
                prof_bad[(it, classify_item_value(it, x, kind, rules))] += 1
        v["vals"] = np.array(vals, dtype=float).reshape(len(v["rows"]), len(items))
        v["vals_raw"] = np.array(raw, dtype=float).reshape(len(v["rows"]), len(items))
        v["n_judge_labels"] = len(set(judges))
        sc = []
        for j in v["rows"]:
            sc.append([parse_num(body[j][c])[0] for c in cols["score_cols"]])
        v["scores"] = np.array(sc, dtype=float).reshape(len(v["rows"]), len(cols["score_cols"]))
        v.pop("rows")
    st["rows_per_video"] = {str(k): c for k, c in sorted(Counter(v["vals"].shape[0] for v in vids).items())}
    st["judge_labels_per_video"] = {str(k): c for k, c in sorted(Counter(v["n_judge_labels"] for v in vids).items())}
    st["item_cell_kinds"] = {it: {k: prof_bad[(it, k)] for k in ("ok", "empty", "text", "range")} for it in items}
    st["items"] = items
    return vids, st


# ====================================================================== 집계 도우미
def size_counts(vec):
    return {str(k): c for k, c in sorted(Counter(vec).items(), key=lambda kv: -kv[0])}


def by_exercise_direction(recs, NP):
    """«운동 × 방향 × 수행자»별 편수 — 수행자 번호 없이: (운동, 방향, 무리)마다 사람 수 · 편수 · 사람당 편수 분포."""
    t = defaultdict(Counter)
    for r in recs:
        t[(r["E"], r["A"], NP.group(r["P"]))][r["P"]] += 1
    out = []
    for (e, a, g) in sorted(t):
        per = t[(e, a, g)]
        out.append({"exercise": "E%02d" % e, "direction": a, "group": g, "participants": len(per),
                    "videos": sum(per.values()), "per_participant_counts": size_counts(per.values())})
    return out


def cond_counts(recs, codes):
    c = Counter(r["V"] for r in recs)
    return {k: c.get(k, 0) for k in codes}


def compare(name, got, want, warn):
    same = got == want
    if not same:
        warn.append("%s: 센 값 %s · 기대 %s" % (name, json.dumps(got, ensure_ascii=False), json.dumps(want, ensure_ascii=False)))
    return {"got": got, "expected": want, "same": same}


# ====================================================================== 라벨 통계
def rater_indicator(vals_item, rule):
    if rule == "value<1":
        x = np.where(np.isnan(vals_item), np.nan, (vals_item < 1 - 1e-9).astype(float))
    elif rule == "value==0":
        x = np.where(np.isnan(vals_item), np.nan, (np.abs(vals_item) < 1e-9).astype(float))
    else:
        raise Stop(EXIT_INPUT, "알 수 없는 rater_positive 규칙")
    return x


def item_distribution(V, item, rules):
    x = V.ravel()
    x = x[~np.isnan(x)]
    cont = set(str(c) for c in rules["label_csv"]["allowed_values"]["continuous_items"])
    if item in cont:
        return {"=0": int(np.sum(np.abs(x) < 1e-9)), "=1": int(np.sum(np.abs(x - 1) < 1e-9)),
                "(0,1)": int(np.sum((x > 1e-9) & (x < 1 - 1e-9))), "ratings": int(x.size)}
    return {"0": int(np.sum(np.abs(x) < 1e-6)), "0.5": int(np.sum(np.abs(x - 0.5) < 1e-6)),
            "1": int(np.sum(np.abs(x - 1) < 1e-6)), "ratings": int(x.size)}


def label_stats_for_branch(bv, cl, K, items_idx, rules, seed, Bg, B2, tagp):
    """한 갈래(시험 집합)의 끝점 후보 문항마다: 이분화 수 · α 셋 · 급내상관 둘 · 평가자 값 비율."""
    out = {}
    d = rules["endpoint"]["dichotomization"]
    for item in [str(x) for x in val(rules["endpoint"]["candidates"])]:
        j = items_idx[item]
        V = np.array([v["vals"][:, j] for v in bv])                         # (n, 3)
        nvalid = (~np.isnan(V)).sum(1)
        r = {"n": int(V.shape[0]), "videos_with_lt3_values": int(np.sum(nvalid < 3)), "dist": item_distribution(V, item, rules)}
        # 이분화
        labs = {}
        for key in ("main", "sensitivity", "strict_secondary"):
            x = rater_indicator(V, d[key]["rater_positive"])
            cnt = np.nansum(x, 1)
            lab = np.where(nvalid == 3, (cnt >= d[key]["label_min_count"]).astype(float), np.nan)
            labs[key] = lab
            r["dichotomy_" + key] = {"pos": int(np.nansum(lab)), "neg": int(np.sum(lab == 0)), "missing": int(np.sum(np.isnan(lab)))}
        # α — 이진(값 < 1) : G-M 통계 · 관문 횟수
        xb = rater_indicator(V, "value<1")
        tb = S.binary_unit_terms(xb)
        est = S.alpha_binary(xb)
        bc = S.boot_alpha_binary(tb, cl, K, S.rng_for(seed, tagp + "|a_lt1|cluster|" + item), Bg)
        bu = S.boot_alpha_binary(tb, np.arange(len(bv)), len(bv), S.rng_for(seed, tagp + "|a_lt1|unit|" + item), B2)
        r["alpha_lt1"] = {"cluster": S.summarize_boot(est, bc, K), "unit": S.summarize_boot(est, bu, len(bv))}
        r["_alpha_lt1_terms"] = tb          # 경계 재실행용(밖으로 내보내지 않음)
        # α — 이진(값 = 0) : 엄한 쪽 2차
        x0 = rater_indicator(V, "value==0")
        t0 = S.binary_unit_terms(x0)
        e0 = S.alpha_binary(x0)
        b0 = S.boot_alpha_binary(t0, cl, K, S.rng_for(seed, tagp + "|a_eq0|cluster|" + item), B2)
        r["alpha_eq0"] = {"cluster": S.summarize_boot(e0, b0, K)}
        # α — 순서형(0 · 0.5 · 1)
        cat = np.full(V.shape, -1, dtype=int)
        cat[np.abs(V - 0) < 1e-6] = 0
        cat[np.abs(V - 0.5) < 1e-6] = 1
        cat[np.abs(V - 1) < 1e-6] = 2
        ou = S.coincidence_unit_terms(cat, 3)
        eo = float(S.alpha_from_coincidence(ou.sum(0), "ordinal"))
        bo = S.boot_alpha_categorical(ou, cl, K, S.rng_for(seed, tagp + "|a_ord|cluster|" + item), B2, "ordinal")
        r["alpha_ordinal"] = {"cluster": S.summarize_boot(eo, bo, K)}
        # 급내상관 — 끝점 꼴마다(이진 주 라벨 · 순서형 합)
        for form, y in (("binary_main", labs["main"]), ("ordinal_sum", np.where(nvalid == 3, np.nansum(V, 1), np.nan))):
            ok = ~np.isnan(y)
            yy, cc = y[ok], cl[ok]
            nk, sk, qk = S.cluster_stats(yy, cc, K)
            icc = S.icc_from_cluster_stats(nk, sk, qk)
            W = S.multinomial_weights(S.rng_for(seed, tagp + "|icc|" + form + "|" + item), B2, K)
            bi = S.icc_from_cluster_stats(nk, sk, qk, W)
            fin = bi[np.isfinite(bi)]
            r["icc_" + form] = {"est": float(icc), "pct_2_5": float(np.percentile(fin, 2.5)) if fin.size else None,
                                "pct_97_5": float(np.percentile(fin, 97.5)) if fin.size else None, "B": int(B2),
                                "form": "일원 분산분석 ICC(1) · 고르지 않은 군집 n0 보정 · 수행자 군집 부트스트랩 백분위"}
        # 평가자 값 비율(재계산의 순서형 문턱 입력)
        x = V[~np.isnan(V)]
        r["rating_props"] = {"p1": float(np.mean(np.abs(x - 1) < 1e-6)) if x.size else None,
                             "p_half": float(np.mean(np.abs(x - 0.5) < 1e-6)) if x.size else None,
                             "p0": float(np.mean(np.abs(x) < 1e-6)) if x.size else None}
        r["pi_main_label"] = float(np.nanmean(labs["main"])) if np.any(~np.isnan(labs["main"])) else None
        out[item] = r
    return out


def gm_decide(stat_cluster, pos, neg, rules, rerun=None):
    """G-M(506행): 하한(α̂ − t(0.975, K−1)·SE 수행자 군집) ≥ 0.40 · 양성 ≥ 30 · 음성 ≥ 30.
    경계 규칙(664행): p = P(T(K−1) > (α̂ − 0.40)/SE) 가 0.025 ± 0.0009 안이면 «경계 근처» — rerun(B) 로 다시 낸 SE 로 판정."""
    g = rules["gate_GM"]
    amin = float(val(g["alpha_lower_bound_min"]))
    pmin, nmin = int(val(g["pos_min"])), int(val(g["neg_min"]))
    band = float(g["boundary_rule"]["p_band"])
    st = dict(stat_cluster)
    K = st["K"]

    def pval(s):
        if not (math.isfinite(s["se"]) and s["se"] > 0):
            return float("nan")
        return S.t_sf((s["est"] - amin) / s["se"], K - 1)

    p = pval(st)
    near = math.isfinite(p) and abs(p - 0.025) < band
    res = {"lb": st["lb_t"], "est": st["est"], "se": st["se"], "t": st["t"], "K": K, "B": st["B"], "p_boundary": p,
           "near_boundary": bool(near), "pos": int(pos), "neg": int(neg)}
    if near and rerun is not None:
        st2 = rerun()
        res.update({"lb": st2["lb_t"], "se": st2["se"], "B": st2["B"], "p_boundary_rerun": pval(st2), "rerun": True})
    lb_ok = math.isfinite(res["lb"]) and res["lb"] >= amin
    cnt_ok = pos >= pmin and neg >= nmin
    res["lb_ok"] = bool(lb_ok)
    res["count_ok"] = bool(cnt_ok)
    res["pass"] = bool(lb_ok and cnt_ok)
    return res


# ====================================================================== 본 실행
def main(argv=None):
    ap = argparse.ArgumentParser(description="F0 로컬 집계(규칙 8 · G-M) — 집계만 찍는다")
    ap.add_argument("--labels", required=True, help="라벨 CSV")
    ap.add_argument("--rules", default=os.path.join(HERE, "rules.json"))
    ap.add_argument("--filelist", nargs="*", default=[], help="Dataverse 목록 JSON 파일들 또는 그 폴더(files_page*.json)")
    ap.add_argument("--sample-dir", default=None, help="이미 본 표본 폴더(파일 이름만 읽는다)")
    ap.add_argument("--out", required=True, help="출력 폴더")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--names-only", action="store_true", help="0번 칸(영상 이름)만 센다 — 값 칸은 읽지 않는다")
    ap.add_argument("--allow-count-mismatch", action="store_true")
    ap.add_argument("--participant-table", action="store_true",
                    help="수행자 번호가 든 «운동 × 방향 × 수행자» 편수 표를 따로 쓴다(기본 끔 · 이름 칸 정보만 · 라벨 값 없음 · 화면에는 찍지 않는다)")
    ap.add_argument("--test-B", type=int, default=None, help="시험 전용(입력 CSV 이름에 FAKE 가 있을 때만) — 부트스트랩 횟수를 줄인다")
    ap.add_argument("--debug", action="store_true", help="시험 전용(FAKE) — 자세한 것을 찍는다")
    a = ap.parse_args(argv)
    t0 = time.time()
    fake = "FAKE" in os.path.basename(a.labels).upper()
    if (a.test_B or a.debug) and not fake:
        print("멈춤: --test-B · --debug 는 FAKE 입력에서만 쓴다", file=sys.stderr)
        return EXIT_INPUT
    try:
        return run(a, fake, t0)
    except Stop as e:
        print("멈춤(종료 %d): %s" % (e.code, e.msg), file=sys.stderr)
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "f0_aggregate_멈춤.txt"), "w", encoding="utf-8") as f:
            f.write("종료 %d · %s · %s\n" % (e.code, datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST"), e.msg))
        return e.code


def run(a, fake, t0):
    rules, rules_sha = load_rules(a.rules)
    NP = NameParser(rules)
    warn = []
    now = datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")
    # ---------- 필수 칸
    miss = required_nulls(rules, a.seed, a.sample_dir)
    if miss and not a.names_only:
        raise Stop(EXIT_RULES_NULL, "필수 규칙 칸이 비었다 — 라벨 값을 읽지 않고 멈춘다: " + " · ".join(miss))
    seed_rules = val(rules["bootstrap"]["seed"])
    if seed_rules is not None and a.seed is not None and int(seed_rules) != int(a.seed):
        raise Stop(EXIT_INPUT, "rules.json 의 시드와 --seed 가 다르다")
    seed = int(seed_rules) if seed_rules is not None else (int(a.seed) if a.seed is not None else None)
    seed_src = "rules.json" if seed_rules is not None else ("명령 줄 --seed" if a.seed is not None else "없음(--names-only)")
    sample_dir = a.sample_dir or val(rules["test_set"]["sample"]["sample_dir"])
    Bg = int(val(rules["gate_GM"]["bootstrap_B"]))
    B2 = int(val(rules["bootstrap"]["secondary_B"]))
    Brerun = int(rules["gate_GM"]["boundary_rule"]["B_rerun"])
    if a.test_B:
        Bg, B2, Brerun = a.test_B, a.test_B, a.test_B * 5
    # ---------- 지문
    head = {
        "만든 것": "f0_aggregate.py — F0 로컬 집계(재설계서 v0.4 3-2 규칙 8 · G-M)",
        "센 시각": now,
        "rules_sha256": rules_sha, "rules_version": rules.get("rules_version"),
        "labels_sha256": S.sha256_file(a.labels), "labels_bytes": os.path.getsize(a.labels),
        "script_sha256": {"f0_aggregate.py": S.sha256_file(os.path.abspath(__file__)), "f0_stats.py": S.sha256_file(os.path.join(HERE, "f0_stats.py"))},
        "seed": seed, "seed_source": seed_src,
        "bootstrap": {"gate_B": Bg, "secondary_B": B2, "boundary_rerun_B": Brerun, "test_B": a.test_B},
        "design_doc_sha256_16": rules["design_doc"]["sha256_16"],
        "env": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
        "mode": "names-only" if a.names_only else "full",
        "fake_input": fake,
    }
    # ---------- 파일 목록
    fl_paths = []
    for p in a.filelist:
        if os.path.isdir(p):
            fl_paths += sorted(os.path.join(p, f) for f in os.listdir(p) if re.match(r"(?i).*files_page\d+\.json$", f))
        else:
            fl_paths.append(p)
    flist, flinfo = (read_filelist(fl_paths, NP) if fl_paths else ([], None))
    head["filelist_sha256_16"] = flinfo["pages"] if flinfo else None
    # ---------- 표본 이름
    samp, samp_bad, samp_dup, samp_fp = [], 0, 0, None
    if sample_dir:
        if not os.path.isdir(sample_dir):
            raise Stop(EXIT_INPUT, "표본 폴더가 없다")
        samp, (samp_bad, samp_dup), samp_fp = read_sample_names(sample_dir, NP)
        want_n = int(val(rules["test_set"]["sample"]["expected_count"]))
        if (len(samp) != want_n or samp_bad) and not a.allow_count_mismatch:
            # 표본이 주 갈래의 제외 기준이다(191행) — 수가 다르면 값 칸을 읽기 전에 멈춘다
            raise Stop(EXIT_COUNT, "표본 폴더의 이름 꼴 mp4 가 %d 편(기대 %d · 이름 꼴이 아닌 mp4 %d · 같은 이름 거듭 %d) — 폴더를 확인한다"
                       % (len(samp), want_n, samp_bad, samp_dup))
    head["sample_names_sha256_16"] = samp_fp
    # ---------- 라벨 CSV
    vids, st = read_label_csv(a.labels, rules, NP, a.names_only)
    R = {"head": head, "csv_structure": st, "warnings": warn}
    exp = rules["expected_counts"]
    R["csv_structure"]["run_lengths_check"] = compare("묶음 길이(0번 칸)", st["run_lengths"], {k: v for k, v in val(exp["csv_block_lengths"]).items()}, warn)
    if not a.names_only:
        bad_rows = {k: v for k, v in st["rows_per_video"].items() if k != str(int(val(rules["label_csv"]["raters_per_video"])))}
        if bad_rows:
            warn.append("평가자 줄이 3 이 아닌 영상: %s" % bad_rows)
    recs = [v["name"] for v in vids]
    codes = rules["condition_codes"]["all"]
    # ---------- 이름 셈(CSV)
    R["csv_counts"] = {
        "scored_videos": len(recs),
        "by_direction": dict(sorted(Counter(r["A"] for r in recs).items())),
        "by_group": dict(sorted(Counter(NP.group(r["P"]) for r in recs).items())),
        "by_cond": cond_counts(recs, codes),
        "E01_by_direction": dict(sorted(Counter(r["A"] for r in recs if r["E"] == 1).items())),
        "participants": len({r["P"] for r in recs}),
        "exercise_direction_participant": by_exercise_direction(recs, NP),
    }
    cc = R["csv_counts"]
    if a.participant_table:
        os.makedirs(a.out, exist_ok=True)
        tab = Counter(("E%02d" % r["E"], r["A"], "P%02d" % r["P"]) for r in recs)
        with open(os.path.join(a.out, "f0_수행자별_편수_CSV.json"), "w", encoding="utf-8") as f:
            json.dump([{"exercise": e, "direction": d, "participant": p, "videos": n} for (e, d, p), n in sorted(tab.items())],
                      f, ensure_ascii=False, indent=0)
        R["participant_table_file"] = "f0_수행자별_편수_CSV.json(수행자 번호 있음 · 이 파일은 대화에 싣지 않는다)"
    R["checks"] = {
        "csv_scored_videos": compare("CSV 점수 영상 수", cc["scored_videos"], val(exp["csv_scored_videos"]), warn),
        "csv_scored_by_direction": compare("CSV 방향별", cc["by_direction"], val(exp["csv_scored_by_direction"]), warn),
        "csv_scored_E01_by_direction": compare("CSV E01 방향별", cc["E01_by_direction"], val(exp["csv_scored_E01_by_direction"]), warn),
        "csv_scored_by_cond": compare("CSV 조건별", cc["by_cond"], val(exp["csv_scored_by_cond"]), warn),
    }
    # ---------- 이름 셈(파일 목록)
    if flinfo:
        keys_csv = {r["key"] for r in recs}
        only = [r for r in flist if r["key"] not in keys_csv]
        g24 = "P<=%d" % NP.pmax
        R["filelist_counts"] = {
            "info": flinfo,
            "by_direction": dict(sorted(Counter(r["A"] for r in flist).items())),
            "by_group": dict(sorted(Counter(NP.group(r["P"]) for r in flist).items())),
            "by_group_direction": {g: dict(sorted(Counter(r["A"] for r in flist if NP.group(r["P"]) == g).items())) for g in sorted({NP.group(r["P"]) for r in flist})},
            "by_cond": cond_counts(flist, codes),
            "cond_other": sum(1 for r in flist if r["V"] not in codes),
            "participants": len({r["P"] for r in flist}),
            "participants_by_group": {g: len({r["P"] for r in flist if NP.group(r["P"]) == g}) for g in sorted({NP.group(r["P"]) for r in flist})},
            "E01_front_by_group": dict(sorted(Counter(NP.group(r["P"]) for r in flist if r["E"] == 1 and r["A"] == "F").items())),
            "by_exercise": dict(sorted(Counter("E%02d" % r["E"] for r in flist).items())),
            "exercise_direction_participant": by_exercise_direction(flist, NP),
            "list_only": {"total": len(only), "expert_group": sum(1 for r in only if NP.group(r["P"]) == g24),
                          "expert_group_by_E_A_V": dict(sorted(Counter("E%02d-%s-%s" % (r["E"], r["A"], r["V"]) for r in only if NP.group(r["P"]) == g24).items()))},
            "csv_only": sum(1 for r in recs if r["key"] not in {x["key"] for x in flist}),
        }
        fc = R["filelist_counts"]
        p26 = "P>=%d" % (NP.pmax + 2)
        R["checks"].update({
            "list_mp4": compare("목록 mp4 수", flinfo["mp4"], val(exp["list_mp4"]), warn),
            "list_by_direction": compare("목록 방향별", fc["by_direction"], val(exp["list_by_direction"]), warn),
            "list_P26_by_direction": compare("목록 번호 26 이상 방향별", fc["by_group_direction"].get(p26, {}), val(exp["list_P26_by_direction"]), warn),
            "list_by_cond": compare("목록 조건별", fc["by_cond"], val(exp["list_by_cond"]), warn),
            "list_E01_front": compare("목록 E01 정면(무리별)", {"P<=24": fc["E01_front_by_group"].get(g24, 0), "P>=26": fc["E01_front_by_group"].get(p26, 0)}, val(exp["list_E01_front"]), warn),
            "list_only_expert_videos": compare("목록에만 있는 전문가 무리 영상", fc["list_only"]["expert_group"], val(exp["list_only_expert_videos"]), warn),
        })
        pn = rules["paper_numbers"]
        R["paper_vs_release"] = [
            {"항목": "전체 영상", "논문·README": val(pn["total_videos"]), "배포본(목록 mp4)": flinfo["mp4"], "출처": pn["total_videos"]["출처"]},
            {"항목": "전문가 단계 영상", "논문·README": val(pn["expert_videos"]), "배포본(목록 · 번호 24 이하)": fc["by_group"].get(g24, 0), "배포본(CSV 점수 영상)": cc["scored_videos"], "출처": pn["expert_videos"]["출처"]},
            {"항목": "비전문가(2단계) 영상", "논문·README": val(pn["nonexpert_videos_stage2"]), "배포본(목록 · 번호 26 이상)": fc["by_group"].get(p26, 0), "배포본(CSV 점수 영상)": cc["by_group"].get(p26, 0), "출처": pn["nonexpert_videos_stage2"]["출처"]},
            {"항목": "참가자", "논문·README": val(pn["participants"]), "배포본(목록 번호 수)": fc["participants"], "출처": pn["participants"]["출처"]},
            {"항목": "정면 녹화", "논문·README": val(pn["front_recordings"]), "배포본(목록)": fc["by_direction"].get("F", 0), "배포본(CSV)": cc["by_direction"].get("F", 0), "출처": pn["front_recordings"]["출처"]},
            {"항목": "옆면 녹화(각)", "논문·README": val(pn["side_recordings_each"]), "배포본(목록 L · R)": [fc["by_direction"].get("L", 0), fc["by_direction"].get("R", 0)], "배포본(CSV L · R)": [cc["by_direction"].get("L", 0), cc["by_direction"].get("R", 0)], "출처": pn["side_recordings_each"]["출처"]},
            {"항목": "점수가 있는 영상", "논문·README": "모든 영상(«for all videos»)", "배포본(CSV)": cc["scored_videos"], "배포본(목록 mp4)": flinfo["mp4"], "출처": pn["scored_all_videos_claim"]["출처"]},
            {"항목": "운동별 영상(README 표)", "논문·README": val(pn["readme_per_exercise"]), "배포본(목록)": fc["by_exercise"], "출처": pn["readme_per_exercise"]["출처"]},
        ]
    # ---------- 표본 · 시험 집합
    if sample_dir:
        sp_from_names = sorted({r["P"] for r in samp})
        sp_rules = val(rules["test_set"]["sample"]["sample_participants"])
        if sp_rules is not None:
            sp_set = sorted({int(x) for x in sp_rules})
            # 191행 «영상을 받았거나, 영상별 문항값이 화면에 찍힌 수행자의 영상을 뺀다» — 받은 영상의 수행자는 반드시 들어야 한다.
            if not set(sp_from_names) <= set(sp_set):
                raise Stop(EXIT_INPUT, "rules.json 의 표본 수행자 목록에 표본 폴더 파일 이름의 수행자가 빠졌다(번호는 찍지 않는다)")
        else:
            sp_set = sp_from_names
        R["sample"] = {"files": len(samp), "name_not_matching": samp_bad, "duplicate_names": samp_dup, "participants_in_files": len(sp_from_names),
                       "participants_excluded_in_main": len(sp_set),
                       "participants_expert_group": sum(1 for p in sp_set if p <= NP.pmax),
                       "by_exercise": dict(sorted(Counter("E%02d" % r["E"] for r in samp).items())),
                       "E01_front": sum(1 for r in samp if r["E"] == 1 and r["A"] == "F"),
                       "participants_source": "rules.json(파일 이름의 수행자를 모두 담는지 대조함)" if sp_rules is not None else "표본 폴더의 파일 이름"}
        R["checks"]["sample_files"] = compare("표본 파일 수", len(samp), val(rules["test_set"]["sample"]["expected_count"]), warn)
        ts = rules["test_set"]
        exE = int(str(val(ts["exercise"])).lstrip("E"))
        dirn = val(ts["direction"])
        base_idx = [i for i, v in enumerate(vids) if v["name"]["E"] == exE and v["name"]["A"] == dirn and v["name"]["P"] <= NP.pmax]
        skeys = {r["key"] for r in samp}
        sps = set(sp_set)
        branches = {
            "main": [i for i in base_idx if vids[i]["name"]["P"] not in sps],
            "sensitivity": [i for i in base_idx if vids[i]["name"]["key"] not in skeys],
        }
        R["test_sets"] = {"base_E01_front_scored": {"n": len(base_idx), "K": len({vids[i]["name"]["P"] for i in base_idx})}}
        stop_msgs = []
        for bk, rk in (("main", "main_branch"), ("sensitivity", "sensitivity_branch")):
            idx = branches[bk]
            per = Counter(vids[i]["name"]["P"] for i in idx)
            info = {"이름": ts[rk]["이름"], "rule": ts[rk]["rule"], "n": len(idx), "K": len(per),
                    "sizes_desc": sorted(per.values(), reverse=True), "size_counts": size_counts(per.values()),
                    "size_cv": float(statistics.pstdev(per.values()) / statistics.mean(per.values())) if per else None,
                    "cond": cond_counts([vids[i]["name"] for i in idx], codes),
                    "sample_videos_inside": sum(1 for i in idx if vids[i]["name"]["key"] in skeys)}
            e = ts[rk]["expected"]
            chk = {"n": info["n"] == e["n"], "K": info["K"] == e["K"], "size_counts": info["size_counts"] == {k: v for k, v in sorted(e["size_counts"].items(), key=lambda kv: -int(kv[0]))},
                   "cond": info["cond"] == e["cond"]}
            info["check_vs_expected"] = chk
            if not all(chk.values()):
                stop_msgs.append("%s 갈래가 기대(이름 칸 셈)와 다르다: %s" % (ts[rk]["이름"], [k for k, v in chk.items() if not v]))
            R["test_sets"][bk] = info
        if stop_msgs:
            if a.allow_count_mismatch:
                warn.extend(stop_msgs)
            else:
                write_outputs(a.out, R, partial=True)
                raise Stop(EXIT_COUNT, " / ".join(stop_msgs) + " — 까닭을 확인한 뒤에만 --allow-count-mismatch")
    if a.names_only:
        R["note"] = "names-only: 0번 칸(영상 이름) · 파일 목록 · 표본 이름만 셌다. 값 칸은 읽지 않았다."
        R["head"]["seconds"] = round(time.time() - t0, 1)
        write_outputs(a.out, R)
        print_summary(R)
        return 0

    # ====================== 값 칸(필수 규칙이 채워진 뒤에만 여기까지 온다)
    items = st["items"]
    items_idx = {it: k for k, it in enumerate(items)}
    scored = [v for v in vids if v["vals"].shape[0] == int(val(rules["label_csv"]["raters_per_video"]))]
    # --- 이미 본 집계와 대조(양성 대조 — 읽기 꼴 확인)
    asn = rules["already_seen"]
    want = {k: v for k, v in val(asn["complete_agreement"]).items()}
    ca = {"already_seen": {"complete_agreement": want, "denominator": asn["complete_agreement"]["denominator"]}, "variants": {},
          "values": "raw — 정정1(11-15): 허용 값 거르기 없이 원래 값으로 센다(11-11 셈과 같은 꼴)"}
    # 분모 3009 의 정의는 기록에 없다 — 두 꼴로 세어 둘 다 보인다(전부 · 뒤에 남는 줄이 붙은 영상을 뺀 것).
    for variant, pool in (("A 3인 값이 다 있는 모든 영상", scored),
                          ("B A 에서 뒤에 남는 줄이 붙은 영상을 뺌", [v for v in scored if not v.get("extra_rows_after")])):
        cnt = {}
        # 정정1(11-15): 11-11 셈은 CSV 의 원래 값으로 셌다(허용 값 거르기 없음). 거른 값(vals)으로 세면 한 문항의
        # 범위 밖 칸이 그 영상을 모든 문항에서 빼 버려 읽기 꼴이 맞아도 어긋난다(11:56 첫 실행 종료 4). 본 분석은 vals 그대로.
        full = [v for v in pool if not np.isnan(v["vals_raw"]).any()]
        for it in items:
            j = items_idx[it]
            cnt[it] = int(sum(1 for v in full if np.allclose(v["vals_raw"][:, j], v["vals_raw"][0, j])))
        diffs = {it: cnt[it] - want[it] for it in want}
        ca["variants"][variant] = {"denominator": len(full), "complete_agreement": cnt, "difference(got-seen)": diffs,
                                   "within_1_each": all(abs(d) <= 1 for d in diffs.values()),
                                   "exact": all(d == 0 for d in diffs.values()) and len(full) == asn["complete_agreement"]["denominator"]}
    ca["within_1_each_any"] = any(v["within_1_each"] for v in ca["variants"].values())
    ca["exact_any"] = any(v["exact"] for v in ca["variants"].values())
    if not ca["within_1_each_any"]:
        msg = ("이미 본 완전 일치 수와 1 넘게 다른 문항이 있다(두 분모 모두) — 행 구조 · 칸 대응을 의심한다: %s"
               % {k: v["difference(got-seen)"] for k, v in ca["variants"].items()})
        if not a.allow_count_mismatch:
            # 읽기 꼴이 틀렸으면 α · G-M 을 세지 않고 멈춘다(이미 본 값의 대조만 남긴다)
            R["positive_control_already_seen"] = {"complete_agreement": ca}
            write_outputs(a.out, R, partial=True)
            raise Stop(EXIT_FORMAT, msg)
        warn.append(msg)
    # 점수(문항에서 낸 점수 · 점수 칸)
    sc = {}
    vs = np.array([np.nanmean(np.nansum(v["vals"], 1)) / len(items) * 100 for v in scored if not np.isnan(v["vals"]).any()])
    sc["문항 합에서 낸 점수(평가자 평균 · 7점 만점을 100 으로)"] = {"median": float(np.median(vs)), "count_100": int(np.sum(vs > 100 - 1e-6)), "count_lt60": int(np.sum(vs < 60))}
    for ci in range(len(rules["label_csv"]["columns"]["score_cols"])):
        colv = np.array([np.nanmean(v["scores"][:, ci]) if np.any(~np.isnan(v["scores"][:, ci])) else np.nan for v in scored])
        ok = colv[~np.isnan(colv)]
        sc["점수 칸 %d(영상마다 비지 않은 값의 평균)" % rules["label_csv"]["columns"]["score_cols"][ci]] = {
            "videos_with_value": int(ok.size), "median": float(np.median(ok)) if ok.size else None,
            "count_100": int(np.sum(np.abs(ok - 100) < 1e-6)) if ok.size else None, "count_lt60": int(np.sum(ok < 60)) if ok.size else None}
    sc["already_seen"] = {"median": asn["score"]["median"], "count_100": asn["score"]["count_100"], "count_lt60": asn["score"]["count_lt60"]}
    R["positive_control_already_seen"] = {"complete_agreement": ca, "score": sc}
    # --- 문항별 분포(전체 점수 영상)
    R["item_distribution_all_scored"] = {it: item_distribution(np.array([v["vals"][:, items_idx[it]] for v in scored]), it, rules) for it in items}
    # --- 갈래마다
    R["branches"] = {}
    for bk in ("main", "sensitivity"):
        idx = branches[bk]
        bv = [vids[i] for i in idx]
        if any(v["vals"].shape[0] != 3 for v in bv):
            raise Stop(EXIT_FORMAT, "시험 집합 안에 평가자 줄이 3 이 아닌 영상이 있다(%s 갈래)" % rules["test_set"][bk + "_branch"]["이름"])
        ps = sorted({v["name"]["P"] for v in bv})
        pidx = {p: k for k, p in enumerate(ps)}
        cl = np.array([pidx[v["name"]["P"]] for v in bv], dtype=int)
        K = len(ps)
        # 결측 규칙 — 통계를 내기 전에 본다(결측을 어떻게 다룰지는 설계서에 없다 · 정해지지 않았으면 멈춘다)
        cand_j = [items_idx[str(x)] for x in val(rules["endpoint"]["candidates"])]
        nmiss = int(sum(np.sum((~np.isnan(np.array([v["vals"][:, j] for v in bv]))).sum(1) < 3) for j in cand_j))
        mr = val(rules["endpoint"]["missing_rule"])
        if nmiss and mr is None:
            raise Stop(EXIT_MISSING, "%s 갈래의 끝점 후보 문항에 값이 셋보다 적은 (영상 × 문항)이 %d 건 있다 — rules.json endpoint.missing_rule 을 정한 뒤 다시 돌린다" % (rules["test_set"][bk + "_branch"]["이름"], nmiss))
        if nmiss and mr != "exclude_video_for_item":
            raise Stop(EXIT_INPUT, "endpoint.missing_rule 은 지금 'exclude_video_for_item' 만 구현돼 있다")
        ls = label_stats_for_branch(bv, cl, K, items_idx, rules, seed, Bg, B2, "branch=" + bk)
        # G-M
        gms = {}
        for it, r in ls.items():
            terms = r.pop("_alpha_lt1_terms")
            est_it = r["alpha_lt1"]["cluster"]["est"]
            def rerun(terms=terms, it=it, est_it=est_it, bk=bk, cl=cl, K=K):
                d = S.boot_alpha_binary(terms, cl, K, S.rng_for(seed, "branch=%s|a_lt1|cluster|rerun|%s" % (bk, it)), Brerun)
                return S.summarize_boot(est_it, d, K)
            gms[it] = gm_decide(r["alpha_lt1"]["cluster"], r["dichotomy_main"]["pos"], r["dichotomy_main"]["neg"], rules, rerun)
        R["branches"][bk] = {"이름": rules["test_set"][bk + "_branch"]["이름"], "n": len(bv), "K": K,
                             "item_distribution": {it: item_distribution(np.array([v["vals"][:, items_idx[it]] for v in bv]), it, rules) for it in items},
                             "endpoint_candidates": ls, "GM": gms}
    # --- 끝점 문항(규칙 4: 정한 순서에서 G-M 을 통과한 첫 문항 · 판정 갈래 = evaluated_on)
    order = [str(x) for x in val(rules["endpoint"]["order"])]
    ev = val(rules["gate_GM"]["evaluated_on"])
    evk = "main" if ev == "main_branch" else "sensitivity"
    sel, trail = None, []
    for it in order:
        g = R["branches"][evk]["GM"][it]
        trail.append({"item": it, "pass": g["pass"], "lb": g["lb"], "pos": g["pos"], "neg": g["neg"]})
        if g["pass"] and sel is None:
            sel = it
    other = "sensitivity" if evk == "main" else "main"
    R["endpoint_selection"] = {
        "order": order, "evaluated_on": R["branches"][evk]["이름"], "trail": trail,
        "endpoint_item": sel, "scenario": ("G-M 통과 — 끝점 문항 %s" % sel) if sel else "X3 — 후보 문항(%s) 모두 G-M 실패 → H3 은 처음부터 2차 기술(506행 · 587행)" % " · ".join(order),
        "same_in_other_branch": {it: R["branches"][other]["GM"][it]["pass"] for it in order},
        "e01_definition_branch": val(rules["test_set"]["e01_definition_branch"]),
        "note": "E01 정의 갈래가 ② 이면 외부 시험을 하지 않는다(189행) — 이 집계는 기술로만 쓴다" if val(rules["test_set"]["e01_definition_branch"]) == "②" else "",
    }
    R["head"]["seconds"] = round(time.time() - t0, 1)
    write_outputs(a.out, R)
    print_summary(R)
    if a.debug and fake:
        print("[FAKE 시험 — debug] 갈래 크기:", {k: (v["n"], v["K"]) for k, v in R["branches"].items()})
    return 0


# ====================================================================== 출력
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [_clean(x) for x in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def f3(x):
    return "—" if x is None or (isinstance(x, float) and not math.isfinite(x)) else ("%.3f" % x)


def write_outputs(out, R, partial=False):
    os.makedirs(out, exist_ok=True)
    tag = "_부분" if partial else ""
    with open(os.path.join(out, "f0_aggregate_결과%s.json" % tag), "w", encoding="utf-8") as f:
        json.dump(_clean(R), f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "f0_aggregate_결과%s.md" % tag), "w", encoding="utf-8") as f:
        f.write(render_md(R))


def render_md(R):
    h = R["head"]
    L = ["# F0 로컬 집계 결과(F0b 재료 · 집계만)", "",
         "> 재설계서 v0.4 3-2 규칙 8(196행) · G-M(506행). 영상 이름 · 수행자 번호 · 평가자 칸의 글은 싣지 않는다.", "",
         "## 머리(지문)", "",
         "| 칸 | 값 |", "|---|---|"]
    for k in ("센 시각", "mode", "rules_version", "rules_sha256", "labels_sha256", "labels_bytes", "seed", "seed_source", "design_doc_sha256_16", "fake_input", "seconds"):
        L.append("| %s | %s |" % (k, h.get(k)))
    L.append("| 스크립트 sha256 | %s |" % " · ".join("%s %s" % (k, v[:16]) for k, v in h["script_sha256"].items()))
    L.append("| 파일 목록 sha256(앞 16) | %s |" % (h.get("filelist_sha256_16")))
    L.append("| 표본 이름 목록 sha256(앞 16) | %s |" % h.get("sample_names_sha256_16"))
    L.append("| 부트스트랩 | %s |" % json.dumps(h["bootstrap"], ensure_ascii=False))
    L.append("| 환경 | %s |" % json.dumps(h["env"], ensure_ascii=False))
    L += ["", "## 경고(%d)" % len(R["warnings"]), ""]
    L += ["- " + w for w in R["warnings"]] or ["- 없음"]
    st = R["csv_structure"]
    L += ["", "## CSV 읽기 꼴", "", "| 칸 | 값 |", "|---|---|"]
    for k in ("rows_total", "body_rows", "named_rows", "col0_empty_rows", "col0_nonmatching_nonempty", "duplicate_names", "leading_rows_before_first_name", "blank_rows", "row_structure_detected", "run_lengths", "rows_per_video", "judge_labels_per_video", "leftover_row_groups"):
        if k in st:
            L.append("| %s | %s |" % (k, json.dumps(st[k], ensure_ascii=False)))
    if "item_cell_kinds" in st:
        L += ["", "문항 칸의 꼴(평가자 줄 · 수만): " + json.dumps(st["item_cell_kinds"], ensure_ascii=False)]
    L += ["", "## 대조(이미 센 값 · 기대)", "", "| 대조 | 같음 | 센 값 | 기대 |", "|---|---|---|---|"]
    for k, c in R.get("checks", {}).items():
        L.append("| %s | %s | %s | %s |" % (k, "✅" if c["same"] else "❌", json.dumps(c["got"], ensure_ascii=False), json.dumps(c["expected"], ensure_ascii=False)))
    cc = R.get("csv_counts")
    if cc:
        L += ["", "## «운동 × 방향 × 수행자»별 편수 — CSV 점수 영상(수행자 번호 없이)", "", "| 운동 | 방향 | 무리 | 사람 | 편수 | 사람당 편수 분포 |", "|---|---|---|---|---|---|"]
        for r in cc["exercise_direction_participant"]:
            L.append("| %s | %s | %s | %d | %d | %s |" % (r["exercise"], r["direction"], r["group"], r["participants"], r["videos"], r["per_participant_counts"]))
    fc = R.get("filelist_counts")
    if fc:
        L += ["", "## «운동 × 방향 × 수행자»별 편수 — 파일 목록(mp4 · 번호 없이)", "", "| 운동 | 방향 | 무리 | 사람 | 편수 | 사람당 편수 분포 |", "|---|---|---|---|---|---|"]
        for r in fc["exercise_direction_participant"]:
            L.append("| %s | %s | %s | %d | %d | %s |" % (r["exercise"], r["direction"], r["group"], r["participants"], r["videos"], r["per_participant_counts"]))
        L += ["", "목록에만 있는 영상: %s" % json.dumps(fc["list_only"], ensure_ascii=False), "CSV 에만 있는 영상: %s" % fc["csv_only"]]
    if R.get("paper_vs_release"):
        L += ["", "## 논문 ↔ 배포본 수(F-26 · 186행)", "", "| 항목 | 논문·README | 배포본 | 출처 |", "|---|---|---|---|"]
        for r in R["paper_vs_release"]:
            rel = " · ".join("%s %s" % (k, json.dumps(v, ensure_ascii=False)) for k, v in r.items() if k.startswith("배포본"))
            L.append("| %s | %s | %s | %s |" % (r["항목"], json.dumps(r["논문·README"], ensure_ascii=False), rel, r["출처"]))
    if R.get("sample"):
        L += ["", "## 표본(파일 이름만)", "", json.dumps(R["sample"], ensure_ascii=False)]
    ts = R.get("test_sets")
    if ts:
        L += ["", "## 시험 집합(주 갈래 (나) · 민감도 (가))", "", "| 갈래 | n | K | 수행자당 편수 | 크기 CV | 조건 층 | 기대와 같음 |", "|---|---|---|---|---|---|---|"]
        for bk in ("main", "sensitivity"):
            b = ts.get(bk)
            if b:
                L.append("| %s | %d | %d | %s | %s | %s | %s |" % (b["이름"], b["n"], b["K"], b["size_counts"], f3(b["size_cv"]), b["cond"], b["check_vs_expected"]))
    pc = R.get("positive_control_already_seen")
    if pc:
        ca = pc["complete_agreement"]
        L += ["", "## 양성 대조 — 이미 본 집계(11-11)와 같은가(읽기 꼴 확인)", ""]
        vn = list(ca["variants"].keys())
        L.append("| 문항 | 이미 본 값 | " + " | ".join("%s(차)" % k for k in vn) + " |")
        L.append("|---|---|" + "---|" * len(vn))
        for it in sorted(ca["already_seen"]["complete_agreement"], key=int):
            L.append("| %s | %s | %s |" % (it, ca["already_seen"]["complete_agreement"][it],
                                          " | ".join("%d(%+d)" % (ca["variants"][k]["complete_agreement"][it], ca["variants"][k]["difference(got-seen)"][it]) for k in vn)))
        L.append("| 분모 | %s | %s |" % (ca["already_seen"]["denominator"], " | ".join(str(ca["variants"][k]["denominator"]) for k in vn)))
        L.append("")
        L.append("문항마다 1 안쪽(어느 분모든): %s · 글자까지 같음(어느 분모든): %s" % ("✅" if ca["within_1_each_any"] else "❌", "✅" if ca["exact_any"] else "—"))
        if "score" in pc:   # 완전 일치 대조에서 멈춘 판(_부분)에는 점수 대조가 아직 없다
            L += ["", "점수: " + json.dumps(pc["score"], ensure_ascii=False)]
        else:
            L += ["", "점수 대조: 하지 않음 — 완전 일치 대조에서 멈춤"]
    br = R.get("branches")
    if br:
        for bk in ("main", "sensitivity"):
            b = br[bk]
            L += ["", "## 갈래 %s — n %d · K %d" % (b["이름"], b["n"], b["K"]), "",
                  "문항별 값 분포(평가자 값의 수): " + json.dumps(b["item_distribution"], ensure_ascii=False), "",
                  "| 문항 | 이분화 주(양/음/결측) | 민감도 | 엄한 2차 | α 이진(<1) · 하한 t(K−1)·SE 군집 | 영상 단위 하한 t(n−1)·SE | 영상 단위 백분위 하한 | 군집 백분위 하한 | α 이진(=0) | α 순서형 | ICC 이진 주 라벨 | ICC 순서형 합 | G-M |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for it, r in b["endpoint_candidates"].items():
                g = b["GM"][it]
                a1 = r["alpha_lt1"]
                L.append("| %s | %s | %s | %s | %s (SE %s · 하한 %s) | %s | %s | %s | %s | %s | %s [%s, %s] | %s [%s, %s] | %s |" % (
                    it,
                    "%d/%d/%d" % (r["dichotomy_main"]["pos"], r["dichotomy_main"]["neg"], r["dichotomy_main"]["missing"]),
                    "%d/%d/%d" % (r["dichotomy_sensitivity"]["pos"], r["dichotomy_sensitivity"]["neg"], r["dichotomy_sensitivity"]["missing"]),
                    "%d/%d/%d" % (r["dichotomy_strict_secondary"]["pos"], r["dichotomy_strict_secondary"]["neg"], r["dichotomy_strict_secondary"]["missing"]),
                    f3(a1["cluster"]["est"]), f3(a1["cluster"]["se"]), f3(a1["cluster"]["lb_t"]),
                    f3(a1["unit"]["lb_t"]), f3(a1["unit"]["pct_2_5"]), f3(a1["cluster"]["pct_2_5"]),
                    f3(r["alpha_eq0"]["cluster"]["est"]), f3(r["alpha_ordinal"]["cluster"]["est"]),
                    f3(r["icc_binary_main"]["est"]), f3(r["icc_binary_main"]["pct_2_5"]), f3(r["icc_binary_main"]["pct_97_5"]),
                    f3(r["icc_ordinal_sum"]["est"]), f3(r["icc_ordinal_sum"]["pct_2_5"]), f3(r["icc_ordinal_sum"]["pct_97_5"]),
                    ("통과" if g["pass"] else "실패") + (" · 경계 근처(다시 셈)" if g.get("near_boundary") else "")))
    es = R.get("endpoint_selection")
    if es:
        L += ["", "## 끝점 문항(규칙 4 · 192행 · 506행)", "", "- 순서: %s · 판정 갈래: %s" % (es["order"], es["evaluated_on"]),
              "- 차례: " + " → ".join("%s(%s · 하한 %s · 양 %d · 음 %d)" % (t["item"], "통과" if t["pass"] else "실패", f3(t["lb"]), t["pos"], t["neg"]) for t in es["trail"]),
              "- **결과: %s**" % es["scenario"], "- 다른 갈래의 G-M(참고): %s" % es["same_in_other_branch"],
              "- E01 정의 갈래: %s %s" % (es["e01_definition_branch"], es["note"])]
    if R.get("note"):
        L += ["", R["note"]]
    return "\n".join(L) + "\n"


def print_summary(R):
    h = R["head"]
    print("F0 집계 — %s · 모드 %s · rules %s · 라벨 %s · 시드 %s(%s)" % (h["센 시각"], h["mode"], h["rules_sha256"][:16], h["labels_sha256"][:16], h["seed"], h["seed_source"]))
    print("경고 %d 건" % len(R["warnings"]))
    for w in R["warnings"]:
        print("  - " + w)
    ts = R.get("test_sets")
    if ts:
        for bk in ("main", "sensitivity"):
            if bk in ts:
                b = ts[bk]
                print("시험 집합 %s: n %d · K %d · 기대와 같음 %s" % (b["이름"], b["n"], b["K"], all(b["check_vs_expected"].values())))
    es = R.get("endpoint_selection")
    if es:
        print("G-M 차례(%s): %s" % (es["evaluated_on"], " → ".join("%s %s(하한 %s)" % (t["item"], "통과" if t["pass"] else "실패", f3(t["lb"])) for t in es["trail"])))
        print("결과:", es["scenario"])
    print("걸린 시간 %.1f s" % h.get("seconds", float("nan")))


if __name__ == "__main__":
    sys.exit(main())
