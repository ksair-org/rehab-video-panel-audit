"""F1b 홀수 규칙 문장 MS25(메인 결정 2026-11-22 18시대) — 문장 표 · 한 장 표 D01 · 갈래 줄 · 자리값을 한 곳에.

근거: `_메인_증거/_홀수규칙_고침_1122_대기/부록C_문장_초안.md` 11행(글 · 85 낱말 · 금지 낱말 0) · 13–14행(채움 · 쓰는 조건).
  쓰는 조건: U1 composition.n_complete == 6 · dropped_for_odd 가 null 이 아님 · n_excluded == 0 일 때만(완료 6 갈래 —
    composition.py 80–100행 · 뺀 사람은 consensus.odd_panel 이 완료 평가자 목록과 F1a 시드만으로 고른다 · 47–53행).
  자리: 방법 · 패널(D01) 줄 — 패널 문장(MS14, 또는 쓰이면 MS15) 바로 뒤.
  채움: [m] = n_main(MS14 의 [m] — sentences.values_from 의 _global m 이 채운다) · [m_e] = n_complete(= n_main + 1 · 아니면 멈춤 rc 2).
뺀 사람이 없으면(dropped_for_odd null — 완료 5 · 7, 또는 제외 뒤 홀수) 아무것도 바꾸지 않는다: 갈래 줄 · 자리값 · 문장 출력(md · json)이
  이 모듈이 없던 코드와 바이트까지 같다(F1b «When no rater is removed, every output is identical …»).
G-P 를 지나지 않은 갈래(D01 줄에 MS14 · MS15 가 없음 — P0 · M4 멈춤)도 자리가 없으므로 바꾸지 않는다.
뺀 사람이 있는데 조건 밖(완료 8 · 제외가 있는 갈래 등)이면 문장을 만들지 않고 문장번호.json 의 odd_sentence.problem 과 문장.md 의
  한 절로 알린다. 분석은 멈추지 않는다 — 원고 도구(C_원고/tools/make_generated.py)가 이 칸을 problems 로 옮겨 rc 4 로 멈추고,
  그 갈래의 문장은 그때 메인이 정한다.
표준 라이브러리만 쓴다(InputError 는 멈출 때만 io_tool 에서 — note5 와 같은 꼴). 평가자 기호는 어느 출력에도 넣지 않는다(수만).
"""
SID = "MS25"
MS25 = ("Because an even number of raters ([m_e]) completed the rating, one of them was removed by a draw from the F1a seed "
        "(F1a Appendix A-2.10), which used only the list of raters who completed and no rating value, so that every majority label "
        "was taken over an odd number of raters ([m]); the removed rater's ratings enter every leave-one-out analysis (the "
        "leave-one-out column and the majority stability of H1) and the sensitivity analyses, which include a version with all "
        "[m_e] raters for E0a, H1 and H2.")
N_COMPLETE = 6                    # 쓰는 갈래: 완료 6(메인 결정 11-22 18시대) — 7 · 8 · 제외가 있는 갈래는 이 결정 밖
D_ROW = "D01"
PANEL = ("MS14", "MS15")          # 패널 문장 — MS25 는 이 바로 뒤
SOURCE = "F1b — 메인 결정 2026-11-22 18시대(부록C_문장_초안.md 11행)"
RULE = "MS25 only when U1 composition.n_complete == 6, dropped_for_odd is not null and n_excluded == 0 (F1b, main 2026-11-22)"


def _stop(msg):
    from .io_tool import InputError          # 멈출 때만(머리글)
    return InputError(msg, rc=2)


def amend_sentences(sents):
    """문장 표(sentences.load_sentences 의 사전)에 MS25(3절 · 지위 F1b)를 더한 새 사전 — 이미 있으면 멈춘다."""
    if SID in sents:
        raise _stop(f"F1b: 새 번호 {SID} 가 문장 표에 이미 있다 — 멈춘다")
    out = dict(sents)
    out[SID] = {"condition": "F1b — 방법 · 패널(D01) · MS14 / MS15 바로 뒤 · 완료 6 · 홀수 규칙으로 1명 뺌 · 제외 0 일 때만",
                "text": f"«{MS25}»", "source": SOURCE, "status": "F1b", "section": 3}
    return out


def amend_table(table):
    """한 장 표: D01 의 문장 칸에 MS25 를 더한 것으로 읽는다(원본 사전은 건드리지 않는다)."""
    return {d: dict(row, sentences=set(row["sentences"]) | ({SID} if d == D_ROW else set())) for d, row in table.items()}


def _panel_rows(trace):
    return [k for k, (d, _c, ids) in enumerate(trace) if d == D_ROW and any(p in ids for p in PANEL)]


def decide(res, trace):
    """None = 뺀 사람이 없거나 패널 줄이 없다(바꾸지 않는다).
    아니면 {used, n_complete, n_main, n_excluded, rule} + 쓰면 {m, m_e, after} · 쓰지 않으면 {problem}."""
    comp = (res.get("U1") or {}).get("composition") or {}
    if comp.get("dropped_for_odd") is None:
        return None
    rows = _panel_rows(trace)
    if not rows:
        return None
    nc, nm, nx = comp.get("n_complete"), comp.get("n_main"), comp.get("n_excluded")
    base = {"n_complete": nc, "n_main": nm, "n_excluded": nx, "rule": RULE}
    if nc == N_COMPLETE and nx == 0:
        if isinstance(nm, bool) or not isinstance(nm, int) or nm + 1 != nc:
            raise _stop(f"F1b MS25: 완료 {nc}명 · 뺀 사람 1 · 제외 0 인데 주 분석 {nm}명 — [m_e] 는 [m] + 1 이어야 한다(멈춘다)")
        ids = trace[rows[0]][2]
        return dict(base, used=True, m=nm, m_e=nc, after="MS15" if "MS15" in ids else "MS14")
    return dict(base, used=False,
                problem=(f"a rater was removed by the odd-panel rule outside the decided branch (n_complete {nc}, n_excluded {nx}; "
                         f"MS25 is decided for n_complete {N_COMPLETE} with none excluded), so no sentence was written"))


def amend_trace(trace, odd):
    """완료 6 갈래: D01 줄의 MS14 / MS15 바로 뒤에 MS25 를 넣은 새 목록. 그 밖이면 받은 목록 그대로(같은 객체)."""
    if not odd or not odd.get("used"):
        return trace
    rows = _panel_rows(trace)
    if len(rows) != 1:
        raise _stop(f"F1b MS25: 패널 문장이 든 D01 줄이 {len(rows)}개다 — 하나일 때만 넣는다(멈춘다)")
    out = list(trace)
    d, c, ids = out[rows[0]]
    if SID in ids:
        raise _stop("F1b MS25: D01 줄에 MS25 가 이미 있다 — 멈춘다")
    i = ids.index(odd["after"])
    out[rows[0]] = (d, c, list(ids[:i + 1]) + [SID] + list(ids[i + 1:]))
    return out


def values(odd):
    """자리값 — MS25 의 [m_e](두 곳) = n_complete. [m] 은 sentences.values_from 의 _global m(= n_main)이 채운다."""
    if not odd or not odd.get("used"):
        return {}
    return {SID: [("[m_e]", str(int(odd["m_e"])))] * MS25.count("[m_e]")}


def section(odd, sents, vals):
    """문장 출력의 «F1b MS25» 절 → (md 줄들, json 기록). 뺀 사람이 없으면 ([], None) — 출력에 아무것도 더하지 않는다."""
    if odd is None:
        return [], None
    from .sentences import fill
    head = ["## F1b — 홀수 규칙 문장 MS25(메인 결정 2026-11-22 18시대)", ""]
    if odd.get("used"):
        if (vals.get("_global") or {}).get("m") != str(int(odd["m"])):
            raise _stop("F1b MS25: [m] 이 U1 composition.n_main 과 다르다 — 멈춘다")
        t, left2, left1 = fill(SID, sents[SID]["text"], vals)
        if left2 or left1:
            raise _stop(f"F1b MS25: 채우지 못한 자리 {len(left2) + len(left1)}곳 — 멈춘다")
        info = dict(odd, text=t[1:-1] if t.startswith("«") and t.endswith("»") else t)
        lines = head + [f"- MS25: 씀 — 완료 {odd['n_complete']}명 · 홀수 규칙으로 1명 뺌 · 제외 {odd['n_excluded']} · "
                        f"[m_e] {odd['m_e']} · [m] {odd['m']}(D01 · {odd['after']} 바로 뒤)", ""]
        return lines, info
    lines = head + [f"- MS25: 쓰지 않음 — 문제: 홀수 규칙으로 1명을 뺐는데 결정한 갈래(완료 {N_COMPLETE} · 제외 0) 밖이다"
                    f"(완료 {odd['n_complete']} · 제외 {odd['n_excluded']}) — 원고 도구가 이 칸으로 멈춘다 · 이 갈래의 문장은 메인이 정한다", ""]
    return lines, dict(odd)
