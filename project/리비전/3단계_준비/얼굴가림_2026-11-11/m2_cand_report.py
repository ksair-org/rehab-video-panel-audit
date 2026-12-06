#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 후보(확대 재검출로 확인되지 않은 YuNet 검출)의 속을 숫자로 본다 (2026-11-11 밤). 건수만 낸다.

왜: 확인 안 된 후보가 WLU 9,564개 · 대조 9,232개다. 전부 눈으로 볼 수 없으니 «어디에 · 얼마나 얼굴답게 · 얼마나 오래» 있는지를 세어
    규칙(사람 상자 밖은 전부 가린다 · 몸 위 높은 점수는 어떻게 하나)과 눈 확인 장수를 정한다.
무엇: 자리(밖/몸) × 원래 점수 × 확대 점수 · 몸 위 후보의 가장 가까운 자세 점 · 머리 타원에서 떨어진 거리 · 상자 크기 ÷ 머리 크기 ·
      같은 자리 묶음(영상 안에서 중심이 상자 한 변 안) 수와 이어진 길이.
실행: ~/pose_models/rtm/bin/python -I m2_cand_report.py wlu|controls
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                    # noqa: E402

import m2_lib as L                                    # noqa: E402
from m2_common import ids_of, load_pose               # noqa: E402
from m2_plan import CLS, SRC                          # noqa: E402

HEAD_SRC = (SRC["K"], SRC["I"], SRC["H"], SRC["S"])
NAMES = dict(L.BODY_NAMES)
NAMES.update({0: "얼굴점", 1: "얼굴점", 2: "얼굴점", 3: "귀", 4: "귀", 17: "정수리", 18: "목", 19: "엉덩이"})


def sbin(s):
    return "0.3~0.4" if s < 0.4 else "0.4~0.5" if s < 0.5 else "0.5~0.6" if s < 0.6 else "0.6~0.8" if s < 0.8 else "0.8 이상"


def zbin(zy, zv):
    if zv > 0:
        return "Vision"
    return "없음" if zy <= 0 else "0.3~0.45" if zy < 0.45 else "0.45~0.6" if zy < 0.6 else "0.6 이상"


def clusters(rows):
    """rows: [(프레임, cx, cy, 크기, 점수)] → 같은 자리 묶음 [(개수, 처음, 끝, 가장 높은 점수)] (탐욕 — 순서대로 가까운 묶음에 넣는다)."""
    cl = []
    for (j, cx, cy, sz, sc) in sorted(rows):
        hit = None
        for c in cl:
            if abs(cx - c["cx"]) <= max(sz, c["sz"]) and abs(cy - c["cy"]) <= max(sz, c["sz"]):
                hit = c
                break
        if hit is None:
            cl.append({"cx": cx, "cy": cy, "sz": sz, "n": 1, "a": j, "b": j, "top": sc})
        else:
            k = hit["n"]
            hit["cx"] = (hit["cx"] * k + cx) / (k + 1)
            hit["cy"] = (hit["cy"] * k + cy) / (k + 1)
            hit["sz"] = max(hit["sz"], sz)
            hit["n"] = k + 1
            hit["b"] = j
            hit["top"] = max(hit["top"], sc)
    return [(c["n"], c["a"], c["b"], c["top"]) for c in cl]


def main():
    which = sys.argv[1]
    T = collections.Counter()
    near = collections.Counter()
    hd = collections.Counter()
    rel = collections.Counter()
    cl_out, cl_body = [], []
    vids_out = vids_body = vids_bodyhi = 0
    n_vid = 0
    for vid in ids_of(which):
        pp = os.path.join(HERE, "plan", which, vid + ".npz")
        if not os.path.exists(pp):
            continue
        n_vid += 1
        z = np.load(pp)
        cand = z["cand"]
        if not len(cand):
            continue
        P = load_pose(which, vid)
        PA = L.load_people(which, vid)
        heads = collections.defaultdict(list)
        for f, e, s, d in zip(z["frame"], z["ell"], z["src"], z["dil"]):
            if int(s) in HEAD_SRC and not int(d):
                heads[int(f)].append(tuple(float(v) for v in e))
        ro, rb = [], []
        any_out = any_body = any_hi = False
        for (j, x, y, w, h, sc, cl, zy, zv, ok) in cand:
            j = int(j)
            where = "밖" if int(cl) == CLS["밖"] else "몸"
            T[(where, "확인" if ok else "미확인", sbin(sc))] += 1
            if ok:
                continue
            T[(where, "확대", zbin(zy, zv))] += 1
            c = np.array([x + w / 2, y + h / 2], dtype=np.float64)
            sz = float(max(w, h))
            if where == "밖":
                ro.append((j, c[0], c[1], sz, float(sc)))
                any_out = True
                continue
            rb.append((j, c[0], c[1], sz, float(sc)))
            any_body = True
            hi = "높음(≥0.6)" if sc >= 0.6 else "낮음"
            any_hi = any_hi or sc >= 0.6
            # 가장 가까운 자세 점
            best, bd = "없음", None
            for (kp, s_, box) in L.persons_at(P, PA, j):
                for i in range(min(len(kp), 26)):
                    if s_[i] < L.TAU or i not in NAMES:
                        continue
                    d = float(np.linalg.norm(kp[i] - c))
                    if bd is None or d < bd:
                        best, bd = NAMES[i], d
            if bd is not None and bd > 1.5 * sz:
                best = "어느 점과도 멂"
            near[(hi, best)] += 1
            # 머리 타원에서의 거리(타원 반지름 단위) · 상자 크기 ÷ 머리 타원 세로 지름
            if heads[j]:
                dd, rr = None, None
                for e in heads[j]:
                    du = (c[0] - e[0]) * e[4] + (c[1] - e[1]) * e[5]
                    dv = -(c[0] - e[0]) * e[5] + (c[1] - e[1]) * e[4]
                    q = float(np.hypot(du / e[2], dv / e[3]))
                    if dd is None or q < dd:
                        dd, rr = q, sz / (2.0 * e[2])
                hd[(hi, "1.5~2.5" if dd < 2.5 else "2.5~4" if dd < 4 else "4~8" if dd < 8 else "8 이상")] += 1
                rel[(hi, "0.3 미만" if rr < 0.3 else "0.3~0.6" if rr < 0.6 else "0.6~1.2" if rr < 1.2 else "1.2~2" if rr < 2 else "2 이상")] += 1
            else:
                hd[(hi, "머리 타원 없음")] += 1
        vids_out += any_out
        vids_body += any_body
        vids_bodyhi += any_hi
        cl_out.extend(clusters(ro))
        cl_body.extend(clusters(rb))

    def show(title, keys, counter, lead):
        print(f"  {title}: " + " · ".join(f"{k} {counter[lead + (k,)]}" for k in keys))

    S = ["0.3~0.4", "0.4~0.5", "0.5~0.6", "0.6~0.8", "0.8 이상"]
    Z = ["없음", "0.3~0.45", "0.45~0.6", "0.6 이상", "Vision"]
    print(f"== {which}: 계획이 있는 영상 {n_vid}")
    for where in ("밖", "몸"):
        show(f"[{where}] 확인된 후보의 원래 점수", S, T, (where, "확인"))
        show(f"[{where}] 확인 안 된 후보의 원래 점수", S, T, (where, "미확인"))
        show(f"[{where}] 확인 안 된 후보의 확대 YuNet 점수", Z, T, (where, "확대"))
    for hi in ("높음(≥0.6)", "낮음"):
        tot = sum(v for (h_, _), v in near.items() if h_ == hi)
        print(f"  [몸·미확인·원래 점수 {hi}] {tot}개 — 가장 가까운 자세 점: "
              + " · ".join(f"{k} {v}" for (h_, k), v in sorted(near.items(), key=lambda kv: -kv[1]) if h_ == hi))
        print("      머리 타원에서의 거리(반지름 단위): " + " · ".join(f"{k} {v}" for (h_, k), v in sorted(hd.items()) if h_ == hi))
        print("      상자 긴 변 ÷ 머리 타원 세로 지름: " + " · ".join(f"{k} {v}" for (h_, k), v in sorted(rel.items()) if h_ == hi))
    for name, cl, nv in (("밖", cl_out, vids_out), ("몸", cl_body, vids_body)):
        if not cl:
            print(f"  [{name}] 미확인 후보 없음")
            continue
        n = np.array([c[0] for c in cl])
        span = np.array([c[2] - c[1] + 1 for c in cl])
        top = np.array([c[3] for c in cl])
        print(f"  [{name}] 미확인 후보가 있는 영상 {nv} · 같은 자리 묶음 {len(cl)}(후보 {int(n.sum())}) — 묶음 크기: 1개 {int((n == 1).sum())} · 2~5 {int(((n >= 2) & (n <= 5)).sum())}"
              f" · 6~30 {int(((n >= 6) & (n <= 30)).sum())} · 31 이상 {int((n > 30).sum())} · 이어진 길이 중앙 {int(np.median(span))}프레임"
              f" · 묶음 최고 점수 ≥0.5 {int((top >= 0.5).sum())} · ≥0.6 {int((top >= 0.6).sum())}")
    print(f"  몸 위 미확인 후보(원래 점수 ≥0.6)가 있는 영상 {vids_bodyhi}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
