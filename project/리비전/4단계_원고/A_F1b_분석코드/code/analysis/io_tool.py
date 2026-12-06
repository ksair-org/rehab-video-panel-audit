"""입력 읽기 — 입력_규격.md 의 꼴 그대로. 두 길(서버 쓰기 폴더 · 내보내기 폴더)이 같은 정규 표를 낸다.

지키는 것
- 열쇠 표의 video_path · label · stratum · package_id 는 칸 이름으로 버린다(값을 담지 않는다).
- 영상 표의 orig_label · stratum · label 칸은 U3 전에는 읽지 않는다.
- real 이고 «채택»된 회차만 쓴다 · 한 (기호 · 묶음)에 채택이 둘이면 멈춘다(rc 3 — export_results.py 와 같은 규칙).
- 읽은 칸 · 버린 칸 · 버린 회차 수를 `점검` 사전에 남긴다(영상 번호 · 라벨 없이 건수만).
"""
import csv
import json
import pathlib
import re
import unicodedata

import numpy as np

from .codes import (BAND_ITEMS, BAND_ORDER, CAL_KINDS, GRADES, MAIN, MISSING, NA_ITEM, NA_VIDEO, NEG, POS, RETEST, ADJUD)
from .panel import Panel

KEY_ALLOWED = ["rater", "bundle", "bundle_title", "bundle_kind", "seq", "video_id", "copy_version", "row_id",
               "exercise", "is_retest", "retest_of_row", "adjud_of_row", "source_sha256", "dup_group_size"]
KEY_FORBIDDEN = ["video_path", "label", "stratum", "package_id"]
VIDEO_ALLOWED = ["row_id", "exercise", "session_coarse", "session_fine", "occl_joint_cover", "occl_headless_ratio", "occl_ref_item"]
VIDEO_SEALED = ["orig_label", "stratum", "label"]
REC_KEY_RE = re.compile(r"^(.+)@v(\d+)$")
TITLE_KIND = [(re.compile(r"^연습 1바퀴$"), "cal1"), (re.compile(r"^연습 2바퀴$"), "cal2"), (re.compile(r"^묶음 \d+$"), MAIN),
              (re.compile(r"^조정"), ADJUD)]


class InputError(RuntimeError):
    def __init__(self, msg, rc=2):
        super().__init__(msg)
        self.rc = rc


def nfc(s):
    return unicodedata.normalize("NFC", str(s))


def _truthy(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "1", "yes")


def read_csv_columns(path, allowed, forbidden=(), log=None, what=""):
    """CSV 를 칸 이름으로 걸러 읽는다 — 허용 칸만 사전에 담는다."""
    path = pathlib.Path(path)
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.reader(f)
        head = [nfc(h).strip() for h in next(rd)]
        keep = [(i, h) for i, h in enumerate(head) if h in allowed]
        dropped = [h for h in head if h not in allowed]
        rows = []
        for r in rd:
            if not any(x.strip() for x in r):
                continue
            rows.append({h: (r[i] if i < len(r) else "") for i, h in keep})
    if log is not None:
        log[what] = {"file_sha256": sha256_file(path), "read": [h for _, h in keep], "dropped": dropped,
                     "dropped_forbidden": [h for h in dropped if h in forbidden], "rows": len(rows)}
    return rows


def sha256_file(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ 열쇠 표
def bundle_kind(row):
    if row.get("bundle_kind"):
        k = row["bundle_kind"].strip()
        if k not in ("cal1", "cal2", MAIN, RETEST, ADJUD):
            raise InputError(f"열쇠 표 bundle_kind 값이 규격 밖: {k}")
        return k
    if _truthy(row.get("is_retest", "")):
        return RETEST
    t = nfc(row.get("bundle_title", "")).strip()
    for rx, k in TITLE_KIND:
        if rx.search(t):
            return k
    raise InputError("열쇠 표 bundle_title 글자가 규격(«연습 1바퀴» · «연습 2바퀴» · «묶음 N») 밖이다 — 어댑터를 고칠 때까지 멈춘다")


def read_key_table(path, log):
    path = pathlib.Path(path)
    if path.suffix.lower() == ".json":
        d = json.loads(path.read_text(encoding="utf-8"))
        raw = d["rows"]
        rows = [{k: ("" if v is None else str(v)) for k, v in r.items() if k in KEY_ALLOWED} for r in raw]
        log["key"] = {"file_sha256": sha256_file(path), "read": KEY_ALLOWED,
                      "dropped_forbidden": sorted({k for r in raw for k in r if k in KEY_FORBIDDEN}), "rows": len(rows),
                      "note": "JSON 은 통째로 읽힌 뒤 금지 칸을 버린다 — CSV 판을 권한다"}
        del raw, d
    else:
        rows = read_csv_columns(path, KEY_ALLOWED, KEY_FORBIDDEN, log, "key")
    for r in rows:
        r["kind"] = bundle_kind(r)
        r["seq"] = int(r["seq"]) if r.get("seq") else 0
        r["copy_version"] = int(r["copy_version"]) if r.get("copy_version") else 1
    seen = set()
    for r in rows:
        k = (r["rater"], r["video_id"])
        if k in seen:
            raise InputError("열쇠 표에 같은 (기호, 영상 번호) 줄이 둘이다")
        seen.add(k)
    return rows


def unit_map(key_rows):
    """row_id → 단위. 바이트가 같은 사본(source_sha256 같음)은 한 단위(대표 = 가장 작은 row_id · 3-1 173 · 4-5 315)."""
    groups = {}
    for r in key_rows:
        if r["kind"] in (MAIN,) + CAL_KINDS:
            groups.setdefault(r.get("source_sha256") or r["row_id"], set()).add(r["row_id"])
    unit_of = {}
    for g in groups.values():
        u = min(g)
        for rid in g:
            unit_of[rid] = u
    for r in key_rows:
        if r["kind"] == RETEST:
            src = r.get("retest_of_row")
            if src not in unit_of:
                raise InputError("재판정 줄의 retest_of_row 가 본 판정 줄을 가리키지 않는다")
            unit_of[r["row_id"]] = unit_of[src]
        elif r["kind"] == ADJUD:
            src = r.get("adjud_of_row")
            if src not in unit_of:
                raise InputError("조정 줄의 adjud_of_row 가 본 판정 줄을 가리키지 않는다")
            unit_of[r["row_id"]] = unit_of[src]
    return unit_of


# ------------------------------------------------------------------ 영상 표 · 명부 · 원 라벨
def read_video_table(path, log, stage_allows_orig=False):
    allowed = VIDEO_ALLOWED + (VIDEO_SEALED if stage_allows_orig else [])
    rows = read_csv_columns(path, allowed, VIDEO_SEALED, log, "video_table")
    out = {}
    for r in rows:
        ex = r.get("exercise", "").strip()
        if ex not in ("arm", "knee"):
            raise InputError("영상 표 exercise 는 arm | knee")
        out[r["row_id"]] = r
    return out


def read_rowmap(path, log=None):
    """잇는 표(칸 vid · row_id — B 의 vid ↔ 열쇠 표 row_id) → {vid: row_id}. 빈 칸 · 같은 vid 두 줄이면 rc 2.
    U4 의 S3 잇기(stages.read_rowmap)와 S2 세션 군집 표(s2_cluster_table)가 함께 쓴다."""
    out = {}
    for r in read_csv_columns(path, ["vid", "row_id"], (), log, "rowmap"):
        v, rid = (r.get("vid") or "").strip(), (r.get("row_id") or "").strip()
        if not v or not rid:
            raise InputError("--rowmap 에 빈 vid · row_id 칸이 있다")
        if v in out:
            raise InputError("--rowmap 에 같은 vid 줄이 둘이다")
        out[v] = rid
    return out


def read_roster(path, log):
    rows = read_csv_columns(path, ["rater", "kind", "status", "exclude_reason", "late_joiner", "d1_overlap"], (), log, "roster")
    out = {}
    for r in rows:
        if r.get("kind", "real") not in ("real", "test"):
            raise InputError("명부 kind 는 real | test")
        # F1b · 쪽지 5 §2 34행: 링크를 건네지 않은 기호(P09~P12 꼴)는 not_issued — 미완 활성 · 명부 평가자 수에 세지 않는다
        # (composition.compose · f1b.rater_flow). 글자는 note5.NOT_ISSUED 와 같다(note5 가 이 파일을 부르므로 여기서는 글자로).
        if r.get("status", "active") not in ("active", "withdrawn", "not_issued"):
            raise InputError("명부 status 는 active | withdrawn | not_issued")
        ex = (r.get("exclude_reason") or "").strip()
        if ex and ex not in ("ai_tool", "consulted", "looked_up", "no_ai_confirm"):
            raise InputError("명부 exclude_reason 은 미리 적은 사유 code(ai_tool · consulted · looked_up · no_ai_confirm)만")
        out[r["rater"]] = {"kind": r.get("kind") or "real", "status": r.get("status") or "active", "exclude_reason": ex,
                           "late_joiner": _truthy(r.get("late_joiner", "")), "d1_overlap": _truthy(r.get("d1_overlap", ""))}
    return out


def read_orig_labels(path, log):
    """원 라벨 — stages 가 U3 이상에서만 부른다."""
    rows = read_csv_columns(path, ["row_id", "orig_label"], (), log, "orig_labels")
    out = {}
    for r in rows:
        v = r["orig_label"].strip()
        if v not in ("correct", "incorrect"):
            raise InputError("원라벨표 orig_label 은 correct | incorrect")
        out[r["row_id"]] = POS if v == "incorrect" else NEG
    return out


# ------------------------------------------------------------------ 판정 자료 — 두 길
def read_judgments(path, log, cfg):
    p = pathlib.Path(path)
    if (p / "rounds").is_dir():
        return _read_server(p, log, cfg)
    if any(nfc(f.name).startswith("결과_") and f.suffix == ".json" for f in p.iterdir()):
        return _read_export(p, log, cfg)
    raise InputError("판정 자료 폴더가 서버 쓰기 폴더(rounds/)도 내보내기 폴더(결과_*.json)도 아니다")


def _read_server(p, log, cfg):
    ad_path = p / "adoption.json"
    adoption = json.loads(ad_path.read_text(encoding="utf-8")) if ad_path.exists() else {}
    rounds = []
    for rd_dir in sorted(p.joinpath("rounds").iterdir(), key=lambda x: nfc(x.name)):
        if not rd_dir.is_dir():
            continue
        rater = nfc(rd_dir.name)
        for b_dir in sorted(rd_dir.iterdir(), key=lambda x: nfc(x.name)):
            if not b_dir.is_dir():
                continue
            for f in sorted(b_dir.glob("a*.json"), key=lambda x: int(x.stem[1:])):
                rd = json.loads(f.read_text(encoding="utf-8"))
                n = int(f.stem[1:])
                key = f"{rater}|{nfc(b_dir.name)}|{n}"
                st = (adoption.get(key) or {}).get("status", "undecided")
                recs = []
                for k, rec in (rd.get("records") or {}).items():
                    mm = REC_KEY_RE.match(k)
                    if not mm:
                        raise InputError("회차 파일 기록 열쇠 꼴이 «번호@v판» 이 아니다")
                    rec = dict(rec)
                    rec.setdefault("video_id", mm.group(1))
                    rec.setdefault("copy_version", int(mm.group(2)))
                    recs.append(rec)
                rounds.append({"rater": rater, "bundle": nfc(b_dir.name), "attempt": n, "kind": rd.get("kind", "real"),
                               "adoption": st, "ended": bool(rd.get("ended")), "ai_confirm": bool(rd.get("ai_confirm")),
                               "records": recs, "src": "server"})
    log["judgments"] = {"path_kind": "server", "rounds_total": len(rounds), "adoption_file": ad_path.exists()}
    return rounds


def _read_export(p, log, cfg):
    files = sorted([f for f in p.iterdir() if nfc(f.name).startswith("결과_") and f.suffix == ".json"], key=lambda x: nfc(x.name))
    ledgers = sorted([f for f in p.iterdir() if nfc(f.name).startswith("회차_대장_") and f.suffix == ".csv"], key=lambda x: nfc(x.name))
    kind_of = {}
    for lf in ledgers:
        with open(lf, newline="", encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                kind_of.setdefault(r["rater"], set()).add(r.get("kind", "real"))
    rounds, by_rater = [], {}
    for f in files:
        res = json.loads(f.read_text(encoding="utf-8"))
        if res.get("schema") != "rater-results/0.1":
            raise InputError("내보내기 파일 schema 가 rater-results/0.1 이 아니다")
        rater = res["rater"]
        if rater in by_rater:
            raise InputError("같은 평가자의 내보내기 파일이 둘 이상이다 — 어느 것을 쓸지 정하지 않는다", rc=3)
        by_rater[rater] = f
        kinds = kind_of.get(rater, {"real"})
        kind = "test" if "test" in kinds else "real"
        adopted = res.get("adopted_rounds") or {}
        bmeta = {b["bundle"]: b for b in res.get("bundles") or []}
        per_b = {}
        for rec in res.get("records") or []:
            per_b.setdefault(rec.get("bundle"), []).append(dict(rec))
        for bid, recs in sorted(per_b.items()):
            if bid not in adopted:
                raise InputError("내보내기 기록의 묶음이 adopted_rounds 에 없다")
            rounds.append({"rater": rater, "bundle": bid, "attempt": int(adopted[bid]), "kind": kind, "adoption": "adopted",
                           "ended": bool(bmeta.get(bid, {}).get("ended_at_server") or bmeta.get(bid, {}).get("completed_at_server")),
                           "ai_confirm": bool(bmeta.get(bid, {}).get("ai_confirm")), "records": recs, "src": "export"})
    log["judgments"] = {"path_kind": "export", "files": len(files), "ledgers": len(ledgers), "rounds_total": len(rounds)}
    return rounds


def select_rounds(rounds, roster, log):
    """real · 채택 회차만. 그 밖(연습 링크 · 연습으로 · 미정)은 건수만 남기고 버린다."""
    ni = [r for r in rounds if (roster.get(r["rater"]) or {}).get("status") == "not_issued"]
    if ni:
        raise InputError(f"명부에 not_issued(링크를 건네지 않음)로 적힌 기호의 회차가 {len(ni)}개 있다 — 명부를 바로잡는다(쪽지 5 §2 34행)")
    kept, dropped = [], {}
    for r in rounds:
        rk = (roster.get(r["rater"]) or {}).get("kind", "real")
        why = None
        if r["kind"] != "real" or rk != "real":
            why = "test_link"
        elif r["adoption"] != "adopted":
            why = "not_adopted_" + r["adoption"]
        if why:
            dropped[why] = dropped.get(why, 0) + 1
        else:
            kept.append(r)
    per = {}
    for r in kept:
        per.setdefault((r["rater"], r["bundle"]), []).append(r["attempt"])
    dup = {k: v for k, v in per.items() if len(v) > 1}
    if dup:
        raise InputError(f"한 (기호 · 묶음)에 채택이 둘 이상 — {len(dup)} 곳 · 멈춘다", rc=3)
    log["rounds"] = {"kept": len(kept), "dropped": dict(sorted(dropped.items()))}
    return kept


# ------------------------------------------------------------------ 기록 → 칸 값
def _grade_code(g, threshold, item, band_pos):
    if g == "na":
        return NA_ITEM
    if item in BAND_ITEMS:
        opts = {"E0c": ("below", "level", "above"), "E0d": ("little", "half", "nearly_full")}[item]
        if g not in opts:
            raise InputError(f"{item} 띠 값이 규격 밖")
        return POS if g in band_pos[item]["primary" if threshold == "primary" else "secondary"] else NEG
    if g not in GRADES:
        raise InputError("문항 등급 값이 규격(none · slight · marked · na) 밖")
    if threshold == "primary":
        return POS if g in ("slight", "marked") else NEG
    return POS if g == "marked" else NEG


def encode(rec, item, threshold, band_pos):
    """기록 한 벌 → 한 문항의 칸 값(입력_규격 3절)."""
    if rec is None or rec.get("status") != "done":
        return MISSING
    j = rec.get("judgeability")
    if j is None:
        return MISSING
    if item == "G-J":
        return NEG if j == "ok" else POS
    asked = rec.get("items_asked")
    if asked is None:
        asked = j == "ok"
    if not asked:
        return NA_VIDEO
    if item == "E0a":
        ov = rec.get("overall")
        if not ov or ov.get("value") is None:
            return MISSING
        v = ov["value"]
        if v not in ("correct", "incorrect", "na"):
            raise InputError("전체 판정 값이 규격(correct · incorrect · na) 밖")
        return {"correct": NEG, "incorrect": POS, "na": NA_ITEM}[v]
    src = rec.get("band") if item in BAND_ITEMS else rec.get("items")
    base = item.split("@")[0]
    a = (src or {}).get(item) or (src or {}).get(base) if "@" in item else (src or {}).get(item)
    if not a or a.get("grade") is None:
        return MISSING
    return _grade_code(a["grade"], threshold, base if base in BAND_ITEMS else item, band_pos)


def reason_of(rec, item):
    if rec is None or rec.get("status") != "done":
        return None
    if item == "G-J":
        return rec.get("judgeability")
    if item == "E0a":
        ov = rec.get("overall") or {}
        return ov.get("reason") if ov.get("value") == "na" else None
    src = rec.get("band") if item in BAND_ITEMS else rec.get("items")
    a = (src or {}).get(item) or {}
    return a.get("reason") if a.get("grade") == "na" else None


def ordinal_of(rec, item):
    """세 등급 서열 값(옆 칸 · 7-1 509): 오류 문항 none/slight/marked = 0/1/2 · 띠 문항은 BAND_ORDER."""
    if rec is None or rec.get("status") != "done":
        return MISSING
    asked = rec.get("items_asked")
    if asked is None:
        asked = rec.get("judgeability") == "ok"
    if not asked:
        return NA_VIDEO
    src = rec.get("band") if item in BAND_ITEMS else rec.get("items")
    a = (src or {}).get(item)
    if not a or a.get("grade") is None:
        return MISSING
    if a["grade"] == "na":
        return NA_ITEM
    table = BAND_ORDER[item] if item in BAND_ITEMS else GRADES
    if a["grade"] not in table:
        raise InputError(f"{item} 등급 값이 규격 밖")
    return table[a["grade"]]


def _resolve_same_save(recs, policy, log):
    """같은 (기호 · 번호 · 판) 기록이 둘 이상일 때(모호 M-24)."""
    by = {}
    for r in recs:
        by.setdefault((str(r.get("video_id")), int(r.get("copy_version") or 1)), []).append(r)
    out = []
    for k, lst in by.items():
        if len(lst) == 1:
            out.append(lst[0])
            continue
        same = all(json.dumps(x, sort_keys=True) == json.dumps(lst[0], sort_keys=True) for x in lst)
        log["same_save_twice"] = log.get("same_save_twice", 0) + 1
        if same:
            out.append(lst[0])
        elif policy == "latest":
            out.append(max(lst, key=lambda x: x.get("t_server_saved") or ""))
        else:
            raise InputError("같은 (기호 · 영상 번호 · 판) 기록이 둘이고 내용이 다르다 — 정하지 않고 멈춘다", rc=3)
    return out


def build_records(rounds, key_rows, cfg, log):
    """(기호, 영상 번호) → 열쇠 줄 · 최종 기록. 신고 뒤 바뀐 사본은 판이 가장 높은 done 기록을 쓴다."""
    key = {(r["rater"], r["video_id"]): r for r in key_rows}
    by_rv = {}
    unknown = 0
    for rd in rounds:
        recs = _resolve_same_save(rd["records"], cfg.get("same_save_twice"), log)
        for rec in recs:
            k = (rd["rater"], str(rec.get("video_id")))
            if k not in key:
                unknown += 1
                continue
            by_rv.setdefault(k, []).append(rec)
    if unknown:
        raise InputError(f"열쇠 표에 없는 (기호, 영상 번호) 기록이 {unknown} 건 — 열쇠 표와 판정 자료가 맞지 않는다")
    final = {}
    for k, lst in by_rv.items():
        done = [r for r in lst if r.get("status") == "done"]
        if done:
            pick = max(done, key=lambda r: int(r.get("copy_version") or 1))
        else:
            pick = max(lst, key=lambda r: int(r.get("copy_version") or 1))
        # 신고 뒤 바뀐 사본을 골라도 «그 쌍에 신고가 있었다»는 남긴다(SC5 는 평가자–영상 쌍으로 센다 · 4-6 · 7-3 덧칸)
        final[k] = dict(pick, _any_face_flag=any(bool(r.get("face_flag")) or r.get("status") == "flagged" for r in lst))
    return final, key


def build_panel(kind, final, key, unit_of, video_table, raters, cfg, items, rows_filter=None):
    """한 묶음 종류의 Panel. 겹친 사본은 dup_policy 로 합친다(모호 M-01)."""
    band_pos = cfg.get("band_positive")
    policy = cfg.get("dup_policy")
    rows = [r for (rt, vid), r in key.items() if r["kind"] == kind and rt in raters]
    if rows_filter is not None:
        rows = [r for r in rows if rows_filter(r)]
    units = sorted({unit_of[r["row_id"]] for r in rows})
    if not units:
        return None
    uidx = {u: i for i, u in enumerate(units)}
    ridx = {r: j for j, r in enumerate(raters)}
    N, R = len(units), len(raters)
    unit_rows = {}
    for r in rows:
        unit_rows.setdefault(unit_of[r["row_id"]], set()).add(r["row_id"] if kind not in (RETEST, ADJUD) else
                                                              (r.get("retest_of_row") if kind == RETEST else r.get("adjud_of_row")))
    rep = {u: min(v) for u, v in unit_rows.items()}
    vt = lambda u, c: (video_table.get(rep[u]) or {}).get(c, "")
    exercise = np.array([vt(u, "exercise") for u in units])
    if any(e not in ("arm", "knee") for e in exercise):
        raise InputError("영상 표에 없는 단위가 있다(row_id 대조 실패)")
    sc = np.array([vt(u, "session_coarse") for u in units])
    sf = np.array([vt(u, "session_fine") for u in units])
    attrs = {}
    for c in ("occl_joint_cover", "occl_headless_ratio"):
        vals = [vt(u, c) for u in units]
        if any(v != "" for v in vals):
            attrs[c] = np.array([float(v) if v != "" else np.nan for v in vals])
    refs = [vt(u, "occl_ref_item") for u in units]
    if any(refs):
        attrs["occl_ref_item"] = np.array(refs, dtype=object)

    # (평가자, 단위) → 기록 하나(겹친 사본 규칙)
    cand = {}
    for r in rows:
        rec = final.get((r["rater"], r["video_id"]))
        cand.setdefault((r["rater"], unit_of[r["row_id"]]), []).append((r["bundle"], r["seq"], r["row_id"], rec))
    chosen = {}
    n_dup = 0
    for k, lst in cand.items():
        if len(lst) == 1:
            chosen[k] = lst[0][3]
            continue
        n_dup += 1
        if policy == "first_seen":
            chosen[k] = sorted(lst, key=lambda x: (x[0], x[1]))[0][3]
        elif policy == "min_row":
            chosen[k] = sorted(lst, key=lambda x: x[2])[0][3]
        elif policy == "agree_or_missing":
            recs = [x[3] for x in lst]
            chosen[k] = recs[0] if all(_same_judgment(recs[0], x, items, band_pos) for x in recs[1:]) else None
        else:
            raise InputError("dup_policy 값이 규격 밖")

    def mat(fill, dtype):
        return np.full((N, R), fill, dtype=dtype)
    codes = {it: mat(MISSING, np.int8) for it in items}
    codes2 = {it: mat(MISSING, np.int8) for it in items}
    ordinal = {it: mat(MISSING, np.int8) for it in items if it not in ("G-J", "E0a") and "@" not in it}
    item_reason = {it: mat(None, object) for it in items}
    gj = mat(None, object)
    view = mat(None, object)
    face = mat(False, bool)
    flagged = mat(False, bool)
    tfin = mat(None, object)
    dwell = mat(np.nan, float)
    from .codes import item_exercise
    for (rt, u), rec in chosen.items():
        i, j = uidx[u], ridx[rt]
        if rec is None:
            continue
        face[i, j] = bool(rec.get("_any_face_flag") or rec.get("face_flag"))
        flagged[i, j] = rec.get("status") == "flagged"
        if rec.get("status") != "done":
            continue
        gj[i, j] = rec.get("judgeability")
        view[i, j] = rec.get("view")
        tfin[i, j] = rec.get("t_server_finished") or rec.get("finished_at")
        dwell[i, j] = float(rec.get("dwell_ms") or 0)
        for it in items:
            ex = item_exercise(it)
            if ex is not None and ex != exercise[i]:
                continue
            codes[it][i, j] = encode(rec, it, "primary", band_pos)
            codes2[it][i, j] = encode(rec, it, "secondary", band_pos)
            item_reason[it][i, j] = reason_of(rec, it)
            if it in ordinal:
                ordinal[it][i, j] = ordinal_of(rec, it)
    log_entry = {"units": N, "raters": R, "dup_units_resolved": n_dup}
    p = Panel(kind, np.array(units), list(raters), exercise, sc, sf, codes, codes2, ordinal, item_reason, gj, view, face,
              flagged, tfin, dwell, {u: sorted(v) for u, v in unit_rows.items()}, rep, attrs)
    return p, log_entry


def _same_judgment(a, b, items, band_pos):
    if a is None or b is None:
        return False
    return all(encode(a, it, "primary", band_pos) == encode(b, it, "primary", band_pos) for it in items)


def panel_items(cfg):
    it = ["G-J", "E0a"] + cfg.error_items("arm") + cfg.error_items("knee") + list(BAND_ITEMS)
    return it
