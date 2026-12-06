# -*- coding: utf-8 -*-
"""FH1 — 두 경로(브라우저 · Python)가 똑같이 쓰는 프레임 해시 (재설계서 v0.4 6-4 F-j «두 경로에 같은 해시 함수»).

정의(JS 판 `site/fh1.js` 와 한 줄씩 같다 — 시험 `tests/test_fh1_parity.py` 가 같은 화소에서 같은 값을 보인다):
  입력 : 화면 방향(회전 적용 뒤)의 RGB 8비트 프레임 H×W×3
  밝기 : Y = (77·R + 150·G + 29·B + 128) >> 8           (정수 · 0~255 · 77+150+29 = 256)
  칸   : 16×16 격자. 칸 (i, j) 는 행 [⌊i·H/16⌋, ⌊(i+1)·H/16⌋) × 열 [⌊j·W/16⌋, ⌊(j+1)·W/16⌋)
  값   : 칸 안 Y 합 // 칸 화소 수 (정수 나눗셈) → 256 개 0~255 값(행 우선)
  요약 : 256 바이트의 FNV-1a 32비트(16진 8자)
  거리 : 두 벡터의 평균 절대차(0~255)

왜 정확 일치가 아니라 «거리 + 가장 가까운 프레임»으로 판정하나: 같은 원 프레임이라도 Chrome(Skia) 과 FFmpeg(swscale)의
YUV→RGB 변환이 달라 화소가 몇 단계 어긋날 수 있다. 그래서 브라우저 프레임마다 Python 이 디코딩한 모든 프레임과 거리를 재고,
가장 가까운 프레임이 Python 이 고른 원 프레임(src_i)인지를 본다(판정 규칙은 selfcheck/fj_frame_identity.py).
"""
import numpy as np

G = 16


def fh1_vec_rgb(rgb):
    """rgb: H×W×3 uint8 (R, G, B 순서). 반환: 길이 256 의 uint8 numpy 배열."""
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[2] < 3:
        raise ValueError("RGB H×W×3 가 아니다")
    H, W = a.shape[:2]
    r = a[:, :, 0].astype(np.int64)
    g = a[:, :, 1].astype(np.int64)
    b = a[:, :, 2].astype(np.int64)
    y = (77 * r + 150 * g + 29 * b + 128) >> 8
    out = np.empty(G * G, dtype=np.uint8)
    k = 0
    for i in range(G):
        r0, r1 = (i * H) // G, ((i + 1) * H) // G
        for j in range(G):
            c0, c1 = (j * W) // G, ((j + 1) * W) // G
            blk = y[r0:r1, c0:c1]
            n = blk.size
            out[k] = int(blk.sum()) // n if n else 0
            k += 1
    return out


def fh1_vec_bgr(bgr):
    """OpenCV 가 낸 BGR 프레임을 받아 FH1 (채널 순서만 바꾼다)."""
    a = np.asarray(bgr)
    return fh1_vec_rgb(a[:, :, ::-1])


def fnv1a32(vec):
    h = 0x811C9DC5
    for v in bytes(bytearray(int(x) for x in vec)):
        h ^= v
        h = (h * 16777619) & 0xFFFFFFFF
    return "%08x" % h


def dist(a, b):
    a = np.asarray(a, dtype=np.int64)
    b = np.asarray(b, dtype=np.int64)
    return float(np.mean(np.abs(a - b)))


def to_hex(vec):
    return bytes(bytearray(int(x) for x in vec)).hex()


def from_hex(s):
    return np.frombuffer(bytes.fromhex(s), dtype=np.uint8)
