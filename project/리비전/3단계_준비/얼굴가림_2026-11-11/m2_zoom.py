#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 확대 재검출: 영상의 정해진 자리를 잘라 키워 두 검출기(YuNet · Apple Vision)로 다시 본다 (2026-11-11 밤). 숫자만 낸다.

왜: 두 검출기 모두 작은 얼굴(머리 40~80화소)을 거의 못 잡는다(대조 15편 2~5%). 얼굴을 키우면 잡힌다 —
    그래서 (가) 낮은 점수 후보가 진짜 얼굴인지 (나) 가린 사본의 머리 자리에 얼굴이 남았는지를 «키워서» 본다.
조각은 메모리에서만 만들고 파일·화면으로 내보내지 않는다(Vision 쪽에는 파이프로 보낸다).
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2                                   # noqa: E402
import numpy as np                           # noqa: E402

from m2_common import YUNET                  # noqa: E402
from m2_lib import PARAMS                    # noqa: E402

BIN = os.path.join(HERE, "vision_faces")


def crop_zoom(fr, cx, cy, half, z):
    """(cx,cy) 중심 · 한 변 2*half 인 정사각형을 잘라 z×z 로. 화면 밖은 가장자리 화소로 채운다."""
    h, w = fr.shape[:2]
    half = max(float(half), 4.0)
    x0, y0, x1, y1 = int(round(cx - half)), int(round(cy - half)), int(round(cx + half)), int(round(cy + half))
    pl, pt, pr, pb = max(0, -x0), max(0, -y0), max(0, x1 - w), max(0, y1 - h)
    c = fr[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
    if c.size == 0:
        return np.zeros((z, z, 3), dtype=np.uint8)
    if pl or pt or pr or pb:
        c = cv2.copyMakeBorder(c, pt, pb, pl, pr, cv2.BORDER_REPLICATE)
    return cv2.resize(c, (z, z), interpolation=cv2.INTER_CUBIC)


def scan_regions(video, regions, z=None, central=0.7):
    """regions: {프레임: [(key, cx, cy, half), …]} → {key: (yunet 가장 높은 점수, vision 가장 높은 신뢰도)}.
    두 값 모두 «조각 가운데 central 비율 안에 중심이 놓인 검출»만 센다(가장자리에 걸린 다른 얼굴을 빼려고). 없으면 0."""
    z = z or PARAMS["ZOOM_PX"]
    det = cv2.FaceDetectorYN.create(YUNET, "", (z, z), 0.3, 0.3, 50)
    tmp = tempfile.NamedTemporaryFile(prefix="m2zoom_", suffix=".jsonl", delete=False, dir=os.path.join(HERE, "logs"))
    tmp.close()
    p = subprocess.Popen([BIN, str(z), str(z), tmp.name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    keys, ysc = [], []
    lo, hi = z * (1 - central) / 2, z * (1 + central) / 2
    cap = cv2.VideoCapture(video)
    j = 0
    last = max(regions) if regions else -1
    try:
        while j <= last:
            ok, fr = cap.read()
            if not ok:
                break
            for key, cx, cy, half in regions.get(j, ()):
                c = crop_zoom(fr, cx, cy, half, z)
                _, f = det.detect(c)
                best = 0.0
                if f is not None:
                    for r in f:
                        mx, my = r[0] + r[2] / 2, r[1] + r[3] / 2
                        if lo <= mx <= hi and lo <= my <= hi:
                            best = max(best, float(r[14]))
                keys.append(key)
                ysc.append(best)
                p.stdin.write(cv2.cvtColor(c, cv2.COLOR_BGR2RGB).tobytes())
            j += 1
        p.stdin.close()
    finally:
        cap.release()
    p.stdout.read()
    p.stderr.read()
    rc = p.wait()
    vsc = []
    with open(tmp.name, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            best = 0.0
            for r in d["f"]:
                mx, my = r[0] + r[2] / 2, r[1] + r[3] / 2
                if lo <= mx <= hi and lo <= my <= hi:
                    best = max(best, float(r[4]))
            vsc.append(best)
    os.remove(tmp.name)
    if rc != 0 or len(vsc) != len(keys):
        raise RuntimeError(f"확대 재검출 이상: 스위프트 종료 {rc} · 줄 {len(vsc)} ≠ 조각 {len(keys)}")
    return {k: (a, b) for k, a, b in zip(keys, ysc, vsc)}, j


def confirmed(y, v, prm=PARAMS):
    return (y >= prm["ZOOM_Y"]) or (v > 0)
