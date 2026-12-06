#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 가림 계획의 영상별 집계(plan/<set>/<id>.json)를 모아 찍는다. 실행: python -I m2_plan_report.py wlu|controls"""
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
    for p in sorted(glob.glob(os.path.join(HERE, "plan", which, "*.json"))):
        with open(p, encoding="utf-8") as f:
            rows.append(json.load(f))
    if not rows:
        print("계획 집계 없음")
        return 2
    S = lambda k: sum(int(r.get(k, 0)) for r in rows)             # noqa: E731
    C = lambda fn: sum(1 for r in rows if fn(r))                  # noqa: E731
    F = S("frames")
    print(f"== {which}: 영상 {len(rows)} · 프레임 {F} · 사람이 있는 프레임 {S('person_frames')}")
    print(f"  가림이 하나라도 있는 프레임 {S('masked_frames')} ({100.0 * S('masked_frames') / F:.1f}%) · 사람은 있는데 가림이 없는 프레임 {S('person_no_mask')}"
          f"(그런 프레임이 있는 영상 {C(lambda r: int(r['person_no_mask']) > 0)} · 전 프레임이 그런 영상 {C(lambda r: int(r['person_no_mask']) == int(r['frames']))})")
    print(f"  사람 관측 {S('obs')} · 머리 자리 잡힘 {S('located')} · 머리도 어깨도 없음 {S('no_head_no_sh')} · 줄기 {S('tracks')}(영상당 최대 {max(int(r['tracks']) for r in rows)})")
    print(f"  타원 수(번지기 전): 머리 점 K {S('K')} · 이음 I {S('I')} · 처음·끝 H {S('H')} · 어깨 위 S {S('S')}(영상 {C(lambda r: int(r['S']) > 0)})"
          f" · 전체 화면 YuNet 높은 점수 Y {S('Y')} · 머리 안 낮은 점수 y {S('y')} · 전체 화면 Vision V {S('V')}")
    print(f"     머리 자리 조각에서 본 얼굴 z {S('z')}(머리보다 크고 치우쳐 안 가린 것 {S('z_big_skip')}) · 확인된 후보 상자 Z {S('Z')} · 후보 조각에서 강하게 잡혀 가린 얼굴 {S('Zdet')}(크기·자리 때문에 안 가린 것 {S('zdet_skip')})"
          f" · 사람 상자 밖의 작은 낮은 점수 o {S('o')}(영상 {C(lambda r: int(r.get('o', 0)) > 0)} · 팔다리 점을 덮어 후보로 넘긴 것 {S('o_on_joint')})"
          f" · 같은 자리 채움 f {S('f')}(사람 상자 안이라 건너뜀 {S('f_skip')}) · 검증이 돌려준 C {S('C')}(영상 {C(lambda r: int(r.get('C', 0)) > 0)}) · 눈 확인으로 더한 M {S('M')}")
    print(f"  끊긴 구간(이음): ≤5프레임 {S('gap_le5')} · 6~30 {S('gap_6_30')} · 31~100 {S('gap_31_100')} · >100 {S('gap_gt100')} · 크기를 어림한 타원 {S('size_fallback')}")
    print(f"  전체 화면 Vision 검출의 자리: 머리 {S('v_head')}(그 가운데 머리보다 크고 치우쳐 안 가린 것 {S('v_headbig')}) · 사람 상자 밖 {S('v_out')} · 몸 위 {S('v_body')}")
    print(f"  [가리기 전 원본 · 머리 자리를 바로 세워 키운 조각] 본 조각 {S('looks')} · 얼굴로 확인(YuNet ≥0.6 또는 Vision): 머리 점 자리 {pct(S('zconf_K'), S('heads_K'))}"
          f" · 이음·어깨 위 등 {pct(S('zconf_other'), S('heads_other'))} · 크기·자리 관문(head_fit)을 지나 가림에 더해진 검출(0.3 이상 포함)이 있는 자리: {pct(S('zany_K'), S('heads_K'))} · {pct(S('zany_other'), S('heads_other'))}"
          f" — 앞의 «확인»은 관문과 무관하게 센다(크고 치우친 검출도 «그 자리에 얼굴이 잡혔다»는 증거라서)")
    rk = sorted(int(r["zconf_K"]) / int(r["heads_K"]) for r in rows if int(r.get("heads_K", 0)) > 0)
    if rk:
        print(f"     영상별 확인율(머리 점 자리): 최소 {rk[0]:.3f} · 25% {rk[len(rk) // 4]:.3f} · 중앙 {rk[len(rk) // 2]:.3f} · 75% {rk[(3 * len(rk)) // 4]:.3f} · 최대 {rk[-1]:.3f}"
              f" · 0 인 영상 {sum(1 for x in rk if x == 0)} · 0.5 미만 {sum(1 for x in rk if x < 0.5)} · 0.9 이상 {sum(1 for x in rk if x >= 0.9)}")
    print(f"  후보(자동으로 가리지 않고 키운 조각으로 가른다) {S('cand')} = 몸 위 {S('cand_body')} · 머리 근처인데 머리보다 큰 것 {S('cand_headbig')} · 사람 상자 밖의 큰 것 {S('cand_outbig')}"
          f" → 같은 자리·같은 크기로 다시 잡혀 가림 {S('cand_conf')} · 확인 안 됨: 몸 위 {S('unconf_body')}(원래 점수 ≥0.6 {S('unconf_body_hi')}) · 머리보다 큰 것 {S('unconf_headbig')} · 밖의 큰 것 {S('unconf_outbig')}")
    print(f"     확인 안 된 후보 가운데 이미 다른 가림에 덮인 것 {S('unconf_covered')} · 머리 근처의 큰 검출이라 가리지 않고 머리 칸으로 보이는 것 {S('unconf_headbig_open')}"
          f"(영상 {C(lambda r: int(r.get('unconf_headbig_open', 0)) > 0)}) · 열려 있는 것(눈 확인 목록) {S('unconf_open')}(원래 점수 ≥0.6 {S('unconf_open_hi')})"
          f" · 열린 후보가 있는 영상 {C(lambda r: int(r.get('unconf_open', 0)) > 0)}")
    am = sorted(float(r["area_med"]) for r in rows)
    print(f"  가림 넓이 ÷ 화면(겹침을 겹쳐 센 어림 · 영상별 중앙값): 중앙 {am[len(am) // 2]:.4f} · 최대 {am[-1]:.4f} — 실제 값은 렌더의 masked_frac")
    return 0


if __name__ == "__main__":
    sys.exit(main())
