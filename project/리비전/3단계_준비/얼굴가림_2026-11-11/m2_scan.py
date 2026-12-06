#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 한 번 훑기: 영상을 처음부터 풀면서 두 검출기(YuNet · Apple Vision)로
   (가) 전체 화면을 그대로 보고  (나) 정해진 자리를 «바로 세워 키운» 조각으로 본다 (2026-11-11 밤). 숫자만 낸다.

왜 «바로 세워»: 대조 14편에서 그대로 자른 조각의 확인율이 머리가 바로 선 9편 96.3% ↔ 60~67° 누운 5편 4.8% 였다
    (logs/verify_diag_controls_v1.txt). 두 검출기 모두 누운 얼굴을 거의 못 본다 → 머리 축(정수리→목)이 조각의 아래가 되게 돌린다.
왜 «키워»: 두 검출기 모두 작은 얼굴(머리 40~80화소)을 거의 못 잡는다(전체 화면 2~5%).
조각·프레임은 메모리에서만 다루고 파일·화면으로 내보내지 않는다(Vision 쪽에는 파이프로 보낸다).

검출 하나는 «날 타원»(중심 x, y · 세로 반 · 가로 반 · 축 ux, uy — 프레임 좌표)으로 돌려준다. 가릴 때는 m2_lib.pad_ell 로 키운다.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2                                   # noqa: E402
import numpy as np                           # noqa: E402

import m2_lib as L                           # noqa: E402
from m2_common import YUNET                  # noqa: E402
from m2_render import draw as draw_ellipse   # noqa: E402 — 렌더와 같은 그리기 한 벌

PRM = L.PARAMS
BIN = os.path.join(HERE, "vision_faces")


def crop_rot(fr, cx, cy, half, ux, uy, z):
    """(cx,cy) 중심 · 한 변 2*half 인 정사각형을, (ux,uy) 방향이 조각의 아래가 되게 돌려 z×z 로. 화면 밖은 가장자리 화소.
    반환: 조각, 프레임→조각 변환(2×3)."""
    half = max(float(half), 4.0)
    k = z / (2.0 * half)
    nrm = math.hypot(ux, uy)
    if nrm < 1e-6:
        ux, uy = 0.0, 1.0
    ang = math.degrees(math.atan2(-ux, uy))
    M = cv2.getRotationMatrix2D((float(cx), float(cy)), ang, k)
    M[0, 2] += z / 2.0 - float(cx)
    M[1, 2] += z / 2.0 - float(cy)
    return cv2.warpAffine(fr, M, (z, z), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), M


def _back(Mi, x, y):
    return (float(Mi[0, 0] * x + Mi[0, 1] * y + Mi[0, 2]), float(Mi[1, 0] * x + Mi[1, 1] * y + Mi[1, 2]))


class _Vision:
    """vision_faces(스위프트)에 RGB 프레임을 흘려보내고 끝에 결과를 모은다."""

    def __init__(self, w, h):
        tmp = tempfile.NamedTemporaryFile(prefix="m2scan_", suffix=".jsonl", delete=False, dir=os.path.join(HERE, "logs"))
        tmp.close()
        self.path = tmp.name
        self.p = subprocess.Popen([BIN, str(w), str(h), self.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.n = 0

    def put(self, bgr):
        try:
            self.p.stdin.write(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).tobytes())
        except BrokenPipeError:
            raise RuntimeError("Vision 파이프가 끊겼다")
        self.n += 1

    def kill(self):
        try:
            self.p.kill()
        except Exception:
            pass
        if os.path.exists(self.path):
            os.remove(self.path)

    def close(self):
        """→ 넣은 순서대로 [[(x, y, w, h, 신뢰도), …], …]"""
        try:
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        self.p.stdout.read()
        self.p.stderr.read()
        rc = self.p.wait()
        out, errs = [], 0
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    d = json.loads(line)
                    errs += int(d.get("e", 0))
                    out.append([tuple(float(v) for v in r[:5]) for r in d["f"]])
        finally:
            if os.path.exists(self.path):
                os.remove(self.path)
        if rc != 0 or errs or len(out) != self.n:
            raise RuntimeError(f"Vision 이상: 종료 {rc} · 검출 오류 {errs} · 줄 {len(out)} ≠ 넣은 수 {self.n}")
        return out


def scan_video(video, regions=None, draw=None, full=False, z=None, central=0.7, on_frame=None):
    """
    regions: {프레임: [(key, cx, cy, half, ux, uy), …]} — 조각의 중심 · 반 변 · «아래»가 될 방향(바로 선 조각이면 0, 1)
    draw:    프레임별 타원 목록(list) 또는 {프레임: [타원]} — 검출하기 전에 검정으로 칠한다(메모리에서만). None 이면 그대로 본다.
    full:    True 면 전체 화면도 본다(YuNet 0.3 이상 · Vision).
    on_frame: 프레임마다 불리는 함수 (프레임 번호, 프레임) — 화소를 직접 재는 검사용(가린 화소가 정말 검정인가). 프레임을 고치지 않는다.
    반환 {"n": 읽은 프레임 수,
          "zoom": {key: {"y": [(점수, 날 타원, 얼굴 점 5×2)], "v": [(신뢰도, 날 타원)]}} — 조각 가운데 central 안에 중심이 놓인 검출만 · 프레임 좌표,
          "full_y": [(프레임, x, y, w, h, 점수, 얼굴 점 10개…)], "full_v": [(프레임, x, y, w, h, 신뢰도)]}
    """
    z = z or PRM["ZOOM_PX"]
    regions = regions or {}
    lo, hi = z * (1 - central) / 2, z * (1 + central) / 2
    last = max(regions) if regions else -1
    cap = cv2.VideoCapture(video)
    det_z = cv2.FaceDetectorYN.create(YUNET, "", (z, z), 0.3, 0.3, 50) if regions else None
    vz = _Vision(z, z) if regions else None
    det_f, vf, size = None, None, None
    meta, zy, full_y = [], [], []
    mask = None
    n = 0
    try:
        while full or n <= last:
            ok, fr = cap.read()
            if not ok:
                break
            if on_frame is not None:
                on_frame(n, fr)
            if draw is not None:
                es = (draw[n] if n < len(draw) else None) if isinstance(draw, list) else draw.get(n)
                if es:
                    if mask is None or mask.shape != fr.shape[:2]:
                        mask = np.zeros(fr.shape[:2], dtype=np.uint8)
                    mask[:] = 0
                    for e in es:
                        draw_ellipse(mask, e)
                    fr[mask > 0] = 0
            if full:
                h, w = fr.shape[:2]
                if det_f is None:
                    det_f = cv2.FaceDetectorYN.create(YUNET, "", (w, h), 0.3, 0.3, 50)
                    vf = _Vision(w, h)
                    size = (w, h)
                elif (w, h) != size:
                    raise RuntimeError("프레임 크기가 도중에 바뀌었다")
                _, f = det_f.detect(fr)
                if f is not None:
                    for r in f:
                        full_y.append((n,) + tuple(float(v) for v in r[:4]) + (float(r[14]),) + tuple(float(v) for v in r[4:14]))
                vf.put(fr)
            for (key, cx, cy, half, ux, uy) in regions.get(n, ()):
                c, M = crop_rot(fr, cx, cy, half, ux, uy, z)
                Mi = cv2.invertAffineTransform(M)
                k = z / (2.0 * max(float(half), 4.0))
                nrm = math.hypot(ux, uy)
                au, av = ((ux / nrm, uy / nrm) if nrm >= 1e-6 else (0.0, 1.0))
                _, f = det_z.detect(c)
                rows = []
                if f is not None:
                    for r in f:
                        mx, my = float(r[0] + r[2] / 2), float(r[1] + r[3] / 2)
                        if lo <= mx <= hi and lo <= my <= hi:
                            pc = _back(Mi, mx, my)
                            raw = (pc[0], pc[1], float(r[3]) / 2 / k, float(r[2]) / 2 / k, au, av)
                            lm = np.array([_back(Mi, float(r[4 + 2 * i]), float(r[5 + 2 * i])) for i in range(5)], dtype=np.float64)
                            rows.append((float(r[14]), raw, lm))
                zy.append(rows)
                meta.append((key, Mi, k, au, av))
                vz.put(c)
            n += 1
    except BaseException:
        for v in (vz, vf):
            if v is not None:
                v.kill()
        raise
    finally:
        cap.release()
    zoom = {}
    vres = vz.close() if vz is not None else []
    for (key, Mi, k, au, av), rows, vr in zip(meta, zy, vres):
        vv = []
        for (x, y, w, h, conf) in vr:
            mx, my = x + w / 2, y + h / 2
            if lo <= mx <= hi and lo <= my <= hi:
                pc = _back(Mi, mx, my)
                vv.append((conf, (pc[0], pc[1], h / 2 / k, w / 2 / k, au, av)))
        zoom[key] = {"y": rows, "v": vv}
    full_v = []
    if vf is not None:
        for j, dets in enumerate(vf.close()):
            for (x, y, w, h, conf) in dets:
                full_v.append((j, x, y, w, h, conf))
    return {"n": n, "zoom": zoom, "full_y": full_y, "full_v": full_v}


def looks(key, e, half, prm=PRM):
    """머리 타원 하나를 볼 조각들: 바로 세운 조각 + (기울기가 LOOK_TILT 보다 크면) 그대로 자른 조각."""
    out = [((key, 0), e[0], e[1], half, e[4], e[5])]
    if L.tilt_deg(e[4], e[5]) >= prm["LOOK_TILT"]:
        out.append(((key, 1), e[0], e[1], half, 0.0, 1.0))
    return out


QUARTER = ((0.0, 1.0), (1.0, 0.0), (0.0, -1.0), (-1.0, 0.0))


def looks4(key, cx, cy, half):
    """축을 모르는 자리(몸 위 후보)를 네 방향으로 돌려 본다."""
    return [((key, i), cx, cy, half, ux, uy) for i, (ux, uy) in enumerate(QUARTER)]


def confirmed(res, prm=PRM):
    """조각 결과 하나(또는 여럿) → «얼굴로 확인됨»: YuNet 이 ZOOM_Y 이상이거나 Vision 이 잡았다."""
    for r in (res if isinstance(res, (list, tuple)) else [res]):
        if r is None:
            continue
        if any(s >= prm["ZOOM_Y"] for (s, _, _) in r["y"]) or r["v"]:
            return True
    return False


def best(res):
    """조각 결과 여럿 → (YuNet 가장 높은 점수, Vision 가장 높은 신뢰도)."""
    y = v = 0.0
    for r in (res if isinstance(res, (list, tuple)) else [res]):
        if r is None:
            continue
        for (s, _, _) in r["y"]:
            y = max(y, s)
        for (c, _) in r["v"]:
            v = max(v, c)
    return y, v
