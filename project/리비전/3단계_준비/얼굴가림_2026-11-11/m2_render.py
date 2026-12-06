#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 가림 사본 렌더: 계획(plan/<set>/<id>.npz)의 타원을 불투명 검정으로 칠해 새 영상을 쓴다 (2026-11-11 밤, 설계서 M2·M3).

- 흐림이 아니라 **불투명 단색**(흐림은 되돌릴 여지가 있다). 타원 반지름은 올림.
- 소리 길 없음(-an) · 원본 태그 없음(-map_metadata -1 · bitexact) → M3 의 일부. ffmpeg 가 스스로 적는 인코더 이름 태그 하나(«Lavc libx264» — bitexact 라 판 번호 없음)는 남는다 — m3_check.py 가 산출물에서 확인한다(11-11 22시 정정: 앞서 «인코더 이름 태그도 쓰지 않는다»고 적었으나 재 보니 남아 있었다).
- 프레임 수가 원본·계획과 같은지 다시 풀어 센다. 가린 화소 비율은 실제로 칠한 화소로 센다(타원 겹침을 두 번 세지 않는다).
- 가린 사본은 저장소 밖 `데이터셋/가림사본_2026-11-11/<set>/` 에 둔다(영상은 저장소에 넣지 않는다 · 폴더는 프레임 보호 훅의 보호 대상).
  프레임을 화면·대화로 내보내지 않는다. 표준출력에는 집계만.

실행: ~/pose_models/rtm/bin/python -I m2_render.py wlu|controls [k/m] [--ids <id 목록 파일>]
산출: <DATA>/가림사본_2026-11-11/<set>/<id>.mp4 · render/<set>/<id>.json (frames·masked_frac·sha256·계획 지문…)
종료: 0 = 끝 · 2 = 프레임 수 불일치 · ffmpeg 실패 · 계획 없음
"""
import hashlib
import json
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2                                           # noqa: E402
import numpy as np                                   # noqa: E402

from m2_common import DATA, ids_of, video_of         # noqa: E402

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"
OUT_ROOT = os.path.join(DATA, "가림사본_2026-11-11")
CRF = "17"


def fps_of(path):
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                            "-of", "default=nk=1:nw=1", path], capture_output=True, text=True, timeout=60)
        s = r.stdout.strip().splitlines()[0]
        a, b = s.split("/")
        if int(a) > 0 and int(b) > 0:
            return s
    except Exception:
        pass
    return ""


def load_plan(which, vid):
    p = os.path.join(HERE, "plan", which, vid + ".npz")
    if not os.path.exists(p):
        return None
    z = np.load(p)
    per = {}
    for f, e in zip(z["frame"], z["ell"]):
        per.setdefault(int(f), []).append(e)
    return {"n": int(z["n_frames"]), "w": int(z["w"]), "h": int(z["h"]), "per": per}


def draw(mask, e):
    cx, cy, ru, rv, ux, uy = (float(v) for v in e)
    ang = math.degrees(math.atan2(uy, ux))
    cv2.ellipse(mask, (int(round(cx)), int(round(cy))), (int(math.ceil(ru)), int(math.ceil(rv))), ang, 0, 360, 255, -1, cv2.LINE_8)


def count_frames(path):
    cap = cv2.VideoCapture(path)
    n = 0
    while True:
        ok, _ = cap.read()
        if not ok:
            break
        n += 1
    cap.release()
    return n


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def render_one(which, vid):
    plan = load_plan(which, vid)
    if plan is None:
        return {"id": vid, "bad": "계획 없음"}
    plan_sha = sha256(os.path.join(HERE, "plan", which, vid + ".npz"))
    src = video_of(which, vid)
    out_dir = os.path.join(OUT_ROOT, which)
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, vid + ".mp4")
    # 계획이 바뀌었을 수 있으므로 늘 다시 쓴다(ffmpeg -y 가 덮어쓴다)
    cap = cv2.VideoCapture(src)
    ok, fr = cap.read()
    if not ok:
        cap.release()
        return {"id": vid, "bad": "열리지 않음"}
    h, w = fr.shape[:2]
    if (w, h) != (plan["w"], plan["h"]):
        cap.release()
        return {"id": vid, "bad": "화면 크기가 계획과 다름"}
    fps = fps_of(src) or f"{cap.get(cv2.CAP_PROP_FPS):.6f}"
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", fps, "-i", "-",
           "-an", "-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
           "-c:v", "libx264", "-preset", "medium", "-crf", CRF, "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    n = 0
    masked_px = 0
    frames_masked = 0
    mask = np.zeros((h, w), dtype=np.uint8)
    try:
        while ok:
            es = plan["per"].get(n)
            if es:
                mask[:] = 0
                for e in es:
                    draw(mask, e)
                fr[mask > 0] = 0
                c = int(np.count_nonzero(mask))
                masked_px += c
                frames_masked += c > 0
            p.stdin.write(fr.tobytes())
            n += 1
            ok, fr = cap.read()
        p.stdin.close()
    except BrokenPipeError:
        pass
    cap.release()
    err = p.stderr.read().decode("utf-8", "replace").strip()
    rc = p.wait()
    r = {"id": vid, "frames": n, "plan_frames": plan["n"], "w": w, "h": h, "fps": fps, "frames_masked": frames_masked,
         "masked_frac": round(masked_px / max(n * w * h, 1), 6), "ffmpeg_rc": rc, "bad": "", "plan_sha256": plan_sha}
    if rc != 0:
        r["bad"] = "ffmpeg 실패"
        r["err"] = err[:120]
        return r
    r["out_frames"] = count_frames(dst)
    r["bytes"] = os.path.getsize(dst)
    r["sha256"] = sha256(dst)
    if not (r["out_frames"] == n == plan["n"]):
        r["bad"] = "프레임 수 불일치"
    return r


def main():
    a = sys.argv[1:]
    only = None
    if "--ids" in a:
        i = a.index("--ids")
        with open(a[i + 1], encoding="utf-8") as f:
            only = {ln.strip() for ln in f if ln.strip()}
        a = a[:i] + a[i + 2:]
    if not a or a[0] not in ("wlu", "controls"):
        print("사용: m2_render.py wlu|controls [k/m] [--ids <id 목록 파일>]")
        return 1
    which = a[0]
    k, m = (int(x) for x in (a[1] if len(a) > 1 else "0/1").split("/"))
    base = [v for v in ids_of(which) if only is None or v in only]
    ids = [v for i, v in enumerate(base) if i % m == k]
    print(f"{which} [{k}/{m}]: 영상 {len(ids)}", flush=True)
    os.makedirs(os.path.join(HERE, "render", which), exist_ok=True)
    t0 = time.time()
    rows = []
    for i, vid in enumerate(ids, 1):
        r = render_one(which, vid)
        rows.append(r)
        with open(os.path.join(HERE, "render", which, vid + ".json"), "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False)
        if i % 20 == 0 or i == len(ids):
            print(f"  [{k}/{m}] 진행 {i}/{len(ids)} · {time.time() - t0:.0f}초", flush=True)
    bad = {}
    for r in rows:
        if r["bad"]:
            bad[r["bad"]] = bad.get(r["bad"], 0) + 1
    fr = sum(r.get("frames", 0) for r in rows)
    fm = sum(r.get("frames_masked", 0) for r in rows)
    mf = sorted(r.get("masked_frac", 0.0) for r in rows if not r["bad"])
    print(f"[{k}/{m}] 끝: 영상 {len(rows)} · 프레임 {fr} · 가린 화소가 있는 프레임 {fm} · 이상 {sum(bad.values())} {bad if bad else ''}"
          f" · 가린 화소 비율(영상별) 중앙 {mf[len(mf) // 2] if mf else 0:.4f} · 최대 {mf[-1] if mf else 0:.4f} · {time.time() - t0:.0f}초")
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
