# -*- coding: utf-8 -*-
"""봉인 — 파일별 sha256 목록(MANIFEST.sha256) · 묶음 지문(= MANIFEST.sha256 파일의 sha256) · 잠금(SEALED.json) · 쓰기 금지 · OTS.

재설계서 v0.4 3-2 규칙 6(192행): «F1 뒤 고정 스크립트가 출력을 봉인 파일로 쓰고, 그 지문을 만든 즉시 OTS 로 찍는다(손 0)».
  * MANIFEST.sha256 : `sha256  bytes  relpath` 줄(상대 경로 바이트 순 정렬 · NFC · `/` 구분). 목록에 넣지 않는 것: MANIFEST 자신 ·
                      SEALED.json · *.ots · 입력 영상 폴더(inputs/ · inputs_fa/ — 영상 지문은 inputs.sha256 목록이 MANIFEST 안에 든다).
  * 묶음 지문(BUNDLE) : MANIFEST.sha256 바이트의 sha256. `ots stamp MANIFEST.sha256` 이 찍는 값과 같다(OTS 는 파일의 sha256 을 찍는다).
  * SEALED.json      : 묶음 지문 · 파일 수 · 만든 시각 · 모드(SEALED | TEST) · 코드 목록 지문 · 설정 지문. 이 파일이 있으면 다시 실행을 거부한다.
  * 쓰기 금지        : 목록에 든 파일과 하위 폴더를 a-w. 맨 위 폴더는 .ots 를 더할 수 있게 쓰기를 남긴다(더한 파일은 MANIFEST 로 드러난다).
되돌리기(봉인을 풀어야 할 때 — 교수님 결정 뒤에만): `chmod -R u+w <폴더>` (지우지 않는다).
"""
import hashlib
import json
import os
import stat
import subprocess
import time
import unicodedata

EXCLUDE_TOP_DIRS = {"inputs", "inputs_fa", "_inbox", "_quarantine", "_tmp"}
EXCLUDE_NAMES = {"MANIFEST.sha256", "SEALED.json"}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def list_files(root):
    out = []
    for dp, dns, fns in os.walk(root):
        rel_dir = os.path.relpath(dp, root)
        if rel_dir == ".":
            dns[:] = [d for d in dns if d not in EXCLUDE_TOP_DIRS]
        for fn in fns:
            if fn in EXCLUDE_NAMES and rel_dir == ".":
                continue
            if fn.endswith(".ots") or fn.endswith(".part"):
                continue
            rel = os.path.normpath(os.path.join(rel_dir, fn)).replace(os.sep, "/")
            out.append(unicodedata.normalize("NFC", rel))
    return sorted(out, key=lambda s: s.encode("utf-8"))


def write_inputs_list(root, input_dir_name, out_name="inputs.sha256"):
    d = os.path.join(root, input_dir_name)
    lines = []
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".mp4"):
            p = os.path.join(d, fn)
            lines.append(f"{sha256_file(p)}  {os.path.getsize(p)}  {input_dir_name}/{fn}")
    with open(os.path.join(root, out_name), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(lines)


def make_manifest(root):
    rows = []
    for rel in list_files(root):
        p = os.path.join(root, rel)
        rows.append(f"{sha256_file(p)}  {os.path.getsize(p)}  {rel}")
    body = ("\n".join(rows) + "\n").encode("utf-8")
    with open(os.path.join(root, "MANIFEST.sha256"), "wb") as f:
        f.write(body)
    return hashlib.sha256(body).hexdigest(), len(rows)


def verify_manifest(root):
    """MANIFEST 를 다시 재서 같은지 — (같음, 다른 줄 수, 목록 밖 파일 수)."""
    lines = open(os.path.join(root, "MANIFEST.sha256"), encoding="utf-8").read().splitlines()
    want = {ln.split("  ", 2)[2]: ln.split("  ", 2)[0] for ln in lines if ln.strip()}
    have = list_files(root)
    diff = sum(1 for rel in have if rel in want and sha256_file(os.path.join(root, rel)) != want[rel])
    extra = sum(1 for rel in have if rel not in want)
    missing = sum(1 for rel in want if rel not in set(have))
    return diff == 0 and extra == 0 and missing == 0, {"changed": diff, "extra": extra, "missing": missing}


def seal(root, mode, meta):
    bundle, n = make_manifest(root)
    sealed = {"bundle_sha256": bundle, "manifest": "MANIFEST.sha256", "n_files": n, "mode": mode,
              "sealed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **meta,
              "ots_command": f"ots stamp '{os.path.join(root, 'MANIFEST.sha256')}'",
              "unlock_note": "봉인을 풀어야 하면 교수님 결정 뒤에만: chmod -R u+w <폴더> (지우지 않는다)"}
    with open(os.path.join(root, "SEALED.json"), "w", encoding="utf-8") as f:
        json.dump(sealed, f, ensure_ascii=False, indent=1)
    return sealed


def make_readonly(root):
    n = 0
    for dp, dns, fns in os.walk(root, topdown=False):
        for fn in fns:
            p = os.path.join(dp, fn)
            m = os.stat(p).st_mode
            os.chmod(p, m & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
            n += 1
        if os.path.abspath(dp) != os.path.abspath(root):
            m = os.stat(dp).st_mode
            os.chmod(dp, m & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    return n


def ots_stamp(root, ots_bin):
    """`ots stamp MANIFEST.sha256` — 결과 .ots 는 맨 위 폴더에 생긴다. 반환 (rc, 출력 앞부분)."""
    p = subprocess.run([ots_bin, "stamp", os.path.join(root, "MANIFEST.sha256")], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()[:300]
