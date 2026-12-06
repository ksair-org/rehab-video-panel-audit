#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2(얼굴 가림) 도구들이 함께 쓰는 경로·읽기 함수 (2026-11-11, 설계서 M2).

지킬 것: 프레임·얼굴 조각을 화면(표준출력)이나 대화로 내보내지 않는다. 이 폴더의 도구는 숫자와 가린 영상 파일만 만든다.
"""
import glob
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DATA = os.path.abspath(os.path.join(NEW, "..", "데이터셋"))
M1 = os.path.join(NEW, "리비전", "3단계_준비", "얼굴점검_2026-11-11")
YUNET = os.path.expanduser("~/pose_models/face_yunet/face_detection_yunet_2023mar.onnx")
RTM_W = os.path.expanduser("~/pose_models/rtmpose_x/weights")

SETS = {
    # 이름: (자세 좌표 덤프 폴더, 얼굴 검출 숫자 폴더)
    "wlu": (os.path.join(NEW, "04_결과", "항목지도_2026-09-26", "rtmpose_x_all_frames"), os.path.join(M1, "dets_2026-11-11", "wlu")),
    "controls": (os.path.join(DATA, "_후보표본_2026-11-11", "_rtm_allframes"), os.path.join(M1, "dets_2026-11-11", "controls")),
}
HEAD5 = (0, 1, 2, 3, 4)          # 코 · 왼눈 · 오른눈 · 왼귀 · 오른귀 (halpe26)
TOP, NECK = 17, 18               # 정수리 · 목
L_SH, R_SH = 5, 6                # 어깨


def ids_of(which):
    if which == "wlu":
        p = os.path.join(NEW, "04_결과", "항목지도_2026-09-26", "rtmpose_x_all", "_ids_212.txt")
        return [l.strip() for l in open(p, encoding="utf-8") if l.strip()]
    return sorted(os.path.splitext(os.path.basename(v))[0] for v in
                  glob.glob(os.path.join(DATA, "_후보표본_2026-11-11", "MobiPhysio", "**", "*.mp4"), recursive=True))


def video_of(which, vid):
    if which == "wlu":
        return os.path.join(DATA, "판정용_맹검", vid + ".mp4")
    hits = glob.glob(os.path.join(DATA, "_후보표본_2026-11-11", "MobiPhysio", "**", vid + ".mp4"), recursive=True)
    if len(hits) != 1:
        raise SystemExit(f"대조 영상을 하나로 못 정함: {len(hits)}")
    return hits[0]


def load_pose(which, vid):
    """자세 좌표 덤프(가장 큰 사람 하나) → n · ndet · bbox · kp(26,2) · sc(26). 사람이 없는 프레임은 nan/0."""
    d = json.load(open(os.path.join(SETS[which][0], vid + ".json"), encoding="utf-8"))
    fr = d["frames"]
    n = len(fr)
    ndet = np.zeros(n, dtype=np.int32)
    sc = np.zeros((n, 26), dtype=np.float32)
    kp = np.full((n, 26, 2), np.nan, dtype=np.float32)
    bbox = np.full((n, 4), np.nan, dtype=np.float32)
    for j, f in enumerate(fr):
        ndet[j] = int(f.get("n_det", 0))
        if "kp" in f:
            k = np.asarray(f["kp"], dtype=np.float32)
            s = np.asarray(f["score"], dtype=np.float32)
            m = min(26, len(s))
            kp[j, :m] = k[:m]
            sc[j, :m] = s[:m]
            bbox[j] = np.asarray(f["bbox"], dtype=np.float32)
    return {"n": n, "ndet": ndet, "sc": sc, "kp": kp, "bbox": bbox,
            "w": int(d.get("width", 0)), "h": int(d.get("height", 0)), "fps": float(d.get("fps", 0.0))}


def load_dets(which, vid):
    z = np.load(os.path.join(SETS[which][1], vid + ".npz"))
    return {"n": int(z["n_frames"]), "frame": z["frame"], "det": z["det"], "top": z["top"]}
