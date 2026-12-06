# -*- coding: utf-8 -*-
"""F-a 변환 — 가림 도구와 같은 인코딩, 가림(타원)만 없다. 재설계서 v0.4 6-4 423행 «F-a 재인코딩만(가림 없이 · F-b · F-c 를 만든
가림 도구와 같은 인코딩 설정)» · 6-1 394행(하나라도 열리지 않으면 시험 집합 전부를 F-a 설정으로 변환).

원본: `리비전/3단계_준비/얼굴가림_2026-11-11/m2_render.py`(sha256 앞 16자 5f584893b3aba71c) 의 render_one() 87–146행.
그대로 옮긴 것: cv2 로 차례로 읽은 BGR 프레임(회전 적용 뒤 화면 방향) → ffmpeg rawvideo bgr24 파이프 ·
  `-r <ffprobe r_frame_rate>`(없으면 CAP_PROP_FPS 소수 6자리) · `-an -map_metadata -1 -map_chapters -1 -fflags +bitexact
  -flags:v +bitexact -c:v libx264 -preset medium -crf 17 -pix_fmt yuv420p -movflags +faststart` · 끝난 뒤 cv2 로 다시 센 프레임 수가
  넣은 수와 같은지(다르면 bad).
뺀 것: 가림 계획(npz) · 타원 그리기 · 계획 크기 대조.
더한 것: 변환 전 · 뒤 ffprobe 프레임 수와 길이 · 컨테이너(6-1 «영상별 프레임 수 변화 … 컨테이너 정보를 적는다»).
쓰는 법: python convert_fa.py --manifest items.json --outdir <폴더> --log <json>   (REF 환경)
  items.json = [{"key", "path"}] → <폴더>/<key>.mp4
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import probe_py  # noqa: E402

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"
CRF = "17"
ENC_ARGS = ["-an", "-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
            "-c:v", "libx264", "-preset", "medium", "-crf", CRF, "-pix_fmt", "yuv420p", "-movflags", "+faststart"]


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


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def convert_one(src, dst):
    before = probe_py.ffprobe(src)
    cap = cv2.VideoCapture(src)
    ok, fr = cap.read()
    if not ok:
        cap.release()
        return {"bad": "열리지 않음(cv2)", "before": before}
    h, w = fr.shape[:2]
    fps = fps_of(src) or f"{cap.get(cv2.CAP_PROP_FPS):.6f}"
    tmp = dst + ".part.mp4"
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
           "-r", fps, "-i", "-"] + ENC_ARGS + [tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    n = 0
    try:
        while ok:
            p.stdin.write(fr.tobytes())
            n += 1
            ok, fr = cap.read()
        p.stdin.close()
    except BrokenPipeError:
        pass
    cap.release()
    err = p.stderr.read().decode("utf-8", "replace").strip()
    rc = p.wait()
    r = {"frames_in": n, "w": w, "h": h, "fps_arg": fps, "ffmpeg_rc": rc, "bad": "", "before": before}
    if rc != 0:
        r["bad"] = "ffmpeg 실패"
        r["err"] = err[:200]
        return r
    os.replace(tmp, dst)
    after = probe_py.ffprobe(dst)
    r["after"] = after
    r["out_frames_cv2"] = probe_py.cv2_count(dst)["n"]
    r["bytes"] = os.path.getsize(dst)
    r["sha256"] = sha256(dst)
    r["frames_change_vs_ffprobe_src"] = (after.get("nb_read_frames") or 0) - (before.get("nb_read_frames") or 0)
    r["duration_change_s"] = round((after.get("format_duration") or 0) - (before.get("format_duration") or 0), 6)
    if r["out_frames_cv2"] != n:
        r["bad"] = "프레임 수 불일치(넣은 수 ≠ 다시 센 수)"
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--log", required=True)
    a = ap.parse_args()
    items = json.load(open(a.manifest))
    os.makedirs(a.outdir, exist_ok=True)
    log = {"settings": {"ffmpeg": FFMPEG, "enc_args": ENC_ARGS, "source_tool": "얼굴가림_2026-11-11/m2_render.py 5f584893b3aba71c (타원 없이)"},
           "rows": {}}
    bad = 0
    for it in items:
        dst = os.path.join(a.outdir, it["key"] + ".mp4")
        r = convert_one(it["path"], dst)
        log["rows"][it["key"]] = r
        bad += bool(r["bad"])
        print(f"F-a {it['key']} frames {r.get('frames_in')} → {r.get('out_frames_cv2')} Δffprobe {r.get('frames_change_vs_ffprobe_src')} "
              f"Δdur {r.get('duration_change_s')} {r['bad'] or 'ok'}", flush=True)
    json.dump(log, open(a.log, "w"), ensure_ascii=False, indent=1)
    sys.exit(2 if bad else 0)


if __name__ == "__main__":
    main()
