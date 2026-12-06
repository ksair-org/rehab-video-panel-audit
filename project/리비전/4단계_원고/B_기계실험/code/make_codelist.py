# -*- coding: utf-8 -*-
"""담당 B 코드 지문 목록 — 212편 전체 실행 직전에 찍어 두는 «돌린 코드가 무엇이었나»(담당 B · 2026-11-16).

목록에 드는 것: code/ 아래 .py · .js · .json · .html 전부(lib · site 포함) + tests/ 의 .py — __pycache__ 제외.
꼴: 한 줄에 «sha256 두 칸 띄움 B_기계실험 기준 상대 경로»(shasum -a 256 -c 로 그대로 다시 잴 수 있다) · 경로는 NFC · 이름 차례.
맨 끝에 목록 파일 자체의 sha256 을 화면에 찍는다(실행 기록 · 끝 보고에 적는 «코드 지문»).
기대값 대조: --expect <64자> 를 주면 지금 목록 지문과 다를 때 종료 1(실행 직전 «고정한 코드 그대로인가»).
쓰는 법: python make_codelist.py [--out <파일>] [--expect <64자>]   (기본 출력 B_기계실험/B_codelist.sha256)
"""
import argparse
import hashlib
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def collect():
    out = []
    for top, exts in (("code", (".py", ".js", ".json", ".html")), ("tests", (".py",))):
        for root, dirs, files in os.walk(os.path.join(B, top)):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                if f.endswith(exts):
                    p = os.path.join(root, f)
                    out.append((unicodedata.normalize("NFC", os.path.relpath(p, B)), p))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(B, "B_codelist.sha256"))
    ap.add_argument("--expect")
    a = ap.parse_args()
    lines = [f"{sha256(p)}  {rel}\n" for rel, p in collect()]
    body = "".join(lines).encode("utf-8")
    fp = hashlib.sha256(body).hexdigest()
    if a.expect:
        ok = fp == a.expect
        print(f"코드 목록 {len(lines)} 파일 · 지문 {fp[:16]} · 기대 {a.expect[:16]} · {'같음' if ok else '다름'}")
        return 0 if ok else 1
    with open(a.out + ".part", "wb") as f:
        f.write(body)
    os.replace(a.out + ".part", a.out)
    print(f"코드 목록 {len(lines)} 파일 · 목록 지문 {fp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
