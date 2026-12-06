#!/usr/bin/env python3
"""Check this repository against its own manifest and against the time-stamped fingerprint lists.

Usage (Python 3.8 or later, standard library only; run from the repository root):

    python3 verify.py            # summary
    python3 verify.py --details  # also print every entry that fails

What it checks
  1. MANIFEST.sha256  - every file in the repository is listed, and every listed file has that SHA-256.
  2. Fingerprint lists - every entry of every list named in LISTS.tsv is one of
        OK            the file at the listed path has the stamped SHA-256;
        OK-ELSEWHERE  a file with the stamped SHA-256 is in this repository at another path
                      (for example the stamped original of a file that was changed later);
        MASKED        the posted copy is a masked copy; MASKED.tsv gives the stamped (original) SHA-256;
        NOT-POSTED    NOT_POSTED.tsv explains why no file with the stamped SHA-256 is posted;
        FAIL          none of the above.
  3. OpenTimestamps proofs - for each <list>.ots, the file digest inside the proof equals the SHA-256 of
     the list, and whether the proof already carries a Bitcoin attestation. Checking the attestation
     against the Bitcoin chain itself needs the OpenTimestamps client (`ots verify`) or the web verifier.
  4. Analysis-code fingerprint - the value that the analysis writes into its outputs (code_sha256), computed
     the same way as analysis/stages.py: SHA-256 over, for each analysis/*.py in name order, the file name
     followed by the file bytes.

Exit status 0 when there is no FAIL, 1 otherwise.
"""
import argparse
import collections
import hashlib
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(ROOT, "project")
OTS_MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
TAG_BITCOIN = bytes.fromhex("0588960d73d71901")
TAG_PENDING = bytes.fromhex("83dfe30d2ef90c8e")
EMPTY_SHA = hashlib.sha256(b"").hexdigest()
ANALYSIS_DIR = "리비전/4단계_원고/A_F1b_분석코드/code/analysis"


def nfc(s):
    return unicodedata.normalize("NFC", s)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_tsv(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        header = None
        for ln in f:
            ln = ln.rstrip("\n")
            if not ln or ln.startswith("#"):
                continue
            cells = ln.split("\t")
            if header is None:
                header = cells
                continue
            rows.append(dict(zip(header, cells)))
    return rows


def check_manifest(problems):
    listed = {}
    with open(os.path.join(ROOT, "MANIFEST.sha256"), encoding="utf-8") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if not ln:
                continue
            m = re.match(r"^([0-9a-f]{64})  (.+)$", ln)
            if not m:
                problems.append("MANIFEST line not parsed")
                continue
            listed[nfc(m.group(2))] = m.group(1)
    present = set()
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d != ".git"]
        for fn in fns:
            r = nfc(os.path.relpath(os.path.join(dp, fn), ROOT)).replace(os.sep, "/")
            if r == "MANIFEST.sha256":
                continue
            present.add(r)
    bad = 0
    for r, sha in listed.items():
        p = os.path.join(ROOT, r)
        if not os.path.exists(p) or sha256_file(p) != sha:
            bad += 1
    extra = sorted(present - set(listed))
    missing = sorted(set(listed) - present)
    if bad:
        problems.append(f"MANIFEST: {bad} listed file(s) missing or changed")
    if extra:
        problems.append(f"MANIFEST: {len(extra)} file(s) present but not listed")
    return len(listed), bad, len(extra), len(missing)


def build_hash_index():
    idx = collections.defaultdict(list)
    for dp, dns, fns in os.walk(PROJ):
        for fn in fns:
            p = os.path.join(dp, fn)
            idx[sha256_file(p)].append(nfc(os.path.relpath(p, PROJ)).replace(os.sep, "/"))
    return idx


def parse_list(list_rel, fmt, base):
    """Yield (stamped_sha, written, resolved path under project/ or None, label)."""
    with open(os.path.join(PROJ, list_rel), encoding="utf-8") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if not ln.strip() or ln.lstrip().startswith("#"):
                continue
            if fmt == "G":
                m = re.match(r"^([0-9a-f]{64})\s+(\d+)\s+([^:\s]+):(.+)$", ln)
                if not m:
                    yield (None, ln, None, None)
                    continue
                sha, _size, label, path = m.groups()
                bases = dict(kv.split("=", 1) for kv in base.split(";") if kv)
                if label in bases:
                    b = bases[label]
                    rel = nfc(os.path.normpath(os.path.join(b, path))).replace(os.sep, "/")
                else:
                    rel = None
                yield (sha, f"{label}:{path}", rel, label)
            else:
                m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", ln)
                if not m:
                    yield (None, ln, None, None)
                    continue
                sha, path = m.groups()
                rel = nfc(os.path.normpath(os.path.join(base, path))).replace(os.sep, "/")
                yield (sha, path, rel, None)


def ots_status(ots_path, target_path):
    b = open(ots_path, "rb").read()
    if not b.startswith(OTS_MAGIC):
        return "bad-header"
    i = len(OTS_MAGIC)
    i += 1                      # major version (varuint, 1 byte for version 1)
    if b[i] != 0x08:            # 0x08 = SHA-256 file hash
        return "not-sha256"
    digest = b[i + 1:i + 33].hex()
    if not os.path.exists(target_path):
        return "target-missing"
    if digest != sha256_file(target_path):
        return "digest-mismatch"
    if TAG_BITCOIN in b:
        return "ok-bitcoin-attested"
    if TAG_PENDING in b:
        return "ok-pending-only"
    return "ok-no-attestation"


def analysis_code_sha256():
    d = os.path.join(PROJ, ANALYSIS_DIR)
    if not os.path.isdir(d):
        return None
    h = hashlib.sha256()
    for name in sorted(n for n in os.listdir(d) if n.endswith(".py")):
        h.update(name.encode())
        with open(os.path.join(d, name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--details", action="store_true")
    a = ap.parse_args()
    problems = []

    n_listed, bad, extra, _missing = check_manifest(problems)
    print(f"MANIFEST.sha256: {n_listed} files listed, {bad} missing or changed, {extra} unlisted")

    masked = {}
    for r in read_tsv(os.path.join(ROOT, "MASKED.tsv")):
        masked[nfc(r["path"]).replace("project/", "", 1)] = (r["original_sha256"], r["posted_sha256"])
    np_rows = read_tsv(os.path.join(ROOT, "NOT_POSTED.tsv"))
    np_by_list = collections.defaultdict(list)
    for r in np_rows:
        np_by_list[nfc(r["list"])].append(r)
    idx = build_hash_index()
    posted_hash = {}
    for sha, rels in idx.items():
        for rel in rels:
            posted_hash[rel] = sha

    total = collections.Counter()
    fails = []
    for lr in read_tsv(os.path.join(ROOT, "LISTS.tsv")):
        list_rel, fmt, base = nfc(lr["list"]), lr["format"], nfc(lr["base"])
        rows = np_by_list.get(list_rel, [])
        np_sha = {r["sha256"] for r in rows if r["selector"].startswith("entry:") and r["sha256"]}
        np_label = {r["selector"][6:] for r in rows if r["selector"].startswith("label:")}
        np_all = any(r["selector"] == "all" for r in rows)
        st = collections.Counter()
        if not os.path.exists(os.path.join(PROJ, list_rel)):
            st["LIST-NOT-POSTED"] += 1
            total.update(st)
            print(f"  {list_rel}: list not in repository (see NOT_POSTED.tsv)")
            continue
        for sha, written, rel, label in parse_list(list_rel, fmt, base):
            if sha is None:
                st["FAIL"] += 1
                fails.append((list_rel, "(unparsed line)"))
                continue
            if rel is not None and posted_hash.get(rel) == sha:
                st["OK"] += 1
            elif rel is not None and rel in masked and masked[rel][0] == sha and posted_hash.get(rel) == masked[rel][1]:
                st["MASKED"] += 1
            elif sha in idx and sha != EMPTY_SHA:
                st["OK-ELSEWHERE"] += 1
            elif np_all or (label is not None and label in np_label) or sha in np_sha:
                st["NOT-POSTED"] += 1
            else:
                st["FAIL"] += 1
                fails.append((list_rel, written))
        total.update(st)
        print(f"  {list_rel}: " + ", ".join(f"{k} {v}" for k, v in sorted(st.items())))
    print("Fingerprint lists, all entries: " + ", ".join(f"{k} {v}" for k, v in sorted(total.items())))
    if fails:
        problems.append(f"{len(fails)} list entr(y/ies) FAIL")
        if a.details:
            for l, w in fails:
                print("  FAIL", l, w)

    ots = collections.Counter()
    for lr in read_tsv(os.path.join(ROOT, "LISTS.tsv")):
        lp = os.path.join(PROJ, nfc(lr["list"]))
        if os.path.exists(lp + ".ots"):
            s = ots_status(lp + ".ots", lp)
            ots[s] += 1
            if not s.startswith("ok"):
                problems.append(f"OTS {lr['list']}: {s}")
    for extra_ots in ("리비전/4단계_원고/_메인_증거/wlu_res_fps_dist.json.ots",):
        p = os.path.join(PROJ, extra_ots)
        if os.path.exists(p):
            s = ots_status(p, p[:-4])
            ots[s] += 1
            if not s.startswith("ok"):
                problems.append(f"OTS {extra_ots}: {s}")
    print("OpenTimestamps proofs: " + ", ".join(f"{k} {v}" for k, v in sorted(ots.items())))

    acs = analysis_code_sha256()
    print(f"Analysis code fingerprint (code_sha256): {acs}")

    if problems:
        print("RESULT: FAIL - " + "; ".join(problems))
        return 1
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
