# -*- coding: utf-8 -*-
"""두 파이프라인의 좌표 → 공통 사람 선택 → 1차 v2 특징(같은 코드) → H3 점수 · 실패 표시.

재설계서 v0.4 줄:
  6-1 397행 항목 특징 «1차에서 정한 특징 정의와 문턱을 그대로» → lib/v2/features.py · common.py 는 1차 `02_하니스/판정v2/` 의 바이트 그대로 사본.
  6-1 398행 H3 점수 «대응 특징들의 (특징 − 임계)를 1차 WLU 분포의 척도로 나눈 값의 최댓값 · 두 파이프라인의 랜드마크에 똑같이 · 방향 고정»
        → h3_score(). 대응표 · 임계 · 척도 · 방향은 config h3_score 칸(«결정 전»이면 sealed 모드가 거부한다 — 이 파일은 값을 정하지 않는다).
  6-1 399행 사람 선택 «가장 큰 YOLOX 상자와 가장 많이 겹치는 사람» → select_person(). 겹침 꼴(IoU) · 상자가 없을 때의 규칙은 config selection 칸.
  6-3 412행 검출 실패 «그 영상에서 사람을 못 찾음 · 문항 특징을 못 계산함» → fail 표시와 까닭.
변환 규칙:
  배포 쪽: 하니스 사본이 남긴 dumpAll(모든 사람 33점 · 반올림 없음)에서 고른 사람의 12점을 배포 페이지 rawLM 과 같은 꼴
        (x · y 4자리 · visibility 3자리(없으면 1) · z 4자리 · t 3자리 — JS toFixed 와 같은 반올림)로 다시 만든다 → 고른 사람이 0번이면
        페이지 rawLM 과 바이트까지 같다(tests/test_dep_rawlm_parity.py).
  참조 쪽: 1차 `판정v2/eval_model.py` to_raw() 37–50행과 같은 꼴(p = [x/W, y/H, 점수, 0.0] · aspect = W/H) — 운동만 config 에서.
"""
import json
import math
import os
import sys
import tempfile
from decimal import Decimal, ROUND_HALF_UP, ROUND_HALF_DOWN

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "v2"))
import features as FT  # noqa: E402  (1차 판정v2/features.py 사본)

NAMES = ["l_shoulder", "r_shoulder", "l_elbow", "r_elbow", "l_wrist", "r_wrist",
         "l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle"]
LMK = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]   # 배포 페이지 319행과 같은 순서


def js_tofixed(x, f):
    """JS Number.prototype.toFixed(f) 뒤 단항 + 와 같은 값. 이진 값의 정확한 10진 전개에서 반올림 · 동률이면 큰 쪽(n)."""
    d = Decimal(x)
    q = Decimal(1).scaleb(-f)
    r = d.quantize(q, rounding=ROUND_HALF_UP if d >= 0 else ROUND_HALF_DOWN)
    return float(r)


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def overlap(a, b, kind):
    if kind == "iou":
        return iou(a, b)
    if kind == "intersection":
        ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
        return ix * iy
    raise ValueError("selection.overlap 이 «iou» · «intersection» 이 아니다: %r" % kind)


def pose_box(pose, W, H, clip=True):
    xs = [p[0] * W for p in pose]
    ys = [p[1] * H for p in pose]
    b = [min(xs), min(ys), max(xs), max(ys)]
    if clip:
        b = [max(0.0, b[0]), max(0.0, b[1]), min(float(W), b[2]), min(float(H), b[3])]
    return b


def largest_box(boxes):
    if not boxes:
        return None
    ar = [(b[2] - b[0]) * (b[3] - b[1]) for b in boxes]
    return boxes[max(range(len(boxes)), key=lambda i: (ar[i], -i))][:4]   # 같으면 앞 상자(np.argmax 와 같음)


def select_person(poses, W, H, ref_boxes, sel):
    """반환 (고른 번호, 표시). sel = config selection 값 {"overlap": "iou"|"intersection", "no_box": "index0", "clip_pose_box": true}."""
    if len(poses) == 1 and sel.get("single_pose_shortcut", True):
        return 0, "single"
    lb = largest_box(ref_boxes or [])
    if lb is None:
        if sel["no_box"] == "index0":
            return 0, "no_box"
        raise ValueError("selection.no_box 규칙이 «index0» 이 아니다: %r" % sel["no_box"])
    sc = [overlap(pose_box(p, W, H, sel.get("clip_pose_box", True)), lb, sel["overlap"]) for p in poses]
    best = max(range(len(sc)), key=lambda i: (sc[i], -i))
    return best, ("zero_overlap" if sc[best] <= 0 else "chosen")


def dep_to_raw(rec, ref, sel, ex):
    """배포 기록(dep_browser 출력) + 참조 기록(상자) → features.py 가 읽는 dict. 반환 (d 또는 None, 선택 통계)."""
    W, H = rec["result"]["video"]["w"], rec["result"]["video"]["h"]
    grid = (ref.get("grid") or []) if ref else []
    proc = (ref.get("proc") or {}) if ref else {}
    raw, stats = [], {"single": 0, "chosen": 0, "no_box": 0, "zero_overlap": 0, "nonzero_index": 0, "n_samples": 0, "n_with_pose": 0}
    for j, e in enumerate(rec["dumpAll"]):
        stats["n_samples"] += 1
        poses = e.get("poses") or []
        if not poses:
            continue
        stats["n_with_pose"] += 1
        boxes = None
        if j < len(grid):
            pr = proc.get(str(grid[j]["src_i"]))
            boxes = [b[:4] for b in (pr or {}).get("boxes", [])]
        k, how = select_person(poses, W, H, boxes, sel)
        stats[how] += 1
        stats["nonzero_index"] += int(k != 0)
        kp = poses[k]
        worlds = e.get("world") or []
        wk = worlds[k] if k < len(worlds) else None
        raw.append({"t": js_tofixed(e["t"], 3),
                    "p": [[js_tofixed(kp[i][0], 4), js_tofixed(kp[i][1], 4),
                           js_tofixed(kp[i][3] if kp[i][3] is not None else 1, 3),
                           js_tofixed(kp[i][2] if kp[i][2] is not None else 0, 4)] for i in LMK],
                    "w": [[js_tofixed(wk[i][0], 4), js_tofixed(wk[i][1], 4), js_tofixed(wk[i][2], 4)] for i in LMK] if wk else None})
    q = rec["result"]["quality"]
    d = {"id": rec["key"], "ex": ex, "aspect": W / H, "rawLM": raw,
         "quality": {"detRate": q.get("detRate"), "gatePassed": q.get("gatePassed")}}
    return (d if raw else None), stats


def ref_to_raw(ref, ex):
    """1차 eval_model.to_raw() 꼴. quality.detRate 는 참조 자신의 값(격자 표본 가운데 자세가 있는 비율)."""
    W, H = ref["width"], ref["height"]
    raw = []
    for f in ref["frames"]:
        k = f.get("kp2d") or {}
        if not all(n in k for n in NAMES):
            continue
        raw.append({"t": f["t"], "p": [[k[n][0] / W, k[n][1] / H, k[n][2] if len(k[n]) > 2 else 1.0, 0.0] for n in NAMES], "w": None})
    det = (ref["n_samples_with_pose"] / ref["n_samples"]) if ref.get("n_samples") else 0.0
    d = {"id": ref["key"], "ex": ex, "aspect": W / H, "rawLM": raw, "quality": {"detRate": round(det, 3), "gatePassed": None}}
    return d if raw else None


def run_features(d):
    """1차 features.features(path) 를 그대로 부른다(파일을 거친다 — 1차 eval_model.feats_from_std 와 같은 길)."""
    if d is None:
        return None
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        json.dump(d, open(path, "w"))
        return FT.features(path)
    finally:
        os.remove(path)


def h3_score(f, spec):
    """spec = config h3_score 값 {"features": [{"name", "threshold", "scale", "direction"}], "combine": "max"}.
    반환 (점수 또는 None, 실패 까닭 또는 "")."""
    if f is None:
        return None, "특징 계산 불가(프레임 < 5 · 몸통 길이 0 · 자세 없음)"
    vals = []
    for it in spec["features"]:
        x = f.get(it["name"])
        if x is None or (isinstance(x, float) and not math.isfinite(x)):
            return None, f"특징 {it['name']} 없음"
        if not (it["scale"] and it["scale"] > 0):
            raise ValueError(f"척도가 0 이하: {it['name']}")
        vals.append(it["direction"] * (x - it["threshold"]) / it["scale"])
    if spec.get("combine", "max") != "max":
        raise ValueError("h3_score.combine 은 «max» 만(6-1 398행)")
    return max(vals), ""


def _score(f, cfg_h3):
    """특징 → (점수, 실패 0/1, 까닭). H3 규칙이 없으면(시험 모드의 «결정 전») 점수 없이 특징 실패만 센다."""
    if f is None:
        return None, 1, "특징 계산 불가(프레임 < 5 · 몸통 길이 0)"
    if cfg_h3 is None:
        return None, 0, "H3 점수 규칙 없음(결정 전) — 점수 없이 특징만"
    s, why = h3_score(f, cfg_h3)
    return s, int(s is None), why


def score_video(key, dep_rec, ref_rec, cfg_sel, cfg_h3, ex):
    out = {"video_key": key}
    # 참조
    if ref_rec is None or not ref_rec.get("opened"):
        out.update(score_ref=None, fail_ref=1, why_ref="참조: 열리지 않음/기록 없음", feat_ref=None)
    elif not ref_rec.get("n_samples_with_pose"):
        out.update(score_ref=None, fail_ref=1, why_ref="참조: 사람을 못 찾음(모든 격자)", feat_ref=None)
    else:
        fr = run_features(ref_to_raw(ref_rec, ex))
        s, fl, why = _score(fr, cfg_h3)
        out.update(score_ref=s, fail_ref=fl, why_ref=why, feat_ref=fr)
    # 배포
    if dep_rec is None or not dep_rec.get("opened"):
        out.update(score_dep=None, fail_dep=1, why_dep="배포: 브라우저가 열지 못함/기록 없음", feat_dep=None, sel_dep=None)
    else:
        d, st = dep_to_raw(dep_rec, ref_rec, cfg_sel, ex)
        out["sel_dep"] = st
        if d is None:
            out.update(score_dep=None, fail_dep=1, why_dep="배포: 사람을 못 찾음(모든 격자)", feat_dep=None)
        else:
            fd = run_features(d)
            s, fl, why = _score(fd, cfg_h3)
            out.update(score_dep=s, fail_dep=fl, why_dep=why, feat_dep=fd)
    out["n_grid_ref"] = ref_rec.get("n_samples") if ref_rec else None
    out["n_grid_dep"] = len(dep_rec.get("dumpAll") or []) if dep_rec and dep_rec.get("opened") else None
    return out
