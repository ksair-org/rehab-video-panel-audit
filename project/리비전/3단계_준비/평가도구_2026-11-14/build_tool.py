#!/usr/bin/env python3
"""평가 도구 빌드 — 틀(src/) + 기준표(rubric/) → dist/평가도구_<판>.html(로컬 판) · dist/평가도구_<판>_서버.html(서버 판) 과 sha256.

같은 입력이면 같은 바이트가 나온다(시각을 넣지 않는다). 기준표가 바뀌면 도구 지문도 바뀐다.
두 판은 같은 app.js 다 — 다른 것은 CSP 한 줄과 판 꼬리표뿐(로컬 판은 connect-src 'none' · 서버 판은 'self').
v0.1(dist/평가도구_v0.1.html)은 얼린 판이라 다시 만들지 않는다 — 틀이 바뀌어 같은 바이트가 나오지 않는다.
쓰는 법:  python3 build_tool.py                     # 두 판 모두
          python3 build_tool.py --out X.html [--variant local|server]
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
TOOL_VERSION = "v0.2"
CSP = {
    # 로컬 판(file://) — 밖으로 아무것도 못 나간다
    "local": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src blob: file:; img-src blob: data:; connect-src 'none'; font-src 'none'; frame-src 'none'; worker-src 'none'; form-action 'none'; base-uri 'none'",
    # 서버 판 — 자기 서버('self')로만. 서버는 같은 정책을 응답 머리에도 싣는다(+ frame-ancestors 'none')
    "server": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src 'self' blob:; img-src blob: data:; connect-src 'self'; font-src 'none'; frame-src 'none'; worker-src 'none'; form-action 'none'; base-uri 'none'",
}
EXTERNAL_RE = re.compile(r"""(?:src|href|action|poster|data)\s*=\s*["']?\s*(?:https?:|wss?:|//)|url\(\s*["']?\s*(?:https?:|//)|@import|\bimportScripts\b|\bfetch\s*\(\s*["'`]?\s*(?:https?:|wss?:|//)|XMLHttpRequest|WebSocket\s*\(|EventSource\s*\(|sendBeacon""", re.I)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def embed_json(text: str) -> str:
    # <script type="application/json"> 안에 넣을 때 «</» 만 막는다(JSON 값은 그대로)
    return text.replace("</", "<\\/")


def build(out: pathlib.Path, variant: str = "local") -> dict:
    tpl = (HERE / "src/template.html").read_text(encoding="utf-8")
    css = (HERE / "src/style.css").read_text(encoding="utf-8")
    app = (HERE / "src/app.js").read_text(encoding="utf-8")
    rubric_b = (HERE / "rubric/rubric_v2_초안.json").read_bytes()
    config_b = (HERE / "src/config.json").read_bytes()
    guide = json.loads((HERE / "guide/guide_text.json").read_text(encoding="utf-8"))
    pm = HERE / "guide/practice_meta.json"
    guide["practice"] = json.loads(pm.read_text(encoding="utf-8")) if pm.exists() else []
    cues = HERE / "guide/voice/cues.json"   # 따라 하기 자막 = 음성 글(메인이 교수님 목소리로 만든 것 · 추가 요구 3 E-3)
    if cues.exists():   # 메인이 만든 음성 목록 — 평평한 cues 또는 상황별 scenarios[].cues(11-14 16:47 판)
        cj = json.loads(cues.read_text(encoding="utf-8"))
        guide["cues"] = cj["cues"] if "cues" in cj else [c for s in cj.get("scenarios", []) for c in s.get("cues", [])]
        guide["scenarios"] = [{"n": s["n"], "title": s["title"], "keys": [c["key"] for c in s.get("cues", [])]} for s in cj.get("scenarios", [])]  # 차례 · 제목도 이 파일에서(F-1)
        guide["cues_sha256"] = sha(cues.read_bytes())
    else:
        guide["cues"] = guide.get("cues", [])
    guide_b = json.dumps(guide, ensure_ascii=False, sort_keys=True).encode("utf-8")
    rubric = json.loads(rubric_b)  # 깨진 JSON 이면 여기서 멈춘다
    json.loads(config_b)
    if "_머리" not in rubric or "초안" not in rubric["_머리"]:
        sys.exit("기준표 머리에 «초안» 표시가 없다")
    build_info = {
        "tool_version": TOOL_VERSION,
        "variant": variant,
        "rubric_sha256": sha(rubric_b),
        "rubric_version": rubric.get("version"),
        "config_sha256": sha(config_b),
        "guide_data_sha256": sha(guide_b),
        "src_sha256": {n: sha((HERE / "src" / n).read_bytes()) for n in ("template.html", "style.css", "app.js", "config.json")},
    }
    html = tpl
    for key, val in (
        ("__CSP__", CSP[variant]),
        ("__VER__", TOOL_VERSION + (" 서버 판" if variant == "server" else "")),
        ("/*__CSS__*/", css),
        ("__BUILD_JSON__", embed_json(json.dumps(build_info, ensure_ascii=False, sort_keys=True))),
        ("__RUBRIC_JSON__", embed_json(rubric_b.decode("utf-8"))),
        ("__CONFIG_JSON__", embed_json(config_b.decode("utf-8"))),
        ("__GUIDE_JSON__", embed_json(guide_b.decode("utf-8"))),
        ("/*__APP__*/", app),
    ):
        if html.count(key) != 1:
            sys.exit(f"틀의 자리표시 {key} 가 한 번이 아니다")
        html = html.replace(key, val)
    bad = EXTERNAL_RE.findall(html)
    if bad:
        sys.exit(f"밖으로 나가는 참조 꼴 {len(bad)}개 — 빌드 중단")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = html.encode("utf-8")
    out.write_bytes(data)
    digest = sha(data)
    (out.parent / (out.name + ".sha256")).write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    return {"out": str(out), "sha256": digest, "bytes": len(data), **build_info}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--variant", choices=("local", "server"), default="local")
    a = ap.parse_args()
    jobs = [(pathlib.Path(a.out), a.variant)] if a.out else [
        (HERE / f"dist/평가도구_{TOOL_VERSION}.html", "local"), (HERE / f"dist/평가도구_{TOOL_VERSION}_서버.html", "server")]
    for out, variant in jobs:
        if out.resolve() == (HERE / "dist/평가도구_v0.1.html").resolve():
            sys.exit("v0.1 은 얼린 판이다 — 덮어쓰지 않는다")
        info = build(out, variant)
        print(f"도구 {info['tool_version']} {variant} · {info['bytes']} B · sha256 {info['sha256']} → {out.name}")
    print(f"기준표 {info['rubric_version']} · sha256 {info['rubric_sha256']}")
    print(f"설정 sha256 {info['config_sha256']}")


if __name__ == "__main__":
    main()
