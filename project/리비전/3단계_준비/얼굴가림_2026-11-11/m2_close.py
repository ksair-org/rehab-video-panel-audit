#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 — 닫기: 검증이 돌려준 «더 가릴 자리»(verify/<set>/<id>.npz)를 영상별로 쌓아 둔다(closure/<set>/<id>.npz) (2026-11-11 밤).

한 바퀴: m2_plan(--ids) → m2_render(--ids) → m2_verify(--ids) → m2_close → (더할 것이 있으면) 다시 m2_plan …
쌓인 자리는 m2_plan 이 출처 C 로 가린다. 같은 검증 결과를 두 번 쌓지 않는다(가린 사본 지문으로 가른다).
실행: ~/pose_models/rtm/bin/python -I m2_close.py wlu|controls
산출: closure/<set>/<id>.npz · closure/<set>_changed.txt(이번에 자리가 더해진 영상 — 다음 바퀴의 --ids)
종료: 0 = 더할 것이 없다(닫힘) · 3 = 더한 영상이 있다(한 바퀴 더) · 2 = 검증 결과가 없다
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                      # noqa: E402


def main():
    which = sys.argv[1]
    vdir = os.path.join(HERE, "verify", which)
    cdir = os.path.join(HERE, "closure", which)
    os.makedirs(cdir, exist_ok=True)
    js = sorted(glob.glob(os.path.join(vdir, "*.json")))
    if not js:
        print("검증 결과 없음")
        return 2
    changed, n_add, n_skip = [], 0, 0
    for jp in js:
        with open(jp, encoding="utf-8") as f:
            st = json.load(f)
        vid = st["id"]
        if int(st.get("add", 0)) <= 0:
            continue
        vz = np.load(os.path.join(vdir, vid + ".npz"))
        cp = os.path.join(cdir, vid + ".npz")
        if os.path.exists(cp):
            cz = np.load(cp)
            seen = [str(x) for x in cz["seen"]]
            if st["masked_sha256"] in seen:
                n_skip += 1                      # 이 가린 사본의 결과는 이미 쌓았다
                continue
            fr = np.concatenate([cz["frame"], vz["frame"]])
            el = np.concatenate([cz["ell"], vz["ell"]])
            seen.append(st["masked_sha256"])
        else:
            fr, el, seen = vz["frame"], vz["ell"], [st["masked_sha256"]]
        np.savez_compressed(cp, frame=fr.astype(np.int32), ell=el.astype(np.float32).reshape(-1, 6), seen=np.asarray(seen))
        changed.append(vid)
        n_add += int(len(vz["frame"]))
    with open(os.path.join(HERE, "closure", f"{which}_changed.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(changed) + ("\n" if changed else ""))
    tot = sum(int(len(np.load(p)["frame"])) for p in glob.glob(os.path.join(cdir, "*.npz")))
    print(f"{which}: 검증 결과 {len(js)}편 · 이번에 자리를 더한 영상 {len(changed)} · 더한 자리 {n_add} · 이미 쌓아서 건너뜀 {n_skip}"
          f" · 지금까지 쌓인 자리 {tot}(영상 {len(glob.glob(os.path.join(cdir, '*.npz')))})")
    return 3 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
