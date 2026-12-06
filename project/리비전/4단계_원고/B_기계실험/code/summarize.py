# -*- coding: utf-8 -*-
"""조건별 «영상 × 문항 × 파이프라인» 요약 줄 — 공개 꼴 출력(담당 B · 2026-11-16).

프레임 단위 값(자세 좌표 · 시계열)은 읽기만 하고 내보내지 않는다(재설계서 6-1 403행 «영상 · 문항당 요약 스칼라만»).
특징은 1차 정의 그대로(lib/v2/features.py — 사전고정 해시 20047c02… · common.py ac2a9c18…)를 lib/features_h3 의 길로 부른다.
사람 선택: 배포 쪽은 공통 규칙(6-1 399행 · config selection 결정값 = iou · index0 · clip · single) — 그 조건의 참조 상자로 고른다.
  F-h1 만 «각자의 기본 선택»(배포 0번 사람 = 페이지 기본).
문턱: 1차 전체 적합 Youden(b_common.thresholds — 지문 단언). 판정 flag = 특징 ≥ 문턱(cv.py predict 와 같은 «>=»).
실패(짝 규칙 6-3 412행): 사람을 못 찾음 · 특징을 못 계산함 → fail 1 · 값 · flag 칸은 비운다.
M_OVERALL 줄의 score = flag(0/1 · 11-17 메인 결정 — 분석 코드 MD-14 (나)): 1차 규칙은 문턱 any-flag 라 연속 점수가 없다.
  «max_k (특징 − 문턱)/척도» 꼴(가)는 척도가 고정 글에 pathGap 하나뿐이라 새 상수를 뒤늦게 정하게 되므로 쓰지 않는다.
  이 점수의 AUC 는 이분 규칙의 AUC(= 균형 정확도)다. 실패 줄은 빈칸 그대로.
출력: <out>/<머리>_기계_<조건>.csv(줄 = 영상 × 파이프라인 × 문항) · <out>/<머리>_기계영상_<조건>.csv(줄 = 영상 × 파이프라인) · 머리 기본 WLU(MobiPhysio 는 MOBI)
쓰는 법: python summarize.py --cond <조건> [--items items.json] [--work <폴더>] [--out <폴더>] [--prefix WLU|MOBI]
"""
import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "lib"))
import b_common as BC  # noqa: E402
import features_h3 as FH  # noqa: E402

SEL = {"overlap": "iou", "no_box": "index0", "clip_pose_box": True, "single_pose_shortcut": True}   # G config selection 결정값(11-15)
FEATS = ("pathGap", "upN", "downN", "kneeRise", "travel")
ROW_COLS = ["vid", "ex", "condition", "pipeline", "item_id", "feature", "value", "threshold", "direction", "flag", "score", "fail", "why_fail"]
VID_COLS = ["vid", "ex", "condition", "pipeline", "fail", "why_fail", "n_grid", "n_with_pose", "det_rate", "frames_used",
            "app_gate", "app_verdict", "sel_nonzero_index", "sel_no_box", "sel_zero_overlap"]
NAMES = FH.NAMES
IDX = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]


def jload(p):
    return json.load(open(p, encoding="utf-8")) if p and os.path.exists(p) else None


def realign(ref, dv):
    """G selfcheck/fj_impact.py realign() 의 그대로 사본(압축 변경표 25 줄) — 참조 frames 를 브라우저가 그린 프레임(VideoFrame 시각)으로."""
    import numpy as np
    ts = np.array(ref["frame_ts"])
    rows = dv["fh1"]["rows"]
    proc = ref["proc"]
    frames, moved, missing = [], 0, 0
    for j, g in enumerate(ref["grid"]):
        s = g["src_i"]
        if j < len(rows) and rows[j].get("vf_ts") is not None:
            s = int(np.argmin(np.abs(ts - rows[j]["vf_ts"] / 1e6)))
        moved += int(s != g["src_i"])
        f = proc.get(str(s))
        if f is None:
            missing += 1
            continue
        if "kp" not in f:
            continue
        frames.append({"t": round(g["t"], 3), "t_raw": g["t"], "src_i": s,
                       "kp2d": {nm: [f["kp"][ix][0], f["kp"][ix][1], f["score"][ix]] for nm, ix in zip(NAMES, IDX)}})
    if missing:
        return None, moved, missing
    alt = dict(ref)
    alt["frames"] = frames
    alt["n_samples_with_pose"] = len(frames)
    return alt, moved, missing


def item_rows(vid, ex, cond, pipe, f, why, th):
    out = []
    flags = []
    for iid, exs, feat, thk, d in BC.MACHINE_ITEMS:
        if ex not in exs:
            continue
        v = None if f is None else f.get(feat)
        t = th.get(thk) if thk else None
        if v is None:
            out.append({"vid": vid, "ex": ex, "condition": cond, "pipeline": pipe, "item_id": iid, "feature": feat, "value": "",
                        "threshold": "" if t is None else t, "direction": d, "flag": "", "score": "", "fail": 1,
                        "why_fail": why or f"특징 {feat} 없음"})
            continue
        fl = "" if t is None else int(v >= t)
        if t is not None:
            flags.append(fl)
        out.append({"vid": vid, "ex": ex, "condition": cond, "pipeline": pipe, "item_id": iid, "feature": feat, "value": repr(float(v)),
                    "threshold": "" if t is None else t, "direction": d, "flag": fl, "score": repr(float(d * v)), "fail": 0, "why_fail": ""})
    ok = f is not None and all(r["fail"] == 0 for r in out if r["threshold"] != "")
    ov = int(any(flags)) if ok else ""
    out.append({"vid": vid, "ex": ex, "condition": cond, "pipeline": pipe, "item_id": "M_OVERALL", "feature": "any_flag(first-round rule)",
                "value": "", "threshold": "", "direction": 1, "flag": ov, "score": ov,
                "fail": 0 if ok else 1, "why_fail": "" if ok else (why or "문항 특징 일부 없음")})
    return out


def ref_side(ref, ex):
    if ref is None or not ref.get("opened", True):
        return None, "참조: 열리지 않음/기록 없음", {}
    if not ref.get("n_samples_with_pose") and not ref.get("frames"):
        return None, "참조: 사람을 못 찾음(모든 격자)", {}
    f = FH.run_features(FH.ref_to_raw(ref, ex))
    info = {"n_grid": ref.get("n_samples"), "n_with_pose": ref.get("n_samples_with_pose"),
            "det_rate": (round(ref["n_samples_with_pose"] / ref["n_samples"], 4) if ref.get("n_samples") else ""),
            "frames_used": (f or {}).get("n", "")}
    return f, ("" if f else "참조: 특징 계산 불가(프레임 < 5 · 몸통 길이 0)"), info


def dep_side(dep, ref, ex, sel_default=False):
    if dep is None or not dep.get("opened"):
        return None, "배포: 브라우저가 열지 못함/기록 없음", {}
    d, st = FH.dep_to_raw(dep, None if sel_default else ref, SEL, ex)
    q = dep["result"]["quality"]
    j = dep["result"].get("judgment") or {}
    info = {"n_grid": len(dep.get("dumpAll") or []), "n_with_pose": st.get("n_with_pose"),
            "det_rate": q.get("detRate"), "app_gate": int(bool(q.get("gatePassed"))),
            "app_verdict": ("" if j.get("passed") is None else int(not j["passed"])),    # 1 = 앱이 «고칠 점이 있다»(incorrect)
            "sel_nonzero_index": st.get("nonzero_index"), "sel_no_box": st.get("no_box"), "sel_zero_overlap": st.get("zero_overlap")}
    if d is None:
        return None, "배포: 사람을 못 찾음(모든 격자)", info
    f = FH.run_features(d)
    info["frames_used"] = (f or {}).get("n", "")
    return f, ("" if f else "배포: 특징 계산 불가(프레임 < 5 · 몸통 길이 0)"), info


def sources(cond, it, work):
    """반환 [(pipeline, kind, ref, dep)] — kind ∈ ref · dep."""
    gk = it.get("g_key") or it["key"]
    G = BC.G_OUT
    if cond == "main":
        r, d = jload(os.path.join(G, "ref", gk + ".json")), jload(os.path.join(G, "dep_video", gk + ".json"))
        return [("rtmpose", "ref", r, None), ("mediapipe", "dep", r, d)]
    if cond == "F-i":
        r, d = jload(os.path.join(G, "ref", gk + ".json")), jload(os.path.join(G, "dep_image", gk + ".json"))
        return [("mediapipe_image", "dep", r, d)]
    if cond == "F-h1":
        r, d = jload(os.path.join(G, "ref", gk + ".json")), jload(os.path.join(G, "dep_video", gk + ".json"))
        return [("mediapipe_index0", "dep_default", r, d)]
    if cond == "F-j":
        r, d = jload(os.path.join(G, "ref", gk + ".json")), jload(os.path.join(G, "dep_video", gk + ".json"))
        alt = None
        if r and d and r.get("opened") and d.get("opened"):
            alt, _m, _x = realign(r, d)
        return [("rtmpose_realigned", "ref", alt, None)]
    if cond == "F-g":
        r0 = jload(os.path.join(G, "ref", gk + ".json"))
        out = []
        for pipe in ("rtmpose_m_yoloxm", "rtmpose_s_yoloxtiny", "rtmpose_x_yoloxtiny"):
            s = jload(os.path.join(BC.FG_DIR, pipe, it["key"] + ".json"))
            if s is not None and r0 is not None:
                s = dict(s)
                s["opened"] = True
                s["key"] = it["key"]
                s["n_samples"] = r0.get("n_samples")
                s["n_samples_with_pose"] = len(s.get("frames") or [])
            out.append((pipe, "ref", s, None))
        return out
    base = os.path.join(work, cond)
    r = jload(os.path.join(base, "ref", it["key"] + ".json"))
    d = jload(os.path.join(base, "dep", it["key"] + ".json"))
    return [("rtmpose", "ref", r, None), ("mediapipe", "dep", r, d)]


def summarize(cond, items, work, out_dir, th=None, prefix="WLU"):
    th = th or BC.thresholds()
    rows, vrows = [], []
    for it in items:
        vid, ex = it["key"], it["ex"]
        for pipe, kind, ref, dep in sources(cond, it, work):
            if kind == "ref":
                f, why, info = ref_side(ref, ex)
            else:
                f, why, info = dep_side(dep, ref, ex, sel_default=(kind == "dep_default"))
            rows += item_rows(vid, ex, cond, pipe, f, why, th)
            vr = {c: "" for c in VID_COLS}
            vr.update({"vid": vid, "ex": ex, "condition": cond, "pipeline": pipe, "fail": int(f is None), "why_fail": why})
            vr.update({k: v for k, v in info.items() if k in VID_COLS})
            vrows.append(vr)
    os.makedirs(out_dir, exist_ok=True)
    p1 = os.path.join(out_dir, f"{prefix}_기계_{cond}.csv")
    p2 = os.path.join(out_dir, f"{prefix}_기계영상_{cond}.csv")
    for p, cols, rs in ((p1, ROW_COLS, rows), (p2, VID_COLS, vrows)):
        with open(p + ".part", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rs)
        os.replace(p + ".part", p)
    return rows, vrows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", required=True)
    ap.add_argument("--items", default=BC.ITEMS_WLU)
    ap.add_argument("--work", default=BC.WORK_DEFAULT)
    ap.add_argument("--out", default=BC.OUT_DEFAULT)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--keys")
    ap.add_argument("--prefix", default="WLU")
    a = ap.parse_args()
    items = BC.load_items(a.items, a.limit, a.keys.split(",") if a.keys else None)
    rows, vrows = summarize(a.cond, items, a.work, a.out, prefix=a.prefix)
    nf = sum(1 for v in vrows if v["fail"])
    print(f"summarize {a.cond} · 영상 {len(items)} · 줄 {len(rows)} · 영상×파이프라인 {len(vrows)} · 실패 {nf}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
