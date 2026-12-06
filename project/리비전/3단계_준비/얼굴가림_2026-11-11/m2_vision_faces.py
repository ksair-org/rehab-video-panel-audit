#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 둘째 검출기 — macOS 내장 Vision 얼굴 사각형 검출을 모든 프레임에 돌려 숫자만 남긴다 (2026-11-11 밤).

왜: YuNet 은 얼굴이 보이는 프레임의 절반 넘게 놓친다(M1 양성 대조 15편 ≥0.6 47.6%). 계열이 다른 검출기를 더해
    (가) 가림 위치의 합집합을 넓히고 (나) 가린 사본의 검증을 검출기 둘로 한다(설계서 M2 검증 ②).
무엇: 프레임은 cv2 로 풀어(다른 도구와 같은 디코더 → 프레임 번호가 그대로 맞는다) RGB24 로 vision_faces(스위프트)에 흘려보낸다.
      결과는 영상별 npz(프레임 번호 · 상자 · 신뢰도 · 각도). 프레임·얼굴 조각은 파일로도 화면으로도 내보내지 않는다.
입력: wlu|controls (m2_common 의 목록) 또는 --dir <mp4 폴더> --out <npz 폴더> (가린 사본 검증에 쓴다)
실행: ~/pose_models/rtm/bin/python -I m2_vision_faces.py wlu|controls [k/m]
      ~/pose_models/rtm/bin/python -I m2_vision_faces.py --dir <폴더> --out <폴더> [k/m]
산출: vision_dets/<wlu|controls>/<id>.npz  (n_frames·w·h·frame(int32)·det(float32 N×8 = x,y,w,h,conf,roll,yaw,pitch)·err·revision)
종료: 0 = 끝 · 2 = 무결성 이상(프레임 수 불일치 · 검출 오류 · 스위프트 종료코드 ≠ 0)
"""
import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)            # -I 로 돌려도 같은 폴더의 m2_common 을 쓴다(이 폴더에는 우리 코드만 있다)

import cv2                           # noqa: E402
import numpy as np                   # noqa: E402

BIN = os.path.join(HERE, "vision_faces")


def run_one(path, out_npz):
    cap = cv2.VideoCapture(path)
    ok, fr = cap.read()
    if not ok:
        cap.release()
        return {"n_frames": 0, "bad": "열리지 않음"}
    h, w = fr.shape[:2]
    tmp = out_npz + ".jsonl"
    p = subprocess.Popen([BIN, str(w), str(h), tmp], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    n = 0
    size_changed = 0
    try:
        while ok:
            if fr.shape[0] != h or fr.shape[1] != w:
                size_changed += 1
                fr = cv2.resize(fr, (w, h))
            p.stdin.write(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB).tobytes())
            n += 1
            ok, fr = cap.read()
        p.stdin.close()
    except BrokenPipeError:
        pass
    cap.release()
    tail = p.stdout.read().decode("utf-8", "replace").strip()
    p.stderr.read()
    rc = p.wait()
    frames, dets, errs = [], [], 0
    lines = 0
    if os.path.exists(tmp):
        with open(tmp, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                lines += 1
                errs += int(d.get("e", 0))
                for r in d["f"]:
                    frames.append(d["i"])
                    dets.append([np.nan if v is None else float(v) for v in r])
        os.remove(tmp)
    rev = -1
    for tok in tail.split():
        if tok.startswith("revision="):
            rev = int(tok.split("=")[1])
    det = np.asarray(dets, dtype=np.float32).reshape(-1, 8)
    np.savez_compressed(out_npz, n_frames=n, w=w, h=h, frame=np.asarray(frames, dtype=np.int32), det=det,
                        err=errs, revision=rev, rc=rc, lines=lines, size_changed=size_changed)
    bad = ""
    if rc != 0:
        bad = f"스위프트 종료 {rc}"
    elif lines != n:
        bad = f"줄 수 {lines} ≠ 프레임 {n}"
    elif errs:
        bad = f"검출 오류 {errs}"
    return {"n_frames": n, "n_det": int(len(det)), "frames_with": int(len(set(frames))), "rev": rev, "bad": bad}


def main():
    a = sys.argv[1:]
    if not os.path.exists(BIN):
        print("거부: vision_faces 가 없다 — swiftc -O -o vision_faces vision_faces.swift")
        return 2
    part = "0/1"
    items = []
    if a and a[0] == "--dir":
        src, out_dir = a[1], a[3]
        if a[2] != "--out":
            print("사용: --dir <mp4 폴더> --out <npz 폴더> [k/m]")
            return 1
        if len(a) > 4:
            part = a[4]
        items = [(os.path.splitext(os.path.basename(v))[0], v) for v in sorted(glob.glob(os.path.join(src, "*.mp4")))]
        label = os.path.basename(os.path.normpath(src))
        expect = None
    elif a and a[0] in ("wlu", "controls"):
        from m2_common import HERE as _H, ids_of, load_pose, video_of   # noqa: E402
        which = a[0]
        if len(a) > 1:
            part = a[1]
        items = [(i, video_of(which, i)) for i in ids_of(which)]
        out_dir = os.path.join(_H, "vision_dets", which)
        label = which
        expect = lambda vid: int(load_pose(which, vid)["n"])      # noqa: E731
    else:
        print("사용: m2_vision_faces.py wlu|controls [k/m]  또는  --dir <mp4 폴더> --out <npz 폴더> [k/m]")
        return 1
    k, m = (int(x) for x in part.split("/"))
    items = [it for j, it in enumerate(items) if j % m == k]
    os.makedirs(out_dir, exist_ok=True)
    print(f"{label} [{k}/{m}]: 영상 {len(items)}", flush=True)
    t0 = time.time()
    tot_f = tot_d = tot_fw = 0
    bad, mism, revs = [], 0, set()
    for j, (vid, path) in enumerate(items, 1):
        outp = os.path.join(out_dir, vid + ".npz")
        if os.path.exists(outp):
            z = np.load(outp)
            r = {"n_frames": int(z["n_frames"]), "n_det": int(len(z["det"])), "frames_with": int(len(set(z["frame"].tolist()))),
                 "rev": int(z["revision"]), "bad": "" if (int(z["rc"]) == 0 and int(z["lines"]) == int(z["n_frames"]) and int(z["err"]) == 0) else "이전 실행 이상"}
        else:
            r = run_one(path, outp)
        tot_f += r["n_frames"]
        tot_d += r.get("n_det", 0)
        tot_fw += r.get("frames_with", 0)
        revs.add(r.get("rev", -1))
        if r["bad"]:
            bad.append(r["bad"])
        if expect is not None and r["n_frames"] != expect(vid):
            mism += 1
        if j % 20 == 0 or j == len(items):
            print(f"  [{k}/{m}] 진행 {j}/{len(items)} · 프레임 {tot_f} · 검출 {tot_d} · {time.time() - t0:.0f}초", flush=True)
    kinds = {}
    for b in bad:
        kinds[b.split()[0]] = kinds.get(b.split()[0], 0) + 1
    print(f"[{k}/{m}] 끝: 영상 {len(items)} · 프레임 {tot_f} · 검출 {tot_d} · 검출이 있는 프레임 {tot_fw}"
          f" · 이상 {len(bad)} {kinds if kinds else ''} · 프레임 수가 자세 덤프와 다른 영상 {mism if expect is not None else '해당 없음'}"
          f" · Vision revision {sorted(revs)} · {time.time() - t0:.0f}초")
    return 2 if (bad or mism) else 0


if __name__ == "__main__":
    sys.exit(main())
