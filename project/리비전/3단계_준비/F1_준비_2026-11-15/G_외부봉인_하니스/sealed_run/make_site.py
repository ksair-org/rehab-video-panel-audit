#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""배포 페이지의 하니스 사본을 만든다 — 원본(02_하니스/시스템/index.html)은 고치지 않는다(1차 사전고정 목록 안).

바꾸는 것은 세 줄뿐이고, 판정 코드(각도 · 게이트 · 판정)는 한 글자도 바꾸지 않는다. 각 패턴이 원본에 정확히 한 번 있는지 단언한다.
  E1 __resetLM : `TS=0;` → `if(!window.__GLOBAL_TS) TS=0;`   — 전역 단조증가 타임스탬프(New/[file name withheld] · 하니스 README ③).
                 하니스는 __GLOBAL_TS=true 로 켜서 영상이 바뀌어도 TS 를 0 으로 돌리지 않는다(landmarker 는 영상마다 새로 만든다).
  E2 init      : `runningMode:"VIDEO"` → `runningMode:(window.__MODE||"VIDEO")`   — F-i(IMAGE ↔ VIDEO) 스위치. 기본값은 VIDEO 그대로.
  E3 analyse   : `const r = lm.detectForVideo(v, TS);` → IMAGE 면 `lm.detect(v)` · 그리고 계측: 쓴 TS 기록 · 모든 사람(최대 3)의
                 33점 원 좌표(x, y, z, visibility, presence)와 월드 좌표를 반올림 없이 window.__dumpAll 에 넣는다(공통 사람 선택 규칙 · F-h2 에 쓴다).
                 원래의 rawLM(첫째 사람 12점 · 4자리 반올림)은 그대로 남는다.
쓰는 법: python3 make_site.py <원본 index.html> <출력 index.html>   → 원본 · 사본 sha256 과 바뀐 줄 수를 찍는다.
"""
import hashlib
import sys

SRC_SHA_EXPECTED = "6e2822c2a292ae6d90897b0e4a98e6c1ae8acdd02bd87f8ee2a376c60e6e4398"   # 2026-11-14 잰 배포 페이지 지문

EDITS = [
    ("E1",
     "window.__resetLM = async () => { if(lm){ try{ lm.close(); }catch(e){} lm=null; } TS=0; await init(); };",
     "window.__resetLM = async () => { if(lm){ try{ lm.close(); }catch(e){} lm=null; } if(!window.__GLOBAL_TS) TS=0; await init(); };"),
    ("E2",
     'runningMode:"VIDEO", numPoses:3 });',
     'runningMode:(window.__MODE||"VIDEO"), numPoses:3 });'),
    ("E3",
     "const r = lm.detectForVideo(v, TS);",
     "const r = (window.__MODE===\"IMAGE\") ? lm.detect(v) : lm.detectForVideo(v, TS); "
     "if(window.__tsLog) window.__tsLog.push(TS); "
     "if(window.__dumpAll) window.__dumpAll.push({t:t, ts:TS, "
     "poses:(r.landmarks||[]).map(k=>k.map(p=>[p.x,p.y,p.z,(p.visibility??null),(p.presence??null)])), "
     "world:(r.worldLandmarks||[]).map(k=>k.map(p=>[p.x,p.y,p.z]))});"),
]


def main():
    src, dst = sys.argv[1], sys.argv[2]
    raw = open(src, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != SRC_SHA_EXPECTED:
        print(f"⛔ 원본 지문이 다르다: {sha[:16]} ≠ {SRC_SHA_EXPECTED[:16]} — 배포 페이지가 바뀌었다. 멈춘다.")
        sys.exit(2)
    txt = raw.decode("utf-8")
    for name, a, b in EDITS:
        n = txt.count(a)
        if n != 1:
            print(f"⛔ {name}: 패턴이 {n}번 나온다(1 이어야) — 멈춘다")
            sys.exit(2)
        txt = txt.replace(a, b)
    out = txt.encode("utf-8")
    open(dst, "wb").write(out)
    a_lines = raw.decode("utf-8").splitlines()
    b_lines = txt.splitlines()
    changed = sum(1 for x, y in zip(a_lines, b_lines) if x != y)
    print(f"원본 {sha[:16]} ({len(a_lines)}줄) → 사본 {hashlib.sha256(out).hexdigest()[:16]} ({len(b_lines)}줄) · 바뀐 줄 {changed}")
    if len(a_lines) != len(b_lines) or changed != len(EDITS):
        print("⛔ 바뀐 줄 수가 편집 수와 다르다")
        sys.exit(2)


if __name__ == "__main__":
    main()
