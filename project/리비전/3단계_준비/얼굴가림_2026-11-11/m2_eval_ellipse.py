#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 머리 점만으로 만든 타원이 얼굴을 얼마나 덮는지 후보 치수별로 잰다 (2026-11-11 밤 · 둘째 판). 건수·비율만 낸다.

참값 구실(둘): T1 = YuNet ≥0.6 상자가 추적한 사람의 머리와 맞고 크기가 그럴듯한 것(상자 높이 ÷ s 가 0.4~1.4 · 중심 거리 ≤ 0.6 s)
              T2 = T1 가운데 같은 자리에 Vision 상자도 있는 것(IoU ≥ 0.3) — 두 검출기가 함께 본 얼굴.
              그 상자에 내접하는 타원을 «얼굴 영역»으로 본다.
재는 것: ① 5점(눈·코·입꼬리 — YuNet)이 모두 타원 안 ② 얼굴 영역 덮임 ≥0.90 · ≥0.99 인 비율 · 1% 분위
        ③ Vision 상자의 얼굴 영역 덮임 ④ 귀 점(점수 ≥0.5)이 밖에 남는 비율 ⑤ 타원 넓이 ÷ 얼굴 영역 넓이
먼저 회귀: 상자 중심 − c0 를 (귀 가운데 − c0)의 가로·세로 성분으로 설명 → YAW_GAIN · PITCH_GAIN · A_SHIFT 의 근거.
실행: ~/pose_models/rtm/bin/python -I m2_eval_ellipse.py wlu|controls
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
from m2_common import NECK, TOP, ids_of, load_dets, load_pose          # noqa: E402

CANDS = [  # 이름, 덮어쓸 값 — 첫 판 후보(D·E·Dg·Bg·Bh·Eg·Eh·Fh)의 결과는 logs/eval_ellipse_v2.txt 에 있다
    ("Eh  0.52×0.42 귀쪽 0.5/0.5 귀바닥1.45", dict(RU=0.52, RV=0.42, YAW_GAIN=0.5, PITCH_GAIN=0.5, S_EAR=1.45)),
    ("Eh2 0.52×0.42 귀쪽 0.45/0.3 귀바닥1.45", dict(RU=0.52, RV=0.42, YAW_GAIN=0.45, PITCH_GAIN=0.3, S_EAR=1.45)),
    ("Eh3 0.52×0.42 귀쪽 0.45/0 귀바닥1.45", dict(RU=0.52, RV=0.42, YAW_GAIN=0.45, PITCH_GAIN=0.0, S_EAR=1.45)),
    ("Eh4 0.52×0.42 귀쪽 0.45/0.3 귀바닥1.55", dict(RU=0.52, RV=0.42, YAW_GAIN=0.45, PITCH_GAIN=0.3, S_EAR=1.55)),
    ("Gh  0.54×0.44 귀쪽 0.45/0.3 귀바닥1.5", dict(RU=0.54, RV=0.44, YAW_GAIN=0.45, PITCH_GAIN=0.3, S_EAR=1.5)),
]


def iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    i = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return i / max(a[2] * a[3] + b[2] * b[3] - i, 1e-9)


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which not in ("wlu", "controls"):
        print("사용: m2_eval_ellipse.py wlu|controls")
        return 1
    S = {c[0]: {t: {"n": 0, "lm": 0, "cov": [], "vcov": [], "ear_out": 0, "ear_n": 0, "area": []} for t in ("T1", "T2")} for c in CANDS}
    reg = {"xv": [], "yv": [], "xu": [], "yu": [], "sratio": []}
    n_match = n_plaus = n_t2 = 0
    for vid in ids_of(which):
        P = load_pose(which, vid)
        Y = load_dets(which, vid)
        V = L.load_vision(which, vid)
        if not (Y["n"] == P["n"] == V["n"]):
            continue
        kp, sc = P["kp"], P["sc"]
        s_raw = np.linalg.norm(kp[:, TOP] - kp[:, NECK], axis=1)
        okax = (sc[:, TOP] >= L.TAU) & (sc[:, NECK] >= L.TAU)
        s_raw = np.where(okax, s_raw, np.nan)
        s_loc = L.rolling_median(s_raw, L.PARAMS["S_WIN"])
        vdet = {}
        for f, r in zip(V["frame"], V["det"]):
            vdet.setdefault(int(f), []).append(r)
        for f, r in zip(Y["frame"], Y["det"]):
            if r[14] < 0.6:
                continue
            j = int(f)
            g = L.head_geom(kp[j], sc[j])
            if not g["ok"] or g["kind"] != "얼굴점":
                continue
            sf, sl = s_raw[j], s_loc[j]
            if not np.isfinite(sf) and not np.isfinite(sl):
                continue
            s = sf if np.isfinite(sf) else sl
            if np.isfinite(sl):
                s = min(max(s, L.PARAMS["S_FLOOR"] * sl), L.PARAMS["S_CEIL"] * sl)
            x, y, w, h = r[:4]
            bc = np.array([x + w / 2, y + h / 2])
            if np.linalg.norm(bc - g["c0"]) > np.sqrt(max(w * h, 1.0)):
                continue
            n_match += 1
            if not (0.4 <= h / s <= 1.4 and np.linalg.norm(bc - g["c0"]) <= 0.6 * s):
                continue
            n_plaus += 1
            vbest = None
            for q in vdet.get(j, []):
                if iou(r[:4], q[:4]) >= 0.3:
                    vbest = q
            t2 = vbest is not None
            n_t2 += t2
            u = g["u"]
            v = np.array([-u[1], u[0]])
            if t2 and len(g["ears"]) == 2:
                em = np.mean(g["ears"], axis=0)
                reg["xv"].append(float((em - g["c0"]) @ v / s))
                reg["yv"].append(float((bc - g["c0"]) @ v / s))
                reg["xu"].append(float((em - g["c0"]) @ u / s))
                reg["yu"].append(float((bc - g["c0"]) @ u / s))
                reg["sratio"].append(float(s / max(np.linalg.norm(g["ears"][0] - g["ears"][1]), 1.0)))
            ears = [kp[j, i] for i in (3, 4) if sc[j, i] >= 0.5]
            pts = L.box_face_points(x, y, w, h)
            lms = r[4:14].reshape(5, 2)
            vpts = L.box_face_points(*vbest[:4]) if t2 else None
            for name, over in CANDS:
                prm = dict(L.PARAMS, **over)
                e = L.kp_ellipse(g, s, prm)
                cov = float(L.in_ellipse(e, pts).mean())
                lm = bool(L.in_ellipse(e, lms).all())
                for t in (("T1", "T2") if t2 else ("T1",)):
                    A = S[name][t]
                    A["n"] += 1
                    A["lm"] += lm
                    A["cov"].append(cov)
                    A["area"].append(float(e[2] * e[3] / max(w * h / 4, 1.0)))
                    if ears:
                        A["ear_out"] += int((~L.in_ellipse(e, np.asarray(ears))).sum())
                        A["ear_n"] += len(ears)
                    if t == "T2":
                        A["vcov"].append(float(L.in_ellipse(e, vpts).mean()))
    print(f"== {which}: 머리와 맞는 YuNet≥0.6 {n_match} · 그럴듯한 것(T1) {n_plaus} · 두 검출기가 함께 본 것(T2) {n_t2}")
    if len(reg["xv"]) > 20:
        xv, yv, xu, yu = (np.asarray(reg[k]) for k in ("xv", "yv", "xu", "yu"))
        gv = float((xv * yv).sum() / max((xv * xv).sum(), 1e-9))
        A = np.stack([xu, np.ones_like(xu)], axis=1)
        gu, a0 = np.linalg.lstsq(A, yu, rcond=None)[0]
        print(f"  회귀(T2 · 귀 둘 다 있는 {len(xv)}개): 가로 상자중심 ≈ {gv:.2f}×(귀 가운데) · 상관 {np.corrcoef(xv, yv)[0, 1]:.2f} · |잔차| 95% {np.quantile(np.abs(yv - gv * xv), 0.95):.3f}(고치기 전 {np.quantile(np.abs(yv), 0.95):.3f})")
        print(f"                세로 상자중심 ≈ {a0:.3f} + {gu:.2f}×(귀 가운데) · 상관 {np.corrcoef(xu, yu)[0, 1]:.2f} · |잔차| 95% {np.quantile(np.abs(yu - a0 - gu * xu), 0.95):.3f}(상수만 {np.quantile(np.abs(yu - np.median(yu)), 0.95):.3f})")
        sr = np.asarray(reg["sratio"])
        print(f"                s ÷ 귀 사이: 5% {np.quantile(sr, 0.05):.2f} · 25% {np.quantile(sr, 0.25):.2f} · 중앙 {np.median(sr):.2f} · 95% {np.quantile(sr, 0.95):.2f}")
    for name, _ in CANDS:
        for t in ("T1", "T2"):
            A = S[name][t]
            if not A["n"]:
                continue
            c = np.asarray(A["cov"])
            line = (f"  [{name} · {t} {A['n']}] 5점 모두 안 {100.0 * A['lm'] / A['n']:.2f}%({A['n'] - A['lm']}개 밖) · 덮임 1%분위 {np.quantile(c, 0.01):.3f} · ≥0.90 {100.0 * (c >= 0.90).mean():.2f}% · ≥0.99 {100.0 * (c >= 0.99).mean():.2f}%"
                    f" · 귀 밖 {100.0 * A['ear_out'] / max(A['ear_n'], 1):.1f}% · 넓이비 {np.median(A['area']):.2f}")
            if t == "T2":
                vc = np.asarray(A["vcov"])
                line += f" · Vision 상자 덮임 ≥0.90 {100.0 * (vc >= 0.90).mean():.2f}% · 1%분위 {np.quantile(vc, 0.01):.3f}"
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
