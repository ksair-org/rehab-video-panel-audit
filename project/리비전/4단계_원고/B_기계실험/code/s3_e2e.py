# -*- coding: utf-8 -*-
"""S3 — 실제 Chrome 에서 «영상 → 배포 판정»을 끝에서 끝으로(담당 B · 2026-11-16 · F1a A-5.9 S3 · 심사자 3의 9번).

무엇을 도나
  * 배포 페이지 원본(02_하니스/시스템/index.html — 지문 단언 · 고치지 않은 바이트 그대로)을 영상마다 **새 페이지**로 연다
    (사용자 한 사람이 페이지를 열어 영상 하나를 넣는 꼴 · 페이지 코드가 TS 를 34 부터 34 씩 올린다 · __resetLM 을 부르지 않는다).
  * 외부 파일 넷(MediaPipe tasks-vision 1.0.1 · lite 모델)은 G 하니스와 같은 사본을 page.route 로 준다(lib/dep_browser.load_vendor ·
    install_routes 재사용 — 지문 단언 · 그 밖의 바깥 요청은 막고 센다).
  * 페이지가 이미 가진 검증 갈고리 `window.__dumpLM = true` 만 켠다(배포 페이지 316–317 · 436행 — 사용자 내보내기에는 싣지 않는 칸).
  * 운동 단추를 누르고 파일 선택으로 영상을 넣는다 → 페이지가 낸 `window.__result`(화면 판정 · 품질 게이트 · rawLM)를 읽는다.
  * 같은 rawLM 에서 JS 짝(lib/features_twin.js — H 의 h3_score.js 사본)을 **그 Chrome 안에서** 돌린 특징과
    Python 정본(lib/v2/features.py — 사전고정 해시)의 특징을 견준다(F1a ¶2.6 «Python canonical, JavaScript twin»).
  * 프레임 처리 안정성: 격자 수(페이지와 같은 부동소수 누적으로 Chrome 이 잰 길이에서 계산) · 처리 수(상태 글 «n프레임 중») ·
    자세 잡은 수 · seek 표본(frame_guard) · VideoFrame 시각(fh1) — 빠진 표본 · 같은 프레임 연속 · 시각 역행을 센다.
    TS 단조성은 페이지 코드가 정한다(325행 «TS+=34» · 새 페이지마다 0 에서 시작 — 이 실행은 __resetLM 을 부르지 않는다):
    처리 수 = seek 표본 수 = 격자 수 이면 TS 가 처리 프레임마다 한 번씩 엄격히 올랐다.
  * 지연 · 메모리는 재지 않는다(재설계서 6-5 (나) · F1a S3 «범위 밖»).
출력
  <work>/rec/<vid>.json   영상별 기록(rawLM · 프레임 시각 — 로컬 중간물 · 공개하지 않는다)
  <out>/S3_브라우저.csv    영상 × 문항 한 줄(담당 A 입력 꼴 + 칸 몇 개 — 출력_규격.md)
  <out>/S3_브라우저_영상.csv 영상 한 줄(화면 판정 · 게이트 · 프레임 안정성)
  <work>/_s3_summary.json 실행 요약(환경 · 막힌 요청 · 오류 · 대조 결과)
음성 대조: --perturb <크기> 를 주면 JS 에 넣는 rawLM 의 손목 · 발목 x 좌표 하나에 그 크기를 더한다 → JS ≠ Python 을 잡아야 한다(시험용).
쓰는 법(환경: ~/pose_models/mp_heavy/venv/bin/python — playwright 1.63):
  python s3_e2e.py [--items items.json] [--limit N] [--work <폴더>] [--out <폴더>] [--perturb 0]
종료: 0 = 모든 영상 기록 · 막힌 요청 0 · JS 오류 0 · 문턱 뒤집힘 0 · 허용 차 초과 0 / 3 = 그중 하나라도 어긋남
"""
import argparse
import csv
import json
import math
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "lib"))
import b_common as BC  # noqa: E402
import features_h3 as FH  # noqa: E402
import frame_guard as FG  # noqa: E402

FEATS = {"arm": ("pathGap", "upN", "downN", "travel"), "knee": ("kneeRise", "upN", "downN", "travel")}
# 허용 차 — 특징 척도(main 조건 배포 쪽 212편의 사분위 범위)의 1e-6 배. 같은 좌표 · 같은 알고리즘의 배정밀도 계산이라
# 맞으면 0 또는 ~1e-15 이고, 틀리면 척도의 몇 % 단위로 벌어진다(음성 대조 --perturb 가 보인다). «결정 전 — 추천값»(실험_계획.md).
TOL_REL = 1e-6
STATUS_DONE = "분석 끝."


def grid_count(dur):
    """배포 페이지 322행 for(let t=0; t<dur-1e-3; t+=step) 와 같은 부동소수 누적(JS number = IEEE 배정밀도 = Python float)."""
    n, t, step = 0, 0.0, 1 / 15
    while t < dur - 1e-3:
        n += 1
        t += step
    return n


def tolerances(out_dir):
    """main 조건 배포 쪽(mediapipe) 특징의 사분위 범위 × TOL_REL. main 요약이 없으면 1e-9 를 쓴다(기록에 남긴다)."""
    p = os.path.join(out_dir, "WLU_기계_main.csv")
    tol, src = {}, {}
    vals = {}
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding="utf-8")):
            if r["pipeline"] == "mediapipe" and r["value"] != "":
                vals.setdefault(r["feature"], []).append(float(r["value"]))
    for f in ("pathGap", "upN", "downN", "travel", "kneeRise"):
        v = sorted(vals.get(f, []))
        if len(v) >= 8:
            q1, q3 = v[int(round(0.25 * (len(v) - 1)))], v[int(round(0.75 * (len(v) - 1)))]
            tol[f], src[f] = TOL_REL * (q3 - q1), f"1e-6 × IQR(main mediapipe, n={len(v)}) = 1e-6 × {q3 - q1:.6g}"
        else:
            tol[f], src[f] = 1e-9, "main 요약 없음 — 고정 1e-9"
    return tol, src


def frame_stability(dur, n_done, n_det, fg, fh):
    rows = (fh or {}).get("rows") or []
    vts = [r.get("vf_ts") for r in rows]
    have = [x for x in vts if x is not None]
    same = sum(1 for a, b in zip(have, have[1:]) if b == a)
    back = sum(1 for a, b in zip(have, have[1:]) if b < a)
    n_grid = grid_count(dur) if dur else None
    return {"frames_total": n_grid, "frames_done": n_done, "frames_det": n_det,
            "seeked": (fg or {}).get("n_seeked"), "seek_blank": (fg or {}).get("n_blank"),
            "vf_missing": len(vts) - len(have), "vf_repeat": same, "vf_backward": back,
            "processed_ratio": (round(n_done / n_grid, 6) if n_grid else ""),
            "ts_monotonic_by_code": int(bool(n_grid) and n_done == n_grid and (fg or {}).get("n_seeked") == n_grid)}


def parse_status(s):
    """«분석 끝. n프레임 중 m프레임에서 자세를 잡았습니다.» → (n, m)."""
    try:
        a = s.split(STATUS_DONE, 1)[1]
        n = int(a.split("프레임 중")[0].strip())
        m = int(a.split("프레임 중")[1].split("프레임에서")[0].strip())
        return n, m
    except Exception:
        return None, None


def first_round_flags(f, ex, th):
    out = {}
    for iid, exs, feat, thk, d in BC.MACHINE_ITEMS:
        if ex in exs and thk and f is not None and f.get(feat) is not None:
            out[iid] = int(f[feat] >= th[thk])
    return out


def run(a):
    import dep_browser as DB                       # playwright 가 있는 환경에서만(단위 시험은 REF 환경)
    from playwright.sync_api import sync_playwright
    items = BC.load_items(a.items, a.limit, a.keys.split(",") if a.keys else None)
    if BC.sha256(BC.DEPLOYED_PAGE) != BC.DEPLOYED_PAGE_SHA:
        raise SystemExit("⛔ 배포 페이지 지문이 다르다 — 멈춘다")
    th = BC.thresholds()
    tol, tol_src = tolerances(a.out)
    work = a.work
    site = os.path.join(work, "site")
    os.makedirs(site, exist_ok=True)
    os.makedirs(os.path.join(work, "rec"), exist_ok=True)
    shutil.copyfile(BC.DEPLOYED_PAGE, os.path.join(site, "index.html"))
    if BC.sha256(os.path.join(site, "index.html")) != BC.DEPLOYED_PAGE_SHA:
        raise SystemExit("⛔ 복사한 배포 페이지 지문이 다르다")
    twin = open(os.path.join(BC.LIB, "features_twin.js"), encoding="utf-8").read()
    twin_inject = "(() => { const module = undefined; " + twin + "\n window.__twin = { features, h3Score }; return 'ok'; })()"
    fh1_js = open(os.path.join(BC.SITE, "fh1.js"), encoding="utf-8").read()
    vendor = DB.load_vendor(BC.VENDOR)
    srv, port = DB.serve(site)
    net = {"local": 0, "vendored": [], "blocked": []}
    errs, summary = [], {"n_items": len(items), "done": 0, "not_opened": 0, "timeouts": 0, "perturb": a.perturb}
    rows, vrows = [], []
    with sync_playwright() as p:
        b, ctx = DB.launch(p)
        DB.install_routes(ctx, port, vendor, net)
        env = None
        for n, it in enumerate(items, 1):
            vid, ex = it["key"], it["ex"]
            rp = os.path.join(work, "rec", vid + ".json")
            if os.path.exists(rp) and not a.perturb:
                rec = json.load(open(rp))
            else:
                pg = ctx.new_page()
                pe = []
                pg.on("pageerror", lambda e, pe=pe: pe.append(str(e)[:300]))
                pg.goto(f"http://127.0.0.1:{port}/", wait_until="load")
                pg.wait_for_function("document.getElementById('status').textContent.includes('준비됐습니다')", timeout=120000)
                if env is None:
                    env = DB.env_record(b, pg)
                pg.evaluate("window.__dumpLM=true")
                FG.install(pg)
                pg.evaluate(fh1_js)
                pg.evaluate("window.__fh1.install(document.querySelector('video'))")
                if pg.evaluate(twin_inject) != "ok":
                    raise SystemExit("⛔ JS 짝을 넣지 못했다")
                pg.click('button.ex[data-ex="%s"]' % ex)
                t0 = time.time()
                pg.set_input_files("#file", it["path"])
                rec = {"key": vid, "ex": ex}
                try:
                    pg.wait_for_function("window.__result!=null || document.getElementById('status').textContent.includes('읽지 못했')",
                                         timeout=a.timeout * 1000)
                except Exception as e:
                    rec["err"] = "timeout " + str(e)[:120]
                    summary["timeouts"] += 1
                rec["sec_wall"] = round(time.time() - t0, 2)       # 기록만(지연 측정이 아니다 — 하니스 오버헤드 포함)
                rec["meta"] = pg.evaluate(DB.JS_META)
                r = pg.evaluate("window.__result")
                if r is not None:
                    rec["result"] = {k: r.get(k) for k in ("video", "quality", "judgment", "rawLM", "lmIndex", "aspect")}
                    d = {"id": vid, "ex": ex, "aspect": r["aspect"], "rawLM": r["rawLM"], "quality": r["quality"]}
                    if a.perturb:
                        d = json.loads(json.dumps(d))
                        if d["rawLM"]:
                            j = 4 if ex == "arm" else 10                 # lmIndex 15(왼 손목) · 27(왼 발목) 의 자리
                            k = len(d["rawLM"]) // 2
                            d["rawLM"][k]["p"][j][0] += a.perturb
                    rec["feat_js"] = pg.evaluate("(d) => window.__twin.features(d)", d)
                    rec["fg"] = FG.verdict(FG.read(pg), [f["p"] for f in (r.get("rawLM") or [])])[1]
                    rec["fh1"] = pg.evaluate("window.__fh1.read()")
                rec["page_errors"] = pe
                errs += pe
                pg.close()
                if not a.perturb:
                    json.dump(rec, open(rp + ".part", "w"))
                    os.replace(rp + ".part", rp)
            res = rec.get("result")
            if res is None:
                summary["not_opened"] += 1
                vrows.append({"row_id": vid, "vid": vid, "ex": ex, "opened": 0, "fail": 1, "why_fail": rec.get("err") or "결과 없음(열지 못함)"})
                for iid, exs, feat, thk, dd in BC.MACHINE_ITEMS:
                    if ex in exs:
                        rows.append({"row_id": vid, "vid": vid, "ex": ex, "item_id": iid, "feature": feat, "fail": 1, "why_fail": "결과 없음"})
                continue
            summary["done"] += 1
            d = {"id": vid, "ex": ex, "aspect": res["aspect"], "rawLM": res["rawLM"], "quality": res["quality"]}
            fpy = FH.run_features(d)
            fjs = rec.get("feat_js")
            fl_py, fl_js = first_round_flags(fpy, ex, th), first_round_flags(fjs, ex, th)
            n_done, n_det = parse_status((rec.get("meta") or {}).get("status") or "")
            stab = frame_stability((rec.get("meta") or {}).get("dur"), n_done, n_det, rec.get("fg"), rec.get("fh1"))
            j = res.get("judgment") or {}
            q = res.get("quality") or {}
            app_v = "" if (not q.get("gatePassed") or j.get("passed") is None) else int(not j["passed"])
            vr = {"vid": vid, "ex": ex, "opened": 1, "fail": int(fpy is None), "why_fail": "" if fpy else "특징 계산 불가(프레임 < 5 · 몸통 길이 0)",
                  "app_gate": int(bool(q.get("gatePassed"))), "app_verdict": app_v,
                  "app_verdict_ungated": ("" if j.get("passed") is None else int(not j["passed"])),
                  "det_rate": q.get("detRate"),
                  "verdict_py": (int(any(fl_py.values())) if fpy else ""), "verdict_js": (int(any(fl_js.values())) if fjs else ""),
                  "n_flip": sum(1 for k in fl_py if fl_py.get(k) != fl_js.get(k)), "n_tol_exceed": 0}
            vr.update(stab)
            for iid, exs, feat, thk, dd in BC.MACHINE_ITEMS:
                if ex not in exs:
                    continue
                vp = None if fpy is None else fpy.get(feat)
                vj = None if fjs is None else fjs.get(feat)
                diff = (abs(vp - vj) if (vp is not None and vj is not None) else None)
                over = int(diff is not None and diff > tol[feat]) or int((vp is None) != (vj is None))
                vr["n_tol_exceed"] += over
                rows.append({"row_id": vid, "vid": vid, "ex": ex, "item_id": iid, "feature": feat,
                             "feat_py": "" if vp is None else repr(float(vp)), "feat_js": "" if vj is None else repr(float(vj)),
                             "abs_diff": "" if diff is None else repr(diff), "tol": tol[feat], "tol_exceed": over,
                             "threshold": "" if not thk else th[thk],
                             "verdict_py": fl_py.get(iid, ""), "verdict_js": fl_js.get(iid, ""),
                             "flip": int(thk is not None and fl_py.get(iid) != fl_js.get(iid)),
                             "frames_total": stab["frames_total"], "frames_done": stab["frames_done"],
                             "fail": int(vp is None), "why_fail": "" if vp is not None else "특징 없음"})
            rows.append({"row_id": vid, "vid": vid, "ex": ex, "item_id": "M_OVERALL", "feature": "any_flag(first-round rule)",
                         "verdict_py": vr["verdict_py"], "verdict_js": vr["verdict_js"], "verdict_app": vr["app_verdict"],
                         "flip": int(vr["verdict_py"] != vr["verdict_js"]), "frames_total": stab["frames_total"],
                         "frames_done": stab["frames_done"], "fail": vr["fail"], "why_fail": vr["why_fail"]})
            vrows.append(vr)
            if n % 10 == 0 or n == len(items):
                print(f"s3 {n}/{len(items)} · 뒤집힘 {sum(v.get('n_flip', 0) for v in vrows)} · 허용 차 초과 "
                      f"{sum(v.get('n_tol_exceed', 0) for v in vrows)}", flush=True)
        ctx.close()
        b.close()
    srv.shutdown()
    rcols = ["row_id", "vid", "ex", "item_id", "feature", "feat_py", "feat_js", "abs_diff", "tol", "tol_exceed", "threshold",
             "verdict_py", "verdict_js", "verdict_app", "flip", "frames_total", "frames_done", "fail", "why_fail"]
    vcols = ["vid", "ex", "opened", "fail", "why_fail", "app_gate", "app_verdict", "app_verdict_ungated", "det_rate",
             "verdict_py", "verdict_js", "n_flip", "n_tol_exceed", "frames_total", "frames_done", "frames_det", "seeked",
             "seek_blank", "vf_missing", "vf_repeat", "vf_backward", "processed_ratio", "ts_monotonic_by_code"]
    tag = "" if not a.perturb else "_음성대조"
    os.makedirs(a.out, exist_ok=True)
    for name, cols, rs in ((f"S3_브라우저{tag}.csv", rcols, rows), (f"S3_브라우저_영상{tag}.csv", vcols, vrows)):
        pth = os.path.join(a.out, name)
        with open(pth + ".part", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rs)
        os.replace(pth + ".part", pth)
    flips = sum(v.get("n_flip", 0) for v in vrows)
    over = sum(v.get("n_tol_exceed", 0) for v in vrows)
    summary.update({"env": env, "tol": tol, "tol_source": tol_src, "flips": flips, "tol_exceed": over,
                    "net": {"local": net["local"], "n_vendored": len(net["vendored"]), "blocked": len(net["blocked"]),
                            "telemetry_blocked": len(net.get("telemetry_blocked", []))},
                    "page_errors": len(errs), "frames_total_sum": sum(v.get("frames_total") or 0 for v in vrows),
                    "frames_done_sum": sum(v.get("frames_done") or 0 for v in vrows),
                    "ts_monotonic_by_code": sum(v.get("ts_monotonic_by_code", 0) for v in vrows),
                    "vf_missing": sum(v.get("vf_missing", 0) for v in vrows), "vf_repeat": sum(v.get("vf_repeat", 0) for v in vrows),
                    "vf_backward": sum(v.get("vf_backward", 0) for v in vrows)})
    json.dump(summary, open(os.path.join(work, f"_s3_summary{tag}.json"), "w"), ensure_ascii=False, indent=1)
    print(f"S3 끝 · 영상 {len(items)} · 기록 {summary['done']} · 열지 못함 {summary['not_opened']} · 시간 초과 {summary['timeouts']} · "
          f"문턱 뒤집힘 {flips} · 허용 차 초과 {over} · 격자 {summary['frames_total_sum']} · 처리 {summary['frames_done_sum']} · "
          f"TS 단조(코드+수) {summary['ts_monotonic_by_code']}/{summary['done']} · VideoFrame 없음 {summary['vf_missing']} · "
          f"같은 프레임 연속 {summary['vf_repeat']} · 역행 {summary['vf_backward']} · 막힌 요청 {summary['net']['blocked']} · "
          f"막은 사용 기록 {summary['net']['telemetry_blocked']} · 페이지 오류 {len(errs)}", flush=True)
    bad = summary["net"]["blocked"] or errs or summary["timeouts"] or summary["not_opened"] or flips or over
    return 3 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=BC.ITEMS_WLU)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--keys")
    ap.add_argument("--work", default=os.path.join(BC.WORK_DEFAULT, "S3"))
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--perturb", type=float, default=0.0)
    a = ap.parse_args()
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
