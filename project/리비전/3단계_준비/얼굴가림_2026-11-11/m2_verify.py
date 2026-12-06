#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 검증: 가린 사본에 얼굴이 남았는지 산출물(가린 mp4)에서 잰다 (2026-11-11 밤 셋째 판, 설계서 M2 검증). 건수만 낸다.

V0 화소: 계획의 가림 자리(가장자리 2화소 안쪽)가 가린 영상에서 정말 검정인가 — 프레임이 밀리거나 가림이 빠진 렌더를 잡는다.
V1 전체 화면: 가린 사본의 모든 프레임을 두 검출기(YuNet ≥0.3 · Apple Vision)로 다시 본다.
V2 머리 자리: 계획의 모든 머리 자리(모든 사람 · 모든 프레임 · 이은 자리 포함)를 «바로 세워 키운» 조각으로 가린 사본에서 다시 본다.
검출 하나하나의 판정:
   세기   — 강함 = YuNet ≥0.6 또는 Vision · 약함 = YuNet 0.3~0.6
   샘 꼴  — YuNet: 얼굴 점 5개(눈·코·입꼬리) 가운데 하나라도 가림 밖, 강한 검출은 상자(내접 타원)가 가림에 COV_OK 못 미치게 덮인 것도
            (가림이 얼굴 가운데만 덮고 둘레가 드러난 경우 — 양성 대조에서 타원을 0.5배로 줄이면 강한 검출 61% 가운데 얼굴 점 기준은 14%만 잡았다)
            · Vision: 상자(내접 타원)가 가림에 COV_OK 못 미치게 덮임
   자리   — 머리 근처(중심이 머리 타원 1.5배 안) · 다른 가림 위 · 사람 상자 밖 · 몸 위
   크기   — 머리 근처: 그 머리에 맞는 크기·자리(m2_lib.head_fit — 계획과 같은 관문. 머리+어깨 덩어리를 얼굴로 본 큰 검출을 돌려주면 어깨가 덮인다)
            · 그 밖: 가릴 타원이 화면의 BIG_FRAC 안
«더 가릴 자리»(closure 로 돌려준다 — 계획의 규칙과 같은 것만):
   (가) 강함 + 샘 꼴 + (머리 근처 또는 다른 가림 위) + 크기 맞음
   (나) 사람 상자 밖의 YuNet 검출(강·약 모두) 가운데 작은 것 — 계획의 o·Y 와 같은 규칙
   (다) Vision 의 샘 꼴(어디든) 가운데 크기 맞는 것 — 계획의 V 와 같은 규칙
«큰 잔여»(가리지 않고 눈 확인 목록으로): 위 (가)~(다)인데 크기가 안 맞는 것.
세지만 돌려주지 않는 것: 약함 + 머리 근처·다른 가림 위(가린 뒤 검출기는 검정 타원과 그 둘레를 약한 얼굴로 본다 — 대조 15편 첫 바퀴:
   원본의 머리 근처 약한 검출 946 → 가린 뒤 2,149 · 강한 검출 6,835 → 13, logs/_r1_controls/ · 민감도는 m2_leak_calib.py 가 따로 잰다) · 몸 위의 YuNet 검출(계획의 후보).
V4 평가에 주는 영향(참고): 귀 점이 가림 밖에 남는 비율 · 어깨·팔꿈치·손목·무릎·발목 점이 가림에 덮이는 비율.
프레임·조각은 메모리에서만 다루고 파일·화면으로 내보내지 않는다.

실행: ~/pose_models/rtm/bin/python -I m2_verify.py wlu|controls [k/m] [--ids <id 목록 파일>]
산출: verify/<set>/<id>.npz(더 가릴 자리 frame·ell · 큰 잔여 big_frame·big_ell) · verify/<set>/<id>.json(집계)
종료: 0 = 끝(더 가릴 자리가 있어도 0 — 판정은 m2_verify_report.py 가 한다) · 2 = 재료가 없거나 프레임 수가 안 맞는 영상이 있다
"""
import collections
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
from m2_common import ids_of, load_pose                                # noqa: E402
from m2_plan import HALF_K, HEAD_SRC, SRC, scaled                     # noqa: E402
from m2_render import OUT_ROOT, draw, sha256                          # noqa: E402

PRM = L.PARAMS
JOINTS = {"sh": (5, 6), "el": (7, 8), "wr": (9, 10), "kn": (13, 14), "an": (15, 16)}
BLACK_MAX = 48               # 가린 자리의 화소(가장 밝은 채널)가 이 값을 넘으면 «검정이 아니다»
BLACK_BAD = 0.01             # 한 프레임의 가린 자리 가운데 검정이 아닌 화소가 이 비율을 넘으면 그 프레임을 «이상»으로 센다
KERNEL = np.ones((5, 5), dtype=np.uint8)


def verify_one(which, vid):
    pp = os.path.join(HERE, "plan", which, vid + ".npz")
    masked = os.path.join(OUT_ROOT, which, vid + ".mp4")
    if not (os.path.exists(pp) and os.path.exists(masked)):
        return None, "재료 없음"
    rj = os.path.join(HERE, "render", which, vid + ".json")
    if os.path.exists(rj):
        with open(rj, encoding="utf-8") as f:
            rr = json.load(f)
        if rr.get("plan_sha256") and rr["plan_sha256"] != sha256(pp):
            return None, "가린 사본이 지금 계획으로 만든 것이 아니다(다시 렌더할 것)"
    z = np.load(pp)
    n = int(z["n_frames"])
    W, H = int(z["w"]), int(z["h"])
    FA = float(W * H)
    masks = [[] for _ in range(n)]
    head_list = []
    for f, e, s, d in zip(z["frame"], z["ell"], z["src"], z["dil"]):
        e = tuple(float(v) for v in e)
        masks[int(f)].append(e)
        if int(s) in HEAD_SRC and not int(d):
            head_list.append((int(f), e, int(s)))
    heads_at = [[] for _ in range(n)]
    regions = {}
    for hi, (j, e, s) in enumerate(head_list):
        heads_at[j].append(e)
        regions.setdefault(j, []).extend(m2_scan.looks(("h", hi), e, HALF_K * e[2]))

    # V0 — 가린 자리의 화소
    bk = {"buf": None, "frames": 0, "bad": 0, "px": 0, "bright": 0, "worst": 0.0}

    def on_frame(j, fr):
        if j >= n or not masks[j]:
            return
        if bk["buf"] is None or bk["buf"].shape != fr.shape[:2]:
            bk["buf"] = np.zeros(fr.shape[:2], dtype=np.uint8)
        m = bk["buf"]
        m[:] = 0
        for e in masks[j]:
            draw(m, e)
        inner = cv2.erode(m, KERNEL)
        sel = inner > 0
        npx = int(sel.sum())
        if npx == 0:
            return
        br = int((fr[sel].max(axis=1) > BLACK_MAX).sum())
        bk["frames"] += 1
        bk["px"] += npx
        bk["bright"] += br
        r = br / npx
        bk["worst"] = max(bk["worst"], r)
        if r > BLACK_BAD:
            bk["bad"] += 1

    R = m2_scan.scan_video(masked, regions, full=True, on_frame=on_frame)
    if R["n"] != n:
        return None, "프레임 수 불일치(가린 사본)"
    P = load_pose(which, vid)
    PA = L.load_people(which, vid)
    persons = [L.persons_at(P, PA, j) for j in range(n)]

    def in_person(j, bc):
        for (kp, sc, box) in persons[j]:
            if not np.all(np.isfinite(box)):
                continue
            bw, bh = box[2] - box[0], box[3] - box[1]
            if box[0] - 0.1 * bw <= bc[0] <= box[2] + 0.1 * bw and box[1] - 0.1 * bh <= bc[1] <= box[3] + 0.1 * bh:
                return True
        return False

    def head_of(j, bc):
        best, bd = None, None
        for e in heads_at[j]:
            if L.in_ellipse(scaled(e, 1.5), [bc])[0]:
                d = (e[0] - bc[0]) ** 2 + (e[1] - bc[1]) ** 2
                if bd is None or d < bd:
                    best, bd = e, d
        return best

    def place(j, bc):
        he = head_of(j, bc)
        if he is not None:
            return "head", he
        if masks[j] and L.in_any(masks[j], [bc])[0]:
            return "mask", None
        return ("body" if in_person(j, bc) else "out"), None

    def is_big(e):
        return float(np.pi * e[2] * e[3]) > PRM["BIG_FRAC"] * FA

    def fits(raw, pl, he):
        if pl == "head":
            return L.head_fit(raw, he)
        return not is_big(L.pad_ell(raw))

    C = collections.Counter()
    add, bigs = [], []                        # (프레임, 가릴 타원)
    leak_heads, leak_frames, resid_frames = set(), set(), set()

    def give(j, raw, ok, why):
        (add if ok else bigs).append((j, L.pad_ell(raw)))
        C[("add_" if ok else "big_") + why] += 1

    # V2 — 머리 자리의 «바로 세워 키운» 조각
    for hi, (j, e, s) in enumerate(head_list):
        for k in (0, 1):
            r = R["zoom"].get((("h", hi), k))
            if r is None:
                continue
            for (sc, raw, lm) in r["y"]:
                tag = "hi" if sc >= PRM["Y_HI"] else "lo"
                if L.lm_out(masks[j], lm) >= 1 or (tag == "hi" and L.cover(masks[j], raw) < PRM["COV_OK"]):
                    C[f"zy_{tag}_leak"] += 1
                    if tag == "hi":
                        give(j, raw, L.head_fit(raw, e), "strong")
                        leak_heads.add(hi)
                        leak_frames.add(j)
                else:
                    C[f"zy_{tag}_on"] += 1
            for (cf, raw) in r["v"]:
                if L.cover(masks[j], raw) < PRM["COV_OK"]:
                    C["zv_leak"] += 1
                    give(j, raw, L.head_fit(raw, e), "strong")
                    leak_heads.add(hi)
                    leak_frames.add(j)
                else:
                    C["zv_on"] += 1

    # V1 — 전체 화면
    for row in R["full_y"]:
        j = int(row[0])
        x, y, w, h, sc = row[1:6]
        lm = np.asarray(row[6:16], dtype=np.float64).reshape(5, 2)
        raw = L.box_raw(x, y, w, h)
        tag = "hi" if sc >= PRM["Y_HI"] else "lo"
        pl, he = place(j, np.array(raw[:2]))
        resid_frames.add(j)
        if pl in ("head", "mask"):
            if L.lm_out(masks[j], lm) >= 1 or (tag == "hi" and L.cover(masks[j], raw) < PRM["COV_OK"]):
                C[f"fy_{tag}_{pl}_leak"] += 1
                if tag == "hi":
                    give(j, raw, fits(raw, pl, he), "strong")
                    if pl == "head":
                        leak_frames.add(j)
            else:
                C[f"fy_{tag}_{pl}_on"] += 1
        elif pl == "out":
            C[f"fy_{tag}_out"] += 1
            give(j, raw, fits(raw, pl, he), "out")
        else:
            C[f"fy_{tag}_body"] += 1
    for (j, x, y, w, h, cf) in R["full_v"]:
        raw = L.box_raw(x, y, w, h)
        pl, he = place(j, np.array(raw[:2]))
        resid_frames.add(j)
        if L.cover(masks[j], raw) >= PRM["COV_OK"]:
            C[f"fv_{pl}_on"] += 1
        else:
            C[f"fv_{pl}_leak"] += 1
            give(j, raw, fits(raw, pl, he), "strong")
            if pl == "head":
                leak_frames.add(j)

    keys = [f"zy_{t}_{c}" for t in ("hi", "lo") for c in ("leak", "on")] + ["zv_leak", "zv_on"] \
        + [f"fy_{t}_{p}" for t in ("hi", "lo") for p in ("head_leak", "head_on", "mask_leak", "mask_on", "out", "body")] \
        + [f"fv_{p}_{c}" for p in ("head", "mask", "out", "body") for c in ("leak", "on")] \
        + ["add_strong", "add_out", "big_strong", "big_out"]
    st = {"id": vid, "frames": n, "heads": len(head_list), "heads_K": sum(1 for (_, _, s) in head_list if s == SRC["K"])}
    st.update({k: int(C[k]) for k in keys})
    st["add"] = len(add)
    st["big"] = len(bigs)
    st["weak_head"] = int(C["zy_lo_leak"] + C["zy_lo_on"] + C["fy_lo_head_leak"] + C["fy_lo_head_on"] + C["fy_lo_mask_leak"] + C["fy_lo_mask_on"])
    st["weak_head_leak"] = int(C["zy_lo_leak"] + C["fy_lo_head_leak"] + C["fy_lo_mask_leak"])
    st["strong_head_leak"] = int(C["zy_hi_leak"] + C["zv_leak"] + C["fy_hi_head_leak"] + C["fv_head_leak"])
    st["leak_heads"] = len(leak_heads)
    st["leak_frames"] = len(leak_frames)
    st["resid_frames"] = len(resid_frames)
    st.update(black_frames=bk["frames"], black_bad=bk["bad"], black_px=bk["px"], black_bright=bk["bright"], black_worst=round(bk["worst"], 5))

    # V4 — 귀·팔다리 점
    ear_n = ear_out = 0
    jn = {k: 0 for k in JOINTS}
    jin = {k: 0 for k in JOINTS}
    for j in range(n):
        for (kp, sc, box) in persons[j]:
            ears = [kp[i] for i in (3, 4) if sc[i] >= 0.5]
            if ears:
                ear_n += len(ears)
                ear_out += int((~L.in_any(masks[j], ears)).sum()) if masks[j] else len(ears)
            for name, idx in JOINTS.items():
                pts = [kp[i] for i in idx if sc[i] >= 0.5]
                if pts:
                    jn[name] += len(pts)
                    jin[name] += int(L.in_any(masks[j], pts).sum()) if masks[j] else 0
    st.update(ear_n=ear_n, ear_out=ear_out, **{f"{k}_n": jn[k] for k in JOINTS}, **{f"{k}_in": jin[k] for k in JOINTS})
    cand = z["cand"]
    st["open_cand"] = int((cand[:, 9] == 0).sum()) if len(cand) else 0
    st["masked_sha256"] = sha256(masked)
    out = os.path.join(HERE, "verify", which)
    os.makedirs(out, exist_ok=True)
    np.savez_compressed(os.path.join(out, vid + ".npz"),
                        frame=np.asarray([a[0] for a in add], dtype=np.int32),
                        ell=np.asarray([a[1] for a in add], dtype=np.float32).reshape(-1, 6),
                        big_frame=np.asarray([a[0] for a in bigs], dtype=np.int32),
                        big_ell=np.asarray([a[1] for a in bigs], dtype=np.float32).reshape(-1, 6))
    with open(os.path.join(out, vid + ".json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    return st, ""


def main():
    a = sys.argv[1:]
    only = None
    if "--ids" in a:
        i = a.index("--ids")
        with open(a[i + 1], encoding="utf-8") as f:
            only = {ln.strip() for ln in f if ln.strip()}
        a = a[:i] + a[i + 2:]
    if not a or a[0] not in ("wlu", "controls"):
        print("사용: m2_verify.py wlu|controls [k/m] [--ids <id 목록 파일>]")
        return 1
    which = a[0]
    k, m = (int(x) for x in (a[1] if len(a) > 1 else "0/1").split("/"))
    base = [v for v in ids_of(which) if only is None or v in only]
    ids = [v for i, v in enumerate(base) if i % m == k]
    print(f"{which} [{k}/{m}]: 영상 {len(ids)}", flush=True)
    t0 = time.time()
    done, bad = 0, {}
    for i, vid in enumerate(ids, 1):
        st, why = verify_one(which, vid)
        if st is None:
            bad[why] = bad.get(why, 0) + 1
        else:
            done += 1
        if i % 10 == 0 or i == len(ids):
            print(f"  [{k}/{m}] 진행 {i}/{len(ids)} · {time.time() - t0:.0f}초", flush=True)
    print(f"[{k}/{m}] 끝: 영상 {done} · 못 본 영상 {sum(bad.values())} {bad if bad else ''} · {time.time() - t0:.0f}초")
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
