#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 검증 집계(verify/<set>/<id>.json)를 모아 판정을 찍는다. 실행: python -I m2_verify_report.py wlu|controls
종료: 0 = 통과(더 가릴 자리 0 · 검정이 아닌 가림 프레임 0) · 3 = 더 가릴 자리가 있다(m2_close → 한 바퀴 더) · 4 = 가린 자리가 검정이 아닌 프레임이 있다(렌더 이상) · 2 = 결과가 없다"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def pct(a, b):
    return f"{a}/{b} ({100.0 * a / b:.1f}%)" if b else f"{a}/0"


def main():
    which = sys.argv[1]
    rows = []
    for p in sorted(glob.glob(os.path.join(HERE, "verify", which, "*.json"))):
        with open(p, encoding="utf-8") as f:
            rows.append(json.load(f))
    if not rows:
        print("검증 결과 없음")
        return 2
    S = lambda k: sum(int(r.get(k, 0)) for r in rows)             # noqa: E731
    C = lambda fn: sum(1 for r in rows if fn(r))                  # noqa: E731
    print(f"== {which} 검증(가린 사본): 영상 {len(rows)} · 프레임 {S('frames')} · 머리 자리 {S('heads')}(머리 점 K {S('heads_K')})")
    worst = max(float(r.get("black_worst", 0.0)) for r in rows)
    print(f"  [V0 화소] 가림이 있는 프레임 {S('black_frames')} · 가린 자리(가장자리 2화소 안쪽) 화소 {S('black_px')} 가운데 검정이 아닌 화소 {S('black_bright')}"
          f" · 검정이 아닌 화소가 1% 넘는 프레임 {S('black_bad')}(영상 {C(lambda r: int(r.get('black_bad', 0)) > 0)}) · 프레임별 최댓값 {worst:.5f}")
    print("  [V2 머리 자리 · 바로 세워 키운 조각]")
    print(f"     강함 — YuNet ≥0.6: 얼굴 점이 가림 밖 {S('zy_hi_leak')} · 모두 가림 안 {S('zy_hi_on')} | Vision: 덮임 모자람 {S('zv_leak')} · 덮임 {S('zv_on')}"
          f"   ‖   약함 — YuNet 0.3~0.6: 밖 {S('zy_lo_leak')} · 안 {S('zy_lo_on')}")
    print("  [V1 전체 화면]")
    for t, name in (("hi", "YuNet ≥0.6"), ("lo", "YuNet 0.3~0.6")):
        print(f"     {name}: 머리 근처 — 얼굴 점이 가림 밖 {S(f'fy_{t}_head_leak')} · 안 {S(f'fy_{t}_head_on')} | 다른 가림 위 — 밖 {S(f'fy_{t}_mask_leak')} · 안 {S(f'fy_{t}_mask_on')}"
              f" | 사람 상자 밖 {S(f'fy_{t}_out')} | 몸 위(계획의 후보) {S(f'fy_{t}_body')}")
    print("     Vision: " + " | ".join(f"{nm} — 덮임 모자람 {S(f'fv_{p}_leak')} · 덮임 {S(f'fv_{p}_on')}"
                                       for p, nm in (("head", "머리 근처"), ("mask", "다른 가림 위"), ("out", "사람 상자 밖"), ("body", "몸 위"))))
    print(f"  강한 검출의 샘 꼴(머리 근처) {S('strong_head_leak')}건 — 머리 자리 {S('leak_heads')}곳 · 프레임 {S('leak_frames')} · 그런 영상 {C(lambda r: int(r.get('strong_head_leak', 0)) > 0)}")
    print(f"  약한 검출(머리 근처·다른 가림 위 — 세기만 한다) {S('weak_head')}건 · 그 가운데 얼굴 점이 가림 밖 {S('weak_head_leak')} · 그런 영상 {C(lambda r: int(r.get('weak_head', 0)) > 0)}")
    print(f"  검출이 하나라도 남은 프레임 {S('resid_frames')} · 계획에서 열려 있는 후보(눈 확인 목록) {S('open_cand')}")
    print(f"  [V4 참고] 귀 점이 가림 밖 {pct(S('ear_out'), S('ear_n'))} · 가림에 덮인 점: 어깨 {pct(S('sh_in'), S('sh_n'))} · 팔꿈치 {pct(S('el_in'), S('el_n'))}"
          f" · 손목 {pct(S('wr_in'), S('wr_n'))} · 무릎 {pct(S('kn_in'), S('kn_n'))} · 발목 {pct(S('an_in'), S('an_n'))}")
    add = S("add")
    add_v = C(lambda r: int(r.get("add", 0)) > 0)
    print(f"  더 가릴 자리 {add}곳(영상 {add_v}) = 강한 검출의 샘 꼴 {S('add_strong')} + 사람 상자 밖의 작은 검출 {S('add_out')}"
          f" · 큰 잔여(가리지 않고 눈 확인 목록으로) {S('big')}곳(영상 {C(lambda r: int(r.get('big', 0)) > 0)}) = 강한 {S('big_strong')} + 밖 {S('big_out')}")
    bad = S("black_bad")
    if bad:
        print(f"  판정: 렌더 이상 — 가린 자리가 검정이 아닌 프레임 {bad}")
        return 4
    print("  판정: " + ("통과 — 더 가릴 자리 0" if add == 0 else f"더 가릴 자리 {add}곳(영상 {add_v}) — m2_close 뒤 한 바퀴 더"))
    return 0 if add == 0 else 3


if __name__ == "__main__":
    sys.exit(main())
