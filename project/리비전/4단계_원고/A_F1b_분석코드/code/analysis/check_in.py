"""개봉 입력 꼴 점검(F1b H4 · 11-18) — U1 앞에서 <IN> · 판정 폴더가 맞는지 **수 · 열쇠 · 지문만** 본다. 판정 값 · 라벨 값을 읽지 않는다.
그리고 U1 뒤 닫는 셈 대조(런북 5-7 · 메인 결정 ② 11-18): U1 n_complete ↔ 닫는 셈 m_ledger.

  python -m analysis.check_in in --in <IN> --data <EXP> [--report <json>]
  python -m analysis.check_in ledger --u1 <OUTa>/U1/결과.json --count <닫는때_셈_*.json>

`in` 이 보는 것(판정 파일은 이름 수 · 지문만 — 열지 않는다)
  있어야 할 파일 · 열쇠 표 하나 · 영상표 212줄(row_id 칸만) · 원라벨표 row_id 집합 = 영상표(row_id 칸만 — 라벨 칸은 읽지 않는다) ·
  열쇠 표 row_id ⊆ 영상표 · 열쇠 표 rater ⊆ 명부 · 명부 꼴(io.read_roster) · real 기호 = P01–P12 · 실행_입력 열쇠 · F2 · gate_delta ·
  calibration_record(있으면) 지문 · WLU_파이프라인 조건 ↔ WLU_S2_기준.csv(stages.read_s2_baseline) · S3 vid → row_id 잇기 ·
  H3 두 파일(있으면 · 116 · 122줄과 in_main · in_sens 칸 — 없으면 «U5 전») · 판정 폴더 꼴(rounds/ 또는 결과_*.json) · 파일 수 · 지문.
rc 0 = 모두 맞음 · rc 2 = 하나라도 어긋남(까닭 낱말을 모두 찍는다) — `ledger` 는 rc 0 같음 · rc 8 다름(멈춘다).
"""
import argparse
import json
import pathlib
import sys
import types

from . import f1b
from . import io_tool as io
from .io_tool import InputError, nfc, sha256_file

NEED = ["영상표.csv", "원라벨표.csv", "평가자_명부.csv", "실행_입력.json", "WLU_파이프라인.csv", "WLU_S2_기준.csv",
        "S3_브라우저.csv", "S3_브라우저_영상.csv"]
RUN_INPUT_NEED = ["f1_doc_sha256", "f1_next_block_hash", "f2_doc_sha256", "f2_next_block_hash", "g_m", "m4_check", "coauthor_n"]
EXPECT_VIDEOS = 212                                   # F1a ¶2.1 · 재설계서 v0.4 — WLU 212편(1차와 같은 집합)
EXPECT_RATERS = ["P%02d" % i for i in range(1, 13)]    # 쪽지 5 §2 34행 — P01–P12(건네지 않은 기호는 not_issued)
EXPECT_H3 = {"H3_봉인출력.csv": ("in_main", 116), "H3_봉인출력_민감도.csv": ("in_sens", 122)}
LEDGER_RC = 8


def _ids(path, col, log, what):
    rows = io.read_csv_columns(path, [col], (), log, what)
    return [nfc(r.get(col, "")).strip() for r in rows]


def _fp_file(ri, key, base, out, problems, need):
    v = ri.get(key)
    if v is None:
        if need:
            problems.append(f"실행_입력에 {key} 가 없다")
        out[key] = "없음"
        return
    if key == "calibration_record" and isinstance(v, dict) and v.get("record_sha256") and not v.get("path"):
        out[key] = "path 없음 — record_sha256 만(f1b.calibration_record_check 와 같음)"
        return
    if not isinstance(v, dict) or not v.get("path") or not v.get("sha256" if key != "calibration_record" else "record_sha256"):
        problems.append(f"실행_입력 {key} 꼴이 {{path, sha256}} 가 아니다")
        out[key] = "꼴 어긋남"
        return
    p = pathlib.Path(v["path"])
    if not p.is_absolute():
        p = base / p
    want = v["sha256"] if key != "calibration_record" else v["record_sha256"]
    if not p.is_file():
        problems.append(f"{key} 파일이 없다")
        out[key] = "파일 없음"
    elif sha256_file(p) != want:
        problems.append(f"{key} 파일 지문이 실행_입력과 다르다")
        out[key] = "지문 다름"
    else:
        out[key] = "지문 같음 " + want[:16]


def check_in(inp, data, expect_videos=EXPECT_VIDEOS, expect_raters=EXPECT_RATERS, s2_baseline=None, rowmap=None):
    base = pathlib.Path(inp)
    problems, rep, log = [], {}, {}
    missing = [n for n in NEED if not (base / n).is_file()]
    keys = sorted(base.glob("열쇠_*.csv"))
    if len(keys) != 1:
        problems.append(f"열쇠 표(열쇠_*.csv)가 하나가 아니다({len(keys)})")
    if missing:
        problems.append(f"<IN> 에 없는 파일 {len(missing)}: {', '.join(missing)}")
    rep["files_missing"] = missing
    have = lambda n: (base / n).is_file()
    vids = []
    if have("영상표.csv"):
        vids = _ids(base / "영상표.csv", "row_id", log, "videos")
        try:
            io.read_video_table(base / "영상표.csv", log, stage_allows_orig=False)     # U1 과 같은 읽기(봉인 칸은 버린다)
        except InputError as e:
            problems.append(f"영상표: {e}")
        lack = [c for c in io.VIDEO_ALLOWED if c not in (log.get("video_table") or {}).get("read", [])]
        rep["videos"] = {"rows": len(vids), "unique": len(set(vids)), "columns_missing": lack}
        if lack:
            problems.append(f"영상표에 없는 칸: {', '.join(lack)}")
        if len(vids) != expect_videos or len(set(vids)) != len(vids):
            problems.append(f"영상표가 {expect_videos}줄 · row_id 겹침 없음이 아니다({len(vids)}줄 · 다른 값 {len(set(vids))})")
    vset = set(vids)
    if have("원라벨표.csv"):
        oids = _ids(base / "원라벨표.csv", "row_id", log, "orig")          # row_id 칸만 — orig_label 칸은 읽지 않는다
        rep["orig_rows"] = len(oids)
        if set(oids) != vset or len(oids) != len(set(oids)):
            problems.append(f"원라벨표 row_id 가 영상표와 같지 않다(영상표에만 {len(vset - set(oids))} · 원라벨표에만 {len(set(oids) - vset)})")
    roster = {}
    if have("평가자_명부.csv"):
        try:
            roster = io.read_roster(base / "평가자_명부.csv", log)
        except InputError as e:
            problems.append(f"명부: {e}")
        real = sorted(k for k, v in roster.items() if v["kind"] == "real")
        st = {}
        for k in real:
            st[roster[k]["status"]] = st.get(roster[k]["status"], 0) + 1
        rep["roster"] = {"real": len(real), "test": len(roster) - len(real), "status_counts": st,
                         "exclude_reason_counts": {r: sum(1 for k in real if roster[k]["exclude_reason"] == r)
                                                   for r in sorted({roster[k]["exclude_reason"] for k in real} - {""})}}
        if real != list(expect_raters):
            problems.append(f"명부 real 기호가 {expect_raters[0]}–{expect_raters[-1]} {len(expect_raters)}개와 다르다({len(real)}개)")
    if len(keys) == 1:
        kr = io.read_csv_columns(keys[0], io.KEY_ALLOWED, io.KEY_FORBIDDEN, log, "key")
        try:
            io.read_key_table(keys[0], {})            # U1 과 같은 읽기 — 묶음 제목 꼴(io_tool 87행) · (기호, 영상 번호) 겹침
        except InputError as e:
            problems.append(f"열쇠 표: {e}")
        # 재판정 · 조정 줄의 row_id 는 «w001~rt» 꼴 — 단위는 retest_of_row · adjud_of_row(D 입력_규격 64행)
        krid = {nfc(r.get("retest_of_row") or r.get("adjud_of_row") or r.get("row_id", "")).strip() for r in kr} - {""}
        kra = {nfc(r.get("rater", "")).strip() for r in kr}
        rep["key"] = {"rows": len(kr), "raters": len(kra), "row_ids": len(krid), "dropped_forbidden": len(log["key"]["dropped_forbidden"])}
        if vset and not krid <= vset:
            problems.append(f"열쇠 표 row_id 가운데 영상표에 없는 것 {len(krid - vset)}")
        if roster and not kra <= set(roster):
            problems.append(f"열쇠 표 rater 가운데 명부에 없는 것 {len(kra - set(roster))}")
    if have("실행_입력.json"):
        try:
            ri = json.loads((base / "실행_입력.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            ri = None
            problems.append("실행_입력.json 이 JSON 이 아니다")
        if ri is not None:
            miss = [k for k in RUN_INPUT_NEED if k not in ri]
            if miss:
                problems.append(f"실행_입력에 없는 열쇠: {', '.join(miss)}")
            if not isinstance(ri.get("g_m"), dict) or not isinstance(ri.get("g_m", {}).get("pass"), bool):
                problems.append("실행_입력 g_m 이 {\"pass\": true|false} 가 아니다")
            fp = {}
            _fp_file(ri, "F2", base, fp, problems, need=True)
            _fp_file(ri, "gate_delta", base, fp, problems, need=True)
            _fp_file(ri, "calibration_record", base, fp, problems, need=False)   # ⓒ 에서 더한다 — ⓐ 앞에는 없어도 된다
            rep["run_input"] = {"keys": len(ri), "missing": miss, "files": fp}
    if have("WLU_파이프라인.csv"):
        conds = sorted(set(_ids(base / "WLU_파이프라인.csv", "condition", log, "pipeline")) - {""})
        rep["pipeline_conditions"] = len(conds)
        ctx = types.SimpleNamespace(a=types.SimpleNamespace(s2_baseline=str(s2_baseline or base / "WLU_S2_기준.csv")), log=log)
        try:
            from .stages import read_s2_baseline
            tab, sha = read_s2_baseline(ctx, conds)
            rep["s2_baseline"] = {"conditions": len(tab), "sha16": sha[:16]}
        except InputError as e:
            problems.append(f"S2 기준 표: {e}")
    rm = io.read_rowmap(rowmap, log) if rowmap else None
    for n in ("S3_브라우저.csv", "S3_브라우저_영상.csv"):
        if have(n):
            rows = io.read_csv_columns(base / n, ["vid", "row_id"], (), log, n)
            if rows and "row_id" in rows[0]:
                rids = {nfc(r["row_id"]).strip() for r in rows}
            elif rm is not None:
                lost = {nfc(r["vid"]).strip() for r in rows} - set(rm)
                if lost:
                    problems.append(f"{n} 의 vid 가운데 --rowmap 에 없는 것 {len(lost)}")
                rids = {rm.get(nfc(r["vid"]).strip()) for r in rows} - {None}
            else:
                rids = {nfc(r["vid"]).strip() for r in rows}
            out_of = len(rids - vset) if vset else 0
            rep[n] = {"rows": len(rows), "row_ids": len(rids), "not_in_videos": out_of}
            if out_of:
                problems.append(f"{n} 의 영상 {out_of}편이 영상표 row_id 에 잇히지 않는다(row_id 칸 · --rowmap)")
    h3 = {}
    for n, (flag, want) in EXPECT_H3.items():
        if not have(n):
            h3[n] = "없음(U5 개봉 전이면 정상 — analysis.h3_adapter 가 낸다)"
            continue
        rows = io.read_csv_columns(base / n, ["video_key", "performer", flag], (), log, n)   # 수 · 갈래 칸만
        if rows and flag not in rows[0]:
            problems.append(f"{n} 에 {flag} 칸이 없다 — analysis.h3_adapter 출력이 아니다")
        bad = sum(1 for r in rows if r.get(flag, "").strip() != "1")
        h3[n] = {"rows": len(rows), "performers": len({r["performer"] for r in rows}), "flag_not_1": bad}
        if len(rows) != want or bad:
            problems.append(f"{n} 가 {want}줄 · {flag} 모두 1 이 아니다({len(rows)}줄 · 1 아님 {bad})")
    rep["h3"] = h3
    dp = pathlib.Path(data) if data else base / "서버"
    if not dp.is_dir():
        problems.append("판정 폴더가 없다(--data)")
    else:
        rounds = (dp / "rounds").is_dir()
        export = any(nfc(f.name).startswith("결과_") and f.suffix == ".json" for f in dp.iterdir())
        if not (rounds or export):
            problems.append("판정 폴더가 서버 쓰기 폴더(rounds/)도 내보내기 폴더(결과_*.json)도 아니다")
        fp = f1b.judgment_fingerprint(dp)               # 바이트 지문만 — 파일을 풀지 않는다
        rep["judgments"] = {"form": "server" if rounds else ("export" if export else "?"), "files": fp["files"],
                            "sha16": (fp["sha256"] or "")[:16], "sha256": fp["sha256"]}
        if fp["files"] == 0:
            problems.append("판정 폴더에 파일이 없다")
    rep["expect"] = {"videos": expect_videos, "raters": len(expect_raters),
                     "registered": expect_videos == EXPECT_VIDEOS and list(expect_raters) == EXPECT_RATERS}
    rep["problems"] = problems
    return (0 if not problems else 2), rep


def ledger(u1_path, count_path):
    u1 = json.loads(pathlib.Path(u1_path).read_text(encoding="utf-8"))
    cc = json.loads(pathlib.Path(count_path).read_text(encoding="utf-8"))
    n = (u1.get("composition") or {}).get("n_complete")
    m = cc.get("m_ledger")
    if not isinstance(n, int) or not isinstance(m, int):
        raise InputError("U1 composition.n_complete 또는 닫는 셈 m_ledger 가 정수가 아니다")
    return {"n_complete": n, "m_ledger": m, "same": n == m, "u1_sha16": sha256_file(u1_path)[:16], "count_sha16": sha256_file(count_path)[:16]}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="analysis.check_in")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("in", help="U1 앞 — <IN> · 판정 폴더 꼴(수 · 열쇠 · 지문)")
    a1.add_argument("--in", dest="inp", required=True)
    a1.add_argument("--data", help="판정 폴더(내보내기 <EXP> · 기본 <IN>/서버)")
    a1.add_argument("--s2-baseline", dest="s2_baseline")
    a1.add_argument("--rowmap")
    a1.add_argument("--report", help="점검 결과 JSON(수 · 지문만)")
    a1.add_argument("--expect-videos", type=int, default=EXPECT_VIDEOS, help="시험 전용")
    a1.add_argument("--expect-raters", type=int, default=len(EXPECT_RATERS), help="시험 전용 — P01 부터 N 개")
    a2 = sub.add_parser("ledger", help="U1 뒤 — U1 n_complete ↔ 닫는 셈 m_ledger(런북 5-7)")
    a2.add_argument("--u1", required=True)
    a2.add_argument("--count", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "ledger":
        try:
            r = ledger(a.u1, a.count)
        except (InputError, OSError, json.JSONDecodeError) as e:
            print(f"멈춤 rc 2: {type(e).__name__} {e if isinstance(e, InputError) else ''}", file=sys.stderr)
            return 2
        if r["same"]:
            print(f"ledger 같음 · n_complete {r['n_complete']} = m_ledger {r['m_ledger']} · U1 {r['u1_sha16']} · 셈 {r['count_sha16']}")
            return 0
        print(f"ledger 다름 — 멈춘다 · n_complete {r['n_complete']} ≠ m_ledger {r['m_ledger']} · U1 을 다시 돌리지 않고 분석 입력을 고치지 "
              f"않는다 · 대장(서버) 기준으로 까닭을 수로 센다(런북 5-7 (가)–(다)) · U1 {r['u1_sha16']} · 셈 {r['count_sha16']}", file=sys.stderr)
        return LEDGER_RC
    raters = ["P%02d" % i for i in range(1, a.expect_raters + 1)]
    try:
        rc, rep = check_in(a.inp, a.data, a.expect_videos, raters, a.s2_baseline, a.rowmap)
    except (InputError, OSError) as e:
        print(f"멈춤 rc 2: {type(e).__name__} {e if isinstance(e, InputError) else ''}", file=sys.stderr)
        return 2
    if a.report:
        pathlib.Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    j = rep.get("judgments", {})
    print(f"check-in rc {rc} · 영상 {rep.get('videos', {}).get('rows')} · 명부 real {rep.get('roster', {}).get('real')} · "
          f"판정 {j.get('form')} 파일 {j.get('files')} 지문 {j.get('sha16')} · 어긋남 {len(rep['problems'])} · registered={rep['expect']['registered']}")
    for p in rep["problems"]:
        print("  - " + p)
    return rc


if __name__ == "__main__":
    sys.exit(main())
