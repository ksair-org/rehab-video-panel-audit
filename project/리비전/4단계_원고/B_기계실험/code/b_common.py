# -*- coding: utf-8 -*-
"""담당 B 실행기가 함께 쓰는 자리 · 문항 · 문턱 · 조건 (2026-11-16).

정본: F1a ¶2.6(«first-round definitions; Python canonical, JavaScript twin») · A-5.9(S1~S4) · 재설계서 v0.4 6-1 · 6-4 · 6-5 · 6-7.
문턱은 새로 고르지 않는다 — 1차 «배포용 임계(전체 적합 Youden)»를 1차 결과 파일에서 읽고 지문을 단언한다
(`04_결과/판정v2_2026-09-25/cv_결과_deswapfix.json` · sha256 f4d5a8d5… — `M_메인_증거/04_결과_지문/판정v2_2026-09-25_sha256.txt` 3행).
그 파일에서 읽는 칸은 `thresholds` 하나다(영상별 칸은 읽지 않는다).
"""
import hashlib
import json
import os

NEW = "~/ALL/논문/출판중2026/New"
DATA = os.path.abspath(os.path.join(NEW, "..", "데이터셋"))
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = os.path.join(B, "code")
LIB = os.path.join(CODE, "lib")
SITE = os.path.join(CODE, "site")
WORK_DEFAULT = os.path.join(B, "_로컬중간물", "run")            # 프레임 단위 출력(비공개 · 로컬)
OUT_DEFAULT = os.path.join(B, "out")                          # 공개 꼴 출력(영상 · 문항당 요약 값)
MEDIA_DEFAULT = os.path.join(DATA, "B_기계실험_파생_2026-11")    # 가리지 않은 파생 영상(전체 실행) — 저장소 밖 · M4 범위 안(실행_한줄.md)
ITEMS_WLU = os.path.join(B, "_로컬중간물", "items_wlu212.json")

G = os.path.join(NEW, "리비전", "3단계_준비", "F1_준비_2026-11-15", "G_외부봉인_하니스")
G_OUT = os.path.join(G, "selfcheck", "_out_WLU212")            # 자가 점검 212편(main 조건의 두 파이프라인 · F-i IMAGE · 참조는 모든 프레임)
FG_DIR = os.path.join(NEW, "04_결과", "배포크기_212_2026-09-26")  # F-g(같은 계열 작은 모델 · 1차 출력 · 읽기만)
YUNET_DETS = os.path.join(NEW, "리비전", "3단계_준비", "얼굴점검_2026-11-11", "dets_2026-11-11", "wlu")
CV_JSON = os.path.join(NEW, "04_결과", "판정v2_2026-09-25", "cv_결과_deswapfix.json")
CV_SHA = "f4d5a8d5bfae4cfa6906fff934699ca4f70f0d18cbe494ea4b1e5ed7a9a855f2"
DEPLOYED_PAGE = os.path.join(NEW, "02_하니스", "시스템", "index.html")
DEPLOYED_PAGE_SHA = "6e2822c2a292ae6d90897b0e4a98e6c1ae8acdd02bd87f8ee2a376c60e6e4398"

PY_REF = os.path.expanduser("~/pose_models/rtmpose_x/.venv/bin/python")
PY_BROWSER = os.path.expanduser("~/pose_models/mp_heavy/venv/bin/python")
VENDOR = os.path.expanduser("~/pose_models/mp_web_tv101")

# 1차 항목(02_하니스/판정v2/cv.py 20–25행) — 기계 문항 id · 운동 · 특징 · 1차 문턱 이름 · 방향(+1 = 클수록 결손)
MACHINE_ITEMS = [
    # id           운동들             특징         1차 문턱 열쇠  방향
    ("M_PLANE",    ("arm",),          "pathGap",   "plane",      +1),
    ("M_MOMENTUM", ("arm", "knee"),   "upN",       "momentum",   +1),
    ("M_DROP",     ("arm", "knee"),   "downN",     "drop",       +1),
    ("M_THIGH",    ("knee",),         "kneeRise",  "thigh",      +1),
    ("M_RANGE",    ("arm", "knee"),   "travel",    None,         -1),   # 가동범위 특징 — 문턱은 F1a 에서 찾지 못함([[확인 필요]] · S4 «range-only rule»)
]
# M_OVERALL = 1차 판정 규칙(cv.py predict: 그 운동의 문턱 있는 문항 가운데 하나라도 넘으면 «incorrect»)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def thresholds():
    """1차 전체 적합 Youden 임계 — 파일 지문이 다르면 멈춘다(새로 고르지 않는다)."""
    got = sha256(CV_JSON)
    if got != CV_SHA:
        raise SystemExit(f"⛔ 1차 임계 파일 지문이 다르다: {got[:16]} ≠ {CV_SHA[:16]}")
    th = json.load(open(CV_JSON, encoding="utf-8"))["thresholds"]
    need = {"thigh", "plane", "momentum", "drop"}
    if set(th) != need or any(th[k] is None for k in need):
        raise SystemExit(f"⛔ 1차 임계 칸이 기대와 다르다: {sorted(th)}")
    return th


def load_items(path=ITEMS_WLU, limit=None, keys=None):
    items = json.load(open(path, encoding="utf-8"))
    if keys:
        ks = set(keys)
        items = [x for x in items if x["key"] in ks]
    if limit:
        arm = [x for x in items if x["ex"] == "arm"]
        knee = [x for x in items if x["ex"] == "knee"]
        mix = [y for pair in zip(arm, knee) for y in pair] + arm[len(knee):] + knee[len(arm):]
        items = mix[:limit]
    return items


def load_conditions():
    return json.load(open(os.path.join(CODE, "conditions.json"), encoding="utf-8"))
