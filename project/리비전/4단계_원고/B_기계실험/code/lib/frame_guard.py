# 하니스 안전장치 — «측정기가 입력을 실제로 봤나» 를 영상마다 단언한다.
#
# 왜 (2026-09-25 전수검토 교훈 1, 보고서 §3 #1)
#   9/22 사전측정 하니스는 Range 를 지원하지 않는 `python3 -m http.server` 로 영상을 넣었다.
#   Chrome 은 seekable.end(0)=0 인데도 `seeked` 를 발화하고 currentTime 은 0 에 머문다 → 루프가 **오류 없이**
#   첫 프레임만 수십 번 처리했다(9/9편 화소 해시 1종류). 97.5%·ρ 0.462·fps −8.2° 가 전부 그것이었다.
#   배포 하니스(dump_lm.py · run_system_212.py)는 파일 선택(blob URL)이라 영향이 없었지만, 같은 실패가
#   다시 조용히 들어오지 못하게 여기서 막는다.
#
# 하는 일
#   install(page)  : 페이지의 <video> 에 `seeked` 청취자를 단다(페이지 코드는 건드리지 않는다).
#                    seek 가 끝날 때마다 64×64 로 줄인 화소의 FNV-1a 해시와 currentTime 을 모은다.
#                    페이지의 v.onseeked 보다 먼저 등록되므로, 분석 루프가 그 프레임을 쓰기 전에 해시한다.
#                    아직 디코딩된 프레임이 없는 seek(readyState < 2 또는 그려진 화소 0)는 «빈 프레임»으로 따로 센다.
#                    ⚠️ 2026-09-25 음성 시험에서 배운 것: 빈 캔버스를 해시에 넣으면, 멈춘 영상도 «빈 화면 + 0초 프레임»
#                    으로 고유 수 2 가 나와 «> 1» 단언을 통과해 버렸다. 그래서 빈 프레임을 빼고 세고,
#                    currentTime 이 실제로 움직였는지도 따로 단언한다.
#   reset(page)    : 영상마다 비운다.
#   read(page)     : 해시·시각·seekable.end(0)·duration 을 돌려준다.
#   verdict(info, coords) : 단언. 아래 FATAL 이면 하니스는 그 영상 기록을 남기고 **실행을 멈춘다**.
#
# 판정
#   FATAL — seek 표본이 2개 이상인데 화소 해시 고유 수 ≤ 1  (= 같은 프레임만 봤다. seek 조용한 실패. 빈 프레임 제외)
#   FATAL — seek 표본이 2개 이상인데 seeked 시점 currentTime 의 고유 값 ≤ 1 (seek 가 제자리)
#   FATAL — seekable.end(0) ≤ 0                               (Range 미지원 서버 등. seek 가 불가능한 입력)
#   FATAL — seek 표본이 0개(청취자가 안 붙었거나 페이지 구조가 바뀜)인데 영상 길이가 1/15초를 넘음
#   WARN  — 검출 프레임 2개 이상인데 좌표 고유 수 ≤ 1       (좌표가 전부 같다 — 기록만 하고 계속)
import json

JS_INSTALL = r"""
(() => {
  const v = document.querySelector('video');
  if (!v) return 'no-video';
  if (window.__fg && window.__fg.v === v) return 'already';
  const cv = document.createElement('canvas'); cv.width = 64; cv.height = 64;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  window.__fg = { v, hashes: [], times: [], blank: 0, err: null };
  v.addEventListener('seeked', () => {
    const g = window.__fg;
    try {
      g.times.push(v.currentTime);
      cx.clearRect(0, 0, 64, 64);
      if (v.readyState < 2) { g.blank++; return; }          // 아직 그릴 프레임이 없다
      cx.drawImage(v, 0, 0, 64, 64);
      const d = cx.getImageData(0, 0, 64, 64).data;
      let h = 0x811c9dc5, drawn = false;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i + 3]) drawn = true;
        h ^= d[i];     h = Math.imul(h, 16777619);
        h ^= d[i + 1]; h = Math.imul(h, 16777619);
        h ^= d[i + 2]; h = Math.imul(h, 16777619);
      }
      if (!drawn) { g.blank++; return; }
      g.hashes.push(h >>> 0);
    } catch (e) { g.err = String(e); }
  });
  return 'installed';
})()
"""

JS_RESET = "(() => { if (window.__fg) { window.__fg.hashes = []; window.__fg.times = []; window.__fg.blank = 0; window.__fg.err = null; } })()"

JS_READ = r"""
(() => {
  const g = window.__fg; const v = document.querySelector('video');
  return { hashes: g ? g.hashes : [], times: g ? g.times : [], blank: g ? g.blank : 0, err: g ? g.err : 'not-installed',
           seekEnd: (v && v.seekable.length) ? v.seekable.end(0) : 0, dur: v ? v.duration : null };
})()
"""


def install(page):
    r = page.evaluate(JS_INSTALL)
    if r == "no-video":
        raise SystemExit("frame_guard: 페이지에 <video> 가 없다 — 하니스를 멈춘다")
    return r


def reset(page):
    page.evaluate(JS_RESET)


def read(page):
    return page.evaluate(JS_READ)


def coords_unique(frames):
    """좌표 목록(프레임마다 임의의 중첩 리스트)의 고유 개수."""
    return len({json.dumps(f, sort_keys=True) for f in frames})


def verdict(info, coords=None):
    """info = read(page). coords = 검출된 프레임들의 좌표(없으면 None).
    반환: (fatal: bool, 요약 dict) — 요약은 결과 JSON 에 그대로 넣는다."""
    h = info.get("hashes") or []
    t = info.get("times") or []
    dur = info.get("dur") or 0
    s = {"n_seeked": len(t), "n_blank": info.get("blank", 0), "hash_unique": len(set(h)), "time_unique": len(set(t)),
         "seek_end": info.get("seekEnd"), "t_max": max(t) if t else None, "hook_err": info.get("err")}
    reasons = []
    if len(t) >= 2 and s["hash_unique"] <= 1:
        reasons.append(f"화소 해시 고유 {s['hash_unique']}/{len(h)} (빈 프레임 {s['n_blank']} 제외) — 같은 프레임만 처리(seek 조용한 실패 의심)")
    if len(t) >= 2 and s["time_unique"] <= 1:
        reasons.append(f"seeked 시점 currentTime 고유 {s['time_unique']}/{len(t)} (값 {t[0]}) — seek 가 제자리")
    if not (s["seek_end"] and s["seek_end"] > 0):
        reasons.append(f"seekable.end(0)={s['seek_end']} — seek 가 불가능한 입력(Range 미지원 서버?)")
    if not t and dur and dur > 1 / 15:
        reasons.append(f"seek 표본 0개 (영상 {dur:.2f}s) — 안전장치 청취자가 붙지 않았다({s['hook_err']})")
    if coords is not None:
        s["coords_n"] = len(coords)
        s["coords_unique"] = coords_unique(coords)
        if len(coords) >= 2 and s["coords_unique"] <= 1:
            s["coords_all_same"] = True
    s["fatal"] = reasons
    return bool(reasons), s
