#!/usr/bin/env python3
"""개인 링크를 만든다 — 서버는 토큰의 sha256 만 갖는다(tokens.json).

  python3 server/issue_links.py --pkg-root <묶음 폴더> --data <서버 쓰기 폴더> --base http://127.0.0.1:18080 --out <링크 파일>
      [--rater P01 ...]   (없으면 묶음 폴더의 모든 평가자)
      [--kind real|test]  real = 실제 평가자(스스로 처음부터 다시 못 함) · test = 연습용(기호 T01 … · 날짜 문 무시 · 자료는 가져오지 않음)
      [--admin]           교수님 진행 화면 링크도 하나 만든다(/a/<관리 토큰>)

- 토큰은 32 바이트(256 비트) urlsafe 난수다. 평가자 기호와는 tokens.json 의 표로만 이어진다(토큰 안에 기호가 없다).
- 링크 파일(평문 토큰)은 권한 600 으로 쓰고, 화면에는 토큰을 찍지 않는다(건수 · 파일 경로만).
- 이미 링크가 있는 평가자는 새로 만들지 않는다(--rotate 면 옛 토큰을 지우고 새로 — 옛 링크는 바로 끊긴다).
- 묶음에 없는 기호를 주면 아무것도 쓰지 않고 rc 2. 서버는 다시 띄우지 않아도 새 토큰 · 새 묶음을 읽는다(tokens.json · 묶음 폴더 mtime).
- 평가자 이름 · 연락처는 받지도 적지도 않는다 — 누구에게 어느 기호를 줄지는 교수님 손의 일이다.
"""
import argparse
import hashlib
import json
import os
import pathlib
import secrets
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from rater_server import atomic_write  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pkg-root", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--base", required=True, help="링크 앞부분(예 https://rate.example.org) — 끝 / 없이")
    ap.add_argument("--out", required=True, help="링크 파일(600)")
    ap.add_argument("--rater", nargs="*")
    ap.add_argument("--admin", action="store_true")
    ap.add_argument("--kind", choices=("real", "test"), default="real")
    ap.add_argument("--rotate", action="store_true")
    a = ap.parse_args(argv)
    root = pathlib.Path(a.pkg_root)
    mans = {}
    for d in root.iterdir():
        if (d / "manifest.json").exists():
            mm = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
            mans[mm["rater"]] = mm
    raters = sorted(mans)
    if a.rater:
        miss = [r for r in a.rater if r not in raters]
        if miss:   # 추가 요구 15 U-3 — 전에는 rc 1(메인 계측은 rc 0 으로 읽혔다) · 이제 rc 2 로 분명히 멈춘다 · tokens.json 은 건드리지 않는다
            print(f"묶음에 없는 기호: {' '.join(miss)} — 먼저 make_package.py 로 그 기호의 묶음을 만든다(링크를 만들지 않음)", file=sys.stderr)
            sys.exit(2)
        raters = a.rater
    noag = [r for r in raters if not mans[r].get("agreement")]
    if noag:   # 11-15 «시작전» 동의 — 약정서가 없는 묶음의 링크는 서버가 열지 않는다(503 «준비 중»)
        print(f"  ! 약정서가 없는 묶음 {len(noag)}명({' '.join(noag[:8])}) — 링크를 열면 «준비 중»(503) · make_package.py --agreement 로 다시 만든다", file=sys.stderr)
    data = pathlib.Path(a.data)
    data.mkdir(parents=True, exist_ok=True)
    tp = data / "tokens.json"
    d = json.loads(tp.read_text(encoding="utf-8")) if tp.exists() else {"schema": "rater-tokens/0.1", "tokens": {}, "admin": []}
    who = lambda v: v["rater"] if isinstance(v, dict) else v
    have = {who(v) for v in d["tokens"].values()}
    lines, made = [], 0
    for r in raters:
        if r in have and not a.rotate:
            continue
        if a.rotate:
            d["tokens"] = {k: v for k, v in d["tokens"].items() if who(v) != r}
        tok = secrets.token_urlsafe(32)
        d["tokens"][hashlib.sha256(tok.encode()).hexdigest()] = {"rater": r, "kind": a.kind}
        lines.append(f"{r}\t{a.kind}\t{a.base}/r/{tok}")
        made += 1
    if a.admin:
        if a.rotate:
            d["admin"] = []
        tok = secrets.token_urlsafe(32)
        d["admin"].append(hashlib.sha256(tok.encode()).hexdigest())
        lines.append(f"관리\tadmin\t{a.base}/a/{tok}")
    atomic_write(tp, json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8"))
    os.chmod(tp, 0o600)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln + "\n")
    os.chmod(out, 0o600)
    print(f"{a.kind} 링크 {made}개{' + 관리 1개' if a.admin else ''} → {out} (권한 600 · 토큰은 화면에 찍지 않는다)")


if __name__ == "__main__":
    main()
