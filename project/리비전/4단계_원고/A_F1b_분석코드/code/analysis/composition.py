"""패널 구성(U1) — 완료 · 철회 · 제외 · 홀수 규칙 · G-P(7-1 502 · 4-1 269 · 271 · 4-2 276).

원 라벨 · α 를 보지 않는다(U1 은 판정 내용 없이 «누가 끝냈나»만 센다).

«완료»(4-1 271) = 보정 1바퀴 이상(채택된 cal1 회차가 끝남) + 본 판정 188편 전부(설정 complete_rule · 모호 M-25).
철회(명부 status=withdrawn) = 어떤 분석에도 쓰지 않고 수만.
링크를 건네지 않음(명부 status=not_issued · F1b 쪽지 5 §2 34행) = 미완 활성 · 철회에 세지 않고 n_not_issued 로만(회차가 있으면 io_tool 이 멈춘다).
제외(명부 exclude_reason) = 주 분석에서 빼고 넣은 판을 민감도로. 사유는 U2 전에 적힌 것만 — 회차 파일의
«판정에 AI 도구를 쓰지 않았다» 칸(ai_confirm)이 비어 있는데 명부에 사유가 없으면 멈춘다(rc 5 · 사유를 먼저 적게).
홀수 규칙(4-1 269) = 주 분석 패널이 짝수면 F1a 시드(부록 A-2.10) 순서의 첫 사람을 뺀다. 제외를 먼저 하나(설정 exclusion_before_counting · 모호 M-30).
"""
from .codes import CAL_KINDS, MAIN
from .consensus import odd_panel
from .io_tool import InputError
from .note5 import NOT_ISSUED


def rater_status(rounds, key_rows, roster, cfg):
    """평가자마다 보정 · 본 판정 진행(건수만)."""
    main_rows = {}
    for r in key_rows:
        if r["kind"] == MAIN:
            main_rows.setdefault(r["rater"], set()).add(r["video_id"])
    kind_of_bundle = {}
    for r in key_rows:
        kind_of_bundle[(r["rater"], r["bundle"])] = r["kind"]
    rule = cfg.get("complete_rule")
    out = {}
    raters = sorted(set(roster) | {r["rater"] for r in rounds} | set(main_rows))
    for rt in raters:
        ro = roster.get(rt)
        if ro is None:
            raise InputError("판정 자료나 열쇠 표에 명부에 없는 기호가 있다")
        if ro["kind"] != "real":
            continue
        st = {"status": ro["status"], "exclude_reason": ro["exclude_reason"], "late_joiner": ro["late_joiner"],
              "d1_overlap": ro["d1_overlap"], "cal_rounds_ended": 0, "main_expected": len(main_rows.get(rt, ())),
              "main_done": 0, "main_flagged": 0, "main_bundles": 0, "main_bundles_ai_unchecked": 0}
        latest = {}
        for rd in rounds:
            if rd["rater"] != rt:
                continue
            kb = kind_of_bundle.get((rt, rd["bundle"]))
            if kb in CAL_KINDS and rd["ended"]:
                st["cal_rounds_ended"] += 1
            if kb == MAIN:
                st["main_bundles"] += 1
                if not rd["ai_confirm"]:
                    st["main_bundles_ai_unchecked"] += 1
                for rec in rd["records"]:
                    vid = rec.get("video_id")
                    if vid not in main_rows.get(rt, ()):
                        continue
                    v = int(rec.get("copy_version") or 1)
                    if rec.get("status") in ("done", "flagged"):
                        cur = latest.get(vid)
                        # 같은 영상의 판이 여럿이면 «done 가운데 가장 높은 판», done 이 없으면 신고
                        if cur is None or (rec.get("status") == "done" and (cur[1] != "done" or v > cur[0])):
                            latest[vid] = (v, rec.get("status"))
        st["main_done"] = sum(1 for v in latest.values() if v[1] == "done")
        st["main_flagged"] = sum(1 for v in latest.values() if v[1] == "flagged")
        n_need = int(cfg.k["complete_main_videos"])
        covered = st["main_done"] + (st["main_flagged"] if rule == "done_or_flagged" else 0)
        st["main_complete"] = st["main_expected"] == n_need and covered >= n_need
        st["main_expected_matches_188"] = st["main_expected"] == n_need
        st["complete"] = st["status"] == "active" and st["cal_rounds_ended"] >= 1 and st["main_complete"]
        out[rt] = st
    return out


def compose(status, f1_seed, cfg, coauthor_n=0):
    """주 분석 패널 · 민감도 패널들 · G-P 의 «완료 5명» 칸."""
    unchecked = [r for r, s in status.items() if s["complete"] and s["main_bundles_ai_unchecked"] > 0 and not s["exclude_reason"]]
    if unchecked:
        raise InputError(f"«AI 도구를 쓰지 않았다» 칸이 빈 본 판정 묶음이 있는데 명부에 제외 사유가 없다 — 평가자 {len(unchecked)}명 · "
                         "U2 전에 명부 exclude_reason(no_ai_confirm 등)을 적은 뒤 다시 돌린다(4-1 271)", rc=5)
    complete = sorted(r for r, s in status.items() if s["complete"])
    withdrawn = sorted(r for r, s in status.items() if s["status"] == "withdrawn")
    excluded = sorted(r for r in complete if status[r]["exclude_reason"])
    incomplete_active = sorted(r for r, s in status.items() if s["status"] == "active" and not s["complete"])
    # F1b · 쪽지 5 §2 34행: 링크를 건네지 않은 기호(명부 status not_issued)는 미완 활성에도 철회에도 들지 않고 따로 센다
    not_issued = sorted(r for r, s in status.items() if s["status"] == NOT_ISSUED)
    before = bool(cfg.get("exclusion_before_counting"))
    usable = [r for r in complete if r not in excluded]
    count_base = usable if before else complete
    min_n = int(cfg.k["min_complete_raters"])
    gp_count_ok = len(count_base) >= min_n
    if before:
        main, dropped = odd_panel(usable, f1_seed)
    else:
        kept, dropped = odd_panel(complete, f1_seed)
        main = [r for r in kept if r not in excluded]
        if dropped is not None and dropped in excluded:
            dropped = None
    comp = {
        "n_complete": len(complete), "n_withdrawn": len(withdrawn), "n_excluded": len(excluded),
        "n_incomplete_active": len(incomplete_active), "n_main": len(main), "dropped_for_odd": dropped,
        "main": main, "complete": complete, "excluded": excluded,
        "exclusion_reasons": sorted({status[r]["exclude_reason"] for r in excluded}),
        "gp_count_basis": "after_exclusion" if before else "complete", "gp_count_ok": gp_count_ok,
        "scenario_P0": not gp_count_ok,
        "late_joiners": sum(1 for r in complete if status[r]["late_joiner"]),
        "main_expected_not_188": sum(1 for r in complete if not status[r]["main_expected_matches_188"]),
        "coauthor_n": int(coauthor_n),
        "n_not_issued": len(not_issued), "not_issued": not_issued,
    }
    # 민감도 패널(이름 → 평가자 목록)
    sens = {}
    if dropped is not None:
        sens["even_all_complete"] = sorted(main + [dropped])
    if excluded:
        sens["with_excluded"] = sorted(set(main) | set(excluded))
    d1 = [r for r in main if status[r]["d1_overlap"]]
    if d1:
        sens["without_d1_overlap"] = sorted(r for r in main if r not in d1)
    comp["sensitivity_panels"] = sens
    return comp


def gate_gp(comp, run_input):
    """G-P(7-1 502): 완료 5명 이상 + 보정 기록 + M4 사후 점검(양성 대조와 함께 · 출력 지문)."""
    m4 = run_input.get("m4_check") or {}
    cal = run_input.get("calibration_record") or {}
    checks = {
        "complete_ge_5": comp["gp_count_ok"],
        "calibration_record": bool(cal.get("record_sha256")),
        "m4_output_sha256": bool(m4.get("output_sha256")),
        "m4_positive_control_caught": m4.get("positive_control_caught") is True,
        "m4_output_zero": m4.get("pass") is True,
    }
    if not checks["complete_ge_5"]:
        state = "P0"
    elif not (checks["m4_output_sha256"] and checks["m4_positive_control_caught"]):
        state = "stop_m4_unverified"
    elif not checks["m4_output_zero"]:
        state = "stop_m4_nonzero"
    elif not checks["calibration_record"]:
        state = "stop_no_calibration_record"
    else:
        state = "pass"
    return {"state": state, "checks": checks, "calibration_passed_round": cal.get("passed_round"),
            "calibration_shortfall": cal.get("passed_round") in (None, "", 0)}
