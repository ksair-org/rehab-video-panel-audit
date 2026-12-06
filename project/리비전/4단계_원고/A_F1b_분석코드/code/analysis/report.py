"""결과 표 · 그림 · 문장 출력(6-8 «분석 코드 전체 → 그림 · 표 → 원고»).

그림은 벡터 PDF + 600 dpi PNG(프로젝트 지침) · 메타데이터 시각을 지워 바이트가 재현되게 한다.
표는 CSV(UTF-8) · 문장은 «D 줄 · 문장 번호: 문장» 꼴의 md 와 json.
영상 번호 · 원 라벨 · 평가자 이름은 어느 출력에도 넣지 않는다(평가자는 기호만 · 개인 값은 분포 요약만).
"""
import csv
import json
import pathlib

import numpy as np

from . import note4, note5, odd_sentence, scenario, sentences
from .io_tool import InputError

PDF_META = {"CreationDate": None, "ModDate": None, "Producer": None, "Creator": None}
PNG_META = {"Software": None}


def _f(x):
    return "" if x is None else (f"{x:.4f}" if isinstance(x, float) else str(x))


def tables(res, out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    if "U2" in res:
        p = out / "표_관문.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["item", "state", "alpha", "decision_lo", "decision_hi", "video_lo", "coarse_lo", "fine_lo", "na_proportion", "na_cap",
                        "n_units", "flags", "twoway_lo", "twoway_hi", "sentences",
                        "state_first_rule", "route", "conservative_lower", "threshold_second"])     # 쪽지 4 — 끝에 더함
            for it, g in res["U2"]["gates"].items():
                a = g["alpha"]
                w.writerow([it, g["state"], _f(a["point"]), _f(g["decision_lo"]), _f(g["decision_hi"]), _f(a["video"]["lo"]),
                            _f((a.get("coarse") or {}).get("lo")), _f((a.get("fine") or {}).get("lo")), _f(g["na_proportion"]), _f(g["na_cap"]),
                            g["n_units"], len(g["flags"]), _f(g["twoway"]["lo"]), _f(g["twoway"]["hi"]), " ".join(g["sentences"]),
                            g.get("state_first_rule", g["state"]), _f(g.get("route")),
                            _f(((g.get("side") or {}).get("conservative") or {}).get("lower")), _f(g.get("threshold_second"))])
        files.append(p)
    if "U3" in res:
        u3 = res["U3"]
        p = out / "표_가설.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["hypothesis", "estimate", "p", "holm_rank", "holm_level", "rejected", "interval_decision", "decisions_agree", "state"])
            if "H1" in u3:
                h = u3["H1"]
                hm = u3["holm"]["H1"]
                w.writerow(["H1", _f(h["kappa"]), _f(h["test"]["p"]), hm["rank"], _f(hm["level"]), hm["rejected"], h.get("interval_decision"),
                            h.get("decisions_agree"), (u3["states"].get("H1") or {}).get("state", "")])
            h = u3["H2"]
            hm = u3["holm"]["H2"]
            w.writerow(["H2", _f(h["diff"]), _f(h["p"]), hm["rank"], _f(hm["level"]), hm["rejected"], h.get("interval_decision"),
                        h.get("decisions_agree"), (u3["states"].get("H2") or {}).get("state", "")])
        files.append(p)
        p = out / "표_DE별표.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["result", "theta", "se", "DE_star", "per_cluster", "rho_star", "size_cv"])
            # F1b: A-3 의 줄 전부(H1 · H2 · S1 통과 문항마다 · S3 · H3) — U4 · U5 가 있으면 이어 붙인다
            for s in ("U3", "U4", "U5"):
                for r in (res.get(s) or {}).get("DE_star", []) or []:
                    w.writerow([r["result"], _f(r["theta"]), _f(r["se"]), _f(r["DE_star"]), _f(r["per_cluster"]), _f(r["rho_star"]),
                                _f(r["size_cv"])])
        files.append(p)
        # F1b · 쪽지 5 §4 64행: S5 는 값 칸을 비우고 «S5 re-rating (not done: amendment of 17 November 2026)» 글자만
        p = out / "표_S5.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["result", "value", "interval", "n", "state"])
            s5 = u3.get("S5") or {}
            w.writerow([s5.get("label", note5.S5_LABEL), "", "", "", note5.NOT_DONE if s5.get("not_done") else ""])
        files.append(p)
    files += tables_f1b(res, out)
    return files


def _g(d, *ks):
    for k in ks:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def tables_f1b(res, out):
    """F1b 표: 관문 밖 기술 문항 · 라벨 불확실성 칸(결과마다) · 군집 크기 · S1~S4 · H3(값만 · 영상 번호 · 평가자 이름 없음)."""
    files = []
    if "U2" in res and res["U2"].get("items"):
        p = out / "표_기술문항.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["item", "exercise", "n_units", "alpha", "interval_lo", "interval_hi", "na_proportion", "majority_pos", "majority_neg"])
            for it, d in res["U2"]["items"].items():
                w.writerow([it, d["exercise"] or "", d["n_units"], _f(d["alpha"]), _f(d["interval_lo"]), _f(d["interval_hi"]),
                            _f(d["na_proportion"]), d["majority_pos"], d["majority_neg"]])
        files.append(p)
    rows = []

    def col_row(name, cols, state):
        vals = []
        for c in ("①", "②", "③", "④", "⑤", "⑥", "⑧", "⑨"):
            x = cols.get(c) or {}
            if x.get("not_done"):                       # 쪽지 5 §2 32행: ⑥ 은 «not done» — ⑤ 의 «n/a»(해당 없음)와 다른 글자
                vals.append(note5.NOT_DONE)
                continue
            if c == "③":
                vals.append(f"{x.get('k_flipped', '')}/{x.get('m', '')}" if x else "")
            elif c == "④":
                vals.append(f"{_f(x.get('lo'))}–{_f(x.get('hi'))}" if x and x.get("lo") is not None else "")
            elif c == "⑨":
                a, b = _g(x, "as_incorrect"), _g(x, "as_correct")
                vk = "value" if isinstance(a, dict) and "value" in a else "kappa"
                vals.append(f"{_f(_g(a, vk))} / {_f(_g(b, vk))}" if a else "")
            else:
                v = x.get("value", x.get("kappa", x.get("diff")))
                vals.append("n/a" if x.get("applicable") is False or x.get("available") is False else _f(v))
        rows.append([name] + vals + [state or ""])

    u3 = res.get("U3") or {}
    if u3:
        if u3.get("H1_columns"):
            col_row("H1", u3["H1_columns"], _g(u3, "states", "H1", "state"))
        if u3.get("H2_columns"):
            col_row("H2", u3["H2_columns"], _g(u3, "states", "H2", "state"))
        if u3.get("C1_columns"):
            col_row("C1", u3["C1_columns"], "")
    u4 = res.get("U4") or {}
    for it, v in (u4.get("S1") or {}).items():
        if isinstance(v, dict) and v.get("label_based"):
            for pl in ("mediapipe", "rtmpose"):
                x = v.get(pl)
                if isinstance(x, dict) and x.get("columns"):
                    col_row(f"S1 {it} {pl}", x["columns"], _g(x, "state", "state"))
    for it, v in ((u4.get("S3") or {}).get("items") or {}).items():
        if isinstance(v, dict) and v.get("columns"):
            col_row(f"S3 {it}", v["columns"], _g(v, "state", "state"))
    if rows:
        p = out / "표_라벨칸.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["result", "c1_majority", "c2_probability", "c3_leave_one_out_flipped", "c4_band", "c5_marked_only",
                        "c6_adjudicated", "c8_unanimous", "c9_filled_incorrect_correct", "state"])
            w.writerows(rows)
        files.append(p)
    if u3.get("cluster_sizes"):
        p = out / "표_군집크기.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["version", "stratum", "K", "n_units", "min", "median", "max", "cv", "cv_below_0_23"])
            for ver, tab in u3["cluster_sizes"].items():
                for s, d in tab.items():
                    w.writerow([ver, s, d.get("K", ""), d.get("n_units", ""), d.get("min", ""), _f(d.get("median")), d.get("max", ""),
                                _f(d.get("cv")), d.get("eldridge_cv_below_0_23", "")])
        files.append(p)
    if isinstance(u4.get("S1"), dict) and any(isinstance(v, dict) and v.get("label_based") for v in u4["S1"].values()):
        p = out / "표_S1.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["item", "pipeline", "auc", "lo", "hi", "width", "precision", "n_pos", "n_neg", "fail_share", "delta_ref_minus_dep", "mdd"])
            for it, v in u4["S1"].items():
                if not (isinstance(v, dict) and v.get("label_based")):
                    continue
                for pl in ("mediapipe", "rtmpose"):
                    x = v.get(pl) or {}
                    if "auc" not in x:
                        w.writerow([it, pl, "", "", "", "", x.get("why", ""), "", "", "", "", ""])
                        continue
                    w.writerow([it, pl, _f(x["auc"]), _f(x["lo"]), _f(x["hi"]), _f(x["width"]), x["precision"], x["n_pos"], x["n_neg"],
                                _f(x["fail_share"]), _f(_g(v, "delta", "rtmpose_minus_mediapipe")), _f(_g(v, "delta", "mdd"))])
        files.append(p)
    if isinstance(u4.get("S2"), dict) and u4["S2"].get("by_condition") is not None:
        p = out / "표_S2.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            # 끝 칸 둘(11-18 · 더하기만): comparison(primary / extra_vs_<기준>_first_impl) · verdict — 덧칸은 요약 셈에 넣지 않는다
            w.writerow(["condition", "pipeline_item", "baseline", "n", "flips", "de_used", "upper", "equivalent", "fail_condition", "fail_baseline",
                        "comparison", "verdict"])

            def _row(c, k, e, comp):
                w.writerow([c, k, e.get("baseline"), e.get("n"), e.get("flips"), _f(e.get("de_used")), _f(e.get("upper")), e.get("equivalent"),
                            e.get("fail_condition"), e.get("fail_baseline"), comp, e.get("verdict")])
            for c, ent in u4["S2"]["by_condition"].items():
                for k, e in ent.items():
                    if not isinstance(e, dict) or k in ("available", "why"):
                        continue
                    if k == "extra":
                        for k2, e2 in e.items():
                            if isinstance(e2, dict):
                                _row(c, k2, e2, e2.get("comparison"))
                        continue
                    _row(c, k, e, "primary")
        files.append(p)
    if isinstance(u4.get("S3"), dict) and u4["S3"].get("items") is not None:
        p = out / "표_S3.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["item", "verdict_source", "n_compared", "n_no_verdict", "agreement", "sensitivity", "sens_wilson", "specificity",
                        "spec_wilson", "kappa", "state"])
            for it, v in u4["S3"]["items"].items():
                if not v.get("label_based"):
                    w.writerow([it, "", "", "", "", "", "", "", "", "", v.get("why", "")])
                    continue
                w.writerow([it, v["verdict_source"], v["n_compared"], v["n_no_verdict"], _f(_g(v, "agreement", "value")),
                            _f(_g(v, "sensitivity", "value")), " to ".join(_f(x) for x in _g(v, "sensitivity", "wilson") or []),
                            _f(_g(v, "specificity", "value")), " to ".join(_f(x) for x in _g(v, "specificity", "wilson") or []),
                            _f(v.get("kappa")), _g(v, "state", "state") or ""])
        files.append(p)
    if isinstance(u4.get("S4"), dict) and u4["S4"].get("items") is not None:
        p = out / "표_S4.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["item", "pipeline", "prevalence", "sensitivity", "specificity", "ppv", "npv", "false_alarms_per_100", "spec_at_sens_0.80",
                        "spec_at_sens_0.90", "n_fail"])
            for it, v in u4["S4"]["items"].items():
                for pl in ("mediapipe", "rtmpose"):
                    x = v.get(pl) if isinstance(v, dict) else None
                    if not isinstance(x, dict) or "ppv" not in x:
                        continue
                    w.writerow([it, pl, _f(x["prevalence"]), _f(x["sensitivity"]), _f(x["specificity"]), _f(x["ppv"]), _f(x["npv"]),
                                _f(x["false_alarms_per_100"]), _f(x["spec_at_sens_0.80"]), _f(x["spec_at_sens_0.90"]), x["n_fail"]])
        files.append(p)
    u5 = res.get("U5") or {}
    if isinstance(u5.get("H3"), dict) and "delta" in u5["H3"]:
        p = out / "표_H3.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["version", "auc_reference", "auc_deployed", "delta", "lower_975", "upper_975", "mdd", "K"])
            for name in ("H3", "H3_complete", "H3_adverse", "H3_one_below", "H3_strict_descriptive"):
                h = u5.get(name) or {}
                if "delta" in h:
                    w.writerow([name, _f(h["auc_ref"]), _f(h["auc_dep"]), _f(h["delta"]), _f(h["lower"]), _f(h["upper"]), _f(h["mdd"]), h["K"]])
            for name, c in (u5.get("H3_columns") or {}).items():
                w.writerow([f"column:{name}", "", "", _f(c.get("delta")), "", "", "", ""])
        files.append(p)
    return files


def figures(res, out):
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["svg.hashsalt"] = "f1b"
    matplotlib.rcParams["pdf.fonttype"] = 42
    import matplotlib.pyplot as plt
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    if "U2" in res:
        g = res["U2"]["gates"]
        items = list(g)
        fig, ax = plt.subplots(figsize=(4.8, 2.6))
        for k, it in enumerate(items):
            a = g[it]["alpha"]
            lo, hi = g[it]["decision_lo"], g[it]["decision_hi"]
            pt = a["point"]
            if pt is None:
                ax.text(0.0, k, "α undefined", va="center", fontsize=7)
                continue
            if lo is not None and hi is not None:
                ax.plot([lo, hi], [k, k], color="0.2", lw=1.2)
            ax.plot([pt], [k], "o", color="0.1", ms=4)
            ax.text(1.02, k, g[it]["state"].replace("_", " "), va="center", fontsize=7, transform=ax.get_yaxis_transform())
        ax.axvline(0.40, color="0.5", ls="--", lw=0.8)
        ax.set_yticks(range(len(items)))
        ax.set_yticklabels(items, fontsize=8)
        ax.set_xlim(-0.2, 1.0)
        ax.set_xlabel("Krippendorff α (decision interval: lower of video/cluster · higher of upper bounds)", fontsize=7)
        ax.invert_yaxis()
        fig.tight_layout()
        pdf, png = out / "그림_관문.pdf", out / "그림_관문.png"
        fig.savefig(pdf, metadata=PDF_META)
        fig.savefig(png, dpi=600, metadata=PNG_META)
        plt.close(fig)
        files += [pdf, png]
    if "U3" in res:
        h = res["U3"]["H2"]
        fig, ax = plt.subplots(figsize=(3.4, 2.4))
        ax.bar([0, 1], [h["p1"], h["p2"]], color=["0.35", "0.7"], width=0.6)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["published «incorrect»", "published «correct»"], fontsize=7)
        ax.set_ylabel("unjudgeable (non-occlusion reasons)", fontsize=7)
        ax.set_ylim(0, max(0.05, 1.3 * max(h["p1"] or 0, h["p2"] or 0)))
        fig.tight_layout()
        pdf, png = out / "그림_H2.pdf", out / "그림_H2.png"
        fig.savefig(pdf, metadata=PDF_META)
        fig.savefig(png, dpi=600, metadata=PNG_META)
        plt.close(fig)
        files += [pdf, png]
    return files


def sentence_output(res, out, sent_path, table_path):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tr = scenario.trace(res)
    # F1b MS25(메인 결정 11-22 18시대): 뺀 사람이 없으면 odd 는 None 이고 아래 odd_sentence 줄은 출력을 바꾸지 않는다
    odd = odd_sentence.decide(res, tr)
    tr = odd_sentence.amend_trace(tr, odd)                     # 완료 6 · 제외 0: D01 의 MS14 / MS15 바로 뒤에 MS25
    sents0, s_sha = sentences.load_sentences(sent_path)
    # F1b · 쪽지 5 §4: 찍힌 문장 표에 글자 바꿈(W3 · WC · T0 · T1 · T2 · T4 · MS19) · MS21 빼기 · MS22–MS24 더하기 — 어긋나면 rc 2
    sents, amend = note5.amend_sentences(sents0)
    sents = note4.amend_sentences(sents)                       # 쪽지 4 §3: W8 · MS11b 더함
    sents = odd_sentence.amend_sentences(sents)                # F1b: MS25(3절)
    table, t_sha = sentences.load_decision_table(table_path)
    table = note4.amend_table(table)                           # 쪽지 4 §3: D04 · D08 에 W8
    table = odd_sentence.amend_table(table)                    # F1b: D01 에 MS25
    bad = sentences.check_trace(tr, table)
    h1w_bad = sentences.check_h1w(tr, sents)
    vals = sentences.values_from(res)
    vals.update(note4.w8_values(res))
    vals.update(odd_sentence.values(odd))                      # F1b: MS25 의 [m_e] = n_complete([m] 은 _global m = n_main)
    lines, unfilled_f1a, missing = sentences.render(tr, sents, vals)
    n5_lines, n5_unfilled, n5_info = note5.section(res, sents)
    n4_lines, n4_unfilled, n4_info = note4.section(res, sents)
    od_lines, od_info = odd_sentence.section(odd, sents, vals)     # 뺀 사람이 없으면 ([], None)
    unfilled = sorted(set(unfilled_f1a) | set(n5_unfilled) | set(n4_unfilled))     # 조용히 비우지 않는다 — 쪽지 5 자리도 «unfilled» 로 센다
    md = ["# 문장 출력(고정 코드가 낸 갈래 · 문장)", "", f"- 문장 표 sha256 앞 16자 `{s_sha[:16]}` · 한 장 표 `{t_sha[:16]}`"
          + f" · 쪽지 5 `{note5.NOTE5_SHA256[:16]}`(글자 바꿈 {len(amend['amended'])}줄 · 뺀 줄 {len(amend['removed'])} · 더한 줄 {len(amend['added'])})",
          f"- 한 장 표와 어긋난 D 줄: {len(bad)}" + ("".join(f" · {d} {why}" for d, why in bad)),
          f"- «with this panel»(548)이 빠진 H1 문장: {len(h1w_bad)}",
          f"- 문장 표에 없는 번호: {', '.join(missing) if missing else '없음'}",
          f"- 아직 채우지 않은 F1a 자리표시: {', '.join(unfilled_f1a) if unfilled_f1a else '없음'}",
          f"- 아직 채우지 않은 쪽지 5 자리: {', '.join(n5_unfilled) if n5_unfilled else '없음'}",
          f"- 아직 채우지 않은 쪽지 4 자리: {', '.join(n4_unfilled) if n4_unfilled else '없음'}", ""] + lines + [""] + n5_lines + [""] + n4_lines
    md += od_lines                                             # F1b MS25 절(뺀 사람이 있을 때만)
    text = "\n".join(md)
    js = {"trace": [{"D": d, "condition": c, "sentences": ids} for d, c, ids in tr], "mismatch": bad, "missing": missing,
          "h1w_missing": h1w_bad, "unfilled": unfilled, "unfilled_f1a": unfilled_f1a, "sentences_sha256": s_sha, "table_sha256": t_sha,
          "note5": dict(n5_info, amend=amend), "note4": n4_info}
    if od_info is not None:                                    # F1b MS25: 원고 도구가 읽는다(used · text 또는 problem)
        js["odd_sentence"] = od_info
    js_text = json.dumps(js, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    hits = note5.GUARD.findall(text) + note5.GUARD.findall(js_text)
    if hits:                                                   # 쪽지 5 §4 50행 — 쓰기 전에 잰다
        raise InputError(f"문장 출력에 패널을 보정됐다고 부르는 꼴이 {len(hits)}곳 남았다(쪽지 5 §4 50행) — 쓰지 않고 멈춘다")
    (out / "문장.md").write_text(text, encoding="utf-8")
    (out / "문장번호.json").write_text(js_text, encoding="utf-8")
    return js
