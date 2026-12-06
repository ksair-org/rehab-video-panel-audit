"""개봉 단계(9-4 771–785): (조정 전) → U1 → U2 → U3 → U4 → U5 → U6(탐색).

- 각 단계는 앞 단계 결과 파일의 지문(sha256)을 다시 재서 «지문.txt» 와 같을 때만 돈다(rc 6).
- 원 라벨(원라벨표.csv · 영상표의 orig_label 칸)은 U3 부터만 읽는다(require_stage).
- 출력은 바이트 재현을 지킨다: 시각 · 경로 · 난수 상태를 결과 파일에 넣지 않고, JSON 은 sort_keys · NaN → null.
- F1b(2026-11-16): U1 이 판정 파일 지문을 고정하고(9-4 «판정 파일 지문 고정») U2~U6 은 같은 파일인지 다시 잰다(rc 6) ·
  ⑥ 을 모든 확증 · 2차 결과 옆에 · C1 · R · S1 · S3 칸 · S1 · S3 세 상태 · S2~S4 · H3 칸 · U6 탐색(⑦) — 함수는 f1b.py.
- F1b · F1a 추가 쪽지 5(2026-11-17 · note5.py): S5 는 «not done»(재판정 패널을 만들지 않는다) · ⑥ 은 모든 결과에서 «not done»
  (조정 자료를 읽지 않는다) · U1 이 F2 둘째 부분의 값(실행_입력 F2)과 명부 not_issued 를 읽고 맞댄다 · 쓰지 않는 자료는 U1.amendment_1117 에.
- F1b 홀수 규칙 고침(2026-11-22 · odd_rule.py): U1 의 dropped_for_odd 가 있으면 U3 · U4 의 ③ 은 주 패널 + 뺀 사람에서 한 명씩 빼고
  (loo_basis) · 민감도 판 even_all_complete 에 확률 라벨 판을 더한다. 뺀 사람이 없으면 바뀌는 것이 없다.
"""
import hashlib
import itertools
import json
import pathlib

import numpy as np

from . import REDESIGN_SHA16, __version__
from . import f1b
from . import io_tool as io
from . import note4
from . import note5
from . import odd_rule
from .adjudication import adjudication_targets, write_list
from .codes import ALPHA_GATE_ITEMS, MAIN, POS
from .columns import held_wording, prob_with_half
from .composition import compose, gate_gp, rater_status
from .config import Config
from .gates import PASS, gate_item, gate_n, two_way_alpha_interval
from .hypotheses import h1_bundle, h1_main, h1_sentences, h2_main, h2_sensitivity, holm
from .io_tool import InputError
from .panel import OrigLabels
from .secondary import c1, de_star_row, r_range, s1
from .seeds import derive_seed
from .uncertainty import h1_columns, h2_columns, three_state

ORDER = ["ADJ", "U1", "U2", "U3", "U4", "U5", "U6"]
CODE_DIR = pathlib.Path(__file__).resolve().parent


class StageError(RuntimeError):
    def __init__(self, msg, rc=6):
        super().__init__(msg)
        self.rc = rc


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items() if not str(k).startswith("_")}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        f = float(x)
        return f if np.isfinite(f) else None
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.ndarray):
        return clean(x.tolist())
    if isinstance(x, set):
        return sorted(clean(v) for v in x)
    return x


def dump(obj, path):
    data = (json.dumps(clean(obj), ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
    pathlib.Path(path).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def code_sha256():
    h = hashlib.sha256()
    for f in sorted(CODE_DIR.glob("*.py")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


class Context:
    def __init__(self, a):
        self.a = a
        self.out = pathlib.Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.cfg = Config.load(a.config, overrides=json.loads(a.override) if a.override else None)
        self.undecided = self.cfg.require_decided(a.allow_undecided)
        self.log = {}
        self.key_rows = io.read_key_table(a.key, self.log)
        self.unit_of = io.unit_map(self.key_rows)
        self.video_table = io.read_video_table(a.videos, self.log, stage_allows_orig=False)
        self.roster = io.read_roster(a.roster, self.log)
        self.run_input = json.loads(pathlib.Path(a.run_input).read_text(encoding="utf-8"))
        rounds = io.read_judgments(a.data, self.log, self.cfg)
        self.rounds = io.select_rounds(rounds, self.roster, self.log)
        self.final, self.key = io.build_records(self.rounds, self.key_rows, self.cfg, self.log)
        ri = self.run_input
        concat = self.cfg.get("seed_concat")
        self.f1_seed = derive_seed(ri["f1_doc_sha256"], ri["f1_next_block_hash"], concat)
        self.f2_seed = derive_seed(ri["f2_doc_sha256"], ri["f2_next_block_hash"], concat)
        self.items = io.panel_items(self.cfg)
        self.meta = {"code_version": __version__, "redesign_sha16": REDESIGN_SHA16, "code_sha256": code_sha256(),
                     "config_sha256": self.cfg.sha256(), "undecided_switches": self.undecided,
                     "seed_f1": self.f1_seed, "seed_f2": self.f2_seed}
        self._panels = {}
        self.input_fp = f1b.judgment_fingerprint(a.data)      # F1b · 9-4 «판정 파일 지문 고정»

    def check_input_fp(self, u1):
        """U1 이 고정한 판정 파일 지문과 지금 읽은 판정 파일이 같은지(F1b) — 다르면 rc 6."""
        want = (u1.get("input_fingerprint") or {}).get("sha256")
        if want is None:
            raise StageError("U1 결과에 판정 파일 지문이 없다 — F1b 코드로 U1 을 다시 연다")
        if want != self.input_fp["sha256"]:
            raise StageError("판정 파일이 U1 때와 다르다 — U1 뒤에 바뀐 판정 파일로는 다음 단계를 열지 않는다")

    # -------------------------------------------------- 공통
    def panel(self, kind, raters, extra_items=()):
        k = (kind, tuple(raters), tuple(extra_items))
        if k not in self._panels:
            p, lg = io.build_panel(kind, self.final, self.key, self.unit_of, self.video_table, list(raters), self.cfg,
                                   self.items + list(extra_items))
            self.log.setdefault("panels", {})[kind + "|" + ",".join(raters)] = lg
            self._panels[k] = p
        return self._panels[k]

    def composition(self):
        st = rater_status(self.rounds, self.key_rows, self.roster, self.cfg)
        return st, compose(st, self.f1_seed, self.cfg, self.run_input.get("coauthor_n", 0))

    def stage_dir(self, s):
        d = self.out / s
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write_stage(self, s, res):
        d = self.stage_dir(s)
        sha = dump(res, d / "결과.json")
        prev = ORDER[ORDER.index(s) - 1] if ORDER.index(s) > 0 else None
        prev_sha = self.read_fp(prev) if prev and prev != "ADJ" else ""
        (d / "지문.txt").write_text(f"{s} {sha}\nprev {prev_sha}\ncode {self.meta['code_sha256']}\nconfig {self.meta['config_sha256']}\n",
                                    encoding="utf-8")
        return sha

    def read_fp(self, s):
        d = self.out / s
        f = d / "지문.txt"
        if not f.exists():
            raise StageError(f"{s} 의 지문 파일이 없다 — 앞 단계를 먼저 돌린다")
        want = f.read_text(encoding="utf-8").split("\n")[0].split()[1]
        got = hashlib.sha256((d / "결과.json").read_bytes()).hexdigest()
        if want != got:
            raise StageError(f"{s} 결과 파일이 지문과 다르다 — 고친 결과로는 다음 단계를 열지 않는다")
        return got

    def load_stage(self, s):
        self.read_fp(s)
        return json.loads((self.out / s / "결과.json").read_text(encoding="utf-8"))

    def require_stage(self, s, need):
        if ORDER.index(s) < ORDER.index(need):
            raise StageError(f"{s} 에서는 원 라벨을 읽지 않는다({need} 부터)")

    def orig_vector(self, s, units):
        self.require_stage(s, "U3")
        lab = io.read_orig_labels(self.a.orig, self.log)
        return OrigLabels(lab).vector(units)


# ------------------------------------------------------------------ (조정 전)
def stage_adj(ctx):
    st, comp = ctx.composition()
    p = ctx.panel(MAIN, comp["main"])
    res = adjudication_targets(p, ctx.cfg, ctx.f1_seed)
    d = ctx.stage_dir("ADJ")
    sha = write_list(res, d / "조정대상.txt", with_items=ctx.a.with_items)
    (d / "조정대상.sha256").write_text(sha + "  조정대상.txt\n", encoding="utf-8")
    summary = {"n_listed": res["n_listed"], "n_before_cap": res["n_before_cap"], "n_not_adjudicated": res["n_not_adjudicated"],
               "list_sha256": sha, "basis": res["basis"], "panel_n": comp["n_main"], "meta": ctx.meta}
    dump(summary, d / "조정_요약.json")
    return summary


# ------------------------------------------------------------------ U1
def stage_u1(ctx):
    st, comp = ctx.composition()
    gp = gate_gp(comp, ctx.run_input)
    # F1b: 보정 기록 파일(실행_입력 calibration_record.path 가 있을 때)의 지문 대조 — 다르면 G-P 멈춤(rc 7)
    calc = f1b.calibration_record_check(ctx.run_input, pathlib.Path(ctx.a.run_input).parent)
    if calc.get("checked") and not calc.get("match"):
        raise StageError(f"보정 기록 파일이 실행_입력의 record_sha256 과 다르다({calc.get('why')})", rc=7)
    # F1b · 쪽지 5 §4 69행 · §5: F2 둘째 부분의 값(실행_입력 F2 — 없으면 MS22 자리를 못 채운 자리로 센다) · 건넨 수 대조(다르면 rc 2)
    f2 = note5.f2_input(ctx.run_input, pathlib.Path(ctx.a.run_input).parent)
    f2["check"] = note5.check_f2(f2, comp, ctx.roster)
    status_counts = {"complete": comp["n_complete"], "withdrawn": comp["n_withdrawn"], "excluded": comp["n_excluded"],
                     "incomplete_active": comp["n_incomplete_active"], "not_issued": comp["n_not_issued"]}
    res = {"meta": ctx.meta, "composition": comp, "gp": gp, "rater_counts": status_counts,
           "input_check": ctx.log, "per_rater_progress": {r: {k: v for k, v in s.items() if k in ("cal_rounds_ended", "main_done", "main_flagged",
                                                                                                  "main_expected", "complete")}
                                                         for r, s in st.items()}}
    # F1b 더함(열쇠 이름은 바꾸지 않고 더하기만)
    res["input_fingerprint"] = ctx.input_fp
    res["calibration_record_file"] = calc
    res.update(u1_counts(ctx, comp["main"]))
    res["flow"] = f1b.rater_flow(st, ctx.run_input)              # F1b · 평가자 흐름(원고 필요한_열쇠 2절 — 셀 수 있는 것만)
    res["f1b_rule_values"] = {k: ctx.cfg.get(k) for k in ("na_cap", "cluster_form", "h1_auc_low_value", "h1_spread_value")}
    res["f2_input"] = f2                                          # F1b · 쪽지 5 — MS22 의 [k1] · [k2] · 건넨 수
    res["f2_note4"] = note4.f2_j(ctx.run_input, pathlib.Path(ctx.a.run_input).parent)   # 쪽지 4 §3 50행 — MS11b 의 [j]
    res["amendment_1117"] = note5.amendment_record(ctx.key_rows, ctx.rounds, ctx.out)   # 쓰지 않는 재판정 · 조정 자료(보이기만)
    ctx.write_stage("U1", res)
    return res


def u1_counts(ctx, main):
    """쪽지 2 §13 · 원고 필요한_열쇠 2절: 신고 뒤 판정 못 한 영상 수 · 쓰지 않은 회차 수 · 판정 시간(패널 요약만 · MS17)."""
    pairs, vids, secs = 0, set(), []
    for r in ctx.key_rows:
        if r["kind"] != MAIN or r["rater"] not in main:
            continue
        rec = ctx.final.get((r["rater"], r["video_id"]))
        if rec is not None and rec.get("status") == "done" and rec.get("dwell_ms") not in (None, ""):
            secs.append(float(rec["dwell_ms"]) / 1000.0)
        if rec is not None and rec.get("_any_face_flag") and rec.get("status") != "done":
            pairs += 1
            vids.add(r["video_id"])
    dropped = (ctx.log.get("rounds") or {}).get("dropped") or {}
    s = np.array(secs, float)
    return {"flags": {"videos_unrated_after_flag": len(vids), "pairs_unrated_after_flag": pairs},
            "rounds_not_used": int(sum(int(v) for v in dropped.values())),
            "rounds_not_used_by_reason": dict(sorted(dropped.items())),
            "same_save_twice": int(ctx.log.get("same_save_twice", 0)),
            "timing": {"n_pairs": int(s.size),
                       "median_seconds_per_video": float(np.median(s)) if s.size else float("nan"),
                       "iqr_seconds_per_video": [float(np.percentile(s, 25)), float(np.percentile(s, 75))] if s.size else [float("nan")] * 2,
                       "note": "panel summary only (MS17)"}}


# ------------------------------------------------------------------ U2
def stage_u2(ctx):
    u1 = ctx.load_stage("U1")
    ctx.check_input_fp(u1)
    if u1["gp"]["state"] != "pass":
        raise StageError(f"G-P 가 통과하지 않아 U2 를 열지 않는다({u1['gp']['state']})", rc=7)
    main = u1["composition"]["main"]
    p = ctx.panel(MAIN, main)
    cfg, seed = ctx.cfg, ctx.f2_seed
    B, B2 = int(cfg.k["B_confirm"]), int(cfg.k["B_secondary"])
    if ctx.a.fast:
        B, B2 = int(ctx.a.fast), int(ctx.a.fast)
    # 쪽지 4 §2: 둘째 길 문턱(δ 출력 · 실행_입력 gate_delta) — 없으면 rc 4(--allow-undecided 면 첫 길만)
    gd = note4.gate_delta_input(ctx.run_input, pathlib.Path(ctx.a.run_input).parent, ctx.f1_seed, cfg, ctx.a.allow_undecided)
    thr2 = gd["threshold"]
    gates = {}
    for it in ALPHA_GATE_ITEMS + ["G-J"]:
        g = gate_item(p, it, cfg, seed, B, "primary", threshold_second=None if it == "G-J" else thr2)
        v, _ = p.votes(it)
        tw = two_way_alpha_interval(v, seed, f"gate|{it}", B2)
        g["twoway"] = tw
        g["twoway_upper_below_gate"] = bool(tw["hi"] is not None and np.isfinite(tw["hi"]) and tw["hi"] < cfg.gate)
        g["twoway_lower_above_gate"] = bool(tw["lo"] is not None and np.isfinite(tw["lo"]) and tw["lo"] >= cfg.gate)
        g["general_sentence_allowed"] = bool(g["state"] == PASS and g.get("route") == 1 and "W2" in g["sentences"]
                                             and g["twoway_lower_above_gate"])
        gates[it] = g
    e0b2 = gate_item(p, "E0b", cfg, seed, B, "secondary", threshold_second=thr2)    # D08 «뚜렷함만»도 같은 두 길 · 같은 δ(쪽지 4 §3)
    gn2 = gate_n(p, "E0b", "secondary", cfg)
    two = {"secondary_state": e0b2["state"], "secondary_alpha": e0b2["alpha"]["point"], "gn_secondary": gn2,
           "B2": bool(gates["E0b"]["state"] != PASS and e0b2["state"] == PASS and gn2["pass"]),
           "B2_first_rule": bool(gates["E0b"]["state_first_rule"] != PASS and e0b2["state_first_rule"] == PASS and gn2["pass"]),
           "secondary_gate": {k: e0b2.get(k) for k in ("state", "state_first_rule", "route", "why", "na_proportion", "n_units",
                                                       "decision_lo", "threshold_second", "near_boundary")}}
    two["secondary_gate"]["alpha"] = {"point": e0b2["alpha"]["point"], "n_units_pairable": e0b2["alpha"]["n_units_pairable"]}
    two["secondary_gate"]["conservative"] = e0b2["side"].get("conservative")
    gn = {it: gate_n(p, it, "primary", cfg) for it in ALPHA_GATE_ITEMS if gates[it]["state"] == PASS}
    res = {"meta": ctx.meta, "panel": main, "gates": gates, "e0b_two_stage": two, "gn": gn, "B": B, "B2": B2,
           "states": {k: v["state"] for k, v in gates.items()},
           "states_first_rule": {k: v["state_first_rule"] for k, v in gates.items()},     # 쪽지 4 — 처음 고정한 규칙(첫 길만)
           "routes": {k: v.get("route") for k, v in gates.items()},
           "any_second_route": bool(any(v.get("route") == 2 for v in gates.values()) or e0b2.get("route") == 2),
           "gate_delta": gd}
    res["items"] = f1b.descriptive_items(p, cfg, seed, B2)      # F1b · 관문 밖 기술 문항(2-2 · A-5.6)
    res["flow"] = f1b.unit_flow(p, cfg)                          # F1b · STARD 19 흐름(원고 · E 필요한_열쇠 24 줄 — 이름 A)
    ctx.write_stage("U2", res)
    return res


# ------------------------------------------------------------------ U3
def stage_u3(ctx):
    u1 = ctx.load_stage("U1")
    ctx.check_input_fp(u1)
    u2 = ctx.load_stage("U2")
    main = u1["composition"]["main"]
    p = ctx.panel(MAIN, main)
    cfg, seed = ctx.cfg, ctx.f2_seed
    B, B2 = int(u2["B"]), int(u2["B2"])
    st = u2["states"]
    o = ctx.orig_vector("U3", p.units)
    n_cap = f1b.n_not_adjudicated_cap(ctx.out)
    levels = cfg.holm_levels()
    res = {"meta": ctx.meta}
    # F1b 홀수 규칙 고침(11-22 · F1a ¶3.1 · 재설계서 269): 홀수 규칙으로 뺀 사람이 있으면 ③ 은 주 패널 + 뺀 사람에서(없으면 None — 그대로)
    pL = odd_rule.loo_panel(ctx, u1["composition"], p)
    if pL is not None:
        res["loo_basis"] = odd_rule.basis(pL)
    # H1
    h1 = None
    if st["E0a"] != "low_confirmed":
        h1 = h1_main(p, o, cfg, seed, B)
        bundle = h1_bundle(p, o, cfg, seed, B2, loo_panel=pL)
    pH1 = h1["test"]["p"] if (h1 is not None and st["E0a"] == PASS) else 1.0
    h2 = h2_main(p, o, cfg, seed, st["G-J"])
    hm = holm({"H1": pH1, "H2": h2["p"]}, levels)
    res["holm"] = hm
    if h1 is not None:
        lvl = hm["H1"]["level"]
        up = h1["test"]["upper"][f"{lvl:.4f}"]["high"]
        h1["interval_decision"] = bool(np.isfinite(up) and up < cfg.gate)
        h1["p_decision"] = bool(hm["H1"]["rejected"])
        h1["decisions_agree"] = (h1["interval_decision"] == h1["p_decision"]) if st["E0a"] == PASS else None
        rv = f1b.h1_rule_values(cfg, len(main))          # F1b: 부록 B 두 규칙 — U1 에서 정해진 평가자 수의 값
        h1["rule_values_used"] = rv
        h1["sentences"] = h1_sentences(st["E0a"], h1, bundle, hm["H1"]["rejected"] and st["E0a"] == PASS, cfg, rule_values=rv)
        res["H1"] = h1
        res["H1_bundle"] = bundle
        cols = h1_columns(p, o, cfg, seed, h1, lvl, adjud_labels=adjud_labels(ctx, main, p), B2=B2, loo_panel=pL)
        # F1b 더함: ② 에 0.5 로 들어간 단위 수(쪽지 2 §13) · ⑥ 은 쪽지 5 §2 32행 뒤 «not done»(미조정 수를 붙이지 않는다)
        _, nh = prob_with_half(p.votes("E0a")[0], cfg)
        cols["②"]["n_half_by_reason"] = nh
        cols["②"]["n_half"] = int(sum(nh.values()))
        res["H1_columns"] = cols
    lv2 = hm["H2"]["level"]
    low = h2["lower"][f"{lv2:.4f}"]["low"]
    h2["interval_decision"] = bool(low > 0)
    h2["p_decision"] = bool(hm["H2"]["rejected"])
    h2["decisions_agree"] = (h2["interval_decision"] == h2["p_decision"]) if st["G-J"] == PASS else None
    res["H2"] = h2
    # 쪽지 4 §3: Holm · H1 · H2 를 처음 고정한 규칙(첫 길만)으로도 나란히 낸다(G-J 에는 둘째 길이 없다 — 판이 갈리는 것은 E0a 뿐)
    st1 = u2.get("states_first_rule") or st
    pH1_1 = h1["test"]["p"] if (h1 is not None and st1["E0a"] == PASS) else 1.0
    hm1 = holm({"H1": pH1_1, "H2": h2["p"]}, levels)
    res["holm_first_rule"] = hm1
    fr = {"states": st1, "same_as_amended": bool(st1 == st), "H1_p_used": pH1_1}
    lv2_1 = hm1["H2"]["level"]
    fr["H2"] = {"level": lv2_1, "rejected": bool(hm1["H2"]["rejected"]),
                "interval_decision": bool(h2["lower"][f"{lv2_1:.4f}"]["low"] > 0),
                "differs_from_amended": bool(hm1["H2"]["rejected"] != hm["H2"]["rejected"] or lv2_1 != lv2)}
    if h1 is not None:
        r1 = bool(hm1["H1"]["rejected"]) and st1["E0a"] == PASS
        fr["H1"] = {"level": hm1["H1"]["level"], "rejected": bool(hm1["H1"]["rejected"]),
                    "sentences": h1_sentences(st1["E0a"], h1, bundle, r1, cfg, rule_values=h1["rule_values_used"]),
                    "D": ("D18" if st1["E0a"] == "low_confirmed" else "D17" if st1["E0a"] != PASS else ("D15" if r1 else "D16"))}
    res["first_rule"] = fr
    res["H2_sensitivity"] = h2_sensitivity(p, o, cfg, seed, st["G-J"])
    res["H2_columns"] = h2_columns(p, o, cfg, seed, h2, lv2, B2=B2, loo_panel=pL)
    # F1b 더함: H2 의 ② 는 표 비율(분모 m)이라 0.5 를 넣는 단위가 없다 · ⑤ ⑥ ⑨ 는 H2 에 붙지 않는다(D25 · A-5.5 대상 밖)
    res["H2_columns"]["②"].update({"n_half": 0, "n_half_by_reason": {"tie": 0, "m_u_1_2": 0, "m_u_0": 0},
                                   "why_no_half": "8-4 ②(H2) = 가림 아닌 이유의 판정 불가 표 비율(분모 m) — 0.5 규칙이 닿지 않는다"})
    for c, why in (("⑤", "G-J 는 등급이 없다"), ("⑨", "8-4 ⑨ 는 H1 · C1 · S1 · S3 에만")):
        res["H2_columns"][c] = {"applicable": False, "why": why}
    # ⑥ — 쪽지 5 §2 32행: 모든 결과에서 «not done»(G-J 는 처음부터 조정 대상 문항도 아니었다 · A-5.5 대상 = E0a–E0d · 3의 5 문항)
    res["H2_columns"]["⑥"] = note5.col6("G-J 는 조정 대상 문항도 아니었다(A-5.5 대상 = E0a–E0d · 3의 5 문항)")
    states = {}
    scope = cfg.get("three_state_scope")  # 모호 M-33 — both | rejected_only | tested_only
    tested = {"H1": st["E0a"] == PASS, "H2": st["G-J"] == PASS}
    if h1 is not None and (scope == "both" or hm["H1"]["rejected"] or (scope == "tested_only" and tested["H1"])):
        s, why = three_state(res["H1_columns"], bool(hm["H1"]["rejected"]), "H1")
        states["H1"] = {"state": s, "why": why, "rejected": bool(hm["H1"]["rejected"]),
                        "wording": held_wording(s, bool(hm["H1"]["rejected"]), scope)}
    if scope == "both" or hm["H2"]["rejected"] or (scope == "tested_only" and tested["H2"]):
        s, why = three_state(res["H2_columns"], bool(hm["H2"]["rejected"]), "H2")
        states["H2"] = {"state": s, "why": why, "rejected": bool(hm["H2"]["rejected"]),
                        "wording": held_wording(s, bool(hm["H2"]["rejected"]), scope)}
    res["states"] = states
    if not fr["same_as_amended"] or fr["H2"]["differs_from_amended"]:
        # 처음 규칙에서의 H2 세 상태(Holm 수준이 다르면 H2 칸이 달라진다) · C1 · R 의 문장
        if fr["H2"]["differs_from_amended"]:
            c1st = h2_columns(p, o, cfg, seed, h2, lv2_1, B2=B2, loo_panel=pL)
            if scope == "both" or hm1["H2"]["rejected"] or (scope == "tested_only" and tested["H2"]):
                s_, w_ = three_state(c1st, bool(hm1["H2"]["rejected"]), "H2")
                fr["H2"]["state"] = {"state": s_, "why": w_}
        fr["C1_sentences"] = c1(p, o, cfg, seed, B2, st1["E0a"])["sentences"]
        fr["R_sentences"] = {k: v.get("sentences") for k, v in r_range(p, o, cfg, seed, B2, st1).items() if isinstance(v, dict)}
    res["C1"] = c1(p, o, cfg, seed, B2, st["E0a"])
    # F1b 더함: C1 칸(② ③ ⑥ ⑨ · 8-4) · R 칸(⑤ ⑥)
    vE, mE = p.votes("E0a")
    vL, rL = odd_rule.loo_votes(pL, p, "E0a")
    res["C1_columns"] = f1b.c1_columns(vE, np.asarray(o)[mE], main, cfg, seed, res["C1"]["mean_D"],
                                       adjA=f1b.adjud_matrix(ctx, main, p, "E0a"), n_cap=n_cap, loo_votes=vL, loo_raters=rL)
    res["R"] = r_range(p, o, cfg, seed, B2, st)
    res["R_columns"] = f1b.r_columns(ctx, main, p, o, cfg, res["R"])
    res["SC5"] = sc5_pairs(ctx, main)
    # S5 — 쪽지 5 §2 31행: 재판정을 하지 않는다 → 재판정 패널을 만들지 않고 «not done» 글자만(값 칸 없음 · §4 64행).
    # 찍힌 secondary.s5_rerating 은 열쇠 표에 재판정 줄이 있으면 기록 0건에도 available true · κ 없음을 냈다(11-16 판 · 예행).
    res["S5"] = note5.s5_not_done()
    res["cluster_sizes"] = f1b.cluster_sizes(p)
    res["sensitivity_panels"] = sensitivity_panels(ctx, u1, st, o, B2, (u2.get("gate_delta") or {}).get("threshold"))
    res["coauthor_versions"] = coauthor_versions(ctx, u1, st, o, B2)
    K = len(np.unique(p.session_coarse.astype(str)))
    sizes = np.unique(p.session_coarse.astype(str), return_counts=True)[1]
    de = []
    if h1 is not None:
        se = (h1.get("cluster_ci95") or {}).get("se")
        if se:
            de.append(de_star_row("H1", h1["kappa"] - cfg.gate, se, h1["n"], K, sizes))
    de.append(de_star_row("H2", h2["diff"], h2["cluster_se"], int(h2["n1"] + h2["n2"]), K, sizes))
    res["DE_star"] = de
    ctx.write_stage("U3", res)
    return res


def adjud_labels(ctx, main, p):
    """⑥ 조정 라벨 — 쪽지 5 §2 32행 뒤: 조정 자료를 읽지 않고 늘 None(⑥ 은 모든 결과에서 «not done» · note5.col6).
    (11-16 판은 조정 회차가 있으면 E0a 조정 다수결을 냈다.)"""
    return None


def sc5_pairs(ctx, main):
    """«얼굴이 보인다» 신고 쌍 비율(평가자–영상 쌍 · 본 판정 188편 × 패널)."""
    pairs = flagged = 0
    vids = set()
    for r in ctx.key_rows:
        if r["kind"] != MAIN or r["rater"] not in main:
            continue
        pairs += 1
        rec = ctx.final.get((r["rater"], r["video_id"]))
        if rec is not None and rec.get("_any_face_flag"):
            flagged += 1
            vids.add(r["video_id"])
    share = flagged / pairs if pairs else float("nan")
    hit = bool(pairs and share >= float(ctx.cfg.k["sc5_share"]))
    # F1b 더함: 영상 수(ETH1 의 «[N] flags» — 쌍 · 영상 둘을 함께 · 응답서 메모 3)
    return {"pairs": pairs, "flag_pairs": flagged, "flag_videos": len(vids), "share": share, "SC5": hit,
            "sentences": ["SC5", "ETH1"] if hit else ["ETH1"]}


def sensitivity_panels(ctx, u1, st, o_main_units, B2, thr2=None):
    out = {}
    for name, raters in (u1["composition"].get("sensitivity_panels") or {}).items():
        p = ctx.panel(MAIN, raters)
        o = ctx.orig_vector("U3", p.units)
        r = {"raters_n": len(raters)}
        g = gate_item(p, "E0a", ctx.cfg, ctx.f2_seed, B2, "primary", threshold_second=thr2)   # 쪽지 4 §3 — 민감도 판도 보완 뒤
        r["E0a_alpha"] = g["alpha"]["point"]
        r["E0a_state"] = g["state"]
        r["E0a_state_first_rule"] = g["state_first_rule"]
        r["E0a_route"] = g.get("route")
        if st["E0a"] != "low_confirmed":
            h = h1_main(p, o, ctx.cfg, ctx.f2_seed, B2, tag=f"H1|sens|{name}")
            r["H1_kappa"] = h["kappa"]
            r["H1_p"] = h["test"]["p"]
        h2 = h2_main(p, o, ctx.cfg, ctx.f2_seed, st["G-J"], tag=f"H2|sens|{name}")
        r["H2_diff"] = h2["diff"]
        r["H2_p"] = h2["p_ungated"]
        if name == "even_all_complete":
            # F1b 홀수 규칙 고침(11-22 · 재설계서 269 «6명 전부의 확률 라벨 판은 민감도로»): 완료 전원의 확률 라벨 판(H1 ② · H2 ② 와 같은 식)
            r["prob_label_version"] = odd_rule.prob_label_version(p, o, ctx.cfg, ctx.f2_seed, name, st["E0a"])
        out[name] = r
    return out


def coauthor_versions(ctx, u1, st, o_main, B2):
    """공저 이력 평가자 수 N 만큼 빼는 모든 판(4-2 276) — 어느 판이 누구를 뺐는지는 적지 않는다(범위와 뒤집힌 판 수만)."""
    N = int(ctx.run_input.get("coauthor_n", 0) or 0)
    main = u1["composition"]["main"]
    if N <= 0 or N >= len(main):
        return {"N": N, "versions": 0}
    alphas, kappas, flips, n = [], [], 0, 0
    p0 = ctx.panel(MAIN, main)
    base = None
    if st["E0a"] != "low_confirmed":
        base = h1_main(p0, o_main, ctx.cfg, ctx.f2_seed, B2, tag="H1|coauthor|base")
    for drop in itertools.combinations(main, N):
        keep = [r for r in main if r not in drop]
        p = ctx.panel(MAIN, keep)
        g = gate_item(p, "E0a", ctx.cfg, ctx.f2_seed, B2, "primary")
        alphas.append(g["alpha"]["point"])
        if base is not None:
            o = ctx.orig_vector("U3", p.units)
            h = h1_main(p, o, ctx.cfg, ctx.f2_seed, B2, tag="H1|coauthor|v")
            kappas.append(h["kappa"])
            lvl = ctx.cfg.holm_levels()[-1]
            dec = h["test"]["upper"][f"{lvl:.4f}"]["high"] < ctx.cfg.gate
            dec0 = base["test"]["upper"][f"{lvl:.4f}"]["high"] < ctx.cfg.gate
            flips += int(dec != dec0)
        n += 1
    return {"N": N, "versions": n, "alpha_range": [min(alphas), max(alphas)],
            "kappa_range": [min(kappas), max(kappas)] if kappas else None, "H1_flipped_versions": flips if kappas else None}


# ------------------------------------------------------------------ U4 · U5(입력 자리)
def _f(x):
    x = (x or "").strip()
    return float(x) if x != "" else float("nan")


def _i01(x):
    x = (x or "").strip()
    return int(x) if x in ("0", "1") else None


def read_s2_baseline(ctx, conds):
    """WLU_S2_기준.csv(B 기계 실험 · 메인 11-17 S2 기준 결정) → 조건 → {baseline, extra_baseline, input_copy}, 지문.
    표가 없거나 · 같은 조건 줄이 둘이거나 · WLU_파이프라인.csv 의 조건(main 밖)이 표에 없거나 · 기준 · 덧기준이 표에 없는 조건이면 rc 2
    (소리 없이 옛 규칙으로 돌아가지 않는다 · 어긋남 N-13)."""
    path = getattr(ctx.a, "s2_baseline", None)
    if not path or not pathlib.Path(path).exists():
        raise InputError("S2 기준 표(WLU_S2_기준.csv)가 없다 — B_기계실험/out 의 표를 IN 에 함께 두거나 --s2-baseline 으로 준다")
    tab = {}
    for r in io.read_csv_columns(path, ["condition", "input_copy", "baseline", "extra_baseline", "why"], (), ctx.log, "s2_baseline"):
        c = (r.get("condition") or "").strip()
        if not c:
            continue
        if c in tab:
            raise InputError(f"WLU_S2_기준.csv 에 조건 {c} 줄이 둘이다")
        tab[c] = {"baseline": (r.get("baseline") or "").strip() or None, "extra_baseline": (r.get("extra_baseline") or "").strip() or None,
                  "input_copy": (r.get("input_copy") or "").strip()}
    miss = sorted(set(conds) - {"main"} - set(tab))
    if miss:
        raise InputError(f"WLU_파이프라인.csv 의 조건 {len(miss)}개가 WLU_S2_기준.csv 에 없다: {', '.join(miss)}")
    for c in sorted(set(conds) - {"main"}):
        for k in ("baseline", "extra_baseline"):
            b = tab[c][k]
            if b is not None and b not in tab:
                raise InputError(f"WLU_S2_기준.csv 의 {c} {k} {b} 가 표의 조건이 아니다")
        if tab[c]["baseline"] is None:
            raise InputError(f"WLU_S2_기준.csv 의 조건 {c} 에 baseline 이 비었다")
    return tab, hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def read_pipeline(ctx):
    """WLU_파이프라인.csv(입력_규격 2-5 + B 출력_규격 1절의 threshold · flag) → (row_id, item_id, pipeline, condition) → 줄."""
    rows = {}
    for r in io.read_csv_columns(ctx.a.pipeline, ["row_id", "item_id", "pipeline", "condition", "score", "fail", "threshold", "flag"], (),
                                 ctx.log, "pipeline"):
        k = (r["row_id"], r["item_id"], r["pipeline"], r["condition"])
        if k in rows:
            raise InputError("WLU_파이프라인.csv 에 같은 (row_id, item_id, pipeline, condition) 줄이 둘이다")
        rows[k] = {"fail": r["fail"] == "1", "score": _f(r.get("score")),
                   "threshold": (_f(r["threshold"]) if (r.get("threshold") or "").strip() else None),
                   "flag": _i01(r.get("flag"))}
    return rows


def read_rowmap(ctx):
    """--rowmap(칸 vid · row_id) → {vid: row_id}. S3 두 표에 row_id 칸이 없을 때만 쓴다(B 출력_규격 0절의 잇기). 같은 vid 두 줄이면 rc 2."""
    if not getattr(ctx.a, "rowmap", None):
        return None
    return io.read_rowmap(ctx.a.rowmap, ctx.log)


def _s3_rid(r, rowmap, what):
    """S3 표 한 줄의 row_id — row_id 칸 › rowmap(vid) › vid 그대로(모의 꼴). rowmap 을 줬는데 vid 가 없으면 rc 2(소리 없이 빠지지 않게)."""
    rid = (r.get("row_id") or "").strip()
    if rid:
        return rid
    vid = (r.get("vid") or "").strip()
    if rowmap is not None:
        if vid not in rowmap:
            raise InputError(f"{what} 의 vid 가 --rowmap 에 없다 — 대응표를 확인한다")
        return rowmap[vid]
    return vid


def read_s3(ctx):
    rows, video = {}, {}
    rowmap = read_rowmap(ctx)
    if ctx.a.s3:
        for r in io.read_csv_columns(ctx.a.s3, ["row_id", "vid", "item_id", "verdict_js", "verdict_py", "feat_js", "feat_py", "tol",
                                                "threshold", "frames_total", "frames_done", "fail"], (), ctx.log, "s3"):
            rid = _s3_rid(r, rowmap, "S3_브라우저.csv")
            k = (rid, r["item_id"])
            if k in rows:
                raise InputError("S3_브라우저.csv 에 같은 (row_id, item_id) 줄이 둘이다")
            fj, fp_ = _f(r.get("feat_js")), _f(r.get("feat_py"))
            rows[k] = {"verdict_js": _i01(r.get("verdict_js")), "verdict_py": _i01(r.get("verdict_py")),
                       "feat_js": fj if np.isfinite(fj) else None, "feat_py": fp_ if np.isfinite(fp_) else None,
                       "tol": (_f(r["tol"]) if (r.get("tol") or "").strip() else None),
                       "threshold": (_f(r["threshold"]) if (r.get("threshold") or "").strip() else None),
                       "frames_total": _f(r.get("frames_total")) if (r.get("frames_total") or "").strip() else None,
                       "frames_done": _f(r.get("frames_done")) if (r.get("frames_done") or "").strip() else None,
                       "fail": (r.get("fail") or "").strip() == "1"}
    if ctx.a.s3_video:
        for r in io.read_csv_columns(ctx.a.s3_video, ["row_id", "vid", "opened", "app_gate", "app_verdict", "frames_total", "frames_done"], (),
                                     ctx.log, "s3_video"):
            rid = _s3_rid(r, rowmap, "S3_브라우저_영상.csv")
            if rid in video:
                raise InputError("S3_브라우저_영상.csv 에 같은 영상 줄이 둘이다")
            video[rid] = {"opened": _i01(r.get("opened")), "app_gate": _i01(r.get("app_gate")), "app_verdict": _i01(r.get("app_verdict")),
                          "frames_total": _f(r.get("frames_total")) if (r.get("frames_total") or "").strip() else None,
                          "frames_done": _f(r.get("frames_done")) if (r.get("frames_done") or "").strip() else None}
    return rows, video


def stage_u4(ctx):
    u1 = ctx.load_stage("U1")
    ctx.check_input_fp(u1)
    u2 = ctx.load_stage("U2")
    ctx.load_stage("U3")
    main = u1["composition"]["main"]
    p = ctx.panel(MAIN, main)
    res = {"meta": ctx.meta}
    cfg, seed, B2 = ctx.cfg, ctx.f2_seed, int(u2["B2"])
    st = u2["states"]
    b2 = bool((u2.get("e0b_two_stage") or {}).get("B2"))
    # F1b 홀수 규칙 고침(11-22): S1 · S3 의 ③ 도 주 패널 + 홀수 규칙으로 뺀 사람에서(뺀 사람이 없으면 None — 그대로)
    pL = odd_rule.loo_panel(ctx, u1["composition"], p)
    if pL is not None:
        res["loo_basis"] = odd_rule.basis(pL)
    de = []
    need = {p.rep_row.get(u, u) for u in p.units}
    if ctx.a.pipeline:
        rows = read_pipeline(ctx)
        # F1b: 잇기 확인 — 패널 단위마다 main 조건 줄이 있어야 한다(실패도 줄로 남는다 · A-2.6). 없으면 row_id 잇기가 어긋난 것 → rc 2
        have = {k[0] for k in rows if k[3] == "main"}
        miss = len(need - have)
        if miss:
            raise InputError(f"WLU_파이프라인.csv 에 패널 단위 {miss}/{len(need)}개의 main 줄이 없다 — row_id 잇기(B merge_out --rowmap)를 확인한다")
        # F1b: S1 = D06 의 문항(E0a 전체 · E0b 허벅지 · E0c 팔) · 칸 전부 · 세 상태 · 민감도 판(찍힌 secondary.s1 은 E0b · E0c · E0d 였다)
        s1r = f1b.s1_f1b(ctx, main, p, rows, cfg, seed, B2, st, b2, loo_panel=pL)
        n_rep = sum(1 for it, v in s1r.items() if isinstance(v, dict) and any(isinstance(v.get(pl), dict) and "auc" in v[pl] for pl in f1b.PIPELINES))
        n_nd = sum(1 for it, v in s1r.items() if isinstance(v, dict) for pl in f1b.PIPELINES
                   if isinstance(v.get(pl), dict) and v[pl].get("precision") == "not_determinable")
        res["S1"] = dict(s1r, n_items_reported=n_rep, n_not_determinable=n_nd)
        de += [v["DE_star"] for v in s1r.values() if isinstance(v, dict) and v.get("DE_star")]
        s2tab, s2sha = read_s2_baseline(ctx, {k[3] for k in rows})
        res["S2"] = f1b.s2_f1b(rows, p, cfg, st, vt=ctx.video_table, baseline=s2tab)
        res["S2"]["baseline_table_sha256"] = s2sha
        # 덧붙임(메인 11-16 21:42): B 의 s2_flips 가 쓸 세션 군집 표 — row_id · cluster(거친 판). 영상 열쇠 · 경로 없음
        sc = sorted((r, str(v.get("session_coarse") or "")) for r, v in ctx.video_table.items())
        (ctx.stage_dir("U4") / "S2_세션군집표.csv").write_text("row_id,cluster\n" + "".join(f"{r},{c}\n" for r, c in sc), encoding="utf-8")
        o = ctx.orig_vector("U4", p.units)
        # ⑥ 조정 라벨(A-5.5 — 2차 결과 옆에도): S4 의 문항마다 같은 행 차례의 조정 라벨
        adj4 = {it: f1b.adjud_label(f1b.adjud_matrix(ctx, main, p, it), cfg) for it in f1b.S1_ITEMS if st.get(it) == "pass"}
        res["S4"] = f1b.s4_f1b(p, rows, o[p.unit_mask("E0a")], cfg, st, adj=adj4, n_cap=f1b.n_not_adjudicated_cap(ctx.out))
        top = ((res["S4"]["items"].get("E0a") or {}).get("mediapipe") or {})
        for k in ("false_alarms_per_100", "ppv", "npv"):
            res["S4"][k] = top.get(k)
    else:
        why = "WLU_파이프라인.csv 없음(다른 갈래의 표)"
        res["S1"] = {"available": False, "why": why}
        res["S2"] = {"available": False, "why": why}
        res["S4"] = {"available": False, "why": why}
    if ctx.a.s3 or ctx.a.s3_video:
        s3rows, s3video = read_s3(ctx)
        for what, have in (("S3_브라우저.csv", {k[0] for k in s3rows} if ctx.a.s3 else None),
                           ("S3_브라우저_영상.csv", set(s3video) if ctx.a.s3_video else None)):
            if have is not None and need - have:
                raise InputError(f"{what} 에 패널 단위 {len(need - have)}/{len(need)}개의 줄이 없다 — row_id 칸 또는 --rowmap(vid,row_id)으로 잇는다")
        res["S3"] = f1b.s3_f1b(ctx, main, p, s3rows, s3video, cfg, seed, B2, st, loo_panel=pL)
        de += [v["DE_star"] for v in res["S3"]["items"].values() if v.get("DE_star")]
    else:
        res["S3"] = {"available": False, "why": "S3_브라우저.csv · S3_브라우저_영상.csv 없음(다른 갈래의 표)"}
    res["DE_star"] = de
    ctx.write_stage("U4", res)
    return res


def read_h3_rows(ctx, path, what, flag):
    """D 꼴 H3 표를 읽는다. 어댑터(h3_adapter)가 낸 파일이면 `flag`(in_main · in_sens) 칸이 모두 1 이어야 한다(갈래가 섞이면 rc 2)."""
    cols = ["performer", "video_key", "r1", "r2", "r3", "score_ref", "score_dep", "fail_ref", "fail_dep", "condition", flag]
    raw = io.read_csv_columns(path, cols, (), ctx.log, what)
    if raw and flag in raw[0] and any(r[flag].strip() != "1" for r in raw):
        raise InputError(f"{what}: {flag} 가 1 이 아닌 줄이 있다 — 갈래가 섞인 H3 표는 읽지 않는다(어댑터 출력을 그대로 둔다)")
    rows = []
    for r in raw:
        rows.append({"performer": r["performer"], "r1": float(r["r1"]), "r2": float(r["r2"]), "r3": float(r["r3"]),
                     "score_ref": float(r["score_ref"]) if r["score_ref"] else float("nan"),
                     "score_dep": float(r["score_dep"]) if r["score_dep"] else float("nan"),
                     "fail_ref": r["fail_ref"] == "1", "fail_dep": r["fail_dep"] == "1", "condition": r.get("condition", "")})
    return rows


def stage_u5(ctx):
    u1 = ctx.load_stage("U1")
    ctx.check_input_fp(u1)
    ctx.load_stage("U4")
    res = {"meta": ctx.meta}
    gmi = ctx.run_input.get("g_m")
    if not isinstance(gmi, dict) or not isinstance(gmi.get("pass"), bool):
        # F1b: 기본값 True 로 E 칸에 들어가던 길을 막는다(G-M 결과는 F0b 에 섰다 — X3 이면 pass=false 를 적는다)
        raise InputError("실행_입력.json 에 g_m({\"pass\": true|false}) 이 없다 — G-M 결과(F0b · X3 이면 false)를 적는다")
    gm = gmi["pass"]
    if ctx.a.h3:
        from .external import h3, h3_cell, h3_state
        rows = read_h3_rows(ctx, ctx.a.h3, "h3", "in_main")
        B = int(ctx.cfg.k["B_confirm"]) if not ctx.a.fast else int(ctx.a.fast)
        B2 = int(ctx.cfg.k["B_secondary"]) if not ctx.a.fast else int(ctx.a.fast)
        m = h3(rows, ctx.cfg, ctx.f2_seed, B)
        cc = h3(rows, ctx.cfg, ctx.f2_seed, B, mode="complete")
        adv = h3(rows, ctx.cfg, ctx.f2_seed, B, mode="adverse")
        sens = h3(rows, ctx.cfg, ctx.f2_seed, B, dichotomy="one_below_1")
        strict = h3(rows, ctx.cfg, ctx.f2_seed, B, dichotomy="two_zero")
        cols, strict_col, rng = f1b.h3_columns(rows, ctx.cfg, ctx.f2_seed, m)
        state = h3_state(m, list(cols.values()), cc)
        extras = f1b.h3_extras(rows, ctx.cfg, ctx.f2_seed, B2, m)
        # 열쇠 더함(응답서 `U5.H3.delta_auc` · 원고 필요한_열쇠 1절의 이름) — 값은 h3() 그대로
        m["delta_auc"] = {"value": m["delta"], "lower": m["lower"], "upper": m["upper"], "level": "one-sided 97.5%", "mdd": m["mdd"],
                          "label": "secondary description (X3)" if not gm else "prespecified estimate"}
        m.update({"n_videos": len(rows), "n_performers": m["K"], "auc_reference": m["auc_ref"], "auc_deployed": m["auc_dep"],
                  "dauc": m["delta"], "lower_975": m["lower"], "dauc_complete_case": cc["delta"], "dauc_adverse": adv["delta"],
                  "share_from_failure_pairs": extras["delta_split"]["from_pairs_with_failure"]})
        sizes = np.unique(np.array([r["performer"] for r in rows]).astype(str), return_counts=True)[1]
        res.update({"H3": m, "H3_complete": cc, "H3_adverse": adv, "H3_one_below": sens, "H3_strict_descriptive": strict,
                    "H3_columns": cols, "H3_strict_column": strict_col, "H3_delta_range": rng, "H3_extras": extras,
                    "cell": h3_cell(m, cc, ctx.cfg, gm), "state": state,
                    "S6": {"run": False, "why": "X3 — 48편 모듈은 하지 않는다(A-5.9 · A-5.16)"} if not gm else {"run": False, "why": "D6 (다) 아님"},
                    "DE_star": [de_star_row("H3", m["delta"], m["se"], len(rows), m["K"], sizes)]})
        # F1b H1(11-18): 민감도 (가) 집합(in_sens · 122편 · 24명 — F1a ¶2.4 · 재설계서 191행) — 주 규칙(pair_rule · two_below_1) 그대로
        hs = getattr(ctx.a, "h3_sens", None)
        if hs:
            srows = read_h3_rows(ctx, hs, "h3_sens", "in_sens")
            ms = h3(srows, ctx.cfg, ctx.f2_seed, B)
            ms.update({"n_videos": len(srows), "n_performers": ms["K"], "label": "sensitivity set (가) — in_sens"})
            res["H3_sensitivity_set"] = ms
        else:
            res["H3_sensitivity_set"] = {"available": False, "why": "H3_봉인출력_민감도.csv 없음(어댑터 h3_adapter 가 냄)"}
    else:
        res["H3"] = {"available": False, "why": "H3_봉인출력.csv 없음(봉인 — 이 담당은 열지 않는다)"}
    res["g_m"] = {"pass": gm}
    ctx.write_stage("U5", res)
    return res


def stage_u6(ctx):
    """U6 탐색(X · 9-4): ⑦ Dawid–Skene — H1 의 기대 κ · 관문을 넘지 못한 S1 문항의 확률 라벨 기대 AUC(8-4 ⑦)."""
    u1 = ctx.load_stage("U1")
    ctx.check_input_fp(u1)
    u2 = ctx.load_stage("U2")
    ctx.load_stage("U5")
    main = u1["composition"]["main"]
    p = ctx.panel(MAIN, main)
    o = ctx.orig_vector("U6", p.units)
    res = {"meta": ctx.meta, "label": "exploratory (X) — 탐색 · 문장 없음"}
    vE, mE = p.votes("E0a")
    res["H1_⑦"] = f1b.ds_expected_kappa(vE, np.asarray(o)[mE], ctx.f2_seed, "H1")
    res["S1_⑦_failed_gate"] = {}
    if ctx.a.pipeline:
        rows = read_pipeline(ctx)
        for item in f1b.S1_ITEMS:
            if u2["states"].get(item) == "pass":
                continue
            key = f1b._rows_for(rows, item)
            if key is None:
                continue
            v, mask = p.votes(item)
            rep = [p.rep_row.get(u, u) for u in p.units[mask]]
            ent = {}
            for pl in f1b.PIPELINES:
                sc, fl, _, n_blank = f1b._scores(rows, rep, key, pl, "main")
                ent[pl] = ({"available": False, "why": "연속 점수 없음"} if n_blank else
                           f1b.ds_expected_auc(v, np.where(fl, 0.0, sc), fl, ctx.f2_seed, f"S1|{item}|{pl}"))
            res["S1_⑦_failed_gate"][item] = ent
    # F1b X(11-18): 다중 우주 1,080 갈래(WLU · H1 κ) + H3 6 갈래 — 탐색 · 문장 없음(multiverse.py 머리 X-1–X-11)
    from . import multiverse as mv
    st, comp = ctx.composition()
    B2 = int(ctx.cfg.k["B_secondary"]) if not ctx.a.fast else int(ctx.a.fast)
    wl = mv.run_wlu(ctx, comp, st, B2)
    d = ctx.stage_dir("U6")
    res["X_multiverse"] = {"WLU": {k: v for k, v in wl.items() if k != "rows"},
                           "WLU_rows_sha256": write_rows(d / "X_다중우주_WLU.csv", wl["rows"])}
    if ctx.a.h3:
        hr = mv.run_h3(read_h3_rows(ctx, ctx.a.h3, "h3_x", "in_main"), ctx.cfg, ctx.f2_seed, B2)
        res["X_multiverse"]["H3"] = {k: v for k, v in hr.items() if k != "rows"}
        res["X_multiverse"]["H3_rows_sha256"] = write_rows(d / "X_다중우주_H3.csv", hr["rows"])
    else:
        res["X_multiverse"]["H3"] = {"available": False, "why": "H3_봉인출력.csv 없음"}
    ctx.write_stage("U6", res)
    return res


def write_rows(path, rows):
    """갈래 표 CSV(차례 = 갈래 번호) · sha256 을 돌려준다. 수는 repr(같은 값이면 같은 바이트)."""
    import csv
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else (repr(r[k]) if isinstance(r.get(k), float) else r.get(k))) for k in cols})
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


STAGE_FN = {"ADJ": stage_adj, "U1": stage_u1, "U2": stage_u2, "U3": stage_u3, "U4": stage_u4, "U5": stage_u5, "U6": stage_u6}
