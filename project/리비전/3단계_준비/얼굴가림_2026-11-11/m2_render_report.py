#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 렌더 집계(render/<set>/<id>.json)를 모아 찍는다. 실행: python -I m2_render_report.py wlu|controls · 종료 0 = 이상 없음 · 3 = 이상 있음"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    which = sys.argv[1]
    rows = []
    for p in sorted(glob.glob(os.path.join(HERE, "render", which, "*.json"))):
        with open(p, encoding="utf-8") as f:
            rows.append(json.load(f))
    if not rows:
        print("렌더 집계 없음")
        return 2
    bad = {}
    for r in rows:
        if r.get("bad"):
            bad[r["bad"]] = bad.get(r["bad"], 0) + 1
    ok = [r for r in rows if not r.get("bad")]
    fr = sum(r["frames"] for r in ok)
    fm = sum(r["frames_masked"] for r in ok)
    mf = sorted(r["masked_frac"] for r in ok)
    by = sum(r.get("bytes", 0) for r in ok)
    q = lambda p: mf[min(len(mf) - 1, int(p * len(mf)))] if mf else 0.0      # noqa: E731
    print(f"== {which} 렌더: 영상 {len(rows)} · 이상 {sum(bad.values())} {bad if bad else ''} · 프레임 {fr} · 가린 화소가 있는 프레임 {fm} ({100.0 * fm / max(fr, 1):.1f}%)"
          f" · 프레임 수가 원본·계획과 같은 영상 {sum(1 for r in ok if r.get('out_frames') == r['frames'] == r['plan_frames'])}")
    print(f"  가린 화소 비율(영상별): 최소 {mf[0]:.4f} · 중앙 {q(0.5):.4f} · 90% {q(0.9):.4f} · 최대 {mf[-1]:.4f} · 0.05 넘는 영상 {sum(1 for x in mf if x > 0.05)} · 0.10 넘는 영상 {sum(1 for x in mf if x > 0.10)}"
          f" · 전체 크기 {by / 1e6:.0f} MB")
    return 3 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
