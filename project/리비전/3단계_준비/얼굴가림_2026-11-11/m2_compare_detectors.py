#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 두 얼굴 검출기(YuNet · Apple Vision)를 프레임 단위로 맞대어 센다 (2026-11-11 밤). 건수만 낸다.

묻는 것: 둘째 검출기가 첫째가 놓친 프레임을 얼마나 더 잡나 · 둘을 합치면 얼마나 되나 · 추적한 사람의 머리 밖에서는 얼마나 서로 일치하나.
실행: ~/pose_models/rtm/bin/python -I m2_compare_detectors.py wlu|controls
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                     # noqa: E402

from m2_common import HEAD5, NECK, TOP, ids_of, load_dets, load_pose   # noqa: E402

VDIR = os.path.join(HERE, "vision_dets")


def load_vision(which, vid):
    z = np.load(os.path.join(VDIR, which, vid + ".npz"))
    return {"n": int(z["n_frames"]), "frame": z["frame"], "det": z["det"]}


def head_center(kp, sc, tau=0.3):
    """머리 중심과 크기(정수리–목). 못 잡으면 (None, nan)."""
    pts = [kp[i] for i in HEAD5 if sc[i] >= tau]
    size = float(np.linalg.norm(kp[TOP] - kp[NECK])) if (sc[TOP] >= tau and sc[NECK] >= tau) else float("nan")
    if len(pts) >= 2:
        return np.mean(pts, axis=0), size
    if sc[TOP] >= tau and sc[NECK] >= tau:
        return (kp[TOP] + kp[NECK]) / 2.0, size
    return None, size


def pct(a, b):
    return f"{a}/{b} ({100.0 * a / b:.1f}%)" if b else f"{a}/0"


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which not in ("wlu", "controls"):
        print("사용: m2_compare_detectors.py wlu|controls")
        return 1
    ids = ids_of(which)
    T = dict(frames=0, loc=0, y60=0, y30=0, v=0, v_and_y60=0, v_not_y60=0, y60_not_v=0, v_not_y30=0, y30_not_v=0,
             u60=0, u30=0, loc_none=0, loc_v=0, loc_u60=0, loc_u30=0)
    conf = []
    near_v = far_v = far_v_conf_y30 = far_v_conf_y60 = 0
    far_y60 = far_y60_conf_v = 0
    vid_v = vid_y60 = vid_u = 0
    per = []
    mism = 0
    multi_v = 0
    size_bins = {}
    for vid in ids:
        P = load_pose(which, vid)
        Y = load_dets(which, vid)
        V = load_vision(which, vid)
        n = P["n"]
        if not (Y["n"] == n == V["n"]):
            mism += 1
            continue
        yf60 = np.zeros(n, bool)
        yf30 = np.zeros(n, bool)
        vf = np.zeros(n, bool)
        ydet = {}
        for f, r in zip(Y["frame"], Y["det"]):
            ydet.setdefault(int(f), []).append(r)
            yf30[f] = True
            if r[14] >= 0.6:
                yf60[f] = True
        vdet = {}
        for f, r in zip(V["frame"], V["det"]):
            vdet.setdefault(int(f), []).append(r)
            vf[f] = True
            conf.append(float(r[4]))
        loc = np.zeros(n, bool)
        for j in range(n):
            c, size = head_center(P["kp"][j], P["sc"][j])
            if c is not None:
                loc[j] = True
            # 머리와 맞는지: 상자 중심–머리 중심 거리 ≤ 상자의 √(w·h)
            for r in vdet.get(j, []):
                bc = np.array([r[0] + r[2] / 2, r[1] + r[3] / 2])
                side = float(np.sqrt(max(r[2] * r[3], 1.0)))
                if c is not None and np.linalg.norm(bc - c) <= side:
                    near_v += 1
                else:
                    far_v += 1
                    ok30 = ok60 = False
                    for q in ydet.get(j, []):
                        qc = np.array([q[0] + q[2] / 2, q[1] + q[3] / 2])
                        if np.linalg.norm(qc - bc) <= side:
                            ok30 = True
                            ok60 = ok60 or q[14] >= 0.6
                    far_v_conf_y30 += ok30
                    far_v_conf_y60 += ok60
            for q in ydet.get(j, []):
                if q[14] < 0.6:
                    continue
                qc = np.array([q[0] + q[2] / 2, q[1] + q[3] / 2])
                side = float(np.sqrt(max(q[2] * q[3], 1.0)))
                if c is not None and np.linalg.norm(qc - c) <= side:
                    continue
                far_y60 += 1
                far_y60_conf_v += any(np.linalg.norm(np.array([r[0] + r[2] / 2, r[1] + r[3] / 2]) - qc) <= side for r in vdet.get(j, []))
            if len(vdet.get(j, [])) >= 2:
                multi_v += 1
            if c is not None and np.isfinite(size):
                b = "0~40" if size < 40 else "40~80" if size < 80 else "80~160" if size < 160 else "160 이상"
                s = size_bins.setdefault(b, [0, 0, 0, 0])
                s[0] += 1
                s[1] += bool(yf60[j])
                s[2] += bool(vf[j])
                s[3] += bool(yf60[j] or vf[j])
        T["frames"] += n
        T["loc"] += int(loc.sum())
        T["y60"] += int(yf60.sum())
        T["y30"] += int(yf30.sum())
        T["v"] += int(vf.sum())
        T["v_and_y60"] += int((vf & yf60).sum())
        T["v_not_y60"] += int((vf & ~yf60).sum())
        T["y60_not_v"] += int((yf60 & ~vf).sum())
        T["v_not_y30"] += int((vf & ~yf30).sum())
        T["y30_not_v"] += int((yf30 & ~vf).sum())
        T["u60"] += int((vf | yf60).sum())
        T["u30"] += int((vf | yf30).sum())
        T["loc_none"] += int((loc & ~vf & ~yf30).sum())
        T["loc_v"] += int((loc & vf).sum())
        T["loc_u60"] += int((loc & (vf | yf60)).sum())
        T["loc_u30"] += int((loc & (vf | yf30)).sum())
        vid_v += bool(vf.any())
        vid_y60 += bool(yf60.any())
        vid_u += bool((vf | yf60).any())
        per.append((n, float(yf60.mean()), float(vf.mean()), float((vf | yf60).mean()), float((vf | yf30).mean())))
    F = T["frames"]
    print(f"== {which}: 영상 {len(ids)} · 프레임 {F} · 프레임 수가 안 맞아 뺀 영상 {mism}")
    print(f"  YuNet ≥0.6 {pct(T['y60'], F)} · YuNet ≥0.3 {pct(T['y30'], F)} · Vision {pct(T['v'], F)}")
    print(f"  합집합: Vision ∪ YuNet≥0.6 {pct(T['u60'], F)} · Vision ∪ YuNet≥0.3 {pct(T['u30'], F)}")
    print(f"  Vision 만(YuNet ≥0.6 없음) {T['v_not_y60']} · YuNet ≥0.6 만(Vision 없음) {T['y60_not_v']} · 둘 다 {T['v_and_y60']}")
    print(f"  Vision 만(YuNet ≥0.3 도 없음) {T['v_not_y30']} · YuNet ≥0.3 만(Vision 없음) {T['y30_not_v']}")
    print(f"  머리 자리 잡힌 프레임 {T['loc']}: 그 가운데 Vision {pct(T['loc_v'], T['loc'])} · Vision∪YuNet≥0.6 {pct(T['loc_u60'], T['loc'])}"
          f" · Vision∪YuNet≥0.3 {pct(T['loc_u30'], T['loc'])} · 어느 검출도 없음 {pct(T['loc_none'], T['loc'])}")
    print(f"  영상 단위: Vision 1장 이상 {vid_v} · YuNet ≥0.6 1장 이상 {vid_y60} · 둘 중 하나 {vid_u}")
    if conf:
        c = np.asarray(conf)
        qs = np.quantile(c, [0, 0.05, 0.25, 0.5, 0.75, 1.0])
        print(f"  Vision 검출 {len(c)}개 · 신뢰도 최소 {qs[0]:.3f} · 5% {qs[1]:.3f} · 25% {qs[2]:.3f} · 중앙 {qs[3]:.3f} · 75% {qs[4]:.3f} · 최대 {qs[5]:.3f}"
              f" · <0.5 {int((c < 0.5).sum())} · <0.8 {int((c < 0.8).sum())}")
    print(f"  Vision 검출의 자리: 추적한 사람의 머리와 맞음 {near_v} · 떨어져 있음 {far_v}"
          f"(그 가운데 같은 자리에 YuNet ≥0.3 있음 {far_v_conf_y30} · ≥0.6 있음 {far_v_conf_y60}) · 한 프레임에 Vision 얼굴 둘 이상 {multi_v}프레임")
    print(f"  YuNet ≥0.6 떨어진 검출 {far_y60}개 가운데 같은 자리에 Vision 있음 {far_y60_conf_v}")
    print("  머리 크기별(자리 잡힌 프레임 · YuNet≥0.6 · Vision · 둘 중 하나):")
    for b in ("0~40", "40~80", "80~160", "160 이상"):
        if b in size_bins:
            s = size_bins[b]
            print(f"    {b:>7}: {s[0]} · {pct(s[1], s[0])} · {pct(s[2], s[0])} · {pct(s[3], s[0])}")
    if which == "controls":
        print("  영상별(이름 없이 · 프레임 · YuNet≥0.6 · Vision · Vision∪YuNet≥0.6 · Vision∪YuNet≥0.3) — YuNet 비율 순:")
        for n, a, b, u, u3 in sorted(per, key=lambda x: -x[1]):
            print(f"    {n:5d} · {a:.3f} · {b:.3f} · {u:.3f} · {u3:.3f}")
    else:
        a = np.asarray([p[2] for p in per])
        u = np.asarray([p[3] for p in per])
        print(f"  영상별 Vision 프레임 비율: 0 = {int((a == 0).sum())} · 0~50% = {int(((a > 0) & (a < 0.5)).sum())} · 50~95% = {int(((a >= 0.5) & (a < 0.95)).sum())} · 95% 이상 = {int((a >= 0.95).sum())}")
        print(f"  영상별 Vision∪YuNet≥0.6 비율: 0 = {int((u == 0).sum())} · 0~50% = {int(((u > 0) & (u < 0.5)).sum())} · 50~95% = {int(((u >= 0.5) & (u < 0.95)).sum())} · 95% 이상 = {int((u >= 0.95).sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
