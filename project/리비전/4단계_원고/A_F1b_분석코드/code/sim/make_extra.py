"""F1b 모의 확장 — make_dataset 의 한 벌(같은 시드 → 같은 파일)에 U4 · U5 입력 자리 표를 더한다(모의 전용 · 실제 자료 아님).

  python -m sim.make_extra --out _모의/확장 [--cfg '{"items": {...}}'] [--h3 e1|e2|e3|xr|none] [--g-m pass|fail] [--no-s3]
더하는 것:
  WLU_파이프라인.csv(덮어씀) — 문항 E0a · E0b · E0c · E0d × 배포(mediapipe) · 참조(rtmpose) × 조건 main · F-a · F-b · F-c ·
                               칸 row_id · item_id · pipeline · condition · score · fail · threshold · flag(B 출력_규격 1절 꼴)
  WLU_S2_기준.csv(B 꼴 · condition · input_copy · baseline · extra_baseline · why — 네 조건 · 11-18)
  S3_브라우저.csv · S3_브라우저_영상.csv(B 출력_규격 2절 꼴 · row_id 자리 = vid)
  H3_봉인출력.csv(수행자 22명 × 5편 · 끝점 문항값 0 · 0.5 · 1 · 조건 층 여섯)
  실행_입력.json 의 g_m
점수 = 잠재 + 잡음(참조 0.7 · 배포 1.0) · 검출 실패 5% · 문턱 0.5 · flag = 점수 ≥ 문턱(1차 cv.py 의 «>=»).
"""
import argparse
import csv
import json
import pathlib

import numpy as np

from .make_dataset import Gen

COND_NOISE = {"main": 0.0, "F-a": 0.01, "F-b": 0.30, "F-c": 0.60}
H3_SPEC = {  # 참조 · 배포 점수의 잡음(작을수록 잘 가른다)과 배포 실패율
    "e1": {"ref": 0.35, "dep": 1.6, "fail_dep": 0.05},
    "e2": {"ref": 0.80, "dep": 0.80, "fail_dep": 0.0},
    "e3": {"ref": 0.80, "dep": 1.10, "fail_dep": 0.05},
    "xr": {"ref": 50.0, "dep": 50.0, "fail_dep": 0.0},
    "e1b": {"ref": 0.6, "dep": 0.6, "fail_dep": 0.35},   # 짝 규칙(실패 = 짝 손해)으로는 Δ > 0 · 완전 사례로는 Δ ≈ 0 → E1b · D26 inconclusive
}


def add_adjudication(out, g, n_units=40, seed=7):
    """조정 묶음(bundle_kind = adjud · adjud_of_row = 본 판정 줄) — 앞 n_units 본 판정 단위를 평가자마다 다시 판정(모의: 새 지각 잡음)."""
    import csv as _csv
    from .make_dataset import _h, _iso
    rng = np.random.default_rng(seed)
    kp = next(iter(sorted(out.glob("열쇠_*.csv"))))
    with open(kp, encoding="utf-8") as fh:
        rd = list(_csv.DictReader(fh))
    cols = list(rd[0].keys()) + ["bundle_kind", "adjud_of_row"]
    codes = sorted({r["rater"] for r in rd if r["rater"] != g.test_code and r["rater"] not in g.withdrawn})
    main_idx = [i for i, r in enumerate(g.rows) if r["bundle"] == "main"][:n_units]
    R, _ = g.rate_all(codes, rng=rng)
    used = {r["video_id"] for r in rd}
    adoption = json.loads((out / "서버" / "adoption.json").read_text(encoding="utf-8"))
    for j, code in enumerate(codes):
        recs = {}
        for seq, i in enumerate(main_idx, 1):
            while True:
                vid = str(int(rng.integers(10_000_000, 100_000_000)))
                if vid not in used:
                    used.add(vid)
                    break
            row = g.rows[i]
            rd.append({"rater": code, "package_id": _h(f"adj|{code}")[:12], "bundle": "b99", "bundle_title": "조정", "seq": seq,
                       "video_id": vid, "copy_version": 1, "row_id": row["row_id"] + "~adj", "video_path": f"/FAKE/{row['row_id']}.mp4",
                       "exercise": row["exercise"], "stratum": row["stratum"], "label": "incorrect" if row["orig"] else "correct",
                       "is_retest": False, "retest_of_row": "", "source_sha256": row["source_sha256"], "dup_group_size": 1,
                       "bundle_kind": "adjud", "adjud_of_row": row["row_id"]})
            recs[f"{vid}@v1"] = g.record(i, j, R, rng, vid, "b99", seq, 25, 9 * 3600 + seq * 90)
        rnd = {"schema": "rater-round/0.1", "rater": code, "kind": "real", "bundle": "b99", "title": "조정", "attempt": 1,
               "started_at_server": _iso(25, 8 * 3600), "ended": True, "ended_at_server": _iso(25, 18 * 3600),
               "last_saved_at_server": _iso(25, 18 * 3600), "n_total": len(main_idx), "n_finished": len(recs), "dwell_ms": 0, "break_ms": 0,
               "ai_confirm": True, "bundle_meta": {"ai_confirm": True}, "records": recs}
        d = out / "서버" / "rounds" / code / "b99"
        d.mkdir(parents=True, exist_ok=True)
        (d / "a1.json").write_text(json.dumps(rnd, ensure_ascii=False, indent=0), encoding="utf-8")
        adoption[f"{code}|b99|1"] = {"status": "adopted", "reason": "", "t_server": _iso(25, 19 * 3600)}
    (out / "서버" / "adoption.json").write_text(json.dumps(adoption, ensure_ascii=False, indent=0), encoding="utf-8")
    with open(kp, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rd:
            w.writerow({k: r.get(k, "") for k in cols})


def force_b2(out, g, share=0.30):
    """D08 갈래 모의: E0b «뚜렷함» 을 단위 잠재로만 정한다(잠재 위 share 몫 = 모든 평가자가 뚜렷함 · 그 밖의 «뚜렷함» 은 «약간»).
    «약간 이상» 이분(주 문턱)은 지각 잡음 그대로라 낮고 · «뚜렷함만» 이분(2차 문턱)은 거의 다 일치한다 — 두 단 관문 B2 를 지나게."""
    import csv as _csv
    lat = np.asarray(g.lat["E0b"])
    knee = [i for i, r in enumerate(g.rows) if r["exercise"] == "knee"]
    cut = float(np.quantile(lat[knee], 1 - share))
    rid_i = {r["row_id"]: i for i, r in enumerate(g.rows)}
    kp = next(iter(sorted(out.glob("열쇠_*.csv"))))
    with open(kp, encoding="utf-8") as fh:
        keymap = {(r["rater"], r["video_id"]): r["row_id"].split("~")[0] for r in _csv.DictReader(fh)}
    n = 0
    for f in sorted((out / "서버" / "rounds").glob("*/*/a*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for rec in d.get("records", {}).values():
            it = (rec.get("items") or {}).get("E0b")
            if not it or it.get("grade") in (None, "na"):
                continue
            i = rid_i[keymap[(d["rater"], rec["video_id"])]]
            it["grade"] = "marked" if lat[i] > cut else ("slight" if it["grade"] == "marked" else it["grade"])
            n += 1
        f.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding="utf-8")
    return n


S2_BASELINE_SIM = [("main", "study_copy", "", "", "first baseline - this study's copy (synthetic)"),
                   ("F-a", "reencoded_study_copy", "main", "", "registered: first baseline vs F-a (synthetic)"),
                   ("F-b", "derived_from_study_copy_F-a_encoding", "F-a", "", "same encoding as F-a (synthetic)"),
                   ("F-c", "masked_copy_F-a_encoding", "F-a", "", "descriptive only (synthetic)")]


def write_s2_baseline(out, rows=None):
    with open(pathlib.Path(out) / "WLU_S2_기준.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["condition", "input_copy", "baseline", "extra_baseline", "why"])
        for r in (rows or S2_BASELINE_SIM):
            w.writerow(r)


def write_extra(out, cfg=None, h3="e3", g_m="fail", s3=True, seed=99, adjud=40, b2=False, pipe_noise=None):
    out = pathlib.Path(out)
    g = Gen(cfg or {})
    g.write(out)
    if b2:
        force_b2(out, g)
    if adjud:
        add_adjudication(out, g, adjud)
    rng = np.random.default_rng(seed)
    rows = g.rows
    lat = g.lat
    # WLU_파이프라인.csv
    items = {"arm": ["E0a", "E0c"], "knee": ["E0a", "E0b", "E0d"]}
    flags_main = {}
    with open(out / "WLU_파이프라인.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["row_id", "item_id", "pipeline", "condition", "score", "fail", "threshold", "flag"])
        for i, r in enumerate(rows):
            for it in items[r["exercise"]]:
                for pl, noise in (("mediapipe", 1.0), ("rtmpose", 0.7)):
                    base = lat[it][i] + noise * (pipe_noise or {}).get(it, 1.0) * rng.standard_normal()
                    fail_main = rng.random() < 0.05
                    for cond, cn in COND_NOISE.items():
                        fail = fail_main if cond in ("main", "F-a") else (fail_main or rng.random() < 0.02)
                        sc = base + cn * rng.standard_normal()
                        thr = 0.5
                        flag = int(sc >= thr)
                        if cond == "main":
                            flags_main[(r["row_id"], it, pl)] = (None if fail else flag, None if fail else sc)
                        w.writerow([r["row_id"], it, pl, cond, "" if fail else f"{sc:.6f}", int(fail), f"{thr:.6f}", "" if fail else flag])
    # WLU_S2_기준.csv(11-18 · 어긋남 N-13) — B 의 표와 같은 칸 · 네 조건은 B 의 실제 규칙과 같은 기준(덧기준 없음)
    write_s2_baseline(out)
    if s3:
        with open(out / "S3_브라우저.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["vid", "item_id", "verdict_py", "verdict_js", "feat_py", "feat_js", "tol", "frames_total", "frames_done", "fail"])
            for i, r in enumerate(rows):
                for it in [x for x in items[r["exercise"]] if x in ("E0a", "E0b")]:
                    fl, sc = flags_main[(r["row_id"], it, "mediapipe")]
                    if fl is None:
                        w.writerow([r["row_id"], it, "", "", "", "", "", 300, 0, 1])
                        continue
                    w.writerow([r["row_id"], it, fl, fl, f"{sc:.12f}", f"{sc + 1e-13:.12f}", "1e-06", 300, 300, 0])
        with open(out / "S3_브라우저_영상.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["vid", "opened", "app_gate", "app_verdict", "frames_total", "frames_done"])
            for i, r in enumerate(rows):
                fl, _ = flags_main[(r["row_id"], "E0a", "mediapipe")]
                gate = 0 if (fl is None or i % 50 == 7) else 1
                w.writerow([r["row_id"], 1, gate, "" if gate == 0 else fl, 300, 300 if gate else 280])
    if h3 != "none":
        sp = H3_SPEC[h3]
        conds = ["FL", "ML", "LL", "LJ", "HJ", "O"]
        with open(out / "H3_봉인출력.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["performer", "video_key", "r1", "r2", "r3", "score_ref", "score_dep", "fail_ref", "fail_dep", "condition"])
            n = 0
            for pf in range(22):
                u = 0.3 * rng.standard_normal()
                for k in range(5):
                    n += 1
                    z = u + rng.standard_normal()
                    rr = []
                    for _ in range(3):
                        x = z + 0.5 * rng.standard_normal()
                        rr.append(0.0 if x > 0.9 else (0.5 if x > 0.2 else 1.0))
                    defect = z                                  # 클수록 결손
                    s_ref = defect + sp["ref"] * rng.standard_normal()
                    s_dep = defect + sp["dep"] * rng.standard_normal()
                    fr = rng.random() < 0.02
                    fd = rng.random() < sp["fail_dep"]
                    w.writerow([f"p{pf + 1:02d}", f"x{n:03d}", rr[0], rr[1], rr[2], "" if fr else f"{s_ref:.6f}", "" if fd else f"{s_dep:.6f}",
                                int(fr), int(fd), conds[n % 6]])
    ri = json.loads((out / "실행_입력.json").read_text(encoding="utf-8"))
    ri["g_m"] = {"pass": g_m == "pass"}
    (out / "실행_입력.json").write_text(json.dumps(ri, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cfg", default="{}")
    ap.add_argument("--h3", default="e3", choices=sorted(H3_SPEC) + ["none"])
    ap.add_argument("--g-m", dest="g_m", default="fail", choices=["pass", "fail"])
    ap.add_argument("--no-s3", action="store_true")
    ap.add_argument("--adjud", type=int, default=40, help="조정 묶음 단위 수(0 = 조정 회차 없음)")
    ap.add_argument("--b2", action="store_true", help="D08 갈래 모의 — E0b «뚜렷함» 을 단위 잠재로만(force_b2)")
    ap.add_argument("--pipe-noise", dest="pipe_noise", default="{}", help="문항별 파이프라인 잡음 배수 JSON(D27 S1x 갈래 모의) — 예 '{\"E0b\": 4}'")
    a = ap.parse_args(argv)
    write_extra(a.out, json.loads(a.cfg), a.h3, a.g_m, not a.no_s3, adjud=a.adjud, b2=a.b2, pipe_noise=json.loads(a.pipe_noise))
    print(f"모의 확장 → {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
