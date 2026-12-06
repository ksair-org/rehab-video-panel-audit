"""참값을 아는 가짜 판정 자료 한 벌 — 도구(통과판 c25458baaff34c8b) · make_package.py 와 같은 꼴로 쓴다.

쓰는 것(out 폴더):
  서버/rounds/<기호>/<묶음>/a<n>.json · 서버/adoption.json        (rater_server.py 의 rater-round/0.1 꼴)
  열쇠_<시드>.csv                                                 (make_package.py 의 칸 그대로 — video_path · label · stratum · package_id 도 넣어
                                                                   어댑터가 칸 이름으로 버리는지 시험한다)
  영상표.csv(봉인 칸 orig_label · stratum 도 넣어 단계 칸 보호를 시험) · 원라벨표.csv · 평가자_명부.csv · 실행_입력.json
  WLU_파이프라인.csv(S1 · S2 · S4 입력 자리 시험용) · 참값.json(모의 전용 — 분석 코드는 읽지 않는다)
영상 파일은 만들지 않는다(분석은 영상을 읽지 않는다).

모형은 sim/latent.py. 문항마다 잠재 z(세션 군집 ρ) · 평가자 문턱(τ) · 지각 잡음 σ(목표 α 로 맞춤) · 판정 불가(문턱 근처 몰림 또는 무작위).
원 라벨 = 전체 판정 잠재 z_a 와 상관 r_orig 인 잠재의 문턱(원 «부정확» 비율 0.444 — B_h1_ceiling · V_03).
G-J(영상 단위 «판정하기 어렵다») = 원 라벨 쪽으로 d_gj 만큼 밀린 잠재 · 고르면 그 평가자는 문항을 묻지 않는다(items_asked = false).
"""
import csv
import hashlib
import json
import math
import pathlib

import numpy as np
from scipy.stats import norm

from . import latent as L

ARM_ERR = ["ARM_ASSIST", "ARM_MOMENTUM", "ARM_PAUSE", "ARM_DROP", "ARM_PLANE", "ARM_SHOULDER", "ARM_TRUNK"]
KNEE_ERR = ["KNEE_HAND", "KNEE_OTHERLEG", "KNEE_MOMENTUM", "E0b", "KNEE_DROP", "KNEE_ABDUCT", "KNEE_TRUNK"]
REASONS_NOT_OK = ["not_exercise", "no_movement", "incomplete", "out_of_frame", "oblique_view", "occlusion"]
ITEM_NA_REASONS = ["occlusion", "view_frame", "other"]

DEFAULT = {
    "seed": 20261115,
    "n_raters": 7,
    "rater_prefix": "P",
    "units_arm": 106, "units_knee": 106,
    "cal_per_ex": 6,                 # 보정 1바퀴: 팔 6 · 무릎 6(4-4)
    "cal2": False,                   # 압축 변경표 #2: 1바퀴가 기본
    "dup_pairs_knee_correct": 2,     # 3-1 173 · 4-5 315: 무릎 정확군에 바이트 같은 쌍 2
    "retest_per_stratum": 10,        # 재판정 40(층 4 × 10)
    "K_coarse": 25, "fine_per_coarse": 2, "uneven": False, "rho": 0.1,
    "pi_orig": 0.444, "r_orig": 0.55,
    "tau": 0.25, "tau_scale": "raw", "fit_at": "tau",
    "items": {
        "E0a": {"alpha": 0.55, "pi": 0.277, "na_mode": "mcar", "na": 0.03},
        "E0b": {"alpha": 0.55, "pi": 0.39, "na_mode": "mcar", "na": 0.05, "gap": 0.9},
        "E0c": {"alpha": 0.55, "pi": 0.30, "na_mode": "mcar", "na": 0.05, "gap": 0.9},
        "E0d": {"alpha": 0.55, "pi": 0.35, "na_mode": "mcar", "na": 0.05, "gap": 0.9},
        "_other": {"alpha": 0.50, "pi": 0.18, "na_mode": "mcar", "na": 0.03, "gap": 0.9},
    },
    "gj": {"alpha": 0.55, "pi_correct": 0.03, "pi_incorrect": 0.12, "p_occlusion": 0.30},
    "face_flag_rate": 0.004, "face_replace": True,
    "two_level_cal": True,           # 보정 1바퀴에 E0b@L1 · E0b@L2(T-2 자리)
    "withdrawn": 0, "test_rater": True, "practice_rounds": 1,
    "ai_unchecked": [],              # 기호 목록 — 본 판정 묶음의 ai_confirm 을 비운다
    "exclude": {},                   # 기호 → 사유 code(명부)
    "coauthor_n": 0,
}


def _h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _iso(day, sec):
    return f"2026-11-{day:02d}T{sec // 3600 % 24:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}.000Z"


class Gen:
    def __init__(self, cfg):
        self.c = json.loads(json.dumps(DEFAULT))
        for k, v in (cfg or {}).items():
            if k == "items":
                for it, spec in v.items():
                    self.c["items"].setdefault(it, {}).update(spec)
            elif k == "gj":
                self.c["gj"].update(v)
            else:
                self.c[k] = v
        self.rng = np.random.default_rng(self.c["seed"])
        self.sig_cache = {}

    def sigma(self, alpha, pi, m):
        key = (round(alpha, 4), round(pi, 4), m, self.c["tau"], self.c["tau_scale"], self.c["fit_at"])
        if key not in self.sig_cache:
            self.sig_cache[key] = L.fit_sigma(alpha, pi, self.c["tau"], m=m, tau_scale=self.c["tau_scale"], fit_at=self.c["fit_at"],
                                              N=20000, draws=24, seed=int(_h(str(key))[:8], 16))
        return self.sig_cache[key]

    # ------------------------------------------------------------ 단위
    def units(self):
        c, rng = self.c, self.rng
        rows = []
        n = 0
        for ex, cnt in (("arm", c["units_arm"]), ("knee", c["units_knee"])):
            for _ in range(cnt):
                n += 1
                rows.append({"row_id": f"w{n:03d}", "exercise": ex})
        N = len(rows)
        # 세션 군집(거친 · 가는)
        coarse = L.cluster_sizes(rng, N, c["K_coarse"], c["uneven"], c.get("coarse_sizes"))
        fine = coarse * c["fine_per_coarse"] + rng.integers(0, c["fine_per_coarse"], N)
        for r, k, f in zip(rows, coarse, fine):
            r["session_coarse"] = f"S{k:02d}"
            r["session_fine"] = f"F{f:03d}"
            r["_k"] = int(k)
        # 원 라벨: 전체 판정 잠재 z_a 와 상관 r_orig
        za = L.latent(rng, N, coarse, c["rho"])
        e = rng.standard_normal(N)
        r = c["r_orig"]
        o_lat = r * za + math.sqrt(1 - r * r) * e
        orig = (o_lat > norm.ppf(1 - c["pi_orig"])).astype(int)
        for i, row in enumerate(rows):
            row["orig"] = int(orig[i])
            row["stratum"] = f"{row['exercise']}_{'incorrect' if orig[i] else 'correct'}"
        self.za = za
        # 보정 · 본 판정 · 겹친 사본
        idx = {ex: [i for i, x in enumerate(rows) if x["exercise"] == ex] for ex in ("arm", "knee")}
        cal1, cal2 = [], []
        for ex in ("arm", "knee"):
            pool = list(idx[ex])
            rng.shuffle(pool)
            # 층마다 3(4-4) — 원 라벨 층 둘에서 3씩
            for want in (0, 1):
                pick = [i for i in pool if rows[i]["orig"] == want][: c["cal_per_ex"] // 2]
                cal1 += pick
                pool = [i for i in pool if i not in pick]
            for want in (0, 1):
                pick = [i for i in pool if rows[i]["orig"] == want][: c["cal_per_ex"] // 2]
                cal2 += pick
                pool = [i for i in pool if i not in pick]
        for i in cal1:
            rows[i]["bundle"] = "practice1"
        for i in cal2:
            rows[i]["bundle"] = "practice2" if c["cal2"] else "unused_cal2"
        for row in rows:
            row.setdefault("bundle", "main")
        # 겹친 사본: 무릎 정확군 본 판정 줄에서 쌍(같은 source · 같은 잠재)
        kc = [i for i in idx["knee"] if rows[i]["bundle"] == "main" and rows[i]["orig"] == 0]
        rng.shuffle(kc)
        self.dup = []
        for p in range(c["dup_pairs_knee_correct"]):
            a, b = kc[2 * p], kc[2 * p + 1]
            self.dup.append((a, b))
        src = [_h(f"src|{c['seed']}|{i}") for i in range(N)]
        for a, b in self.dup:
            src[b] = src[a]
            rows[b]["orig"] = rows[a]["orig"]
            rows[b]["stratum"] = rows[a]["stratum"]
            rows[b]["session_coarse"] = rows[a]["session_coarse"]
            rows[b]["session_fine"] = rows[a]["session_fine"]
            rows[b]["_k"] = rows[a]["_k"]
        for i, row in enumerate(rows):
            row["source_sha256"] = src[i]
        # 겹친 사본은 같은 영상이므로 잠재도 같다
        self.same_as = {b: a for a, b in self.dup}
        self.rows = rows
        return rows

    # ------------------------------------------------------------ 잠재와 패널 판정
    def item_latents(self):
        c, rng = self.c, self.rng
        N = len(self.rows)
        cl = np.array([r["_k"] for r in self.rows])
        lat = {"E0a": self.za}
        allitems = ["E0b", "E0c", "E0d"] + [x for x in ARM_ERR + KNEE_ERR if x != "E0b"]
        for it in allitems:
            lat[it] = L.latent(rng, N, cl, c["rho"])
        # G-J 잠재 — 원 «부정확» 쪽으로 밀림
        g = c["gj"]
        base = L.latent(rng, N, cl, c["rho"])
        orig = np.array([r["orig"] for r in self.rows])
        # 지각 잡음이 있어도 원 «정확» · «부정확» 군의 표 하나당 판정 불가 확률이 pi_correct · pi_incorrect 가 되게 s 배로 민다
        sig = self.sigma(g["alpha"], (g["pi_correct"] + g["pi_incorrect"]) / 2, max(c["n_raters"], 2))
        s_ = math.sqrt(1 + sig ** 2)
        self.gj_shift = s_ * (norm.ppf(1 - g["pi_correct"]) - norm.ppf(1 - g["pi_incorrect"]))
        lat["G-J"] = base + self.gj_shift * orig
        for b, a in self.same_as.items():
            for k in lat:
                lat[k][b] = lat[k][a]
        self.lat = lat
        # 영상마다 «판정하기 어렵다»의 주된 이유
        dom = []
        for i in range(N):
            dom.append("occlusion" if rng.random() < g["p_occlusion"] else REASONS_NOT_OK[int(rng.integers(0, 5))])
        for b, a in self.same_as.items():
            dom[b] = dom[a]
        self.dom_reason = dom
        return lat

    def spec(self, it):
        return self.c["items"].get(it) or self.c["items"]["_other"]

    def raters(self):
        c = self.c
        n = c["n_raters"] + c["withdrawn"]
        codes = [f"{c['rater_prefix']}{j + 1:02d}" for j in range(n)]
        self.codes = codes
        self.withdrawn = codes[c["n_raters"]:]
        self.test_code = "T90" if c["test_rater"] else None
        return codes

    def rate_all(self, codes, retest=False, rng=None, thr_cache=None):
        """평가자마다 단위 × 문항 판정(지각 잡음은 매번 새로 · 문턱은 평가자 고유)."""
        c = self.c
        rng = rng or self.rng
        N = len(self.rows)
        m = len(codes)
        out = {}
        if thr_cache is None:
            thr_cache = {}
            for it in ["G-J", "E0a", "E0b", "E0c", "E0d"] + [x for x in ARM_ERR + KNEE_ERR if x != "E0b"]:
                if it == "G-J":
                    g = c["gj"]
                    pi = (g["pi_correct"] + g["pi_incorrect"]) / 2
                    sig = self.sigma(g["alpha"], pi, max(c["n_raters"], 2))
                    thr = L.thresholds(rng, m, sig, g["pi_correct"], c["tau"], c["tau_scale"])
                else:
                    sp = self.spec(it)
                    sig = self.sigma(sp["alpha"], sp["pi"], max(c["n_raters"], 2))
                    thr = L.thresholds(rng, m, sig, sp["pi"], c["tau"], c["tau_scale"])
                thr_cache[it] = (sig, thr)
        for it, (sig, thr) in thr_cache.items():
            z = self.lat[it]
            v = z[:, None] + sig * rng.standard_normal((N, m))
            out[it] = (v, thr, sig)
        return out, thr_cache

    # ------------------------------------------------------------ 기록 한 벌
    def record(self, i, j, R, rng, vid, bundle, seq, day, sec, copy_version=1):
        c = self.c
        row = self.rows[i]
        ex = row["exercise"]
        v, thr, sig = R["G-J"]
        gj_pos = v[i, j] > thr[j]
        rec = {"video_id": vid, "exercise": ex, "copy_version": copy_version, "bundle": bundle, "seq": seq,
               "status": "done", "step": "end", "view": ("front" if rng.random() < 0.6 else ("side" if rng.random() < 0.7 else "oblique")),
               "face_flag": False, "face_flag_at": None, "flag_file": None,
               "started_at": _iso(day, sec - 90), "finished_at": _iso(day, sec),
               "t_server_first_saved": _iso(day, sec - 60), "t_server_saved": _iso(day, sec), "t_server_finished": _iso(day, sec),
               "dwell_ms": int(rng.gamma(4.0, 20000)), "break_ms": 0, "edits": []}
        if gj_pos:
            rec["judgeability"] = self.dom_reason[i] if rng.random() < 0.8 else REASONS_NOT_OK[int(rng.integers(0, 6))]
            rec["items_asked"] = False
            rec["items"], rec["overall"], rec["band"] = {}, None, {}
            return rec
        rec["judgeability"] = "ok"
        rec["items_asked"] = True
        items, band = {}, {}
        for it in (ARM_ERR if ex == "arm" else KNEE_ERR):
            sp = self.spec(it)
            vv, tt, s = R[it]
            x, t = vv[i, j], tt[j]
            if self._na(sp, x, t, rng):
                items[it] = {"grade": "na", "reason": ITEM_NA_REASONS[int(rng.integers(0, 3))]}
            else:
                g = "marked" if x > t + sp.get("gap", 0.9) * s else ("slight" if x > t else "none")
                items[it] = {"grade": g, "reason": None}
        bi = "E0c" if ex == "arm" else "E0d"
        sp = self.spec(bi)
        vv, tt, s = R[bi]
        x, t = vv[i, j], tt[j]
        if self._na(sp, x, t, rng):
            band[bi] = {"grade": "na", "reason": ITEM_NA_REASONS[int(rng.integers(0, 3))]}
        else:
            gap = sp.get("gap", 0.9) * s
            if bi == "E0c":     # 결손(양성) = below — band_positive 자리값과 맞춤
                g = "below" if x > t else ("above" if x < t - gap else "level")
            else:               # 결손 = little · half(주) · little(2차)
                g = "little" if x > t + gap else ("half" if x > t else "nearly_full")
            band[bi] = {"grade": g, "reason": None}
        sp = self.spec("E0a")
        vv, tt, s = R["E0a"]
        x, t = vv[i, j], tt[j]
        if self._na(sp, x, t, rng):
            overall = {"value": "na", "reason": ITEM_NA_REASONS[int(rng.integers(0, 3))]}
        else:
            overall = {"value": "incorrect" if x > t else "correct", "reason": None}
        rec["items"], rec["band"], rec["overall"] = items, band, overall
        return rec

    def _na(self, sp, x, t, rng):
        if sp.get("na_mode") == "ambig":
            return abs(x - t) < sp.get("_delta", 0.0)
        return rng.random() < sp.get("na", 0.0)

    # ------------------------------------------------------------ 한 벌 쓰기
    def write(self, out):
        out = pathlib.Path(out)
        c = self.c
        rows = self.units()
        self.item_latents()
        codes = self.raters()
        rng = self.rng
        # 문턱 근처 몰림 δ
        for it, sp in list(c["items"].items()):
            if sp.get("na_mode") == "ambig":
                pi = sp["pi"]
                sig = self.sigma(sp["alpha"], pi, c["n_raters"])
                sp["_delta"] = L.delta_for_rate(sp["na"], sig, pi, c["tau"], m=c["n_raters"], tau_scale=c["tau_scale"])
        all_codes = codes + ([self.test_code] if self.test_code else [])
        R, thr = self.rate_all(all_codes)
        R2, _ = self.rate_all(all_codes, thr_cache=thr)          # 재판정 — 같은 문턱 · 새 지각 잡음
        f1 = {"doc": _h(f"f1|{c['seed']}"), "block": _h(f"blk1|{c['seed']}")}
        f2 = {"doc": _h(f"f2|{c['seed']}"), "block": _h(f"blk2|{c['seed']}")}
        key_rows, used = [], set()
        srv = out / "서버"
        adoption = {}
        flags_truth = []
        for j, code in enumerate(all_codes):
            prng = np.random.default_rng(int(_h(f"order|{c['seed']}|{code}")[:12], 16))
            cal = [i for i, r in enumerate(rows) if r["bundle"] == "practice1"]
            cal2 = [i for i, r in enumerate(rows) if r["bundle"] == "practice2"]
            main = [i for i, r in enumerate(rows) if r["bundle"] == "main"]
            prng.shuffle(cal)
            prng.shuffle(cal2)
            prng.shuffle(main)
            first = main[: len(main) // 2]
            rt = []
            for s in sorted({rows[i]["stratum"] for i in first}):
                pool = [i for i in first if rows[i]["stratum"] == s]
                rt += list(prng.choice(pool, size=min(c["retest_per_stratum"], len(pool)), replace=False))
            prng.shuffle(rt)
            plan = [("b01", "연습 1바퀴", cal, False)]
            if cal2:
                plan.append(("b%02d" % (len(plan) + 1), "연습 2바퀴", cal2, False))
            chunks = np.array_split(np.array(main), 6)
            for n_main, ch in enumerate(chunks, 1):
                plan.append(("b%02d" % (len(plan) + 1), f"묶음 {n_main}", list(ch), False))
            plan.append(("b%02d" % (len(plan) + 1), f"묶음 {len(chunks) + 1}", rt, True))
            withdrawn = code in self.withdrawn
            for bi, (bid, title, units, is_rt) in enumerate(plan):
                recs = {}
                day0 = 15 if title.startswith("연습") else (21 if is_rt else 17 + min(3, bi // 2))
                for seq, i in enumerate(units, 1):
                    while True:
                        vid = str(int(prng.integers(10_000_000, 100_000_000)))
                        if vid not in used:
                            used.add(vid)
                            break
                    rid = rows[i]["row_id"] + ("~rt" if is_rt else "")
                    key_rows.append({"rater": code, "package_id": _h(f"{c['seed']}|{code}|pkg")[:12], "bundle": bid, "bundle_title": title,
                                     "seq": seq, "video_id": vid, "copy_version": 1, "row_id": rid, "video_path": f"/FAKE/{rows[i]['row_id']}.mp4",
                                     "exercise": rows[i]["exercise"], "stratum": rows[i]["stratum"],
                                     "label": "incorrect" if rows[i]["orig"] else "correct", "is_retest": is_rt,
                                     "retest_of_row": rows[i]["row_id"] if is_rt else "", "source_sha256": rows[i]["source_sha256"],
                                     "dup_group_size": 2 if (i in self.same_as or i in [a for a, _ in self.dup]) else 1})
                    if withdrawn and bi >= 3:
                        continue           # 중도 탈락: 본 판정 둘째 묶음 뒤로 판정 없음
                    sec = 9 * 3600 + seq * 150 + int(prng.integers(0, 60))
                    day = day0 + (2 if is_rt and prng.random() < 0.5 else 0)
                    Rr = R2 if is_rt else R
                    rec = self.record(i, j, Rr, prng, vid, bid, seq, day, sec)
                    if title.startswith("연습 1") and c["two_level_cal"] and rows[i]["exercise"] == "knee" and rec["items_asked"]:
                        g = rec["items"]["E0b"]
                        rec["items"]["E0b@L1"] = dict(g)
                        alt = dict(g)
                        if g["grade"] == "slight" and prng.random() < 0.4:
                            alt["grade"] = "none"
                        rec["items"]["E0b@L2"] = alt
                    if not title.startswith("연습") and prng.random() < c["face_flag_rate"]:
                        fl = dict(rec, status="flagged", face_flag=True, items={}, band={}, overall=None)
                        recs[f"{vid}@v1"] = fl
                        flags_truth.append((code, rows[i]["row_id"]))
                        if c["face_replace"]:
                            rec2 = dict(rec, copy_version=2)
                            recs[f"{vid}@v2"] = rec2
                        continue
                    recs[f"{vid}@v1"] = rec
                ended = (not withdrawn or bi < 3) and len(recs) >= len(units)
                ai = code not in c["ai_unchecked"] or title.startswith("연습")
                rd = {"schema": "rater-round/0.1", "rater": code, "kind": "test" if code == self.test_code else "real", "bundle": bid,
                      "title": title, "attempt": 1, "started_at_server": _iso(day0, 8 * 3600), "ended": bool(ended),
                      "ended_at_server": _iso(day0, 18 * 3600) if ended else None, "last_saved_at_server": _iso(day0, 18 * 3600),
                      "n_total": len(units), "n_finished": len(recs), "dwell_ms": 0, "break_ms": 0, "ai_confirm": bool(ai),
                      "bundle_meta": {"ai_confirm": bool(ai)}, "records": recs}
                d = srv / "rounds" / code / bid
                d.mkdir(parents=True, exist_ok=True)
                (d / "a1.json").write_text(json.dumps(rd, ensure_ascii=False, indent=0), encoding="utf-8")
                adoption[f"{code}|{bid}|1"] = {"status": "adopted", "reason": "", "t_server": _iso(day0, 19 * 3600)}
                # 연습 회차가 섞임: 같은 묶음 a2 를 «연습으로»(practice)
                if c["practice_rounds"] and bi == 1 and j == 0:
                    rd2 = dict(rd, attempt=2, records={k: dict(v, overall={"value": "correct", "reason": None}) if v.get("items_asked") else v
                                                       for k, v in rd["records"].items()})
                    (d / "a2.json").write_text(json.dumps(rd2, ensure_ascii=False, indent=0), encoding="utf-8")
                    adoption[f"{code}|{bid}|2"] = {"status": "practice", "reason": "", "t_server": _iso(day0, 20 * 3600)}
        (srv / "adoption.json").write_text(json.dumps(adoption, ensure_ascii=False, indent=0), encoding="utf-8")
        # 열쇠 표(make_package.py 와 같은 칸 차례)
        kcols = ["rater", "package_id", "bundle", "bundle_title", "seq", "video_id", "copy_version", "row_id", "video_path", "exercise",
                 "stratum", "label", "is_retest", "retest_of_row", "source_sha256", "dup_group_size"]
        kp = out / f"열쇠_{c['seed']}.csv"
        with open(kp, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=kcols)
            w.writeheader()
            for r in key_rows:
                w.writerow(r)
        # 영상 표(봉인 칸 포함) · 원 라벨 표
        with open(out / "영상표.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["row_id", "exercise", "session_coarse", "session_fine", "orig_label", "stratum"])
            for r in rows:
                w.writerow([r["row_id"], r["exercise"], r["session_coarse"], r["session_fine"],
                            "incorrect" if r["orig"] else "correct", r["stratum"]])
        with open(out / "원라벨표.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["row_id", "orig_label"])
            for r in rows:
                w.writerow([r["row_id"], "incorrect" if r["orig"] else "correct"])
        with open(out / "평가자_명부.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["rater", "kind", "status", "exclude_reason", "late_joiner", "d1_overlap"])
            for code in codes:
                w.writerow([code, "real", "withdrawn" if code in self.withdrawn else "active", c["exclude"].get(code, ""), 0, 0])
            if self.test_code:
                w.writerow([self.test_code, "test", "active", "", 0, 0])
        sizes = {}
        for r in rows:
            if r["bundle"] == "main":
                sizes[r["session_coarse"]] = sizes.get(r["session_coarse"], 0) + 1
        run = {"f1_doc_sha256": f1["doc"], "f1_next_block_hash": f1["block"], "f2_doc_sha256": f2["doc"], "f2_next_block_hash": f2["block"],
               "coauthor_n": c["coauthor_n"],
               "m4_check": {"pass": True, "output_sha256": _h("m4"), "positive_control_caught": True},
               "calibration_record": {"passed_round": 1, "record_sha256": _h("cal")},
               "f0_session_sizes": {"coarse": sorted(sizes.values())}, "cluster_form": "percentile"}
        (out / "실행_입력.json").write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        # 파이프라인 점수(S1 입력 자리) — 잠재 + 잡음 · 검출 실패 5%
        with open(out / "WLU_파이프라인.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["row_id", "item_id", "pipeline", "condition", "score", "fail"])
            for i, r in enumerate(rows):
                for it in (["E0c"] if r["exercise"] == "arm" else ["E0b", "E0d"]):
                    for pl, noise in (("mediapipe", 1.0), ("rtmpose", 0.7)):
                        fail = int(rng.random() < 0.05)
                        sc = "" if fail else f"{self.lat[it][i] + noise * rng.standard_normal():.6f}"
                        w.writerow([r["row_id"], it, pl, "main", sc, fail])
        truth = {"config": {k: v for k, v in c.items()}, "f1": f1, "f2": f2, "codes": codes, "withdrawn": self.withdrawn,
                 "test_code": self.test_code, "n_flag_pairs": len(flags_truth), "dup_pairs": len(self.dup), "gj_shift": self.gj_shift,
                 "sigma": {str(k): v for k, v in self.sig_cache.items()}}
        (out / "참값.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return {"key": kp, "server": srv, "out": out}


def make(out, **cfg):
    return Gen(cfg).write(out)
