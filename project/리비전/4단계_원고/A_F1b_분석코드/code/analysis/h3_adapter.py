"""U5 개봉 어댑터(F1b · H1 · 11-18) — 봉인 출력(G `H3_봉인출력_기계.csv`)에 끝점 문항값 r1 · r2 · r3 를 붙여
분석 입력(D 꼴 `H3_봉인출력.csv` · 민감도 `H3_봉인출력_민감도.csv`)을 낸다.

근거: G `입력_규격.md` 2-1 «r1 · r2 · r3 는 이 파일에 없다 — U5 에서 개봉 어댑터가 video_key → Dataverse id → 목록의 파일 이름 →
라벨 CSV 줄로 붙인다(파일 이름 · 성별 코드는 그 어댑터 안에서만 쓰고 내보내지 않는다). 그 어댑터는 D 의 몫(F1b)이다.»

잇는 길(모두 이 함수 안에서만 — 출력 · 요약 · 오류 글에 파일 이름 · 라벨 값을 싣지 않는다)
  봉인 폴더: SEALED.json bundle_sha256 = sha256(MANIFEST.sha256 바이트) · MANIFEST 의 모든 줄(sha · 크기)이 지금 파일과 같다 ·
             testset.json 과 H3_봉인출력_기계.csv 가 MANIFEST 에 든다 · mode «SEALED»(G lib/seal.py seal()).
  testset.json 행 ↔ 기계 CSV 행: video_key 집합 · performer · condition · in_main · in_sens 가 같다 · file_id = video_key 의 «dv» 뒤 수.
  Dataverse 목록 넷(G 입력_규격 1-2 · 지문 고정): dataFile.id = file_id → filename · md5 · filesize(testset 과 같아야 한다).
  라벨 CSV: 목록 안 CSV 항목(영상 아닌 파일 둘 가운데 .csv 하나)과 md5 · 크기가 같아야 한다.
  라벨 대응(--label-map · 메인이 머리 줄을 보고 채움): 꼴 wide(영상 한 줄 · 평가자 칸 셋) 또는 long(영상 × 평가자 한 줄).

멈춤(rc) — 출력 파일을 하나도 쓰지 않는다
  2  지문 · 꼴(봉인 묶음 · MANIFEST · 목록 지문 · 라벨 CSV md5 · 대응 칸 이름 · 출력이 이미 있음)
  3  수 · 잇기(주 116/22 · 민감도 122/24 다름 · 라벨 줄 없음 · 겹침 · 평가자 수 3 아님 · 값이 {0, 0.5, 1} 밖 ·
     testset ↔ 기계 CSV ↔ 목록 어긋남 · 점수 없음인데 실패 0 · fail 값이 0/1 밖 · 주가 민감도 안에 있지 않음)
"""
import argparse
import csv
import hashlib
import json
import pathlib
import sys

from .io_tool import InputError, nfc, sha256_file

LISTING_NAMES = ["files_page00.json", "files_page01.json", "files_page02.json", "files_page03.json"]
# G 입력_규격 1-2(2026-11-14 잼) · F1a 코드 목록 `listing:` 줄 — 시험은 --listing-sha16 으로 덮는다(요약에 registered=false 로 남는다)
LISTING_SHA16 = ["4d3564215241e234", "c34321a337723420", "683fc3145c873700", "9949c39fcf216a0c"]
# 재설계서 v0.4 191행 · F1a ¶2.4 — 주 (나) 116편 · 22명 / 민감도 (가) 122편 · 24명
EXPECT_MAIN = (116, 22)
EXPECT_SENS = (122, 24)
MACHINE = "H3_봉인출력_기계.csv"
TESTSET = "testset.json"
OUT_MAIN = "H3_봉인출력.csv"
OUT_SENS = "H3_봉인출력_민감도.csv"
OUT_SUMMARY = "H3_어댑터_요약.json"
OUT_COLS = ["performer", "video_key", "r1", "r2", "r3", "score_ref", "score_dep", "fail_ref", "fail_dep", "condition",
            "in_main", "in_sens", "input_form"]
MACHINE_NEED = ["performer", "video_key", "condition", "view", "exercise", "in_main", "in_sens", "input_form",
                "score_ref", "score_dep", "fail_ref", "fail_dep"]
ALLOWED_VALUES = {0.0: "0", 0.5: "0.5", 1.0: "1"}


def _stop(msg, rc):
    raise InputError(msg, rc=rc)


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ 봉인 폴더
def check_sealed(root, expect_bundle=None):
    root = pathlib.Path(root)
    sp, mp = root / "SEALED.json", root / "MANIFEST.sha256"
    if not sp.is_file() or not mp.is_file():
        _stop("봉인 폴더에 SEALED.json · MANIFEST.sha256 이 없다", 2)
    sealed = json.loads(sp.read_text(encoding="utf-8"))
    body = mp.read_bytes()
    bundle = _sha_bytes(body)
    if sealed.get("bundle_sha256") != bundle:
        _stop("SEALED.json 의 bundle_sha256 이 MANIFEST.sha256 파일의 지문과 다르다", 2)
    if expect_bundle is not None and expect_bundle != bundle:
        _stop("봉인 묶음 지문이 --expect-sealed 와 다르다", 2)
    if sealed.get("mode") != "SEALED":
        _stop("SEALED.json mode 가 «SEALED» 가 아니다(test 모드 출력은 분석 입력이 아니다)", 2)
    lines = [ln for ln in body.decode("utf-8").splitlines() if ln.strip()]
    if sealed.get("n_files") != len(lines):
        _stop("SEALED.json n_files 가 MANIFEST 줄 수와 다르다", 2)
    want = {}
    for ln in lines:
        parts = ln.split("  ", 2)
        if len(parts) != 3 or len(parts[0]) != 64 or not parts[1].isdigit():
            _stop("MANIFEST 줄 꼴이 «sha256␠␠bytes␠␠상대경로» 가 아니다", 2)
        want[nfc(parts[2])] = (parts[0], int(parts[1]))
    bad = 0
    for rel, (sha, size) in want.items():
        p = root / rel
        if not p.is_file() or p.stat().st_size != size or sha256_file(p) != sha:
            bad += 1
    if bad:
        _stop(f"MANIFEST 와 지금 파일이 다른 줄 {bad}개 — 봉인 뒤 바뀌었거나 빠졌다", 2)
    for need in (TESTSET, MACHINE):
        if need not in want:
            _stop(f"{need} 가 MANIFEST 에 없다", 2)
    return {"bundle_sha256": bundle, "n_files": len(lines), "mode": sealed["mode"],
            "testset_sha256": want[TESTSET][0], "machine_sha256": want[MACHINE][0]}


def _int01(v, what):
    s = str(v).strip()
    if s in ("1", "True", "true"):
        return 1
    if s in ("0", "False", "false"):
        return 0
    _stop(f"{what} 값이 0/1 밖이다", 3)


def _score(v):
    s = str(v).strip()
    if s == "" or s.lower() in ("none", "nan"):
        return None
    try:
        return float(s)
    except ValueError:
        _stop("score 칸 값이 수가 아니다", 3)


def read_machine(root):
    with open(pathlib.Path(root) / MACHINE, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        head = [nfc(h).strip() for h in (rd.fieldnames or [])]
        miss = [c for c in MACHINE_NEED if c not in head]
        if miss:
            _stop(f"{MACHINE} 에 칸이 없다: {miss}", 2)
        rows = [{nfc(k).strip(): v for k, v in r.items()} for r in rd if any((x or "").strip() for x in r.values())]
    out = {}
    for r in rows:
        k = r["video_key"].strip()
        if k in out:
            _stop(f"{MACHINE} 에 같은 video_key 가 둘이다", 3)
        fr, fd = _int01(r["fail_ref"], "fail_ref"), _int01(r["fail_dep"], "fail_dep")
        sr, sd = _score(r["score_ref"]), _score(r["score_dep"])
        if (sr is None and not fr) or (sd is None and not fd):
            _stop("점수가 없는데 실패가 0 인 줄이 있다(봉인 실행 S6 규칙과 어긋남)", 3)
        out[k] = {"performer": r["performer"].strip(), "video_key": k, "condition": r["condition"].strip(),
                  "in_main": _int01(r["in_main"], "in_main"), "in_sens": _int01(r["in_sens"], "in_sens"),
                  "input_form": r["input_form"].strip(), "score_ref": sr, "score_dep": sd, "fail_ref": fr, "fail_dep": fd}
    return out


def read_testset(root):
    ts = json.loads((pathlib.Path(root) / TESTSET).read_text(encoding="utf-8"))
    rows = ts.get("rows") if isinstance(ts, dict) else None
    if not isinstance(rows, list):
        _stop("testset.json 에 rows 목록이 없다", 2)
    out = {}
    for r in rows:
        k = str(r["video_key"])
        if k in out:
            _stop("testset.json 에 같은 video_key 가 둘이다", 3)
        if k != "dv%d" % int(r["file_id"]):
            _stop("testset.json 의 video_key 와 file_id 가 어긋난다", 3)
        out[k] = r
    return out


def check_rows(machine, testset):
    if set(machine) != set(testset):
        _stop(f"testset.json 과 {MACHINE} 의 영상 집합이 다르다(기계에만 {len(set(machine) - set(testset))} · testset 에만 "
              f"{len(set(testset) - set(machine))})", 3)
    for k, m in machine.items():
        t = testset[k]
        for c in ("performer", "condition"):
            if str(t[c]) != m[c]:
                _stop(f"testset.json 과 {MACHINE} 의 {c} 가 어긋나는 줄이 있다", 3)
        for c in ("in_main", "in_sens"):
            if int(t[c]) != m[c]:
                _stop(f"testset.json 과 {MACHINE} 의 {c} 가 어긋나는 줄이 있다", 3)
        if m["in_main"] and not m["in_sens"]:
            _stop("주 갈래 영상이 민감도 갈래 밖에 있다", 3)


# ------------------------------------------------------------------ Dataverse 목록
def read_listing(paths, expect16):
    if len(paths) != len(expect16):
        _stop("목록 파일 수와 기대 지문 수가 다르다", 2)
    got16 = [sha256_file(p)[:16] for p in paths]
    if got16 != list(expect16):
        _stop("Dataverse 목록 지문이 기대(G 입력_규격 1-2)와 다르다", 2)
    by_id, csvs = {}, []
    for p in paths:
        js = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
        for d in js["data"]:
            f = d["dataFile"]
            fid = int(f["id"])
            if fid in by_id:
                _stop("목록에 같은 dataFile.id 가 둘이다", 2)
            by_id[fid] = {"filename": nfc(f["filename"]), "md5": f["md5"], "filesize": int(f["filesize"])}
            if nfc(f["filename"]).lower().endswith(".csv"):
                csvs.append(by_id[fid])
    return by_id, csvs, got16


def check_label_file(label_path, csvs):
    if len(csvs) != 1:
        _stop(f"목록 안 CSV 항목이 하나가 아니다({len(csvs)})", 2)
    p = pathlib.Path(label_path)
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != csvs[0]["md5"] or p.stat().st_size != csvs[0]["filesize"]:
        _stop("라벨 CSV 의 md5 · 크기가 Dataverse 목록의 CSV 항목과 다르다", 2)
    return {"md5_matches_listing": True, "sha256": sha256_file(p)}


# ------------------------------------------------------------------ 라벨
def _match_key(name, how):
    s = nfc(str(name)).strip().replace("\\", "/").rsplit("/", 1)[-1]
    if how == "exact":
        return s
    if how == "stem":
        return s.rsplit(".", 1)[0] if "." in s else s
    _stop("label-map match 는 exact · stem 가운데 하나", 2)


def _value(v, vmap):
    s = nfc(str(v)).strip()
    if vmap is not None:
        if s not in vmap:
            _stop("라벨 값이 label-map value_map 밖이다", 3)
        x = vmap[s]
    else:
        try:
            x = float(s)
        except ValueError:
            _stop("라벨 값이 수가 아니다(value_map 을 채운다)", 3)
    x = float(x)
    if x not in ALLOWED_VALUES:
        _stop("라벨 값이 {0, 0.5, 1} 밖이다", 3)
    return x


def read_labels(label_path, lmap):
    """대응 규칙대로 라벨 CSV 를 읽어 {맞춤 열쇠: [r1, r2, r3]} 를 낸다(값은 이 함수 밖으로 이름과 함께 나가지 않는다)."""
    layout = lmap.get("layout")
    how = lmap.get("match", "stem")
    fcol = lmap.get("file_column")
    vmap = lmap.get("value_map")
    if layout not in ("wide", "long") or not fcol:
        _stop("label-map 에 layout(wide · long) · file_column 이 없다", 2)
    with open(label_path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        head = [nfc(h).strip() for h in (rd.fieldnames or [])]
        rows = [{nfc(k).strip(): v for k, v in r.items() if k is not None} for r in rd]
    need = [fcol]
    if layout == "wide":
        rcols = lmap.get("rater_columns") or []
        if len(rcols) != 3:
            _stop("label-map wide 꼴은 rater_columns 셋", 2)
        need += rcols
    else:
        need += [lmap.get("rater_column"), lmap.get("value_column")]
        if lmap.get("item_column"):
            need.append(lmap["item_column"])
    miss = [c for c in need if c not in head]
    if miss or None in need:
        _stop(f"label-map 의 칸이 라벨 CSV 머리 줄에 없다({len(miss)}칸)", 2)
    out, n_read, dup = {}, 0, set()
    if layout == "wide":
        for r in rows:
            n_read += 1
            k = _match_key(r[fcol], how)
            if k in out:
                dup.add(k)   # 봉인 영상에 쓰일 때만 멈춘다(build)
            out[k] = [r[c] for c in rcols]
        return out, n_read, head, dup
    item_col, item_val = lmap.get("item_column"), lmap.get("item_value")
    order = lmap.get("rater_order")
    tmp = {}
    for r in rows:
        if item_col and nfc(r[item_col]).strip() != nfc(item_val).strip():
            continue
        n_read += 1
        k = _match_key(r[fcol], how)
        rater = nfc(r[lmap["rater_column"]]).strip()
        d = tmp.setdefault(k, {})
        if rater in d:
            dup.add(k)
        d[rater] = r[lmap["value_column"]]
    for k, d in tmp.items():
        ks = list(order) if order else sorted(d)
        if len(d) != 3 or sorted(ks) != sorted(d):
            out[k] = None   # 봉인 영상에 쓰일 때만 멈춘다(build)
            continue
        out[k] = [d[x] for x in ks]
    return out, n_read, head, dup


# ------------------------------------------------------------------ 짓기
def build(sealed_dir, listing_paths, label_path, label_map, out_dir, expect_sealed=None, listing_sha16=None,
          expect_main=EXPECT_MAIN, expect_sens=EXPECT_SENS):
    out_dir = pathlib.Path(out_dir)
    for n in (OUT_MAIN, OUT_SENS, OUT_SUMMARY):
        if (out_dir / n).exists():
            _stop(f"{n} 가 이미 있다 — 덮어쓰지 않는다", 2)
    exp16 = list(listing_sha16) if listing_sha16 else list(LISTING_SHA16)
    lmap = json.loads(pathlib.Path(label_map).read_text(encoding="utf-8"))
    seal = check_sealed(sealed_dir, expect_sealed)
    machine = read_machine(sealed_dir)
    testset = read_testset(sealed_dir)
    check_rows(machine, testset)
    by_id, csvs, got16 = read_listing(listing_paths, exp16)
    lab_fp = check_label_file(label_path, csvs)
    ts_list = (json.loads((pathlib.Path(sealed_dir) / TESTSET).read_text(encoding="utf-8")).get("listing_sha256") or {})
    if ts_list and sorted(v[:16] for v in ts_list.values()) != sorted(got16):
        _stop("testset.json 이 기록한 목록 지문과 지금 목록 지문이 다르다", 2)
    labels, n_label_rows, head, dup = read_labels(label_path, lmap)
    how = lmap.get("match", "stem")
    vmap = lmap.get("value_map")
    rows, used = [], set()
    for k in sorted(machine, key=lambda x: int(x[2:])):
        m, t = machine[k], testset[k]
        fid = int(t["file_id"])
        lst = by_id.get(fid)
        if lst is None:
            _stop("testset 의 file_id 가 Dataverse 목록에 없다", 3)
        if lst["md5"] != t["md5"] or lst["filesize"] != int(t["filesize"]):
            _stop("testset 의 md5 · 크기가 Dataverse 목록과 다르다", 3)
        mk = _match_key(lst["filename"], how)
        if mk not in labels:
            _stop("봉인 영상 가운데 라벨 CSV 에 줄이 없는 영상이 있다", 3)
        if mk in dup:
            _stop("봉인 영상의 라벨 줄이 라벨 CSV 에 둘 이상이다(겹침)", 3)
        if labels[mk] is None:
            _stop("봉인 영상의 평가자가 셋이 아니다(또는 rater_order 와 다르다)", 3)
        if mk in used:
            _stop("두 봉인 영상이 같은 라벨 줄에 맞춰진다(맞춤 규칙이 너무 넓다)", 3)
        used.add(mk)
        r = [_value(v, vmap) for v in labels[mk]]
        rows.append({"performer": m["performer"], "video_key": k, "r1": ALLOWED_VALUES[r[0]], "r2": ALLOWED_VALUES[r[1]],
                     "r3": ALLOWED_VALUES[r[2]],
                     "score_ref": "" if m["score_ref"] is None else repr(m["score_ref"]),
                     "score_dep": "" if m["score_dep"] is None else repr(m["score_dep"]),
                     "fail_ref": str(m["fail_ref"]), "fail_dep": str(m["fail_dep"]), "condition": m["condition"],
                     "in_main": str(m["in_main"]), "in_sens": str(m["in_sens"]), "input_form": m["input_form"]})
    main = [r for r in rows if r["in_main"] == "1"]
    sens = [r for r in rows if r["in_sens"] == "1"]
    got_main = (len(main), len({r["performer"] for r in main}))
    got_sens = (len(sens), len({r["performer"] for r in sens}))
    if got_main != tuple(expect_main):
        _stop(f"주 (나) 수 {got_main[0]}편 · {got_main[1]}명 — 기대 {expect_main[0]} · {expect_main[1]}", 3)
    if got_sens != tuple(expect_sens):
        _stop(f"민감도 (가) 수 {got_sens[0]}편 · {got_sens[1]}명 — 기대 {expect_sens[0]} · {expect_sens[1]}", 3)
    forms = sorted({r["input_form"] for r in rows})
    out_dir.mkdir(parents=True, exist_ok=True)
    shas = {}
    for name, rr in ((OUT_MAIN, main), (OUT_SENS, sens)):
        p = out_dir / name
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=OUT_COLS)
            w.writeheader()
            w.writerows(rr)
        shas[name] = sha256_file(p)
    summary = {"what": "U5 개봉 어댑터 요약(F1b H1) — 영상 이름 · 라벨 값 · 칸 이름 없음",
               "sealed": seal, "listing_sha16": got16, "listing_registered": exp16 == LISTING_SHA16,
               "label_csv": {**lab_fp, "rows_read": n_label_rows, "n_columns": len(head),
                             "label_map_sha256": sha256_file(label_map), "layout": lmap.get("layout"), "match": how,
                             "endpoint_item": lmap.get("endpoint_item")},
               "n_rows_sealed": len(rows), "n_label_rows_matched": len(used),
               "main": {"n": got_main[0], "K": got_main[1]}, "sensitivity": {"n": got_sens[0], "K": got_sens[1]},
               "expect_main": list(expect_main), "expect_sens": list(expect_sens),
               "expect_registered": tuple(expect_main) == EXPECT_MAIN and tuple(expect_sens) == EXPECT_SENS,
               "fail_ref_main": sum(int(r["fail_ref"]) for r in main), "fail_dep_main": sum(int(r["fail_dep"]) for r in main),
               "input_form": forms, "outputs_sha256": shas}
    (out_dir / OUT_SUMMARY).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(prog="analysis.h3_adapter", description="U5 개봉 어댑터 — 봉인 출력 + 라벨 → H3_봉인출력(.csv · _민감도.csv)")
    ap.add_argument("--sealed", required=True, help="봉인 실행 출력 폴더(SEALED.json · MANIFEST.sha256)")
    ap.add_argument("--expect-sealed", help="봉인 묶음 지문 64자(메인 기록 S7)")
    ap.add_argument("--listing-dir", required=True, help="files_page00~03.json 이 있는 폴더")
    ap.add_argument("--listing-sha16", nargs=4, help="시험 전용 — 목록 기대 지문 넷(실제 개봉에서는 주지 않는다)")
    ap.add_argument("--labels", required=True, help="MobiPhysio 라벨 CSV(목록 안 CSV 항목과 md5 같아야 함)")
    ap.add_argument("--label-map", required=True, help="대응 JSON(layout · file_column · match · rater_columns | rater_column · value_column …)")
    ap.add_argument("--out", required=True, help="분석 입력 폴더 <IN>")
    ap.add_argument("--expect-main", nargs=2, type=int, default=list(EXPECT_MAIN), help="시험 전용 — 주 갈래 n K")
    ap.add_argument("--expect-sens", nargs=2, type=int, default=list(EXPECT_SENS), help="시험 전용 — 민감도 갈래 n K")
    a = ap.parse_args(argv)
    lp = [str(pathlib.Path(a.listing_dir) / n) for n in LISTING_NAMES]
    try:
        s = build(a.sealed, lp, a.labels, a.label_map, a.out, a.expect_sealed, a.listing_sha16, tuple(a.expect_main), tuple(a.expect_sens))
    except InputError as e:
        print(f"멈춤 rc {e.rc}: {e}", file=sys.stderr)
        return e.rc
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as e:
        print(f"멈춤 rc 2: 입력 꼴 — {type(e).__name__}", file=sys.stderr)
        return 2
    print(f"H3 어댑터 끝 · 주 {s['main']['n']}편 {s['main']['K']}명 · 민감도 {s['sensitivity']['n']}편 {s['sensitivity']['K']}명 · "
          f"봉인 {s['sealed']['bundle_sha256'][:16]} · registered listing={s['listing_registered']} expect={s['expect_registered']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
