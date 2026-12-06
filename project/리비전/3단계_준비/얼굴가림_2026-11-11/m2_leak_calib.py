#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 검증의 양성 대조: 가림을 일부러 모자라게 했을 때 «가린 뒤 다시 검출»이 그것을 잡아내는가(민감도),
제대로 가렸을 때 헛경보는 얼마인가 (2026-11-11 밤). 숫자만 낸다 — 프레임·조각은 메모리에서만 다룬다.

왜: 가린 사본을 다시 검출하면 약한 검출(YuNet 0.3~0.6)이 원본보다 오히려 늘어난다(대조 15편 첫 바퀴: 머리 근처 946 → 2,149).
    그것이 «드러난 얼굴»인지 «검정 타원 둘레를 얼굴로 본 것»인지 가린 사본만으로는 가를 수 없다([tool name withheld] 는 프레임을 보지 않는다).
    → 얼굴이 또렷이 잡히는 자리에서 가림을 일부러 줄이거나 옮겨 «드러난 얼굴»을 만들고, 검증 기준이 그것을 얼마나 잡는지 잰다.

표본: 계획(plan/<set>/<id>.npz 의 hz)에서 원본의 «바로 세워 키운 조각» YuNet 점수가 SEL 이상인 머리 점(K) 자리. 영상마다 PER 개까지 고르게.
조건(원본 프레임에 메모리에서 검정 타원을 그린 뒤, 검증(m2_verify V2)과 같은 조각을 두 검출기로 본다):
  none    가리지 않음(기준)                     plan    계획의 가림 전부(그 프레임)
  konly   머리 점 타원(K) 하나만(검출 상자 없이 기하만)
  shrink  K 타원을 SHRINK 배로 줄임              side    K 타원을 가로(v)로 rv 만큼 옮김(얼굴 반쪽이 드러남)
  down    K 타원을 목 쪽(u)으로 ru 만큼 옮김(눈 쪽이 드러남)      up   정수리 쪽으로 ru 만큼(입·턱 쪽이 드러남)
재는 것(조건마다): 강한 검출(YuNet ≥0.6 또는 Vision)이 있는 비율 · 그 가운데 «샘 꼴»(검증이 «더 가릴 자리»로 돌려주는 것 —
   YuNet 은 얼굴 점이 가림 밖이거나 상자 덮임 < COV_OK · Vision 은 상자 덮임 < COV_OK) ·
   약한 검출(0.3~0.6)만 있는 비율 · 약한 검출의 샘 꼴 · 드러난 정도(가리지 않았을 때의 얼굴 점 5개 가운데 그 조건의 가림 밖에 놓인 수).

실행: ~/pose_models/rtm/bin/python -I m2_leak_calib.py wlu|controls [k/m]     → logs/leak_calib_<set>_<k>of<m>.json
      ~/pose_models/rtm/bin/python -I m2_leak_calib.py wlu|controls --report   → 모아서 표를 찍는다
"""
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2                                                            # noqa: E402
import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
import m2_scan                                                        # noqa: E402
from m2_common import YUNET, ids_of, video_of                         # noqa: E402
from m2_plan import HALF_K, SRC                                       # noqa: E402
from m2_render import draw                                            # noqa: E402

PRM = L.PARAMS
SEL = 0.9                    # 원본 조각의 YuNet 점수가 이 이상인 자리만(얼굴이 또렷한 자리)
PER = 10                     # 영상마다 고르는 자리 수
SHRINK = 0.5
CONDS = ("none", "plan", "konly", "shrink", "side", "down", "up")


def cond_masks(c, e, plan_masks):
    cx, cy, ru, rv, ux, uy = e
    if c == "none":
        return []
    if c == "plan":
        return plan_masks
    if c == "konly":
        return [e]
    if c == "shrink":
        return [(cx, cy, ru * SHRINK, rv * SHRINK, ux, uy)]
    if c == "side":
        return [(cx - uy * rv, cy + ux * rv, ru, rv, ux, uy)]
    if c == "down":
        return [(cx + ux * ru, cy + uy * ru, ru, rv, ux, uy)]
    if c == "up":
        return [(cx - ux * ru, cy - uy * ru, ru, rv, ux, uy)]
    raise ValueError(c)


def one_video(which, vid, det, vis, meta):
    """고른 자리마다 조건별 조각을 두 검출기에 넣는다. YuNet 결과는 바로, Vision 은 넣은 순서로 나중에."""
    z = np.load(os.path.join(HERE, "plan", which, vid + ".npz"))
    hz = z["hz"]
    if not len(hz):
        return 0
    sel = hz[(hz[:, 1] == SRC["K"]) & (hz[:, 8] >= SEL)]
    if not len(sel):
        return 0
    sel = sel[np.argsort(sel[:, 0], kind="stable")]
    pick = sel[np.unique(np.linspace(0, len(sel) - 1, min(PER, len(sel))).round().astype(int))]
    n = int(z["n_frames"])
    plan_masks = {}
    need = {int(r[0]) for r in pick}
    for f, e in zip(z["frame"], z["ell"]):
        if int(f) in need:
            plan_masks.setdefault(int(f), []).append(tuple(float(v) for v in e))
    by_frame = {}
    for r in pick:
        by_frame.setdefault(int(r[0]), []).append(tuple(float(v) for v in r[2:8]))
    cap = cv2.VideoCapture(video_of(which, vid))
    Z = PRM["ZOOM_PX"]
    lo, hi = Z * 0.15, Z * 0.85
    buf = None
    j, last, made = 0, max(by_frame), 0
    while j <= last and j < n:
        ok, fr = cap.read()
        if not ok:
            break
        for e in by_frame.get(j, ()):
            looks = m2_scan.looks("x", e, HALF_K * e[2])
            sample = {"tilt": L.tilt_deg(e[4], e[5]), "ru": e[2], "c": {}}
            for c in CONDS:
                ms = cond_masks(c, e, plan_masks.get(j, []))
                if ms:
                    if buf is None or buf.shape != fr.shape[:2]:
                        buf = np.zeros(fr.shape[:2], dtype=np.uint8)
                    buf[:] = 0
                    for m in ms:
                        draw(buf, m)
                    img = fr.copy()
                    img[buf > 0] = 0
                else:
                    img = fr
                rec = {"y": [], "nv": 0}
                for (_, cx, cy, half, ux, uy) in looks:
                    crop, M = m2_scan.crop_rot(img, cx, cy, half, ux, uy, Z)
                    Mi = cv2.invertAffineTransform(M)
                    k = Z / (2.0 * max(float(half), 4.0))
                    nrm = float(np.hypot(ux, uy))
                    au, av = ((ux / nrm, uy / nrm) if nrm >= 1e-6 else (0.0, 1.0))
                    _, f = det.detect(crop)
                    if f is not None:
                        for r in f:
                            mx, my = float(r[0] + r[2] / 2), float(r[1] + r[3] / 2)
                            if lo <= mx <= hi and lo <= my <= hi:
                                lm = np.array([m2_scan._back(Mi, float(r[4 + 2 * i]), float(r[5 + 2 * i])) for i in range(5)])
                                pc = m2_scan._back(Mi, mx, my)
                                raw = (pc[0], pc[1], float(r[3]) / 2 / k, float(r[2]) / 2 / k, au, av)
                                rec["y"].append((float(r[14]), int(L.lm_out(ms, lm)), lm.tolist(), float(L.cover(ms, raw))))
                    vis.put(crop)
                    meta.append((sample, c, Mi, k, ms, (ux, uy)))
                    rec["nv"] += 1
                sample["c"][c] = rec
            made += 1
        j += 1
    cap.release()
    return made


def run(which, k, m):
    ids = [v for i, v in enumerate(ids_of(which)) if i % m == k]
    Z = PRM["ZOOM_PX"]
    det = cv2.FaceDetectorYN.create(YUNET, "", (Z, Z), 0.3, 0.3, 50)
    vis = m2_scan._Vision(Z, Z)
    meta, samples = [], 0
    t0 = time.time()
    try:
        for i, vid in enumerate(ids, 1):
            samples += one_video(which, vid, det, vis, meta)
            if i % 20 == 0 or i == len(ids):
                print(f"  [{k}/{m}] 진행 {i}/{len(ids)} · 자리 {samples} · {time.time() - t0:.0f}초", flush=True)
    except BaseException:
        vis.kill()
        raise
    vres = vis.close()
    lo, hi = Z * 0.15, Z * 0.85
    seen = {}
    for (sample, c, Mi, kk, ms, (ux, uy)), dets in zip(meta, vres):
        rec = sample["c"][c]
        rec.setdefault("v", [])
        for (x, y, w, h, conf) in dets:
            mx, my = x + w / 2, y + h / 2
            if lo <= mx <= hi and lo <= my <= hi:
                pc = m2_scan._back(Mi, mx, my)
                nrm = float(np.hypot(ux, uy))
                au, av = ((ux / nrm, uy / nrm) if nrm >= 1e-6 else (0.0, 1.0))
                raw = (pc[0], pc[1], h / 2 / kk, w / 2 / kk, au, av)
                rec["v"].append(float(L.cover(ms, raw)))
        seen[id(sample)] = sample
    out = []
    for s in seen.values():
        # 드러난 정도: 가리지 않았을 때 가장 점수 높은 검출의 얼굴 점 5개가 그 조건의 가림 밖에 몇 개
        base = max(s["c"]["none"]["y"], key=lambda q: q[0]) if s["c"]["none"]["y"] else None
        row = {"tilt": round(s["tilt"], 1), "ru": round(s["ru"], 1), "c": {}}
        for c in CONDS:
            rec = s["c"][c]
            ys = rec["y"]
            vs = rec.get("v", [])
            row["c"][c] = {
                "y_hi": sum(1 for q in ys if q[0] >= PRM["Y_HI"]),
                "y_hi_leak": sum(1 for q in ys if q[0] >= PRM["Y_HI"] and (q[1] >= 1 or q[3] < PRM["COV_OK"])),
                "y_hi_lm": sum(1 for q in ys if q[0] >= PRM["Y_HI"] and q[1] >= 1),
                "y_lo": sum(1 for q in ys if q[0] < PRM["Y_HI"]),
                "y_lo_leak": sum(1 for q in ys if q[0] < PRM["Y_HI"] and q[1] >= 1),
                "v": len(vs),
                "v_leak": sum(1 for cv_ in vs if cv_ < PRM["COV_OK"]),
            }
        row["has_base"] = base is not None
        row["lm0"] = base[2] if base is not None else None
        out.append(row)
    # 드러난 정도는 조건의 가림이 필요하다 → 다시 만든다(자리의 타원은 sample 에 없으니 meta 에서 조건별 가림을 찾는다)
    masks_of = {}
    for (sample, c, Mi, kk, ms, _) in meta:
        masks_of[(id(sample), c)] = ms
    for s, row in zip(seen.values(), out):
        if row["lm0"] is None:
            continue
        for c in CONDS:
            row["c"][c]["exposed"] = int(L.lm_out(masks_of[(id(s), c)], np.asarray(row["lm0"])))
    for row in out:
        row.pop("lm0", None)
    p = os.path.join(HERE, "logs", f"leak_calib_{which}_{k}of{m}.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f)
    print(f"[{k}/{m}] 끝: 영상 {len(ids)} · 자리 {len(out)} · {time.time() - t0:.0f}초")
    return 0


def report(which):
    rows = []
    for p in sorted(glob.glob(os.path.join(HERE, "logs", f"leak_calib_{which}_*of*.json"))):
        with open(p, encoding="utf-8") as f:
            rows.extend(json.load(f))
    rows = [r for r in rows if r.get("has_base")]
    if not rows:
        print("결과 없음")
        return 2
    n = len(rows)
    tl = np.array([r["tilt"] for r in rows])
    print(f"== {which} 검증의 양성 대조: 얼굴이 또렷한 자리 {n}개(원본 조각 YuNet ≥{SEL} · 영상마다 {PER}개까지) · 머리 축 기울기 20° 미만 {int((tl < 20).sum())} · 이상 {int((tl >= 20).sum())}")
    print("   조건 | 드러난 얼굴 점(평균/5 · 2개 이상 드러난 자리 비율) | 강한 검출 있음 | 강한 검출의 샘 꼴 있음(= 검증이 «더 가릴 자리»로 돌려줌) | 약한 검출만 있음 | 약한 검출의 샘 꼴만 있음 | 아무 검출 없음")
    name = {"none": "가리지 않음", "plan": "계획의 가림 전부", "konly": "머리 점 타원만", "shrink": f"타원 {SHRINK}배", "side": "가로로 반 옮김", "down": "목 쪽으로 옮김", "up": "정수리 쪽으로 옮김"}
    res = {}
    for c in CONDS:
        cs = [r["c"][c] for r in rows]
        ex = np.array([q.get("exposed", 0) for q in cs])
        strong = np.array([(q["y_hi"] + q["v"]) > 0 for q in cs])
        sleak = np.array([(q["y_hi_leak"] + q["v_leak"]) > 0 for q in cs])
        weak_only = np.array([(q["y_hi"] + q["v"]) == 0 and q["y_lo"] > 0 for q in cs])
        wleak_only = np.array([(q["y_hi_leak"] + q["v_leak"]) == 0 and q["y_lo_leak"] > 0 for q in cs])
        none_ = np.array([(q["y_hi"] + q["v"] + q["y_lo"]) == 0 for q in cs])
        res[c] = (ex, sleak, wleak_only)
        print(f"   {name[c]:<12} | {ex.mean():.2f} · {100 * (ex >= 2).mean():5.1f}% | {100 * strong.mean():5.1f}% | {100 * sleak.mean():5.1f}% | {100 * weak_only.mean():5.1f}% | {100 * wleak_only.mean():5.1f}% | {100 * none_.mean():5.1f}%")
    print("  [드러난 얼굴 점 수별 — 줄이거나 옮긴 네 조건을 합쳐서] 드러난 점 수: 자리 수 · 강한 샘 꼴로 잡힘 · 약한 샘 꼴까지 치면")
    ex = np.concatenate([res[c][0] for c in ("shrink", "side", "down", "up")])
    sl = np.concatenate([res[c][1] for c in ("shrink", "side", "down", "up")])
    wl = np.concatenate([res[c][2] for c in ("shrink", "side", "down", "up")])
    for kx in range(6):
        m = ex == kx
        if m.sum():
            print(f"     {kx}개: {int(m.sum())} · {100 * sl[m].mean():5.1f}% · {100 * (sl[m] | wl[m]).mean():5.1f}%")
    ex, sl, wl = res["plan"]
    print(f"  [헛경보 — 계획의 가림 전부] 강한 샘 꼴 {100 * sl.mean():.2f}% ({int(sl.sum())}/{n}) · 약한 샘 꼴만 {100 * wl.mean():.2f}% ({int(wl.sum())}/{n}) · 그때 드러난 얼굴 점이 1개 이상인 자리 {int((ex >= 1).sum())}")
    return 0


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("wlu", "controls"):
        print("사용: m2_leak_calib.py wlu|controls [k/m] | --report")
        return 1
    if len(a) > 1 and a[1] == "--report":
        return report(a[0])
    k, m = (int(x) for x in (a[1] if len(a) > 1 else "0/1").split("/"))
    return run(a[0], k, m)


if __name__ == "__main__":
    sys.exit(main())
