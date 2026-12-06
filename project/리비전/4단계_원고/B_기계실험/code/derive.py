# -*- coding: utf-8 -*-
"""조건별 파생 영상 만들기 — F-a · F-b · F-d · F-e · F-k (담당 B · 2026-11-16).

모든 조건이 같은 길로 쓴다: cv2 로 차례로 읽은 BGR 프레임 → (조건의 바꿈 하나) → ffmpeg rawvideo bgr24 파이프 →
  lib/convert_fa.ENC_ARGS(가림 도구 m2_render.py 5f584893b3aba71c 의 인코딩: libx264 medium crf 17 yuv420p · 소리 · 태그 없음 · bitexact).
F-a 는 lib/convert_fa.convert_one 을 그대로 부른다(G 봉인 실행과 같은 함수) — 시험이 «바꿈 없음 판 = convert_one 바이트 같음»을 본다.
바꿈:
  overlay_mask(F-b) : YuNet 얼굴 상자(점수 ≥ 0.6 = 가림 도구 Y_HI)마다 가림 도구의 상자 → 타원 규칙(m2_lib.box_ellipse · 내접 ×1.15 + 3 화소)으로\n                      불투명 검정(그리는 함수는 m2_render.draw 의 그대로 사본).
  downscale(F-d)    : 짧은 변을 값으로(INTER_AREA · 짝수 크기). 짧은 변이 이미 그 이하이면 바꾸지 않는다.
  fps(F-e)          : 1/목표 fps 칸마다 첫 프레임만 남긴다(-r 목표). 원본 fps 가 목표 이하면 바꾸지 않는다.
  blur(F-k)         : YuNet 상자를 15% 넓힌 자리에 가우스 흐림 σ = a × 상자 폭(M1 합성 흐림 대조 face_scan.apply_blur 와 같은 꼴).
YuNet 상자: WLU 는 M1 기록(dets npz — 같은 파일 · 같은 프레임 번호)을 읽고, 기록이 없는 영상(MobiPhysio 등)은 같은 설정
  (FaceDetectorYN · 2023mar · 점수 하한 0.3 · NMS 0.3 · top 50 — face_scan.Det)으로 그 자리에서 잰다.
영상 · 프레임은 화면에 내보내지 않는다. 표준출력에는 열쇠 없이 집계만 · 영상별 기록은 로그 JSON(로컬).
쓰는 법(REF 환경): python derive.py --cond F-b --items items.json --media-root <폴더> --log <json> [--yunet auto|live]
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "lib"))
import b_common as BC  # noqa: E402
import convert_fa  # noqa: E402  (G 봉인 실행의 F-a — 바이트 그대로 사본)
import probe_py  # noqa: E402

FFMPEG = convert_fa.FFMPEG
YUNET_MODEL = os.path.expanduser("~/pose_models/face_yunet/face_detection_yunet_2023mar.onnx")


def draw_m2(mask, e):
    """m2_render.py draw() 61–64행 그대로(가림 도구 · 불투명 · 올림 반지름 · LINE_8)."""
    cx, cy, ru, rv, ux, uy = (float(v) for v in e)
    ang = math.degrees(math.atan2(uy, ux))
    cv2.ellipse(mask, (int(round(cx)), int(round(cy))), (int(math.ceil(ru)), int(math.ceil(rv))), ang, 0, 360, 255, -1, cv2.LINE_8)


BOX_SCALE, ABS_PAD = 1.15, 3.0     # m2_lib.py PARAMS 43 · 28행(가림 도구의 «검출 상자 → 타원» 판 — 평가자 사본과 같은 판)


def box_to_ellipse(b, box_scale=BOX_SCALE, abs_pad=ABS_PAD):
    """YuNet 상자(x, y, w, h) → 가림 도구 m2_lib.box_ellipse(131–134행) 그대로: 상자에 내접하는 타원을 1.15 배 + 3 화소(축은 화면 세로)."""
    x, y, w, h = (float(v) for v in b[:4])
    k = box_scale
    return (float(x + w / 2), float(y + h / 2), k * h / 2 + abs_pad, k * w / 2 + abs_pad, 0.0, 1.0)


class Yunet:
    """face_scan.Det 과 같은 설정(점수 하한 0.3 · NMS 0.3 · top 50)."""

    def __init__(self):
        self.size, self.d = None, None

    def faces(self, bgr):
        h, w = bgr.shape[:2]
        if self.size != (w, h):
            self.d = cv2.FaceDetectorYN.create(YUNET_MODEL, "", (w, h), 0.30, 0.3, 50)
            self.size = (w, h)
        _, f = self.d.detect(bgr)
        return [] if f is None else [[float(v) for v in r[:15]] for r in f]


def load_dets(key):
    p = os.path.join(BC.YUNET_DETS, key + ".npz")
    if not os.path.exists(p):
        return None
    z = np.load(p)
    per = {}
    for f, d in zip(z["frame"], z["det"]):
        per.setdefault(int(f), []).append([float(v) for v in d])
    return {"n": int(z["n_frames"]), "per": per}


def fps_float(s):
    try:
        a, b = s.split("/")
        return int(a) / int(b)
    except Exception:
        return None


def encode(src, dst, transform, out_size=None, rate=None, keep=None):
    """src 를 차례로 읽어 transform(fr, i) 를 적용해 dst 로 쓴다. keep(i, t) 가 False 인 프레임은 버린다.
    반환: 기록 dict(bad 칸이 비면 성공)."""
    before = probe_py.ffprobe(src)
    cap = cv2.VideoCapture(src)
    ok, fr = cap.read()
    if not ok:
        cap.release()
        return {"bad": "열리지 않음(cv2)", "before": before}
    h, w = fr.shape[:2]
    ow, oh = out_size or (w, h)
    fps = convert_fa.fps_of(src) or f"{cap.get(cv2.CAP_PROP_FPS):.6f}"
    r_arg = rate or fps
    tmp = dst + ".part.mp4"
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{ow}x{oh}",
           "-r", r_arg, "-i", "-"] + convert_fa.ENC_ARGS + [tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    i = n_in = n_out = 0
    stats = {"changed_px": 0, "frames_changed": 0, "faces_used": 0}
    try:
        while ok:
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            n_in += 1
            if keep is None or keep(i, t):
                out = transform(fr, i, stats) if transform else fr
                if out.shape[1] != ow or out.shape[0] != oh:
                    raise RuntimeError("바꾼 프레임 크기가 선언과 다르다")
                p.stdin.write(np.ascontiguousarray(out).tobytes())
                n_out += 1
            i += 1
            ok, fr = cap.read()
        p.stdin.close()
    except BrokenPipeError:
        pass
    cap.release()
    err = p.stderr.read().decode("utf-8", "replace").strip()
    rc = p.wait()
    r = {"frames_in": n_in, "frames_out": n_out, "w": w, "h": h, "out_w": ow, "out_h": oh, "rate_arg": r_arg,
         "ffmpeg_rc": rc, "bad": "", "before": before, **stats}
    if rc != 0:
        r["bad"] = "ffmpeg 실패"
        r["err"] = err[:200]
        return r
    os.replace(tmp, dst)
    after = probe_py.ffprobe(dst)
    r["after"] = after
    r["out_frames_cv2"] = probe_py.cv2_count(dst)["n"]
    r["bytes"] = os.path.getsize(dst)
    r["sha256"] = BC.sha256(dst)
    r["frames_change_vs_ffprobe_src"] = (after.get("nb_read_frames") or 0) - (before.get("nb_read_frames") or 0)
    r["duration_change_s"] = round((after.get("format_duration") or 0) - (before.get("format_duration") or 0), 6)
    if r["out_frames_cv2"] != n_out:
        r["bad"] = "프레임 수 불일치(넣은 수 ≠ 다시 센 수)"
    return r


def face_source(key, mode):
    """반환 함수 f(i, bgr) → 그 프레임의 YuNet 검출 목록(15칸)."""
    dets = load_dets(key) if mode in ("auto", "dets") else None
    if mode == "dets" and dets is None:
        raise SystemExit("⛔ YuNet 기록이 없다(--yunet dets)")
    if dets is not None:
        return (lambda i, bgr: dets["per"].get(i, [])), "dets"
    yn = Yunet()
    return (lambda i, bgr: yn.faces(bgr)), "live"


def derive_one(cond, spec, it, media_root, yunet_mode="auto"):
    kind, val = spec["kind"], spec.get("값") or {}
    src = it["path"]
    odir = os.path.join(media_root, cond)
    os.makedirs(odir, exist_ok=True)
    dst = os.path.join(odir, it["key"] + ".mp4")
    t0 = time.time()
    if kind == "reencode":
        r = convert_fa.convert_one(src, dst)
        r["frames_out"] = r.get("frames_in")
    elif kind == "overlay_mask":
        faces, how = face_source(it["key"], yunet_mode)
        thr, bs, pad = float(val["yunet_score_min"]), float(val.get("box_scale", BOX_SCALE)), float(val.get("abs_pad", ABS_PAD))

        def tf(fr, i, st):
            ds = [d for d in faces(i, fr) if d[14] >= thr]
            if not ds:
                return fr
            m = np.zeros(fr.shape[:2], dtype=np.uint8)
            for d in ds:
                draw_m2(m, box_to_ellipse(d, bs, pad))
            out = fr.copy()
            out[m > 0] = 0
            c = int(np.count_nonzero(m))
            st["changed_px"] += c
            st["frames_changed"] += int(c > 0)
            st["faces_used"] += len(ds)
            return out
        r = encode(src, dst, tf)
        r["yunet"] = how
    elif kind == "blur":
        faces, how = face_source(it["key"], yunet_mode)
        thr, a, mg = float(val["yunet_score_min"]), float(val["sigma_face_w"]), float(val.get("margin", 0.15))

        def tf(fr, i, st):
            ds = [d for d in faces(i, fr) if d[14] >= thr]
            if not ds:
                return fr
            out = fr.copy()
            H, W = fr.shape[:2]
            for d in ds:
                x0, y0 = max(0, int(round(d[0]))), max(0, int(round(d[1])))
                x1, y1 = min(W, int(round(d[0] + d[2]))), min(H, int(round(d[1] + d[3])))
                if x1 <= x0 or y1 <= y0:
                    continue
                mx, my = int((x1 - x0) * mg), int((y1 - y0) * mg)
                X0, Y0, X1, Y1 = max(0, x0 - mx), max(0, y0 - my), min(W, x1 + mx), min(H, y1 + my)
                sig = max(0.5, a * (x1 - x0))
                out[Y0:Y1, X0:X1] = cv2.GaussianBlur(out[Y0:Y1, X0:X1], (0, 0), sig)
                st["changed_px"] += (X1 - X0) * (Y1 - Y0)
                st["faces_used"] += 1
            st["frames_changed"] += 1
            return out
        r = encode(src, dst, tf)
        r["yunet"] = how
    elif kind == "downscale":
        cap = cv2.VideoCapture(src)
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        ok, fr = cap.read()
        cap.release()
        if ok:
            h, w = fr.shape[:2]                    # 회전 적용 뒤 화면 크기(cv2 가 읽은 그대로)
        short = int(val["short_side"])
        if min(w, h) <= short:
            r = convert_fa.convert_one(src, dst)
            r["unchanged_because"] = "짧은 변이 이미 목표 이하"
            r["frames_out"] = r.get("frames_in")
        else:
            s = short / min(w, h)
            ow, oh = int(round(w * s / 2)) * 2, int(round(h * s / 2)) * 2

            def tf(fr, i, st):
                st["frames_changed"] += 1
                return cv2.resize(fr, (ow, oh), interpolation=cv2.INTER_AREA)
            r = encode(src, dst, tf, out_size=(ow, oh))
    elif kind == "fps":
        target = float(val["target_fps"])
        sf = fps_float(convert_fa.fps_of(src) or "") or 0.0
        if sf and sf <= target + 1e-6:
            r = convert_fa.convert_one(src, dst)
            r["unchanged_because"] = "원본 fps 가 목표 이하"
            r["frames_out"] = r.get("frames_in")
        else:
            last = {"bin": None}

            def keep(i, t):
                b = math.floor(t * target + 1e-9)
                if b != last["bin"]:
                    last["bin"] = b
                    return True
                return False
            r = encode(src, dst, None, rate=f"{target:g}", keep=keep)
            r["src_fps"] = sf
    else:
        raise SystemExit(f"⛔ derive 가 모르는 조건 종류: {kind}")
    r["sec"] = round(time.time() - t0, 2)
    r["cond"] = cond
    return dst, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", required=True)
    ap.add_argument("--items", required=True)
    ap.add_argument("--media-root", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--yunet", default="auto", choices=("auto", "dets", "live"))
    a = ap.parse_args()
    spec = BC.load_conditions()[a.cond]
    items = json.load(open(a.items, encoding="utf-8"))
    log = json.load(open(a.log)) if os.path.exists(a.log) else {"cond": a.cond, "spec": spec, "rows": {}}
    bad = 0
    t0 = time.time()
    for n, it in enumerate(items, 1):
        dst = os.path.join(a.media_root, a.cond, it["key"] + ".mp4")
        if it["key"] in log["rows"] and not log["rows"][it["key"]].get("bad") and os.path.exists(dst):
            continue                                    # 이어 돌리기 — 이미 만든 것은 건너뛴다
        _, r = derive_one(a.cond, spec, it, a.media_root, a.yunet)
        log["rows"][it["key"]] = r
        bad += bool(r.get("bad"))
        tmp = a.log + ".part"
        json.dump(log, open(tmp, "w"), ensure_ascii=False)
        os.replace(tmp, a.log)
        if n % 10 == 0 or n == len(items):
            print(f"derive {a.cond} {n}/{len(items)} · 이상 {bad} · {time.time() - t0:.0f}s", flush=True)
    rows = list(log["rows"].values())
    print(f"derive {a.cond} 끝 · 영상 {len(rows)} · 이상 {sum(bool(r.get('bad')) for r in rows)} · 바꾸지 않은 영상 "
          f"{sum(1 for r in rows if r.get('unchanged_because'))} · 바뀐 프레임 {sum(r.get('frames_changed', 0) for r in rows)} · "
          f"{time.time() - t0:.0f}s", flush=True)
    return 2 if any(r.get("bad") for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
