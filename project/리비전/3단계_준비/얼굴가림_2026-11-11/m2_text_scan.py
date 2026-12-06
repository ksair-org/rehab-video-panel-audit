#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 덧붙임 — 화면에 박힌 글자(계정 이름·워터마크·자막·옷의 글자)가 있는가: 영상마다 고르게 뽑은 프레임을 로컬 글자 인식으로 보고 건수만 낸다 (2026-11-11 밤 · 둘째 판 = 조각 훑기).

왜: 얼굴을 가려도 올린 사람의 계정 이름이 화면에 박혀 있으면 그것이 식별 단서다. 얼굴 가림이 다루지 않는 길이라 따로 센다.
원칙: 읽은 글자는 어디에도 남기지 않는다(파일에도 화면에도). 자리·크기·꼴(글자 종류별 수 · @ · 플랫폼 낱말 번호)과, 같은 글자인지 맞춰 볼 소금 친 해시만 남긴다.
      소금은 실행할 때 새로 만들고 저장하지 않는다 → 해시에서 글자를 되돌릴 수 없고, 다른 실행의 해시와도 맞지 않는다.
무엇: 영상마다 N 프레임(기본 8 · 처음과 끝 프레임을 넣어 고르게)을 cv2 로 차례로 풀어 vision_text(스위프트 · macOS Vision 글자 인식)에 흘려보낸다.
      ① 전체 화면 한 번 ② 화면을 TILE 화소 조각(겹침 25%)으로 잘라 조각마다 한 번 — Vision 은 글자를 «그림에 대한 상대 높이»로 거르므로
      프레임을 키워도 소용없고(양성 대조에서 2배 확대 = 효과 없음) 잘라야 작은 글자가 잡힌다. 겹쳐 잡힌 같은 줄은 하나로(dedup).
      측정기 확인: 뽑은 프레임의 해시 고유 수 · 조각 수 · 인식기 종료코드.
실행: ~/pose_models/rtm/bin/python -I m2_text_scan.py wlu|controls [--n 8] [--tile 320] [--src masked|orig] [--tag 꼬리표] [--ids id목록파일]
         → text_dets/<set><꼬리표>/<id>.npz + 집계(화면).  꼬리표 기본값 = _<src><tile> (예: _masked320).  --tile 0 = 전체 화면만.
         --src masked = 가린 사본(밖으로 나가는 것 · 기본) · orig = 원본
      ~/pose_models/rtm/bin/python -I m2_text_scan.py --report wlu|controls [--tag 꼬리표]     → 집계만 다시
      ~/pose_models/rtm/bin/python -I m2_text_scan.py --selftest                              → 양성 대조(지어낸 그림에 크기별 글자) — 조각 크기별로 몇 화소부터 잡히나
종료: 0 = 끝 · 2 = 무결성 이상(열리지 않음 · 인식 오류 · 뽑은 프레임이 모두 같은 그림)
(첫 판 = 전체 화면만 · 영상당 6프레임 · 원본: 기록은 logs/text_scan_<set>.txt 와 text_dets/<set>/ 에 그대로 둔다.)
"""
import collections
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2                                                            # noqa: E402
import numpy as np                                                    # noqa: E402

BIN = os.path.join(HERE, "vision_text")
PLATFORMS = ["tiktok", "douyin", "抖音", "kuaishou", "快手", "youtube", "instagram", "bilibili", "哔哩", "xiaohongshu", "小红书",
             "wechat", "weixin", "微信", "facebook", "capcut", "剪映", "weibo", "微博", "kwai", "likee", "snapchat", "twitter", "视频号", "火山", "西瓜"]
COLS = ("x", "y", "w", "h", "conf", "len", "latin", "digit", "hangul", "han", "kana", "other", "at", "plat")
TILE = 320                   # 조각 한 변(화소) — selftest 에서 이 크기면 대문자 높이 몇 화소부터 잡히는지 잰다
OVERLAP = 0.25               # 이웃 조각끼리 겹치는 비율(이 폭보다 좁은 글자 줄은 어느 한 조각에 통째로 들어간다)
MIN_CONF = 0.3               # 이보다 낮은 상자는 세지 않는다
SHOW_CONF, SHOW_LEN = 0.5, 3  # «볼 만한 글자»: 신뢰도 0.5 이상 · 3글자 이상(또는 @ · 플랫폼 낱말 · 붙박이)
DEFAULT_SRC = "masked"


def default_tag(src=DEFAULT_SRC, tile=TILE):
    return f"_{src}{tile}"


def run_frames(frames, w, h, salt, up=1):
    """프레임 목록(BGR) → [프레임마다 [(14개 수, 해시)]] · (rc, revision, errors). up > 1 이면 그만큼 키워서 본다 — 좌표는 원래 화소로 되돌린다(효과 없음을 selftest 가 보인다)."""
    if up != 1:
        frames = [cv2.resize(f, (w * up, h * up), interpolation=cv2.INTER_CUBIC) for f in frames]
        w, h = w * up, h * up
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "t.jsonl")
        p = subprocess.Popen([BIN, str(w), str(h), tmp, salt], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for fr in frames:
                p.stdin.write(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB).tobytes())
            p.stdin.close()
        except BrokenPipeError:
            pass
        tail = p.stdout.read().decode("utf-8", "replace").strip()
        p.stderr.read()
        rc = p.wait()
        out, errs = [], 0
        if os.path.exists(tmp):
            with open(tmp, encoding="utf-8") as f:
                for line in f:
                    o = json.loads(line)
                    errs += int(o.get("e", 0))
                    out.append([(tuple(float(v) / up for v in t[:4]) + tuple(float(v) for v in t[4:14]), int(t[14], 16)) for t in o["t"]])
        rev = -1
        for tok in tail.split():
            if tok.startswith("revision="):
                rev = int(tok.split("=")[1])
        return out, rc, rev, errs


def tiles_of(w, h, tile):
    """화면을 tile×tile 조각으로(이웃끼리 OVERLAP 이상 겹침). 화면이 tile 보다 작은 변은 통째로. → (조각 너비, 높이, [(x0, y0)])"""
    tw, th = min(tile, w), min(tile, h)

    def starts(full, t):
        if full <= t:
            return [0]
        n = int(np.ceil((full - t) / (t * (1.0 - OVERLAP)))) + 1
        return sorted({int(round(v)) for v in np.linspace(0, full - t, n)})
    return tw, th, [(x, y) for y in starts(h, th) for x in starts(w, tw)]


def dedup(items):
    """같은 글자 줄이 전체 화면과 조각 여럿에서 겹쳐 잡힌 것을 하나로. items: [(14개 수, 해시, 출처 0=전체 화면·1=조각)].
    큰 상자부터 두고, 이미 둔 상자에 제 넓이의 60% 넘게 덮이는 상자는 그 묶음에 합친다.
    묶음의 자리 = 가장 큰 상자 · 읽은 값(신뢰도·길이·꼴·해시) = 묶음에서 신뢰도가 가장 높은 것 · @ 와 플랫폼 번호는 묶음의 최댓값 · 출처 = 전체 화면에서도 잡혔으면 0.
    → [(14개 수, 해시, 출처)]"""
    groups = []                                                       # [자리(x, y, w, h), [구성원]]
    for it in sorted(items, key=lambda q: -(q[0][2] * q[0][3])):
        x, y, w_, h_ = it[0][:4]
        a = max(w_ * h_, 1e-6)
        for g in groups:
            X, Y, W_, H_ = g[0]
            iw = min(x + w_, X + W_) - max(x, X)
            ih = min(y + h_, Y + H_) - max(y, Y)
            if iw > 0 and ih > 0 and iw * ih >= 0.6 * a:
                g[1].append(it)
                break
        else:
            groups.append([(x, y, w_, h_), [it]])
    out = []
    for box, mem in groups:
        best = max(mem, key=lambda q: q[0][4])
        v = list(box) + list(best[0][4:12]) + [max(q[0][12] for q in mem), max(q[0][13] for q in mem)]
        out.append((tuple(v), best[1], min(q[2] for q in mem)))
    return out


def run_tiled(frames, w, h, salt, tile):
    """전체 화면 한 번 + 조각마다 한 번. → (프레임마다 [(14개 수, 해시, 출처)], 종료코드, revision, 오류 수, 프레임당 조각 수)"""
    res, rc, rev, errs = run_frames(frames, w, h, salt, 1)
    res = [[(v, hv, 0) for (v, hv) in items] for items in res]
    if len(res) != len(frames):
        rc = rc or 5
        res = (res + [[] for _ in frames])[:len(frames)]
    nt = 0
    if tile and (w > tile or h > tile):
        tw, th, pos = tiles_of(w, h, tile)
        nt = len(pos)
        crops = [np.ascontiguousarray(fr[y:y + th, x:x + tw]) for fr in frames for (x, y) in pos]
        r2, rc2, _, e2 = run_frames(crops, tw, th, salt, 1)
        rc, errs = (rc or rc2), errs + e2
        if len(r2) != len(crops):
            rc = rc or 5
        for i, items in enumerate(r2):
            m, (x0, y0) = i // nt, pos[i % nt]
            res[m].extend(((v[0] + x0, v[1] + y0) + tuple(v[2:]), hv, 1) for (v, hv) in items)
    return [dedup(items) for items in res], rc, rev, errs, nt


def sample_video(path, n_pick):
    """영상을 처음부터 차례로 풀어 처음·끝 프레임을 넣고 고르게 n_pick 장을 뽑는다(seek 를 쓰지 않는다 — 조용히 실패한 적이 있다).
    머리말의 프레임 수가 실제보다 커서 끝 프레임을 못 만나면 마지막으로 풀린 프레임을 넣는다."""
    cap = cv2.VideoCapture(path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total <= 0:
        cap.release()
        return [], [], 0
    want = sorted(set(int(round(q * (total - 1))) for q in np.linspace(0.0, 1.0, n_pick)))
    frames, idx = [], []
    j, wi, prev = 0, 0, None
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if wi < len(want) and j == want[wi]:
            frames.append(fr)
            idx.append(j)
            wi += 1
        prev = (j, fr)
        j += 1
    cap.release()
    if wi < len(want) and prev is not None and (not idx or idx[-1] != prev[0]):
        frames.append(prev[1])
        idx.append(prev[0])
    return frames, idx, j


def scan_video(path, n_pick, tile, salt):
    """영상 하나를 훑는다 → (npz 에 넣을 값 dict, 인식 횟수, 이상 여부). 못 열면 n_frames=0 · rc=-1. 글자 자체는 어디에도 없다."""
    frames, idx, total = sample_video(path, n_pick) if os.path.exists(path) else ([], [], 0)
    if not frames:
        return {"n_frames": 0, "w": 0, "h": 0, "frame": np.zeros(0, np.int32), "fi": np.zeros(0, np.int32), "det": np.zeros((0, 14), np.float32),
                "hsh": np.zeros(0, np.uint64), "full": np.zeros(0, np.int8), "uniq": 0, "rc": -1, "rev": -1, "err": 0, "up": 1, "tile": tile, "ntile": 0}, 0, True
    h, w = frames[0].shape[:2]
    frames = [f if f.shape[:2] == (h, w) else cv2.resize(f, (w, h)) for f in frames]
    uniq = len({hashlib.sha256(f.tobytes()).hexdigest() for f in frames})
    res, rc, rev, errs, nt = run_tiled(frames, w, h, salt, tile)
    fi, det, hs, fl = [], [], [], []
    for m, items in enumerate(res):
        for (vals, hv, sr) in items:
            fi.append(m)
            det.append(vals)
            hs.append(hv)
            fl.append(int(sr == 0))
    bad = bool(rc != 0 or errs or (len(frames) > 1 and uniq <= 1))
    return {"n_frames": total, "w": w, "h": h, "frame": np.asarray(idx, np.int32), "fi": np.asarray(fi, np.int32),
            "det": np.asarray(det, np.float32).reshape(-1, 14), "hsh": np.asarray(hs, np.uint64), "full": np.asarray(fl, np.int8),
            "uniq": uniq, "rc": rc, "rev": rev, "err": errs, "up": 1, "tile": tile, "ntile": nt}, len(frames) * (1 + nt), bad


def scan(which, n_pick, tile, src, tag, only=None):
    from m2_common import ids_of, video_of
    from m2_render import OUT_ROOT
    salt = os.urandom(16).hex()                                       # 이 실행에서만 쓰고 버린다
    out_dir = os.path.join(HERE, "text_dets", which + tag)
    os.makedirs(out_dir, exist_ok=True)
    bad, calls = 0, 0
    t0 = time.time()
    ids = [v for v in ids_of(which) if only is None or v in only]
    for k, vid in enumerate(ids):
        path = video_of(which, vid) if src == "orig" else os.path.join(OUT_ROOT, which, vid + ".mp4")
        d, c, b = scan_video(path, n_pick, tile, salt)
        calls += c
        bad += int(b)
        np.savez(os.path.join(out_dir, vid + ".npz"), src=src, **d)
        if (k + 1) % 20 == 0:
            print(f"   … {k + 1}/{len(ids)} · 인식 {calls}번 · {time.time() - t0:.0f}초", flush=True)
    print(f"[{which}{tag}] 영상 {len(ids)} · 이상 {bad} · 인식 {calls}번 · {time.time() - t0:.0f}초 · 재료 {src} · 조각 {tile}")
    return bad


def zone(cx, cy, w, h):
    fx, fy = cx / w, cy / h
    ex, ey = min(fx, 1 - fx), min(fy, 1 - fy)
    if ex < 0.25 and ey < 0.2:
        return "구석"
    if ey < 0.2:
        return "위·아래 띠"
    if ex < 0.15:
        return "옆 가장자리"
    return "가운데"


def _iou(a, b):
    iw = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    ih = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    return float(iw * ih / max(a[2] * a[3] + b[2] * b[3] - iw * ih, 1e-6))


def clusters_of(z):
    """한 영상의 글자 상자(신뢰도 MIN_CONF 이상)를 «같은 글자 줄» 묶음으로: 서로 다른 프레임의 상자가 30% 넘게 겹치거나(IoU),
    같은 글자(해시 · 신뢰도 SHOW_CONF 이상 · SHOW_LEN 글자 이상)면 한 묶음. 글자 자체는 없다 — 자리·꼴·건수뿐.
    → [{frames(프레임 번호들), n, box(묶음 전체를 덮는 상자 x,y,w,h), rep(대표 = 신뢰도×길이가 가장 큰 것: 프레임 번호,x,y,w,h), conf, len, at, plat,
        kinds, persist(뽑은 프레임의 절반 이상에서 잡힘), show(볼 만한 글자), full(전체 화면에서도 잡혔나), key(대표의 해시)}] — 볼 만한 것 먼저."""
    det, fi, hs, fr = z["det"], z["fi"], z["hsh"], z["frame"]
    fl = z["full"] if "full" in (z.files if hasattr(z, "files") else z) else np.ones(len(det), np.int8)     # z 는 npz 이거나 scan_video 의 dict
    nf = len(fr)
    ok = [int(i) for i in np.flatnonzero(det[:, 4] >= MIN_CONF)] if len(det) else []
    par = {i: i for i in ok}

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for ai, a in enumerate(ok):
        for b in ok[ai + 1:]:
            if fi[a] == fi[b]:
                continue                                              # 같은 프레임의 다른 줄은 묶지 않는다
            same = (hs[a] == hs[b] and min(det[a, 4], det[b, 4]) >= SHOW_CONF and min(det[a, 5], det[b, 5]) >= SHOW_LEN)
            if same or _iou(det[a, :4], det[b, :4]) >= 0.3:
                ra, rb = find(a), find(b)
                if ra != rb:
                    par[rb] = ra
    groups = collections.defaultdict(list)
    for i in ok:
        groups[find(i)].append(i)
    out = []
    for mem in groups.values():
        d = det[mem]
        frames = sorted({int(fr[int(fi[i])]) for i in mem})
        x0, y0 = float(d[:, 0].min()), float(d[:, 1].min())
        x1, y1 = float((d[:, 0] + d[:, 2]).max()), float((d[:, 1] + d[:, 3]).max())
        r = mem[int(np.argmax(d[:, 4] * np.minimum(d[:, 5], 12)))]
        kinds = [nm for nm, c in (("라틴", d[:, 6].max()), ("숫자", d[:, 7].max()), ("한글", d[:, 8].max()), ("한자", d[:, 9].max()), ("가나", d[:, 10].max())) if c > 0]
        c = {"frames": frames, "n": len(frames), "box": (x0, y0, x1 - x0, y1 - y0),
             "rep": (int(fr[int(fi[r])]), float(det[r, 0]), float(det[r, 1]), float(det[r, 2]), float(det[r, 3])),
             "conf": float(d[:, 4].max()), "len": int(d[:, 5].max()), "at": bool(d[:, 12].max() > 0), "plat": int(d[:, 13].max()),
             "kinds": "+".join(kinds) if kinds else "기호만", "persist": len(frames) >= max(2, (nf + 1) // 2),
             "full": bool(fl[mem].max() > 0), "key": int(hs[r])}
        c["show"] = bool((c["conf"] >= SHOW_CONF and c["len"] >= SHOW_LEN) or c["at"] or c["plat"] or c["persist"])
        out.append(c)
    out.sort(key=lambda c: (-int(c["at"] or c["plat"] > 0), -int(c["persist"]), -int(c["show"]), -c["n"], -c["conf"] * min(c["len"], 12)))
    return out


def report(which, tag):
    from m2_common import ids_of
    out_dir = os.path.join(HERE, "text_dets", which + tag)
    V = collections.Counter()
    B = collections.Counter()
    K = collections.Counter()
    hv_videos = collections.defaultdict(set)                           # 해시 → 영상 번호(순번) 모음
    plat_v = collections.defaultdict(set)
    hts, show_hts, per_video = [], [], []
    n_frames_s = 0
    revs, tiles, srcs = set(), set(), set()
    persist_boxes = []
    for vi, vid in enumerate(ids_of(which)):
        p = os.path.join(out_dir, vid + ".npz")
        if not os.path.exists(p):
            V["기록 없음"] += 1
            continue
        z = np.load(p)
        V["영상"] += 1
        nf = len(z["frame"])
        n_frames_s += nf
        revs.add(int(z["rev"]))
        tiles.add((int(z["tile"]) if "tile" in z.files else 0))
        srcs.add(str(z["src"]) if "src" in z.files else "orig")
        V["조각 인식 수"] += nf * (int(z["ntile"]) if "ntile" in z.files else 0)
        if int(z["rc"]) != 0 or int(z["err"]) or (nf > 1 and int(z["uniq"]) <= 1):
            V["이상"] += 1
        det, fi, hs = z["det"], z["fi"], z["hsh"]
        W, H = int(z["w"]), int(z["h"])
        ok = det[:, 4] >= MIN_CONF if len(det) else np.zeros(0, bool)
        if not ok.any():
            continue
        V["글자가 한 번이라도 잡힌 영상"] += 1
        V["글자가 잡힌 프레임"] += len(set(fi[ok].tolist()))
        if (ok & (det[:, 4] >= SHOW_CONF) & (det[:, 5] >= SHOW_LEN)).any():
            V["신뢰도 0.5 이상 · 3글자 이상이 있는 영상"] += 1
        if (ok & (det[:, 12] > 0)).any():
            V["@ 가 든 글자가 있는 영상"] += 1
        for d, hv in zip(det[ok], hs[ok]):
            x, y, w_, h_ = d[:4]
            B["상자"] += 1
            B["자리: " + zone(x + w_ / 2, y + h_ / 2, W, H)] += 1
            hts.append(float(h_))
            kinds = [nm for nm, c in (("라틴", d[6]), ("숫자", d[7]), ("한글", d[8]), ("한자", d[9]), ("가나", d[10])) if c > 0]
            B["꼴: " + ("+".join(kinds) if kinds else "기호만")] += 1
            B["@ 가 든 상자"] += int(d[12] > 0)
            if d[13] > 0:
                B["플랫폼 낱말이 든 상자"] += 1
                plat_v[int(d[13])].add(vi)
            if d[4] >= SHOW_CONF and d[5] >= SHOW_LEN:
                hv_videos[int(hv)].add(vi)
        cl = clusters_of(z)
        sh = [c for c in cl if c["show"]]
        K["묶음"] += len(cl)
        K["볼 만한 묶음"] += len(sh)
        K["볼 만한 묶음 가운데 조각에서만 잡힌 것"] += sum(1 for c in sh if not c["full"])
        K["붙박이 묶음"] += sum(1 for c in cl if c["persist"])
        K["@·플랫폼 묶음"] += sum(1 for c in cl if c["at"] or c["plat"])
        K["볼 만하지 않은 묶음(한 프레임 · 짧거나 흐린 것)"] += len(cl) - len(sh)
        if sh:
            V["볼 만한 글자 묶음이 있는 영상"] += 1
            per_video.append(len(sh))
            show_hts.extend(c["rep"][4] for c in sh)
        if any(c["persist"] for c in cl):
            V["붙박이 글자(같은 줄이 뽑은 프레임의 절반 이상)가 있는 영상"] += 1
            for c in cl:
                if c["persist"]:
                    bx = c["box"]
                    persist_boxes.append((round((bx[0] + bx[2] / 2) / W, 1), round((bx[1] + bx[3] / 2) / H, 1)))
    print(f"== {which}{tag}: 영상 {V['영상']}(기록 없음 {V['기록 없음']} · 이상 {V['이상']}) · 뽑은 프레임 {n_frames_s} · 조각 인식 {V['조각 인식 수']}번"
          f" · 재료 {sorted(srcs)} · 조각 크기 {sorted(tiles)} · Vision 글자 인식 revision {sorted(revs)}")
    for k in ("글자가 한 번이라도 잡힌 영상", "글자가 잡힌 프레임", "신뢰도 0.5 이상 · 3글자 이상이 있는 영상", "@ 가 든 글자가 있는 영상",
              "볼 만한 글자 묶음이 있는 영상", "붙박이 글자(같은 줄이 뽑은 프레임의 절반 이상)가 있는 영상"):
        print(f"   {k}: {V[k]}")
    if B["상자"]:
        a = np.asarray(hts)
        print(f"   글자 상자 {B['상자']} · 높이(화소) 10% {np.percentile(a, 10):.0f} · 중앙 {np.median(a):.0f} · 90% {np.percentile(a, 90):.0f}"
              f" | " + " · ".join(f"{k} {v}" for k, v in sorted(B.items()) if k.startswith("자리")))
        print("   " + " · ".join(f"{k} {v}" for k, v in sorted(B.items(), key=lambda kv: -kv[1]) if k.startswith("꼴")))
        print(f"   @ 가 든 상자 {B['@ 가 든 상자']} · 플랫폼 낱말이 든 상자 {B['플랫폼 낱말이 든 상자']}"
              + (" — " + " · ".join(f"{PLATFORMS[i - 1]} 영상 {len(s)}" for i, s in sorted(plat_v.items())) if plat_v else ""))
        rec = sorted((len(s) for s in hv_videos.values()), reverse=True)
        print(f"   같은 글자(해시)가 여러 영상에 나오는 것: 5편 이상 {sum(1 for r in rec if r >= 5)}가지 · 2~4편 {sum(1 for r in rec if 2 <= r < 5)}가지"
              f" · 가장 많이 겹친 것 {rec[0] if rec else 0}편 (신뢰도 0.5 이상 · 3글자 이상만 · 같은 실행 안에서만 맞는다)")
        print("   글자 줄 묶음(같은 자리이거나 같은 글자): " + " · ".join(f"{k} {v}" for k, v in K.items()))
        if per_video:
            pv = sorted(per_video)
            sh_ = np.asarray(show_hts)
            print(f"   볼 만한 묶음 수(영상별): 중앙 {pv[len(pv) // 2]} · 최대 {pv[-1]} · 4개 넘는 영상 {sum(1 for x in pv if x > 4)}"
                  f" | 대표 상자 높이(화소) 최소 {sh_.min():.0f} · 10% {np.percentile(sh_, 10):.0f} · 중앙 {np.median(sh_):.0f} · 12화소 미만 {int((sh_ < 12).sum())}")
        if persist_boxes:
            c = collections.Counter(persist_boxes)
            print("   붙박이 글자의 자리(화면을 10×10 으로 나눈 칸 · 가로,세로 · 많은 순 5): " + " · ".join(f"({a_:.1f},{b_:.1f}) {n}" for (a_, b_), n in c.most_common(5)))
    return 2 if (V["이상"] or V["기록 없음"]) else 0


def selftest():
    """양성 대조 — 지어낸 그림(무늬 바탕)에 크기를 바꿔 가며 계정 이름 꼴의 글자를 넣고 잡히는지 본다. 음성: 글자 없는 같은 바탕.
    전체 화면(배율 1·2)과 조각(크기 셋)을 나란히 · 글자 자리는 구석과 화면 가운데(조각 이음매에 걸친다) 둘."""
    rng = np.random.default_rng(7)
    W, H = 1280, 720
    base = np.clip(rng.normal(110, 28, (H // 8, W // 8, 3)), 0, 255).astype(np.uint8)
    base = cv2.GaussianBlur(cv2.resize(base, (W, H), interpolation=cv2.INTER_CUBIC), (0, 0), 3)
    sizes = (5, 6, 7, 8, 10, 12, 14, 18, 24)
    word = "@test_user2026"
    bad = 0
    any_hit = False
    for font, fname in ((cv2.FONT_HERSHEY_SIMPLEX, "가는 글꼴"), (cv2.FONT_HERSHEY_DUPLEX, "굵은 글꼴")):
        for place in ("구석", "가운데"):
            frames, regs = [base.copy()], []
            for px in sizes:
                fr = base.copy()
                scale = px / 22.0                                     # 이 글꼴의 대문자 높이는 scale 1 에서 약 22화소
                th = max(1, int(round(px / 12)))
                (tw_, th_), _ = cv2.getTextSize(word, font, scale, th)
                org = (W - tw_ - 20, H - 24) if place == "구석" else ((W - tw_) // 2, H // 2)
                cv2.putText(fr, word, org, font, scale, (255, 255, 255), th, cv2.LINE_AA)
                frames.append(fr)
                regs.append((org[0] - 4, org[1] - th_ - 4, tw_ + 8, th_ + 10))
            modes = [("전체 화면", 0, 1)] + ([("전체 화면 2배", 0, 2)] if place == "구석" else []) + [(f"조각 {t}", t, 1) for t in (480, 320, 256)]
            for nm, tile, up in modes:
                t0 = time.time()
                if tile:
                    res, rc, rev, errs, nt = run_tiled(frames, W, H, os.urandom(8).hex(), tile)
                else:
                    r0, rc, rev, errs = run_frames(frames, W, H, os.urandom(8).hex(), up)
                    res, nt = [[(v, hv, 0) for (v, hv) in items] for items in r0], 0
                dt = time.time() - t0
                neg = len(res[0])
                part, whole = [], []
                for px, reg, items in zip(sizes, regs, res[1:]):
                    inreg = [v for (v, _, _) in items if v[4] >= MIN_CONF and _iou(v[:4], reg) > 0.05]
                    if any(v[5] >= 4 for v in inreg):
                        part.append(px)
                    if any(v[12] > 0 and v[5] >= len(word) - 2 for v in inreg):
                        whole.append(px)
                any_hit = any_hit or bool(part)
                bad += int(rc != 0 or errs or neg)
                calls = len(frames) * (1 + nt)
                print(f"   {fname} · {place} · {nm}: 종료 {rc} · 오류 {errs} · 글자 없는 바탕의 상자 {neg} · 글자가 잡힌 높이(화소) {part if part else '없음'}"
                      f" · 그 가운데 거의 온전히 읽힌 높이 {whole if whole else '없음'} · 인식 {calls}번 {dt:.1f}초({1000 * dt / calls:.0f}ms/번)")
    return 0 if (bad == 0 and any_hit) else 2


def main():
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        return selftest()

    def opt(name, default):
        return a[a.index(name) + 1] if name in a else default
    if a and a[0] == "--report":
        return report(a[1], opt("--tag", default_tag()))
    if not a or a[0] not in ("wlu", "controls"):
        print("사용: m2_text_scan.py wlu|controls [--n 8] [--tile 320] [--src masked|orig] [--tag 꼬리표] [--ids 파일] | --report <set> [--tag 꼬리표] | --selftest")
        return 1
    which = a[0]
    n_pick, tile, src = int(opt("--n", 8)), int(opt("--tile", TILE)), opt("--src", DEFAULT_SRC)
    tag = opt("--tag", default_tag(src, tile))
    only = None
    if "--ids" in a:
        with open(opt("--ids", ""), encoding="utf-8") as f:
            only = {ln.strip() for ln in f if ln.strip()}
    bad = scan(which, n_pick, tile, src, tag, only)
    rc = report(which, tag) if only is None else 0
    return 2 if (bad or rc) else 0


if __name__ == "__main__":
    sys.exit(main())
