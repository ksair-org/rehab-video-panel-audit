# -*- coding: utf-8 -*-
"""추정 없이 열어 보기 — Python 쪽(ffprobe · OpenCV). 브라우저 쪽은 dep_browser.py probe.

재설계서 v0.4 6-1 394행 «F1 뒤 고정 스크립트의 첫 단계가 시험 집합의 모든 파일을 추정 없이 열어 본다 — 모두 열리면 받은 그대로 쓰고,
하나라도 열리지 않으면 시험 집합 전부를 F-a 설정으로 변환해 쓴다(… 영상별 프레임 수 변화와 열리지 않은 파일 수 · 컨테이너 정보를 적는다)».
«열림»의 조작적 정의는 설계서에 없다 → config 의 open_rule(값 · 상태 · 추천)로 둔다. 이 파일은 재기만 하고 판정은 decide_open() 이 한다.

잰 것(영상마다):
  ffprobe  : 컨테이너(format_name) · 영상 흐름 수 · 코덱 · 프로필 · 화소 꼴 · 크기 · 회전(displaymatrix) · r/avg 프레임률 ·
             format/stream 길이 · nb_frames(머리 값) · nb_read_frames(-count_frames — 실제로 디코딩해 센 수) · 오디오 흐름 수
  OpenCV   : 열림 · 차례로 읽은 프레임 수 · 첫 프레임 크기(회전 적용 뒤) · CAP_PROP_FPS · 읽다 멈춘 자리
쓰는 법: python probe_py.py --manifest items.json --out <json>      (REF 환경 — cv2 5.0)
"""
import argparse
import json
import os
import subprocess
import time

import cv2

FFPROBE = "/opt/homebrew/bin/ffprobe"


def ffprobe(path, count_frames=True):
    args = [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams"]
    if count_frames:
        args += ["-count_frames"]
    p = subprocess.run(args + [path], capture_output=True, text=True)
    if p.returncode != 0:
        return {"ok": False, "rc": p.returncode, "err": p.stderr.strip()[:300]}
    o = json.loads(p.stdout or "{}")
    vs = [s for s in o.get("streams", []) if s.get("codec_type") == "video"]
    out = {"ok": bool(vs), "rc": 0, "n_video_streams": len(vs),
           "n_audio_streams": sum(1 for s in o.get("streams", []) if s.get("codec_type") == "audio"),
           "format_name": o.get("format", {}).get("format_name"),
           "format_duration": float(o["format"]["duration"]) if o.get("format", {}).get("duration") else None,
           "size": int(o["format"]["size"]) if o.get("format", {}).get("size") else None,
           "stderr": p.stderr.strip()[:300]}
    if vs:
        v = vs[0]
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = sd["rotation"]
        if not rot and v.get("tags", {}).get("rotate"):
            rot = -int(v["tags"]["rotate"])   # 옛 꼴 태그(시계 방향 양수) → displaymatrix 꼴(반시계 양수)
        out.update({"codec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"),
                    "width": v.get("width"), "height": v.get("height"), "rotation": rot,
                    "r_frame_rate": v.get("r_frame_rate"), "avg_frame_rate": v.get("avg_frame_rate"),
                    "stream_duration": float(v["duration"]) if v.get("duration") else None,
                    "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else None,
                    "nb_read_frames": int(v["nb_read_frames"]) if str(v.get("nb_read_frames", "")).isdigit() else None})
    return out


def cv2_count(path):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return {"ok": False, "n": 0}
    n = 0
    shape = None
    last_ms = None
    t0 = time.time()
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if shape is None:
            shape = list(fr.shape[:2])
        last_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
        n += 1
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return {"ok": n > 0, "n": n, "first_hw": shape, "fps": fps, "last_ms": last_ms, "sec": round(time.time() - t0, 2)}


def probe_file(path):
    f = ffprobe(path)
    c = cv2_count(path)
    disp = None
    if f.get("ok") and f.get("width"):
        w, h = f["width"], f["height"]
        disp = [h, w] if abs(int(f.get("rotation") or 0)) % 180 == 90 else [w, h]   # 화면 방향 (W, H)
    return {"ffprobe": f, "cv2": c, "display_wh": disp,
            "cv2_matches_display": (c.get("first_hw") == [disp[1], disp[0]]) if (disp and c.get("first_hw")) else None,
            "count_equal": (c.get("n") == f.get("nb_read_frames")) if f.get("nb_read_frames") is not None else None}


def decide_open(py_row, br_row, rule):
    """rule = config open_rule 값. 반환 (opened: bool, 까닭 목록). 까닭은 영상 이름 없이 남긴다."""
    why = []
    f, c = py_row["ffprobe"], py_row["cv2"]
    if rule.get("ffprobe_video_stream", True) and not f.get("ok"):
        why.append("ffprobe: 영상 흐름 없음/오류")
    if rule.get("ffprobe_duration_positive", True) and not (f.get("format_duration") or 0) > 0:
        why.append("ffprobe: 길이 0")
    if rule.get("cv2_decodes", True) and not c.get("ok"):
        why.append("cv2: 열지 못함/프레임 0")
    if rule.get("cv2_count_equals_ffprobe", True) and py_row.get("count_equal") is False:
        why.append(f"cv2 프레임 수 {c.get('n')} ≠ ffprobe 센 수 {f.get('nb_read_frames')}")
    if rule.get("cv2_orientation_matches", True) and py_row.get("cv2_matches_display") is False:
        why.append("cv2 프레임 방향이 화면 방향과 다름")
    if rule.get("browser_opens", True):
        if br_row is None:
            why.append("브라우저 열어 보기 기록 없음")
        elif not br_row.get("opened"):
            why.append(f"브라우저: 열리지 않음({str(br_row.get('err'))[:80]})")
        elif py_row.get("display_wh") and rule.get("browser_size_matches", True) and \
                [br_row.get("vw"), br_row.get("vh")] != py_row["display_wh"]:
            why.append(f"브라우저 크기 {br_row.get('vw')}x{br_row.get('vh')} ≠ 화면 방향 {py_row['display_wh']}")
    return (not why), why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    items = json.load(open(a.manifest))
    rows = {}
    for it in items:
        r = probe_file(it["path"])
        rows[it["key"]] = r
        f, c = r["ffprobe"], r["cv2"]
        print(f"probe_py {it['key']} ffprobe={f.get('ok')} {f.get('codec')} rot={f.get('rotation')} "
              f"n_read={f.get('nb_read_frames')} cv2={c.get('ok')} n={c.get('n')} eq={r['count_equal']}", flush=True)
    tmp = a.out + ".part"
    json.dump({"rows": rows, "ffprobe_bin": FFPROBE, "cv2": cv2.__version__}, open(tmp, "w"), indent=1)
    os.replace(tmp, a.out)


if __name__ == "__main__":
    main()
