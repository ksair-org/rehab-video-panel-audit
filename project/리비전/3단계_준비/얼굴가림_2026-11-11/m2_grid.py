#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 눈 확인 화면: 가린 사본에서 «사람이 봐야 할 칸»을 뽑아 클릭으로 표시하는 화면(HTML)을 만든다 (2026-11-11 밤 둘째 판, 설계서 M2 검증 ③).

누가 보나: 교수님(자료 보유자) 한 사람. **[tool name withheld] 는 이 폴더의 그림을 읽지 않는다**(프레임 보호 훅 대상 폴더에 쓴다).
무엇을 뽑나 — 영상 하나가 한 줄(모두 가린 사본에서 자른다 · 원본 프레임은 쓰지 않는다):
 (가) 기계와 무관하게 고른 칸 — 기계가 모르는 누락(자세 추정도 검출기도 못 본 사람 · 배경의 사진·화면 속 얼굴)을 잡는다
   full        전체 화면 — 영상 길이의 15% · 50% · 85% 지점
   full_multi  전체 화면 — 사람이 가장 많이 잡힌 프레임(둘 이상일 때)
   head_even   머리 확대 — 머리가 잡힌 프레임을 시간으로 고르게 4곳
 (나) 기계가 약하다고 본 칸
   head_best   머리 확대 — 가리기 전 얼굴 증거가 가장 컸던 프레임
   head_weak   머리 확대 — 가림이 가장 약할 만한 프레임(검증이 자리를 더한 프레임 → 어깨 위 대체 규칙 → 가장 긴 이음의 가운데 → 타원이 가장 작은 프레임)
   head_tilt   머리 확대 — 머리가 가장 기운 프레임(20° 넘을 때만)
   head_other  둘째·셋째 사람의 머리 확대(있을 때)
   cand        얼굴인지 기계가 못 가른 자리(가리지 않은 것 — 같은 자리 묶음마다 점수가 가장 높은 것 · 영상당 CAND_MAX 개까지)
   big         가린 뒤 다시 검출했을 때 남은 큰 검출(가리지 않은 것 — 영상당 BIG_MAX 개까지)
   nomask      사람은 있는데 가림이 없는 프레임의 전체 화면(있을 때)
 (다) 얼굴 밖의 식별 단서
   text        화면에 박힌 글자(계정 이름·워터마크·자막·옷의 글자) — 가린 사본을 글자 인식(m2_text_scan.py)으로 훑어 잡은 줄 묶음마다 하나 · 영상당 TEXT_MAX 개까지
               (글자가 무엇인지는 기계가 남기지 않는다 — 사람을 알 수 있는 글자인지는 교수님이 보고 누른다)
칸에는 일련번호만 붙는다. 번호 ↔ 영상·프레임 대응표는 같은 보호 폴더와 grid/<set>_cells.csv 에 둔다(그림 없음).
결과: 화면의 «결과 저장» 단추가 내려받기 폴더에 json 하나를 떨군다(표시한 칸 번호 · 본 줄 수) → m2_grid_resolve.py 가 읽어 manual/<set>.csv 로 바꾼다.

실행: ~/pose_models/rtm/bin/python -I m2_grid.py wlu|controls
      ~/pose_models/rtm/bin/python -I m2_grid.py --selftest <빈 폴더>     (가짜 그림으로 화면 동작만 시험)
산출: <DATA>/가림사본_2026-11-11/_눈확인_<set>/index.html · cells/*.jpg · 대응표.csv   +   grid/<set>_cells.csv · grid/<set>_build.json
종료: 0 = 끝 · 2 = 재료가 없는 영상이나 못 만든 칸이 있다
"""
import csv
import hashlib
import html
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2                                                            # noqa: E402
import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
from m2_common import ids_of, load_pose                               # noqa: E402
from m2_plan import HEAD_SRC, SRC, cluster_idx                        # noqa: E402
from m2_render import OUT_ROOT                                        # noqa: E402
from m2_text_scan import clusters_of, default_tag                     # noqa: E402

PRM = L.PARAMS
CELL = 300                   # 확대 칸의 저장 크기(화소) — 화면에는 160 으로 보이고 «크게»를 누르면 300
FULL_W, FULL_H = 1068, 600   # 전체 화면 칸이 들어갈 상자(저장 크기 — 화면에는 높이 160·«크게» 300 으로 보인다. 저장을 2배로 둬 고해상도 화면에서 배경의 작은 얼굴·글자가 덜 뭉개진다 · 11-11 22시대에 534×300 에서 올림)
HEAD_HALF = 2.2              # 머리 확대: 타원 긴 반지름의 이 배까지 보인다(타원이 칸의 절반쯤을 차지한다)
CAND_HALF = 2.0              # 후보 확대: 상자 긴 변의 이 배까지
CAND_MAX = 6
BIG_MAX = 3
TEXT_MAX = 6                 # 글자 칸: 영상당 이만큼까지(볼 만한 것부터 — @·플랫폼 낱말 → 붙박이 → 여러 프레임 → 신뢰도)
TEXT_TAG = default_tag()     # text_dets/<set><이 꼬리표>/ — 가린 사본을 조각으로 훑은 기록
EVEN_FULL = (0.15, 0.50, 0.85)
EVEN_HEAD = 4
JPEG_Q = 90
KIND_KO = {"full": "전체", "full_multi": "전체(여럿)", "head_even": "머리", "head_best": "머리", "head_weak": "머리(약한 곳)", "head_tilt": "머리(기운 곳)",
           "head_big": "머리(큰 검출)",
           "head_other": "다른 사람", "cand": "못 가른 자리", "big": "남은 큰 검출", "nomask": "가림 없는 프레임", "text": "글자"}
FULL_KINDS = ("full", "full_multi", "nomask")


def crop_square(fr, cx, cy, half, out):
    h, w = fr.shape[:2]
    half = max(float(half), 16.0)
    x0, y0, x1, y1 = int(round(cx - half)), int(round(cy - half)), int(round(cx + half)), int(round(cy + half))
    pl, pt, pr, pb = max(0, -x0), max(0, -y0), max(0, x1 - w), max(0, y1 - h)
    c = fr[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
    if c.size == 0:
        return np.full((out, out, 3), 128, dtype=np.uint8)
    if pl or pt or pr or pb:
        c = cv2.copyMakeBorder(c, pt, pb, pl, pr, cv2.BORDER_CONSTANT, value=(128, 128, 128))     # 화면 밖은 회색
    return cv2.resize(c, (out, out), interpolation=cv2.INTER_CUBIC if c.shape[0] < out else cv2.INTER_AREA)


def fit_full(fr):
    h, w = fr.shape[:2]
    k = min(FULL_W / w, FULL_H / h)
    k = min(k, 1.0)                                                   # 원본보다 키우지는 않는다
    return cv2.resize(fr, (max(1, int(round(w * k))), max(1, int(round(h * k)))), interpolation=cv2.INTER_AREA)


def _clusters(items):
    """items: [(프레임, cx, cy, 크기, 점수)] → 같은 자리 묶음마다 점수가 가장 높은 것의 번호(점수 높은 묶음부터)."""
    if not items:
        return []
    groups = cluster_idx([(it[0], it[1], it[2], it[3]) for it in items])
    reps = [max(g, key=lambda i: items[i][4]) for g in groups]
    reps.sort(key=lambda i: -items[i][4])
    return reps


def pick_cells(which, vid):
    """영상 하나의 칸 목록 [(kind, 프레임, cx, cy, half, 참고값)] — 프레임은 읽지 않고 계획·검증 숫자로만 고른다."""
    z = np.load(os.path.join(HERE, "plan", which, vid + ".npz"))
    n = int(z["n_frames"])
    W, H = int(z["w"]), int(z["h"])
    fr_, ell_, src_, dil_, trk_ = z["frame"], z["ell"], z["src"], z["dil"], z["track"]
    heads = {}                                # 프레임 → [(타원, 출처, 줄기)]
    cmark = {}                                # 프레임 → 검증이 더한 자리 수
    has_mask = np.zeros(n, dtype=bool)
    for f, e, s, d, t in zip(fr_, ell_, src_, dil_, trk_):
        f = int(f)
        has_mask[f] = True
        if int(d):
            continue
        if int(s) in HEAD_SRC:
            heads.setdefault(f, []).append((tuple(float(v) for v in e), int(s), int(t)))
        elif int(s) == SRC["C"]:
            cmark[f] = cmark.get(f, 0) + 1
    hz = z["hz"] if "hz" in z.files else np.zeros((0, 10), dtype=np.float32)
    P = load_pose(which, vid)
    PA = L.load_people(which, vid)
    cells, used = [], []

    def big(f):                               # 그 프레임에서 가장 큰 머리 타원
        return max(heads[f], key=lambda q: q[0][2] * q[0][3])

    def add_head(kind, f, e, note=0.0):
        cells.append((kind, int(f), e[0], e[1], HEAD_HALF * max(e[2], e[3]), float(note)))
        used.append(int(f))

    kframes = sorted(f for f in heads if any(s == SRC["K"] for (_, s, _) in heads[f]))
    # (가) 기계와 무관하게 고른 칸
    for q in EVEN_FULL:
        cells.append(("full", min(n - 1, int(round(q * (n - 1)))), W / 2.0, H / 2.0, 0.0, q))
    npers = [len(L.persons_at(P, PA, j)) for j in range(n)]
    if n and max(npers) >= 2:
        jm = int(np.argmax(npers))
        cells.append(("full_multi", jm, W / 2.0, H / 2.0, 0.0, float(npers[jm])))
    if kframes:
        for i in np.unique(np.linspace(0, len(kframes) - 1, min(EVEN_HEAD + 2, len(kframes))).round().astype(int))[1:-1][:EVEN_HEAD]:
            f = kframes[int(i)]
            add_head("head_even", f, big(f)[0])
    # (나) 기계가 약하다고 본 칸 — 얼굴 증거가 가장 컸던 프레임
    fa, ea = None, None
    if len(hz):
        ev = np.maximum(hz[:, 8], hz[:, 9])
        i = int(np.argmax(ev))
        if ev[i] > 0:
            fa, ea = int(hz[i, 0]), tuple(float(v) for v in hz[i, 2:8])
    if fa is None and kframes:
        fa = max(kframes, key=lambda f: big(f)[0][2] * big(f)[0][3])
        ea = big(fa)[0]
    if ea is not None and all(abs(fa - u) > 2 for u in used):
        add_head("head_best", fa, ea)
    # 가림이 가장 약할 만한 프레임
    fb, eb, why = None, None, 0.0
    cf = [f for f in cmark if f in heads]
    if cf:
        fb = max(cf, key=lambda f: cmark[f])
        eb, why = big(fb)[0], 1.0
    if fb is None:
        sf = sorted(f for f in heads if any(s == SRC["S"] for (_, s, _) in heads[f]))
        if sf:
            fb = sf[len(sf) // 2]
            eb, why = next(e for (e, s, _) in heads[fb] if s == SRC["S"]), 2.0
    if fb is None:
        runs, cur = [], []
        for f in sorted(f for f in heads if any(s == SRC["I"] for (_, s, _) in heads[f])):
            if cur and f != cur[-1] + 1:
                runs.append(cur)
                cur = []
            cur.append(f)
        if cur:
            runs.append(cur)
        if runs:
            r = max(runs, key=len)
            fb = r[len(r) // 2]
            eb, why = next(e for (e, s, _) in heads[fb] if s == SRC["I"]), 3.0
    if fb is None and kframes:
        fb = min(kframes, key=lambda f: min(e[2] for (e, s, _) in heads[f] if s == SRC["K"]))
        eb, why = min((e for (e, s, _) in heads[fb] if s == SRC["K"]), key=lambda e: e[2]), 4.0
    if fb is not None and all(abs(fb - u) > 2 for u in used):
        add_head("head_weak", fb, eb, why)
    # 가장 기운 프레임
    if kframes:
        ft = max(kframes, key=lambda f: max(L.tilt_deg(e[4], e[5]) for (e, s, _) in heads[f] if s == SRC["K"]))
        et = max((e for (e, s, _) in heads[ft] if s == SRC["K"]), key=lambda e: L.tilt_deg(e[4], e[5]))
        tl = L.tilt_deg(et[4], et[5])
        if tl >= PRM["LOOK_TILT"] and all(abs(ft - u) > 2 for u in used):
            add_head("head_tilt", ft, et, tl)
    # 둘째·셋째 사람
    tcount = {}
    for f in heads:
        for (e, s, t) in heads[f]:
            if s == SRC["K"] and t >= 0:
                tcount[t] = tcount.get(t, 0) + 1
    if len(tcount) >= 2:
        main_t = max(tcount, key=tcount.get)
        for t in sorted((t for t in tcount if t != main_t), key=lambda t: -tcount[t])[:2]:
            best = None
            for f in heads:
                for (e, s, tt) in heads[f]:
                    if s == SRC["K"] and tt == t and (best is None or e[2] * e[3] > best[1][2] * best[1][3]):
                        best = (f, e)
            if best is not None:
                add_head("head_other", best[0], best[1], float(tcount[t]))
    # 머리 근처에서 «머리보다 크고 치우친 얼굴»이 잡혔던 프레임(계획이 가리지 않은 것 — 상태 3): 점수가 가장 높았던 프레임의 머리 칸 하나
    cand = z["cand"]
    hb = [r for r in cand if int(r[9]) == 3 and int(r[0]) in heads]
    hb_shown = 0                                              # 따로 칸을 만들었나 — 같은 프레임(±2)의 머리 칸이 이미 있으면 그 칸이 대신한다(집계 줄에 센다)
    if hb:
        r = max(hb, key=lambda q: (float(q[5]), float(q[7]), float(q[8])))
        fh = int(r[0])
        bx, by = float(r[1] + r[3] / 2), float(r[2] + r[4] / 2)
        eh = min((e for (e, s, _) in heads[fh]), key=lambda e: (e[0] - bx) ** 2 + (e[1] - by) ** 2)
        if all(abs(fh - u) > 2 for u in used):
            # 큰 검출 상자까지 보이게 넓힌다(머리 타원의 2.2배와 상자 끝 가운데 먼 쪽)
            reach = max(abs(bx - eh[0]) + float(r[3]) / 2, abs(by - eh[1]) + float(r[4]) / 2)
            cells.append(("head_big", fh, eh[0], eh[1], max(HEAD_HALF * max(eh[2], eh[3]), 1.1 * reach), float(len(hb))))
            used.append(fh)
            hb_shown = 1
    # 얼굴인지 못 가른 자리(열려 있는 후보) — 같은 자리 묶음마다 하나
    op = [(int(r[0]), float(r[1] + r[3] / 2), float(r[2] + r[4] / 2), float(max(r[3], r[4])), float(r[5])) for r in cand if int(r[9]) == 0]
    reps = _clusters(op)
    for i in reps[:CAND_MAX]:
        f, cx, cy, sz, sc = op[i]
        cells.append(("cand", f, cx, cy, max(CAND_HALF * sz, 48.0), sc))
    # 가린 뒤 남은 큰 검출
    bg = []
    vp = os.path.join(HERE, "verify", which, vid + ".npz")
    if os.path.exists(vp):
        vz = np.load(vp)
        if "big_frame" in vz.files:
            bg = [(int(f), float(e[0]), float(e[1]), float(2 * max(e[2], e[3])), float(e[2] * e[3])) for f, e in zip(vz["big_frame"], vz["big_ell"])]
    breps = _clusters(bg)
    for i in breps[:BIG_MAX]:
        f, cx, cy, sz, _ = bg[i]
        cells.append(("big", f, cx, cy, max(0.75 * sz, 48.0), 0.0))
    # 사람은 있는데 가림이 없는 프레임
    nm = [j for j in np.flatnonzero(~has_mask) if npers[int(j)] > 0]
    if nm:
        cells.append(("nomask", int(nm[len(nm) // 2]), W / 2.0, H / 2.0, 0.0, float(len(nm))))
    # 화면에 박힌 글자 — 가린 사본에서 글자 인식이 잡은 줄 묶음(볼 만한 것부터). 칸은 대표 상자를 가운데에 두고 줄 전체가 보이게 자른다.
    tgroups, tshown, tscan = 0, 0, 0
    tp = os.path.join(HERE, "text_dets", which + TEXT_TAG, vid + ".npz")
    if os.path.exists(tp):
        tz = np.load(tp)
        tscan = int(int(tz["rc"]) == 0)
        tc = [c for c in clusters_of(tz) if c["show"]]
        tgroups = len(tc)
        for c in tc[:TEXT_MAX]:
            f, x, y, w_, h_ = c["rep"]
            if f >= n:
                continue
            cells.append(("text", int(f), x + w_ / 2.0, y + h_ / 2.0, max(0.6 * w_, 3.0 * h_, 40.0), float(c["n"])))
            tshown += 1
    return cells, {"cand_groups": len(reps), "cand_shown": min(len(reps), CAND_MAX), "big_groups": len(breps), "big_shown": min(len(breps), BIG_MAX),
                   "nomask_frames": len(nm), "text_groups": tgroups, "text_shown": tshown, "text_scanned": tscan,
                   "headbig_videos": int(bool(hb)), "headbig_shown": hb_shown}


CSS = """
:root { --bg:#f4f4f2; --fg:#1b1b1b; --line:#c9c9c4; --flag:#d22; --card:#fff; --mute:#666; }
@media (prefers-color-scheme: dark) { :root { --bg:#161616; --fg:#eee; --line:#3a3a3a; --card:#222; --mute:#aaa; } }
* { box-sizing:border-box; } body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 -apple-system,"Apple SD Gothic Neo",sans-serif; }
header { padding:16px 20px 8px; max-width:1500px; } h1 { font-size:20px; margin:0 0 6px; } header p { margin:4px 0; } header b { color:var(--flag); }
.row { display:flex; flex-wrap:wrap; gap:6px; align-items:flex-start; padding:10px 20px; border-top:1px solid var(--line); }
.row.seen .rl { color:var(--mute); } .rl { width:64px; font-weight:600; padding-top:4px; } .row:not(.seen) .rl::after { content:" ●"; color:var(--flag); font-size:11px; }
.cell { margin:0; cursor:pointer; background:var(--card); border:3px solid transparent; border-radius:4px; padding:2px; position:relative; }
.cell .iw { position:relative; display:block; } .cell img { display:block; height:160px; width:auto; } body.big .cell img { height:300px; }
.cell .dot { position:absolute; width:14px; height:14px; margin:-7px 0 0 -7px; border-radius:50%; border:2px solid #fff; background:var(--flag); pointer-events:none; }
.cell figcaption { font-size:12px; color:var(--mute); padding:1px 2px; } .cell figcaption b { color:var(--fg); font-size:14px; }
.cell.warn figcaption { color:var(--flag); }
.cell.flag { border-color:var(--flag); } .cell.flag::after { content:"얼굴 보임"; position:absolute; top:6px; right:6px; background:var(--flag); color:#fff; font-size:12px; padding:1px 6px; border-radius:3px; }
.cell.text.flag::after { content:"글자 가림"; }
footer { position:sticky; bottom:0; background:var(--card); border-top:2px solid var(--line); padding:10px 20px; display:flex; gap:14px; align-items:center; flex-wrap:wrap; }
button { font:inherit; padding:7px 16px; border-radius:6px; border:1px solid var(--line); background:var(--fg); color:var(--bg); cursor:pointer; }
button.sub { background:transparent; color:var(--fg); } #st { flex:1; min-width:260px; } #done { color:#1a7f37; font-weight:600; }
"""

JS = """
const KEY = 'm2grid_' + META.set + '_' + META.build;
let flagged = new Map(), seen = new Set();          // flagged: 칸 번호 → [누른 자리 x, y] (그림 너비·높이에 대한 비율)
try { const s = JSON.parse(localStorage.getItem(KEY) || '{}'); (s.flagged || []).forEach(q => flagged.set(q[0], [q[1], q[2]])); (s.seen || []).forEach(x => seen.add(x)); } catch (e) {}
function list() { return [...flagged.entries()].map(q => [q[0], q[1][0], q[1][1]]).sort((a, b) => a[0] - b[0]); }
function keep() { try { localStorage.setItem(KEY, JSON.stringify({flagged: list(), seen: [...seen]})); } catch (e) {} }
function show() {
  const f = list().map(q => q[0]);
  document.getElementById('st').textContent = '본 줄 ' + seen.size + ' / ' + META.rows + ' · 표시한 칸 ' + f.length + '개' + (f.length ? ' (' + f.join(', ') + ')' : '');
}
function mark(el, xy) {
  el.classList.add('flag');
  const d = document.createElement('span'); d.className = 'dot'; d.style.left = (xy[0] * 100) + '%'; d.style.top = (xy[1] * 100) + '%';
  el.querySelector('.iw').appendChild(d);
}
function unmark(el) { el.classList.remove('flag'); const d = el.querySelector('.dot'); if (d) d.remove(); }
document.querySelectorAll('.cell').forEach(el => {
  const id = +el.dataset.n;
  if (flagged.has(id)) mark(el, flagged.get(id));
  el.addEventListener('click', ev => {
    if (flagged.has(id)) { flagged.delete(id); unmark(el); }
    else {
      const rc = el.querySelector('img').getBoundingClientRect();
      const cl = v => Math.round(Math.min(1, Math.max(0, v)) * 10000) / 10000;
      const xy = [cl((ev.clientX - rc.left) / Math.max(1, rc.width)), cl((ev.clientY - rc.top) / Math.max(1, rc.height))];
      flagged.set(id, xy); mark(el, xy);
    }
    show(); keep();
  });
});
document.querySelectorAll('.row').forEach(r => { if (seen.has(+r.dataset.row)) r.classList.add('seen'); });
// 줄의 마지막 칸이 반 넘게 화면 안에 들어오면 그 줄을 «봤다»로 센다(줄이 화면보다 길어도 된다 · 칸이 없는 줄은 바로 센다).
// 스크롤 이벤트·관찰자에 기대지 않고 0.5초마다 직접 잰다 — 헤드리스 시험에서 관찰자는 스크롤 뒤에 돌지 않았다(2026-11-11).
function sweep() {
  const vh = window.innerHeight, vw = window.innerWidth; let ch = false;
  document.querySelectorAll('.row:not(.seen)').forEach(r => {
    const c = r.querySelectorAll('.cell'); let ok = !c.length;
    if (!ok) {
      const b = c[c.length - 1].getBoundingClientRect(), a = b.width * b.height;
      const v = Math.max(0, Math.min(b.bottom, vh) - Math.max(b.top, 0)) * Math.max(0, Math.min(b.right, vw) - Math.max(b.left, 0));
      ok = a > 0 && v >= 0.5 * a;
    }
    if (ok) { seen.add(+r.dataset.row); r.classList.add('seen'); ch = true; }
  });
  if (ch) { show(); keep(); }
}
function unseen() { return document.querySelector('.row:not(.seen)'); }
sweep(); window.addEventListener('scroll', sweep, {passive: true}); window.addEventListener('resize', sweep); setInterval(sweep, 500);
document.getElementById('big').addEventListener('click', () => { document.body.classList.toggle('big'); sweep(); });
document.getElementById('next').addEventListener('click', () => { const r = unseen(); if (r) { const c = r.querySelectorAll('.cell'); (c.length ? c[c.length - 1] : r).scrollIntoView({block: 'center'}); sweep(); } });
document.getElementById('save').addEventListener('click', () => {
  sweep();
  const left = document.querySelectorAll('.row:not(.seen)').length;
  if (left) { document.getElementById('done').textContent = '아직 안 본 줄이 ' + left + '개 있습니다 — «안 본 줄로»를 눌러 끝까지 봐 주세요'; return; }
  const out = {set: META.set, build: META.build, cells: META.cells, rows: META.rows, rows_seen: [...seen].sort((a, b) => a - b),
               flagged: list(), saved_at: new Date().toISOString()};
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], {type: 'application/json'}));
  a.download = 'm2_eyecheck_' + META.set + '_' + META.build + '.json';
  document.body.appendChild(a); a.click(); a.remove();
  document.getElementById('done').textContent = '저장했습니다 — 내려받기 폴더에 ' + a.download;
});
show();
"""


def write_html(out_dir, title, rows, build):
    """rows: [(줄 번호, [(칸 번호, kind, 그림 상대 경로, 너비, 높이)])]"""
    n_cells = sum(len(c) for _, c in rows)
    meta = {"set": title[0], "build": build, "cells": n_cells, "rows": len(rows)}
    parts = ["<!doctype html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
             f"<title>눈 확인 — {html.escape(title[1])}</title><style>{CSS}</style></head><body>",
             f"<header><h1>가린 사본 눈 확인 — {html.escape(title[1])}</h1>",
             "<p>칸에 <b>사람 얼굴(눈·코·입 가운데 하나라도)</b>이 보이면 <b>그 얼굴 위를</b> 눌러 주세요(누른 자리에 빨간 점이 찍힙니다). 다시 누르면 풀립니다. 검은 타원이 얼굴을 다 덮고 있으면 그대로 두시면 됩니다.</p>",
             "<p>한 줄이 영상 하나입니다 — 전체 화면(배경의 사진·화면 속 얼굴, 가려지지 않은 다른 사람도 봐 주세요) → 머리 확대(여러 시점) → 빨간 글씨 칸은 얼굴인지 기계가 못 가려 <b>가리지 않고 둔 자리</b>입니다. 회색은 화면 밖입니다.</p>",
             "<p><b>«글자»</b> 칸은 화면에 박힌 글자입니다(칸 가운데). 계정 이름·사람 이름·병원·학교·센터 같은 기관 이름·전화번호·주소처럼 <b>사람이나 찍은 곳을 알 수 있는 글자</b>면 그 칸을 눌러 주세요(영상 전체에서 그 글자를 가립니다). 운동 이름·상표·일반 낱말이면 그대로 두시면 됩니다. 전체 화면 칸에서 그런 글자가 보여도 그 글자 위를 눌러 주세요.</p>",
             f"<p>줄 {len(rows)}개 · 칸 {n_cells}개. 끝까지 보신 뒤 맨 아래 <b>결과 저장</b>을 누르면 내려받기 폴더에 작은 파일이 하나 생깁니다(표시할 것이 하나도 없어도 눌러 주세요). 줄 이름 옆 빨간 점은 아직 안 본 줄입니다 — 중간에 닫아도 이어서 볼 수 있습니다.</p></header>"]
    for rn, cells in rows:
        parts.append(f"<section class='row' data-row='{rn}'><div class='rl'>영상 {rn}</div>")
        for (cn, kind, rel, w, h) in cells:
            cls = "cell warn text" if kind == "text" else "cell warn" if kind in ("cand", "big", "nomask") else "cell"
            parts.append(f"<figure class='{cls}' data-n='{cn}'><span class='iw'><img loading='lazy' src='{html.escape(rel)}' width='{w}' height='{h}' alt=''></span>"
                         f"<figcaption><b>{cn}</b> {html.escape(KIND_KO.get(kind, kind))}</figcaption></figure>")
        parts.append("</section>")
    parts.append("<footer><span id='st'></span><span id='done'></span><button class='sub' id='big'>크게 / 작게</button><button class='sub' id='next'>안 본 줄로</button><button id='save'>결과 저장</button></footer>")
    parts.append(f"<script>const META = {json.dumps(meta)};{JS}</script></body></html>")
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return n_cells


def selftest(out_dir):
    """가짜 그림(색 도형)으로 화면만 만든다 — 실제 프레임 없음."""
    os.makedirs(os.path.join(out_dir, "cells"), exist_ok=True)
    rng = np.random.default_rng(7)
    rows, cn = [], 0
    for rn in range(1, 9):
        cells = []
        for k, kind in enumerate(["full", "full", "full", "head_even", "head_even", "head_best", "head_weak", "head_tilt", "cand", "big", "text"][: 6 + rn % 6]):
            cn += 1
            if kind == "full":
                im = np.full((300, 534, 3), 60 + 20 * rn, dtype=np.uint8) if rn % 3 else np.full((300, 169, 3), 90, dtype=np.uint8)
            else:
                im = np.full((CELL, CELL, 3), rng.integers(40, 200), dtype=np.uint8)
            cv2.ellipse(im, (im.shape[1] // 2, im.shape[0] // 2), (im.shape[1] // 6, im.shape[0] // 4), 0, 0, 360, (0, 0, 0), -1)
            rel = f"cells/{cn:06d}.jpg"
            cv2.imwrite(os.path.join(out_dir, rel), im, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
            cells.append((cn, kind, rel, im.shape[1], im.shape[0]))
        rows.append((rn, cells))
    n = write_html(out_dir, ("selftest", "시험(가짜 그림)"), rows, "selftest")
    print(f"selftest: 줄 {len(rows)} · 칸 {n}")
    return 0


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "--selftest":
        return selftest(a[1])
    only, tag = None, ""
    if "--ids" in a:
        i = a.index("--ids")
        with open(a[i + 1], encoding="utf-8") as f:
            only = {ln.strip() for ln in f if ln.strip()}
        a = a[:i] + a[i + 2:]
    if "--tag" in a:
        i = a.index("--tag")
        tag = a[i + 1]
        a = a[:i] + a[i + 2:]
    if not a or a[0] not in ("wlu", "controls") or (only is not None and not tag):
        print("사용: m2_grid.py wlu|controls [--ids <id 목록 파일> --tag <이름>]   |   m2_grid.py --selftest <빈 폴더>")
        return 1
    which = a[0]
    sfx = f"_{tag}" if tag else ""
    out_dir = os.path.join(OUT_ROOT, f"_눈확인_{which}{sfx}")
    os.makedirs(os.path.join(out_dir, "cells"), exist_ok=True)
    for old in os.listdir(os.path.join(out_dir, "cells")):
        os.remove(os.path.join(out_dir, "cells", old))
    t0 = time.time()
    rows, table, bad, cn = [], [], 0, 0
    kinds = {}
    tot = {"cand_groups": 0, "cand_shown": 0, "big_groups": 0, "big_shown": 0, "nomask_frames": 0, "text_groups": 0, "text_shown": 0, "text_scanned": 0, "headbig_videos": 0, "headbig_shown": 0}
    hsum = hashlib.sha256()
    for rn, vid in enumerate(ids_of(which), 1):               # 줄 번호는 전체 목록에서의 차례(일부만 만들어도 같은 번호)
        if only is not None and vid not in only:
            continue
        masked = os.path.join(OUT_ROOT, which, vid + ".mp4")
        if not (os.path.exists(masked) and os.path.exists(os.path.join(HERE, "plan", which, vid + ".npz"))):
            bad += 1
            continue
        cells, info = pick_cells(which, vid)
        for k in tot:
            tot[k] += info[k]
        want = {}
        for c in cells:
            want.setdefault(c[1], []).append(c)
        cap = cv2.VideoCapture(masked)
        got = {}
        j, last = 0, max(want)
        while j <= last:
            ok, fr = cap.read()
            if not ok:
                break
            if j in want:
                got[j] = fr
            j += 1
        cap.release()
        out_cells = []
        for (kind, f, cx, cy, half, note) in cells:
            if f not in got:
                bad += 1
                continue
            im = fit_full(got[f]) if kind in FULL_KINDS else crop_square(got[f], cx, cy, half, CELL)
            cn += 1
            rel = f"cells/{cn:06d}.jpg"
            cv2.imwrite(os.path.join(out_dir, rel), im, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
            out_cells.append((cn, kind, rel, im.shape[1], im.shape[0]))
            table.append((cn, rn, vid, kind, f, round(cx, 1), round(cy, 1), round(half, 1), round(note, 3)))
            kinds[kind] = kinds.get(kind, 0) + 1
            hsum.update(f"{cn},{vid},{kind},{f}".encode())
        rows.append((rn, out_cells))
        if rn % 40 == 0:
            print(f"  진행 {rn} · 칸 {cn} · {time.time() - t0:.0f}초", flush=True)
    build = time.strftime("%m%d%H%M") + "_" + hsum.hexdigest()[:6]
    name = {"wlu": "WLU 212편", "controls": "대조 영상"}[which]
    n = write_html(out_dir, (which + sfx, name + (f" — {tag}" if tag else "")), rows, build)
    cols = ["cell", "row", "id", "kind", "frame", "cx", "cy", "half", "note"]
    for p in (os.path.join(out_dir, "대응표.csv"), os.path.join(HERE, "grid", f"{which}{sfx}_cells.csv")):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="", encoding="utf-8") as f:
            wr = csv.writer(f)
            wr.writerow(cols)
            wr.writerows(table)
    with open(os.path.join(HERE, "grid", f"{which}{sfx}_build.json"), "w", encoding="utf-8") as f:
        json.dump({"set": which + sfx, "build": build, "rows": len(rows), "cells": n, "kinds": kinds, **tot}, f, ensure_ascii=False)
    print(f"{which}{sfx}: 줄 {len(rows)} · 칸 {n} · 종류별 {kinds}")
    print(f"  못 가른 자리 묶음 {tot['cand_groups']} 가운데 {tot['cand_shown']} 를 실음(영상당 {CAND_MAX}개까지) · 남은 큰 검출 묶음 {tot['big_groups']} 가운데 {tot['big_shown']}"
          f" · 머리 근처의 큰 검출이 있는 영상 {tot['headbig_videos']} 가운데 따로 칸 {tot['headbig_shown']}(나머지는 같은 프레임의 머리 칸이 이미 있다)"
          f" · 가림 없는 사람 프레임 {tot['nomask_frames']} · 못 만든 것 {bad} · 판 {build} · {time.time() - t0:.0f}초")
    no_text = len(rows) - tot["text_scanned"]
    print(f"  글자 줄 묶음 {tot['text_groups']} 가운데 {tot['text_shown']} 를 실음(영상당 {TEXT_MAX}개까지) · 글자 훑은 기록(text_dets/{which}{TEXT_TAG})이 있는 영상 {tot['text_scanned']}/{len(rows)}"
          + (f" — ⚠️ {no_text}편은 글자를 훑지 않았다(m2_text_scan.py {which} 먼저)" if no_text else ""))
    return 2 if (bad or no_text) else 0


if __name__ == "__main__":
    sys.exit(main())
