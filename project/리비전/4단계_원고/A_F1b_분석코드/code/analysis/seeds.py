"""시드(6-1 402 · 8-2 665).

seed = SHA-256(문서 지문 ‖ OTS 확인 블록 다음 블록의 해시) 앞 8바이트.
«‖» 를 바이트로 어떻게 잇는지는 재설계서에 없다(구현_대조표 모호 M-05) — 설정 `seed_concat` 으로 고른다:
  "bytes"  : bytes.fromhex(문서 지문) + bytes.fromhex(블록 해시)   ← F1a 부록 A-2.10 으로 고정(2026-11-15 · decided true)
  "hexstr" : (문서 지문 hex 글자 + 블록 해시 hex 글자).encode("ascii")
앞 8바이트는 big-endian 정수로 읽는다.

쓰임마다 따로 흐름을 낸다(make_package.py 의 sub_rng 와 같은 생각): stream(seed, "boot", "U2", "E0a").
"""
import hashlib

import numpy as np


def _clean_hex(h, what):
    h = str(h).strip().lower()
    if h.startswith("0x"):
        h = h[2:]
    if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
        raise ValueError(f"{what} 는 64자리 hex(SHA-256 · 블록 해시)여야 한다")
    return h


def derive_seed(doc_sha256, next_block_hash, concat="bytes"):
    d = _clean_hex(doc_sha256, "문서 지문")
    b = _clean_hex(next_block_hash, "다음 블록 해시")
    if concat == "bytes":
        msg = bytes.fromhex(d) + bytes.fromhex(b)
    elif concat == "hexstr":
        msg = (d + b).encode("ascii")
    else:
        raise ValueError("seed_concat 은 bytes | hexstr")
    return int.from_bytes(hashlib.sha256(msg).digest()[:8], "big")


def stream(seed, *purpose):
    """쓰임(purpose)마다 독립 흐름 — 같은 seed · 같은 쓰임이면 언제나 같은 수열."""
    tag = "|".join([str(int(seed))] + [str(p) for p in purpose])
    h = hashlib.sha256(tag.encode("utf-8")).digest()
    return np.random.default_rng(int.from_bytes(h[:16], "big"))


def order_key(seed, purpose, item):
    """시드 순서 열쇠 — 작은 쪽이 앞. 후보 집합과 무관하게 한 단위의 자리가 정해진다(조정 60편 자르기 · 1명 빼기)."""
    return hashlib.sha256(f"{int(seed)}|{purpose}|{item}".encode("utf-8")).hexdigest()


def seeded_order(seed, purpose, items):
    return sorted(items, key=lambda x: order_key(seed, purpose, x))
