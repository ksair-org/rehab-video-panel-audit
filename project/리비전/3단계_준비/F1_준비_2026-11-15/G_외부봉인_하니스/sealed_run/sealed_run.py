#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""외부 봉인 실행 — MobiPhysio 시험 집합에 참조 · 배포 두 자세 추정 파이프라인을 한 번 돌리고 출력을 봉인한다.

재설계서 v0.4 3-2 규칙 6 · 7(192 · 193행) · 6-1(393–400행) · 6-3(412행) · 9-1(752행 F1a). 단계(행 번호는 이 파일):
  S0 사전 점검   설계서 지문 · 코드 목록 지문(= F1a 값 --expect-codelist) · 하니스 페이지 = make_site(원본) · «결정 전» 칸 없음 ·
                 E01 정의 갈래(② 면 외부 시험을 하지 않는다) · 전원(AC) · 회선(집이면 exam_guard → VERDICT=OK)
  S1 시험 집합   rules.json + Dataverse 목록 + 표본 파일 이름 → testset.json (라벨 CSV 는 읽지 않는다 · 파일 이름 · 성별 코드는 싣지 않는다)
  S2 받기        Dataverse 공개 MD5 · 크기 대조 — 하나라도 어긋나면 멈춘다(rc 3)
  S3 열어 보기   ffprobe · OpenCV · Chrome(추정 없이) → 모두 열리면 «받은 그대로», 하나라도 안 열리면 전부 F-a 변환(그 뒤 다시 열어 봄)
  S4 참조        RTMPose-x + YOLOX-m (격자 프레임만 추론 · 조각 cfg.ref.shards 개 동시)
  S5 배포        실제 Chrome headless · 하니스 사본 · VIDEO · 전역 단조증가 TS · frame_guard
  S6 특징 · H3   공통 사람 선택 → 1차 v2 특징(같은 코드) → H3 점수 · 짝 규칙용 실패 표시
  S7 봉인        run_env · inputs.sha256 · MANIFEST.sha256 · 묶음 지문 · SEALED.json · 쓰기 금지
  S8 시각 증명   --stamp 면 `ots stamp MANIFEST.sha256` · 아니면 명령만 찍는다
종료 코드: 0 끝 · 2 인자 · 3 MD5/크기 어긋남 · 4 이미 봉인됨(덮어쓰지 않음) · 5 봉인 안 된 폴더에 --resume 없음 · 6 코드 목록 지문 다름 ·
  7 «결정 전» 칸 · 8 전원(배터리) · 9 회선(시험 중 · 확인 실패) · 10 F-a 변환/다시 열기 실패 · 11–13 시험 집합 수 · 14 받기 실패 ·
  15 배포 실행 안전장치(frame_guard · TS · 막힌 요청 · JS 오류) · 16 하위 단계 실패 · 17 E01 정의 갈래 ② · 18 설계서 · 하니스 지문 다름
쓰는 법은 ../실행_한줄.md. 환경: 참조 환경 python(~/pose_models/rtmpose_x/.venv/bin/python).
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "lib")
sys.path.insert(0, LIB)
sys.path.insert(0, HERE)
import dataverse as DV  # noqa: E402
import features_h3 as FH  # noqa: E402
import make_codelist as MC  # noqa: E402
import probe_py as PP  # noqa: E402
import seal as SL  # noqa: E402
import testset as TS  # noqa: E402

UNDECIDED_KEYS = ["open_rule", "selection", "h3_score", "chrome_version_policy"]


class Die(Exception):
    def __init__(self, rc, msg):
        super().__init__(msg)
        self.rc = rc


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def say(*a):
    print(f"[{now()}]", *a, flush=True)


def sha256_file(p):
    return SL.sha256_file(p)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


class Journal:
    def __init__(self, path):
        self.path = path

    def add(self, **kw):
        kw["at"] = now()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def run_child(cmd, logpath, env=None):
    """하위 단계 — 출력을 로그 파일과 화면에 함께 흘린다. 반환 rc."""
    with open(logpath, "a", encoding="utf-8") as lf:
        lf.write(f"# {now()} {' '.join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd))}\n")
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, bufsize=1)
        for ln in p.stdout:
            lf.write(ln)
            sys.stdout.write("    " + ln)
        sys.stdout.flush()
        return p.wait()


def decided(cfg, key, mode):
    cell = cfg[key]
    if cell.get("값") is not None:
        return cell["값"], "값"
    if mode == "test":
        return cell.get("추천"), "추천(test 모드)"
    return None, "결정 전"


def pmset():
    r = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True)
    first = (r.stdout.splitlines() or [""])[0]
    return {"ac": "AC Power" in first, "line": first.strip(), "detail": " ".join(r.stdout.split())[:160]}


def versions(cfg, chrome_env=None):
    P = cfg["paths"]

    def out(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip()
        except Exception as e:  # noqa: BLE001
            return f"확인 불가({e})"
    ref = out([P["py_ref"], "-I", "-c", "import sys,numpy,cv2,rtmlib,onnxruntime;print(sys.version.split()[0],numpy.__version__,cv2.__version__,"
               "getattr(rtmlib,'__version__','?'),onnxruntime.__version__)"]).split()
    brw = out([P["py_browser"], "-I", "-c", "import sys,importlib.metadata as m;print(sys.version.split()[0],m.version('playwright'))"]).split()
    return {"python_ref": ref[0] if ref else None, "numpy": ref[1] if len(ref) > 1 else None, "cv2": ref[2] if len(ref) > 2 else None,
            "rtmlib": ref[3] if len(ref) > 3 else None, "onnxruntime": ref[4] if len(ref) > 4 else None,
            "python_browser": brw[0] if brw else None, "playwright": brw[1] if len(brw) > 1 else None,
            "chrome": chrome_env,
            "ffmpeg": out(["/opt/homebrew/bin/ffmpeg", "-hide_banner", "-version"]).splitlines()[0:1],
            "ffprobe": out(["/opt/homebrew/bin/ffprobe", "-hide_banner", "-version"]).splitlines()[0:1],
            "curl": out(["/usr/bin/curl", "--version"]).splitlines()[0:1],
            "ots": out([P["ots_bin"], "--version"]).splitlines()[0:1],
            "macos": out(["/usr/bin/sw_vers", "-productVersion"]), "build": out(["/usr/bin/sw_vers", "-buildVersion"]),
            "machine": platform.machine(), "hw_model": out(["/usr/sbin/sysctl", "-n", "hw.model"]),
            "cpu": out(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"]), "memsize": out(["/usr/sbin/sysctl", "-n", "hw.memsize"])}


# ---------------------------------------------------------------- S0
def s0_preflight(a, cfg, out, J):
    P = cfg["paths"]
    rep = {}
    # 설계서 지문
    dd = os.path.join(P["new_root"], cfg["design_doc"]["경로"])
    got = sha256_file(dd)
    rep["design_doc_sha256"] = got
    if got != cfg["design_doc"]["sha256"]:
        raise Die(18, f"재설계서 지문이 설정과 다르다: {got[:16]} ≠ {cfg['design_doc']['sha256'][:16]}")
    # 하니스 페이지 = make_site(원본)
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "index.html")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "make_site.py"), P["page_original"], tmp], capture_output=True, text=True)
        if r.returncode != 0:
            raise Die(18, "make_site.py 실패: " + r.stdout.strip()[-200:])
        same = open(tmp, "rb").read() == open(os.path.join(HERE, "site", "index.html"), "rb").read()
    rep["harness_page_rebuild_equal"] = same
    if not same:
        raise Die(18, "site/index.html 이 make_site(배포 페이지 원본)와 다르다")
    # 코드 목록
    body, csha, n = MC.build(cfg)
    open(os.path.join(out, "_run", "codelist.sha256"), "wb").write(body)
    rep["codelist_sha256"] = csha
    rep["codelist_files"] = n
    if a.mode == "sealed" and csha != a.expect_codelist:
        raise Die(6, f"코드 목록 지문이 F1a 값과 다르다: {csha[:16]} ≠ {a.expect_codelist[:16]} — 무엇이 바뀌었는지 _run/codelist.sha256 과 F1a 목록을 diff 한다")
    if a.mode == "test" and a.expect_codelist and csha != a.expect_codelist:
        raise Die(6, f"(test) 코드 목록 지문 다름: {csha[:16]} ≠ {a.expect_codelist[:16]}")
    # «결정 전» 칸
    undec = []
    for k in UNDECIDED_KEYS:
        v, src = decided(cfg, k, a.mode)
        rep[f"decided_{k}"] = src
        if v is None and not (a.mode == "test" and k == "h3_score"):
            undec.append(k)
    rules = json.load(open(a.rules or P["rules"]))
    br = TS.val(rules["test_set"]["e01_definition_branch"])
    rep["e01_definition_branch"] = br
    if br is None and a.mode == "sealed":
        undec.append("rules.test_set.e01_definition_branch")
    if undec:
        raise Die(7, "«결정 전» 칸이 남았다: " + ", ".join(undec))
    if br == "②":
        raise Die(17, "E01 정의 갈래 ② — 외부 시험을 하지 않는다(3-2 규칙 1 · 189행). 파이프라인을 돌리지 않는다.")
    # 전원
    pw = pmset()
    rep["power_start"] = pw
    if cfg["preflight"]["require_ac_power"] and not pw["ac"]:
        if a.mode == "sealed":
            raise Die(8, "배터리 전원이다 — AC 에 꽂고 다시(브리프 전원 규칙)")
        say("⚠️ (test) 배터리 전원 — 연기 시험만 허용")
    # 회선
    if a.mode == "sealed" or a.check_network:
        home = subprocess.run(cfg["preflight"]["home_probe"], capture_output=True).returncode == 0
        rep["home"] = home
        if home:
            g = subprocess.run(cfg["preflight"]["exam_guard"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            ok = cfg["preflight"]["exam_guard_ok"] in g.stdout
            rep["exam_guard"] = {"rc": g.returncode, "ok": ok, "tail": g.stdout.strip().splitlines()[-1:] if g.stdout else []}
            if not ok:
                raise Die(9, "집 회선이고 exam_guard 가 VERDICT=OK 가 아니다(시험 중이거나 확인 실패) — 받지 않는다(3-2 규칙 7)")
        else:
            rep["exam_guard"] = "집 밖 — 집 회선 걱정 없음(3-2 규칙 7 은 집 회선을 잰다)"
    J.add(step="S0", **{k: v for k, v in rep.items() if k != "power_start"})
    return rep


# ---------------------------------------------------------------- S3
def write_items(path, rows, root, ex):
    items = [{"key": r["video_key"], "path": os.path.join(root, r["video_key"] + ".mp4"), "ex": ex} for r in rows]
    json.dump(items, open(path, "w"), ensure_ascii=False)
    return items


def open_check(a, cfg, out, rows, in_dir, tag, open_rule, ex):
    P = cfg["paths"]
    items_p = os.path.join(out, "_run", f"items_{tag}.json")
    write_items(items_p, rows, in_dir, ex)
    py_out = os.path.join(out, f"open_check_{tag}_py.json")
    rc = run_child([P["py_ref"], "-I", os.path.join(LIB, "probe_py.py"), "--manifest", items_p, "--out", py_out],
                   os.path.join(out, "_run", f"S3_{tag}_py.log"))
    if rc != 0:
        raise Die(16, f"probe_py 실패 rc={rc}")
    br_dir = os.path.join(out, f"open_check_{tag}_browser")
    rc = run_child([P["py_browser"], "-I", os.path.join(LIB, "dep_browser.py"), "probe", "--site", os.path.join(HERE, "site"),
                    "--manifest", items_p, "--out", br_dir], os.path.join(out, "_run", f"S3_{tag}_browser.log"))
    if rc != 0:
        raise Die(16, f"브라우저 열어 보기 실패 rc={rc}")
    py = json.load(open(py_out))["rows"]
    brj = json.load(open(os.path.join(br_dir, "browser_probe.json")))
    br = {r["key"]: r for r in brj["rows"]}
    dec = {}
    for r in rows:
        k = r["video_key"]
        ok, why = PP.decide_open(py[k], br.get(k), open_rule)
        dec[k] = {"opened": ok, "why": why}
    n_bad = sum(1 for v in dec.values() if not v["opened"])
    res = {"tag": tag, "n": len(rows), "n_not_opened": n_bad, "rows": dec, "browser_env": brj.get("env"),
           "browser_blocked_requests": len(brj.get("net", {}).get("blocked", [])),
           "containers": sorted({py[r["video_key"]]["ffprobe"].get("format_name") or "?" for r in rows}),
           "codecs": sorted({py[r["video_key"]]["ffprobe"].get("codec") or "?" for r in rows})}
    json.dump(res, open(os.path.join(out, f"open_check_{tag}.json"), "w"), ensure_ascii=False, indent=1)
    return res


# ---------------------------------------------------------------- S4 · S5
def s4_ref(cfg, out, items_p, shards, J):
    P = cfg["paths"]
    procs = []
    for k in range(shards):
        logp = os.path.join(out, "_run", f"S4_ref_shard{k}.log")
        lf = open(logp, "a", encoding="utf-8")
        cmd = [P["py_ref"], "-I", os.path.join(LIB, "ref_pipeline.py"), "--manifest", items_p, "--out", os.path.join(out, "ref"),
               "--all-frames", "0", "--rgb", "1", "--shard", f"{k}/{shards}", "--weights", P["weights"]]
        procs.append((subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT), lf, logp))
    say(f"S4 참조 — 조각 {shards}개 동시(로그 _run/S4_ref_shard*.log)")
    rcs = []
    for p, lf, logp in procs:
        rcs.append(p.wait())
        lf.close()
        tail = open(logp, encoding="utf-8").read().strip().splitlines()[-1:] if os.path.exists(logp) else []
        say("  조각 끝 rc", rcs[-1], "·", tail[0] if tail else "")
    J.add(step="S4", rcs=rcs)
    if any(rcs):
        raise Die(16, f"참조 실행 실패 rc={rcs}")


def s5_dep(cfg, out, items_p, J):
    P = cfg["paths"]
    rc = run_child([P["py_browser"], "-I", os.path.join(LIB, "dep_browser.py"), "run", "--site", os.path.join(HERE, "site"),
                    "--vendor", P["vendor"], "--manifest", items_p, "--out", os.path.join(out, "dep"),
                    "--mode", cfg["dep"]["mode"], "--global-ts", "1" if cfg["dep"]["global_ts"] else "0",
                    "--timeout", str(cfg["dep"]["timeout_s"])], os.path.join(out, "_run", "S5_dep.log"))
    J.add(step="S5", rc=rc)
    if rc == 3:
        raise Die(15, "배포 실행 안전장치가 걸렸다(frame_guard · 전역 TS · 막힌 바깥 요청 · JS 오류 · 시간 초과) — dep/_run_summary.json")
    if rc != 0:
        raise Die(16, f"배포 실행 실패 rc={rc}")


# ---------------------------------------------------------------- S6
def s6_score(cfg, a, out, rows, form, ex, J):
    sel, _ = decided(cfg, "selection", a.mode)
    h3, h3src = decided(cfg, "h3_score", a.mode)
    res, feats, fails = [], [], {}
    for r in rows:
        k = r["video_key"]
        dp, rp = os.path.join(out, "dep", k + ".json"), os.path.join(out, "ref", k + ".json")
        dep = json.load(open(dp)) if os.path.exists(dp) else None
        ref = json.load(open(rp)) if os.path.exists(rp) else None
        s = FH.score_video(k, dep, ref, sel, h3, ex)
        st = s.get("sel_dep") or {}
        res.append({"performer": r["performer"], "video_key": k, "condition": r["condition"], "view": r["view"], "exercise": r["exercise"],
                    "in_main": r["in_main"], "in_sens": r["in_sens"], "input_form": form,
                    "score_ref": s["score_ref"], "score_dep": s["score_dep"], "fail_ref": s["fail_ref"], "fail_dep": s["fail_dep"],
                    "why_ref": s["why_ref"], "why_dep": s["why_dep"], "n_grid_ref": s["n_grid_ref"], "n_grid_dep": s["n_grid_dep"],
                    "det_ref": (s["feat_ref"] or {}).get("detRate"), "det_dep": (dep or {}).get("result", {}).get("quality", {}).get("detRate"),
                    "sel_single": st.get("single"), "sel_chosen": st.get("chosen"), "sel_no_box": st.get("no_box"),
                    "sel_zero_overlap": st.get("zero_overlap"), "sel_nonzero_index": st.get("nonzero_index")})
        for pipe, f in (("rtmpose", s["feat_ref"]), ("mediapipe", s["feat_dep"])):
            if f:
                feats.append({"video_key": k, "pipeline": pipe, **{c: f.get(c) for c in ("TL", "side", "travel", "upN", "downN", "pathGap",
                                                                                         "kneeRise", "n", "detRate")}})
        if s["fail_ref"] or s["fail_dep"]:
            fails[k] = {"fail_ref": s["fail_ref"], "why_ref": s["why_ref"], "fail_dep": s["fail_dep"], "why_dep": s["why_dep"]}
    cols = list(res[0].keys()) if res else []
    with open(os.path.join(out, "H3_봉인출력_기계.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(res)
    fcols = ["video_key", "pipeline", "TL", "side", "travel", "upN", "downN", "pathGap", "kneeRise", "n", "detRate"]
    with open(os.path.join(out, "features_기계.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fcols)
        w.writeheader()
        w.writerows(feats)
    summ = {"n": len(res), "fail_ref": sum(x["fail_ref"] for x in res), "fail_dep": sum(x["fail_dep"] for x in res),
            "h3_source": h3src, "by_branch": {b: {"n": sum(x[f"in_{b}"] for x in res),
                                                   "fail_ref": sum(x["fail_ref"] for x in res if x[f"in_{b}"]),
                                                   "fail_dep": sum(x["fail_dep"] for x in res if x[f"in_{b}"])} for b in ("main", "sens")},
            "rows": fails}
    json.dump(summ, open(os.path.join(out, "failures.json"), "w"), ensure_ascii=False, indent=1)
    J.add(step="S6", n=len(res), fail_ref=summ["fail_ref"], fail_dep=summ["fail_dep"], h3=h3src)
    return summ


# ---------------------------------------------------------------- main
def parse():
    ap = argparse.ArgumentParser(description="외부 봉인 실행(MobiPhysio 시험 집합) — ../실행_한줄.md")
    ap.add_argument("--out", required=True, help="봉인 출력 폴더(없거나 비어 있어야 한다 · 이어 하려면 --resume)")
    ap.add_argument("--mode", choices=["sealed", "test"], required=True)
    ap.add_argument("--config", default=os.path.join(HERE, "config_sealed.json"))
    ap.add_argument("--expect-codelist", default=None, help="F1a 에 적힌 코드 목록 지문(sealed 모드 필수)")
    ap.add_argument("--sample-dir", default=None, help="이미 본 표본 폴더(파일 이름만 읽는다)")
    ap.add_argument("--resume", action="store_true", help="봉인 안 된 폴더에서 이어 하기(영상별 출력이 있으면 건너뜀)")
    ap.add_argument("--stamp", action="store_true", help="봉인 직후 ots stamp(3-2 규칙 6 «즉시 · 손 0»)")
    # test 모드 전용(sealed 모드에서 주면 거부)
    ap.add_argument("--rules", default=None)
    ap.add_argument("--listing", nargs="*", default=None)
    ap.add_argument("--access-url", default=None)
    ap.add_argument("--ots-bin", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--check-network", action="store_true")
    ap.add_argument("--shards", type=int, default=None)
    ap.add_argument("--stop-after", default=None, choices=["S1", "S2", "S3", "S4", "S5", "S6"])
    return ap.parse_args()


def main():
    a = parse()
    cfg = json.load(open(a.config))
    out = os.path.abspath(a.out)
    base = os.path.basename(out.rstrip("/"))
    t0 = time.time()
    try:
        if a.mode == "sealed":
            bad = [n for n in ("rules", "listing", "access_url", "ots_bin", "limit", "shards", "stop_after") if getattr(a, n)]
            if bad:
                raise Die(2, "sealed 모드에서는 시험용 인자를 쓸 수 없다: " + ", ".join(bad))
            if base.startswith("TEST_"):
                raise Die(2, "sealed 모드의 출력 폴더 이름이 TEST_ 로 시작한다")
            if not a.expect_codelist or len(a.expect_codelist) != 64:
                raise Die(2, "sealed 모드는 --expect-codelist <F1a 코드 목록 sha256 64자> 가 필요하다")
        elif not base.startswith("TEST_"):
            raise Die(2, "test 모드의 출력 폴더 이름은 TEST_ 로 시작해야 한다(진짜 봉인과 섞이지 않게)")
        if os.path.exists(os.path.join(out, "SEALED.json")):
            raise Die(4, "이미 봉인된 폴더다 — 덮어쓰지 않는다(다시 돌리려면 새 폴더 · 교수님 결정)")
        if os.path.isdir(out) and os.listdir(out) and not a.resume:
            raise Die(5, "폴더가 비어 있지 않고 봉인도 안 됐다 — 이어 하려면 --resume, 새로 하려면 새 폴더")
        os.makedirs(os.path.join(out, "_run"), exist_ok=True)
        J = Journal(os.path.join(out, "_run", "진행_기록.jsonl"))
        J.add(step="start", mode=a.mode, resume=a.resume, argv=[x for x in sys.argv[1:] if not x.startswith("/")])
        say(f"시작 · 모드 {a.mode} · 출력 {base}")
        P = cfg["paths"]
        # S0
        pre = s0_preflight(a, cfg, out, J)
        say("S0 끝 · 코드 목록", pre["codelist_sha256"][:16], f"({pre['codelist_files']} 파일) · 전원", pre["power_start"]["line"])
        # S1
        listing = a.listing if a.listing is not None else P["listing"]
        rules_p = a.rules or P["rules"]
        try:
            ts = TS.build(rules_p, listing, a.sample_dir)
        except TS.Stop as e:
            raise Die(e.rc, "시험 집합: " + str(e))
        rows = ts["rows"][: a.limit] if (a.mode == "test" and a.limit) else ts["rows"]
        json.dump(ts, open(os.path.join(out, "testset.json"), "w"), ensure_ascii=False, indent=1)
        J.add(step="S1", base=ts["base_n"], main=ts["branches"]["main"]["n"], sens=ts["branches"]["sens"]["n"], rows=len(rows))
        say(f"S1 시험 집합 · 바탕 {ts['base_n']} · 주 {ts['branches']['main']['n']}편/{ts['branches']['main']['K']}명 · "
            f"민감도 {ts['branches']['sens']['n']}편/{ts['branches']['sens']['K']}명 · 받을 {len(rows)}편 {ts['bytes_total'] / 1e9:.2f} GB")
        if a.stop_after == "S1":
            return 0
        # S2
        dvc = dict(cfg["dataverse"])
        if a.access_url:
            dvc["access_url"] = a.access_url
        if a.mode == "test":
            dvc["pause_s"] = min(dvc["pause_s"], 0.2)
            dvc["retry_backoff_s"] = [1]
        dl_log = {}
        try:
            DV.download_all(rows, os.path.join(out, "inputs"), os.path.join(out, "_inbox"), os.path.join(out, "_quarantine"), dvc, dl_log)
        except DV.DownloadStop as e:
            json.dump(dl_log, open(os.path.join(out, "download_log.json"), "w"), ensure_ascii=False, indent=1)
            raise Die(e.rc, "받기: " + str(e))
        json.dump(dl_log, open(os.path.join(out, "download_log.json"), "w"), ensure_ascii=False, indent=1)
        J.add(step="S2", n=len(dl_log))
        say("S2 받기 끝 ·", len(dl_log), "편 MD5 · 크기 모두 맞음")
        if a.stop_after == "S2":
            return 0
        # S3
        open_rule, _ = decided(cfg, "open_rule", a.mode)
        ex = cfg["exercise_key"]["값"]
        oc = open_check(a, cfg, out, rows, os.path.join(out, "inputs"), "received", open_rule, ex)
        chrome = (oc.get("browser_env") or {}).get("browser_version")
        pol, _ = decided(cfg, "chrome_version_policy", a.mode)
        if pol == "require_equal" and chrome != cfg["chrome_version_policy"].get("f1a_expected"):
            raise Die(16, f"Chrome 판 {chrome} ≠ F1a {cfg['chrome_version_policy'].get('f1a_expected')}(require_equal)")
        if oc["browser_blocked_requests"]:
            raise Die(15, "열어 보기 페이지가 바깥 요청을 했다")
        if oc["n_not_opened"] == 0:
            form, in_dir = "as_received", os.path.join(out, "inputs")
            say(f"S3 열어 보기 · {len(rows)}편 모두 열림 → 받은 그대로 · 컨테이너 {oc['containers']} · 코덱 {oc['codecs']}")
        else:
            say(f"S3 열어 보기 · 열리지 않음 {oc['n_not_opened']}/{len(rows)} → 시험 집합 전부 F-a 변환(6-1 394행)")
            items_p = os.path.join(out, "_run", "items_fa_src.json")
            write_items(items_p, rows, os.path.join(out, "inputs"), ex)
            rc = run_child([P["py_ref"], "-I", os.path.join(LIB, "convert_fa.py"), "--manifest", items_p, "--outdir",
                            os.path.join(out, "inputs_fa"), "--log", os.path.join(out, "fa_log.json")], os.path.join(out, "_run", "S3_fa.log"))
            if rc != 0:
                raise Die(10, f"F-a 변환 실패 rc={rc} — fa_log.json")
            oc2 = open_check(a, cfg, out, rows, os.path.join(out, "inputs_fa"), "fa", open_rule, ex)
            if oc2["n_not_opened"]:
                raise Die(10, f"F-a 변환본도 열리지 않음 {oc2['n_not_opened']}편 — 멈춘다")
            form, in_dir = "F-a", os.path.join(out, "inputs_fa")
            say("S3 F-a 변환본 모두 열림")
        J.add(step="S3", form=form, n_not_opened=oc["n_not_opened"], chrome=chrome)
        if a.stop_after == "S3":
            return 0
        # S4 · S5
        items_p = os.path.join(out, "_run", "items_run.json")
        write_items(items_p, rows, in_dir, ex)
        s4_ref(cfg, out, items_p, a.shards or cfg["ref"]["shards"], J)
        miss = [r["video_key"] for r in rows if not os.path.exists(os.path.join(out, "ref", r["video_key"] + ".json"))]
        if miss:
            raise Die(16, f"참조 출력이 빠진 영상 {len(miss)}편")
        if a.stop_after == "S4":
            return 0
        s5_dep(cfg, out, items_p, J)
        if a.stop_after == "S5":
            return 0
        # S6
        fs = s6_score(cfg, a, out, rows, form, ex, J)
        say(f"S6 특징 · H3 · 실패 참조 {fs['fail_ref']} · 배포 {fs['fail_dep']} / {fs['n']} · H3 규칙 {fs['h3_source']}")
        if a.stop_after == "S6":
            return 0
        # S7
        dep_sum = json.load(open(os.path.join(out, "dep", "_run_summary.json")))
        env = {"versions": versions(cfg, dep_sum.get("env")), "power_start": pre["power_start"], "power_end": pmset(),
               "codelist_sha256": pre["codelist_sha256"], "config_sha256": sha256_file(a.config), "rules_sha256": ts["rules_sha256"],
               "listing_sha256": ts["listing_sha256"], "testset_sha256": sha256_file(os.path.join(out, "testset.json")),
               "design_doc_sha256": pre["design_doc_sha256"], "input_form": form, "n_videos": len(rows),
               "decided_sources": {k: pre.get(f"decided_{k}") for k in UNDECIDED_KEYS}, "e01_definition_branch": pre["e01_definition_branch"],
               "dep_ts_check": dep_sum.get("ts_check"), "dep_net": {"n_vendored": dep_sum.get("net", {}).get("n_vendored"),
                                                                  "blocked": len(dep_sum.get("net", {}).get("blocked", [])),
                                                                  "telemetry_blocked": dep_sum.get("net", {}).get("telemetry_blocked")},
               "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0)), "finished": now(), "sec_total": round(time.time() - t0, 1)}
        json.dump(env, open(os.path.join(out, "run_env.json"), "w"), ensure_ascii=False, indent=1)
        SL.write_inputs_list(out, "inputs", "inputs.sha256")
        if form == "F-a":
            SL.write_inputs_list(out, "inputs_fa", "inputs_fa.sha256")
        J.add(step="S7", note="봉인 직전")
        sealed = SL.seal(out, "SEALED" if a.mode == "sealed" else "TEST",
                         {"codelist_sha256": pre["codelist_sha256"], "config_sha256": env["config_sha256"], "rules_sha256": ts["rules_sha256"],
                          "testset_sha256": env["testset_sha256"], "input_form": form, "n_videos": len(rows),
                          "fail_ref": fs["fail_ref"], "fail_dep": fs["fail_dep"], "chrome": chrome})
        ok, vr = SL.verify_manifest(out)
        if not ok:
            raise Die(16, f"봉인 직후 MANIFEST 다시 재기가 어긋났다: {vr}")
        nro = SL.make_readonly(out)
        say(f"S7 봉인 · 묶음 지문 {sealed['bundle_sha256']} · 파일 {sealed['n_files']} · 쓰기 금지 {nro}")
        # S8
        ots_bin = a.ots_bin or P["ots_bin"]
        if a.stamp:
            rc, msg = SL.ots_stamp(out, ots_bin)
            say(f"S8 ots stamp rc={rc} · {msg[:160]}")
            if rc != 0:
                say("⚠️ OTS 실패 — 봉인은 그대로. 아래 명령을 다시 돌린다:", sealed["ots_command"].replace("ots ", ots_bin + " ", 1))
        else:
            say("S8 시각 증명 명령(지금 돌리지 않았다):", sealed["ots_command"].replace("ots ", ots_bin + " ", 1))
        say(f"끝 · {time.time() - t0:.0f}s")
        return 0
    except Die as e:
        say(f"⛔ 멈춤 rc={e.rc} · {e}")
        try:
            Journal(os.path.join(out, "_run", "진행_기록.jsonl")).add(step="stop", rc=e.rc, msg=str(e))
        except Exception:  # noqa: BLE001
            pass
        return e.rc


if __name__ == "__main__":
    sys.exit(main())
