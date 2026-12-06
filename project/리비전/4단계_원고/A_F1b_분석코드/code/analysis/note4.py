"""F1a 추가 쪽지 4(관문 통과의 둘째 길 · 보수 하한)가 F1b 분석 코드에 정한 것 — 글자 · 입력 규칙 · 처음 규칙 판을 한 곳에.

근거: 쪽지 4(찍히면 `3단계_준비/F1_준비_2026-11-15/M_메인_증거/F1a_추가쪽지4.md` · 그 전에는 같은 폴더 초안 `…4.초안_찍지않음.md`).
  §2      둘째 길 — (i) 결정 하한이 유한하고 ≥ 0.40 · (ii) 보수 하한 ≥ round(0.40 + δ, 2) 이면 상한을 넘어도 PASS(계산은 gates.gate_item).
  §3 49행 W8 · 50행 MS11b([j] 규칙) · 51행 초록 구절(찍힌 판 줄 번호 · 초안은 51–53행) · 표(D04 · D08 에 W8 · 처음 규칙의 칸 · 제목을 함께).
글자는 쪽지 4 의 «» 안 글을 그대로 옮겼다(_시나리오_예행_1118/_도구/note4_글자뽑기.py) — tests/test_note4.py 가 파일과 글자마다 맞댄다.
δ 는 실행_입력 «gate_delta»: {path, sha256} 로 받는다(찍힌 분석_설정.json 은 바이트 그대로 두어야 하므로 — 어긋남_목록 N-8).
"""
import hashlib
import json
import pathlib

NOTE4_FILE = "M_메인_증거/F1a_추가쪽지4.md"                 # F1 폴더 기준 · 찍힌 판
NOTE4_DRAFT = "M_메인_증거/F1a_추가쪽지4.초안_찍지않음.md"   # 찍기 전 초안
W8_LINE = 49
W8 = 'the unjudgeable proportion ([값]) exceeded the prespecified cap (0.02); the item passed by the conservative-bound route that was added in addendum 4 before any rating value had been opened by the analysts; under the rule as first fixed in F1a the result is indeterminate. This pass concerns agreement on the units this panel judged ([n] of [N] units had at least two judged ratings) and says nothing about units the panel jointly rated unjudgeable'
MS11b_LINE = 50
MS11b = 'One gate rule was amended in a time-stamped addendum (addendum 4) after the main rating had been made available to the raters on the rating server[ and after [j] of the [m] raters had started it] and before any rating value had been opened by the analysts; results under the rule as first fixed are reported alongside.'
ABSTRACT_LINE = 51
ABSTRACT = '(gate passed by a route added before any rating was opened for analysis; indeterminate under the rule as first fixed)'
DRAFT_SHA256 = "4d6a7c9a9b53237503f09a109ea57328f8ef9a185fb8e8929fc05f69574db729"
NOTE4_SHA256 = "100271c5f76b6e87641b2d08c6874de5e541b769f7da215c829764322fdf2c41"   # 찍힌 쪽지 4(2026-11-17 23:42 · 지문 목록 170행)
DELTA_SCRIPT_SHA16 = "4efbd91eb802dc78"  # _규칙값_관문보완/delta_gate.py 의 sha256 앞 16자(쪽지 4 §2 · 그 출력의 script_sha256)
J_MAX = 40
MS11B_CLAUSE = "[ and after [j] of the [m] raters had started it]"
F2_J = "note4.j_started"               # F2 둘째 부분 — 본 판정 회차를 쪽지 4 블록 때보다 먼저 시작한 평가자 수(§3 50행)
GATE_ITEMS = ("E0a", "E0b", "E0c", "E0d")
SWITCH_KEYS = ("cluster_form", "cluster_for_decision", "na_denominator", "impute_tie")


def _stop(msg, rc=2):
    from .io_tool import InputError
    return InputError(msg, rc=rc)


def gate_delta_input(run_input, base_dir, f1_seed, cfg, allow_undecided):
    """실행_입력 «gate_delta»: {"path", "sha256"} — delta_gate.py 의 출력(규칙값_관문보완_delta.json). 둘째 길 문턱을 돌려준다.
    없으면: --allow-undecided 일 때만 첫 길만(given false) · 아니면 rc 4. 값이 null 이면 둘째 길 없음(threshold None).
    꼴 · 지문 · 시드 · 스크립트 · 스위치 · δ 격자가 하나라도 어긋나면 rc 2."""
    gd = run_input.get("gate_delta")
    if gd is None:
        if not allow_undecided:
            raise _stop("실행_입력에 gate_delta 가 없다 — 쪽지 4 §2 의 δ 출력 없이 관문을 내지 않는다(F1b 결정 칸)", rc=4)
        return {"given": False, "threshold": None, "delta": None, "synthetic": False,
                "why": "--allow-undecided · gate_delta 없음 — 첫 길만(쪽지 4 둘째 길 없음)"}
    if not isinstance(gd, dict) or not gd.get("path") or not gd.get("sha256"):
        raise _stop("실행_입력 gate_delta 는 {\"path\": …, \"sha256\": …} 꼴이어야 한다")
    p = pathlib.Path(gd["path"])
    if not p.is_absolute():
        p = pathlib.Path(base_dir) / p
    if not p.exists():
        raise _stop("gate_delta 파일이 없다(실행_입력 gate_delta.path)")
    raw = p.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != gd["sha256"]:
        raise _stop("gate_delta 파일의 지문이 실행_입력 gate_delta.sha256 과 다르다")
    try:
        d = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise _stop("gate_delta 파일이 JSON 이 아니다")
    synth = bool(d.get("synthetic")) or "synth" in p.name
    if str(d.get("script_sha256", ""))[:16] != DELTA_SCRIPT_SHA16:
        raise _stop("gate_delta 파일의 script_sha256 이 쪽지 4 의 delta_gate.py 가 아니다")
    if d.get("seed") != f1_seed:
        raise _stop("gate_delta 파일의 seed 가 이 실행의 F1a 시드와 다르다(쪽지 4 §2 — δ 는 F1a 시드)")
    sw = d.get("switches") or {}
    if "na_cap" not in sw or abs(float(sw["na_cap"]) - float(cfg.get("na_cap"))) > 1e-12:
        raise _stop("gate_delta 의 na_cap 이 분석 설정과 다르다")
    if "gate" in sw and abs(float(sw["gate"]) - float(cfg.gate)) > 1e-12:
        raise _stop("gate_delta 의 관문 값이 분석 설정과 다르다")
    for k in SWITCH_KEYS:
        if k in sw and sw[k] != cfg.get(k):
            raise _stop(f"gate_delta 의 스위치 {k} 가 분석 설정과 다르다")
    delta, j, thr, used = d.get("delta"), d.get("j"), d.get("threshold"), d.get("second_route_used")
    base = {"given": True, "path": str(gd["path"]), "sha256": got, "synthetic": synth, "seed_matches": True}
    if delta is None:
        if j is not None or thr is not None or used is not False:
            raise _stop("gate_delta: delta 가 null 인데 j · threshold · second_route_used 가 맞지 않는다")
        return dict(base, delta=None, j=None, threshold=None, second_route_used=False,
                    why="δ 없음(격자 끝까지 허용치 안이 아님) — 둘째 길을 쓰지 않는다(쪽지 4 §2)")
    if isinstance(j, bool) or not isinstance(j, int) or not 0 <= j <= J_MAX:
        raise _stop("gate_delta: j 는 0–40 의 정수여야 한다")
    if used is not True or abs(float(delta) - round(0.01 * j, 2)) > 1e-12:
        raise _stop("gate_delta: delta 와 j · second_route_used 가 맞지 않는다")
    want = round(float(cfg.gate) + 0.01 * j, 2)
    if thr is None or abs(float(thr) - want) > 1e-12:
        raise _stop("gate_delta: threshold 가 round(0.40 + δ, 2) 가 아니다")
    return dict(base, delta=float(delta), j=j, threshold=want, second_route_used=True)


def f2_j(run_input, base_dir):
    """F2 둘째 부분의 note4.j_started(MS11b 의 [j]). F2 가 없거나 열쇠가 없으면 None(못 채운 자리). 지문은 note5.f2_input 이 잰다."""
    from .note5 import _flatten
    f2 = run_input.get("F2")
    if not isinstance(f2, dict) or not f2.get("path"):
        return {"given": False, "j_started": None}
    p = pathlib.Path(f2["path"])
    if not p.is_absolute():
        p = pathlib.Path(base_dir) / p
    if not p.exists():
        return {"given": False, "j_started": None}
    try:
        flat = _flatten(json.loads(p.read_text(encoding="utf-8")))
    except ValueError:
        return {"given": False, "j_started": None}
    v = flat.get(F2_J)
    if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
        raise _stop("F2.note4.j_started 는 0 이상의 정수여야 한다")
    return {"given": True, "j_started": v}


def ms11b_text(m, j):
    """MS11b — [j] 0 이면 꺾쇠 구절을 빼고 · [j] = [m] 이면 «all [m] raters» · 그 밖은 «[j] of the [m] raters»(§3 50행).
    [j] 또는 [m] 이 없으면 꺾쇠 그대로 두고 못 채운 자리로 센다. j > m 이면 멈춘다."""
    if MS11b.count(MS11B_CLAUSE) != 1:
        raise _stop("MS11b 글자에 꺾쇠 구절이 정확히 한 번 있지 않다")
    if j is None or m is None:
        return MS11b, ["MS11b.[j]" if j is None else "MS11b.[m]"]
    if j > m:
        raise _stop(f"F2.note4.j_started({j}) 가 완료 평가자 수({m})보다 크다")
    if j == 0:
        clause = ""
    elif j == m:
        clause = f" and after all {m} raters had started it"
    else:
        clause = f" and after {j} of the {m} raters had started it"
    return MS11b.replace(MS11B_CLAUSE, clause), []


def amend_sentences(sents):
    """문장 표에 W8(1절) · MS11b(3절)을 더한다 — 이미 있으면 멈춘다."""
    out = dict(sents)
    for sid, sec, line, text in (("W8", 1, W8_LINE, W8), ("MS11b", 3, MS11b_LINE, MS11b)):
        if sid in out:
            raise _stop(f"쪽지 4 §3 {line}행: 새 번호 {sid} 가 문장 표에 이미 있다 — 멈춘다")
        out[sid] = {"condition": f"쪽지 4 §3 {line}행", "text": f"«{text}»", "source": f"쪽지 4 §3 {line}행",
                    "status": "쪽지 4", "section": sec}
    return out


def amend_table(table):
    """한 장 표: D04 · D08 의 문장 칸에 W8 을 더한 것으로 읽는다(쪽지 4 §3 표 «둘째 길로 통과한 문항의 문장»)."""
    out = {}
    for d, row in table.items():
        out[d] = dict(row, sentences=set(row["sentences"]) | ({"W8"} if d in ("D04", "D08") else set()))
    return out


def w8_values(res):
    """W8 의 [값] · [n] · [N] — 문항마다(렌더 열쇠 «W8|문항» · E0b 의 뚜렷함만 판은 «W8|E0b/secondary»)."""
    u2 = res.get("U2") or {}
    out = {}

    def one(g):
        return [("[값]", f"{float(g['na_proportion']):.3f}"), ("[n]", str(int(g["alpha"]["n_units_pairable"]))),
                ("[N]", str(int(g["n_units"])))]
    for it, g in (u2.get("gates") or {}).items():
        if g.get("route") == 2:
            out[f"W8|{it}"] = one(g)
    sg = (u2.get("e0b_two_stage") or {}).get("secondary_gate") or {}
    if sg.get("route") == 2 and "na_proportion" in sg:
        out["W8|E0b/secondary"] = one(sg)
    return out


def first_rule_view(res):
    """처음 고정한 규칙(첫 길만)의 칸 · 제목 · D32 와 보완 뒤 것을 나란히(쪽지 4 §3 «관문 상태를 읽는 모든 곳»)."""
    from . import scenario
    u1, u2, u3, u5 = (res.get(k) or {} for k in ("U1", "U2", "U3", "U5"))
    gp = (u1.get("gp") or {}).get("state")
    g = u2.get("gates") or {}
    if not g or gp != "pass":
        return None
    st = {k: g[k]["state"] for k in g}
    st1 = {k: g[k].get("state_first_rule", g[k]["state"]) for k in g}
    ext = (u5.get("cell") or {}).get("cell")
    tw = bool(g["E0a"].get("twoway_upper_below_gate"))
    cell, cell1 = scenario.panel_cell(gp, st), scenario.panel_cell(gp, st1)
    h2r = bool((u3.get("holm") or {}).get("H2", {}).get("rejected")) and st.get("G-J") == "pass"
    h2r1 = bool((u3.get("holm_first_rule") or u3.get("holm") or {}).get("H2", {}).get("rejected")) and st1.get("G-J") == "pass"
    route2 = [it for it in GATE_ITEMS if g.get(it, {}).get("route") == 2]
    sec2 = ((u2.get("e0b_two_stage") or {}).get("secondary_gate") or {}).get("route") == 2
    only = []
    for it in route2:
        only += [f"G-n {it}"] + ([f"S1 {it}", f"S3 {it}"] if it != "E0d" else []) + ([f"R {it}"] if it in ("E0c", "E0d") else [])
        only += [f"S2 {it}", f"S4 {it}"]
        if it == "E0a":
            only += ["H1 test (D15/D16 instead of D17)", "C1b dropped (E0a pass)"]
    if sec2:
        only.append("B2 (D08 by the second route)")
    return {"states": st, "states_first_rule": st1, "cell": cell, "cell_first_rule": cell1,
            "title": scenario.title(cell, ext, tw), "title_first_rule": scenario.title(cell1, ext, tw),
            "D32": cell == "P3b" and not h2r and ext == "X3", "D32_first_rule": cell1 == "P3b" and not h2r1 and ext == "X3",
            "items_second_route": route2, "e0b_secondary_second_route": sec2, "only_by_second_route": only,
            "abstract_phrase_needed": bool(route2 or sec2), "abstract_phrase": ABSTRACT}


def section(res, sents):
    """문장 출력의 «쪽지 4» 절 → (md 줄들, 못 채운 자리, json 기록)."""
    u1, u2 = res.get("U1") or {}, res.get("U2") or {}
    m = (u1.get("composition") or {}).get("n_complete")
    j = (u1.get("f2_note4") or {}).get("j_started")
    t11b, unf = ms11b_text(m, j)
    gd = u2.get("gate_delta") or {}
    view = first_rule_view(res)
    src = "찍힌 쪽지 4" if NOTE4_SHA256 else f"쪽지 4 초안(찍지 않음 · `{DRAFT_SHA256[:16]}`)"
    lines = [f"## 쪽지 4 — 관문 통과의 둘째 길({src})", "",
             f"- note4 · MS11b: «{t11b}»(MS11 곁에 늘 · 둘째 길로 통과한 문항이 없어도)"]
    if gd:
        tag = " · 합성(synthetic) 값" if gd.get("synthetic") else ""
        lines.append(f"- δ 입력: given {gd.get('given')} · δ {gd.get('delta')} · 문턱 {gd.get('threshold')}{tag}")
    if view:
        for it in GATE_ITEMS + ("G-J",):
            gi = u2["gates"][it]
            lines.append(f"- 관문 {it}: 처음 규칙 {view['states_first_rule'][it]} · 보완 뒤 {view['states'][it]} · 길 {gi.get('route')}")
        lines += [f"- 칸 · 제목(D31): 보완 뒤 {view['cell']} / {' '.join(view['title']) or '—'} · 처음 규칙 {view['cell_first_rule']} / "
                  f"{' '.join(view['title_first_rule']) or '—'}",
                  f"- D32(최악 조합): 보완 뒤 {view['D32']} · 처음 규칙 {view['D32_first_rule']}",
                  f"- 둘째 길이 있어서만 생긴 것: {' · '.join(view['only_by_second_route']) if view['only_by_second_route'] else '없음'}"]
        if view["abstract_phrase_needed"]:
            lines.append(f"- 초록 구절(초록이 둘째 길 통과에 기대면 곁에): «{ABSTRACT}»")
    lines += [f"- 못 채운 쪽지 4 자리: {', '.join(unf) if unf else '없음'}", ""]
    info = {"MS11b": t11b, "unfilled": unf, "gate_delta": gd, "view": view, "draft_sha256": DRAFT_SHA256,
            "note4_sha256": NOTE4_SHA256}
    return lines, unf, info
