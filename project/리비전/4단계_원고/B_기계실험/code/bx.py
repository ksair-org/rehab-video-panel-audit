# -*- coding: utf-8 -*-
"""담당 B 실행기 — 조건 하나를 한 명령으로(파생 영상 → 참조 → 배포 → 요약) · 이어 돌리기 · 기록 (2026-11-16).

  python bx.py --cond <조건> [--items items.json] [--limit N] [--keys k1,k2] [--steps derive,ref,dep,sum]
               [--media-root <파생 영상 폴더>] [--work <프레임 단위 중간물>] [--out <공개 꼴 출력>] [--ref-shards 2]

조건 종류(conditions.json «kind»)마다 도는 단계:
  reencode · overlay_mask · downscale · fps · blur → derive(REF 환경 · CPU) → ref(GPU 잠금 · 조각 N 동시) → dep(Chrome 잠금) → sum
  masked_copy(F-c)                                 → ref → dep → sum   (입력 = 가린 사본 그대로)
  received(MobiPhysio «받은 그대로» · U5 뒤)          → ref → dep → sum   (입력 = items 의 path 그대로 · 파생 없음 · manifest 만)
  existing · existing_small · selection_default · existing_image · realign → sum 만(추론 없음 · 이미 있는 출력)
  from_s3(F-f) → code/s3_e2e.py 로 돈다 · not_rerun(F-h2) → 돌지 않는다(conditions.json 출처 칸)
잠금: ref 는 `/usr/bin/lockf -k ~/.gpu.lock`(전역 GPU 한 벌 — 이 맥의 무거운 추론과 겹치지 않게), dep 와 S3 는
  `_로컬중간물/.chrome.lock`(Chrome 하니스 둘이 겹치지 않게). 두 잠금은 서로 다르므로 ref 와 dep 는 다른 조건끼리 겹쳐 돌 수 있다.
이어 돌리기: derive 는 로그 JSON(이미 만든 영상 건너뜀) · ref · dep 는 <키>.json 이 있으면 건너뜀 · sum 은 매번 처음부터(추론 없음 · 수십 초).
같은 입력 → 같은 출력: 파생 인코딩은 bitexact(시험이 두 번 만든 바이트를 맞댄다) · ref 는 onnxruntime CPU(조각과 무관한 영상별 독립 계산) ·
  dep 는 영상마다 landmarker 를 새로 만든다(전역 단조 TS). 실행 기록 <work>/<조건>/run_record.json 에 코드 지문 · 조건 값 · 단계별 rc · 시각을 남긴다.
화면에는 수만 찍는다 — 하위 실행의 표준출력(영상 열쇠가 섞인다)은 <work>/<조건>/logs/ 에만 쓴다.
실행 기록(11-17 고침): 단계마다 잠금(<rr>.lock · fcntl.flock)을 쥐고 파일을 다시 읽어 «같은 start · 같은 pid» 줄만 바꿔 쓴다
  (임시 이름 <rr>.part.<pid>). 11-16 판은 시작 때 한 번 읽은 기록을 통째로 다시 써서, 같은 조건을 두 프로세스가 돌리면
  늦게 쓰는 쪽이 다른 쪽 줄을 지웠다(다음에_고칠것.md 1 · 212편 실행은 메인 래퍼가 같은 조건을 겹치지 않게 돌려 지워진 줄 0).
기다림(11-17 고침): derive 가 끝나면 <work>/<조건>/derive.done(rc · 영상 수 · items 지문)을 쓴다. 파생 조건의 dep 를 derive 없이
  부르면 derive.done 을 보고 덜 끝났으면 추론을 띄우지 않고 rc 5 로 끝낸다(배포 줄이 기다렸다 다시 부른다 — 실행_한줄.md 2).
종료: 0 = 모든 단계 rc 0 · 2 = 파생 이상 · 3 = 참조/배포 이상 · 4 = 쓸 수 없는 조건 · 5 = 기다림(derive 미완)
"""
import argparse
import datetime
import fcntl
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b_common as BC  # noqa: E402

DERIVE_KINDS = {"reencode", "overlay_mask", "downscale", "fps", "blur"}
INFER_KINDS = DERIVE_KINDS | {"masked_copy", "received"}
SUM_ONLY = {"existing", "existing_small", "selection_default", "existing_image", "realign"}
GPU_LOCK = os.path.expanduser("~/.gpu.lock")
CHROME_LOCK = os.path.join(BC.B, "_로컬중간물", ".chrome.lock")
LOCKF = "/usr/bin/lockf"


def env():
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def code_fingerprints():
    out = {}
    for root, _d, fs in os.walk(BC.CODE):
        if "__pycache__" in root:
            continue
        for f in sorted(fs):
            if f.endswith((".py", ".js", ".json", ".html")):
                p = os.path.join(root, f)
                out[os.path.relpath(p, BC.CODE)] = BC.sha256(p)[:16]
    return out


class RunRecord:
    """조건 하나의 실행 기록(run_record.json). 쓸 때마다 잠금 → 다시 읽기 → 이 프로세스 줄만 갈아 끼우기 → 원자적 바꿔치기."""

    def __init__(self, path, cond):
        self.path, self.cond = path, cond

    def note(self, run):
        with open(self.path + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                rr = json.load(open(self.path)) if os.path.exists(self.path) else {"cond": self.cond, "runs": []}
                me = (run.get("start"), run.get("pid"))
                rr["runs"] = [r for r in rr.get("runs", []) if (r.get("start"), r.get("pid")) != me] + [run]
                tmp = f"{self.path}.part.{os.getpid()}"
                with open(tmp, "w") as fh:
                    json.dump(rr, fh, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)


def derive_done_write(cw, items, items_sha, rc, made, bad):
    p = os.path.join(cw, "derive.done")
    with open(p + f".part.{os.getpid()}", "w") as fh:
        json.dump({"rc": rc, "n_items": len(items), "made": made, "bad": bad, "items_sha256": items_sha,
                   "at": datetime.datetime.now().isoformat(timespec="seconds")}, fh)
    os.replace(p + f".part.{os.getpid()}", p)


def derive_ready(cw, items, items_sha):
    """반환 (준비됨?, 까닭). 준비됨 = derive.done 이 있고 rc 0 · 이상 0 · 만든 수 = 영상 수 · 같은 items 지문."""
    p = os.path.join(cw, "derive.done")
    if not os.path.exists(p):
        return False, "derive.done 없음"
    d = json.load(open(p))
    if d.get("rc") != 0 or d.get("bad"):
        return False, f"derive rc {d.get('rc')} · 이상 {d.get('bad')}"
    if d.get("items_sha256") != items_sha:
        return False, "items 지문이 다르다"
    if d.get("made") != len(items) or d.get("n_items") != len(items):
        return False, f"만든 수 {d.get('made')} ≠ 영상 {len(items)}"
    return True, ""


def run_logged(cmd, log_path):
    with open(log_path, "a", encoding="utf-8") as lf:
        lf.write(f"\n=== {datetime.datetime.now().isoformat(timespec='seconds')} {' '.join(os.path.basename(c) for c in cmd[:4])}\n")
        lf.flush()
        p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env())
    return p.returncode


def ref_shards_main(a):
    """잠금 안에서 부르는 내부 단계 — 참조 파이프라인 조각 N 개를 동시에 돌리고 모두 기다린다."""
    procs = []
    for k in range(a.ref_shards):
        lf = open(os.path.join(a.logdir, f"ref_shard{k}.log"), "a")
        procs.append((subprocess.Popen([BC.PY_REF, "-B", "-I", os.path.join(BC.LIB, "ref_pipeline.py"), "--manifest", a.manifest,
                                        "--out", a.ref_out, "--all-frames", "0", "--shard", f"{k}/{a.ref_shards}"],
                                       stdout=lf, stderr=subprocess.STDOUT, env=env()), lf))
    rcs = []
    for p, lf in procs:
        rcs.append(p.wait())
        lf.close()
    return max(rcs) if rcs else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond")
    ap.add_argument("--items", default=BC.ITEMS_WLU)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--keys")
    ap.add_argument("--steps", default="derive,ref,dep,sum")
    ap.add_argument("--media-root", default=BC.MEDIA_DEFAULT)
    ap.add_argument("--work", default=BC.WORK_DEFAULT)
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--ref-shards", type=int, default=2)
    ap.add_argument("--yunet", default="auto", choices=("auto", "dets", "live"))
    ap.add_argument("--prefix", default="WLU", help="요약 파일 머리(WLU · MOBI) — out/<머리>_기계_<조건>.csv")
    ap.add_argument("--_ref_shards_inner", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--manifest", help=argparse.SUPPRESS)
    ap.add_argument("--ref-out", help=argparse.SUPPRESS)
    ap.add_argument("--logdir", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a._ref_shards_inner:
        return ref_shards_main(a)
    conds = BC.load_conditions()
    if a.cond not in conds or a.cond.startswith("_"):
        print(f"⛔ 모르는 조건: {a.cond}")
        return 4
    spec = conds[a.cond]
    kind = spec["kind"]
    if kind == "from_s3":
        print("F-f 는 code/s3_e2e.py 로 돈다(실행_한줄.md)")
        return 4
    if kind == "not_rerun":
        print("F-h2 는 다시 돌지 않는다 — conditions.json «출처» 칸")
        return 4
    steps = [s for s in a.steps.split(",") if s]
    items = BC.load_items(a.items, a.limit, a.keys.split(",") if a.keys else None)
    cw = os.path.join(a.work, a.cond)
    logdir = os.path.join(cw, "logs")
    os.makedirs(logdir, exist_ok=True)
    rec = RunRecord(os.path.join(cw, "run_record.json"), a.cond)
    run = {"start": datetime.datetime.now().isoformat(timespec="seconds"), "pid": os.getpid(), "spec": spec, "n_items": len(items),
           "items_sha256": BC.sha256(a.items)[:16], "limit": a.limit, "keys_n": (len(a.keys.split(",")) if a.keys else None),
           "code": code_fingerprints(), "steps": {}}
    sel_items = os.path.join(cw, "items_selected.json")
    with open(sel_items + f".part.{os.getpid()}", "w") as fh:          # 두 줄이 같은 조건 폴더에 동시에 써도 반쯤 쓴 파일을 읽지 않게
        json.dump(items, fh, ensure_ascii=False)
    os.replace(sel_items + f".part.{os.getpid()}", sel_items)
    sel_sha = BC.sha256(sel_items)[:16]
    rc_all = 0

    def note(step, rc, t0, **kw):
        run["steps"][step] = {"rc": rc, "sec": round(time.time() - t0, 1), **kw}
        rec.note(run)

    # 입력 목록(추론 단계가 읽는 manifest)
    if kind in DERIVE_KINDS:
        man = [{"key": it["key"], "ex": it["ex"], "path": os.path.join(a.media_root, a.cond, it["key"] + ".mp4")} for it in items]
    elif kind == "masked_copy":
        man = [{"key": it["key"], "ex": it["ex"], "path": it["masked_path"]} for it in items]
    elif kind == "received":
        man = [{"key": it["key"], "ex": it["ex"], "path": it["path"]} for it in items]
    else:
        man = []
    man_path = os.path.join(cw, "manifest.json")
    if man:
        with open(man_path + f".part.{os.getpid()}", "w") as fh:
            json.dump(man, fh, ensure_ascii=False)
        os.replace(man_path + f".part.{os.getpid()}", man_path)

    if "derive" in steps and kind in DERIVE_KINDS:
        t0 = time.time()
        rc = run_logged([BC.PY_REF, "-B", os.path.join(BC.CODE, "derive.py"), "--cond", a.cond, "--items", sel_items,
                         "--media-root", a.media_root, "--log", os.path.join(cw, "derive_log.json"), "--yunet", a.yunet],
                        os.path.join(logdir, "derive.log"))
        dl = json.load(open(os.path.join(cw, "derive_log.json")))["rows"]
        mine = [dl.get(it["key"]) for it in items]
        nbad = sum(1 for r in mine if (r is None or r.get("bad")))
        derive_done_write(cw, items, sel_sha, rc, sum(1 for r in mine if r and not r.get("bad")), nbad)
        note("derive", rc, t0, made=sum(1 for r in mine if r and not r.get("bad")), bad=nbad,
             unchanged=sum(1 for r in mine if r and r.get("unchanged_because")),
             frames_changed=sum((r or {}).get("frames_changed", 0) for r in mine))
        print(f"[{a.cond}] derive rc {rc} · 만든 영상 {len(items) - nbad} · 이상 {nbad} · {time.time() - t0:.0f}s", flush=True)
        if rc or nbad:
            return 2
    if "ref" in steps and kind in INFER_KINDS:
        t0 = time.time()
        missing = [m for m in man if not os.path.exists(m["path"])]
        if missing:
            print(f"[{a.cond}] ⛔ 입력 영상이 없다 {len(missing)}편 — derive 를 먼저", flush=True)
            return 3
        ref_out = os.path.join(cw, "ref")
        rc = run_logged([LOCKF, "-k", GPU_LOCK, BC.PY_REF, "-B", os.path.abspath(__file__), "--_ref_shards_inner",
                         "--manifest", man_path, "--ref-out", ref_out, "--logdir", logdir, "--ref-shards", str(a.ref_shards)],
                        os.path.join(logdir, "ref.log"))
        have = sum(1 for m in man if os.path.exists(os.path.join(ref_out, m["key"] + ".json")))
        note("ref", rc, t0, have=have)
        print(f"[{a.cond}] ref rc {rc} · 기록 {have}/{len(man)} · {time.time() - t0:.0f}s", flush=True)
        if rc or have != len(man):
            rc_all = 3
    if "dep" in steps and kind in DERIVE_KINDS and "derive" not in steps:
        ok, why = derive_ready(cw, items, sel_sha)
        if not ok:
            note("dep_wait", 5, time.time(), why=why)
            print(f"[{a.cond}] 기다림 — derive 미완({why}) · 배포를 띄우지 않음", flush=True)
            return 5
    if "dep" in steps and kind in INFER_KINDS:
        t0 = time.time()
        dep_out = os.path.join(cw, "dep")
        rc = run_logged([LOCKF, "-k", CHROME_LOCK, BC.PY_BROWSER, "-B", os.path.join(BC.LIB, "dep_browser.py"), "run",
                         "--site", BC.SITE, "--vendor", BC.VENDOR, "--manifest", man_path, "--out", dep_out,
                         "--mode", "VIDEO", "--global-ts", "1"], os.path.join(logdir, "dep.log"))
        have = sum(1 for m in man if os.path.exists(os.path.join(dep_out, m["key"] + ".json")))
        sm = json.load(open(os.path.join(dep_out, "_run_summary.json"))) if os.path.exists(os.path.join(dep_out, "_run_summary.json")) else {}
        tsc = sm.get("ts_check", {})
        note("dep", rc, t0, have=have, ts_strict=tsc.get("strictly_increasing"), ts_n=tsc.get("n"),
             blocked=len((sm.get("net") or {}).get("blocked", [])), guard_fatal=sm.get("guard_fatal"))
        print(f"[{a.cond}] dep rc {rc} · 기록 {have}/{len(man)} · TS 엄격 증가 {tsc.get('strictly_increasing')}({tsc.get('n')}) · "
              f"막힌 요청 {len((sm.get('net') or {}).get('blocked', []))} · guard_fatal {sm.get('guard_fatal')} · {time.time() - t0:.0f}s", flush=True)
        if rc or have != len(man):
            rc_all = 3
    if "sum" in steps and (kind in INFER_KINDS or kind in SUM_ONLY):
        t0 = time.time()
        import summarize as SM
        rows, vrows = SM.summarize(a.cond, items, a.work, a.out, prefix=a.prefix)
        nf = sum(1 for v in vrows if v["fail"])
        note("sum", 0, t0, rows=len(rows), vid_pipe=len(vrows), fail=nf)
        print(f"[{a.cond}] sum · 줄 {len(rows)} · 영상×파이프라인 {len(vrows)} · 실패 {nf} · {time.time() - t0:.0f}s", flush=True)
    run["end"] = datetime.datetime.now().isoformat(timespec="seconds")
    note("_end", rc_all, time.time())
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
