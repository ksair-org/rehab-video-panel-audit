#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M3 — 가린 사본에 소리 길과 태그가 남아 있지 않은가: ffprobe 로 전수 확인하고 건수만 낸다 (2026-11-11 밤).

왜: 설계서 M3 의 검증 «ffprobe 로 소리 길 0 · 태그 0». 렌더(m2_render.py)는 -an · -map_metadata -1 · -map_chapters -1 · bitexact 로 쓴다 —
    설정이 아니라 산출물에서 잰다. 원본 쪽 수(소리 길이 있던 영상 · 태그가 있던 영상)도 같이 세어 «지워진 것이 실제로 있었다»를 보인다(양성 대조).
재는 것(영상마다): 길(stream) 종류별 수 · format 태그 수 · stream 태그 수 · 챕터 수 · 영상 코덱.
   태그 이름만 센다 — 값은 찍지 않는다(촬영 기기·위치·날짜가 들어 있을 수 있다).
   ⚠️ mp4 는 태그를 지워도 ffprobe 가 major_brand · minor_version · compatible_brands(format) 와 language · handler_name · vendor_id(stream)을 보인다
      — 파일 꼴에 딸린 고정 값이고 촬영 정보가 아니다 → «꼴 태그»로 따로 세고, 그 밖의 태그만 «남은 태그»로 센다.
실행: ~/pose_models/rtm/bin/python -I m3_check.py wlu|controls
      ⚠️ 가린 사본에는 ffmpeg 가 스스로 적는 «encoder» 태그 하나가 남는다(bitexact 라 판 번호 없는 고정 값) — 원본 정보가 아니므로 «값이 한 가지인가»만 본다.
종료: 0 = 가린 사본 전부에 소리 길 0 · 원본에서 온 태그 0 · 챕터 0 · 2 = 하나라도 남음 또는 파일 없음·ffprobe 실패
"""
import collections
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from m2_common import ids_of, video_of                                 # noqa: E402
from m2_render import OUT_ROOT                                         # noqa: E402

FFPROBE = "/opt/homebrew/bin/ffprobe"
SHAPE_FMT = {"major_brand", "minor_version", "compatible_brands"}
SHAPE_STR = {"language", "handler_name", "vendor_id"}
OUR_TAG = "encoder"            # ffmpeg 가 스스로 적는 인코더 이름(bitexact 면 판 번호 없이 «Lavc libx264») — 원본에서 온 정보가 아니다. 값이 모든 사본에서 같은지 따로 본다


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-show_chapters", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except Exception:
        return None


def facts(o):
    st = o.get("streams", [])
    kinds = collections.Counter(s.get("codec_type", "?") for s in st)
    ftags = {k.lower() for k in (o.get("format", {}).get("tags") or {})}
    stags = set()
    enc = set()
    for s in st:
        t = s.get("tags") or {}
        stags |= {k.lower() for k in t}
        enc |= {str(v) for k, v in t.items() if k.lower() == OUR_TAG}
    enc |= {str(v) for k, v in (o.get("format", {}).get("tags") or {}).items() if k.lower() == OUR_TAG}
    vcodec = next((s.get("codec_name", "?") for s in st if s.get("codec_type") == "video"), "?")
    return {"audio": kinds.get("audio", 0), "video": kinds.get("video", 0), "other": sum(v for k, v in kinds.items() if k not in ("audio", "video")),
            "ftags": ftags - SHAPE_FMT, "stags": stags - SHAPE_STR, "shape": len(ftags & SHAPE_FMT) + len(stags & SHAPE_STR),
            "chapters": len(o.get("chapters", [])), "vcodec": vcodec, "enc": enc}


def main():
    which = sys.argv[1]
    out_dir = os.path.join(OUT_ROOT, which)
    S = collections.Counter()
    names = {"src": collections.Counter(), "dst": collections.Counter()}
    codecs = collections.Counter()
    enc_vals = collections.Counter()
    for vid in ids_of(which):
        S["영상"] += 1
        for side, path in (("src", video_of(which, vid)), ("dst", os.path.join(out_dir, vid + ".mp4"))):
            if not os.path.exists(path):
                S[f"{side} 파일 없음"] += 1
                continue
            o = probe(path)
            if o is None:
                S[f"{side} ffprobe 실패"] += 1
                continue
            f = facts(o)
            S[f"{side} 본 파일"] += 1
            S[f"{side} 소리 길이 있는 영상"] += int(f["audio"] > 0)
            S[f"{side} 영상·소리 밖의 길이 있는 영상"] += int(f["other"] > 0)
            S[f"{side} 영상 길이 1이 아닌 영상"] += int(f["video"] != 1)
            rest = (f["ftags"] | f["stags"]) - ({OUR_TAG} if side == "dst" else set())
            S[f"{side} 남은 태그가 있는 영상"] += int(bool(rest))
            if side == "dst":
                for v in f["enc"]:
                    enc_vals[v] += 1
            S[f"{side} 챕터가 있는 영상"] += int(f["chapters"] > 0)
            for k in rest:
                names[side][k] += 1
            if side == "dst":
                codecs[f["vcodec"]] += 1
    print(f"== {which}: 영상 {S['영상']} — 소리 길·태그(M3) · 값은 찍지 않고 이름과 건수만")
    for side, nm in (("src", "원본(양성 대조 — 지울 것이 실제로 있었나)"), ("dst", "가린 사본")):
        print(f"  [{nm}] 본 파일 {S[f'{side} 본 파일']} · 파일 없음 {S[f'{side} 파일 없음']} · ffprobe 실패 {S[f'{side} ffprobe 실패']}")
        print(f"     소리 길이 있는 영상 {S[f'{side} 소리 길이 있는 영상']} · 영상·소리 밖의 길(자막·데이터) {S[f'{side} 영상·소리 밖의 길이 있는 영상']}"
              f" · 챕터 {S[f'{side} 챕터가 있는 영상']} · 남은 태그(파일 꼴 태그 제외)가 있는 영상 {S[f'{side} 남은 태그가 있는 영상']}")
        if names[side]:
            print("     태그 이름(영상 수): " + " · ".join(f"{k} {v}" for k, v in names[side].most_common(12)))
    print("  가린 사본의 영상 코덱: " + " · ".join(f"{k} {v}" for k, v in codecs.items()))
    safe = [v for v in enc_vals if re.fullmatch(r"Lav[cf][0-9. ]*( lib[a-z0-9]+)?", v)]
    print(f"  가린 사본의 인코더 이름 태그(우리 도구가 적은 것 — 원본 정보 아님): 서로 다른 값 {len(enc_vals)}가지"
          + (" — " + " · ".join(f"«{v}» {enc_vals[v]}" for v in safe) if safe else "") + (f" · 꼴이 다른 값 {len(enc_vals) - len(safe)}가지" if len(safe) != len(enc_vals) else ""))
    ok = (len(enc_vals) <= 1 and len(safe) == len(enc_vals) and S["dst 본 파일"] == S["영상"] and S["dst 소리 길이 있는 영상"] == 0 and S["dst 남은 태그가 있는 영상"] == 0 and S["dst 챕터가 있는 영상"] == 0
          and S["dst 영상·소리 밖의 길이 있는 영상"] == 0 and S["dst 영상 길이 1이 아닌 영상"] == 0 and S["dst ffprobe 실패"] == 0)
    print("  판정: " + ("통과 — 가린 사본 전부에 소리 길 0 · 원본에서 온 태그 0 · 챕터 0(인코더 이름 태그는 한 가지 값)" if ok else "남은 것이 있다"))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
