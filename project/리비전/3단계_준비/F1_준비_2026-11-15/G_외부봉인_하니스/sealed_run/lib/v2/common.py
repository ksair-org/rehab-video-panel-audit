# 판정 규칙 v2 — 공통 함수. 정의는 사전고정.md 를 따른다.
#
# 좌우 뒤바뀜 제거(deswap)·백분위(pq)·3D 허벅지 거상각은 **여기 하나만** 둔다.
# features.py · explore_3d.py · eval_model.py 가 이것을 쓴다. 파일마다 복사하지 않는다.
#
# 왜 이 파일이 생겼나 (2026-09-25, 전수검토 L2-01 · 보고서 §3 #3)
#   deswap 이 세 파일(features.py:56 · explore_3d.py:35 · eval_model.py:69)에 복사돼 있었고,
#   세 사본 모두 «좌우 통째로 교환» 비용을 좌↔우가 아니라 **팔꿈치↔손목(무릎↔발목)** 으로 계산했다.
#   사전고정 «전처리 3» 이 구현되지 않은 채로 v2 결과가 나갔다. 옛 사본은
#   `_수정전_2026-09-25/` 와 `test_common.py` 의 `_old_deswap` 에 그대로 남겨 두었다.
#   합성 단위시험(test_common.py)이 옛 코드에서 실패하고 이 코드에서 통과함을 보인다.
import math

# rawLM.p 의 순서 — 시스템의 LMK = [11,12,13,14,15,16,23,24,25,26,27,28]
LSH, RSH, LEL, REL, LWR, RWR, LHIP, RHIP, LKN, RKN, LAN, RAN = range(12)

# «좌우 통째로 교환» 때 맞바꾸는 쌍 — 12점 전부
LR_PAIRS = ((LSH, RSH), (LEL, REL), (LWR, RWR), (LHIP, RHIP), (LKN, RKN), (LAN, RAN))

# 교환 여부를 정하는 끝점 — 사전고정 «전처리 3»: 팔 = 팔꿈치·손목, 무릎 = 무릎·발목.
# (근위 L, 근위 R, 원위 L, 원위 R)
DESWAP_KEYS = {"arm": (LEL, REL, LWR, RWR), "knee": (LKN, RKN, LAN, RAN)}


def pq(a, q):
    """백분위 — 시스템(02_하니스/시스템/index.html:194-195)의 pq() 와 같은 정의.

    인덱스 = JS `Math.round(q*(n-1))`. JS 의 Math.round 는 .5 를 +∞ 쪽으로 올린다 → floor(x + 0.5).
    2026-09-25 까지는 Python `round()` 였다. 그것은 은행가 반올림(.5 를 짝수 쪽으로)이라
    q*(n-1) 이 x.5 일 때 JS 와 다른 원소를 골랐다(전수검토 L2-05). 정의를 JS 쪽으로 통일했다.
    """
    if not a:
        return None
    s = sorted(a)
    i = min(len(s) - 1, max(0, math.floor(q * (len(s) - 1) + 0.5)))
    return s[i]


def median(a):
    # ⚠️ 시스템 JS 의 median(index.html:439)은 짝수 개일 때 가운데 두 값의 평균이다.
    #    여기서는 사전고정 이후 계속 pq(a, .5) 를 써 왔다 — 이번 수정 범위 밖(보고서 L2-05, P2 parity 과제).
    return pq(a, 0.5)


def mid(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def swap_lr(p):
    """12점 목록의 좌우를 통째로 맞바꾼 새 목록."""
    p = list(p)
    for l, r in LR_PAIRS:
        p[l], p[r] = p[r], p[l]
    return p


def deswap(frames, ex, world=None):
    """좌우 뒤바뀜 제거 — 사전고정.md «전처리 3».

    프레임마다 «그대로» 와 «좌우 통째로 교환» 중, 직전 프레임(이미 처리된 것)과의
    끝점 거리 합이 작은 쪽을 고른다. 끝점은 팔 = 팔꿈치·손목, 무릎 = 무릎·발목.
      그대로 = Σ |현재 L − 직전 L| + |현재 R − 직전 R|
      교환   = Σ |현재 R − 직전 L| + |현재 L − 직전 R|      ← 좌↔우 (옛 코드는 여기서 근위↔원위를 비교했다)
    같으면 그대로 둔다. 첫 프레임은 기준이라 건드리지 않는다.

    frames: [(t, pts)] — pts 는 12점, 각 점은 (x, y, ...) 이고 x 에는 종횡비가 곱해져 있어야 한다.
    world : None 또는 frames 와 같은 길이의 3D 점 목록. 교환 여부는 **2D 로만** 정하고,
            교환하기로 한 프레임에는 같은 교환을 3D 에도 그대로 적용한다.
    반환  : (frames_out, world_out) — world 가 None 이면 world_out 도 None.
    """
    if world is not None and len(world) != len(frames):
        raise ValueError(f"world 길이 {len(world)} ≠ frames 길이 {len(frames)}")
    pL, pR, dL, dR = DESWAP_KEYS[ex]
    out = []
    wout = [] if world is not None else None
    prev = None
    for k, (t, p) in enumerate(frames):
        p = list(p)
        w = list(world[k]) if world is not None else None
        if prev is not None:
            keep = dist(p[pL], prev[pL]) + dist(p[pR], prev[pR]) + dist(p[dL], prev[dL]) + dist(p[dR], prev[dR])
            swap = dist(p[pR], prev[pL]) + dist(p[pL], prev[pR]) + dist(p[dR], prev[dL]) + dist(p[dL], prev[dR])
            if swap < keep:
                p = swap_lr(p)
                if w is not None:
                    w = swap_lr(w)
        out.append((t, p))
        if wout is not None:
            wout.append(w)
        prev = p
    return out, wout


def box(xs, ys):
    """25–75 백분위 상자 대각선 ×2 — 시스템 ampBox 와 같은 정의."""
    if len(xs) < 3:
        return 0.0
    return 2 * math.hypot(pq(xs, .75) - pq(xs, .25), pq(ys, .75) - pq(ys, .25))


def thigh_elev3d(d):
    """사후 탐색 A 의 특징 `thighElev3d` — 사전고정.md «사후 탐색 분석 A».

    d: 시스템 덤프 형식 dict (aspect, rawLM[{t, p:[[x,y,vis,(z)]×12], w:[[x,y,z]×12] 또는 None}]).
    활동측 엉덩이→무릎 벡터의 거상각 atan2(−dy, √(dx²+dz²)) (도, 월드좌표) 의 p95 − p25.
    좌우 뒤바뀜 제거는 2D 로 정하고 같은 교환을 3D 에 적용한다. 활동측 = 2D 발목 이동폭이 큰 쪽(v2 와 같은 규칙).
    2026-09-25 까지 explore_3d.py 와 eval_model.py 에 같은 코드가 두 벌 있었다 — 여기로 합쳤다.
    """
    ar = d["aspect"]
    fr = [f for f in d["rawLM"] if f.get("w")]
    if len(fr) < 5:
        return None
    frames2d = [(f["t"], [(q[0] * ar, q[1], q[2]) for q in f["p"]]) for f in fr]
    world = [[tuple(x) for x in f["w"]] for f in fr]
    frames2d, world = deswap(frames2d, "knee", world)
    P2 = [p for _, p in frames2d]
    TL = median([dist(mid(p[LSH], p[RSH]), mid(p[LHIP], p[RHIP])) for p in P2])
    if not TL or TL < 1e-4:
        return None
    amps = []
    for s in (0, 1):
        tip, ref = (LAN, RAN)[s], (LHIP, RHIP)[s]
        xs = [(p[tip][0] - p[ref][0]) / TL for p in P2]
        ys = [(p[tip][1] - p[ref][1]) / TL for p in P2]
        amps.append(box(xs, ys))
    s = 0 if amps[0] >= amps[1] else 1
    hp, kn = (LHIP, RHIP)[s], (LKN, RKN)[s]
    el = []
    for w in world:
        dx = w[kn][0] - w[hp][0]; dy = w[kn][1] - w[hp][1]; dz = w[kn][2] - w[hp][2]
        el.append(math.degrees(math.atan2(-dy, math.hypot(dx, dz))))
    return pq(el, .95) - pq(el, .25)
