# -*- coding: utf-8 -*-
"""WLU 212편의 영상 목록(items.json)과 열쇠 대응표를 만든다 — 담당 B(2026-11-16).

열쇠: vid = 1차 이래 이 연구가 쓰는 12자 무작위 번호(가림 사본 · 1차 좌표 · 얼굴 검출이 모두 이 번호를 쓴다).
입력(읽기만):
  - vid 목록: 04_결과/항목지도_2026-09-26/rtmpose_x_all/_ids_212.txt (m2_common.ids_of 가 가리킨 파일)
  - 이 연구가 쓴 사본(«main» 조건 입력): 데이터셋/판정용_맹검/<vid>.mp4 — 1차 배포 덤프 · 가림 사본 · 얼굴 검출의 입력(m2_common.video_of)
    폴더를 훑지 않고 vid 로 경로만 짓는다.
  - H.264 사본 지문 목록: M_메인_증거/wlu_h264_sha256.txt (G 자가 점검 212편이 쓴 사본 · 열쇠 = sha256 앞 12자)
  - 가린 사본 지문 목록: M_메인_증거/가린사본_wlu_sha256.txt (F-c 입력 · 담당 A 의 열쇠 표 source_sha256 과 잇는다)
운동(arm · knee): H.264 목록의 맨 위 폴더 이름에서(«arm» · «knee» 낱말만 본다 — G selfcheck.wlu_items 와 같은 규칙).
출력(파일만 · 화면에는 수만):
  _로컬중간물/items_wlu212.json  [{key: vid, path, ex, sha256, g_key(자가 점검 열쇠)}]   ← 경로가 들어 있어 로컬 중간물
  out/열쇠_대응.csv               vid · ex · study_sha256 · masked_sha256 (경로 · 파일 이름 없음)
종료: 0 = 212/212 짝이 맞음 · 2 = 짝이 안 맞는 것이 있음(수만 찍는다)
"""
import csv
import hashlib
import json
import os
import sys
import unicodedata

NEW = "~/ALL/논문/출판중2026/New"
DATA = os.path.abspath(os.path.join(NEW, "..", "데이터셋"))
IDS = os.path.join(NEW, "04_결과", "항목지도_2026-09-26", "rtmpose_x_all", "_ids_212.txt")
STUDY_DIR = os.path.join(DATA, "판정용_맹검")
MEV = os.path.join(NEW, "리비전", "3단계_준비", "F1_준비_2026-11-15", "M_메인_증거")
H264_LIST = os.path.join(MEV, "wlu_h264_sha256.txt")
MASK_LIST = os.path.join(MEV, "가린사본_wlu_sha256.txt")
MASK_DIR = os.path.join(DATA, "가림사본_2026-11-11", "wlu")
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_list(p):
    rows = []
    for ln in open(p, encoding="utf-8").read().splitlines():
        if ln.startswith("#") or not ln.strip():
            continue
        s, n, rel = ln.split(None, 2)
        rows.append((s, int(n), unicodedata.normalize("NFC", rel)))
    return rows


def main():
    vids = [l.strip() for l in open(IDS, encoding="utf-8") if l.strip()]
    h264 = {}
    for s, n, rel in read_list(H264_LIST):
        top = rel.split("/")[0].lower()
        ex = "arm" if "arm" in top else ("knee" if "knee" in top else None)
        if ex:
            h264.setdefault(s, []).append(ex)
    # G 자가 점검의 열쇠(sha 앞 12자 · 바이트가 같은 둘째는 _2) — selfcheck.wlu_items 와 같은 규칙으로 다시 짓는다
    seen, gkeys = {}, {}
    for s, n, rel in sorted(read_list(H264_LIST), key=lambda r: r[2]):
        top = rel.split("/")[0].lower()
        if not ("arm" in top or "knee" in top):
            continue
        k = s[:12]
        seen[k] = seen.get(k, 0) + 1
        gkeys.setdefault(s, []).append(k if seen[k] == 1 else f"{k}_{seen[k]}")
    masked = {os.path.splitext(rel)[0]: s for s, n, rel in read_list(MASK_LIST)}
    items, rows, bad = [], [], {"no_study_file": 0, "no_h264_match": 0, "no_masked": 0, "ex_conflict": 0}
    used = {}
    for v in vids:
        p = os.path.join(STUDY_DIR, v + ".mp4")
        if not os.path.exists(p):
            bad["no_study_file"] += 1
            continue
        s = sha256(p)
        exs = h264.get(s)
        if not exs:
            bad["no_h264_match"] += 1
            ex = None
        else:
            ex = exs[0]
            if len(set(exs)) > 1:
                bad["ex_conflict"] += 1
        j = used.get(s, 0)
        used[s] = j + 1
        gk = (gkeys.get(s) or [None])[min(j, len(gkeys.get(s) or [None]) - 1)]
        ms = masked.get(v)
        if ms is None:
            bad["no_masked"] += 1
        items.append({"key": v, "path": p, "ex": ex, "sha256": s, "g_key": gk,
                      "masked_path": os.path.join(MASK_DIR, v + ".mp4")})
        rows.append({"vid": v, "ex": ex, "study_sha256": s, "masked_sha256": ms or ""})
    os.makedirs(os.path.join(B, "_로컬중간물"), exist_ok=True)
    os.makedirs(os.path.join(B, "out"), exist_ok=True)
    json.dump(items, open(os.path.join(B, "_로컬중간물", "items_wlu212.json"), "w"), ensure_ascii=False, indent=0)
    with open(os.path.join(B, "out", "열쇠_대응.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["vid", "ex", "study_sha256", "masked_sha256"])
        w.writeheader()
        w.writerows(rows)
    n_arm = sum(1 for r in rows if r["ex"] == "arm")
    n_knee = sum(1 for r in rows if r["ex"] == "knee")
    uniq = len({r["study_sha256"] for r in rows})
    print(f"vid {len(vids)} · 사본 있음 {len(items)} · 팔 {n_arm} · 무릎 {n_knee} · 바이트 고유 {uniq} · "
          f"자가 점검 열쇠 짝 {sum(1 for i in items if i['g_key'])} · 이상 {bad}")
    return 0 if not any(bad.values()) and len(items) == 212 else 2


if __name__ == "__main__":
    sys.exit(main())
