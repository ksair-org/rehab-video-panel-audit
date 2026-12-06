#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 머리 점(자세)과 얼굴 상자(검출)의 치수 관계를 재서 가림 타원의 크기를 정한다 (2026-11-11 밤). 건수·분위수만 낸다.

방법: 얼굴 검출 점수가 높은(YuNet ≥0.8) 프레임 가운데 그 상자가 추적한 사람의 머리와 맞는 것만 골라,
      머리 점으로 만든 기준틀(원점 = 코·눈 평균 c0 · 세로축 u = 정수리→목 · 가로축 v · 단위 = 머리 크기 s)에서
      상자의 네 변 가운데점(이마·턱·양 볼 쪽)과 5점(눈·코·입꼬리)이 어디에 놓이는지 본다.
      → 타원이 덮어야 할 범위(위·아래·옆)의 분위수. 크기 단위 후보(s · 귀 사이 · 눈 사이 · 어깨 너비)의 흩어짐도 같이 본다.
실행: ~/pose_models/rtm/bin/python -I m2_calibrate.py wlu|controls [점수문턱=0.8]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                              # noqa: E402

from m2_common import HEAD5, L_SH, NECK, R_SH, TOP, ids_of, load_dets, load_pose  # noqa: E402

TAU = 0.3
Q = (0.005, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99, 0.995, 1.0)


def qline(name, x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return f"  {name}: 표본 0"
    q = np.quantile(x, Q)
    return f"  {name} (n={len(x)}): " + " · ".join(f"{int(a * 1000) / 10:g}%={b:.3f}" for a, b in zip(Q, q))


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    thr = float(sys.argv[2]) if len(sys.argv) > 2 else 0.8
    if which not in ("wlu", "controls"):
        print("사용: m2_calibrate.py wlu|controls [점수문턱]")
        return 1
    R = {k: [] for k in ("top", "bot", "lat", "lm_top", "lm_bot", "lm_lat", "bh_s", "bw_s", "bh_ear", "bh_eye", "bh_sh",
                         "s_rel", "ang", "c_u", "c_v", "bh_smed", "nose_u", "cover")}
    used = vids = 0
    no_axis = 0
    for vid in ids_of(which):
        P = load_pose(which, vid)
        Y = load_dets(which, vid)
        if Y["n"] != P["n"]:
            continue
        kp, sc = P["kp"], P["sc"]
        s_all = np.linalg.norm(kp[:, TOP] - kp[:, NECK], axis=1)
        okax = (sc[:, TOP] >= TAU) & (sc[:, NECK] >= TAU)
        s_med = float(np.nanmedian(s_all[okax])) if okax.any() else float("nan")
        any_used = False
        for f, r in zip(Y["frame"], Y["det"]):
            if r[14] < thr:
                continue
            j = int(f)
            face = [kp[j, i] for i in (0, 1, 2) if sc[j, i] >= TAU]
            if len(face) < 2:
                continue
            c0 = np.mean(face, axis=0)
            x, y, w, h = r[:4]
            bc = np.array([x + w / 2, y + h / 2])
            if np.linalg.norm(bc - c0) > np.sqrt(max(w * h, 1.0)):
                continue                                   # 추적한 사람의 머리가 아니다
            if not okax[j]:
                no_axis += 1
                continue
            s = float(s_all[j])
            if s < 5:
                continue
            u = (kp[j, NECK] - kp[j, TOP]) / s
            v = np.array([-u[1], u[0]])
            edges = np.array([[x + w / 2, y], [x + w / 2, y + h], [x, y + h / 2], [x + w, y + h / 2]])
            lms = r[4:14].reshape(5, 2)
            du_e = (edges - c0) @ u / s
            dv_e = (edges - c0) @ v / s
            du_l = (lms - c0) @ u / s
            dv_l = (lms - c0) @ v / s
            R["top"].append(-du_e.min())
            R["bot"].append(du_e.max())
            R["lat"].append(np.abs(dv_e).max())
            R["lm_top"].append(-du_l.min())
            R["lm_bot"].append(du_l.max())
            R["lm_lat"].append(np.abs(dv_l).max())
            R["bh_s"].append(h / s)
            R["bw_s"].append(w / s)
            R["c_u"].append(float((bc - c0) @ u / s))
            R["c_v"].append(float((bc - c0) @ v / s))
            R["ang"].append(float(np.degrees(np.arctan2(u[0], u[1]))))      # 0 = 머리가 똑바로 섬
            R["nose_u"].append(float((kp[j, 0] - c0) @ u / s) if sc[j, 0] >= TAU else np.nan)
            if np.isfinite(s_med) and s_med > 0:
                R["s_rel"].append(s / s_med)
                R["bh_smed"].append(h / s_med)
            if sc[j, 3] >= TAU and sc[j, 4] >= TAU:
                R["bh_ear"].append(h / max(float(np.linalg.norm(kp[j, 3] - kp[j, 4])), 1.0))
            if sc[j, 1] >= TAU and sc[j, 2] >= TAU:
                R["bh_eye"].append(h / max(float(np.linalg.norm(kp[j, 1] - kp[j, 2])), 1.0))
            if sc[j, L_SH] >= TAU and sc[j, R_SH] >= TAU:
                R["bh_sh"].append(h / max(float(np.linalg.norm(kp[j, L_SH] - kp[j, R_SH])), 1.0))
            used += 1
            any_used = True
        vids += any_used
    print(f"== {which}: YuNet ≥{thr} 이고 추적한 사람의 머리와 맞는 검출 {used}개(영상 {vids}) · 축(정수리·목)이 없어 뺀 것 {no_axis}")
    print("  [타원이 덮어야 할 범위 — 원점 c0(코·눈 평균) · 단위 s(정수리–목)]")
    print(qline("상자 윗변까지(위쪽, −u)", R["top"]))
    print(qline("상자 아랫변까지(아래쪽, +u)", R["bot"]))
    print(qline("상자 옆변까지(가로, |v|)", R["lat"]))
    print(qline("5점 가운데 가장 위", R["lm_top"]))
    print(qline("5점 가운데 가장 아래(입꼬리)", R["lm_bot"]))
    print(qline("5점 가운데 가장 옆", R["lm_lat"]))
    print(qline("상자 중심의 u 위치", R["c_u"]))
    print(qline("상자 중심의 v 위치", R["c_v"]))
    print(qline("코 점의 u 위치", R["nose_u"]))
    print("  [크기 단위 후보 — 상자 높이 ÷ 단위. 흩어짐이 작을수록 좋은 단위]")
    for k, name in (("bh_s", "÷ s(그 프레임의 정수리–목)"), ("bh_smed", "÷ 영상 중앙 s"), ("bh_ear", "÷ 귀 사이"), ("bh_eye", "÷ 눈 사이"), ("bh_sh", "÷ 어깨 너비")):
        x = np.asarray(R[k], dtype=float)
        x = x[np.isfinite(x)]
        if len(x):
            q5, q50, q95 = np.quantile(x, [0.05, 0.5, 0.95])
            print(f"  상자 높이 {name}: n={len(x)} · 5% {q5:.3f} · 중앙 {q50:.3f} · 95% {q95:.3f} · 95%÷5% = {q95 / q5:.2f}")
    print(qline("상자 너비 ÷ s", R["bw_s"]))
    print(qline("그 프레임의 s ÷ 영상 중앙 s", R["s_rel"]))
    a = np.abs(np.asarray(R["ang"]))
    print(f"  머리 축 기울기(0° = 똑바로): |각| ≤15° {int((a <= 15).sum())} · 15~45° {int(((a > 15) & (a <= 45)).sum())} · 45~135° {int(((a > 45) & (a <= 135)).sum())} · >135° {int((a > 135).sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
