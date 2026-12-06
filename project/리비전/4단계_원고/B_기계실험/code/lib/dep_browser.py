# -*- coding: utf-8 -*-
"""배포 파이프라인 — 실제 Chrome(Playwright channel="chrome", headless, 임시 프로필)에서 배포 페이지 하니스 사본을 돈다.

고정한 것(재설계서 v0.4 6-1 «배포 파이프라인» · 안 B 6-1):
  MediaPipe tasks-vision 1.0.1 · pose_landmarker_lite float16/1 · CPU delegate · VIDEO 모드 · numPoses 3 · 15 fps 격자 seek ·
  영상마다 landmarker 를 새로 만든다(__resetLM) · **전역 단조증가 타임스탬프**(TS 를 영상이 바뀌어도 0 으로 돌리지 않는다 —
  하니스 사본 E1 · __GLOBAL_TS) · 영상은 파일 선택(blob URL — http.server 로 영상을 주면 seek 가 조용히 실패한다 · 하니스 README ⑤) ·
  frame_guard 단언(1차 안전장치 그대로).
  외부 파일 넷(vision_bundle.mjs · wasm js · wasm · lite.task)은 page.route 로 ~/pose_models/mp_web_tv101/ 의 사본을 준다.
  사본 지문은 돌기 전에 단언하고, 그 밖의 바깥 요청은 막고(abort) 기록한다 — 막힌 요청이 하나라도 있으면 실패로 남긴다.
교수님이 쓰는 Chrome 의 창 · 탭 · 프로필은 건드리지 않는다(Playwright 가 새 임시 프로필로 따로 띄운다 · 끝나면 닫는다).

쓰는 법(환경: ~/pose_models/mp_heavy/venv/bin/python — playwright 1.63):
  python dep_browser.py run   --site <site> --vendor <폴더> --manifest items.json --out <폴더> [--mode VIDEO|IMAGE] [--global-ts 1|0]
  python dep_browser.py probe --site <site> --manifest items.json --out <폴더>        ← 추정 없이 열어 보기(MediaPipe 를 부르지 않는다)
  python dep_browser.py fh1test --site <site> --inp <rgba.json> --out <json>       ← FH1 JS ↔ Python 같은지(시험용)
  items.json = [{"key": …, "path": …, "ex": "arm"|"knee"}]
"""
import argparse
import base64
import functools
import hashlib
import http.server
import json
import os
import socketserver
import sys
import threading
import time

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import frame_guard as FG  # noqa: E402  (1차 02_하니스/frame_guard.py 의 그대로 사본)

VENDOR_MAP = {   # 페이지가 받는 주소 → (사본 안 경로, content-type, sha256)
    "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.0.1/vision_bundle.mjs":
        ("npm/@mediapipe/tasks-vision@1.0.1/vision_bundle.mjs", "text/javascript",
         "d885630c297c0b20b1fe86096cb06291c4c8080876f27852e724f24ac603713f"),
    "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.0.1/wasm/vision_wasm_internal.js":
        ("npm/@mediapipe/tasks-vision@1.0.1/wasm/vision_wasm_internal.js", "text/javascript",
         "e170ee67dd4e16c1a6fcd8840a206687e5a59b22c20e4a902bc445b095454d73"),
    "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.0.1/wasm/vision_wasm_internal.wasm":
        ("npm/@mediapipe/tasks-vision@1.0.1/wasm/vision_wasm_internal.wasm", "application/wasm",
         "8da277a733926eacd0474b8704b36742d6ec3231c57a860c5b889dff8f1df886"),
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task":
        ("gcs/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task", "application/octet-stream",
         "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"),
}

JS_META = """(() => { const v=document.querySelector('video'); return {vw:v.videoWidth, vh:v.videoHeight, dur:v.duration,
  err: v.error ? {code:v.error.code, msg:v.error.message} : null, status: document.getElementById('status') ? document.getElementById('status').textContent : null}; })()"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(site):
    handler = functools.partial(Quiet, directory=site)
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, srv.server_address[1]


def load_vendor(vdir):
    out = {}
    for url, (rel, ctype, want) in VENDOR_MAP.items():
        body = open(os.path.join(vdir, rel), "rb").read()
        got = hashlib.sha256(body).hexdigest()
        if got != want:
            raise SystemExit(f"⛔ 웹 런타임 사본 지문이 다르다: {rel} {got[:16]} ≠ {want[:16]}")
        out[url] = (body, ctype, got)
    return out


# MediaPipe tasks-vision 1.0.1 이 landmarker 를 닫을 때(lm.close — 하니스의 __resetLM) 보내는 사용 기록(POST · application/x-protobuf ·
# 121 B · 판 문자열 «1.0.1» — 2026-11-14 23:4x 잰 값). 자산이 아니라 결과와 무관하다 → 막고(밖으로 나가지 않는다) 따로 센다. 실패로 치지 않는다.
TELEMETRY_PREFIX = ("https://odml.pa.googleapis.com/",)


def install_routes(ctx, port, vendor, log):
    local = f"http://127.0.0.1:{port}/"
    log.setdefault("telemetry_blocked", [])

    def handle(route, request):
        u = request.url
        if u.startswith(local):
            log["local"] += 1
            return route.continue_()
        if u in vendor:
            body, ctype, sha = vendor[u]
            log["vendored"].append({"url": u, "bytes": len(body), "sha256": sha})
            return route.fulfill(status=200, body=body, headers={"Content-Type": ctype, "Access-Control-Allow-Origin": "*"})
        if u.startswith(TELEMETRY_PREFIX):
            pd = request.post_data_buffer or b""
            log["telemetry_blocked"].append({"url": u[:120], "method": request.method, "bytes": len(pd),
                                             "ctype": request.headers.get("content-type")})
            return route.abort()
        log["blocked"].append(u[:200])
        return route.abort()
    ctx.route("**/*", handle)


def launch(p):
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context()
    return b, ctx


def env_record(b, pg):
    return {"browser_version": b.version, "userAgent": pg.evaluate("navigator.userAgent"),
            "playwright": __import__("importlib.metadata").metadata.version("playwright")}


def cmd_run(a):
    items = json.load(open(a.manifest))
    os.makedirs(a.out, exist_ok=True)
    vendor = load_vendor(a.vendor)
    fh1_js = open(os.path.join(a.site, "fh1.js"), encoding="utf-8").read()
    srv, port = serve(a.site)
    netlog = {"local": 0, "vendored": [], "blocked": []}
    errs, cons = [], []
    ts_all = []
    summary = {"mode": a.mode, "global_ts": bool(a.global_ts), "n_items": len(items), "done": 0, "not_opened": 0,
               "guard_fatal": 0, "timeouts": 0}
    with sync_playwright() as p:
        b, ctx = launch(p)
        install_routes(ctx, port, vendor, netlog)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        pg.on("console", lambda m: cons.append(m.text[:200]) if m.type in ("error", "warning") else None)
        # 실행 모드 · 전역 TS 는 페이지 스크립트가 돌기 전에 정한다(init 이 읽는다)
        pg.add_init_script(f"window.__MODE={json.dumps(a.mode)}; window.__GLOBAL_TS={'true' if a.global_ts else 'false'}; "
                           f"window.__tsLog=[];")
        pg.goto(f"http://127.0.0.1:{port}/", wait_until="load")
        pg.wait_for_function("document.getElementById('status').textContent.includes('준비됐습니다')", timeout=120000)
        pg.evaluate("window.__dumpLM=true")
        FG.install(pg)
        pg.evaluate(fh1_js)
        pg.evaluate("window.__fh1.install(document.querySelector('video'))")
        envr = env_record(b, pg)
        print("UA", envr["userAgent"], "· Chrome", envr["browser_version"], "· mode", a.mode, "· globalTS", bool(a.global_ts), flush=True)
        for i, it in enumerate(items, 1):
            dst = os.path.join(a.out, it["key"] + ".json")
            if os.path.exists(dst):
                continue
            pg.evaluate("window.__result=null; window.__dumpAll=[]")
            pg.evaluate("window.__resetLM()")
            pg.wait_for_timeout(900)
            pg.click('button.ex[data-ex="%s"]' % it["ex"])
            FG.reset(pg)
            pg.evaluate("window.__fh1.reset()")
            ts_before = pg.evaluate("window.__tsLog.length")
            pg.set_input_files("#file", [])
            t0 = time.time()
            pg.set_input_files("#file", it["path"])
            rec = {"key": it["key"], "ex": it["ex"], "mode": a.mode, "global_ts": bool(a.global_ts)}
            try:
                pg.wait_for_function("window.__result!=null || document.getElementById('status').textContent.includes('읽지 못했')",
                                     timeout=a.timeout * 1000)
            except Exception as e:
                rec["err"] = "timeout " + str(e)[:150]
                summary["timeouts"] += 1
            rec["sec"] = round(time.time() - t0, 2)
            rec["chrome_meta"] = pg.evaluate(JS_META)
            r = pg.evaluate("window.__result")
            if r is None:
                rec["opened"] = False
                summary["not_opened"] += 1
                json.dump(rec, open(dst, "w"), ensure_ascii=False)
                print(f"dep {i}/{len(items)} {it['key']} NOT OPENED {rec['chrome_meta'].get('err')} {rec['sec']}s", flush=True)
                continue
            rec["opened"] = True
            rec["result"] = {k: r[k] for k in ("video", "quality", "judgment", "rawLM", "lmIndex", "aspect")}
            rec["dumpAll"] = pg.evaluate("window.__dumpAll")
            ts_v = pg.evaluate(f"window.__tsLog.slice({ts_before})")
            rec["ts_first"], rec["ts_last"], rec["ts_n"] = (ts_v[0] if ts_v else None), (ts_v[-1] if ts_v else None), len(ts_v)
            ts_all.extend(ts_v)
            info = FG.read(pg)
            fatal, g = FG.verdict(info, [f["p"] for f in (r.get("rawLM") or [])])
            rec["guard"] = g
            rec["fh1"] = pg.evaluate("window.__fh1.read()")
            if fatal:
                summary["guard_fatal"] += 1
                json.dump(rec, open(os.path.join(a.out, "_guard_fail_" + it["key"] + ".json"), "w"), ensure_ascii=False)
                print(f"dep {i}/{len(items)} {it['key']} GUARD FATAL: " + " / ".join(g["fatal"]), flush=True)
                continue
            tmp = dst + ".part"
            with open(tmp, "w") as fh:
                json.dump(rec, fh)
            os.replace(tmp, dst)
            summary["done"] += 1
            print(f"dep {i}/{len(items)} {it['key']} ok det {r['quality']['detRate']} seeked {g['n_seeked']} hashU {g['hash_unique']} "
                  f"TS {rec['ts_first']}..{rec['ts_last']} {rec['sec']}s", flush=True)
        ctx.close()
        b.close()
    srv.shutdown()
    # 전역 단조증가 단언 — 이 실행에서 detectForVideo 에 넘긴 TS 전부(영상 경계 포함)
    inc = all(b2 > a2 for a2, b2 in zip(ts_all, ts_all[1:]))
    resets = [k for k, (a2, b2) in enumerate(zip(ts_all, ts_all[1:])) if b2 <= a2]
    summary.update({"env": envr, "net": {"local": netlog["local"], "vendored": netlog["vendored"][:8],
                                          "n_vendored": len(netlog["vendored"]), "blocked": netlog["blocked"],
                                          "telemetry_blocked": len(netlog.get("telemetry_blocked", [])),
                                          "telemetry_sample": netlog.get("telemetry_blocked", [])[:2]},
                    "ts_check": {"n": len(ts_all), "strictly_increasing": inc, "n_nonincreasing_steps": len(resets),
                                 "first_bad_steps": resets[:5]},
                    "js_errors": errs[:10], "console": cons[:10]})
    json.dump(summary, open(os.path.join(a.out, "_run_summary.json"), "w"), ensure_ascii=False, indent=1)
    print("TS 전역 단조증가:", inc, "· 비증가 걸음", len(resets), "· 막힌 바깥 요청", len(netlog["blocked"]),
          "· 막은 사용 기록(MediaPipe)", len(netlog.get("telemetry_blocked", [])), "· JS 오류", len(errs), flush=True)
    bad = (netlog["blocked"] or errs or summary["guard_fatal"] or summary["timeouts"]) or (a.global_ts and not inc)
    sys.exit(3 if bad else 0)


PROBE_HTML = """<!doctype html><meta charset="utf-8"><title>probe</title>
<input type="file" id="file"><video id="v" muted playsinline></video><p id="status">ready</p>
<script>
const v=document.getElementById('v');
document.getElementById('file').onchange=async e=>{
  const f=e.target.files[0]; if(!f) return;
  window.__probe=null; const out={size:f.size};
  v.src=URL.createObjectURL(f);
  try{ await new Promise((res,rej)=>{ v.onloadedmetadata=res; v.onerror=()=>rej(new Error('error')); });
  }catch(err){ out.opened=false; out.err=v.error?{code:v.error.code,msg:v.error.message}:String(err); window.__probe=out; return; }
  out.vw=v.videoWidth; out.vh=v.videoHeight; out.dur=v.duration;
  out.seekEnd=v.seekable.length? v.seekable.end(0):0;
  const marks=[0, v.duration/2, Math.max(0, v.duration-0.2)]; out.seeks=[];
  for(const t of marks){
    v.currentTime=t;
    const ok=await Promise.race([new Promise(r=>{v.onseeked=()=>r(true);}), new Promise(r=>setTimeout(()=>r(false),15000))]);
    const row={t, ok, ct:v.currentTime, rs:v.readyState};
    if(ok && v.readyState>=2 && v.videoWidth>0){
      const c=document.createElement('canvas'); c.width=v.videoWidth; c.height=v.videoHeight;
      const x=c.getContext('2d',{willReadFrequently:true}); x.drawImage(v,0,0);
      const vec=window.__fh1.vecFromRGBA(x.getImageData(0,0,c.width,c.height).data,c.width,c.height);
      let s=0, mx=0; for(const q of vec){ s+=q; if(q>mx) mx=q; } row.fh1=window.__fh1.fnv(vec); row.mean=s/vec.length; row.max=mx;
    }
    out.seeks.push(row);
  }
  out.opened = out.vw>0 && out.vh>0 && out.dur>0 && out.seekEnd>0 && out.seeks.every(s=>s.ok && s.rs>=2 && s.max>0);
  window.__probe=out;
};
</script>"""


def cmd_probe(a):
    """추정 없이 열어 보기 — <video> 에 넣고 메타 · seek 세 곳 · 그린 화소가 비지 않았는지만 본다(MediaPipe 를 부르지 않는다)."""
    items = json.load(open(a.manifest))
    os.makedirs(a.out, exist_ok=True)
    pdir = os.path.join(a.out, "_probe_site")
    os.makedirs(pdir, exist_ok=True)
    open(os.path.join(pdir, "index.html"), "w", encoding="utf-8").write(PROBE_HTML)
    fh1_js = open(os.path.join(a.site, "fh1.js"), encoding="utf-8").read()
    srv, port = serve(pdir)
    netlog = {"local": 0, "vendored": [], "blocked": []}
    res = []
    with sync_playwright() as p:
        b, ctx = launch(p)
        install_routes(ctx, port, {}, netlog)
        pg = ctx.new_page()
        pg.goto(f"http://127.0.0.1:{port}/", wait_until="load")
        pg.evaluate(fh1_js)
        envr = env_record(b, pg)
        for it in items:
            pg.evaluate("window.__probe=null")
            pg.set_input_files("#file", [])
            t0 = time.time()
            pg.set_input_files("#file", it["path"])
            try:
                pg.wait_for_function("window.__probe!=null", timeout=120000)
                r = pg.evaluate("window.__probe")
            except Exception as e:
                r = {"opened": False, "err": "timeout " + str(e)[:120]}
            r["key"] = it["key"]
            r["sec"] = round(time.time() - t0, 2)
            res.append(r)
            print(f"probe {it['key']} opened={r.get('opened')} {r.get('vw')}x{r.get('vh')} dur={r.get('dur')} err={r.get('err')}", flush=True)
        ctx.close()
        b.close()
    srv.shutdown()
    json.dump({"env": envr, "net": netlog, "rows": res}, open(os.path.join(a.out, "browser_probe.json"), "w"), ensure_ascii=False, indent=1)
    sys.exit(0)


def cmd_fh1test(a):
    """시험용: Python 이 만든 RGBA 를 브라우저 FH1 에 넣어 같은 값이 나오는지."""
    inp = json.load(open(a.inp))
    fh1_js = open(os.path.join(a.site, "fh1.js"), encoding="utf-8").read()
    pdir = os.path.join(os.path.dirname(os.path.abspath(a.out)), "_fh1_site")
    os.makedirs(pdir, exist_ok=True)
    open(os.path.join(pdir, "index.html"), "w").write("<!doctype html><meta charset=utf-8><p>fh1</p>")
    srv, port = serve(pdir)
    out = []
    with sync_playwright() as p:
        b, ctx = launch(p)
        install_routes(ctx, port, {}, {"local": 0, "vendored": [], "blocked": []})
        pg = ctx.new_page()
        pg.goto(f"http://127.0.0.1:{port}/", wait_until="load")
        pg.evaluate(fh1_js)
        for c in inp["cases"]:
            r = pg.evaluate("""([b64, W, H]) => { const s=atob(b64); const d=new Uint8ClampedArray(s.length);
                for(let i=0;i<s.length;i++) d[i]=s.charCodeAt(i);
                const v=window.__fh1.vecFromRGBA(d,W,H); return {hex: window.__fh1.hex(v), fnv: window.__fh1.fnv(v)}; }""",
                            [c["rgba_b64"], c["W"], c["H"]])
            out.append(r)
        ctx.close()
        b.close()
    srv.shutdown()
    json.dump({"cases": out}, open(a.out, "w"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "probe", "fh1test"])
    ap.add_argument("--site", required=True)
    ap.add_argument("--vendor", default=os.path.expanduser("~/pose_models/mp_web_tv101"))
    ap.add_argument("--manifest")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="VIDEO", choices=["VIDEO", "IMAGE"])
    ap.add_argument("--global-ts", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--inp")
    a = ap.parse_args()
    {"run": cmd_run, "probe": cmd_probe, "fh1test": cmd_fh1test}[a.cmd](a)


if __name__ == "__main__":
    main()
