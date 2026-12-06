#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2(얼굴 가림) — 기하·규칙 한 벌 (2026-11-11 밤, 설계서 M2). 계획·렌더·검증 도구가 모두 여기 것을 쓴다.

지킬 것: 프레임·얼굴 조각을 화면이나 대화로 내보내지 않는다. 여기 함수는 숫자(타원·건수)만 다룬다.
기준값은 아래 PARAMS 한 곳에 둔다 — 값의 근거는 m2_calibrate.py · m2_eval_ellipse.py 의 출력(logs/)이다.
"""
import os

import numpy as np

from m2_common import HERE, NECK, TOP, load_dets, load_pose

TAU = 0.3                       # 자세 점을 «잡혔다»고 보는 점수(M1 과 같다)
NOSE, L_EYE, R_EYE, L_EAR, R_EAR = 0, 1, 2, 3, 4
L_SH, R_SH, L_HIP, R_HIP = 5, 6, 11, 12
BODY_NAMES = {5: "어깨", 6: "어깨", 7: "팔꿈치", 8: "팔꿈치", 9: "손목", 10: "손목", 11: "엉덩이", 12: "엉덩이",
              13: "무릎", 14: "무릎", 15: "발", 16: "발", 20: "발", 21: "발", 22: "발", 23: "발", 24: "발", 25: "발"}

PARAMS = {
    # 머리 점으로 만드는 타원(단위 s = 정수리–목 거리 · 원점 c0 = 코·눈 평균 · 세로축 u = 정수리→목)
    "A_SHIFT": 0.06,            # 중심을 u 쪽으로 내리는 양
    "RU": 0.52,                 # 세로 반지름 — logs/eval_ellipse_v2·v3.txt 의 «Eh»
    "RV": 0.42,                 # 가로 반지름
    "YAW_GAIN": 0.5,            # 귀 가운데 쪽으로 중심을 가로(v)로 옮기는 비(0 = 옮기지 않음)
    "PITCH_GAIN": 0.5,          # 귀 가운데 쪽으로 중심을 세로(u)로 옮기는 비
    "S_EAR": 1.45,              # 크기 바닥: s 가 귀 사이 거리의 이 배보다 작으면 그 값을 쓴다(0 = 쓰지 않음)
    "ABS_PAD": 3.0,             # 화소 여유(작은 얼굴에서 점 오차를 덮는다)
    "BETA_C0": 0.45,            # 얼굴 점이 없을 때 c0 를 정수리에서 u 쪽으로 이만큼(s 단위) 내려 잡는다
    # 크기 s 의 안정화
    "S_WIN": 15,                # 앞뒤 이만큼의 프레임으로 구르는 중앙값
    "S_FLOOR": 0.95,            # 그 프레임 s 가 구르는 중앙값의 이 비보다 작으면 중앙값 쪽을 쓴다
    "S_CEIL": 1.6,              # 이 비보다 크면 자른다(점이 튄 프레임)
    # 확대 재검출(잘라 키워 두 검출기로 다시 본다)
    "ZOOM_PX": 384,             # 잘라 낸 조각을 이 크기로 키운다
    "ZOOM_HEAD": 1.25,          # 머리: 중심에서 s 의 이 배까지(한 변 2.5 s)
    "ZOOM_BOX": 1.5,            # 검출 후보: 상자 긴 변의 이 배까지(한 변 3배)
    "ZOOM_Y": 0.6,              # 키운 조각에서 YuNet 이 점수 이상이면 «확인됨»
    "LOOK_TILT": 20.0,          # 머리 축이 이 각도(°)보다 기울면 «바로 세운 조각»에 더해 «그대로 자른 조각»도 본다(축이 틀렸을 때 대비)
    "COV_OK": 0.8,              # 가린 뒤 Vision 상자(내접 타원)가 이 비율 넘게 가림에 덮였으면 «검정 타원을 얼굴로 본 것»으로 친다
    "FILL_MIN": 2,              # 사람 상자 밖의 같은 자리 검출이 이 수 이상이면 처음~끝 프레임 사이를 모두 가린다
    # 검출 상자 → 타원
    "BOX_SCALE": 1.15,          # 상자에 내접하는 타원을 이만큼 키운다
    "Y_HI": 0.6,                # YuNet 이 점수 이상이면 어디에 있든 가린다
    "Y_LO": 0.3,                # YuNet 이 점수 이상이고 사람 머리 안이면 가린다(밖이면 후보)
    "HEAD_NEAR": 1.0,           # 검출 중심이 머리 중심에서 s 의 이 배 안이면 «머리 안»
    # 크기 관문(11-11 밤 v3 — 대조 15편 첫 바퀴에서 큰 헛검출을 그대로 가려 2편의 화면 23~25% 가 검정이 됐다, logs/_r1_controls/)
    "BIG_FRAC": 0.01,           # 타원 하나의 넓이가 화면의 이 비율을 넘으면 «크다» — 사람 상자 밖이라도 확인 없이 가리지 않는다
    "HEAD_REL_MAX": 1.0,        # 머리 근처 검출의 날 반 변(긴 쪽)이 그 머리 타원 세로 반지름의 이 배 안이면 «그 머리의 얼굴 크기» → 가린다
    "HEAD_REL_CTR": 0.4,        # 그보다 커도 중심이 머리 중심에서 이 배(세로 반지름의) 안이면 가린다(머리 타원이 작게 잡힌 진짜 얼굴)
    "HEAD_REL_CAP": 2.0,        # 그때의 크기 상한. 셋을 넘는 것(크고 치우친 것)은 가리지 않는다 — head_fit() 과 그 근거 참고
    "MATCH_LO": 0.5,            # 후보 상자와 «키운 조각의 검출»이 같은 것이라고 보는 긴 변 비율의 아래·위(중심은 상자 안이어야 한다)
    "MATCH_HI": 2.0,
    # 시간
    "DILATE": 2,                # 모든 가림을 앞뒤 이만큼의 프레임에도 둔다
    "TRACK_GAP": 300,           # 같은 사람으로 잇는 가장 긴 끊김(프레임)
    "TRACK_DIST": 1.5,          # 같은 사람으로 보는 거리(s 의 배)
    "HOLD": 15,                 # 줄기의 처음·끝 타원을 이만큼 더 둔다
    # 어깨 위 대체 규칙(머리 점이 안 잡히는데 어깨는 잡히는 프레임)
    "SH_UP": 0.75, "SH_RU": 0.85, "SH_RV": 0.65,   # 어깨 가운데에서 위로 · 반지름(단위 = 어깨 척도)
}


def load_people(which, vid):
    """모든 사람의 자세 점(사람 상자가 둘 이상인 프레임만) → {프레임: [(kp, sc, box), …]} · 없으면 빈 dict."""
    p = os.path.join(HERE, "people_all", which, vid + ".npz")
    out = {}
    if not os.path.exists(p):
        return None
    z = np.load(p)
    fr, kp, sc, box = z["frame"], z["kp"], z["sc"], z["box"]
    for m in range(len(fr)):
        out.setdefault(int(fr[m]), []).append((kp[m], sc[m], box[m]))
    return out


def load_vision(which, vid, root=None):
    p = os.path.join(root or os.path.join(HERE, "vision_dets", which), vid + ".npz")
    z = np.load(p)
    return {"n": int(z["n_frames"]), "frame": z["frame"], "det": z["det"]}


def persons_at(P, PA, j):
    """그 프레임의 모든 사람 [(kp, sc, box)] — 다인 프레임은 다시 뽑은 것, 아니면 덤프의 가장 큰 사람."""
    if PA is not None and j in PA:
        return PA[j]
    if P["ndet"][j] >= 1 and np.isfinite(P["kp"][j, 0, 0]):
        return [(P["kp"][j], P["sc"][j], P["bbox"][j])]
    return []


def head_geom(kp, sc, tau=TAU, prm=PARAMS):
    """머리 기준틀. 반환 dict: ok · c0 · u · s(없으면 nan) · kind(얼굴점/귀/축/없음) · ears."""
    face = [kp[i] for i in (NOSE, L_EYE, R_EYE) if sc[i] >= tau]
    ears = [kp[i] for i in (L_EAR, R_EAR) if sc[i] >= tau]
    axis = bool(sc[TOP] >= tau and sc[NECK] >= tau)
    s = float(np.linalg.norm(kp[NECK] - kp[TOP])) if axis else float("nan")
    if axis and s >= 5:
        u = (kp[NECK] - kp[TOP]) / s
    else:
        u = np.array([0.0, 1.0], dtype=np.float32)
        if axis:
            axis = False
            s = float("nan")
    if face:
        c0, kind = np.mean(face, axis=0), "얼굴점"
    elif len(ears) == 2:
        c0, kind = np.mean(ears, axis=0), "귀"
    elif axis:
        c0, kind = kp[TOP] + prm["BETA_C0"] * s * u, "축"
    elif len(ears) == 1:
        c0, kind = ears[0], "귀"
    else:
        return {"ok": False, "kind": "없음", "s": s, "u": u, "c0": None, "ears": ears}
    return {"ok": True, "c0": np.asarray(c0, dtype=np.float64), "u": np.asarray(u, dtype=np.float64), "s": s, "kind": kind, "ears": ears}


def kp_ellipse(g, s_eff, prm=PARAMS):
    """머리 기준틀 → 타원 (cx, cy, ru, rv, ux, uy). ru 는 u 방향 반지름."""
    u = g["u"]
    v = np.array([-u[1], u[0]])
    if prm["S_EAR"] and len(g["ears"]) == 2:
        s_eff = max(s_eff, prm["S_EAR"] * float(np.linalg.norm(g["ears"][0] - g["ears"][1])))
    c = g["c0"] + prm["A_SHIFT"] * s_eff * u
    if (prm["YAW_GAIN"] or prm["PITCH_GAIN"]) and len(g["ears"]) == 2:
        em = np.mean(g["ears"], axis=0)
        c = c + prm["YAW_GAIN"] * float((em - g["c0"]) @ v) * v + prm["PITCH_GAIN"] * float((em - g["c0"]) @ u) * u
    return (float(c[0]), float(c[1]), prm["RU"] * s_eff + prm["ABS_PAD"], prm["RV"] * s_eff + prm["ABS_PAD"], float(u[0]), float(u[1]))


def box_ellipse(x, y, w, h, prm=PARAMS):
    """검출 상자 → 상자에 내접하는 타원을 BOX_SCALE 만큼 키운 것(축은 화면 세로)."""
    k = prm["BOX_SCALE"]
    return (float(x + w / 2), float(y + h / 2), k * h / 2 + prm["ABS_PAD"], k * w / 2 + prm["ABS_PAD"], 0.0, 1.0)


def pad_ell(raw, prm=PARAMS):
    """검출 상자의 날 타원(중심 · 세로 반 · 가로 반 · 축) → 가릴 타원(BOX_SCALE 배 + 화소 여유)."""
    return (float(raw[0]), float(raw[1]), prm["BOX_SCALE"] * float(raw[2]) + prm["ABS_PAD"],
            prm["BOX_SCALE"] * float(raw[3]) + prm["ABS_PAD"], float(raw[4]), float(raw[5]))


def head_fit(raw, he, prm=PARAMS):
    """머리 근처 검출(날 타원 raw)이 «그 머리(타원 he)의 얼굴»로 볼 만한 크기·자리인가.
    근거(2026-11-11 밤 · WLU 212편 v3 계획): 머리 자리를 키운 조각의 검출 18,936개가 두 무리였다 — 날 반 변 ÷ 머리 세로 반지름이 0.3~0.8 이고
    중심이 머리 중심에 있는 무리(15,867 · 대조 15편은 15,820/16,851)와, 1.2~1.8 이고 중심이 목 쪽으로 0.7~0.9 치우친 무리(2,049 — 머리+어깨
    덩어리를 얼굴로 본 것). 뒤 무리를 그대로 가리자 어깨 점의 덮임이 3.4% → 14.6% 가 됐다(이 관문을 넣으면 4.3%). logs/_v3_관문전/ · m2_joint_report.py"""
    r = max(float(raw[2]), float(raw[3])) / max(float(he[2]), 1e-6)
    if r <= prm["HEAD_REL_MAX"]:
        return True
    d = float(np.hypot(float(raw[0]) - float(he[0]), float(raw[1]) - float(he[1]))) / max(float(he[2]), 1e-6)
    return d <= prm["HEAD_REL_CTR"] and r <= prm["HEAD_REL_CAP"]


def box_raw(x, y, w, h):
    """화면에 바로 선 상자 → 날 타원(축은 화면 세로)."""
    return (float(x + w / 2), float(y + h / 2), float(h) / 2, float(w) / 2, 0.0, 1.0)


def ell_points(e):
    """타원 안의 고른 점(덮임 비율을 재는 데 쓴다). 가로 = v 방향, 세로 = u 방향."""
    d = unit_disk()
    cx, cy, ru, rv, ux, uy = (float(v) for v in e)
    return np.stack([cx + d[:, 1] * ru * ux - d[:, 0] * rv * uy, cy + d[:, 1] * ru * uy + d[:, 0] * rv * ux], axis=1)


def cover(masks, raw):
    """날 타원의 점 가운데 가림 안에 든 비율(가림이 없으면 0)."""
    if not masks:
        return 0.0
    return float(in_any(masks, ell_points(raw)).mean())


def lm_out(masks, lm):
    """YuNet 의 얼굴 점 5개(눈·코·입꼬리) 가운데 가림 밖에 놓인 수."""
    lm = np.asarray(lm, dtype=np.float64).reshape(-1, 2)
    if not masks:
        return int(len(lm))
    return int((~in_any(masks, lm)).sum())


def tilt_deg(ux, uy):
    """머리 축(정수리→목)이 화면 아래 방향에서 벗어난 각도(0 = 바로 섬 · 90 = 누움 · 180 = 거꾸로)."""
    return abs(float(np.degrees(np.arctan2(ux, uy))))


def in_ellipse(e, pts):
    """점들이 타원 안인가(정규화 반지름 ≤ 1). pts (N,2) → bool (N,)."""
    cx, cy, ru, rv, ux, uy = e
    d = np.asarray(pts, dtype=np.float64) - np.array([cx, cy])
    du = d @ np.array([ux, uy])
    dv = d @ np.array([-uy, ux])
    return (du / ru) ** 2 + (dv / rv) ** 2 <= 1.0


def in_any(ells, pts):
    pts = np.asarray(pts, dtype=np.float64)
    m = np.zeros(len(pts), dtype=bool)
    for e in ells:
        m |= in_ellipse(e, pts)
    return m


_UNIT = None


def unit_disk(n=12):
    """단위 원 안의 고른 점(덮임 비율을 재는 데 쓴다)."""
    global _UNIT
    if _UNIT is None or _UNIT[0] != n:
        g = (np.arange(n) + 0.5) / n * 2 - 1
        xx, yy = np.meshgrid(g, g)
        m = xx ** 2 + yy ** 2 <= 1.0
        _UNIT = (n, np.stack([xx[m], yy[m]], axis=1))
    return _UNIT[1]


def box_face_points(x, y, w, h):
    """상자에 내접하는 타원(= 얼굴 영역의 어림) 안의 고른 점."""
    d = unit_disk()
    return np.stack([x + w / 2 + d[:, 0] * w / 2, y + h / 2 + d[:, 1] * h / 2], axis=1)


def rolling_median(x, win):
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    out = np.full(n, np.nan)
    for i in range(n):
        seg = x[max(0, i - win): i + win + 1]
        seg = seg[np.isfinite(seg)]
        if len(seg):
            out[i] = np.median(seg)
    return out


__all__ = ["PARAMS", "TAU", "load_people", "load_vision", "persons_at", "head_geom", "kp_ellipse", "box_ellipse",
           "pad_ell", "box_raw", "ell_points", "cover", "lm_out", "tilt_deg",
           "in_ellipse", "in_any", "box_face_points", "rolling_median", "load_pose", "load_dets", "BODY_NAMES",
           "NOSE", "L_EYE", "R_EYE", "L_EAR", "R_EAR", "L_SH", "R_SH", "L_HIP", "R_HIP"]
