#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F1a 코드 목록 — 외부 봉인 실행이 «불러 쓰는 코드 전부»(재설계서 v0.4 6-1 400행 · 3-2 규칙 6 · T03-07)의 파일별 sha256.

목록에 드는 것(꼬리표:상대 경로):
  G        이 폴더(sealed_run/)의 모든 파일(__pycache__ · .pyc · .DS_Store 제외) — 봉인 스크립트 · 설정 · 하니스 페이지 사본 · fh1.js
  page     배포 페이지 원본(02_하니스/시스템/index.html — 하니스 사본의 바탕 · make_site.py 가 지문을 단언)
  vendor   웹 런타임 사본 넷(~/pose_models/mp_web_tv101 — tasks-vision 1.0.1 · lite.task)
  weights  RTMPose-x · YOLOX-m 가중치 둘
  rules    시험 집합 규칙 파일(담당 F rules.json)          listing  Dataverse 파일 목록 네 쪽(공개 MD5 의 출처)
  pkg-ref/<패키지>      참조 환경의 rtmlib · onnxruntime · cv2 · numpy 파일 전부
  pkg-browser/<패키지>  브라우저 환경의 playwright 파일 전부(드라이버 node 포함)
  bin      ffmpeg · ffprobe · curl · ots 실행 파일과 ffmpeg 가 링크한 libav*/libsw*/libx264 동적 라이브러리
목록에 없는 것(실행 때 판을 run_env.json 에 적는다): Chrome 앱 · 파이썬 인터프리터 · macOS.
쓰는 법: python3 make_codelist.py [--config config_sealed.json] --out codelist.sha256  → 마지막 줄에 목록 지문(sha256)을 찍는다.
  sealed_run.py 는 실행 첫 단계(S0)에서 같은 함수로 목록을 다시 만들어 --expect-codelist 값과 대조한다(다르면 rc 6).
"""
import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_NAMES = {".DS_Store"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def walk(root):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d != "__pycache__" and not d.startswith("_out"))
        for fn in sorted(fns):
            if fn in SKIP_NAMES or fn.endswith(".pyc"):
                continue
            p = os.path.join(dp, fn)
            if os.path.islink(p) and not os.path.exists(p):
                continue
            out.append(p)
    return out


def site_packages(py):
    r = subprocess.run([py, "-I", "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"], capture_output=True, text=True)
    return r.stdout.strip()


def linked_libs(binary):
    r = subprocess.run(["/usr/bin/otool", "-L", binary], capture_output=True, text=True)
    libs = []
    for ln in r.stdout.splitlines()[1:]:
        p = ln.strip().split(" (")[0]
        base = os.path.basename(p)
        if p.startswith("/opt/homebrew") and (base.startswith("libav") or base.startswith("libsw") or base.startswith("libx264")
                                              or base.startswith("libpostproc")):
            libs.append(os.path.realpath(p))
    return sorted(set(libs))


def entries(cfg):
    P = cfg["paths"]
    E = []
    for p in walk(HERE):
        E.append(("G", os.path.relpath(p, HERE), p))
    E.append(("page", "02_하니스/시스템/index.html", P["page_original"]))
    for p in walk(P["vendor"]):
        E.append(("vendor", os.path.relpath(p, P["vendor"]), p))
    for fn in sorted(cfg["ref"]["weights_sha256_16"]):
        E.append(("weights", fn, os.path.join(P["weights"], fn)))
    E.append(("rules", os.path.basename(P["rules"]), P["rules"]))
    for p in P["listing"]:
        E.append(("listing", os.path.basename(p), p))
    for label, py, pkgs in (("pkg-ref", P["py_ref"], ["rtmlib", "onnxruntime", "cv2", "numpy"]),
                            ("pkg-browser", P["py_browser"], ["playwright"])):
        sp = site_packages(py)
        if not sp or not os.path.isdir(sp):
            raise SystemExit(f"⛔ {label}: site-packages 를 찾지 못했다")
        for pkg in pkgs:
            d = os.path.join(sp, pkg)
            if not os.path.isdir(d):
                raise SystemExit(f"⛔ {label}: 패키지 {pkg} 가 없다")
            for p in walk(d):
                E.append((f"{label}/{pkg}", os.path.relpath(p, d), p))
    bins = ["/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe", "/usr/bin/curl", P["ots_bin"]]
    for b in bins:
        E.append(("bin", os.path.basename(b), os.path.realpath(b)))
    for lib in linked_libs("/opt/homebrew/bin/ffmpeg"):
        E.append(("bin", "lib/" + os.path.basename(lib), lib))
    return E


def build(cfg):
    lines = []
    for label, rel, p in entries(cfg):
        rel = unicodedata.normalize("NFC", rel.replace(os.sep, "/"))
        lines.append(f"{sha256_file(p)}  {os.path.getsize(p)}  {label}:{rel}")
    lines.sort(key=lambda s: s.split("  ", 2)[2].encode("utf-8"))
    body = ("\n".join(lines) + "\n").encode("utf-8")
    return body, hashlib.sha256(body).hexdigest(), len(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config_sealed.json"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.load(open(a.config))
    body, sha, n = build(cfg)
    with open(a.out, "wb") as f:
        f.write(body)
    by = {}
    for ln in body.decode("utf-8").splitlines():
        lab = ln.split("  ", 2)[2].split(":", 1)[0]
        by[lab] = by.get(lab, 0) + 1
    print("파일", n, "·", json.dumps(by, ensure_ascii=False))
    print("코드 목록 지문", sha)


if __name__ == "__main__":
    main()
