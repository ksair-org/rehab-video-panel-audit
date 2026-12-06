"""서면 · 맹검 조정 대상(4-9 348 · 8-4 ⑥) — 영상 번호 목록만 낸다.

대상 문항 = 설정 문항.adjud_items(E0a · E0b · E0c · E0d + 심사자 3의 5번 항목: 반동 · 몸통 대상 · 어깨 보상 · 운동 평면 변화 — 운동별로).
대상 영상 = 그 영상의 운동에 해당하는 대상 문항 가운데 하나라도 «표 차 ≤ 1»(5명 3:2 · 7명 4:3 · 6명은 홀수 규칙 뒤).
표 차를 무엇으로 세나(판정 불가 표를 어떻게 다루나)는 설정 adjud_vote_basis(모호 M-09):
  judged : 판정한 표만 |양성 − 음성| ≤ 1 (판정한 표가 없는 문항은 대상이 아니다)
  all    : 양성 · 음성 · 판정 불가 세 범주에서 가장 많은 쪽과 둘째의 차 ≤ 1(표 하나로 두 단계 결과가 바뀔 수 있는 영상)
목록이 60편을 넘으면 F1a 시드(부록 A-2.10) 순서(쓰임 "adjudication_cap")의 앞 60편.
내는 것: 대표 row_id 목록(한 줄에 하나) · 그 파일의 sha256 · 상한 전 · 뒤 편수. 표 수 · 문항별 결과는 내지 않는다
(--with-items 를 줄 때만 영상마다 대상 문항 id 를 같이 낸다 — 조정 묶음을 만드는 사람이 어느 문항을 다시 물을지 알아야 할 때 · 표 수는 그때도 없다).
α · 원 라벨을 보지 않는다(U2 전 단계).
"""
import hashlib

import numpy as np

from .codes import MISSING, NA_ITEM, NA_VIDEO, NEG, POS, item_exercise
from .seeds import seeded_order


def item_margin_hit(votes, basis):
    v = np.asarray(votes)
    pos = (v == POS).sum(1)
    neg = (v == NEG).sum(1)
    na = ((v == NA_ITEM) | (v == NA_VIDEO)).sum(1)
    if basis == "judged":
        return ((pos + neg) > 0) & (np.abs(pos - neg) <= 1)
    if basis == "all":
        s = np.sort(np.stack([pos, neg, na], 1), axis=1)
        present = (v != MISSING).sum(1) > 0
        return present & ((s[:, 2] - s[:, 1]) <= 1)
    raise ValueError(basis)


def adjudication_targets(panel, cfg, f1_seed, raters=None):
    basis = cfg.get("adjud_vote_basis")
    items = list(cfg.items["adjud_items"])
    hit_items = {}
    for it in items:
        if it not in panel.codes:
            continue
        v, mask = panel.votes(it, raters=raters)
        hit = item_margin_hit(v, basis)
        for u in panel.units[mask][hit]:
            hit_items.setdefault(str(u), []).append(it)
    units = sorted(hit_items)
    cap = int(cfg.k["adjud_cap"])
    order = seeded_order(f1_seed, "adjudication_cap", units)
    chosen = order[:cap]
    rep = [panel.rep_row.get(u, u) for u in chosen]
    return {"n_before_cap": len(units), "n_listed": len(chosen), "n_not_adjudicated": len(units) - len(chosen),
            "rows": rep, "items_by_row": {panel.rep_row.get(u, u): sorted(hit_items[u]) for u in chosen}, "basis": basis}


def write_list(res, path, with_items=False):
    lines = []
    for r in res["rows"]:
        lines.append(r + ("\t" + ";".join(res["items_by_row"][r]) if with_items else ""))
    data = ("\n".join(lines) + "\n").encode("utf-8") if lines else b""
    with open(path, "wb") as fh:
        fh.write(data)
    return hashlib.sha256(data).hexdigest()
