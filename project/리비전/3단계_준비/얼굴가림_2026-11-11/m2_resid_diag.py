#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 가린 뒤 남은 검출의 속: 검증이 돌려준 «더 가릴 자리»·«큰 잔여»가 이미 있는 가림과 어떤 사이인가 (2026-11-11 밤). 건수만 낸다.

왜: 닫기는 «더 가릴 자리»를 가림에 더하고 한 바퀴를 다시 돈다. 남은 검출이 «검정 타원이 만든 헛검출»이면 가릴수록 새로 생겨 닫히지 않는다.
    → 남은 검출마다 (가) 자리(머리 근처 · 다른 가림 위 · 사람 상자 밖 · 몸 위) (나) 그 프레임의 가림에 덮인 비율 (다) 겹친 가림의 출처
       (라) 같은 자리 묶음 수와 이어진 길이를 세어 «가림에 붙어 생긴 것»과 «가림과 떨어진 새 자리»를 가른다.
읽는 것: plan/<set>/<id>.npz · verify/<set>/<id>.npz · 자세(사람 상자). 프레임은 읽지 않는다.
실행: ~/pose_models/rtm/bin/python -I m2_resid_diag.py wlu|controls
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
from m2_common import ids_of, load_pose                                # noqa: E402
from m2_plan import HEAD_SRC, SRC, cluster_idx, scaled                # noqa: E402

NAME = {v: k for k, v in SRC.items()}
BINS = ((0.0, 0.0, "0"), (0.0, 0.3, "0~0.3"), (0.3, 0.8, "0.3~0.8"), (0.8, 1.01, "0.8 이상"))


def cov_bin(c):
    if c <= 0:
        return "0"
    for lo, hi, nm in BINS[1:]:
        if lo < c <= hi or (nm == "0.8 이상" and c >= 0.8):
            return nm
    return "0.3~0.8"


def one(which, vid, T):
    pp = os.path.join(HERE, "plan", which, vid + ".npz")
    vp = os.path.join(HERE, "verify", which, vid + ".npz")
    if not (os.path.exists(pp) and os.path.exists(vp)):
        return False
    z, vz = np.load(pp), np.load(vp)
    n = int(z["n_frames"])
    masks = [[] for _ in range(n)]
    msrc = [[] for _ in range(n)]
    heads_at = [[] for _ in range(n)]
    for f, e, s, d in zip(z["frame"], z["ell"], z["src"], z["dil"]):
        e = tuple(float(v) for v in e)
        masks[int(f)].append(e)
        msrc[int(f)].append(int(s))
        if int(s) in HEAD_SRC and not int(d):
            heads_at[int(f)].append(e)
    P = load_pose(which, vid)
    PA = L.load_people(which, vid)
    persons = {}

    def in_person(j, bc):
        if j not in persons:
            persons[j] = L.persons_at(P, PA, j)
        for (kp, sc, box) in persons[j]:
            if not np.all(np.isfinite(box)):
                continue
            bw, bh = box[2] - box[0], box[3] - box[1]
            if box[0] - 0.1 * bw <= bc[0] <= box[2] + 0.1 * bw and box[1] - 0.1 * bh <= bc[1] <= box[3] + 0.1 * bh:
                return True
        return False

    def place(j, bc):
        for e in heads_at[j]:
            if L.in_ellipse(scaled(e, 1.5), [bc])[0]:
                return "머리 근처"
        if masks[j] and L.in_any(masks[j], [bc])[0]:
            return "다른 가림 위"
        return "몸 위" if in_person(j, bc) else "사람 상자 밖"

    for kind, fk, ek in (("더 가릴 자리", "frame", "ell"), ("큰 잔여", "big_frame", "big_ell")):
        fr, el = vz[fk], vz[ek]
        rows = []
        for j, e in zip(fr, el):
            j = int(j)
            e = tuple(float(v) for v in e)
            pl = place(j, np.array(e[:2]))
            pts = L.ell_points(e)
            c = float(L.in_any(masks[j], pts).mean()) if masks[j] else 0.0
            T[(kind, pl, cov_bin(c))] += 1
            T[(kind, pl, "합")] += 1
            if c > 0:                                                 # 가장 많이 겹친 가림의 출처
                best, bs = 0.0, None
                for m, s in zip(masks[j], msrc[j]):
                    v = float(L.in_ellipse(m, pts).mean())
                    if v > best:
                        best, bs = v, s
                T[(kind, pl, "src", NAME.get(bs, "?"))] += 1
            rows.append((j, e[0], e[1], 2 * max(e[2], e[3])))
            T[(kind, "넓이÷화면", "합")] += float(np.pi * e[2] * e[3]) / float(int(z["w"]) * int(z["h"]))
        if rows:
            groups = cluster_idx(rows)
            T[(kind, "묶음")] += len(groups)
            for g in groups:
                span = max(rows[i][0] for i in g) - min(rows[i][0] for i in g) + 1
                T[(kind, "묶음 길이", "1" if len(g) == 1 else ("2~5" if len(g) <= 5 else ("6~30" if len(g) <= 30 else "31 이상")))] += 1
                T[(kind, "묶음 구간", "≤5프레임" if span <= 5 else ("6~60" if span <= 60 else "61 이상"))] += 1
            T[(kind, "영상")] += 1
    return True


def main():
    which = sys.argv[1]
    T = collections.Counter()
    n = sum(1 for v in ids_of(which) if one(which, v, T))
    print(f"== {which}: 영상 {n} — 가린 뒤 남은 검출(검증이 돌려준 것)과 이미 있는 가림의 사이")
    for kind in ("더 가릴 자리", "큰 잔여"):
        tot = sum(T[(kind, pl, "합")] for pl in ("머리 근처", "다른 가림 위", "사람 상자 밖", "몸 위"))
        print(f"  [{kind}] {tot}곳 · 영상 {T[(kind, '영상')]} · 같은 자리 묶음 {T[(kind, '묶음')]}"
              f" · 타원 넓이 합 ÷ 화면 {T[(kind, '넓이÷화면', '합')]:.2f}(프레임 하나를 1 로)")
        for pl in ("머리 근처", "다른 가림 위", "사람 상자 밖", "몸 위"):
            s = T[(kind, pl, "합")]
            if not s:
                continue
            bins = " · ".join(f"{nm} {T[(kind, pl, nm)]}" for _, _, nm in BINS)
            srcs = " ".join(f"{k[3]} {v}" for k, v in sorted(((k, v) for k, v in T.items() if len(k) == 4 and k[0] == kind and k[1] == pl and k[2] == "src"), key=lambda kv: -kv[1]))
            print(f"     {pl} {s} — 그 프레임의 가림에 덮인 비율: {bins} | 가장 많이 겹친 가림의 출처: {srcs if srcs else '없음'}")
        print("     묶음의 크기(검출 수): " + " · ".join(f"{k} {T[(kind, '묶음 길이', k)]}" for k in ("1", "2~5", "6~30", "31 이상"))
              + " | 묶음이 걸친 구간: " + " · ".join(f"{k} {T[(kind, '묶음 구간', k)]}" for k in ("≤5프레임", "6~60", "61 이상")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
