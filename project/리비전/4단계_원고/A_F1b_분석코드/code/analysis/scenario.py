"""시나리오 칸(7-3) · 결정 규칙 한 장 표(A 담당 부록 가 D01–D33) → 쓰는 문장 번호.

모든 갈래는 입력 수치(관문 상태 · 검정 결과)로만 정해진다 — 결과를 보고 고르는 길은 없다.
"""


def panel_cell(gp_state, st):
    if gp_state == "P0":
        return "P0"
    if st["E0a"] == "low_confirmed":
        return "P3a"
    if st["E0a"] == "indeterminate":
        return "P3b"
    return {"pass": "P1", "low_confirmed": "P2a", "indeterminate": "P2b"}[st["E0b"]]


def title(cell, ext_cell, twoway_upper_below_e0a=False):
    if cell in ("P1", "P2a", "P2b"):
        t = ["T0"]
    elif cell == "P3a":
        t = ["T1" if twoway_upper_below_e0a else "T2"]
    elif cell == "P3b":
        t = ["T3"]
    else:
        return []
    if ext_cell in ("X3", "XR"):
        t.append("T4")
    return t


def trace(res):
    """결과 사전 → [(D 번호, 조건 요약, 문장 번호들)] — 원고 문장 출력과 «갈래별 문장 출력 대조»의 입력."""
    out = []
    gp = res["U1"]["gp"]["state"]
    if gp == "P0":
        out.append(("D02", "완료 5명 미만", ["P0"]))
        return out
    if gp == "stop_m4_nonzero":
        out.append(("D03", "M4 점검 출력이 0 이 아님", ["ETH4"]))
        return out
    if gp != "pass":
        out.append(("D01", f"G-P 멈춤({gp})", []))
        return out
    comp = res["U1"]["composition"]
    # F1b: 한 장 표 D01 «MS14 / MS15 · MS17» — 부록 C MS14 = D1 (가) 독립 패널 · MS15 = D1 (나) 일부 겹침. 주 패널에 d1_overlap 평가자가
    #      있으면(명부 칸 · composition 의 without_d1_overlap 민감도 판이 생김) MS15, 없으면 MS14(찍힌 판은 늘 MS14 였다).
    d1b = "without_d1_overlap" in (comp.get("sensitivity_panels") or {})
    out.append(("D01", f"완료 {comp['n_complete']}명 · 주 분석 {comp['n_main']}명" + (" · D1 (나)" if d1b else ""),
                ["MS15" if d1b else "MS14", "MS17"]))
    if "U2" not in res:
        return out
    g = res["U2"]["gates"]
    st = {k: g[k]["state"] for k in ("E0a", "E0b", "E0c", "E0d", "G-J")}
    for it in ("E0a", "E0b", "E0c", "E0d"):
        s = g[it]["state"]
        d = {"pass": "D04", "low_confirmed": "D06", "indeterminate": "D07"}[s]
        # W6(깃발)은 한 장 표에서 D05 줄의 문장이다 — D04 줄에서는 빼고 아래 D05 줄로 낸다.
        # F1b: W7 도 관문 줄마다 붙이지 않고 아래 한 줄로 한 번만 낸다(어긋남_목록 «W7» — 찍힌 gates.wording 은 모든 상태에 W7 을 붙여
        #      한 장 표 D06 · D07 · D09 칸과 어긋났다 · 문장 표 W7 조건 «관문 구간을 말할 때» · 재설계서 7-1 «원고에 쓴다»).
        sent = [x for x in g[it]["sentences"] if x not in ("W6", "W7")]
        if s == "low_confirmed" and g[it].get("twoway_upper_below_gate"):
            sent.insert(1, "W3x")
        out.append((d, f"{it} {s}", sent))
        if g[it]["flags"]:
            out.append(("D05", f"{it} 깃발 {len(g[it]['flags'])}", ["W6"]))
    if any("W7" in g[k].get("sentences", []) for k in ("E0a", "E0b", "E0c", "E0d", "G-J")):
        out.append(("D04", "관문 구간 공통 — 문항별 · 다중성 보정 없음(한 장 표 D04 칸의 W7 · 관문 상태와 무관하게 한 번)", ["W7"]))
    if res["U2"].get("e0b_two_stage", {}).get("B2"):
        out.append(("D08", "E0b 두 단 관문 — 뚜렷함만 통과 · G-n", ["B2"]))
        # 쪽지 4 §3: «뚜렷함만» 문턱이 둘째 길로 통과해 B2 가 설 때도 W8(값은 그 판의 것 — 렌더 열쇠 W8|E0b/secondary)
        if (res["U2"]["e0b_two_stage"].get("secondary_gate") or {}).get("route") == 2:
            out.append(("D08", "E0b/secondary 둘째 길", ["W8"]))
    out.append(("D09", f"G-J {st['G-J']}", [x for x in g["G-J"]["sentences"] if x != "W7"] + ([] if st["G-J"] == "pass" else ["H2b"])))
    for it, gn in res["U2"]["gn"].items():
        if not gn["pass"]:
            out.append(("D10", f"{it} G-n 미달", ["N1"]))
    cell = panel_cell(gp, st)
    out.append(("cell", cell, []))
    if "U3" not in res:
        return out
    u3 = res["U3"]
    out.append(("D14", "Holm m=2", ["MS2", "MS3"]))
    if st["E0a"] == "low_confirmed":
        out.append(("D18", "E0a 낮음 확인 — H1 기각하지 않음 · 라벨 기반 추정 없음", ["W3", "N0"]))
    elif st["E0a"] == "indeterminate":
        out.append(("D17", "E0a 판정 보류 — 사전 지정 추정", ["H1h"]))
    elif u3["holm"]["H1"]["rejected"]:
        out.append(("D15", "H1 기각", u3["H1"]["sentences"]))
    else:
        out.append(("D16", "H1 미기각", u3["H1"]["sentences"]))
    if st["G-J"] == "pass":
        out.append(("D19", "H2", ["H2a"] if u3["holm"]["H2"]["rejected"] else ["H2b"]))
    out.append(("D20", "C1", u3["C1"]["sentences"]))
    for it in ("E0c", "E0d"):
        out.append(("D29", f"R {it}", u3["R"][it]["sentences"]))
    for h in ("H1", "H2"):
        if h in u3.get("states", {}):
            s = u3["states"][h]["state"]
            out.append(("D25", f"{h} 세 상태 {s}", [{"held": "CS1", "inconclusive": "CS2", "reference-dependent": "CS3"}[s]]))
    if u3.get("SC5"):
        out.append(("D30", "SC5", u3["SC5"]["sentences"]))
    # F1b: U4 의 D27(S1 정밀도) · D25(S1 · S3 세 상태) · D28(S2 동등)
    cs = {"held": "CS1", "inconclusive": "CS2", "reference-dependent": "CS3"}
    u4 = res.get("U4") or {}
    s1r = u4.get("S1") or {}
    for it in ("E0a", "E0b", "E0c"):
        v = s1r.get(it)
        if not isinstance(v, dict) or not v.get("label_based"):
            continue
        for pl in ("mediapipe", "rtmpose"):
            x = v.get(pl)
            if isinstance(x, dict) and "precision" in x:
                out.append(("D27", f"S1 {it} {pl} {x['precision']}", [x["sentence"]]))
                s = (x.get("state") or {}).get("state")
                if s:
                    out.append(("D25", f"S1 {it} {pl} 세 상태 {s}", [cs[s]]))
    for it, v in sorted(((u4.get("S3") or {}).get("items") or {}).items()):
        s = (v.get("state") or {}).get("state") if isinstance(v, dict) else None
        if s:
            out.append(("D25", f"S3 {it} 세 상태 {s}", [cs[s]]))
    s2 = u4.get("S2") or {}
    if s2.get("sentences"):
        out.append(("D28", f"S2 동등 {s2.get('n_equivalent')} · 보이지 못함 {s2.get('n_not_shown')}", list(s2["sentences"])))
    ext = (res.get("U5") or {}).get("cell", {}).get("cell")
    if res.get("U5") and res["U5"].get("cell"):
        c = res["U5"]["cell"]
        d = {"E1": "D21" if "E1a" in c["sentences"] else "D22", "E2": "D23", "E3": "D24", "X3": "D12", "XR": "D13"}[c["cell"]]
        out.append((d, f"H3 {c['cell']}", c["sentences"]))
        if res["U5"].get("state") in cs:
            out.append(("D26", f"H3 세 상태 {res['U5']['state']}", [cs[res["U5"]["state"]]]))
    tw = bool(g["E0a"].get("twoway_upper_below_gate"))
    out.append(("D31", "제목", title(cell, ext, tw)))
    h2_rejected = st["G-J"] == "pass" and bool(u3["holm"]["H2"]["rejected"])
    if cell == "P3b" and not h2_rejected and ext == "X3":
        out.append(("D32", "최악 조합", ["WC"]))
    out.append(("D33", "응답 문단", ["RP"]))
    return out
