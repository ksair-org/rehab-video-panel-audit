"""«문장 번호 → 문장» 출력. 입력 = A 담당의 `부록_시나리오_문장.md`(문장) · `부록_결정규칙_한장표.md`(D 줄 ↔ 문장 번호).

- 문장 표는 «| ID | 칸 · 조건 | Sentence (English) | 출처 | 지위 |» 꼴(1 · 3 · 4 절)과 제목 표(2 절)를 읽는다. 5 절(쓸 수 없는 문장)은 읽지 않는다.
- `[값]` 같은 개봉 뒤 자리는 fill() 이 채운다. `[[…]]`(F1a 를 찍기 전에 채울 자리)는 그대로 두고 «못 채운 자리»로 센다.
- check_trace() = 이 코드가 낸 D 줄의 문장 번호가 한 장 표의 «Sentences» 칸에 있는지 대조(«갈래별 문장 출력 대조» · 6-8 488).
"""
import hashlib
import pathlib
import re

ROW = re.compile(r"^\|\s*([A-Z][A-Za-z0-9]*)\s*\|(.*)\|\s*$")
DROW = re.compile(r"^\|\s*(D\d\d)\s*\|(.*)\|\s*$")


def _cells(rest):
    return [c.strip() for c in rest.split("|")]


def load_sentences(path):
    p = pathlib.Path(path)
    text = p.read_text(encoding="utf-8")
    out, section = {}, 0
    for line in text.split("\n"):
        if line.startswith("## "):
            m = re.match(r"## (\d+)\.", line)
            section = int(m.group(1)) if m else section
            continue
        if section == 5:
            continue
        m = ROW.match(line)
        if not m or m.group(1) == "ID":
            continue
        cells = _cells(m.group(2))
        if len(cells) < 4:
            continue
        out[m.group(1)] = {"condition": cells[0], "text": cells[1], "source": cells[2], "status": cells[3], "section": section}
    return out, hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_decision_table(path):
    p = pathlib.Path(path)
    text = p.read_text(encoding="utf-8")
    out = {}
    for line in text.split("\n"):
        m = DROW.match(line)
        if not m:
            continue
        cells = _cells(m.group(2))
        if len(cells) < 5:
            continue
        ids = set(re.findall(r"\b([A-Z][A-Za-z]*\d*[a-z]?)\b", cells[4]))
        out[m.group(1)] = {"gate": cells[0], "opened": cells[1], "condition": cells[2], "action": cells[3], "sentences": ids}
    return out, hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_trace(trace, table):
    """D 줄마다 코드가 낸 문장 번호 ⊂ 한 장 표의 문장 칸인가."""
    bad = []
    for d, _, ids in trace:
        if not d.startswith("D"):
            continue
        allowed = table.get(d, {}).get("sentences")
        if allowed is None:
            bad.append((d, "한 장 표에 없는 D 줄"))
            continue
        extra = [i for i in ids if i not in allowed and not i.startswith("[[")]
        if extra:
            bad.append((d, "표에 없는 문장 번호 " + ",".join(extra)))
    return bad


def check_h1w(trace, sents):
    """548 «모든 H1 문장에 «with this panel»» — H1 줄(D15–D17)의 문장마다 글자에 그 구절이 있거나 같은 줄에 H1w 가 있는지."""
    bad = []
    for d, _, ids in trace:
        if d not in ("D15", "D16", "D17"):
            continue
        for sid in ids:
            if not sid.startswith("H1") or sid == "H1w" or sid not in sents:
                continue
            if "with this panel" not in sents[sid]["text"] and "H1w" not in ids:
                bad.append((d, sid))
    return bad


def fill(sid, text, vals):
    """개봉 뒤 자리 채우기 — 문장마다 어느 값을 넣는지는 아래 표 한 곳에만 있다."""
    t = text
    for k, v in (vals.get(sid) or []):
        t = t.replace(k, v, 1)
    if "[m]" in t and "m" in vals.get("_global", {}):
        t = t.replace("[m]", vals["_global"]["m"])
    left = re.findall(r"\[\[[^\]]+\]\]", t)
    left1 = [x for x in re.findall(r"\[[^\[\]]+\]", t) if not x.startswith("[[")]
    return t, left, left1


def render(trace, sents, vals):
    lines, unfilled, missing = [], [], []
    seen = set()
    for d, cond, ids in trace:
        for sid in ids:
            if sid.startswith("[["):
                unfilled.append(sid)
                continue
            if sid not in sents:
                missing.append(sid)
                continue
            # 쪽지 4 W8 은 문항마다 값이 다르다 — 렌더 열쇠 «W8|문항»(D 줄 조건의 첫 낱말)으로 채우고 문항마다 따로 낸다
            vk = f"W8|{cond.split()[0]}" if sid == "W8" and cond else sid
            key = (d, sid, vk)
            if key in seen:
                continue
            seen.add(key)
            t, left2, left1 = fill(vk, sents[sid]["text"], vals)
            unfilled += left2
            lines.append(f"- {d} · {sid}: {t}")
    return lines, sorted(set(unfilled)), sorted(set(missing))


def fmt(x, nd=3):
    try:
        return f"{float(x):.{nd}f}"
    except (TypeError, ValueError):
        return "—"


def values_from(res):
    """결과 → 문장 자리값(개봉 뒤 고정 코드가 채운다)."""
    v = {"_global": {}}
    u1 = res.get("U1", {})
    if u1.get("composition"):
        v["_global"]["m"] = str(u1["composition"]["n_main"])
    g = (res.get("U2") or {}).get("gates", {})
    if "E0a" in g:
        v["W5"] = [("[값]", fmt(g["E0a"]["alpha"]["point"]))]
    u3 = res.get("U3") or {}
    if "H1" in u3:
        h = u3["H1"]
        ci = h.get("video_ci95") or {}
        kci = f"{fmt(h['kappa'])} ({fmt(ci.get('lo'))} to {fmt(ci.get('hi'))})"
        v["H1f"] = [("[값]", fmt(h["kappa"]))]
        v["H1g"] = [("[값 (구간)]", kci)]
        v["H1h"] = [("[값 (구간)]", kci)]
    if "H2" in u3:
        h = u3["H2"]
        w = h["ci95"]["wide"]
        v["H2a"] = [("[값 (구간)]", f"{fmt(h['diff'])} ({fmt(w[0])} to {fmt(w[1])})")]
        v["H2b"] = [("[값]", f"{fmt(w[0])} to {fmt(w[1])}"), ("[값]", fmt(h["mdd"]))]
    return v
