#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — «가리기 전 확인율»의 속: 머리 자리에서 얼굴이 잡힌 비율이 머리 크기·기울기·영상에 따라 어떻게 갈리나 (2026-11-11 밤). 건수만 낸다.

왜: WLU 는 머리 점 자리의 27% 에서만 두 검출기가 얼굴을 확인했고 67편은 한 번도 못 잡았다. 이것이 «검출기가 못 보는 조건(작다·기울었다)»인지
    «얼굴이 실제로 안 보이는 영상(뒤·옆을 봄 · 데이터셋이 이미 흐림)»인지에 따라 가림 검증(다시 검출)의 뜻이 달라진다.
    → 머리 자리마다 (크기 × 기울기)로 확인율을 내고, 같은 칸의 대조 영상(얼굴이 가려지지 않은 MobiPhysio) 확인율과 나란히 본다.
    얼굴이 실제로 보이는지는 여기서 알 수 없다 — «검출기가 잘 잡는 조건인데도 0 인 영상이 몇인가»까지만 말한다.
읽는 것: plan/<set>/<id>.npz 의 hz(머리 자리마다 조각에서 본 가장 높은 YuNet 점수·Vision 신뢰도) · M1 의 전체 화면 YuNet 기록(load_dets). 프레임은 읽지 않는다.
영상 번호는 찍지 않는다.
실행: ~/pose_models/rtm/bin/python -I m2_conf_diag.py wlu|controls
(옛 m2_verify_diag.py 는 옛 검증 산출 꼴(csv·resid_y)을 읽어 더 돌지 않는다 → _bak_20261111_2140_v31전/ 으로 옮김. 가린 뒤 남은 검출은 m2_resid_diag.py.)
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
import m2_scan                                                        # noqa: E402
from m2_common import ids_of, load_dets                                # noqa: E402
from m2_plan import SRC                                               # noqa: E402

PRM = L.PARAMS
ZOOM_Y = m2_scan.PRM["ZOOM_Y"]
SIZE = ((0, 20, "20 미만"), (20, 40, "20~40"), (40, 80, "40~80"), (80, 160, "80~160"), (160, 1e9, "160 이상"))
TILT = ((0, 20, "0~20°"), (20, 45, "20~45°"), (45, 135, "45~135°"), (135, 181, "135° 이상"))


def sbin(v):
    for lo, hi, nm in SIZE:
        if lo <= v < hi:
            return nm
    return SIZE[-1][2]


def tbin(v):
    for lo, hi, nm in TILT:
        if lo <= v < hi:
            return nm
    return TILT[-1][2]


def main():
    which = sys.argv[1]
    N = collections.Counter()                                         # (크기, 기울기) → 머리 자리 수
    C = collections.Counter()                                         # (크기, 기울기) → 확인된 수
    vids = []
    for vid in ids_of(which):
        p = os.path.join(HERE, "plan", which, vid + ".npz")
        if not os.path.exists(p):
            continue
        z = np.load(p)
        hz = z["hz"]
        k = hz[hz[:, 1] == SRC["K"]] if len(hz) else hz
        if not len(k):
            vids.append(None)
            continue
        size = (k[:, 4] - PRM["ABS_PAD"]) / PRM["RU"]                 # 머리 크기 s(화소) — 타원 세로 반지름에서 되돌림
        tilt = np.array([L.tilt_deg(u, v) for u, v in zip(k[:, 6], k[:, 7])])
        conf = (k[:, 8] >= ZOOM_Y) | (k[:, 9] > 0)
        for s_, t_, c_ in zip(size, tilt, conf):
            key = (sbin(s_), tbin(t_))
            N[key] += 1
            C[key] += int(c_)
        top = np.asarray(load_dets(which, vid)["top"], dtype=np.float64)
        vids.append({
            "n": len(k), "rate": float(conf.mean()), "size": float(np.median(size)), "tilt": float(np.median(tilt)),
            "ybest": float(k[:, 8].max()), "vany": bool((k[:, 9] > 0).any()),
            "m1": bool(len(top) and (top >= 0.6).any()), "m1_frac": float((top >= 0.6).mean()) if len(top) else 0.0,
            "short": int(min(int(z["w"]), int(z["h"]))),
        })
    ok = [v for v in vids if v]
    tot_n, tot_c = sum(N.values()), sum(C.values())
    print(f"== {which}: 영상 {len(vids)}(머리 점 자리가 없는 영상 {len(vids) - len(ok)}) · 머리 점 자리 {tot_n} · 조각에서 얼굴로 확인(YuNet ≥{ZOOM_Y} 또는 Vision) {tot_c} ({100 * tot_c / max(tot_n, 1):.1f}%)")
    print("  [머리 자리 단위] 확인율 = 확인된 자리 ÷ 자리 수 (머리 크기 s 화소 × 머리 축 기울기)")
    print("     크기 \\ 기울기 | " + " | ".join(nm for _, _, nm in TILT) + " | 합")
    for _, _, sn in SIZE:
        cells = []
        for _, _, tn in TILT:
            n, c = N[(sn, tn)], C[(sn, tn)]
            cells.append(f"{c}/{n} ({100 * c / n:.0f}%)" if n else "-")
        n = sum(N[(sn, tn)] for _, _, tn in TILT)
        c = sum(C[(sn, tn)] for _, _, tn in TILT)
        print(f"     {sn} | " + " | ".join(cells) + f" | {c}/{n} ({100 * c / max(n, 1):.0f}%)")
    cells = []
    for _, _, tn in TILT:
        n = sum(N[(sn, tn)] for _, _, sn in SIZE)
        c = sum(C[(sn, tn)] for _, _, sn in SIZE)
        cells.append(f"{c}/{n} ({100 * c / n:.0f}%)" if n else "-")
    print("     합 | " + " | ".join(cells))

    zero = [v for v in ok if v["rate"] == 0]
    low = [v for v in ok if 0 < v["rate"] < 0.5]
    high = [v for v in ok if v["rate"] >= 0.5]
    print(f"  [영상 단위] 확인율 0 인 영상 {len(zero)} · 0 초과 0.5 미만 {len(low)} · 0.5 이상 {len(high)}")

    def dist(sel, fn, names):
        cnt = collections.Counter(fn(v) for v in sel)
        return " · ".join(f"{nm} {cnt[nm]}" for nm in names if cnt[nm]) or "없음"

    for nm, sel in (("확인율 0", zero), ("0 초과 0.5 미만", low), ("0.5 이상", high)):
        if not sel:
            continue
        print(f"     {nm} ({len(sel)}편): 머리 크기(영상 중앙) — {dist(sel, lambda v: sbin(v['size']), [s[2] for s in SIZE])}"
              f" | 기울기(영상 중앙) — {dist(sel, lambda v: tbin(v['tilt']), [t[2] for t in TILT])}"
              f" | 화면 짧은 변 — {dist(sel, lambda v: '360 미만' if v['short'] < 360 else '360~719' if v['short'] < 720 else '720 이상', ['360 미만', '360~719', '720 이상'])}")
        print(f"        M1(원본 전체 화면 YuNet ≥0.6 이 한 프레임이라도): 있음 {sum(v['m1'] for v in sel)} · 없음 {sum(not v['m1'] for v in sel)}"
              f" | 조각에서 본 가장 높은 YuNet 점수 — {dist(sel, lambda v: '0.1 미만' if v['ybest'] < 0.1 else '0.1~0.3' if v['ybest'] < 0.3 else '0.3~0.6' if v['ybest'] < 0.6 else '0.6 이상', ['0.1 미만', '0.1~0.3', '0.3~0.6', '0.6 이상'])}")
    # 검출기가 잘 잡는 조건(크기 40 이상 · 기울기 45° 미만)인데도 0 인 영상
    good = [v for v in ok if v["size"] >= 40 and v["tilt"] < 45]
    gz = [v for v in good if v["rate"] == 0]
    print(f"  [조건이 좋은 영상(머리 크기 중앙 40 이상 · 기울기 중앙 45° 미만)] {len(good)}편 — 확인율 0: {len(gz)} · 0 초과 0.5 미만: {sum(1 for v in good if 0 < v['rate'] < 0.5)}"
          f" · 0.5 이상: {sum(1 for v in good if v['rate'] >= 0.5)}")
    print(f"  [M1 × 조각 확인] M1 있음·조각 0: {sum(1 for v in ok if v['m1'] and v['rate'] == 0)} · M1 있음·조각 있음: {sum(1 for v in ok if v['m1'] and v['rate'] > 0)}"
          f" · M1 없음·조각 0: {sum(1 for v in ok if not v['m1'] and v['rate'] == 0)} · M1 없음·조각 있음: {sum(1 for v in ok if not v['m1'] and v['rate'] > 0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
