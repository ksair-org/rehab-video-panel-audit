# -*- coding: utf-8 -*-
"""배포 앱에 «실시간 피드백»이 없는지 — 코드 셈(정적) + 가짜 카메라로 켜 보기(동적) + 양성 대조 (담당 B · 2026-11-16).

정의: 실시간 피드백 = 카메라 스트림이 붙어 있는 동안(녹화 중) 자세 추정을 부르거나 그 결과를 사용자에게 내보내는 길.
정적: 배포 페이지 원본(지문 단언)에서 ① 자세 추정 호출(detectForVideo · detect() 의 수와 자리 ② 그 호출에 닿는 길(analyse ← loadAndRun ←
  파일 선택 · rec.onstop) ③ 프레임마다 도는 장치(requestAnimationFrame · requestVideoFrameCallback · setInterval · setTimeout) ④ 소리 ·
  진동 · 알림(speechSynthesis · AudioContext · new Audio · vibrate · Notification) ⑤ 바깥 전송(fetch · XMLHttpRequest · WebSocket · sendBeacon)을 센다.
양성 대조: 같은 페이지 사본에 «녹화 중 requestAnimationFrame 으로 detectForVideo 를 부르는 고리»를 넣으면 같은 규칙이 잡는가.
동적(--dynamic): Playwright channel="chrome" 별도 인스턴스 · 가짜 카메라(--use-fake-device-for-media-stream)로 «웹캠으로 촬영»을 눌러
  3초 동안 0.2초마다 상태 글을 읽는다 — 녹화 중에 «분석 중»이 한 번도 나오지 않고, «촬영 끝내고 판정» 뒤에야 나오는지.
출력: <out>/점검_배포앱_실시간없음.json (수만) · 화면에 요약 한 줄. 종료 0 = 실시간 길 없음 + 양성 대조가 잡음 · 1 = 아니다.
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "lib"))
import b_common as BC  # noqa: E402

FRAME_LOOPS = ("requestAnimationFrame", "requestVideoFrameCallback", "setInterval", "setTimeout")
OUTPUTS = ("speechSynthesis", "AudioContext", "new Audio", "vibrate", "Notification")
NET = ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon")
POSE = ("detectForVideo", ".detect(")


def static_counts(src):
    c = {k: src.count(k) for k in POSE + FRAME_LOOPS + OUTPUTS + NET}
    # 자세 추정 호출이 들어 있는 함수 이름과 그 함수를 부르는 자리
    fn_of = {}
    for m in re.finditer(r"(?:async\s+)?function\s+(\w+)\s*\(", src):
        fn_of[m.start()] = m.group(1)
    starts = sorted(fn_of)

    def enclosing(pos):
        f = None
        for s in starts:
            if s < pos:
                f = fn_of[s]
        return f
    pose_fns = sorted({enclosing(m.start()) for k in POSE for m in re.finditer(re.escape(k), src)} - {None})
    callers = {}
    lines = src.split("\n")
    for fn in sorted(set(pose_fns) | {"analyse", "loadAndRun"}):
        callers[fn] = [ln.strip()[:100] for ln in lines
                       if re.search(r"\b" + fn + r"\(", ln) and not re.search(r"function\s+" + fn + r"\s*\(", ln)]
    return c, pose_fns, callers


def verdict(c, pose_fns, callers):
    """실시간 길이 없으면 True — 프레임 고리 0 · 소리 · 알림 0 · 자세 추정은 analyse 안에만 · analyse 는 loadAndRun 에서만 ·
    loadAndRun 은 파일 선택 · rec.onstop(녹화가 끝난 뒤)에서만."""
    reasons = []
    if any(c[k] for k in FRAME_LOOPS):
        reasons.append("프레임 고리 장치가 있다")
    if any(c[k] for k in OUTPUTS):
        reasons.append("소리 · 진동 · 알림 장치가 있다")
    if pose_fns != ["analyse"]:
        reasons.append(f"자세 추정이 analyse 밖에도 있다: {pose_fns}")
    a = [x for x in callers.get("analyse", []) if x]
    if not all("await analyse" in x or "analyse(name)" in x for x in a):
        reasons.append("analyse 를 부르는 다른 자리가 있다")
    lr = [x for x in callers.get("loadAndRun", []) if x]
    if not (len(lr) == 2 and any("onchange" in x or "files[0]" in x for x in lr) and any("Blob(chunks" in x for x in lr)):
        reasons.append(f"loadAndRun 을 부르는 자리가 파일 선택 · 녹화 끝 둘이 아니다({len(lr)})")
    return not reasons, reasons


def dynamic(page_path):
    import dep_browser as DB
    from playwright.sync_api import sync_playwright
    site = os.path.join(BC.WORK_DEFAULT, "_실시간점검_site")
    os.makedirs(site, exist_ok=True)
    open(os.path.join(site, "index.html"), "wb").write(open(page_path, "rb").read())
    vendor = DB.load_vendor(BC.VENDOR)
    srv, port = DB.serve(site)
    net = {"local": 0, "vendored": [], "blocked": []}
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True,
                              args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        ctx = b.new_context(permissions=["camera"])
        DB.install_routes(ctx, port, vendor, net)
        pg = ctx.new_page()
        pg.goto(f"http://127.0.0.1:{port}/", wait_until="load")
        pg.wait_for_function("document.getElementById('status').textContent.includes('준비됐습니다')", timeout=120000)
        pg.click("#cam")
        rec_status = []
        for _ in range(15):
            pg.wait_for_timeout(200)
            rec_status.append(pg.evaluate("document.getElementById('status').textContent"))
        pg.click("#stopCam")
        after = []
        for _ in range(100):
            pg.wait_for_timeout(200)
            s = pg.evaluate("document.getElementById('status').textContent")
            after.append(s)
            if s.startswith("분석 끝") or "읽지 못했" in s:
                break
        out = {"recording_samples": len(rec_status),
               "recording_all_capture_text": sum(1 for s in rec_status if s.startswith("촬영 중")),
               "recording_analysing": sum(1 for s in rec_status if "분석 중" in s or "분석 끝" in s),
               "after_stop_analysing_seen": int(any("분석 중" in s for s in after)),
               "after_stop_finished": int(any(s.startswith("분석 끝") for s in after)),
               "camera_error": int(any("카메라를 열지 못했" in s for s in rec_status)),
               "blocked": len(net["blocked"])}
        ctx.close()
        b.close()
    srv.shutdown()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--dynamic", action="store_true")
    a = ap.parse_args()
    if BC.sha256(BC.DEPLOYED_PAGE) != BC.DEPLOYED_PAGE_SHA:
        raise SystemExit("⛔ 배포 페이지 지문이 다르다")
    src = open(BC.DEPLOYED_PAGE, encoding="utf-8").read()
    c, fns, callers = static_counts(src)
    ok, why = verdict(c, fns, callers)
    # 양성 대조 — 녹화 중 고리를 넣은 사본(파일로 쓰지 않고 문자열로만)
    inj = src.replace("    rec.start();",
                      "    rec.start();\n    const live=()=>{ if(stream){ lm.detectForVideo(v, performance.now()); requestAnimationFrame(live);} }; live();", 1)
    c2, fns2, callers2 = static_counts(inj)
    ok2, why2 = verdict(c2, fns2, callers2)
    res = {"page_sha256": BC.DEPLOYED_PAGE_SHA[:16], "counts": c, "pose_functions": fns,
           "callers_n": {k: len([x for x in v if x]) for k, v in callers.items()},
           "no_realtime": ok, "reasons": why,
           "positive_control": {"injected": inj != src, "caught": (not ok2), "reasons": why2}}
    if a.dynamic:
        res["dynamic"] = dynamic(BC.DEPLOYED_PAGE)
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, "점검_배포앱_실시간없음.json"), "w"), ensure_ascii=False, indent=1)
    d = res.get("dynamic", {})
    print(f"실시간 길 없음 {ok} {why} · 양성 대조 잡음 {res['positive_control']['caught']} {why2} · 동적 {d}")
    good = ok and res["positive_control"]["caught"]
    if a.dynamic:
        good = good and d.get("recording_analysing") == 0 and d.get("after_stop_finished") == 1 and d.get("camera_error") == 0
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
