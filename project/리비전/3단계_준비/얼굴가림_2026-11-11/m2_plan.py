#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 가림 계획: 영상마다 «어느 프레임의 어디를 가릴지»(타원 목록)를 숫자로 만든다 (2026-11-11 밤, 설계서 M2).

신호(합집합):
  K  화면의 모든 사람의 머리 점으로 만든 타원(주 신호 — 검출기는 얼굴이 보이는 프레임의 절반 넘게 놓친다)
  I  같은 사람의 앞뒤 자리로 이은 타원(머리 점이 끊긴 프레임)      H  줄기의 처음·끝을 조금 더 이어 둔 타원
  S  머리 점은 없고 어깨는 잡힌 프레임의 «어깨 위» 타원(화면 위쪽에 걸린 얼굴)
  y/Y  전체 화면 YuNet 검출 상자(머리 근처이고 크기·자리가 그 머리에 맞으면(m2_lib.head_fit) 0.3 이상 · 사람 상자 밖의 작은 것 0.6 이상)
  V  전체 화면 Apple Vision 검출 상자(머리 근처에서는 크기·자리가 맞는 것 · 그 밖은 전부)
  z  모든 머리 자리(K·I·H·S)를 «바로 세워 키운» 조각에서 두 검출기가 본 얼굴 상자 — 가리기 전 원본에서 본다
     (누운 얼굴 · 작은 얼굴은 전체 화면 검출이 거의 못 잡는다 · 반쯤 가려진 얼굴은 가린 뒤에는 검출이 더 어렵다 → 원본에서 찾아 둔다)
  o  사람 상자 밖의 낮은 점수 YuNet 검출(0.3~0.6) 가운데 «작은 것»(타원 넓이 ≤ 화면의 BIG_FRAC) — 확인 없이 가린다
     (평가 대상이 없는 자리이고 넓이가 작아 잃을 것이 없다 · 작은 얼굴은 두 검출기 모두 다시 봐도 못 가른다)
  f  사람 상자 밖의 같은 자리에 (작은) 검출이 FILL_MIN 번 넘게 있으면 처음~끝 프레임 사이도 가린다(그 프레임에 그 자리가 사람 상자 안이면 건너뛴다)
  Z  후보(아래) 가운데 «키운 조각»에서 같은 자리·같은 크기로 다시 잡힌 것, 그리고 후보 조각에서 강하게 잡힌 얼굴(크기 관문을 지난 것)
  후보 = 자동으로 가리지 않고 «키운 조각»으로 가르는 검출: 몸 위(사람 상자 안 · 머리 밖) · 사람 상자 밖의 큰 것 · 머리 근처인데 머리보다 크고 치우친 것
     «머리 근처의 크고 치우친 것»(머리큰)은 다시 잡혀도 그 상자를 가리지 않는다(v3.1 — 머리+어깨 덩어리를 얼굴로 본 것이 키운 조각에서도 그대로 잡힌다.
      가리면 어깨가 덮인다: WLU 어깨 점 덮임 3.4% → 14.6%). 상태 3 으로 적어 눈 확인 화면의 머리 칸 하나(그 프레임)로 보인다 · 머리 자리 조각의 z 도 같은 관문.
     (v3, 11-11 밤 — 대조 15편 첫 바퀴: 580화소짜리 낮은 점수 상자가 «조각 안의 진짜 얼굴» 때문에 확인 처리돼 통째로 가려졌고(화면의 18%),
      사람 상자 밖 800화소짜리 낮은 점수 검출이 그대로 가려지고 채워졌다(화면의 20%) — logs/_r1_controls/)
  C  가린 사본을 다시 검출해서 «가림 밖에서 얼굴을 본다»고 나온 자리(검증이 돌려준 것 — closure/<set>/<id>.npz)
  M  사람이 눈으로 보고 더한 가림(manual/<set>.csv — id,frame_a,frame_b,cx,cy,ru,rv)
  + I·H·f 를 뺀 모든 가림을 앞뒤 DILATE 프레임에도 둔다.
확인되지 않은 후보는 가리지 않고 눈 확인 목록으로 넘긴다 — 이미 다른 가림에 COV_OK 넘게 덮인 것은 목록에서 뺀다(손·무릎의 헛검출을 그대로 덮으면 평가 부위가 가려진다 —
WLU 에서 원래 점수 0.6 이상인 미확인 104개의 가장 가까운 자세 점: 손목 57 · 팔꿈치 13 · 발 9, logs/cand_report_wlu.txt).
프레임·얼굴 조각은 파일로도 화면으로도 내보내지 않는다. 표준출력에는 집계만 찍는다.

실행: ~/pose_models/rtm/bin/python -I m2_plan.py wlu|controls [k/m] [--ids <id 목록 파일>]
산출: plan/<set>/<id>.npz(타원 목록) · plan/<set>/<id>.json(그 영상의 집계 — m2_plan_report.py 가 모은다)
종료: 0 = 끝 · 2 = 재료가 모자라거나(모든 사람 점 · Vision 검출) 프레임 수가 안 맞는 영상이 있다
"""
import csv
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                                                    # noqa: E402

import m2_lib as L                                                    # noqa: E402
import m2_scan                                                        # noqa: E402
from m2_common import SETS, ids_of, load_dets, load_pose, video_of    # noqa: E402

SRC = {"K": 1, "I": 2, "H": 3, "S": 4, "Y": 5, "y": 6, "V": 7, "Z": 8, "o": 9, "M": 10, "z": 11, "C": 12, "f": 13}
HEAD_SRC = (SRC["K"], SRC["I"], SRC["H"], SRC["S"])
CLS = {"머리": 0, "밖": 1, "몸": 2, "머리큰": 3, "밖큰": 4}      # 후보의 자리(cand 의 7번째 칸) — 0·1 은 옛 판에만
FALLBACK_BOX = 0.20          # 크기 신호가 전혀 없을 때: 사람 상자 높이의 이 배를 s 로 쓴다(그런 타원은 따로 센다)
PRM = L.PARAMS
HALF_K = PRM["ZOOM_HEAD"] / PRM["RU"]                   # 머리 타원 세로 반지름 → 잘라 낼 반 변
LIMB = (5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)      # 어깨·팔꿈치·손목·엉덩이·무릎·발목
_MANUAL = {}


def load_manual(which):
    """눈 확인에서 더한 가림 {id: [(frame_a, frame_b, 타원)]}. 파일이 없으면 빈 dict."""
    if which in _MANUAL:
        return _MANUAL[which]
    out = {}
    p = os.path.join(HERE, "manual", which + ".csv")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                e = (float(r["cx"]), float(r["cy"]), float(r["ru"]), float(r["rv"]), 0.0, 1.0)
                out.setdefault(r["id"], []).append((int(r["frame_a"]), int(r["frame_b"]), e))
    _MANUAL[which] = out
    return out


_HSCALE = {}


def load_headscale(which):
    """눈 확인에서 «머리 가림이 모자라다»고 표시된 영상의 머리 타원 배율 {id: 배율}(manual/<set>_headscale.csv — id,scale). 없으면 빈 dict."""
    if which in _HSCALE:
        return _HSCALE[which]
    out = {}
    p = os.path.join(HERE, "manual", which + "_headscale.csv")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[r["id"]] = max(out.get(r["id"], 1.0), float(r["scale"]))
    _HSCALE[which] = out
    return out


def load_closure(which, vid):
    """검증이 돌려준 «더 가릴 자리» [(프레임, 타원)]. 없으면 빈 목록."""
    p = os.path.join(HERE, "closure", which, vid + ".npz")
    if not os.path.exists(p):
        return []
    z = np.load(p)
    return [(int(f), tuple(float(v) for v in e)) for f, e in zip(z["frame"], z["ell"])]


def shoulder_ellipse(kp, sc):
    """머리 점이 안 잡힌 사람 — 어깨 위쪽을 덮는 타원. 어깨가 없으면 None."""
    if sc[L.L_SH] < L.TAU or sc[L.R_SH] < L.TAU:
        return None
    m = (kp[L.L_SH] + kp[L.R_SH]) / 2.0
    wsh = float(np.linalg.norm(kp[L.L_SH] - kp[L.R_SH]))
    up = np.array([0.0, -1.0])
    torso = float("nan")
    if sc[L.L_HIP] >= L.TAU and sc[L.R_HIP] >= L.TAU:
        hm = (kp[L.L_HIP] + kp[L.R_HIP]) / 2.0
        torso = float(np.linalg.norm(m - hm))
        if torso >= 5:
            up = (m - hm) / torso
    q = max(wsh, 0.5 * torso if np.isfinite(torso) else 0.0)
    if q < 8:
        return None
    c = m + PRM["SH_UP"] * q * up
    return (float(c[0]), float(c[1]), PRM["SH_RU"] * q + PRM["ABS_PAD"], PRM["SH_RV"] * q + PRM["ABS_PAD"], float(-up[0]), float(-up[1]))


def lerp_ell(a, b, t):
    v = [a[i] + (b[i] - a[i]) * t for i in range(6)]
    nrm = (v[4] ** 2 + v[5] ** 2) ** 0.5
    if nrm < 1e-6:
        v[4], v[5] = a[4], a[5]
    else:
        v[4], v[5] = v[4] / nrm, v[5] / nrm
    return tuple(v)


def scaled(e, k):
    return (e[0], e[1], e[2] * k, e[3] * k, e[4], e[5])


def cluster_idx(rows):
    """rows: [(프레임, cx, cy, 크기)] → 같은 자리 묶음 [[rows 의 번호, …], …] (프레임 순서로 · 중심이 묶음 중심에서 크기 안이면 같은 묶음)."""
    cl = []
    for idx in sorted(range(len(rows)), key=lambda i: rows[i][0]):
        _, cx, cy, sz = rows[idx]
        hit = None
        for c in cl:
            lim = max(sz, c["sz"])
            if abs(cx - c["cx"]) <= lim and abs(cy - c["cy"]) <= lim:
                hit = c
                break
        if hit is None:
            cl.append({"cx": cx, "cy": cy, "sz": sz, "m": [idx]})
        else:
            k = len(hit["m"])
            hit["cx"] = (hit["cx"] * k + cx) / (k + 1)
            hit["cy"] = (hit["cy"] * k + cy) / (k + 1)
            hit["sz"] = max(hit["sz"], sz)
            hit["m"].append(idx)
    return [c["m"] for c in cl]


def build(which, vid):
    P = load_pose(which, vid)
    PA = L.load_people(which, vid)
    Y = load_dets(which, vid)
    try:
        V = L.load_vision(which, vid)
    except FileNotFoundError:
        V = None
    if PA is None or V is None:
        return None, "재료 없음"
    n = P["n"]
    if not (Y["n"] == n == V["n"]):
        return None, "프레임 수 불일치"
    zy = np.load(os.path.join(SETS[which][1], vid + ".npz"))
    W, H = int(zy["w"]), int(zy["h"])
    st = {k: 0 for k in ("K", "I", "H", "S", "Y", "y", "V", "Z", "o", "M", "z", "C", "f", "f_skip", "o_on_joint",
                         "obs", "located", "no_head_no_sh", "size_fallback",
                         "heads_K", "heads_other", "zconf_K", "zconf_other", "zany_K", "zany_other", "looks",
                         "cand", "cand_conf", "cand_out", "cand_body", "unconf_out", "unconf_body", "unconf_body_hi",
                         "cand_headbig", "cand_outbig", "unconf_headbig", "unconf_outbig", "unconf_covered", "unconf_open", "unconf_open_hi",
                         "z_big_skip", "v_headbig", "unconf_headbig_open",
                         "Zdet", "zdet_skip",
                         "gap_le5", "gap_6_30", "gap_31_100", "gap_gt100", "tracks", "v_head", "v_out", "v_body")}
    hscale = float(load_headscale(which).get(vid, 1.0))      # 눈 확인에서 머리 가림을 키우라고 한 영상(기본 1)
    ells = [[] for _ in range(n)]            # 프레임마다 [(타원, 출처 코드, 번짐 여부, 줄기 번호)]
    persons = [L.persons_at(P, PA, j) for j in range(n)]

    # 1) 머리 관측과 줄기
    heads = [[] for _ in range(n)]
    for j in range(n):
        for (kp, sc, box) in persons[j]:
            st["obs"] += 1
            g = L.head_geom(kp, sc)
            if g["ok"]:
                st["located"] += 1
                bh = float(box[3] - box[1]) if np.all(np.isfinite(box)) else float("nan")
                area = float((box[2] - box[0]) * (box[3] - box[1])) if np.all(np.isfinite(box)) else 0.0
                heads[j].append({"g": g, "c": g["c0"], "s": g["s"], "bh": bh, "area": area})
            else:
                e = shoulder_ellipse(kp, sc)
                if e is None:
                    st["no_head_no_sh"] += 1
                else:
                    e = scaled(e, hscale)
                    ells[j].append((e, SRC["S"], 0, -1))
                    st["S"] += 1
    tracks = []
    for j in range(n):
        used = set()
        for h in sorted(heads[j], key=lambda q: -q["area"]):
            best, bd = None, None
            for ti, t in enumerate(tracks):
                if ti in used or j - t["last_j"] > PRM["TRACK_GAP"]:
                    continue
                sref = max(h["s"] if np.isfinite(h["s"]) else 0.0, t["last_s"], 20.0)
                d = float(np.linalg.norm(h["c"] - t["last_c"]))
                if d <= PRM["TRACK_DIST"] * sref and (bd is None or d < bd):
                    best, bd = ti, d
            if best is None:
                tracks.append({"items": {}, "last_j": j, "last_c": h["c"], "last_s": 0.0})
                best = len(tracks) - 1
            t = tracks[best]
            t["items"][j] = h
            t["last_j"], t["last_c"] = j, h["c"]
            if np.isfinite(h["s"]):
                t["last_s"] = float(h["s"])
            used.add(best)
    st["tracks"] = len(tracks)

    # 2) 줄기마다 크기 안정화 → 타원 → 끊긴 구간 잇기 → 처음·끝 이어 두기
    for ti, t in enumerate(tracks):
        fr = sorted(t["items"])
        s_series = np.full(n, np.nan)
        for j in fr:
            s_series[j] = t["items"][j]["s"]
        fin = s_series[np.isfinite(s_series)]
        s_med = float(np.median(fin)) if len(fin) else float("nan")
        s_loc = L.rolling_median(s_series, PRM["S_WIN"]) if len(fin) else s_series
        E = {}
        for j in fr:
            h = t["items"][j]
            sl = s_loc[j] if np.isfinite(s_loc[j]) else s_med
            sf = h["s"] if np.isfinite(h["s"]) else sl
            if not np.isfinite(sf):
                ears = h["g"]["ears"]
                if len(ears) == 2:
                    sf = 1.6 * float(np.linalg.norm(ears[0] - ears[1]))
                if not np.isfinite(sf) or sf < 8:
                    sf = FALLBACK_BOX * h["bh"] if np.isfinite(h["bh"]) else 0.1 * H
                st["size_fallback"] += 1
            if np.isfinite(sl):
                sf = min(max(sf, PRM["S_FLOOR"] * sl), PRM["S_CEIL"] * sl)
            E[j] = scaled(L.kp_ellipse(h["g"], sf), hscale)
            ells[j].append((E[j], SRC["K"], 0, ti))
            st["K"] += 1
        for a, b in zip(fr[:-1], fr[1:]):
            gap = b - a - 1
            if gap <= 0:
                continue
            st["gap_le5" if gap <= 5 else "gap_6_30" if gap <= 30 else "gap_31_100" if gap <= 100 else "gap_gt100"] += 1
            for q in range(a + 1, b):
                ells[q].append((lerp_ell(E[a], E[b], (q - a) / (b - a)), SRC["I"], 0, ti))
                st["I"] += 1
        for k in range(1, PRM["HOLD"] + 1):
            if fr[0] - k >= 0:
                ells[fr[0] - k].append((E[fr[0]], SRC["H"], 0, ti))
                st["H"] += 1
            if fr[-1] + k < n:
                ells[fr[-1] + k].append((E[fr[-1]], SRC["H"], 0, ti))
                st["H"] += 1
    head_list = [(j, e, s) for j in range(n) for (e, s, d, t) in ells[j]]      # 이 시점의 ells 는 머리 자리(K·I·H·S)뿐
    near_heads = [[scaled(e, 1.5) for (e, s, d, t) in ells[j]] for j in range(n)]
    head_ells = [[e for (e, s, d, t) in ells[j]] for j in range(n)]

    # 3) 전체 화면 검출 상자 — 자리(머리 · 사람 상자 밖 · 몸 위)로 갈라 규칙을 적용
    def in_person(j, bc):
        for (kp, sc, box) in persons[j]:
            if not np.all(np.isfinite(box)):
                continue
            bw, bh = box[2] - box[0], box[3] - box[1]
            if box[0] - 0.1 * bw <= bc[0] <= box[2] + 0.1 * bw and box[1] - 0.1 * bh <= bc[1] <= box[3] + 0.1 * bh:
                return True
        return False

    def place(j, bc):
        if near_heads[j] and L.in_any(near_heads[j], [bc])[0]:
            return "머리"
        return "몸" if in_person(j, bc) else "밖"

    def on_joint(j, e):
        pts = [kp[i] for (kp, sc, box) in persons[j] for i in LIMB if sc[i] >= 0.5]
        return bool(pts) and bool(L.in_ellipse(e, pts).any())

    FA = float(W * H)

    def is_big(e):
        return float(np.pi * e[2] * e[3]) > PRM["BIG_FRAC"] * FA

    def head_of(j, bc):
        """bc 를 1.5배 타원 안에 품는 머리 가운데 가장 가까운 것의 타원(없으면 None)."""
        best, bd = None, None
        for e, ne in zip(head_ells[j], near_heads[j]):
            if L.in_ellipse(ne, [bc])[0]:
                d = (e[0] - bc[0]) ** 2 + (e[1] - bc[1]) ** 2
                if bd is None or d < bd:
                    best, bd = e, d
        return best

    det_add = [[] for _ in range(n)]
    cands = []                               # 후보 (프레임, x, y, w, h, 점수, 자리 코드) — 키운 조각으로 가른다
    outs = []                                # 사람 상자 밖의 (작은) 검출 (프레임, cx, cy, 크기, 타원)
    for f, r in zip(Y["frame"], Y["det"]):
        j = int(f)
        x, y, w, h = (float(v) for v in r[:4])
        sy = float(r[14])
        bc = np.array([x + w / 2, y + h / 2])
        e = L.box_ellipse(x, y, w, h)
        he = head_of(j, bc)
        if he is not None:
            if L.head_fit(L.box_raw(x, y, w, h), he):
                code = "Y" if sy >= PRM["Y_HI"] else "y"
                det_add[j].append((e, SRC[code], 0, -1))
                st[code] += 1
            else:                            # 머리 근처인데 머리보다 크고 치우쳤다(머리+어깨·윗몸 전체를 얼굴로 본 것 등) → 가리지 않는다
                cands.append((j, x, y, w, h, sy, CLS["머리큰"]))
        elif in_person(j, bc):
            cands.append((j, x, y, w, h, sy, CLS["몸"]))
        elif is_big(e):                      # 사람 상자 밖의 큰 것 — 큰 얼굴은 검출기가 잘 잡는다 → 키운 조각에서 다시 잡힐 때만 가린다
            cands.append((j, x, y, w, h, sy, CLS["밖큰"]))
        elif sy < PRM["Y_HI"] and on_joint(j, e):
            # 중심은 사람 상자 밖인데 타원이 팔다리 점을 덮는다(상자 가장자리의 손·발) → 그대로 가리면 평가 부위가 가려진다.
            st["o_on_joint"] += 1
            cands.append((j, x, y, w, h, sy, CLS["몸"]))
        else:
            code = "Y" if sy >= PRM["Y_HI"] else "o"
            det_add[j].append((e, SRC[code], 0, -1))
            st[code] += 1
            outs.append((j, e[0], e[1], float(max(w, h)), e))
    for f, r in zip(V["frame"], V["det"]):
        j = int(f)
        x, y, w, h = (float(v) for v in r[:4])
        cls = place(j, np.array([x + w / 2, y + h / 2]))
        st["v_head" if cls == "머리" else "v_out" if cls == "밖" else "v_body"] += 1
        hv = head_of(j, np.array([x + w / 2, y + h / 2]))
        if hv is not None and not L.head_fit(L.box_raw(x, y, w, h), hv):
            st["v_headbig"] += 1             # Vision 도 머리 근처의 크고 치우친 상자는 그대로 가리지 않는다
            cands.append((j, x, y, w, h, 1.0, CLS["머리큰"]))
            continue
        e = L.box_ellipse(x, y, w, h)
        det_add[j].append((e, SRC["V"], 0, -1))
        st["V"] += 1
        if cls == "밖" and not is_big(e):
            outs.append((j, e[0], e[1], float(max(w, h)), e))
    for (j, e) in load_closure(which, vid):          # 검증이 돌려준 자리(가린 사본을 다시 검출해 나온 것)
        if 0 <= j < n:
            det_add[j].append((e, SRC["C"], 0, -1))
            st["C"] += 1
            if place(j, np.array([e[0], e[1]])) == "밖" and not is_big(e):
                outs.append((j, e[0], e[1], 2.0 * max(e[2], e[3]) / PRM["BOX_SCALE"], e))

    # 3-1) 사람 상자 밖의 같은 자리 묶음 — 처음~끝 사이를 채운다
    for members in cluster_idx([(o[0], o[1], o[2], o[3]) for o in outs]):
        if len(members) < PRM["FILL_MIN"]:
            continue
        ms = sorted(members, key=lambda i: outs[i][0])
        have = {outs[i][0] for i in ms}
        ru = max(outs[i][4][2] for i in ms)
        rv = max(outs[i][4][3] for i in ms)
        fr_arr = np.array([outs[i][0] for i in ms])
        for q in range(int(fr_arr[0]) + 1, int(fr_arr[-1])):
            if q in have:
                continue
            o = outs[ms[int(np.argmin(np.abs(fr_arr - q)))]]
            fe = (o[1], o[2], ru, rv, 0.0, 1.0)
            if in_person(q, (o[1], o[2])) or on_joint(q, fe):
                st["f_skip"] += 1
                continue
            det_add[q].append((fe, SRC["f"], 0, -1))
            st["f"] += 1

    # 4) 원본을 한 번 훑는다 — 머리 자리는 «바로 세워 키운» 조각으로, 몸 위 후보는 그대로 + (가까운 머리가 기울었으면) 그 축으로
    regions = {}
    for hi, (j, e, s) in enumerate(head_list):
        regions.setdefault(j, []).extend(m2_scan.looks(("h", hi), e, HALF_K * e[2]))
    cand_looks = []
    for ci, (j, x, y, w, h, sy, cl) in enumerate(cands):
        cx, cy = x + w / 2, y + h / 2
        half = PRM["ZOOM_BOX"] * max(w, h)
        lk = [(("c", ci), 0)]
        regions.setdefault(j, []).append(((("c", ci), 0), cx, cy, half, 0.0, 1.0))
        if cl == CLS["밖큰"]:                 # 둘레에 자세 점이 없어 축을 모른다 → 네 방향으로
            for q, (ux, uy) in enumerate(m2_scan.QUARTER[1:], 1):
                regions[j].append(((("c", ci), q), cx, cy, half, ux, uy))
                lk.append((("c", ci), q))
        elif head_ells[j]:
            e = min(head_ells[j], key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2)
            if L.tilt_deg(e[4], e[5]) >= PRM["LOOK_TILT"]:
                regions[j].append(((("c", ci), 1), cx, cy, half, e[4], e[5]))
                lk.append((("c", ci), 1))
        cand_looks.append(lk)
    st["looks"] = sum(len(v) for v in regions.values())
    zres = m2_scan.scan_video(video_of(which, vid), regions)["zoom"] if regions else {}

    hz = []
    for hi, (j, e, s) in enumerate(head_list):
        rs = [zres.get((("h", hi), k)) for k in (0, 1)]
        yb, vb = m2_scan.best(rs)
        isK = s == SRC["K"]
        st["heads_K" if isK else "heads_other"] += 1
        if m2_scan.confirmed(rs):
            st["zconf_K" if isK else "zconf_other"] += 1
        near = scaled(e, 1.5)
        anyz = False
        for r in rs:
            if r is None:
                continue
            for (sc_, raw, lm) in r["y"]:
                if sc_ >= PRM["Y_HI"] or (sc_ >= PRM["Y_LO"] and L.in_ellipse(near, [raw[:2]])[0]):
                    if not L.head_fit(raw, e):
                        st["z_big_skip"] += 1                 # 머리보다 크고 치우친 검출(머리+어깨 덩어리) — 강한 것도 가리지 않는다
                        continue
                    det_add[j].append((L.pad_ell(raw), SRC["z"], 0, -1))
                    st["z"] += 1
                    anyz = True
            for (cf, raw) in r["v"]:
                if not L.head_fit(raw, e):
                    st["z_big_skip"] += 1
                    continue
                det_add[j].append((L.pad_ell(raw), SRC["z"], 0, -1))
                st["z"] += 1
                anyz = True
        if anyz:
            st["zany_K" if isK else "zany_other"] += 1
        hz.append((j, s, e[0], e[1], e[2], e[3], e[4], e[5], yb, vb))

    def same_as(raw, x, y, w, h):
        """키운 조각의 검출(날 타원)이 후보 상자와 같은 것인가 — 중심이 상자 안이고 긴 변 비율이 MATCH_LO~MATCH_HI."""
        if not (x <= raw[0] <= x + w and y <= raw[1] <= y + h):
            return False
        return PRM["MATCH_LO"] <= 2.0 * max(raw[2], raw[3]) / max(w, h, 1e-6) <= PRM["MATCH_HI"]

    def safe_size(j, raw):
        """후보와 짝이 안 맞는 «조각의 강한 검출»을 그대로 가려도 되는 크기·자리인가."""
        bc = np.array([raw[0], raw[1]])
        he = head_of(j, bc)
        if he is not None:
            return L.head_fit(raw, he)
        pe = L.pad_ell(raw)
        return (not is_big(pe)) and (not in_person(j, bc)) and (not on_joint(j, pe))

    cand_rows = []
    cand_state = []
    for ci, (j, x, y, w, h, sy, cl) in enumerate(cands):
        rs = [zres.get(k) for k in cand_looks[ci]]
        yb, vb = m2_scan.best(rs)
        strong = []
        for r in rs:
            if r is None:
                continue
            strong.extend(raw for (sc_, raw, lm) in r["y"] if sc_ >= PRM["ZOOM_Y"])
            strong.extend(raw for (cf, raw) in r["v"])
        hb = cl == CLS["머리큰"]
        ok = (not hb) and any(same_as(raw, x, y, w, h) for raw in strong)      # «머리큰»은 다시 잡혀도 그 상자를 가리지 않는다
        st["cand"] += 1
        key = {CLS["몸"]: "body", CLS["머리큰"]: "headbig", CLS["밖큰"]: "outbig"}[cl]
        st["cand_" + key] += 1
        if ok:
            st["cand_conf"] += 1
            det_add[j].append((L.box_ellipse(x, y, w, h), SRC["Z"], 0, -1))
            st["Z"] += 1
        else:
            st["unconf_" + key] += 1
            if cl == CLS["몸"] and sy >= PRM["Y_HI"]:
                st["unconf_body_hi"] += 1
        for raw in strong:                   # 조각에서 강하게 잡힌 얼굴 — 후보와 같은 것이거나 크기·자리가 안전할 때만 가린다
            if ((not hb) and same_as(raw, x, y, w, h)) or safe_size(j, raw):
                det_add[j].append((L.pad_ell(raw), SRC["Z"], 0, -1))
                st["Zdet"] += 1
            else:
                st["zdet_skip"] += 1
        cand_rows.append([j, x, y, w, h, sy, cl, yb, vb, int(ok)])
        cand_state.append(ok)

    # 4-1) 사람이 더한 자리(검증이 돌려준 자리는 3) 에서 넣었다)
    for (fa, fb, e) in load_manual(which).get(vid, ()):
        for j in range(max(0, fa), min(n - 1, fb) + 1):
            det_add[j].append((e, SRC["M"], 0, -1))
            st["M"] += 1
    for j in range(n):
        ells[j].extend(det_add[j])

    # 5) 앞뒤 프레임으로 번지기
    D = PRM["DILATE"]
    extra = [[] for _ in range(n)]
    for j in range(n):
        for (e, s, d, t) in ells[j]:
            if s in (SRC["I"], SRC["H"], SRC["f"]):
                continue
            for k in range(1, D + 1):
                if j - k >= 0:
                    extra[j - k].append((e, s, 1, t))
                if j + k < n:
                    extra[j + k].append((e, s, 1, t))
    for j in range(n):
        ells[j].extend(extra[j])

    # 5-1) 확인 안 된 후보 가운데 이미 다른 가림에 덮인 것은 눈 확인 목록에서 뺀다(마지막 칸: 0 열려 있음 · 1 확인돼 가림 · 2 이미 덮임 · 3 머리 근처의 큰 검출)
    for ci, row in enumerate(cand_rows):
        if cand_state[ci]:
            continue
        j = int(row[0])
        if L.cover([e for (e, s_, d, t) in ells[j]], L.box_raw(row[1], row[2], row[3], row[4])) >= PRM["COV_OK"]:
            row[9] = 2
            st["unconf_covered"] += 1
        elif int(row[6]) == CLS["머리큰"]:
            row[9] = 3                       # 머리 근처의 크고 치우친 검출 — 가리지 않고, 눈 확인 화면의 머리 칸(그 프레임)으로 보인다
            st["unconf_headbig_open"] += 1
        else:
            st["unconf_open"] += 1
            if row[5] >= PRM["Y_HI"]:
                st["unconf_open_hi"] += 1

    # 6) 집계와 저장
    fr_idx, arr, src, dil, trk = [], [], [], [], []
    masked_frames = 0
    person_no_mask = 0
    area = np.zeros(n)
    for j in range(n):
        if ells[j]:
            masked_frames += 1
        elif persons[j]:
            person_no_mask += 1
        for (e, s, d, t) in ells[j]:
            fr_idx.append(j)
            arr.append(e)
            src.append(s)
            dil.append(d)
            trk.append(t)
            if not d:
                area[j] += np.pi * e[2] * e[3]
    top = Y["top"]
    best_frame = int(np.argmax(top)) if len(top) and float(np.max(top)) > 0 else -1
    out = os.path.join(HERE, "plan", which)
    os.makedirs(out, exist_ok=True)
    np.savez_compressed(os.path.join(out, vid + ".npz"), n_frames=n, w=W, h=H,
                        frame=np.asarray(fr_idx, dtype=np.int32), ell=np.asarray(arr, dtype=np.float32).reshape(-1, 6),
                        src=np.asarray(src, dtype=np.uint8), dil=np.asarray(dil, dtype=np.uint8), track=np.asarray(trk, dtype=np.int16),
                        cand=np.asarray(cand_rows, dtype=np.float32).reshape(-1, 10),
                        hz=np.asarray(hz, dtype=np.float32).reshape(-1, 10), best_frame=best_frame,
                        params=np.asarray([f"{k}={PRM[k]}" for k in sorted(PRM)]))
    st.update(frames=n, masked_frames=masked_frames, person_no_mask=person_no_mask, headscale=hscale,
              person_frames=sum(1 for j in range(n) if persons[j]),
              area_med=float(np.median(area / (W * H))), area_max=float(np.max(area / (W * H))) if n else 0.0)
    return st, ""


def main():
    a = sys.argv[1:]
    only = None
    if "--ids" in a:
        i = a.index("--ids")
        with open(a[i + 1], encoding="utf-8") as f:
            only = [ln.strip() for ln in f if ln.strip()]
        a = a[:i] + a[i + 2:]
    if not a or a[0] not in ("wlu", "controls"):
        print("사용: m2_plan.py wlu|controls [k/m] [--ids <id 목록 파일>]")
        return 1
    which = a[0]
    k, m = (int(x) for x in (a[1] if len(a) > 1 else "0/1").split("/"))
    base = ids_of(which)
    if only is not None:
        keep = set(only)
        base = [v for v in base if v in keep]
    ids = [v for i, v in enumerate(base) if i % m == k]
    print(f"{which} [{k}/{m}]: 영상 {len(ids)}", flush=True)
    t0 = time.time()
    done, bad = 0, {}
    os.makedirs(os.path.join(HERE, "plan", which), exist_ok=True)
    for i, vid in enumerate(ids, 1):
        st, why = build(which, vid)
        if st is None:
            bad[why] = bad.get(why, 0) + 1
        else:
            st["id"] = vid
            with open(os.path.join(HERE, "plan", which, vid + ".json"), "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False)
            done += 1
        if i % 20 == 0 or i == len(ids):
            print(f"  [{k}/{m}] 진행 {i}/{len(ids)} · {time.time() - t0:.0f}초", flush=True)
    print(f"[{k}/{m}] 끝: 영상 {done} · 못 만든 영상 {sum(bad.values())} {bad if bad else ''} · {time.time() - t0:.0f}초")
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
