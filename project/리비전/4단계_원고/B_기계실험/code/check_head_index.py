# -*- coding: utf-8 -*-
"""가림에 쓰는 머리 점 색인 점검 — 이름 대조 + 기하 검사 + 양성 대조 (담당 B · 2026-11-16).

가림 도구(얼굴가림_2026-11-11/m2_common.py 25–27행 · m2_lib.py head_geom)가 쓰는 halpe26 색인:
  HEAD5 = 0 코 · 1 왼눈 · 2 오른눈 · 3 왼귀 · 4 오른귀 · TOP 17 · NECK 18 · 어깨 5 · 6.
① 이름 대조: 설치된 rtmlib 0.0.16 의 halpe26 정의(visualization/skeleton/halpe26.py)에서 그 색인의 이름을 읽어 맞댄다.
② 기하 검사: 1차 RTMPose-x 모든 프레임 좌표(04_결과/항목지도_2026-09-26/rtmpose_x_all_frames — m2_common 이 가리킨 자리 · 읽기만)에서
   점수 ≥ 0.3 인 프레임마다 «머리 점이 어깨 가운데보다 위» · «정수리가 코보다 위» · «목이 정수리보다 어깨 가운데에 가깝다»의 비율을 센다.
③ 양성 대조: 같은 검사에 틀린 색인(엉덩이 · 무릎 · 발목 11–16 을 «머리»로 · 정수리와 목 맞바꿈)을 넣으면 비율이 무너지는가.
④ 기계 문항이 쓰는 점과의 겹침: 기계 특징(1차 v2)은 halpe26 5–16 / MediaPipe 11–16 · 23–28 만 쓴다 → 머리 점 색인과 겹치는 수.
출력: <out>/점검_머리점_색인.json(수만) · 화면에 요약. 종료 0 = 이름 맞음 · 기하 비율 ≥ 0.95 · 양성 대조가 0.5 아래로 무너짐.
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b_common as BC  # noqa: E402

POSE_DIR = os.path.join(BC.NEW, "04_결과", "항목지도_2026-09-26", "rtmpose_x_all_frames")
IDS = os.path.join(BC.NEW, "04_결과", "항목지도_2026-09-26", "rtmpose_x_all", "_ids_212.txt")
M2_COMMON = os.path.join(BC.NEW, "리비전", "3단계_준비", "얼굴가림_2026-11-11", "m2_common.py")
TAU = 0.3


def m2_indices():
    s = open(M2_COMMON, encoding="utf-8").read()
    head5 = tuple(int(x) for x in re.search(r"HEAD5\s*=\s*\(([^)]*)\)", s).group(1).split(","))
    top, neck = (int(x) for x in re.search(r"TOP,\s*NECK\s*=\s*(\d+),\s*(\d+)", s).groups())
    lsh, rsh = (int(x) for x in re.search(r"L_SH,\s*R_SH\s*=\s*(\d+),\s*(\d+)", s).groups())
    return head5, top, neck, lsh, rsh


def halpe_names():
    import rtmlib
    p = os.path.join(os.path.dirname(rtmlib.__file__), "visualization", "skeleton", "halpe26.py")
    s = open(p, encoding="utf-8").read()
    return {int(i): n for n, i in re.findall(r"name='(\w+)',\s*id=(\d+)", s)}, getattr(rtmlib, "__version__", "?")


def geom(head, top, neck, lsh, rsh, step=3):
    vids = [l.strip() for l in open(IDS, encoding="utf-8") if l.strip()]
    above = above_n = topnose = topnose_n = neckclose = neckclose_n = 0
    nvid = 0
    for v in vids:
        p = os.path.join(POSE_DIR, v + ".json")
        if not os.path.exists(p):
            continue
        nvid += 1
        fr = json.load(open(p, encoding="utf-8"))["frames"]
        for f in fr[::step]:
            if "kp" not in f:
                continue
            kp = np.asarray(f["kp"], float)
            sc = np.asarray(f["score"], float)
            if sc[lsh] < TAU or sc[rsh] < TAU:
                continue
            shm = (kp[lsh] + kp[rsh]) / 2
            for i in head:
                if sc[i] >= TAU:
                    above_n += 1
                    above += int(kp[i][1] < shm[1])
            if sc[top] >= TAU and sc[0] >= TAU:
                topnose_n += 1
                topnose += int(kp[top][1] < kp[0][1])
            if sc[top] >= TAU and sc[neck] >= TAU:
                neckclose_n += 1
                neckclose += int(np.linalg.norm(kp[neck] - shm) < np.linalg.norm(kp[top] - shm))
    r = lambda a, b: (round(a / b, 4) if b else None)  # noqa: E731
    return {"videos": nvid, "head_above_shoulders": r(above, above_n), "n_head_points": above_n,
            "top_above_nose": r(topnose, topnose_n), "n_top_nose": topnose_n,
            "neck_closer_to_shoulders_than_top": r(neckclose, neckclose_n), "n_top_neck": neckclose_n}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--step", type=int, default=3)
    a = ap.parse_args()
    head, top, neck, lsh, rsh = m2_indices()
    names, ver = halpe_names()
    want = {0: "nose", 1: "left_eye", 2: "right_eye", 3: "left_ear", 4: "right_ear", 17: "head", 18: "neck",
            5: "left_shoulder", 6: "right_shoulder"}
    got = {i: names.get(i) for i in list(head) + [top, neck, lsh, rsh]}
    name_ok = all(got[i] == want[i] for i in got) and set(head) == {0, 1, 2, 3, 4}
    g = geom(head, top, neck, lsh, rsh, a.step)
    pc_lower = geom((11, 12, 13, 14, 15, 16), top, neck, lsh, rsh, a.step * 3)
    pc_swap = geom(head, neck, top, lsh, rsh, a.step * 3)
    machine_rtm = set(range(5, 17))
    overlap = sorted(machine_rtm & (set(head) | {top, neck}))
    res = {"rtmlib": ver, "indices": {"HEAD5": list(head), "TOP": top, "NECK": neck, "L_SH": lsh, "R_SH": rsh},
           "names": {str(k): v for k, v in got.items()}, "names_ok": name_ok, "geometry": g,
           "positive_control_lower_body_as_head": pc_lower["head_above_shoulders"],
           "positive_control_top_neck_swapped": {"top_above_nose": pc_swap["top_above_nose"],
                                                 "neck_closer": pc_swap["neck_closer_to_shoulders_than_top"]},
           "machine_feature_indices_halpe26": "5-16", "overlap_with_head_indices": overlap}
    ok = (name_ok and g["head_above_shoulders"] >= 0.95 and g["top_above_nose"] >= 0.95
          and g["neck_closer_to_shoulders_than_top"] >= 0.95 and pc_lower["head_above_shoulders"] < 0.5
          and pc_swap["neck_closer_to_shoulders_than_top"] < 0.5 and not overlap)
    res["pass"] = ok
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, "점검_머리점_색인.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ("names_ok", "geometry", "positive_control_lower_body_as_head",
                                          "positive_control_top_neck_swapped", "overlap_with_head_indices", "pass")}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
