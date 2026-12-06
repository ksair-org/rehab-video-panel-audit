# -*- coding: utf-8 -*-
"""Dataverse 에서 시험 집합 파일 받기 + 공개 MD5 · 크기 대조. 하나라도 어긋나면 멈춘다(브리프 (b)).

받는 길: `https://dataverse.harvard.edu/api/access/datafile/{id}` 를 `curl -sS -L --fail -A curl` 로(11-11 표본 12편이 이 길로 MD5 12/12 —
`1_이해/06` 3절). 11-13 06:20 자동 요청 셋이 HTTP 403 이었으므로 요청 사이에 쉬고, 실패하면 정해진 간격으로 다시 시도한다.
받은 파일은 `<inbox>/<key>.mp4.part` → MD5 · 크기 대조 → `<dest>/<key>.mp4` 로 옮긴다. 어긋난 파일은 `<quarantine>/` 로 옮기고 멈춘다.
이미 dest 에 있는 파일은 MD5 를 다시 재서 맞으면 건너뛴다(이어 받기 · --resume).
"""
import hashlib
import os
import shutil
import subprocess
import time

CURL = "/usr/bin/curl"


class DownloadStop(Exception):
    def __init__(self, rc, msg):
        super().__init__(msg)
        self.rc = rc


def md5_file(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url, dst, ua, timeout_s):
    p = subprocess.run([CURL, "-sS", "-L", "--fail", "-A", ua, "--max-time", str(timeout_s), "-o", dst, "-w", "%{http_code}", url],
                       capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()[:200]


def download_all(rows, dest, inbox, quarantine, cfg, log):
    """rows: testset rows. cfg: config dataverse 칸. log(dict)에 영상별 기록을 쌓는다(이름 없이). 반환: {key: 경로}."""
    os.makedirs(dest, exist_ok=True)
    os.makedirs(inbox, exist_ok=True)
    out = {}
    tot = 0
    t_all = time.time()
    for i, r in enumerate(rows, 1):
        key = r["video_key"]
        final = os.path.join(dest, key + ".mp4")
        rec = {"file_id": r["file_id"], "md5_expected": r["md5"], "size_expected": r["filesize"], "tries": []}
        if os.path.exists(final):
            m = md5_file(final)
            if m == r["md5"] and os.path.getsize(final) == r["filesize"]:
                rec.update({"status": "already", "md5": m})
                log[key] = rec
                out[key] = final
                continue
            raise DownloadStop(3, f"{key}: 이미 있는 파일의 MD5/크기가 목록과 다르다 — 멈춘다(지우지 않는다)")
        url = cfg["access_url"].format(id=r["file_id"])
        part = os.path.join(inbox, key + ".mp4.part")
        ok = False
        for k, wait in enumerate([0] + list(cfg["retry_backoff_s"])):
            if wait:
                time.sleep(wait)
            t0 = time.time()
            rc, code, err = fetch(url, part, cfg["user_agent"], cfg["timeout_s"])
            rec["tries"].append({"rc": rc, "http": code, "sec": round(time.time() - t0, 1), "err": err if rc else ""})
            if rc == 0:
                ok = True
                break
        if not ok:
            log[key] = rec
            raise DownloadStop(14, f"{key}: 받지 못했다(시도 {len(rec['tries'])}번 · 마지막 HTTP {rec['tries'][-1]['http']}) — 멈춘다")
        size = os.path.getsize(part)
        m = md5_file(part)
        rec.update({"md5": m, "size": size})
        if m != r["md5"] or size != r["filesize"]:
            os.makedirs(quarantine, exist_ok=True)
            shutil.move(part, os.path.join(quarantine, key + ".mp4.bad"))
            rec["status"] = "md5_or_size_mismatch"
            log[key] = rec
            raise DownloadStop(3, f"{key}: MD5/크기가 공개 목록과 다르다(받은 {m[:8]}… {size} B · 목록 {r['md5'][:8]}… {r['filesize']} B) — 멈춘다")
        os.replace(part, final)
        rec["status"] = "ok"
        log[key] = rec
        out[key] = final
        tot += size
        print(f"받기 {i}/{len(rows)} {key} {size / 1e6:.1f} MB MD5 맞음 · 누적 {tot / 1e9:.2f} GB · {time.time() - t_all:.0f}s", flush=True)
        if i < len(rows):
            time.sleep(cfg["pause_s"])
    return out
