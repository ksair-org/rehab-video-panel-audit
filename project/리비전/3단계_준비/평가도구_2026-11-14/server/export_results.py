#!/usr/bin/env python3
"""분석자용 내보내기 — 서버 상태 파일을 로컬 판 «결과_*.json · .csv» 와 같은 꼴로 쓴다.

  python3 server/export_results.py --pkg-root <묶음 폴더> --data <서버 쓰기 폴더> --tool dist/평가도구_v0.2_서버.html --out <결과 폴더> [--rater P01 ...]

app.js buildResults · buildCsv 를 그대로 옮겼다(칸 이름 · 차례 · CSV 머리 · BOM 같음 — 시험이 둘을 맞대 본다).
다른 점: storage_mode = "server", exported_at = 이 스크립트를 돌린 서버 시각, 기록마다 attempt · t_server_* 칸, 꼭대기에 adopted_rounds.
채택된 회차만 낸다(real 링크만 · 추가 요구 5 G-6). 함께 회차_대장_*.csv(모든 회차 · 판정 값 없음)와 채택 기록 사본,
동의기록_*.csv(약정서 동의 — 기호 · 서버 시각 · 약정서 글 지문 · 고른 동의 둘 · 11-15), 보정기록_*.jsonl(보정 관문 기록 사본 — 있을 때만).
회차 대장의 gate 칸 = 지금 회차 행의 묶음 문 — skipped(1바퀴 통과로 쓰지 않은 2바퀴)는 빠진 묶음이 아니다.
이 스크립트는 분석자(개봉 뒤)만 돌린다 — 교수님 진행 화면은 판정 값을 보이지 않는다. 지금은 합성 자료로만 돌린다.
"""
import argparse
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from rater_server import embedded_json, iso  # noqa: E402

RESULT_SCHEMA = "rater-results/0.1"
SERVER_SYNC = {"status": "server", "service": None, "reason": "서버 판 — 영상 파일을 이 컴퓨터에 받지 않습니다"}


def build_results(m, p, build, rubric, config, tool_check, for_bundle=None, now=None):
    records = []
    for b in m["bundles"]:
        for vid in b["videos"]:
            r = p["records"].get(f"{vid}@v{m['videos'][vid]['copy_version']}")
            if r:
                records.append(r)
    tc = tool_check or {}
    return {
        "schema": RESULT_SCHEMA,
        "exported_at": now or iso(),
        "export_for_bundle": for_bundle,
        "rater": m["rater"],
        "package_id": m["package_id"],
        "tool": {"version": build.get("tool_version"), "sha256_in_manifest": tc.get("expected"), "sha256_measured": tc.get("measured"),
                 "match": tc.get("match"), "note": tc.get("note") or None},
        "rubric": {"id": rubric.get("rubric_id"), "version": rubric.get("version"), "sha256": build.get("rubric_sha256"), "sha256_in_manifest": m.get("rubric_sha256")},
        "config": {"sha256": build.get("config_sha256"), "values": config},
        "storage_mode": "server",
        "sync_check": SERVER_SYNC,
        "break_ms_total": p.get("break_ms_total") or 0,
        "bundles": [{"bundle": b["id"], "title": b["title"], "n_videos": len(b["videos"]), **(p["bundles"].get(b["id"]) or {})} for b in m["bundles"]],
        "records": records,
    }


def csv_escape(v):
    if v is None:
        return ""
    if v is True:
        s = "true"
    elif v is False:
        s = "false"
    else:
        s = str(v)
    return '"' + s.replace('"', '""') + '"' if any(c in s for c in '",\n') else s


def build_csv(res, rubric):
    ids = [it["id"] for it in rubric["items"]]
    head = ["rater", "bundle", "seq", "video_id", "copy_version", "exercise", "status", "view", "judgeability", "items_asked"]
    for i in ids:
        head += [f"{i}_grade", f"{i}_reason"]
    head += ["overall", "overall_reason", "face_flag", "started_at", "finished_at", "dwell_ms", "break_ms", "full_plays_started", "full_plays_completed", "frame_moves", "n_edits",
             "net_how", "net_load_ms", "net_start_wait_ms", "net_stalls", "net_stall_ms", "net_errors"]   # 받는 시간 · 끊김(추가 요구 15 Y-4 · 분석 보조)
    rows = [",".join(head)]
    for r in res["records"]:
        row = [res["rater"], r.get("bundle"), r.get("seq"), r.get("video_id"), r.get("copy_version"), r.get("exercise"), r.get("status"), r.get("view"), r.get("judgeability"), r.get("items_asked")]
        for i in ids:
            a = (r.get("items") or {}).get(i) or (r.get("band") or {}).get(i) or {}
            row += [a.get("grade"), a.get("reason")]
        ov = r.get("overall") or {}
        row += [ov.get("value") if r.get("overall") else None, ov.get("reason") if r.get("overall") else None, r.get("face_flag"), r.get("started_at"), r.get("finished_at"),
                r.get("dwell_ms"), r.get("break_ms"), r.get("full_plays_started"), r.get("full_plays_completed"), r.get("frame_moves"), len(r.get("edits") or [])]
        nt = r.get("net") or {}
        row += [nt.get("how"), nt.get("load_ms"), nt.get("start_wait_ms"), nt.get("stalls"), nt.get("stall_ms"), nt.get("errors")]
        rows.append(",".join(csv_escape(x) for x in row))
    return "﻿" + "\n".join(rows) + "\n"


LEDGER_COLS = ["rater", "kind", "bundle", "title", "attempt", "current", "started_at_server", "last_saved_at_server", "started_seoul", "last_saved_seoul",
               "n_finished", "n_total", "ended", "ended_at_server", "dwell_ms", "ai_confirm", "status", "reason", "recommended", "last_seen_date",
               "gate"]   # gate = 지금 회차 행의 묶음 문(내보낸 때 · 보정 관문 포함) — skipped = 1바퀴 통과로 쓰지 않은 2바퀴(빠진 묶음이 아니다 · 11-15 검수 H3)
# 동의 기록(11-15 «시작전» 동의) — 평가자 · 약정서 판마다 한 줄(이름 · IP 없음). current = 지금 묶음의 약정서 글과 같은 지문 · fixture = 시험이 미리 쓴 기록 표시
CONSENT_COLS = ["rater", "kind", "t_server", "t_server_seoul", "agreement_sha256", "agreement_made_from", "agreement_made_from_sha256", "required",
                "publish_record", "acknowledge_name", "current", "fixture", "bad_file"]
# 조정 묶음(11-15 14:2x «도구에 조정 묶음» · 재설계서 4-9) — 실제 링크의 조정 답을 물은 문항마다 한 줄. 처음 답(결과_* · 회차 파일)과 따로 낸다(08 «처음 답은 그대로 남습니다»)
ADJ_COLS = ["rater", "kind", "seq", "video_id", "copy_version", "exercise", "item", "answer", "reason", "status", "face_flag", "started_at", "finished_at",
            "t_server_first_saved", "t_server_finished", "dwell_ms", "break_ms", "full_plays_started", "full_plays_completed", "frame_moves", "n_edits",
            "list_sha256", "exported_at_server", "ai_confirm"]


def adj_rows(store, rubric, raters=None):
    """조정 답 — (CSV 줄 목록, JSON 기록 목록). 실제 링크만 · 물은 문항(서버가 목록에서 적은 targets)마다 한 줄 · 답 수는 싣지 않는다(목록 파일 지문만)"""
    ov_id = (rubric.get("overall") or {}).get("id")
    rows, recs_out = [], []
    for rater in sorted(store.raters):
        if (raters and rater not in raters) or store.kind(rater) != "real":
            continue
        adj = store.load_state(rater).get("adj") or {}
        prog = adj.get("progress") or {}
        recs = prog.get("records") or {}
        if not recs:
            continue
        pb = (prog.get("bundles") or {}).get("adj") or {}
        for k, r in sorted(recs.items(), key=lambda kv: (kv[1].get("seq") or 0, kv[0])):
            recs_out.append(dict(r, rater=rater))
            for iid in r.get("targets") or []:
                if iid == ov_id:
                    a = r.get("overall") or {}
                    ans, why = a.get("value"), a.get("reason")
                else:
                    a = (r.get("items") or {}).get(iid) or (r.get("band") or {}).get(iid) or {}
                    ans, why = a.get("grade"), a.get("reason")
                rows.append([rater, store.kind(rater), r.get("seq"), r.get("video_id"), r.get("copy_version"), r.get("exercise"), iid, ans, why, r.get("status"),
                             r.get("face_flag"), r.get("started_at"), r.get("finished_at"), r.get("t_server_first_saved"), r.get("t_server_finished"), r.get("dwell_ms"),
                             r.get("break_ms"), r.get("full_plays_started"), r.get("full_plays_completed"), r.get("frame_moves"), len(r.get("edits") or []),
                             r.get("list_sha256") or adj.get("list_sha256"), pb.get("server_exported_at"), pb.get("ai_confirm")])
    return rows, recs_out


def main(argv=None):
    """채택된 회차만 낸다(real 링크만). 채택 0 → rc 2 · 한 (기호 · 묶음)에 채택 둘 이상 → rc 3(아무것도 내지 않는다)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--pkg-root", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rater", nargs="*")
    ap.add_argument("--key", help="열쇠 표 json(묶음 밖 · 분석자만) — 주면 평가자별 재판정 실제 간격 표를 함께 낸다(추가 요구 18 Z-3)")
    ap.add_argument("--adj-dir", default=None, help="조정 목록 폴더(서버와 같은 값 · 기본 <--data>/adjudication)")
    a = ap.parse_args(argv)
    from rater_server import Store, seoul  # noqa: E402
    ns = argparse.Namespace(pkg_root=a.pkg_root, data=a.data, tool=a.tool, adj_dir=a.adj_dir)
    store = Store(ns)
    html = pathlib.Path(a.tool).read_text(encoding="utf-8")
    build, rubric, config = embedded_json(html, "build-info"), embedded_json(html, "rubric-data"), embedded_json(html, "config-data")
    rows = store.ledger()
    adopted = [r for r in rows if r["kind"] == "real" and r["status"] == "adopted" and (not a.rater or r["rater"] in a.rater)]
    per = {}
    for r in adopted:
        per.setdefault((r["rater"], r["bundle"]), []).append(r["attempt"])
    dup = {k: v for k, v in per.items() if len(v) > 1}
    if dup:
        print("한 (기호 · 묶음)에 채택이 둘 이상 — 내지 않는다: " + " · ".join(f"{k[0]}/{k[1]} 회차 {v}" for k, v in sorted(dup.items())), file=sys.stderr)
        return 3
    if not adopted:
        print("채택된 회차 없음 — 내지 않는다", file=sys.stderr)
        return 2
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    n = 0
    gaps = []
    key = json.loads(pathlib.Path(a.key).read_text(encoding="utf-8")) if a.key else None
    for rater in sorted({r["rater"] for r in adopted}):
        m = store.raters[rater]["manifest"]
        st = store.load_state(rater)
        recs, bmeta, rounds = {}, {}, {}
        for (rr, bid), atts in per.items():
            if rr != rater:
                continue
            rd = store.load_round(rater, bid, atts[0])
            for k, v in rd["records"].items():
                v = dict(v)
                v["attempt"] = atts[0]
                recs[k] = v
            bm = dict(rd.get("bundle_meta") or {})
            bm.update({"attempt": atts[0], "started_at_server": rd.get("started_at_server"), "ended_at_server": rd.get("ended_at_server"),
                       "last_saved_at_server": rd.get("last_saved_at_server"), "adopted": True})
            bmeta[bid] = bm
            rounds[bid] = atts[0]
        prog = {"records": recs, "bundles": bmeta, "break_ms_total": sum(int(v.get("break_ms") or 0) for v in recs.values())}
        res = build_results(m, prog, build, rubric, config, st.get("tool_check"))
        res["bundles"] = [b for b in res["bundles"] if b["bundle"] in rounds]
        res["adopted_rounds"] = {bid: n_ for bid, n_ in sorted(rounds.items())}
        if key:   # 열쇠 표를 준 때만(분석자 쪽) — 기록마다 재판정 표시 · 본 판정 번호(묶음 · 평가자 화면에는 없다 · 추가 요구 18 Z-3)
            kr = {x["video_id"]: x for x in key.get("rows", []) if x.get("rater") == rater}
            by_row = {x["row_id"]: x["video_id"] for x in kr.values()}
            for rec in res["records"]:
                x = kr.get(rec.get("video_id")) or {}
                rec["is_retest"] = bool(x.get("is_retest"))
                rec["retest_of_video_id"] = by_row.get(x.get("retest_of_row")) if x.get("is_retest") else None
        base = f"결과_{rater}_채택_{stamp}"
        (out / f"{base}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / f"{base}.csv").write_text(build_csv(res, rubric), encoding="utf-8")
        n += 1
        if key:
            rows_k = [x for x in key.get("rows", []) if x.get("rater") == rater]
            main_of = {x["row_id"]: x for x in rows_k if not x.get("is_retest")}
            for x in rows_k:
                if not x.get("is_retest"):
                    continue
                mrow = main_of.get(x.get("retest_of_row"))
                rv = recs.get(f"{x['video_id']}@v{x['copy_version']}") or {}
                mv = recs.get(f"{mrow['video_id']}@v{mrow['copy_version']}") if mrow else None
                t1 = rv.get("t_server_finished")
                t0 = (mv or {}).get("t_server_finished")
                g = None
                if t0 and t1:
                    g = round((dt.datetime.fromisoformat(t1.replace("Z", "+00:00")) - dt.datetime.fromisoformat(t0.replace("Z", "+00:00"))).total_seconds() / 3600, 2)
                rule = next((b.get("open_rule") or {} for b in m["bundles"] if b["id"] == x.get("bundle")), {})
                gaps.append([rater, mrow and mrow["video_id"], x["video_id"], t0, t1, g, mrow is not None and mrow.get("source_sha256") == x.get("source_sha256"),
                             rule.get("after_prev_export_days"), rule.get("window_days")])
    with open(out / f"회차_대장_{stamp}.csv", "w", encoding="utf-8-sig", newline="") as f:
        import csv
        w = csv.writer(f)
        w.writerow(LEDGER_COLS)
        for r in rows:
            r = dict(r, started_seoul=seoul(r.get("started_at_server")), last_saved_seoul=seoul(r.get("last_saved_at_server")))
            w.writerow(["" if r.get(c) is None else r.get(c) for c in LEDGER_COLS])
    if key:
        import csv
        with open(out / f"재판정_간격_{stamp}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["rater", "main_video_id", "retest_video_id", "main_t_server_finished", "retest_t_server_finished", "gap_hours", "same_source", "open_days", "window_days"])
            w.writerows([["" if c is None else c for c in g] for g in gaps])
        done = [g[5] for g in gaps if g[5] is not None]
        print(f"재판정 간격 {len(done)}/{len(gaps)}편 잼" + (f" · 가장 짧은 {min(done)}시간 · 가장 긴 {max(done)}시간" if done else ""))
    lg = pathlib.Path(a.data) / "adoption_log.jsonl"
    if lg.exists():
        (out / f"채택기록_{stamp}.jsonl").write_bytes(lg.read_bytes())
    cg = pathlib.Path(a.data) / "log" / "_calib_gate.jsonl"   # 보정 관문 기록(운영자 파일이 바뀐 것을 서버가 처음 본 때마다 한 줄 · 11-15 검수 H3) — 사본
    if cg.exists():
        (out / f"보정기록_{stamp}.jsonl").write_bytes(cg.read_bytes())
    cons = [c for c in store.consent_records() if not a.rater or c.get("rater") in a.rater]
    import csv
    with open(out / f"동의기록_{stamp}.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CONSENT_COLS)
        for c in cons:
            c = dict(c, t_server_seoul=seoul(c.get("t_server")))
            w.writerow(["" if c.get(k) is None else c.get(k) for k in CONSENT_COLS])
    arows, arecs = adj_rows(store, rubric, a.rater)
    if arecs:   # 조정 기록이 있을 때만 — 처음 답과 따로(결과_* 에는 섞지 않는다)
        with open(out / f"조정결과_{stamp}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(ADJ_COLS)
            w.writerows([["" if c is None else ("true" if c is True else "false" if c is False else c) for c in r] for r in arows])
        (out / f"조정결과_{stamp}.json").write_text(json.dumps({"schema": "rater-adj-results/0.1", "exported_at": iso(), "records": arecs}, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
    print(f"채택 회차 {len(adopted)}개 · 평가자 {n}명 · 동의 기록 {len(cons)}건 · 조정 {len(arecs)}편 {len(arows)}물음 → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
