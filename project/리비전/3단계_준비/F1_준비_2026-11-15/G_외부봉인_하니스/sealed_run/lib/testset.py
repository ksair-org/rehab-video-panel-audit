# -*- coding: utf-8 -*-
"""시험 집합 목록 — 규칙 파일(담당 F 의 rules.json) + Dataverse 파일 목록(공개 · MD5) + 이미 본 표본의 파일 이름(이름만)으로 만든다.
라벨 CSV 는 읽지 않는다(브리프 (f)). 영상도 열지 않는다.

규칙(재설계서 v0.4 3-2 · rules.json 의 칸 — 행 번호는 설계서):
  바탕 = 운동 E01(규칙 1 · 189행) · 방향 F(규칙 2 · 190행) · 수행자 번호 ≤ expert_max_P(185 · 186행 — 점수 있는 영상은 모두 24 이하)
  주 (나) = 바탕 − 표본 수행자의 모든 영상(규칙 3 · 191행 · 116편 · 22명)
  민감도 (가) = 바탕 − 표본 영상만(191행 · 122편 · 24명)
  «점수 있는 영상만»(rules scored_only)은 라벨 CSV 를 읽지 않고 정한다: F0 집계(담당 F)가 이름 칸으로 센
  «목록에만 있는 번호 24 이하 영상 = 1편(E01 오른쪽)»(rules expected_counts.list_only_expert_videos · 196행 ⑤)이라
  E01 정면 · 번호 24 이하의 목록 128편 = 점수 있는 E01 정면 128편이다. 이 파일은 그 수(128)가 목록에서 다시 나오는지 단언한다.
  수 · 수행자 수 · 수행자당 편수 분포 · 조건 층이 rules 의 expected 와 다르면 멈춘다(count_mismatch_policy «stop»).
출력 행에는 성별 코드(G)와 파일 이름을 넣지 않는다 — 열쇠는 «dv» + Dataverse 파일 id.
"""
import collections
import glob
import hashlib
import json
import os
import re
import unicodedata


class Stop(Exception):
    def __init__(self, rc, msg):
        super().__init__(msg)
        self.rc = rc


def sha256_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def val(cell):
    return cell.get("값") if isinstance(cell, dict) else cell


def load_listing(paths):
    files, shas = [], {}
    for p in paths:
        d = json.load(open(p))
        if d.get("status") != "OK":
            raise Stop(2, f"Dataverse 목록 쪽이 OK 가 아니다: {os.path.basename(p)}")
        shas[os.path.basename(p)] = sha256_file(p)
        for x in d["data"]:
            df = x["dataFile"]
            files.append({"id": df["id"], "filename": df["filename"], "filesize": df["filesize"],
                          "md5": df.get("md5") or df.get("checksum", {}).get("value"),
                          "restricted": x.get("restricted"), "datasetVersionId": x.get("datasetVersionId")})
    return files, shas


def sample_names(sample_dir):
    """표본 폴더(하위 포함)의 *.mp4 파일 이름만 읽는다 — 영상을 열지 않고 이름을 찍지 않는다."""
    out = []
    for root, _dirs, fs in os.walk(sample_dir):
        for f in fs:
            if f.lower().endswith(".mp4"):
                out.append(unicodedata.normalize("NFC", f))
    return out


def size_counts(vals):
    c = collections.Counter(vals)
    return {str(k): c[k] for k in sorted(c, reverse=True)}


def build(rules_path, listing_paths, sample_dir=None, allow_count_mismatch=False):
    rules = json.load(open(rules_path))
    pat = re.compile(rules["name_pattern"]["regex"])
    pmax = int(val(rules["name_pattern"]["expert_max_P"]))
    ts = rules["test_set"]
    exE = int(str(val(ts["exercise"])).lstrip("E"))
    dirn = val(ts["direction"])
    files, shas = load_listing(listing_paths)
    parsed = []
    for f in files:
        m = pat.match(unicodedata.normalize("NFC", f["filename"]))
        if not m:
            continue
        E, P, A, V, G = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4), m.group(5)
        parsed.append({**f, "E": E, "P": P, "A": A, "V": V, "_name": unicodedata.normalize("NFC", f["filename"])})
    base = [r for r in parsed if r["E"] == exE and r["A"] == dirn and r["P"] <= pmax]
    exp_base = val(rules["expected_counts"]["list_E01_front"]).get("P<=24")
    exp_csv = val(rules["expected_counts"]["csv_scored_E01_by_direction"]).get(dirn)
    warn = []
    if len(base) != exp_base or len(base) != exp_csv:
        msg = f"바탕 집합 {len(base)}편 ≠ 기대(목록 {exp_base} · CSV 점수 {exp_csv})"
        if not allow_count_mismatch:
            raise Stop(11, msg)
        warn.append(msg)
    if any(r["restricted"] for r in base):
        raise Stop(11, "바탕 집합에 제한 파일이 있다")
    if any(not r["md5"] or len(r["md5"]) != 32 for r in base):
        raise Stop(11, "바탕 집합에 MD5 가 없는 파일이 있다")
    # 표본
    sp_rules = val(ts["sample"]["sample_participants"])
    names = sample_names(sample_dir) if sample_dir else None
    if names is None and sp_rules is None:
        raise Stop(12, "표본 정보가 없다 — --sample-dir 또는 rules.json test_set.sample.sample_participants")
    s_keys, sp_names = set(), set()
    if names is not None:
        exp_n = val(ts["sample"]["expected_count"])
        bad = 0
        for n in names:
            m = pat.match(n)
            if not m:
                bad += 1
                continue
            s_keys.add(n if n.lower().endswith(".mp4") else n + ".mp4")
            sp_names.add(int(m.group(2)))
        if len(names) != exp_n or bad:
            msg = f"표본 파일 {len(names)}개(이름 꼴 안 맞음 {bad}) ≠ 기대 {exp_n}"
            if not allow_count_mismatch:
                raise Stop(12, msg)
            warn.append(msg)
    if sp_rules is not None:
        sp = {int(x) for x in sp_rules}
        if names is not None and sp != sp_names:
            raise Stop(12, "rules.json 의 표본 수행자 번호가 표본 폴더 이름에서 뽑은 번호와 다르다(번호는 찍지 않는다)")
    else:
        sp = sp_names
    main = [r for r in base if r["P"] not in sp]
    sens = [r for r in base if r["_name"] not in s_keys] if names is not None else None
    if sens is None:
        raise Stop(12, "민감도 (가) 갈래는 표본 파일 이름이 있어야 만든다 — --sample-dir")
    codes = [c for c in rules["condition_codes"]["all"]]
    out_br = {}
    for bk, rows, rk in (("main", main, "main_branch"), ("sens", sens, "sensitivity_branch")):
        per = collections.Counter(r["P"] for r in rows)
        cond = {c: sum(1 for r in rows if r["V"] == c) for c in codes}
        info = {"이름": ts[rk]["이름"], "rule": ts[rk]["rule"], "n": len(rows), "K": len(per),
                "size_counts": size_counts(per.values()), "cond": cond}
        e = ts[rk]["expected"]
        chk = {"n": info["n"] == e["n"], "K": info["K"] == e["K"],
               "size_counts": info["size_counts"] == {k: v for k, v in sorted(e["size_counts"].items(), key=lambda kv: -int(kv[0]))},
               "cond": info["cond"] == e["cond"]}
        info["check"] = chk
        if not all(chk.values()):
            msg = f"{info['이름']} 갈래가 기대와 다르다: {[k for k, v in chk.items() if not v]}"
            if not allow_count_mismatch:
                raise Stop(13, msg)
            warn.append(msg)
        out_br[bk] = info
    main_ids = {r["id"] for r in main}
    sens_ids = {r["id"] for r in sens}
    if not main_ids <= sens_ids:
        raise Stop(13, "주 갈래가 민감도 갈래 안에 있지 않다(규칙 해석 오류)")
    rows = [{"video_key": "dv%d" % r["id"], "file_id": r["id"], "md5": r["md5"], "filesize": r["filesize"],
             "exercise": "E%02d" % r["E"], "performer": "P%02d" % r["P"], "view": r["A"], "condition": r["V"],
             "in_main": int(r["id"] in main_ids), "in_sens": int(r["id"] in sens_ids)}
            for r in sorted(sens, key=lambda x: x["id"])]
    vids = {r["datasetVersionId"] for r in base}
    return {"rules_path": os.path.abspath(rules_path), "rules_sha256": sha256_file(rules_path),
            "rules_version": rules.get("rules_version"), "listing_sha256": shas, "datasetVersionId": sorted(vids),
            "base_n": len(base), "branches": out_br, "n_rows": len(rows), "bytes_total": sum(r["filesize"] for r in rows),
            "sample_source": "rules.json(이름과 대조함)" if (sp_rules is not None and names is not None) else
                             ("rules.json" if sp_rules is not None else "표본 폴더의 파일 이름"),
            "warnings": warn, "rows": rows}


def main():
    import argparse
    ap = argparse.ArgumentParser(description="시험 집합 목록 만들기 — 수만 찍는다")
    ap.add_argument("--rules", required=True)
    ap.add_argument("--listing", nargs="+", required=True, help="files_page*.json 또는 그 폴더")
    ap.add_argument("--sample-dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-count-mismatch", action="store_true")
    a = ap.parse_args()
    paths = []
    for p in a.listing:
        paths += sorted(glob.glob(os.path.join(p, "files_page*.json"))) if os.path.isdir(p) else [p]
    try:
        r = build(a.rules, paths, a.sample_dir, a.allow_count_mismatch)
    except Stop as e:
        print("⛔", e)
        raise SystemExit(e.rc)
    json.dump(r, open(a.out, "w"), ensure_ascii=False, indent=1)
    print("바탕", r["base_n"], "· 주", r["branches"]["main"]["n"], "/", r["branches"]["main"]["K"], "명 · 민감도",
          r["branches"]["sens"]["n"], "/", r["branches"]["sens"]["K"], "명 · 받을 파일", r["n_rows"], "·",
          round(r["bytes_total"] / 1e9, 2), "GB · 경고", len(r["warnings"]))


if __name__ == "__main__":
    main()
