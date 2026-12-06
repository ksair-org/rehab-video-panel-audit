#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 준비 ① — 사람 상자가 2개 이상인 프레임에서 «모든 사람»의 자세 점을 낸다 (2026-11-11).

왜: 이미 있는 자세 좌표 덤프는 프레임마다 가장 큰 사람 하나만 담았다(run_rtm.py 의 사전고정 규칙).
    M1 마무리에서 사람 상자가 2개 이상인 프레임이 WLU 1,837장(52편)·양성 대조 2,595장(6편) 나왔다 — 곁에 있던 사람의
    머리를 가리려면 그 사람들의 머리 점이 있어야 한다.
무엇: 덤프에서 n_det ≥ 2 인 프레임만 다시 읽어, 같은 모델(YOLOX-m humanart + RTMPose-x halpe26 · run_rtm.py 와 같은
      설정 · 자세 입력은 RGB)로 모든 상자의 자세 점을 낸다. 프레임·조각은 내보내지 않고 숫자만 남긴다.
무결성: 다시 잰 상자 수가 덤프의 n_det 와 같은지, 가장 큰 상자가 덤프의 bbox 와 같은지(1화소 안)를 센다.
실행: ORT_INTRA=3 ~/pose_models/rtm/bin/python -I m2_people_all.py wlu|controls [k/m]
산출: people_all/<wlu|controls>/<id>.npz (frame · box · kp · sc · rank[0 = 가장 큰 상자]) · 표준출력은 집계만
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import onnxruntime as ort          # noqa: E402

_n = int(os.environ.get("ORT_INTRA", "0"))
_Orig = ort.InferenceSession


class _Sess(_Orig):                 # 여러 조각이 CPU 를 나눠 쓰도록 스레드 수를 정하고 공회전을 끈다(값은 바뀌지 않는다)
    def __init__(self, path_or_bytes=None, sess_options=None, providers=None, **kw):
        so = sess_options or ort.SessionOptions()
        if _n > 0:
            so.intra_op_num_threads = _n
            so.inter_op_num_threads = 1
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        super().__init__(path_or_bytes, sess_options=so, providers=providers, **kw)


ort.InferenceSession = _Sess

import cv2                          # noqa: E402
import numpy as np                  # noqa: E402
from rtmlib import RTMPose, YOLOX   # noqa: E402

import m2_common as C               # noqa: E402


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which not in C.SETS:
        print("사용: m2_people_all.py wlu|controls [k/m]")
        return 1
    k, m = (map(int, sys.argv[2].split("/")) if len(sys.argv) > 2 else (0, 1))
    ids = [x for j, x in enumerate(C.ids_of(which)) if j % m == k]
    out_dir = os.path.join(HERE, "people_all", which)
    os.makedirs(out_dir, exist_ok=True)
    det = YOLOX(C.RTM_W + "/yolox_m_humanart.onnx", model_input_size=(640, 640), backend="onnxruntime", device="cpu")
    pose = RTMPose(C.RTM_W + "/rtmpose-x_halpe26_384x288.onnx", model_input_size=(288, 384), backend="onnxruntime", device="cpu")
    t0 = time.time()
    tot = {"videos": 0, "frames": 0, "persons": 0, "count_diff": 0, "box_diff": 0, "decode_diff": 0}
    for n, vid in enumerate(ids, 1):
        dst = os.path.join(out_dir, vid + ".npz")
        if os.path.exists(dst):
            continue
        p = C.load_pose(which, vid)
        want = set(int(i) for i in np.nonzero(p["ndet"] >= 2)[0])
        fr_i, boxes_o, kps, scs, ranks = [], [], [], [], []
        cdiff = bdiff = 0
        nread = 0
        if want:
            cap = cv2.VideoCapture(C.video_of(which, vid))
            while True:
                ok, bgr = cap.read()
                if not ok:
                    break
                if nread in want:
                    b = det(bgr)
                    b = np.asarray(b, dtype=np.float32).reshape(-1, 4) if len(b) else np.zeros((0, 4), np.float32)
                    if len(b) != int(p["ndet"][nread]):
                        cdiff += 1
                    if len(b):
                        area = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
                        order = np.argsort(-area)
                        if np.isfinite(p["bbox"][nread]).all() and float(np.abs(b[order[0]] - p["bbox"][nread]).max()) > 1.0:
                            bdiff += 1
                        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                        for r, j in enumerate(order):
                            kp, sc = pose(rgb, bboxes=[b[j].tolist()])
                            fr_i.append(nread)
                            boxes_o.append(b[j])
                            kps.append(np.asarray(kp[0], dtype=np.float32)[:26])
                            scs.append(np.asarray(sc[0], dtype=np.float32)[:26])
                            ranks.append(r)
                nread += 1
            cap.release()
        ddiff = int(bool(want) and nread != p["n"])
        np.savez_compressed(
            dst, n_frames=p["n"], n_multi=len(want), count_diff=cdiff, box_diff=bdiff, decode_diff=ddiff,
            frame=np.asarray(fr_i, dtype=np.int32), box=np.asarray(boxes_o, dtype=np.float32).reshape(-1, 4),
            kp=np.asarray(kps, dtype=np.float32).reshape(-1, 26, 2), sc=np.asarray(scs, dtype=np.float32).reshape(-1, 26),
            rank=np.asarray(ranks, dtype=np.int16))
        tot["videos"] += 1
        tot["frames"] += len(want)
        tot["persons"] += len(fr_i)
        tot["count_diff"] += cdiff
        tot["box_diff"] += bdiff
        tot["decode_diff"] += ddiff
        if n % 10 == 0 or n == len(ids):
            print(f"  [{k}/{m}] 진행 {n}/{len(ids)} · 다인 프레임 {tot['frames']} · 사람 {tot['persons']} · {time.time() - t0:.0f}초", flush=True)
    print(f"[{k}/{m}] 끝: 영상 {tot['videos']} · 다인 프레임 {tot['frames']} · 사람(상자) {tot['persons']}"
          f" · 상자 수가 덤프와 다른 프레임 {tot['count_diff']} · 가장 큰 상자가 덤프와 다른 프레임 {tot['box_diff']}"
          f" · 프레임 수가 덤프와 다른 영상 {tot['decode_diff']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
