#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 눈 확인 결과 풀이: 교수님이 화면에서 «얼굴이 보인다»고 누른 칸을 가림으로 바꾼다 (2026-11-11 밤). 건수만 찍는다.

읽는 것: 내려받기 폴더의 m2_eyecheck_<set>_<판>.json(화면의 «결과 저장») + grid/<set>_cells.csv(칸 ↔ 영상·프레임) + 계획(plan/…npz).
칸의 종류와 누른 자리에 따라:
   머리 확대 칸 — 누른 자리가 그 프레임 머리 타원의 2.5배 안 → 그 영상의 머리 타원을 키운다(manual/<기본 set>_headscale.csv: 1.5배 → 이미 1.5배면 2배
                  → 이미 2배면 누른 자리에 고정 타원을 더한다). 한 번 풀 때 한 영상의 배율은 한 단계만 오른다(칸 여럿을 눌러도)
                  누른 자리가 그 밖(조각 안의 다른 얼굴) → 그 자리에 고정 타원(영상 전체)
   전체 화면 칸 — 누른 자리가 어느 머리 타원의 2.5배 안 → 머리 타원 키우기 · 아니면 그 자리에 고정 타원(영상 전체 — 배경의 사진·화면 속 얼굴이라고 본다)
   못 가른 자리 칸 — 누른 자리가 칸 가운데 절반(= 그 후보 상자의 2배) 안 → 그 자리 묶음이 잡힌 처음~끝 프레임에 그 크기의 타원
                     가운데 밖 → 머리 확대 칸과 같은 규칙(머리 타원 근처면 머리 키우기 · 아니면 그 자리에 고정 타원). 후보는 열린 채 남아 다시 볼 줄에 또 실린다
   남은 큰 검출 칸 — 어디를 누르든 그 자리 묶음이 잡힌 처음~끝 프레임에 그 크기의 타원
   글자 칸 — 어디를 누르든 그 글자 줄을 영상 전체에서 가린다: 가린 사본을 촘촘히(최대 TEXT_DENSE 프레임 · 조각 훑기) 다시 훑어 그 줄이 지나간 자리를 모두 합친 상자를
              덮는 고정 타원(상자에 외접 — 세로 반지름 1.42·높이/2 + 4 · 가로 1.42·너비/2 + 4). 머리 근처가 아닌 자리를 다른 칸에서 눌렀는데 그 자리가 글자 줄 안이면 같은 규칙.
              ⚠️ 옷의 글자처럼 움직이는 글자는 «지나간 자리 전체»가 가려져 넓어진다(화면의 15% 넘으면 따로 센다) — 다시 볼 줄에서 확인한다.
고정 타원의 크기: 그 영상 머리 타원(K) 중앙값의 1.3배(머리가 없으면 화면 짧은 변의 6%).
⚠️ 고정 타원은 움직이지 않는다 — 자세 추정이 못 잡은 사람이 걸어 다니면 한 자리만 가린다. 다시 볼 줄에서 또 보이면 그 영상은 손으로 본다(manual/<set>.csv 에 줄을 더한다).
그 뒤: m2_round.sh <기본 set> <갈래> manual/<set>_changed_<판>.txt → m2_grid.py <기본 set> --ids 그 파일 --tag 재확인N → 교수님이 그 줄만 다시 본다.
같은 판(build)을 두 번 풀지 않는다(manual/<set>_resolved_<판>.txt).

실행: ~/pose_models/rtm/bin/python -I m2_grid_resolve.py <set 또는 set_꼬리표> [json 경로] [--dry]
      ~/pose_models/rtm/bin/python -I m2_grid_resolve.py --selftest <빈 폴더>      (가짜 계획·가짜 결과로 규칙을 시험한다 — 프레임 없음)
종료: 0 = 표시 없음(더할 것 없음) · 3 = 가림을 더했다(다시 돌릴 영상 목록을 썼다) · 2 = 파일이 없거나 판이 안 맞는다 · 4 = 본 줄이 전체보다 적다(--dry 로 내용만 볼 수 있다)
"""
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_text_scan as TS                                             # noqa: E402
from m2_grid import FULL_KINDS, TEXT_TAG                              # noqa: E402
from m2_plan import HEAD_SRC, SRC, cluster_idx                        # noqa: E402

NEAR = 2.5                   # 누른 자리가 머리 타원의 이 배 안이면 «그 머리의 가림이 모자라다»로 본다
CAND_CENTRAL = 0.25          # 못 가른 자리 칸: 누른 자리가 칸 가운데에서 이 비율(칸 너비의) 안이면 «그 후보가 얼굴»로 본다(칸 = 후보 상자의 4배)
STATIC_K = 1.3               # 고정 타원 = 그 영상 머리 타원 중앙값의 이 배
SCALE_STEP = (1.5, 2.0)
TEXT_K, TEXT_PAD = 1.42, 4.0  # 글자 상자에 외접하는 타원(√2) + 여유 화소
TEXT_DENSE = 120             # 글자 칸을 풀 때 가린 사본을 다시 훑는 프레임 수(영상이 이보다 짧으면 전 프레임)
TEXT_BIG = 0.15              # 글자 가림이 화면의 이 비율을 넘으면 따로 센다(움직이는 글자 — 눈으로 다시 본다)


def _union(a, b):
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return (x0, y0, x1 - x0, y1 - y0)


def _inside(box, x, y, grow=0.15, pad=8.0):
    return (box[0] - grow * box[2] - pad <= x <= box[0] + (1 + grow) * box[2] + pad) and (box[1] - grow * box[3] - pad <= y <= box[1] + (1 + grow) * box[3] + pad)


def _dense_boxes(base, vid):
    """가린 사본을 촘촘히 다시 훑어 글자 줄 묶음의 상자들을 돌려준다(글자 자체는 없다). → ([상자], 이상 여부)"""
    from m2_render import OUT_ROOT
    d, _, bad = TS.scan_video(os.path.join(OUT_ROOT, base, vid + ".mp4"), TEXT_DENSE, TS.TILE, os.urandom(16).hex())
    return [c["box"] for c in TS.clusters_of(d)], bad


def in_scaled(e, x, y, k):
    cx, cy, ru, rv, ux, uy = e
    du = (x - cx) * ux + (y - cy) * uy
    dv = -(x - cx) * uy + (y - cy) * ux
    return (du / (ru * k)) ** 2 + (dv / (rv * k)) ** 2 <= 1.0


def resolve(name, jp=None, dry=False, here=HERE, downloads=None, dense_fn=None):
    base = name.split("_")[0]
    bp = os.path.join(here, "grid", f"{name}_build.json")
    cp = os.path.join(here, "grid", f"{name}_cells.csv")
    if not (os.path.exists(bp) and os.path.exists(cp)):
        print("눈 확인 화면을 만든 기록이 없다(grid/)")
        return 2
    with open(bp, encoding="utf-8") as f:
        build = json.load(f)
    if jp is None:
        dl = downloads or os.path.expanduser("~/Downloads")
        cands = sorted(glob.glob(os.path.join(dl, f"m2_eyecheck_{name}_{build['build']}*.json")), key=os.path.getmtime)
        jp = cands[-1] if cands else None
    if jp is None or not os.path.exists(jp):
        print("결과 파일이 없다(내려받기 폴더에 m2_eyecheck_… .json — 화면의 «결과 저장»)")
        return 2
    with open(jp, encoding="utf-8") as f:
        res = json.load(f)
    if res.get("build") != build["build"] or int(res.get("cells", -1)) != int(build["cells"]):
        print("결과 파일의 판이 지금 화면과 다르다(화면을 다시 만든 뒤의 결과가 아니다)")
        return 2
    seen, rows_n = len(res.get("rows_seen", [])), int(build["rows"])
    flagged = res.get("flagged", [])
    print(f"{name}: 판 {build['build']} · 줄 {rows_n} 가운데 본 줄 {seen} · 표시한 칸 {len(flagged)} · 저장 시각 {res.get('saved_at', '?')}")
    if seen < rows_n and not dry:
        print("  본 줄이 전체보다 적다 — 끝까지 보신 뒤의 결과로 다시 푼다(내용만 보려면 --dry)")
        return 4
    mark = os.path.join(here, "manual", f"{name}_resolved_{build['build']}.txt")
    if os.path.exists(mark) and not dry:
        print("  이 판은 이미 풀었다 — 다시 풀지 않는다")
        return 0
    cells = {}
    with open(cp, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cells[int(r["cell"])] = r
    hs_path = os.path.join(here, "manual", base + "_headscale.csv")
    cur_scale = {}
    if os.path.exists(hs_path):
        with open(hs_path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cur_scale[r["id"]] = max(cur_scale.get(r["id"], 1.0), float(r["scale"]))
    new_scale, statics = {}, []
    count = {"head_scale": 0, "head_max": 0, "static": 0, "cluster": 0, "unknown": 0, "cand_off": 0, "text": 0, "text_other": 0, "text_big": 0, "text_dense_bad": 0}
    by_kind = {}
    tcache, text_hits, dims = {}, {}, {}                                  # 영상 → 글자 줄 묶음 · 눌린 묶음(대표 → 상자) · (W, H, 프레임 수)

    def text_clusters(vid):
        if vid not in tcache:
            tp = os.path.join(here, "text_dets", base + TEXT_TAG, vid + ".npz")
            tcache[vid] = [c for c in TS.clusters_of(np.load(tp)) if c["show"]] if os.path.exists(tp) else []
        return tcache[vid]
    for q in flagged:
        n, fx, fy = int(q[0]), float(q[1]), float(q[2])
        c = cells.get(n)
        if c is None:
            count["unknown"] += 1
            continue
        vid, kind, j = c["id"], c["kind"], int(c["frame"])
        by_kind[kind] = by_kind.get(kind, 0) + 1
        z = np.load(os.path.join(here, "plan", base, vid + ".npz"))
        W, H, nfr = int(z["w"]), int(z["h"]), int(z["n_frames"])
        dims[vid] = (W, H, nfr)
        if kind == "text":                                              # 글자 칸 — 어디를 누르든 그 칸의 줄 묶음
            g = next((t for t in text_clusters(vid) if t["rep"][0] == j and abs(t["rep"][1] + t["rep"][3] / 2 - float(c["cx"])) < 1.5
                      and abs(t["rep"][2] + t["rep"][4] / 2 - float(c["cy"])) < 1.5), None)
            if g is None:
                count["unknown"] += 1
                continue
            text_hits.setdefault(vid, {})[g["rep"]] = g["box"]
            count["text"] += 1
            continue
        if kind in FULL_KINDS:
            px, py = fx * W, fy * H
        else:
            half = max(float(c["half"]), 16.0)                          # m2_grid.crop_square 와 같은 바닥
            px, py = float(c["cx"]) + (fx - 0.5) * 2 * half, float(c["cy"]) + (fy - 0.5) * 2 * half
        heads = [tuple(float(v) for v in e) for f, e, s, d in zip(z["frame"], z["ell"], z["src"], z["dil"]) if int(f) == j and int(s) in HEAD_SRC and not int(d)]
        kk = z["ell"][(z["src"] == SRC["K"]) & (z["dil"] == 0)]
        ru0, rv0 = (float(np.median(kk[:, 2])), float(np.median(kk[:, 3]))) if len(kk) else (0.06 * min(W, H), 0.05 * min(W, H))
        central = abs(fx - 0.5) <= CAND_CENTRAL and abs(fy - 0.5) <= CAND_CENTRAL
        if kind == "big" or (kind == "cand" and central):
            if kind == "cand":
                cand = z["cand"]
                op = [(int(r[0]), float(r[1] + r[3] / 2), float(r[2] + r[4] / 2), float(max(r[3], r[4])), float(r[5])) for r in cand if int(r[9]) == 0]
                rad = lambda it: (1.15 * it[3] / 2 + 3, 1.15 * it[3] / 2 + 3)                 # noqa: E731
            else:
                vz = np.load(os.path.join(here, "verify", base, vid + ".npz"))
                op = [(int(f), float(e[0]), float(e[1]), float(2 * max(e[2], e[3])), 0.0) for f, e in zip(vz["big_frame"], vz["big_ell"])]
                rad = lambda it: (it[3] / 2, it[3] / 2)                                      # noqa: E731
            groups = cluster_idx([(it[0], it[1], it[2], it[3]) for it in op]) if op else []
            g = next((g for g in groups if any(op[i][0] == j and abs(op[i][1] - float(c["cx"])) < 1.5 and abs(op[i][2] - float(c["cy"])) < 1.5 for i in g)), None)
            if g is None:
                count["unknown"] += 1
                continue
            fa, fb = min(op[i][0] for i in g), max(op[i][0] for i in g)
            big = max((op[i] for i in g), key=lambda it: it[3])
            ru, rv = rad(big)
            cx, cy = float(np.mean([op[i][1] for i in g])), float(np.mean([op[i][2] for i in g]))
            statics.append((vid, max(0, fa - 2), min(nfr - 1, fb + 2), cx, cy, ru, rv, kind))
            count["cluster"] += 1
            continue
        count["cand_off"] += int(kind == "cand")
        if any(in_scaled(e, px, py, NEAR) for e in heads):
            cur = cur_scale.get(vid, 1.0)                               # 파일에 적힌 배율만 본다 — 한 번 풀 때 한 단계만 오른다
            if cur < SCALE_STEP[1]:
                new_scale[vid] = SCALE_STEP[0] if cur < SCALE_STEP[0] else SCALE_STEP[1]
                count["head_scale"] += 1
                continue
            count["head_max"] += 1                                      # 이미 가장 큰 배율인데 또 보인다 → 누른 자리에 고정 타원
        else:
            g = next((t for t in text_clusters(vid) if _inside(t["box"], px, py)), None)
            if g is not None:                                           # 머리 근처가 아닌데 누른 자리가 글자 줄 안 → 글자 규칙
                text_hits.setdefault(vid, {})[g["rep"]] = g["box"]
                count["text_other"] += 1
                continue
        statics.append((vid, 0, nfr - 1, px, py, STATIC_K * ru0, STATIC_K * rv0, kind))
        count["static"] += 1
    for vid, hits in text_hits.items():                                 # 눌린 글자 줄 → 영상 전체에서 지나간 자리를 합쳐 고정 타원
        W, H, nfr = dims[vid]
        dense, dbad = ([], False) if dry else (dense_fn or _dense_boxes)(base, vid)
        count["text_dense_bad"] += int(dbad)
        for box in hits.values():
            u = box
            for d in dense:
                if TS._iou(box, d) >= 0.1 or _inside(box, d[0] + d[2] / 2, d[1] + d[3] / 2) or _inside(d, box[0] + box[2] / 2, box[1] + box[3] / 2, 0.0, 0.0):
                    u = _union(u, d)
            count["text_big"] += int(u[2] * u[3] > TEXT_BIG * W * H)
            statics.append((vid, 0, nfr - 1, u[0] + u[2] / 2, u[1] + u[3] / 2, TEXT_K * u[3] / 2 + TEXT_PAD, TEXT_K * u[2] / 2 + TEXT_PAD, "text"))
    changed = sorted(set(new_scale) | {s[0] for s in statics})
    print(f"  표시한 칸의 종류: {by_kind}")
    print(f"  풀이: 머리 타원 키우기 {count['head_scale']}(영상 {len(new_scale)}) · 고정 타원(영상 전체) {count['static']}(그 가운데 배율이 이미 가장 커서 {count['head_max']})"
          f" · 못 가른 자리·큰 검출 묶음 가림 {count['cluster']} · 대응표에 없는 칸 {count['unknown']} · 못 가른 자리 칸에서 가운데 밖을 누른 것 {count['cand_off']}"
          f" · 글자 가림: 글자 칸 {count['text']} + 다른 칸에서 글자 위를 누른 것 {count['text_other']} → 줄 {sum(len(h) for h in text_hits.values())}(영상 {len(text_hits)}"
          f" · 화면의 {int(TEXT_BIG * 100)}% 넘는 것 {count['text_big']} · 다시 훑기 이상 {count['text_dense_bad']})"
          f" → 다시 돌릴 영상 {len(changed)}")
    if dry:
        print("  (--dry: 아무것도 쓰지 않았다)")
        return 0
    os.makedirs(os.path.join(here, "manual"), exist_ok=True)
    if not changed:
        with open(mark, "w", encoding="utf-8") as f:
            f.write(f"{res.get('saved_at', '')}\tflagged={len(flagged)}\tchanged=0\n")
        return 0
    mp = os.path.join(here, "manual", base + ".csv")
    new_file = not os.path.exists(mp)
    with open(mp, "a", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        if new_file:
            wr.writerow(["id", "frame_a", "frame_b", "cx", "cy", "ru", "rv", "why", "build"])
        for (vid, fa, fb, cx, cy, ru, rv, kind) in statics:
            wr.writerow([vid, fa, fb, round(cx, 1), round(cy, 1), round(ru, 1), round(rv, 1), kind, build["build"]])
    if new_scale:
        new_hs = not os.path.exists(hs_path)
        with open(hs_path, "a", newline="", encoding="utf-8") as f:
            wr = csv.writer(f)
            if new_hs:
                wr.writerow(["id", "scale", "build"])
            for vid, sc in sorted(new_scale.items()):
                wr.writerow([vid, sc, build["build"]])
    with open(os.path.join(here, "manual", f"{name}_changed_{build['build']}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(changed) + "\n")
    with open(mark, "w", encoding="utf-8") as f:
        f.write(f"{res.get('saved_at', '')}\tflagged={len(flagged)}\tchanged={len(changed)}\n")
    print(f"  썼다: manual/{base}.csv(+{len(statics)}) · manual/{base}_headscale.csv(+{len(new_scale)}) · manual/{name}_changed_{build['build']}.txt")
    return 3


def selftest(root):
    """가짜 계획·가짜 화면 기록·가짜 결과로 규칙을 시험한다(프레임 없음). 기대와 다르면 AssertionError."""
    if os.listdir(root):
        print("빈 폴더를 주세요")
        return 1
    for d in ("plan/tset", "verify/tset", "grid", "dl", "text_dets/tset" + TEXT_TAG):
        os.makedirs(os.path.join(root, d))
    n, W, H = 100, 1000, 800
    head = (500.0, 200.0, 50.0, 40.0, 0.0, 1.0)
    cand = [[f, 700, 500, 40, 40, 0.45, 2, 0, 0, 0] for f in range(10, 21)] + [[f, 100, 600, 30, 30, 0.4, 2, 0, 0, 0] for f in range(60, 63)] \
        + [[f, 800, 100, 20, 20, 0.4, 2, 0, 0, 2] for f in range(5, 8)]                          # 마지막 묶음은 이미 덮인 것(상태 2) — 열린 목록에 없다
    np.savez_compressed(os.path.join(root, "plan/tset/vA.npz"), n_frames=n, w=W, h=H,
                        frame=np.arange(n, dtype=np.int32), ell=np.asarray([head] * n, dtype=np.float32),
                        src=np.full(n, SRC["K"], dtype=np.int32), dil=np.zeros(n, dtype=np.int32), cand=np.asarray(cand, dtype=np.float32))
    np.savez_compressed(os.path.join(root, "plan/tset/vB.npz"), n_frames=n, w=W, h=H,
                        frame=np.arange(n, dtype=np.int32), ell=np.asarray([head] * n, dtype=np.float32),
                        src=np.full(n, SRC["K"], dtype=np.int32), dil=np.zeros(n, dtype=np.int32), cand=np.zeros((0, 10), dtype=np.float32))
    np.savez_compressed(os.path.join(root, "verify/tset/vA.npz"), frame=np.zeros(0, dtype=np.int32), ell=np.zeros((0, 6), dtype=np.float32),
                        big_frame=np.arange(30, 41, dtype=np.int32), big_ell=np.asarray([(300.0, 300.0, 120.0, 100.0, 0.0, 1.0)] * 11, dtype=np.float32))
    # 글자: 뽑은 프레임 8장 모두에 같은 줄(600,700,160×20) — 프레임 40 의 것이 신뢰도가 가장 높아 대표가 된다
    tdet = np.zeros((8, 14), dtype=np.float32)
    tdet[:, :6] = (600, 700, 160, 20, 0.9, 10)
    tdet[:, 6] = 10
    tdet[3, 4] = 0.95
    np.savez(os.path.join(root, "text_dets/tset" + TEXT_TAG, "vA.npz"), n_frames=n, w=W, h=H, frame=np.asarray([0, 14, 28, 40, 57, 71, 85, 99], np.int32),
             fi=np.arange(8, dtype=np.int32), det=tdet, hsh=np.full(8, 111, np.uint64), full=np.ones(8, np.int8), uniq=8, rc=0, rev=3, err=0, up=1, tile=320, ntile=12, src="masked")
    rows = [(1, 1, "vA", "full", 50, 500.0, 400.0, 0.0, 0),            # 머리 위를 누름 → 머리 키우기
            (2, 1, "vA", "full", 50, 500.0, 400.0, 0.0, 0),            # 구석을 누름 → 고정 타원
            (3, 1, "vA", "head_even", 50, 500.0, 200.0, 110.0, 0),     # 머리 칸 가운데 → 머리 키우기(같은 영상 — 한 단계만)
            (4, 1, "vA", "head_even", 50, 500.0, 200.0, 110.0, 0),     # 머리 칸 구석 → 고정 타원
            (5, 1, "vA", "cand", 15, 720.0, 520.0, 80.0, 0.45),        # 후보 칸 가운데 → 묶음 가림(프레임 8~22)
            (6, 1, "vA", "cand", 61, 115.0, 615.0, 60.0, 0.4),         # 후보 칸 가운데 밖 → 고정 타원 + cand_off
            (7, 1, "vA", "big", 35, 300.0, 300.0, 180.0, 0),           # 큰 검출 칸(어디든) → 묶음 가림(프레임 28~42)
            (8, 2, "vB", "head_best", 10, 500.0, 200.0, 110.0, 0),     # 배율이 이미 2.0 인 영상의 머리 → 고정 타원
            (9, 1, "vA", "text", 40, 680.0, 710.0, 96.0, 8),           # 글자 칸(어디든) → 그 줄을 영상 전체에서(촘촘히 다시 훑은 상자와 합쳐)
            (10, 1, "vA", "full", 50, 500.0, 400.0, 0.0, 0)]           # 전체 화면 칸에서 글자 위를 누름 → 같은 줄(한 번만 가린다)
    with open(os.path.join(root, "grid/tset_cells.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["cell", "row", "id", "kind", "frame", "cx", "cy", "half", "note"])
        wr.writerows(rows)
    with open(os.path.join(root, "grid/tset_build.json"), "w", encoding="utf-8") as f:
        json.dump({"set": "tset", "build": "T1", "rows": 2, "cells": 10}, f)
    os.makedirs(os.path.join(root, "manual"))
    with open(os.path.join(root, "manual/tset_headscale.csv"), "w", encoding="utf-8") as f:
        f.write("id,scale,build\nvB,2.0,T0\n")
    flagged = [[1, 0.5, 0.25], [2, 0.9, 0.9], [3, 0.5, 0.5], [4, 0.02, 0.02], [5, 0.5, 0.5], [6, 0.95, 0.5], [7, 0.1, 0.1], [8, 0.5, 0.5], [99, 0.5, 0.5],
               [9, 0.1, 0.9], [10, 0.68, 0.8875]]

    def save(seen, build="T1", cells=10):
        p = os.path.join(root, "dl", f"m2_eyecheck_tset_{build}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"set": "tset", "build": build, "cells": cells, "rows": 2, "rows_seen": seen, "flagged": flagged, "saved_at": "selftest"}, f)
        return p

    # 촘촘히 다시 훑은 결과(가짜): 눌린 줄과 겹치는 상자 하나(조금 더 넓다) + 먼 상자 하나(합쳐지면 안 된다)
    kw = dict(here=root, downloads=os.path.join(root, "dl"), dense_fn=lambda b, v: ([(590.0, 698.0, 190.0, 24.0), (100.0, 100.0, 50.0, 10.0)], False))
    assert resolve("tset", save([1]), **kw) == 4, "본 줄이 모자라면 4"
    assert resolve("tset", save([1, 2], cells=7), **kw) == 2, "칸 수가 다르면 2"
    assert not os.path.exists(os.path.join(root, "manual/tset.csv")), "거부한 결과로 아무것도 쓰지 않는다"
    save([1, 2])
    assert resolve("tset", None, dry=True, **kw) == 0 and not os.path.exists(os.path.join(root, "manual/tset.csv")), "--dry 는 쓰지 않는다"
    assert resolve("tset", None, **kw) == 3, "가림을 더하면 3"
    with open(os.path.join(root, "manual/tset.csv"), encoding="utf-8") as f:
        m = list(csv.DictReader(f))
    with open(os.path.join(root, "manual/tset_headscale.csv"), encoding="utf-8") as f:
        hs = [(r["id"], float(r["scale"])) for r in csv.DictReader(f)]
    got = sorted((r["id"], r["why"], int(r["frame_a"]), int(r["frame_b"]), float(r["cx"]), float(r["cy"]), float(r["ru"]), float(r["rv"])) for r in m)
    want = sorted([("vA", "full", 0, 99, 900.0, 720.0, 65.0, 52.0),
                   ("vA", "head_even", 0, 99, 394.4, 94.4, 65.0, 52.0),
                   ("vA", "cand", 8, 22, 720.0, 520.0, 26.0, 26.0),
                   ("vA", "cand", 0, 99, 169.0, 615.0, 65.0, 52.0),
                   ("vA", "big", 28, 42, 300.0, 300.0, 120.0, 120.0),
                   ("vB", "head_best", 0, 99, 500.0, 200.0, 65.0, 52.0),
                   ("vA", "text", 0, 99, 685.0, 710.0, 21.0, 138.9)])
    assert got == want, f"가림 줄이 기대와 다르다\n got {got}\nwant {want}"
    assert hs == [("vB", 2.0), ("vA", 1.5)], f"머리 배율이 기대와 다르다 {hs}"
    with open(os.path.join(root, "manual/tset_changed_T1.txt"), encoding="utf-8") as f:
        assert f.read().split() == ["vA", "vB"]
    assert resolve("tset", None, **kw) == 0, "같은 판을 두 번 풀지 않는다"
    with open(os.path.join(root, "manual/tset.csv"), encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 7, "두 번째에는 줄이 늘지 않는다"
    print("selftest: 통과 — 거부 2(본 줄 모자람·판 다름) · --dry · 가림 7줄(글자 1 — 칸 둘을 눌러도 한 줄 · 겹친 상자만 합침) · 머리 배율 1 · 같은 판 다시 풀기 막음")
    return 0


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "--selftest":
        return selftest(a[1])
    dry = "--dry" in a
    a = [x for x in a if x != "--dry"]
    if not a:
        print("사용: m2_grid_resolve.py <set 또는 set_꼬리표> [json 경로] [--dry]   |   m2_grid_resolve.py --selftest <빈 폴더>")
        return 1
    return resolve(a[0], a[1] if len(a) > 1 else None, dry)


if __name__ == "__main__":
    sys.exit(main())
