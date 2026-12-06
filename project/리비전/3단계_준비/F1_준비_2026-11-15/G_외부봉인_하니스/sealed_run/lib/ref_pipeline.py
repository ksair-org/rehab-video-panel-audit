# -*- coding: utf-8 -*-
"""참조 파이프라인 — RTMPose-x Halpe26 384×288 + YOLOX-m humanart (rtmlib 0.0.16 · onnxruntime 1.30.0 CPU).

바탕: 1차 동결 실행기 `02_하니스/판정v2/최신모델/rtmpose_x/run_rtm.py`(sha256 앞 16자는 config 의 ref.frozen_runner_sha256)
와 `~/pose_models/rtmpose_x/run_rtm.py`(가중치 경로 한 줄만 다른 판). 1차 규칙 그대로인 것:
  * 디코딩: 모든 프레임을 cv2 로 차례로 읽는다(seek 없음). 프레임 시각 = 읽은 뒤 CAP_PROP_POS_MSEC.
  * 색: 검출기는 BGR, 자세 모델은 RGB(--rgb 1 기본값 · rtmlib 의 BGR 결함을 피한 1차 규칙).
  * 사람: YOLOX 상자 점수 > 0.3 가운데 **넓이가 가장 큰 상자** 하나에서만 자세를 돈다(상자가 없으면 그 프레임은 자세 없음).
  * 15 fps 격자: t = 0; while t < dur − 1e-3: t += 1/15 (부동소수 누적) · dur = ffprobe format duration ·
    격자마다 시각이 가장 가까운 디코딩 프레임(np.argmin — 같으면 앞 프레임).
  * 12 관절 = Halpe26 5–16(COCO-17 순서 · 피험자 기준 좌우 — MediaPipe 와 같음). kp 신뢰도 = SimCC 최댓값(임계 없음).
바뀐 것(결과 값을 바꾸지 않는 것만 — 시험 tests/test_ref_gridonly.py 가 같음을 보인다):
  * 두 번 디코딩한다: 첫 번째는 시각 · FH1(프레임 해시)만, 두 번째에 격자가 고른 프레임에서만 검출 · 자세를 돈다(--all-frames 1 이면 1차처럼 모든 프레임).
    상자 · 자세는 프레임마다 독립(시간 상태 없음)이라 격자 출력은 같다. 1차의 «모든 프레임 Halpe26» 파일은 2D→3D 후보용이었고 이 설계는 쓰지 않는다.
  * YOLOX 상자의 점수도 남긴다(rtmlib 의 후처리와 같은 계산을 한 번 더 — 상자는 det(img) 와 같다고 영상마다 첫 처리 프레임에서 단언).
  * 가중치 두 파일의 sha256 을 돌기 전에 단언한다.
쓰는 법(환경: ~/pose_models/rtmpose_x/.venv/bin/python):
  python ref_pipeline.py --manifest items.json --out <폴더> [--all-frames 0|1] [--shard k/m] [--weights <폴더>]
  items.json = [{"key": …, "path": …}]   (출력은 <폴더>/<key>.json · 이미 있으면 건너뛴다)
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

import cv2
import numpy as np
from rtmlib import YOLOX, RTMPose

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fh1  # noqa: E402

WD_DEFAULT = os.path.expanduser("~/pose_models/rtmpose_x/weights")
W_SHA = {"rtmpose-x_halpe26_384x288.onnx": "21bdaefd1a9b7934",   # 앞 16자 — 02_하니스/판정v2/최신모델/weights_sha256.txt
         "yolox_m_humanart.onnx": "3dea6513388889f0"}
NAMES = ["l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist",
         "l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle"]
IDX = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
FFPROBE = "/opt/homebrew/bin/ffprobe"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ffdur(path):
    o = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True).stdout.strip()
    return float(o)


def grid_times(dur):
    """1차와 같은 격자(부동소수 누적). 반환: 반올림하지 않은 t 목록."""
    out = []
    t = 0.0
    step = 1 / 15
    while t < dur - 1e-3:
        out.append(t)
        t += step
    return out


def yolox_with_scores(det, bgr):
    """rtmlib YOLOX.__call__ 와 같은 계산(NMS 포함 ONNX 갈래) + 점수. 반환: (boxes (N,4), scores (N,))."""
    image, ratio = det.preprocess(bgr)
    outputs = det.inference(image)[0]
    if outputs.shape[-1] != 5:
        raise SystemExit(f"YOLOX ONNX 출력 꼴이 1차와 다르다: {outputs.shape} — 멈춘다")
    boxes = outputs[0, :, :4] / ratio
    scores = outputs[0, :, 4]
    keep = scores > 0.3
    return boxes[keep], scores[keep]


def load_models(wd):
    for fn, want in W_SHA.items():
        got = sha256(os.path.join(wd, fn))[:16]
        if got != want:
            raise SystemExit(f"⛔ 가중치 지문이 다르다: {fn} {got} ≠ {want}")
    det = YOLOX(os.path.join(wd, "yolox_m_humanart.onnx"), model_input_size=(640, 640), backend="onnxruntime", device="cpu")
    pose = RTMPose(os.path.join(wd, "rtmpose-x_halpe26_384x288.onnx"), model_input_size=(288, 384), backend="onnxruntime", device="cpu")
    return det, pose


def decode_pass1(path):
    """모든 프레임을 차례로 읽어 시각 · FH1 · 크기를 낸다(추론 없음)."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    ts, hv, n = [], [], 0
    W = H = None
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        ts.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
        hv.append(fh1.to_hex(fh1.fh1_vec_bgr(bgr)))
        H, W = bgr.shape[:2]
        n += 1
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return {"ts": ts, "fh1": hv, "n": n, "W": W, "H": H, "fps": fps}


def run_one(det, pose, path, all_frames=False, rgb=True):
    p1 = decode_pass1(path)
    if p1 is None or p1["n"] == 0:
        return {"opened": False, "err": "cv2 가 열지 못함 또는 프레임 0"}
    dur = ffdur(path)
    tsa = np.array(p1["ts"])
    grid = []
    for t in grid_times(dur):
        j = int(np.argmin(np.abs(tsa - t)))
        grid.append({"t": t, "src_i": j})
    need = set(range(p1["n"])) if all_frames else {g["src_i"] for g in grid}
    cap = cv2.VideoCapture(path)
    frames = {}
    i = 0
    t0 = time.time()
    checked = False
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        if i in need:
            boxes, scores = yolox_with_scores(det, bgr)
            if not checked:                       # 상자가 rtmlib det(img) 와 같은지 영상마다 한 번 단언
                ref_boxes = det(bgr)
                ref_boxes = np.asarray(ref_boxes).reshape(-1, 4) if len(ref_boxes) else np.zeros((0, 4))
                if ref_boxes.shape != boxes.shape or (len(boxes) and not np.array_equal(ref_boxes, boxes)):
                    raise SystemExit("⛔ 점수를 남기는 YOLOX 후처리가 rtmlib 과 다른 상자를 냈다 — 멈춘다")
                checked = True
            rec = {"n_det": int(len(boxes)), "boxes": [[round(float(v), 1) for v in b] + [round(float(s), 4)]
                                                       for b, s in zip(boxes, scores)]}
            if len(boxes):
                ar_ = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
                b = boxes[int(np.argmax(ar_))]
                img = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB) if rgb else bgr
                kp, sc = pose(img, bboxes=[b.tolist()])
                rec["bbox"] = [round(float(v), 1) for v in b]
                rec["bbox_raw"] = [float(v) for v in b]          # 반올림 전(자세에 실제로 넣은 값) — F-h2 항등 점검 · 상자 교차에 쓴다
                rec["kp"] = [[round(float(x), 2), round(float(y), 2)] for x, y in kp[0]]
                rec["score"] = [round(float(s), 4) for s in sc[0]]
            frames[i] = rec
        i += 1
    cap.release()
    dt = time.time() - t0
    if i != p1["n"]:
        raise SystemExit(f"⛔ 두 번 디코딩한 프레임 수가 다르다: {p1['n']} ≠ {i}")
    std = []
    for g in grid:
        f = frames.get(g["src_i"])
        if f and "kp" in f:
            std.append({"t": round(g["t"], 3), "t_raw": g["t"], "src_i": g["src_i"],
                        "kp2d": {nm: [f["kp"][ix][0], f["kp"][ix][1], f["score"][ix]] for nm, ix in zip(NAMES, IDX)}})
    hash_unique = len(set(p1["fh1"]))
    return {"opened": True, "width": p1["W"], "height": p1["H"], "fps_cv2": p1["fps"], "dur_ffprobe": dur,
            "n_frames_decoded": p1["n"], "frame_ts": [round(x, 6) for x in p1["ts"]], "frame_fh1": p1["fh1"],
            "fh1_unique": hash_unique, "grid": [{"t": g["t"], "src_i": g["src_i"]} for g in grid],
            "proc": {str(k): v for k, v in sorted(frames.items())}, "frames": std,
            "n_samples": len(grid), "n_samples_with_pose": len(std),
            "n_inferred": len(frames), "sec_infer": round(dt, 2), "sec_per_inferred": round(dt / max(1, len(frames)), 4),
            "meta": {"model": "rtmpose-x_simcc-body7_pt-body7-halpe26_700e-384x288 + yolox_m_8xb8-300e_humanart",
                     "runtime": "rtmlib 0.0.16 classes, onnxruntime 1.30.0 CPUExecutionProvider",
                     "pose_input": "RGB" if rgb else "BGR", "person": "largest bbox (YOLOX score>0.3)",
                     "sampling": "15 fps grid like index.html, nearest decoded frame",
                     "inference_frames": "all" if all_frames else "grid-selected only"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--all-frames", type=int, default=0)
    ap.add_argument("--rgb", type=int, default=1)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--weights", default=WD_DEFAULT)
    a = ap.parse_args()
    items = json.load(open(a.manifest))
    k, m = map(int, a.shard.split("/"))
    items = [x for j, x in enumerate(items) if j % m == k]
    os.makedirs(a.out, exist_ok=True)
    det, pose = load_models(a.weights)
    tot = 0
    t_all = time.time()
    for n, it in enumerate(items, 1):
        dst = os.path.join(a.out, it["key"] + ".json")
        if os.path.exists(dst):
            continue
        t1 = time.time()
        r = run_one(det, pose, it["path"], all_frames=bool(a.all_frames), rgb=bool(a.rgb))
        r["key"] = it["key"]
        tmp = dst + ".part"
        with open(tmp, "w") as fh:
            json.dump(r, fh)
        os.replace(tmp, dst)
        tot += r.get("n_inferred", 0)
        print(f"ref {n}/{len(items)} {it['key']} opened={r['opened']} frames={r.get('n_frames_decoded')} "
              f"inferred={r.get('n_inferred')} {time.time() - t1:.1f}s", flush=True)
    print(f"ref done {len(items)} videos · inferred {tot} frames · {time.time() - t_all:.1f}s", flush=True)


if __name__ == "__main__":
    main()
