"""F1a 추가 쪽지 5(2026-11-17 15:41:44 KST 찍음 · 평가 일정 바꿈)가 F1b 분석 코드에 정한 것 — 글자 · 표기 · 입력 규칙을 한 곳에.

근거(찍힌 쪽지 5 = `3단계_준비/F1_준비_2026-11-15/M_메인_증거/F1a_추가쪽지5.md` · sha256 은 NOTE5_SHA256 · 줄 번호는 그 파일):
  §2 31행    재판정을 하지 않는다 — S5 는 모든 결과에서 «not done». 찍힌 코드는 열쇠 표에 재판정 줄이 남아 있으면 기록이 0건이어도
             available true · κ 없음 칸을 낸다(그 칸은 싣지 않는다). 결과 표의 값 칸은 비우고 같은 글자를 적는다(§4 64행).
  §2 32행    조정을 하지 않는다 — 열 ⑥ 은 모든 결과에서 «not done»(EN 178 «column ⑥ is reported as "not done" in every result»).
             D25 의 뒤집힘은 ② ③ ⑤ 로 본다(H2 는 그대로 ② ③) — H1 의 ⑤ 는 해당 없음이라 H1 은 ② ③ 으로 본다.
  §4 50행    패널을 «calibrated» · «보정된»이라고 부르지 않는다(«calibration round» · «calibration rule» 은 쓴다).
  §4 54–67행 고정 문장의 글자 바꿈 · 69행 MS22 의 [m] · [k1] · [k2] 규칙.
  §2 34행 · §5 남는 기호(P09~P12) — 링크를 건네지 않은 기호는 명부 status «not_issued»(미완 활성 · 명부 평가자 수에 세지 않는다).
글자는 쪽지 5 의 «» 안 글을 그대로 옮겼다 — tests/test_note5.py 가 찍힌 쪽지 5 파일과 글자마다 맞댄다.
이 모듈은 표준 라이브러리만 import 한다(InputError 는 멈출 때만 io_tool 에서 — numpy 없이도 글자 규칙을 쓸 수 있게 ·
io_tool 은 이 모듈을 부르지 않는다).
"""
import hashlib
import json
import pathlib
import re

NOTE5_FILE = "M_메인_증거/F1a_추가쪽지5.md"            # F1 폴더(3단계_준비/F1_준비_2026-11-15) 기준
NOTE5_SHA256 = "3d3fd3211910694aaa7ea3500bf8bd3d35a71d3a004f7dcc2536b1843da224b7"
NOT_DONE = "not done"
NOT_ISSUED = "not_issued"
S5_LABEL = "S5 re-rating (not done: amendment of 17 November 2026)"
D25_FIRST = ("②", "③", "⑤")          # H1 · S1 · S3 의 (가) 뒤집힘 열(§2 32행 — ⑥ 을 뺐다)
D25_FIRST_H2 = ("②", "③")             # H2 는 그대로
GUARD = re.compile(r"\bcalibrated\b|보정된", re.IGNORECASE)

# (줄 ID, 옛 글자, 새 글자, 쪽지 5 행) — 옛 글자가 그 줄의 글에 정확히 한 번 있을 때만 바꾼다(아니면 멈춤 · rc 2).
SUBS = (
    ("W3", "not reliably judged by a calibrated panel", "not reliably judged by a physiotherapist panel", 55),
    ("WC", "With a calibrated non-author panel,", "With a non-author panel,", 56),
    ("T0", "What Can a Calibrated Panel Judge in Public Rehabilitation-Exercise Videos? An Independent Audit of Dataset Labels and "
           "Pose-Pipeline Detectability with a Sealed External Test",
           "What Can a Physiotherapist Panel Judge in Public Rehabilitation-Exercise Videos? An Independent Audit of Dataset Labels and "
           "Pose-Pipeline Detectability with a Sealed External Test", 57),
    ("T1", "When Calibrated Experts Disagree:", "When Experts Disagree:", 58),
    ("T2", "When a Calibrated Panel Does Not Agree:", "When a Physiotherapist Panel Does Not Agree:", 59),
    ("T4", "What Can a Calibrated Panel Judge in Public Rehabilitation-Exercise Videos? An Independent Audit of Dataset Labels and "
           "Pose-Pipeline Detectability",
           "What Can a Physiotherapist Panel Judge in Public Rehabilitation-Exercise Videos? An Independent Audit of Dataset Labels and "
           "Pose-Pipeline Detectability", 60),
    ("MS19", "R1 was removed from the reference standard, from adjudication, and from rubric revision after the protocol freeze",
             "R1 was removed from the reference standard and from rubric revision after the protocol freeze", 62),
)
# 문장 표 밖(분석 코드가 내지 않는 글 — 원고 몫): 옛 글자는 문장 표 어느 줄에도 없어야 한다(있으면 멈춤). 출력에는 새 글자만 적는다.
OUTSIDE = (
    ("¶1.1 (RQ1) — A_F1a_본문/F1a_본문_en.md", "an independent, calibrated physiotherapist panel", "an independent physiotherapist panel", 54),
    ("¶1.1 (RQ1) — A_F1a_본문/F1a_본문_ko.md", "독립 · 보정된 물리치료사 패널", "독립 물리치료사 패널", 54),
    ("부록 D 3절 — A_F1a_본문/부록_낱말규칙.md", "보정된 전문가도 갈린다", "전문가도 갈린다", 61),
    ("본문 분석 표 Secondary 줄 — A_F1a_본문/F1a_본문_en.md", "S5 re-rating", S5_LABEL, 64),
)
REMOVED = (("MS21", 63),)             # 재판정의 이름 · 한계 구절 — 쓰지 않는다(한계 절에는 MS24)
MS22 = ("The rating schedule was amended after the practice round had begun, before any main rating took place and before the rating "
        "data were seen (amendment stamped on 17 November 2026): so that each rater could rate in one continuous sequence, the feedback "
        "after the practice round, the conditional second round, the short-interval re-rating and the adjudication step were removed. "
        "Of the [m] raters, [k1] had finished the practice round, and a further [k2] had started it, before the amended sequence took "
        "effect.")
MS23 = ("Each rater first rated a practice round of 12 units without feedback (the single calibration round of the amended protocol); "
        "the prespecified calibration rule was computed once on this round after the panel closed and is reported as [met / not met]; "
        "the main rating did not depend on it.")
MS24 = ("Intra-rater agreement was not assessed: the prespecified short-interval re-rating was removed by the amendment before any "
        "rating data were seen.")
NEW = (("MS22", "방법 절(새)", MS22, 65), ("MS23", "방법 절(새)", MS23, 66), ("MS24", "한계 절(새)", MS24, 67))

# F2 둘째 부분의 값(실행_입력 «F2»: {path, sha256} 가 가리키는 JSON · 점으로 펼쳐 읽는다) — 열쇠 이름은 원고 담당 C 의
# 필요한_열쇠.md(88행 F2.amendment.k1_finished · F2.amendment.k2_started · 14행 F2.links_issued)와 같다.
F2_K1 = "amendment.k1_finished"
F2_K2 = "amendment.k2_started"
F2_ISSUED = "links_issued"
F2_KEYS = (F2_K1, F2_K2, F2_ISSUED)


def _stop(msg):
    from .io_tool import InputError          # 멈출 때만(위 머리글)
    return InputError(msg, rc=2)


def col6(extra_why=None):
    """열 ⑥ 의 칸 — 모든 결과에서 같은 꼴(§2 32행). ⑤ 의 «해당 없음»(applicable false · 표 «n/a»)과 다른 글자(«not done»)."""
    why = "쪽지 5 §2 32행 — 조정을 하지 않는다(조정 목록 · 조정 묶음 없음) · 열 ⑥ 은 모든 결과에서 «not done»"
    return {"available": False, "not_done": True, "label": NOT_DONE, "why": why + (" · " + extra_why if extra_why else "")}


def s5_not_done():
    """U3.S5 — 값 칸 없이 글자만(§2 31행 · §4 64행). 찍힌 secondary.s5_rerating 은 부르지 않는다."""
    return {"available": False, "not_done": True, "label": S5_LABEL, "name": "short-interval re-rating",
            "why": "쪽지 5 §2 31행 — 재판정을 하지 않는다(마지막 묶음 40 단위를 어느 평가자에게도 보이지 않는다) · "
                   "평가자 안 일치는 보고하지 않는다(MS24) · 결과 표의 값 칸은 비운다(§4 64행)"}


def _once(text, old, new, where):
    n = text.count(old)
    if n != 1:
        raise _stop(f"쪽지 5 바꿈: {where} 에서 옛 글자가 {n}번 맞는다 — 정확히 한 번일 때만 바꾼다(멈춘다)")
    return text.replace(old, new, 1)


def amend_sentences(sents):
    """찍힌 부록 C 문장 표(sentences.load_sentences 의 사전)에 §4 의 바꿈을 넣은 새 사전과 바꾼 기록.
    표 밖 글자가 표에 있거나 · 옛 글자가 한 번이 아니거나 · MS21 이 없거나 · 새 번호가 이미 있거나 · 바꾼 뒤 보정 꼴이 남으면 멈춘다."""
    out = {k: dict(v) for k, v in sents.items()}
    for where, old, _new, line in OUTSIDE:
        hits = sorted(sid for sid, e in out.items() if old in e["text"])
        if hits:
            raise _stop(f"쪽지 5 §4 {line}행: 표 밖 자리({where})의 옛 글자가 문장 표 줄 {','.join(hits)} 에 있다 — 멈춘다")
    log = []
    for sid, old, new, line in SUBS:
        if sid not in out:
            raise _stop(f"쪽지 5 §4 {line}행: 문장 표에 {sid} 가 없다 — 멈춘다")
        out[sid]["text"] = _once(out[sid]["text"], old, new, f"{sid}(쪽지 5 §4 {line}행)")
        out[sid]["note5_line"] = line
        log.append({"id": sid, "note5_line": line, "new": new})
    for sid, line in REMOVED:
        if sid not in out:
            raise _stop(f"쪽지 5 §4 {line}행: 문장 표에 뺄 {sid} 가 없다 — 멈춘다")
        del out[sid]
    for sid, where, text, line in NEW:
        if sid in out:
            raise _stop(f"쪽지 5 §4 {line}행: 새 번호 {sid} 가 문장 표에 이미 있다 — 멈춘다")
        # 문장 표의 고정 문장(3절 MS 줄)과 같은 꼴 — 영어 문장을 «» 로 감싼다
        out[sid] = {"condition": f"쪽지 5 §4 {line}행 — {where}", "text": f"«{text}»", "source": f"쪽지 5 §4 {line}행",
                    "status": "쪽지 5", "section": 3, "note5_line": line}
    left = sorted(sid for sid, e in out.items() if GUARD.search(e["text"]))
    if left:
        raise _stop(f"쪽지 5 §4 50행: 바꾼 뒤에도 패널을 보정됐다고 부르는 꼴이 남은 줄 {','.join(left)} — 멈춘다")
    return out, {"amended": log, "removed": [s for s, _ in REMOVED], "added": [s for s, *_ in NEW]}


def ms22_text(m, k1, k2):
    """MS22 — [m] = U1 n_complete(제외 · 홀수 규칙 전 · composition.py 92행) · [k1] · [k2] = F2 둘째 부분(§4 69행 규칙).
    값이 없으면 그 자리를 그대로 두고 «못 채운 자리»로 돌려준다(조용히 비우지 않는다)."""
    t, left = MS22, []
    if m is None:
        left.append("MS22 [m] (U1.composition.n_complete)")
    else:
        t = _once(t, "[m]", str(int(m)), "MS22 [m]")
    if k1 is None or k2 is None:
        left += [f"MS22 {ph} (F2.{k})" for ph, k, v in (("[k1]", F2_K1, k1), ("[k2]", F2_K2, k2)) if v is None]
        return t, left
    k1, k2 = int(k1), int(k2)
    if k2 == 0:
        t = _once(t, ", and a further [k2] had started it,", "", "MS22 [k2] = 0 규칙")
    if k1 == 0:
        t = _once(t, "[k1] had finished", "none had finished", "MS22 [k1] = 0 규칙")
        if k2 >= 1:
            t = _once(t, "a further [k2]", "[k2]", "MS22 [k1] = 0 · [k2] ≥ 1 규칙")
    else:
        t = _once(t, "[k1]", str(k1), "MS22 [k1]")
    if k2 >= 1:
        t = _once(t, "[k2]", str(k2), "MS22 [k2]")
    return t, left


def ms23_text(gp):
    """MS23 — [met / not met] = U1 gp.calibration_shortfall(False → met · True → not met). 보정 기록이 아직 들지 않은 U1(ⓐ)이면
    못 채운 자리로 둔다(기록 없이 shortfall 을 «not met» 으로 읽지 않는다)."""
    gp = gp or {}
    if not (gp.get("checks") or {}).get("calibration_record"):
        return MS23, ["MS23 [met / not met] (U1 보정 기록 — ⓒ 실행 전)"]
    sf = gp.get("calibration_shortfall")
    if sf is False:
        return _once(MS23, "[met / not met]", "met", "MS23"), []
    if sf is True:
        return _once(MS23, "[met / not met]", "not met", "MS23"), []
    return MS23, ["MS23 [met / not met] (U1.gp.calibration_shortfall)"]


def _flatten(obj, prefix="", out=None):
    out = {} if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(v, f"{prefix}.{k}" if prefix else str(k), out)
    else:
        out[prefix] = obj
    return out


def f2_input(run_input, base_dir):
    """실행_입력 «F2»: {"path", "sha256"} — F2 둘째 부분의 값 파일(JSON). 없으면 given false(못 채운 자리로 센다).
    path 가 없거나 · 파일이 없거나 · 지문이 다르거나 · 값이 0 이상의 정수가 아니면 멈춘다(rc 2)."""
    f2 = run_input.get("F2")
    if f2 is None:
        return {"given": False, "values": {}, "missing": ["F2." + k for k in F2_KEYS],
                "why": "실행_입력에 F2 가 없다 — MS22 의 [k1] · [k2] 와 건넨 수 대조는 못 채운 자리로 센다(쪽지 5 §4 69행 · §5)"}
    if not isinstance(f2, dict) or not f2.get("path") or not f2.get("sha256"):
        raise _stop("실행_입력 F2 는 {\"path\": …, \"sha256\": …} 꼴이어야 한다(F2 둘째 부분의 값 파일 · 쪽지 5 §5)")
    p = pathlib.Path(f2["path"])
    if not p.is_absolute():
        p = pathlib.Path(base_dir) / p
    if not p.exists():
        raise _stop("F2 값 파일이 없다(실행_입력 F2.path)")
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got != f2["sha256"]:
        raise _stop("F2 값 파일의 지문이 실행_입력 F2.sha256 과 다르다 — 찍힌 판이 아닌 값으로는 돌지 않는다")
    try:
        flat = _flatten(json.loads(p.read_text(encoding="utf-8")))
    except ValueError:
        raise _stop("F2 값 파일이 JSON 이 아니다")
    vals, missing = {}, []
    for k in F2_KEYS:
        v = flat.get(k)
        if v is None:
            missing.append("F2." + k)
            continue
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise _stop(f"F2.{k} 는 0 이상의 정수여야 한다")
        vals[k] = v
    return {"given": True, "path": str(f2["path"]), "sha256": got, "values": vals, "missing": missing}


def check_f2(f2, comp, roster):
    """F2 값과 U1 이 맞는지 — 다르면 멈춘다(rc 2).
    건넨 수: 명부의 실제(real) 기호 가운데 not_issued 가 아닌 수 = F2 links_issued(F2 에 그 값이 있을 때).
    k1 + k2 ≤ 완료 평가자 수(MS22 «Of the [m] raters, …» — 두 수는 완료 평가자 가운데의 수 · §4 69행)."""
    issued = sum(1 for r in roster.values() if r.get("kind") == "real" and r.get("status") != NOT_ISSUED)
    out = {"roster_issued": issued}
    v = (f2 or {}).get("values") or {}
    if F2_ISSUED in v:
        if v[F2_ISSUED] != issued:
            raise _stop(f"명부에서 링크를 건넨 기호 수({issued})와 F2 {F2_ISSUED}({v[F2_ISSUED]})가 다르다 — 명부의 not_issued 를 바로잡는다")
        out["issued_check"] = "match"
    else:
        out["issued_check"] = "not_compared — F2 에 " + F2_ISSUED + " 가 없다"
    if F2_K1 in v and F2_K2 in v:
        if v[F2_K1] + v[F2_K2] > int(comp["n_complete"]):
            raise _stop(f"F2 의 k1 + k2({v[F2_K1] + v[F2_K2]})가 완료 평가자 수({comp['n_complete']})보다 크다 — MS22 의 두 수는 "
                        "완료 평가자 가운데의 수다(쪽지 5 §4 69행)")
    return out


def amendment_record(key_rows, rounds, out_dir):
    """U1.amendment_1117 — 바뀐 일정에서 쓰지 않는 자료가 판정 자료에 있는지 보이기만 한다(멈추지 않는다 · 쓰지 않는다)."""
    kind_of = {(r["rater"], r["bundle"]): r["kind"] for r in key_rows}
    kr, rr = {"retest": 0, "adjud": 0}, {"retest": 0, "adjud": 0}
    for r in key_rows:
        if r["kind"] in kr:
            kr[r["kind"]] += 1
    for x in rounds:
        k = kind_of.get((x["rater"], x["bundle"]))
        if k in rr:
            rr[k] += 1
    adj_list = (pathlib.Path(out_dir) / "ADJ" / "조정대상.txt").exists()
    warn = []
    if rr["retest"]:
        warn.append(f"채택된 재판정 회차 {rr['retest']}개 — 쓰지 않는다(S5 not done · 쪽지 5 §2 31행)")
    if rr["adjud"] or kr["adjud"]:
        warn.append(f"조정 열쇠 줄 {kr['adjud']} · 채택된 조정 회차 {rr['adjud']}개 — 쓰지 않는다(⑥ not done · §2 32행)")
    if adj_list:
        warn.append("같은 출력 폴더에 조정 목록(ADJ/조정대상.txt)이 있다 — 쪽지 5 §2 32행은 조정 목록을 만들지 않는다")
    return {"note": "F1a 추가 쪽지 5(2026-11-17) — 재판정 · 조정 · 되먹임 · 보정 2바퀴 없음", "note5_sha256": NOTE5_SHA256,
            "S5": S5_LABEL, "column_6": NOT_DONE, "d25_first": {"H1_S1_S3": list(D25_FIRST), "H2": list(D25_FIRST_H2)},
            "key_rows_kept": kr, "rounds_adopted_not_used": rr, "adjudication_list_in_out": adj_list, "warnings": warn,
            "key_rows_why": "재판정 40 단위는 묶음 폴더와 열쇠 표에 그대로 남는다(§2 31행 — 묶음을 다시 만들지 않는다)"}


def section(res, sents):
    """문장 출력의 «쪽지 5 고정 문장» 절 → (md 줄들, 못 채운 자리, json 기록). sents 는 amend_sentences 를 거친 사전."""
    u1 = res.get("U1") or {}
    comp = u1.get("composition") or {}
    vals = (u1.get("f2_input") or {}).get("values") or {}
    t22, l22 = ms22_text(comp.get("n_complete"), vals.get(F2_K1), vals.get(F2_K2))
    t23, l23 = ms23_text(u1.get("gp"))
    texts = {"MS19": sents["MS19"]["text"], "MS22": f"«{t22}»", "MS23": f"«{t23}»", "MS24": sents["MS24"]["text"], "S5": S5_LABEL}
    unfilled = sorted(l22 + l23)
    lines = ["## 쪽지 5 고정 문장(F1a 추가 쪽지 5 §2 · §4 — 2026-11-17 찍음)", ""]
    lines += [f"- note5 · {k}: {texts[k]}" for k in ("MS19", "MS22", "MS23", "MS24", "S5")]
    lines += ["- MS21 은 쓰지 않는다(쪽지 5 §4 63행 — 재판정을 하지 않는다 · 한계 절에는 MS24).",
              f"- 열 ⑥(조정 라벨): «{NOT_DONE}» — 모든 결과(쪽지 5 §2 32행 · 표_라벨칸.csv 의 c6_adjudicated 칸 · 결과 JSON 의 ⑥.not_done).",
              "- D25 뒤집힘 열: H1 · S1 · S3 = ② ③ ⑤(H1 의 ⑤ 는 해당 없음 → ② ③) · H2 = ② ③(쪽지 5 §2 32행).",
              "- 바꾼 표 줄: " + " · ".join(f"{sid}({line}행)" for sid, _o, _n, line in SUBS) + " · 뺀 줄 MS21 · 더한 줄 MS22 · MS23 · MS24.",
              "- 표 밖(원고 몫 — 분석 코드는 이 글을 내지 않는다 · 새 글자만): "
              + " · ".join(f"{where} → «{new}»({line}행)" for where, _o, new, line in OUTSIDE) + ".",
              f"- 못 채운 쪽지 5 자리: {', '.join(unfilled) if unfilled else '없음'}", ""]
    info = {"texts": texts, "unfilled": unfilled, "column_6": NOT_DONE, "S5": S5_LABEL, "note5_sha256": NOTE5_SHA256,
            "outside": [{"where": w, "new": n, "note5_line": ln} for w, _o, n, ln in OUTSIDE]}
    return lines, unfilled, info
