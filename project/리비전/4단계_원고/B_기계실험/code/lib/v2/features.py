# 판정 규칙 v2 — 특징 추출. 정의는 사전고정.md 를 따른다.
# 이 파일의 계산을 브라우저(시스템/index.html)로 한 줄씩 옮긴 뒤, 212편에서 두 결과가
# 같은지 대조한다(parity). 그래서 numpy 의 편의 함수 대신 JS 로 옮기기 쉬운 형태로 쓴다.
import json, math
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
# 공통 정의는 common.py 하나에만 있다. 아래 이름들은 기존 스크립트(FT.pq, FT.dist, FT.LSH …)가
# 계속 돌도록 다시 내보내는 것이다. 2026-09-25 전수검토 L2-01·L2-05 — common.py 머리말 참조.
from common import (LSH, RSH, LEL, REL, LWR, RWR, LHIP, RHIP, LKN, RKN, LAN, RAN,
                    pq, median, mid, dist, box, thigh_elev3d)

TRAVEL_FLOOR = 0.5   # 사전고정.md 변경 이력 1 참조


def load(path):
    d = json.load(open(path))
    if "err" in d or not d.get("rawLM"):
        return None
    ar = d["aspect"]
    frames = []
    for f in d["rawLM"]:
        pts = [(q[0] * ar, q[1], q[2]) for q in f["p"]]   # 3D 덤프는 z 가 붙어 4개다
        frames.append((f["t"], pts))
    return d, frames


def deswap(frames, ex):
    """호환용 얇은 포장 — 구현은 common.deswap 하나뿐이다.
    최신모델 진단 스크립트들(mp_heavy/analyze.py, motionbert trace.py 등)이 FT.deswap(fr, ex) 를 부른다.
    2026-09-25 까지 여기 있던 구현은 좌↔우가 아니라 팔꿈치↔손목(무릎↔발목)을 비교했다(전수검토 L2-01).
    옛 구현: _수정전_2026-09-25/features.py:45-62."""
    return C.deswap(frames, ex)[0]


def smooth(xs):
    """3점 중앙값 → 3점 평균. 양 끝은 그대로."""
    n = len(xs)
    if n < 3:
        return list(xs)
    m = [xs[0]] + [sorted(xs[i - 1:i + 2])[1] for i in range(1, n - 1)] + [xs[-1]]
    return [m[0]] + [(m[i - 1] + m[i] + m[i + 1]) / 3 for i in range(1, n - 1)] + [m[-1]]


def features(path):
    got = load(path)
    if not got:
        return None
    d, frames = got
    ex = d["ex"]
    if len(frames) < 5:
        return None
    frames = C.deswap(frames, ex)[0]      # 사전고정 «전처리 3» — common.py
    TL = median([dist(mid(p[LSH], p[RSH]), mid(p[LHIP], p[RHIP])) for _, p in frames])
    if not TL or TL < 1e-4:
        return None

    tip = (LWR, RWR) if ex == "arm" else (LAN, RAN)
    ref = (LSH, RSH) if ex == "arm" else (LHIP, RHIP)

    # 활동측 — 끝점이 기준점 대비 더 크게 움직인 쪽
    amps = []
    for s in (0, 1):
        xs = [(p[tip[s]][0] - p[ref[s]][0]) / TL for _, p in frames]
        ys = [(p[tip[s]][1] - p[ref[s]][1]) / TL for _, p in frames]
        amps.append(box(xs, ys))
    s = 0 if amps[0] >= amps[1] else 1

    T = [t for t, _ in frames]
    X = smooth([(p[tip[s]][0] - p[ref[s]][0]) / TL for _, p in frames])
    Y = smooth([(p[tip[s]][1] - p[ref[s]][1]) / TL for _, p in frames])
    travel = amps[s]

    # 속도 (중앙차분, TL/초)
    up, down = [], []
    for i in range(1, len(T) - 1):
        dt = T[i + 1] - T[i - 1]
        if dt <= 0:
            continue
        vx = (X[i + 1] - X[i - 1]) / dt
        vy = (Y[i + 1] - Y[i - 1]) / dt
        sp = math.hypot(vx, vy)
        (up if vy < 0 else down).append(sp)
    # 분모 하한 0.5 TL — 거의 안 움직인 영상에서 비율이 발산한다(스모크 테스트: 62.3, 11.6).
    # 0.5 는 게이트(0.20)보다 커서 발산을 막고, 정상 이동폭(팔 중앙 3.3·무릎 중앙 1.3,
    # 무릎 p25 0.77 — 2026-09-24 분포)보다 작아 대부분 영상의 값은 바꾸지 않는다.
    den = max(travel, TRAVEL_FLOOR)
    upN = (pq(up, .95) / den) if up else 0.0
    downN = (pq(down, .95) / den) if down else 0.0

    f = dict(id=d["id"], ex=ex, TL=TL, side="LR"[s], travel=travel, upN=upN, downN=downN,
             n=len(frames), detRate=d["quality"]["detRate"], gate=d["quality"]["gatePassed"])

    if ex == "knee":
        kn = (LKN, RKN)[s]
        hp = (LHIP, RHIP)[s]
        rel = [(p[kn][1] - p[hp][1]) / TL for _, p in frames]
        f["kneeRise"] = pq(rel, .75) - pq(rel, .05)
    else:
        # 평면 변화 — 올림 경로와 내림 경로의 같은 높이에서의 가로 차이
        top = min(range(len(Y)), key=lambda i: Y[i])       # 가장 높이 올라간 프레임
        asc = [(Y[i], X[i]) for i in range(0, top + 1)]
        dsc = [(Y[i], X[i]) for i in range(top, len(Y))]
        gaps = []
        if len(asc) >= 3 and len(dsc) >= 3:
            lo = max(min(y for y, _ in asc), min(y for y, _ in dsc))
            hi = min(max(y for y, _ in asc), max(y for y, _ in dsc))
            b = lo
            while b < hi:
                a_ = [x for y, x in asc if b <= y < b + 0.1]
                d_ = [x for y, x in dsc if b <= y < b + 0.1]
                if a_ and d_:
                    gaps.append(abs(median(a_) - median(d_)))
                b += 0.1
        f["pathGap"] = median(gaps) if gaps else 0.0
    return f
