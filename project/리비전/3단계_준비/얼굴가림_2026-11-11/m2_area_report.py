#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 가림 넓이의 속: 어느 출처(규칙)가 화면을 얼마나 덮나 (2026-11-11 밤). 계획(npz)만 읽는다 — 프레임은 읽지 않는다. 건수·비율만 낸다.

왜: 대조 15편 첫 바퀴에서 2편의 가린 화소 비율이 0.23~0.25 였다(나머지는 0.007~0.03). 평가에 쓸 사본에서 화면의 1/4 이 검정이면 안 된다
    → 어느 출처가 넓이를 만들었는지 영상별로 가른다(영상 번호 없이 · 넓이 큰 순서의 줄 번호만).
방법: 프레임을 1/4 크기 격자로 줄여 출처 묶음별 타원을 그려 넣고 화소 비율을 센다(겹침은 한 번만).
   머리 묶음 = K I H S Y y V z Z C M (사람 머리·확인된 얼굴) · 밖 묶음 = o(사람 상자 밖 낮은 점수) · 채움 = f(같은 자리 채움)
실행: ~/pose_models/rtm/bin/python -I m2_area_report.py wlu|controls [--top N]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                    # noqa: E402

from m2_common import ids_of                          # noqa: E402
from m2_plan import SRC                               # noqa: E402
from m2_render import draw                            # noqa: E402

SC = 0.25
NAME = {v: k for k, v in SRC.items()}
GROUPS = {"head": [k for k in SRC if k not in ("o", "f")], "o": ["o"], "f": ["f"]}


def one(which, vid):
    p = os.path.join(HERE, "plan", which, vid + ".npz")
    if not os.path.exists(p):
        return None
    z = np.load(p)
    n, W, H = int(z["n_frames"]), int(z["w"]), int(z["h"])
    w, h = max(1, int(round(W * SC))), max(1, int(round(H * SC)))
    fr, ell, src = z["frame"], z["ell"], z["src"]
    order = np.argsort(fr, kind="stable")
    fr, ell, src = fr[order], ell[order], src[order]
    cut = np.searchsorted(fr, np.arange(n + 1))
    gid = {SRC[k]: g for g, ks in GROUPS.items() for k in ks}
    tot = {"all": 0, "head": 0, "o": 0, "f": 0, "o_extra": 0, "f_extra": 0}
    cnt = {k: 0 for k in SRC}
    big = 0                                           # 한 프레임에서 0.10 넘게 가린 프레임 수
    m = {g: np.zeros((h, w), dtype=np.uint8) for g in GROUPS}
    for j in range(n):
        a, b = cut[j], cut[j + 1]
        for g in m:
            m[g][:] = 0
        for i in range(a, b):
            e = ell[i]
            s = int(src[i])
            cnt[NAME[s]] += 1
            draw(m[gid[s]], (float(e[0]) * SC, float(e[1]) * SC, float(e[2]) * SC, float(e[3]) * SC, float(e[4]), float(e[5])))
        hd, mo, mf = m["head"] > 0, m["o"] > 0, m["f"] > 0
        al = hd | mo | mf
        tot["all"] += int(al.sum())
        tot["head"] += int(hd.sum())
        tot["o"] += int(mo.sum())
        tot["f"] += int(mf.sum())
        tot["o_extra"] += int((mo & ~hd).sum())
        tot["f_extra"] += int((mf & ~hd & ~mo).sum())
        if al.mean() > 0.10:
            big += 1
    den = float(n * w * h)
    out = {k: v / den for k, v in tot.items()}
    out.update(n=n, size=f"{W}x{H}", big=big, cnt=cnt)
    # 채움 f 의 타원 크기(세로 반지름 ÷ 화면 높이)
    fe = ell[src == SRC["f"]]
    oe = ell[src == SRC["o"]]
    out["f_r_med"] = float(np.median(fe[:, 2]) / H) if len(fe) else float("nan")
    out["f_r_max"] = float(np.max(fe[:, 2]) / H) if len(fe) else float("nan")
    out["o_r_med"] = float(np.median(oe[:, 2]) / H) if len(oe) else float("nan")
    out["o_r_max"] = float(np.max(oe[:, 2]) / H) if len(oe) else float("nan")
    return out


def main():
    a = sys.argv[1:]
    top = 12
    if "--top" in a:
        i = a.index("--top")
        top = int(a[i + 1])
        a = a[:i] + a[i + 2:]
    which = a[0]
    rows = [r for r in (one(which, v) for v in ids_of(which)) if r is not None]
    rows.sort(key=lambda r: -r["all"])
    print(f"== {which}: 영상 {len(rows)} — 가림 넓이 ÷ 화면(겹침은 한 번만 · 1/4 격자 어림) · 넓이 큰 순서(영상 번호 없이)")
    print("   줄 | 전체 | 머리 묶음 | 밖 o | 채움 f | o 가 더한 넓이 | f 가 더한 넓이 | 0.10 넘는 프레임/전체 | o 타원 수 · f 타원 수 | o 세로반÷높이(중앙·최대) | f 세로반÷높이(중앙·최대) | 화면")
    for i, r in enumerate(rows[:top], 1):
        print(f"   {i:>2} | {r['all']:.4f} | {r['head']:.4f} | {r['o']:.4f} | {r['f']:.4f} | {r['o_extra']:.4f} | {r['f_extra']:.4f} | {r['big']}/{r['n']} | "
              f"{r['cnt']['o']} · {r['cnt']['f']} | {r['o_r_med']:.3f}·{r['o_r_max']:.3f} | {r['f_r_med']:.3f}·{r['f_r_max']:.3f} | {r['size']}")
    al = np.array([r["all"] for r in rows])
    hd = np.array([r["head"] for r in rows])
    ex = np.array([r["o_extra"] + r["f_extra"] for r in rows])
    q = lambda v: " · ".join(f"{p}% {np.percentile(v, p):.4f}" for p in (0, 25, 50, 75, 90, 100))       # noqa: E731
    print(f"  전체: {q(al)}")
    print(f"  머리 묶음만: {q(hd)}")
    print(f"  밖·채움이 더한 넓이: {q(ex)} · 0.01 넘는 영상 {int((ex > 0.01).sum())} · 0.05 넘는 영상 {int((ex > 0.05).sum())}")
    print(f"  전체 0.05 넘는 영상 {int((al > 0.05).sum())} · 0.10 넘는 영상 {int((al > 0.10).sum())} · 머리 묶음만으로 0.05 넘는 영상 {int((hd > 0.05).sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
