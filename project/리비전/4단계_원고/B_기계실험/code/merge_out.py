# -*- coding: utf-8 -*-
"""조건별 요약(out/WLU_기계_<조건>.csv)을 담당 A 의 입력 꼴 하나로 묶는다 — out/WLU_파이프라인.csv (담당 B · 2026-11-16).

A 의 입력 규격(3단계_준비/F1_준비_2026-11-15/D_분석코드/입력_규격.md 2-5 절): row_id · item_id · pipeline · condition · score(클수록 결손) · fail(0/1).
이 파일은 그 여섯 칸 + 잇는 칸(vid · ex · feature · value · threshold · flag · why_fail)을 낸다.
row_id = vid(이 연구의 12자 맹검 번호). A 의 row_id 와 잇는 법은 out/열쇠_대응.csv(masked_sha256 ↔ A 열쇠 표의 source_sha256) — 출력_규격.md.
score: 문항 줄 = 방향 × 특징 값(1차 정의 · 클수록 결손) · M_OVERALL 줄 = flag(0/1 · 11-17 메인 결정 · summarize.py 머리글) · 실패 줄 = 비움.
  이 파일은 summarize 가 쓴 score 를 그대로 옮긴다(여기서 만들지 않는다).
쓰는 법: python merge_out.py [--out <폴더>] [--rowmap <csv>]   (있는 조건 파일만 묶는다 · 묶은 조건과 줄 수를 찍는다)
  --rowmap: A 의 row_id 가 vid 와 다를 때 — 칸 (vid, row_id) 또는 (masked_sha256, row_id) 인 CSV. 짝이 없는 vid 가 하나라도 있으면 멈춘다.
"""
import argparse
import csv
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b_common as BC  # noqa: E402

COLS = ["row_id", "item_id", "pipeline", "condition", "score", "fail", "vid", "ex", "feature", "value", "threshold", "flag", "why_fail"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--rowmap")
    a = ap.parse_args()
    rid = None
    if a.rowmap:
        mp = list(csv.DictReader(open(a.rowmap, encoding="utf-8")))
        if mp and "vid" in mp[0]:
            rid = {r["vid"]: r["row_id"] for r in mp}
        else:
            k2v = {r["masked_sha256"]: r["vid"] for r in csv.DictReader(open(os.path.join(a.out, "열쇠_대응.csv"), encoding="utf-8"))}
            rid = {k2v[r["masked_sha256"]]: r["row_id"] for r in mp if r["masked_sha256"] in k2v}
    order = list(BC.load_conditions().keys())
    files = {os.path.basename(p)[len("WLU_기계_"):-4]: p for p in glob.glob(os.path.join(a.out, "WLU_기계_*.csv"))}
    conds = [c for c in order if c in files] + sorted(c for c in files if c not in order)
    rows = []
    for c in conds:
        for r in csv.DictReader(open(files[c], encoding="utf-8")):
            if rid is not None and r["vid"] not in rid:
                raise SystemExit(f"⛔ row_id 짝이 없는 영상이 있다(조건 {c})")
            rows.append({"row_id": (rid[r["vid"]] if rid is not None else r["vid"]), "item_id": r["item_id"], "pipeline": r["pipeline"], "condition": r["condition"],
                         "score": r["score"], "fail": r["fail"], "vid": r["vid"], "ex": r["ex"], "feature": r["feature"],
                         "value": r["value"], "threshold": r["threshold"], "flag": r["flag"], "why_fail": r["why_fail"]})
    p = os.path.join(a.out, "WLU_파이프라인.csv")
    with open(p + ".part", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    os.replace(p + ".part", p)
    print(f"WLU_파이프라인.csv · 조건 {len(conds)} ({', '.join(conds)}) · 줄 {len(rows)} · 실패 줄 {sum(1 for r in rows if r['fail'] == '1')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
