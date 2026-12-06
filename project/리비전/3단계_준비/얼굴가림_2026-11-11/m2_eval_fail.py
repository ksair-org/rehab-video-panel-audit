#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 머리 점 타원이 얼굴 상자를 못 덮는 프레임의 속을 숫자로 본다 (2026-11-11 밤). 건수만 낸다.
실행: ~/pose_models/rtm/bin/python -I m2_eval_fail.py wlu|controls [RU RV]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
from m2_common import NECK, TOP, ids_of, load_dets, load_pose          # noqa: E402


def iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    i = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return i / max(a[2] * a[3] + b[2] * b[3] - i, 1e-9)


def main():
    which = sys.argv[1]
    ru = float(sys.argv[2]) if len(sys.argv) > 2 else 0.52
    rv = float(sys.argv[3]) if len(sys.argv) > 3 else 0.42
    prm = dict(L.PARAMS, RU=ru, RV=rv)
    have_v = os.path.isdir(os.path.join(HERE, "vision_dets", which))
    tot = 0
    fails = []        # (영상 번호, 프레임, 덮임, 5점 안, 점수, 거리/s, s/s_loc, 다인, kind, vision 일치, 머리 기울기, 얼굴 점수 최소)
    for vi, vid in enumerate(ids_of(which)):
        P = load_pose(which, vid)
        Y = load_dets(which, vid)
        if Y["n"] != P["n"]:
            continue
        kp, sc = P["kp"], P["sc"]
        s_raw = np.linalg.norm(kp[:, TOP] - kp[:, NECK], axis=1)
        okax = (sc[:, TOP] >= L.TAU) & (sc[:, NECK] >= L.TAU)
        s_raw = np.where(okax, s_raw, np.nan)
        s_loc = L.rolling_median(s_raw, L.PARAMS["S_WIN"])
        vdet = {}
        if have_v and os.path.exists(os.path.join(HERE, "vision_dets", which, vid + ".npz")):
            V = L.load_vision(which, vid)
            for f, r in zip(V["frame"], V["det"]):
                vdet.setdefault(int(f), []).append(r)
        for f, r in zip(Y["frame"], Y["det"]):
            if r[14] < 0.6:
                continue
            j = int(f)
            g = L.head_geom(kp[j], sc[j])
            if not g["ok"]:
                continue
            x, y, w, h = r[:4]
            bc = np.array([x + w / 2, y + h / 2])
            if np.linalg.norm(bc - g["c0"]) > np.sqrt(max(w * h, 1.0)):
                continue
            sf, sl = s_raw[j], s_loc[j]
            if not np.isfinite(sf) and not np.isfinite(sl):
                continue
            s = sf if np.isfinite(sf) else sl
            if np.isfinite(sl):
                s = min(max(s, L.PARAMS["S_FLOOR"] * sl), L.PARAMS["S_CEIL"] * sl)
            e = L.kp_ellipse(g, s, prm)
            cov = float(L.in_ellipse(e, L.box_face_points(x, y, w, h)).mean())
            lm = bool(L.in_ellipse(e, r[4:14].reshape(5, 2)).all())
            tot += 1
            if cov < 0.90 or not lm:
                vis = max([iou(r[:4], q[:4]) for q in vdet.get(j, [])], default=0.0)
                ang = float(np.degrees(np.arctan2(g["u"][0], g["u"][1])))
                fails.append((vi, j, cov, lm, float(r[14]), float(np.linalg.norm(bc - g["c0"]) / s), float(sf / sl) if np.isfinite(sf) and np.isfinite(sl) and sl > 0 else np.nan,
                              int(P["ndet"][j] >= 2), g["kind"], vis, ang, float(min(sc[j, 0], sc[j, 1], sc[j, 2])), float(h / s)))
    print(f"== {which} · 타원 {ru}×{rv}: 맞는 검출(YuNet ≥0.6) {tot}개 가운데 못 덮음(덮임 <0.90 또는 5점 밖) {len(fails)}개 ({100.0 * len(fails) / max(tot, 1):.2f}%)")
    if not fails:
        return 0
    F = fails
    vids = {}
    for x in F:
        vids[x[0]] = vids.get(x[0], 0) + 1
    top = sorted(vids.values(), reverse=True)
    print(f"  영상 {len(vids)}편에 걸침 · 많은 순 {top[:8]}")
    print(f"  5점 밖 {sum(1 for x in F if not x[3])} · 덮임 <0.5 {sum(1 for x in F if x[2] < 0.5)} · 0.5~0.9 {sum(1 for x in F if 0.5 <= x[2] < 0.9)}")
    print(f"  다인 프레임 {sum(x[7] for x in F)} · 점수 ≥0.8 {sum(1 for x in F if x[4] >= 0.8)} · 0.6~0.8 {sum(1 for x in F if x[4] < 0.8)}")
    print(f"  같은 자리에 Vision 상자(IoU ≥0.3) {sum(1 for x in F if x[9] >= 0.3)} · 없음 {sum(1 for x in F if x[9] < 0.3)}" + ("" if have_v else " (Vision 결과 없음 — 0 으로 셈)"))
    d = np.asarray([x[5] for x in F])
    print(f"  상자 중심–c0 거리 ÷ s: 중앙 {np.median(d):.2f} · 75% {np.quantile(d, 0.75):.2f} · 95% {np.quantile(d, 0.95):.2f} · >0.3 {int((d > 0.3).sum())}")
    hs = np.asarray([x[12] for x in F])
    print(f"  상자 높이 ÷ s: 5% {np.quantile(hs, 0.05):.2f} · 중앙 {np.median(hs):.2f} · 95% {np.quantile(hs, 0.95):.2f} · >1.0 {int((hs > 1.0).sum())} · <0.5 {int((hs < 0.5).sum())}")
    sr = np.asarray([x[6] for x in F])
    sr = sr[np.isfinite(sr)]
    if len(sr):
        print(f"  s ÷ 구르는 중앙: 5% {np.quantile(sr, 0.05):.2f} · 중앙 {np.median(sr):.2f} · 95% {np.quantile(sr, 0.95):.2f}")
    a = np.abs(np.asarray([x[10] for x in F]))
    print(f"  머리 축 기울기 |각|: ≤15° {int((a <= 15).sum())} · 15~45° {int(((a > 15) & (a <= 45)).sum())} · >45° {int((a > 45).sum())}")
    fm = np.asarray([x[11] for x in F])
    print(f"  코·눈 점수 최소: <0.5 {int((fm < 0.5).sum())} · 0.5~0.8 {int(((fm >= 0.5) & (fm < 0.8)).sum())} · ≥0.8 {int((fm >= 0.8).sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
