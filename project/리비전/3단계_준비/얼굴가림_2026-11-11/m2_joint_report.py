#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 가림이 팔다리 점을 얼마나 덮나, 어느 출처가 덮나 (2026-11-11 밤). 계획(npz)과 자세 좌표만 읽는다 — 프레임은 읽지 않는다. 건수·비율만 낸다.

왜: 가린 사본은 (가) 평가자가 동작을 판정하고 (나) 자세 추정기가 다시 읽는 입력이다. 어깨·팔꿈치·손목이 검정 타원에 덮이면 둘 다 흔들린다.
    대조 15편(v3 한 바퀴): 어깨 7.6% · 팔꿈치 12.3% · 손목 7.2% 가 가림에 덮였다 → «머리 타원 자체가 덮는 몫»(피할 수 없다 — 팔이 얼굴 앞을 지난다)과
    «덧붙인 규칙이 더 덮는 몫»(줄일 수 있다)을 가른다.
방법: 자세 점수 0.5 이상인 점마다, 그 프레임의 가림을 출처 묶음을 차례로 더해 가며 덮였는지 본다(누적).
   ① K(머리 점 타원)만 → ② + I·H·S(이음·처음끝·어깨 위) → ③ + Y·y·V·z(머리 근처 검출) → ④ + Z·C·M(확인된 후보·검증이 돌려준 자리·손 가림) → ⑤ + o·f(사람 상자 밖) = 전부
   «번진 가림»(앞뒤 2프레임)은 그 출처에 넣는다.
실행: ~/pose_models/rtm/bin/python -I m2_joint_report.py wlu|controls
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
from m2_common import ids_of, load_pose                                # noqa: E402
from m2_plan import SRC                                               # noqa: E402

JOINTS = (("어깨", (5, 6)), ("팔꿈치", (7, 8)), ("손목", (9, 10)), ("엉덩이", (11, 12)), ("무릎", (13, 14)), ("발목", (15, 16)))
STAGES = (("① K", ("K",)), ("② +I·H·S", ("I", "H", "S")), ("③ +Y·y·V·z", ("Y", "y", "V", "z")), ("④ +Z·C·M", ("Z", "C", "M")), ("⑤ +o·f", ("o", "f")))


def one(which, vid):
    p = os.path.join(HERE, "plan", which, vid + ".npz")
    if not os.path.exists(p):
        return None
    z = np.load(p)
    n = int(z["n_frames"])
    stage_of = {SRC[k]: si for si, (_, ks) in enumerate(STAGES) for k in ks}
    by = [[[] for _ in STAGES] for _ in range(n)]
    for f, e, s in zip(z["frame"], z["ell"], z["src"]):
        by[int(f)][stage_of[int(s)]].append(tuple(float(v) for v in e))
    P = load_pose(which, vid)
    PA = L.load_people(which, vid)
    tot = np.zeros(len(JOINTS), dtype=np.int64)
    hit = np.zeros((len(STAGES), len(JOINTS)), dtype=np.int64)
    for j in range(n):
        if not any(by[j]):
            for (kp, sc, box) in L.persons_at(P, PA, j):
                for ji, (_, idx) in enumerate(JOINTS):
                    tot[ji] += sum(1 for i in idx if sc[i] >= 0.5)
            continue
        for (kp, sc, box) in L.persons_at(P, PA, j):
            for ji, (_, idx) in enumerate(JOINTS):
                pts = [kp[i] for i in idx if sc[i] >= 0.5]
                if not pts:
                    continue
                tot[ji] += len(pts)
                cov = np.zeros(len(pts), dtype=bool)
                for si in range(len(STAGES)):
                    if by[j][si]:
                        cov |= L.in_any(by[j][si], pts)
                    hit[si, ji] += int(cov.sum())
    return tot, hit


def main():
    which = sys.argv[1]
    T = np.zeros(len(JOINTS), dtype=np.int64)
    Hh = np.zeros((len(STAGES), len(JOINTS)), dtype=np.int64)
    per = []                                                          # 영상별 (K 만 · 전부) 덮임 비율 — 어깨·팔꿈치·손목 합
    nv = 0
    for v in ids_of(which):
        r = one(which, v)
        if r is None:
            continue
        nv += 1
        tot, hit = r
        T += tot
        Hh += hit
        up = tot[:3].sum()
        if up:
            per.append((hit[0, :3].sum() / up, hit[-1, :3].sum() / up, (hit[-1, :3].sum() - hit[0, :3].sum()) / up))
    print(f"== {which}: 영상 {nv} — 가림에 덮인 팔다리 점(점수 0.5 이상인 점 가운데 · 출처를 차례로 더한 누적)")
    print("   단계 | " + " | ".join(f"{nm}" for nm, _ in JOINTS))
    print("   점 수 | " + " | ".join(f"{int(t)}" for t in T))
    for si, (nm, _) in enumerate(STAGES):
        print(f"   {nm} | " + " | ".join(f"{100 * Hh[si, ji] / T[ji]:.2f}%" if T[ji] else "-" for ji in range(len(JOINTS))))
    print("   단계가 더한 몫(%p) — " + " · ".join(
        f"{nm}: " + "/".join(f"{100 * (Hh[si, ji] - (Hh[si - 1, ji] if si else 0)) / T[ji]:.2f}" if T[ji] else "-" for ji in range(3)) for si, (nm, _) in enumerate(STAGES)) + "  (어깨/팔꿈치/손목)")
    if per:
        a = np.array(per)
        q = lambda v: " · ".join(f"{p}% {100 * np.percentile(v, p):.1f}" for p in (50, 75, 90, 100))       # noqa: E731
        print(f"  영상별(어깨·팔꿈치·손목을 합친 덮임 비율 %): K 만 — {q(a[:, 0])} | 전부 — {q(a[:, 1])} | K 밖의 규칙이 더한 몫 — {q(a[:, 2])}")
        print(f"  전부 덮임이 10% 넘는 영상 {int((a[:, 1] > 0.10).sum())} · 20% 넘는 영상 {int((a[:, 1] > 0.20).sum())} · K 밖의 규칙이 5%p 넘게 더한 영상 {int((a[:, 2] > 0.05).sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
