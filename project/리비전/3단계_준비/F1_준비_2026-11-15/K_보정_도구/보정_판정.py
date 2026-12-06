#!/usr/bin/env python3
"""보정 판정 — 보정 1바퀴(또는 2바퀴) 판정 자료 → 통과 판정 + 평가자별 이름 없는 되먹임(F1a ¶3.5 · 부록 A-5.4).

  PY=~/.venvs/f1b-analysis/bin/python
  $PY 보정_판정.py (--data <서버 쓰기 폴더 사본> | --export <내보내기 폴더>) --key <열쇠 csv> --table <분할 입력표 csv> \
      --round 1|2 --decisions <보정_결정.json> --out <분석자 전용 폴더 · 아직 없는 이름> [--date <본 판정 여는 날 글>]

읽는 길 = 본 분석의 길(D_분석코드/analysis · F1a 에 찍힘 — 읽기 · import 만, 고치지 않는다):
  io_tool._read_server | _read_export → select_rounds(real · adoption «adopted» 만 — 입력_규격 1-A)
  → 그 바퀴 묶음의 회차만 → build_records → build_panel → calibration.pass_rule(판정) · min_lift_choice(기록만)
입력표는 row_id · exercise · bundle 세 칸만 읽는다 — label · stratum · video_path 는 io_tool.read_csv_columns 가 칸 이름으로 버린다
  (열쇠 표의 칸 거르기와 같은 함수 · 원 라벨이 메모리에 들어오지 않게).
결정 대기 스위치: config.require_decided 를 통째로 부르지 않는다(보정과 상관없는 결정 전 칸 25개에서 멈춘다).
  보정 경로가 읽는 결정 전 칸(PATH_SWITCHES — 코드에서 센 것)을 모두 --decisions 로 받고, 하나라도 없으면 rc 2.
  경로가 이 밖의 결정 전 칸을 읽으면(코드가 바뀐 때) 자리값을 쓰지 않고 rc 2 로 멈춘다(CalibConfig.get).
되먹임 틀은 바퀴마다 따로 쓴다(TEMPLATES): --round 1 → B_평가자_글/07_보정_되먹임_틀.1바퀴.md · --round 2 → 07_보정_되먹임_틀.2바퀴.md
  (11-15 22:4x 메인 · F2 변경 이력 · 쪽지 2 목록에 든다). F1a 에 찍힌 원본 07_보정_되먹임_틀.md 는 읽지 않는다.
  2바퀴 틀 §3 에 1바퀴 글 «한 번 더»가 있으면 rc 2(check_round_text).
지문 대조(멈추지 않는다 · 다르면 요약 첫머리 ⚠️): 분석 코드 · 설정 · 기준표 → F1a 목록(A_F1a_본문/부록F_지문목록.sha256)
  · 그 바퀴 틀 → 쪽지 2 목록(M_메인_증거/F1a_추가쪽지2_지문목록.sha256 — 없으면 요약에 «쪽지 2 목록 없음» 한 줄 · 틀 지문은 provenance 에만).
출력(--out · 덮어쓰지 않는다):
  보정_<r>바퀴_판정.json    분석자용 — result(판정 · 점검 · 결정 값) + provenance(입력 · 코드 · 틀 지문 · 지문 대조 · 만든 때)
  되먹임_<r>바퀴_<기호>.md  평가자마다 — 그 바퀴 틀의 평가자 칸 그대로 · [[표]] 만 채움([[날짜]] 는 --date 가 있을 때만)
  보정_<r>바퀴_요약.md      교수님 · 메인용 — 통과/미달 · calib_gate.json 에 쓸 값 · 미제출 수 · 쓴 틀 이름
종료 코드: 0 끝(통과든 미달이든) · 2 입력 · 결정 값 어긋남 · 3 파일 없음 · 4 출력 폴더가 이미 있음
  (분석 코드가 rc 3 으로 멈추는 입력 — 한 기호 · 묶음에 채택 둘 등 — 도 여기서는 2 · 1 = 이 명령 안쪽 맞대기가 어긋남 — 이 도구의 결함이다. 모든 값을 다 센 뒤에 출력 폴더를 만들므로 어느 경우든 반쯤 쓴 출력은 없다)
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import re
import sys
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

HERE = pathlib.Path(__file__).resolve().parent
F1 = HERE.parent
D_DIR = F1 / "D_분석코드"
# 되먹임 틀 — 바퀴마다 따로(11-15 22:4x 메인이 만든 두 판 · F2 변경 이력에 적고 쪽지 2 목록에 넣는다).
# F1a 에 찍힌 원본 07_보정_되먹임_틀.md(0d4d7a788c2c5f1f · 부록F 지문목록 285행)는 그대로 두고 출력에 쓰지 않는다
#   — 그 §2 첫 줄 낱말이 통과 규칙의 양성 비율(관문 문항만 셈)과 다르고, §3 이 1바퀴 글뿐이다(README «알려 둘 것» 1 · 2).
# 시험은 이 두 상수(TEMPLATES · NOTE2_LIST)를 mock 으로 바꿔 임시 폴더의 사본을 준다 — 명령줄 인자 · 환경 변수로는 바꾸지 않는다(실제 돌림에 다른 틀이 몰래 들어가는 길을 열지 않는다).
TEMPLATES = {1: F1 / "B_평가자_글" / "07_보정_되먹임_틀.1바퀴.md", 2: F1 / "B_평가자_글" / "07_보정_되먹임_틀.2바퀴.md"}
TOOL_PASS = "180fce9bc9986901"          # F1a 부록 A-5.5 의 도구 통과판 — 기준표 글(화면 글자)은 이 판의 것
RUBRIC = F1.parent / "평가도구_2026-11-14" / "dist" / "_통과판" / TOOL_PASS / "rubric_v2_초안.json"
STAMP_LIST = F1 / "A_F1a_본문" / "부록F_지문목록.sha256"
# 쪽지 2 지문 목록(11-16 메인이 찍는다 · 보정은 11-17) — 줄 꼴은 F1a 목록 · 쪽지 1 목록(M_메인_증거/F1a_추가쪽지1_지문목록.sha256)과 같다
#   «<sha256 64자>  <F1 기준 상대 경로>». 그 바퀴 틀만 대 본다. 없으면 멈추지 않고 요약에 «쪽지 2 목록 없음» 한 줄 · 틀 지문은 provenance 에만.
NOTE2_LIST = F1 / "M_메인_증거" / "F1a_추가쪽지2_지문목록.sha256"
# 이 명령이 import 하거나 읽는 D 파일 — 돌 때마다 기준표와 함께 F1a 지문 목록과 대 본다(다르면 요약 첫 줄 ⚠️ · 멈추지는 않는다 · 틀은 F1a 목록에 없어 쪽지 2 목록과)
D_FILES = ["analysis/__init__.py", "analysis/agreement.py", "analysis/calibration.py", "analysis/codes.py",
           "analysis/config.py", "analysis/io_tool.py", "analysis/panel.py", "분석_설정.json"]

RATER_START, RATER_END = "<!-- 평가자글 시작 -->", "<!-- 평가자글 끝 -->"
TABLE_READ = ["row_id", "exercise", "bundle"]
TABLE_FORBIDDEN = ["label", "stratum", "video_path"]
# make_package.py(통과판 420ee9428cdf74ee) 68–69행 BUNDLE_ALIASES 그대로 — 입력표는 make_package 의 --table 이다(시험이 두 표를 맞대 본다)
BUNDLE_ALIASES = {"practice1": "practice1", "연습1": "practice1", "practice2": "practice2", "연습2": "practice2",
                  "main": "main", "본": "main", "본판정": "main", "retest": "retest", "재판정": "retest"}
ROUND_BUNDLE = {1: ("practice1", "cal1", "연습 1바퀴"), 2: ("practice2", "cal2", "연습 2바퀴")}

# 보정 경로가 읽는 «결정 대기» 칸 — 코드에서 센 것(시험 test_switches_read 가 실제로 읽힌 칸과 맞대 본다)
PATH_SWITCHES = {
    "band_positive": "io_tool.build_panel 411행 → encode · _grade_code 289행(범위 띠 E0c · E0d 의 어느 보기가 양성인가 · 모호 M-02)",
    "calib_rate_items": "calibration.pass_rule 60 · 73행 → rater_rates 40행(양성 · 판정 불가 비율을 어느 쌓은 줄에서 세나 · 모호 M-32)",
    "dup_policy": "io_tool.build_panel 412행 → 449–462행(한 평가자가 같은 단위를 두 사본으로 본 때만 쓰인다 · 모호 M-01)",
    "min_lift_tie": "calibration.min_lift_choice 77행(두 수준 칸이 없어도 맨 먼저 읽는다 · 모호 M-31)",
    "same_save_twice": "io_tool.build_records 388행 → _resolve_same_save 361–379행(한 회차에 같은 (번호 · 판) 기록이 둘일 때만 쓰인다 · 모호 M-24)",
}
# band_positive 의 «선택지»는 설명 글 둘이다 — 글 → 값 대응. 첫째는 분석_설정.json 의 지금 값(«자리값»)과 같아야 한다(돌 때 잰다).
# 둘째의 «2차 없음»: 2차 칸(codes2)은 보정 경로(pass_rule · min_lift_choice · 되먹임)에서 읽히지 않는다 — 꼴만 채우려고 주와 같게 둔다.
BAND_CHOICES = {
    "E0d 주 = little·half / 2차 = little (자리값)": {"E0c": {"primary": ["below"], "secondary": ["below"]},
                                                     "E0d": {"primary": ["little", "half"], "secondary": ["little"]}},
    "E0d 주 = little / 2차 없음": {"E0c": {"primary": ["below"], "secondary": ["below"]},
                                  "E0d": {"primary": ["little"], "secondary": ["little"]}},
}
SCHEMA = "calib-judgment/0.1"
CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")
PH_RE = re.compile(r"\[\[(표|날짜)\]\]")
ANY_PH_RE = re.compile(r"\[\[[^\]]+\]\]")
TABLE_ROW_PH = "| [[표]] | | | | | | |"
# 틀 §2 두 줄을 찾는 글(11-15 22:4x 새 틀) — 첫 줄 «문제가 있다는 쪽으로 답하신 비율(판정한 답 가운데)» · 둘째 줄 ««판정 불가» · «판정하기 어렵다»를 고르신 비율».
#   F1a 판의 옛 첫 줄 ««약간» 또는 «뚜렷함»으로 답하신 비율»에는 첫 글이 없어 rc 2 로 멈춘다(규칙의 양성 비율과 다른 말이다).
S2_POS_KEY, S2_NA_KEY = "문제가 있다는 쪽", "«판정 불가»"
# 2바퀴 지킴 — 1바퀴 §3 «닿지 않으면 하루 더 다른 영상 12편으로 맞춰 보기를 한 번 더 합니다»의 낱말. 2바퀴 틀 §3 에 있으면 rc 2
#   (F1a ¶3.5 — 2바퀴 뒤에는 통과 여부와 상관없이 본 판정을 열고, 미달이면 «보정 미달»을 적는다).
ROUND1_ONLY = "한 번 더"


class Stop(Exception):
    def __init__(self, rc, msg):
        super().__init__(msg)
        self.rc = rc


class DecisionMissing(RuntimeError):
    pass


def nfc(s):
    return unicodedata.normalize("NFC", str(s))


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clean(x):
    """JSON 으로 쓸 꼴 — numpy 값 · NaN(→ null) · 집합을 푼다."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, set):
        return sorted(clean(v) for v in x)
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return x
    if isinstance(x, int):
        return int(x)
    try:
        import numpy as np
        if isinstance(x, np.bool_):
            return bool(x)
        if isinstance(x, np.integer):
            return int(x)
        if isinstance(x, np.floating):
            x = float(x)
        if isinstance(x, np.ndarray):
            return clean(x.tolist())
    except ImportError:
        pass
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    return x


def dump_json(obj):
    return (json.dumps(clean(obj), ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")


# ------------------------------------------------------------------ 분석 코드(D) 불러오기
def load_analysis():
    """D_분석코드/analysis 를 import 한다 — 남의 폴더에 .pyc 를 쓰지 않는다(D README «PYTHONDONTWRITEBYTECODE=1»)."""
    sys.dont_write_bytecode = True
    if str(D_DIR) not in sys.path:
        sys.path.insert(0, str(D_DIR))
    try:
        from analysis import calibration, codes, io_tool
        from analysis.config import Config
    except ImportError as e:
        raise Stop(2, f"분석 코드를 불러오지 못했다({type(e).__name__}) — 분석 환경 ~/.venvs/f1b-analysis/bin/python 으로 돌린다")
    return calibration, codes, io_tool, Config


def make_calib_config(Config):
    class CalibConfig(Config):
        """보정 경로 전용 설정 — 결정 파일의 값만 쓴다. 결정 전 칸을 결정 파일 없이 읽으면 자리값을 내주지 않고 멈춘다."""

        def __init__(self, data, path, decided_values):
            super().__init__(data, path)
            self.decided_values = dict(decided_values)
            self.read_log = []

        def get(self, key):
            self.read_log.append(key)
            if key in self.decided_values:
                return self.decided_values[key]
            ent = self.pending[key]
            if ent.get("decided"):
                return ent["value"]
            raise DecisionMissing(key)

    return CalibConfig


# ------------------------------------------------------------------ 결정 파일
def load_decisions(path, cfg_data):
    """결정 파일 {칸: 값} → (설정에 넣을 값, 받은 원래 값, 결정 파일로 받아야 했던 칸). «_» 로 시작하는 칸은 메모로 보고 버린다."""
    try:
        d = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise Stop(2, f"결정 파일 JSON 을 읽지 못했다({type(e).__name__})")
    if not isinstance(d, dict):
        raise Stop(2, "결정 파일이 {칸: 값} 객체가 아니다")
    d = {nfc(k): v for k, v in d.items() if not nfc(k).startswith("_")}
    pending = cfg_data["결정_대기"]
    for k in PATH_SWITCHES:
        if k not in pending:
            raise Stop(2, f"분석_설정.json 결정_대기 에 «{k}» 칸이 없다 — 이 도구의 칸 목록과 설정이 어긋났다")
    extra = sorted(k for k in d if k not in PATH_SWITCHES)
    if extra:
        raise Stop(2, "결정 파일에 보정 경로가 읽지 않는 칸이 있다: " + ", ".join(extra) + " — 받는 칸은 " + ", ".join(sorted(PATH_SWITCHES)))
    required = sorted(k for k in PATH_SWITCHES if not pending[k].get("decided"))
    missing = [k for k in required if k not in d]
    if missing:
        raise Stop(2, "결정 파일에 없는 칸(보정 경로가 읽는 결정 전 칸): " + ", ".join(missing))
    values, raw = {}, {}
    for k, v in sorted(d.items()):
        ent = pending[k]
        if k == "band_positive":
            choices = [nfc(c) for c in ent.get("선택지") or []]
            if set(choices) != set(BAND_CHOICES):
                raise Stop(2, "분석_설정.json 의 band_positive 선택지 글이 이 도구의 글 → 값 대응표와 다르다(도구를 고칠 때까지 멈춘다)")
            ph = [c for c in BAND_CHOICES if "(자리값)" in c]
            if len(ph) != 1 or BAND_CHOICES[ph[0]] != ent.get("value"):
                raise Stop(2, "band_positive «(자리값)» 선택지의 값이 분석_설정.json 의 지금 값과 다르다(대응표를 고칠 때까지 멈춘다)")
            if not isinstance(v, str) or nfc(v) not in BAND_CHOICES:
                raise Stop(2, "band_positive 값은 선택지 글 가운데 하나여야 한다: " + " | ".join(BAND_CHOICES))
            val = BAND_CHOICES[nfc(v)]
        else:
            ch = ent.get("선택지")
            allowed = sorted(ch) if isinstance(ch, dict) else [str(x) for x in (ch or [])]
            if not isinstance(v, str) or v not in allowed:
                raise Stop(2, f"«{k}» 값이 선택지 밖이다 — 고를 수 있는 값: " + ", ".join(allowed))
            val = v
        if ent.get("decided") and val != ent.get("value"):
            raise Stop(2, f"«{k}» 는 분석_설정.json 에서 이미 정해졌고(decided) 값이 다르다 — 결정 파일에서 빼거나 같은 값을 쓴다")
        values[k], raw[k] = val, v
    for k in PATH_SWITCHES:
        if k not in values and pending[k].get("decided"):
            values[k] = pending[k]["value"]
    return values, raw, required


# ------------------------------------------------------------------ 틀 · 기준표
def rater_block_of(text):
    """make_package.py rater_text 와 같은 자름 — NFC · 앞뒤 빈 줄을 빼고 끝에 줄바꿈 하나."""
    t = nfc(text)
    if t.count(RATER_START) != 1 or t.count(RATER_END) != 1 or t.index(RATER_END) < t.index(RATER_START):
        raise Stop(2, "07 틀의 평가자 칸 표시가 한 번씩이 아니다")
    return t[t.index(RATER_START) + len(RATER_START): t.index(RATER_END)].strip() + "\n"


def parse_template(blk, grade_labels):
    """틀 꼴 점검 — 자리표시 [[표]] 일곱(§1 표 1 · §2 양성 셋 · 판정 불가 셋) · [[날짜]] 하나 · §1 머리 칸이 기준표 등급 글과 같음
    · §2 첫 줄에 S2_POS_KEY(«문제가 있다는 쪽») · 둘째 줄에 S2_NA_KEY(«판정 불가»)."""
    allph = ANY_PH_RE.findall(blk)
    names = PH_RE.findall(blk)
    if len(allph) != len(names) or names != ["표"] * 7 + ["날짜"]:
        raise Stop(2, f"07 틀의 자리표시 꼴이 바뀌었다(지금 {len(allph)}개 · 기대 [[표]] 7 + [[날짜]] 1) — 이 도구를 고칠 때까지 멈춘다")
    lines = blk.split("\n")
    row_at = [i for i, ln in enumerate(lines) if ln == TABLE_ROW_PH]
    if len(row_at) != 1 or row_at[0] < 2:
        raise Stop(2, "07 틀 §1 의 표 자리 줄(«| [[표]] | | | | | | |»)이 한 번이 아니다")
    head = [c.strip() for c in lines[row_at[0] - 2].strip().strip("|").split("|")]
    sep = lines[row_at[0] - 1].strip()
    if len(head) != 7 or head[2:6] != grade_labels or not re.fullmatch(r"\|(-+\|){7}", sep):
        raise Stop(2, "07 틀 §1 표 머리(영상 번호 · 물음 · 등급 넷 · 선생님의 답)가 기준표 등급 글과 다르다")
    l2 = [ln for ln in lines if ln.count("[[표]]") == 3]
    if len(l2) != 2 or S2_POS_KEY not in l2[0] or S2_NA_KEY not in l2[1]:
        raise Stop(2, f"07 틀 §2 의 두 줄(«{S2_POS_KEY} …» 양성 비율 · «{S2_NA_KEY} …» 판정 불가 비율)을 찾지 못했다"
                      " — F1a 에 찍힌 옛 낱말(«약간» 또는 «뚜렷함») 틀이면 그 바퀴 틀(07_보정_되먹임_틀.<r>바퀴.md)로 돌린다")
    if lines.index(l2[0]) < row_at[0] or lines.index(l2[1]) < lines.index(l2[0]):
        raise Stop(2, "07 틀 자리표시 차례가 §1 표 → §2 양성 → §2 판정 불가가 아니다")
    return PH_RE.split(blk)


def section_text(blk, n):
    """평가자 칸에서 «**n.» 으로 시작하는 절 — 그 줄부터 다음 «**<수>.» 줄 앞까지. 그런 줄이 한 번이 아니면 None."""
    lines = blk.split("\n")
    at = [i for i, ln in enumerate(lines) if ln.startswith(f"**{n}.")]
    if len(at) != 1:
        return None
    end = next((i for i in range(at[0] + 1, len(lines)) if re.match(r"\*\*\d+\.", lines[i])), len(lines))
    return "\n".join(lines[at[0]:end])


def check_round_text(blk, rnd, name):
    """2바퀴 지킴 — 2바퀴에 쓰는 틀 §3 에 1바퀴 글(ROUND1_ONLY «한 번 더»)이 있으면 rc 2. 1바퀴는 잴 것이 없다."""
    if rnd != 2:
        return
    s3 = section_text(blk, 3)
    if s3 is None:
        raise Stop(2, f"2바퀴 되먹임 틀({name})에서 §3(«**3.» 으로 시작하는 줄)을 한 번만 찾지 못했다 — 2바퀴 글인지 잴 수 없어 멈춘다")
    if ROUND1_ONLY in s3:
        raise Stop(2, f"2바퀴 되먹임 틀({name}) §3 에 1바퀴 글 «{ROUND1_ONLY}»가 있다 — 2바퀴 되먹임 §3 은 «[[날짜]]부터 같은 링크에서 본 판정이 열립니다»뿐이다"
                      "(F1a ¶3.5 · 07_보정_되먹임_틀.2바퀴.md)")


def fill_template(parts, fills):
    segs = parts[0::2]
    if len(fills) != len(segs) - 1:
        raise RuntimeError("채울 값 수가 자리표시 수와 다르다")
    out = [segs[0]]
    for f, s in zip(fills, segs[1:]):
        out.append(f)
        out.append(s)
    return "".join(out)


def load_rubric():
    rub = json.loads(RUBRIC.read_text(encoding="utf-8"))
    lab = {}
    lab["grade"] = {x["code"]: nfc(x["label"]) for x in rub["scale"]["levels"]}
    lab["na_reason"] = {x["code"]: nfc(x["label"]) for x in rub["scale"]["na_reasons"]}
    j = rub["judgeability"]
    lab["gj_q"], lab["gj_ok"], lab["gj_not"] = nfc(j["question"]), nfc(j["ok"]["label"]), nfc(j["not_ok_label"])
    lab["gj_reason"] = {x["code"]: nfc(x["label"]) for x in j["not_ok_reasons"]}
    o = rub["overall"]
    lab["e0a_q"] = nfc(o["question"])
    lab["e0a_opts"] = [(x["code"], nfc(x["label"])) for x in o["options"]]
    lab["items"] = {it["id"]: it for it in rub["items"]}
    return rub, lab


def esc(s):
    return nfc(s).replace("|", "\\|").replace("\n", " ")


def pct_int(x):
    """비율 → 정수 퍼센트(반올림 반 올림 · 0.x 꼴 수치를 평가자 글에 남기지 않는다 — check_rater_texts NUM_A)."""
    if x is None or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        return None
    return int((Decimal(repr(round(float(x), 12))) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# ------------------------------------------------------------------ 입력표
def read_partition_table(path, io, log):
    rows = io.read_csv_columns(path, TABLE_READ, TABLE_FORBIDDEN, log, "table")
    miss = [c for c in TABLE_READ if c not in log["table"]["read"]]
    if miss:
        raise Stop(2, "분할 입력표에 칸이 없다: " + ", ".join(miss))
    out = {}
    for r in rows:
        rid = r["row_id"].strip()
        b = BUNDLE_ALIASES.get(r["bundle"].strip())
        if not rid:
            raise Stop(2, "분할 입력표에 row_id 가 빈 줄이 있다")
        if not b:
            raise Stop(2, "분할 입력표 bundle 값이 make_package 의 값(practice1 · practice2 · main · retest 와 그 별칭) 밖이다")
        if rid in out:
            raise Stop(2, "분할 입력표 row_id 가 겹친다")
        out[rid] = {"exercise": r["exercise"].strip(), "bundle": b}
    return out


def ledger_kinds(p):
    """내보내기 폴더의 회차_대장_*.csv → {기호: {kind…}} (연습용 링크 기호를 미제출에서 빼려고 rater · kind 두 칸만)."""
    import csv
    kinds = {}
    for f in sorted(p.iterdir(), key=lambda x: nfc(x.name)):
        if nfc(f.name).startswith("회차_대장_") and f.suffix == ".csv":
            with open(f, newline="", encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    kinds.setdefault(r.get("rater"), set()).add(r.get("kind") or "real")
    return kinds


def data_files(p, mode):
    """판정 자료 쪽 읽힌 파일(_read_server · _read_export 가 여는 것과 같은 목록) → {상대 경로: sha256}."""
    out = {}
    if mode == "server":
        ad = p / "adoption.json"
        if ad.exists():
            out["adoption.json"] = sha256_file(ad)
        for rd in sorted((p / "rounds").iterdir(), key=lambda x: nfc(x.name)):
            if not rd.is_dir():
                continue
            for bd in sorted(rd.iterdir(), key=lambda x: nfc(x.name)):
                if not bd.is_dir():
                    continue
                for f in sorted(bd.glob("a*.json"), key=lambda x: nfc(x.name)):
                    out[nfc(f"rounds/{rd.name}/{bd.name}/{f.name}")] = sha256_file(f)
    else:
        for f in sorted(p.iterdir(), key=lambda x: nfc(x.name)):
            n = nfc(f.name)
            if (n.startswith("결과_") and f.suffix == ".json") or (n.startswith("회차_대장_") and f.suffix == ".csv"):
                out[n] = sha256_file(f)
    return out


def read_stamp_list(path):
    """지문 목록 → {F1 기준 상대 경로(NFC): sha256}. 줄 꼴 «<sha256 64자>  [*]<경로>» — F1a 목록 · 쪽지 1 목록 · 쪽지 2 목록이 같다."""
    listed = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([0-9a-f]{64})\s+\*?(.+?)\s*$", line)
        if m:
            listed[nfc(m.group(2))] = m.group(1)
    return listed


def stamp_check(files):
    """F1a 지문 목록(부록F_지문목록.sha256 · F1 폴더 기준 상대 경로)과 대 본다 — 분석 코드 · 설정 · 기준표(틀은 note2_check)."""
    found = STAMP_LIST.is_file()
    listed = read_stamp_list(STAMP_LIST) if found else {}
    out = {"list_found": found, "match": [], "mismatch": [], "not_listed": []}
    for p in files:
        rel = nfc(os.path.relpath(p, F1))
        if rel not in listed:
            out["not_listed"].append(rel)
        elif listed[rel] == sha256_file(p):
            out["match"].append(rel)
        else:
            out["mismatch"].append(rel)
    return out


def note2_check(tmpl, sha):
    """그 바퀴 틀 ↔ 쪽지 2 지문 목록. sha = 이 돌림이 읽은 틀 바이트의 지문(대 보는 바이트와 채우는 바이트가 같게).
    목록이 없으면(11-16 쪽지 2 전) 대 보지 않는다 — list_found False · 세 목록 비움(요약은 «쪽지 2 목록 없음» 한 줄 · 멈추지 않는다)."""
    out = {"list": NOTE2_LIST.name, "list_found": NOTE2_LIST.is_file(), "match": [], "mismatch": [], "not_listed": []}
    if out["list_found"]:
        rel = nfc(os.path.relpath(tmpl, F1))
        listed = read_stamp_list(NOTE2_LIST)
        out["not_listed" if rel not in listed else ("match" if listed[rel] == sha else "mismatch")].append(rel)
    return out


# ------------------------------------------------------------------ 되먹임 글
class Feedback:
    """한 평가자의 [[표]] 채움 — 모든 값은 판정에 쓴 바로 그 Panel(같은 기록 · 같은 칸 값)에서 센다."""

    def __init__(self, p, lab, cfg, codes, io):
        self.p, self.lab, self.cfg, self.c, self.io = p, lab, cfg, codes, io
        self.uidx = {u: i for i, u in enumerate(p.units.tolist())}

    def _na(self, item, i, j):
        rs = self.p.item_reason[item][i, j]
        lab = self.lab["na_reason"].get(rs) if rs else None
        return self.lab["grade"]["na"] + (f"({lab})" if lab else "")

    def own_common(self, v, item, i, j):
        c = self.c
        if v == c.NA_ITEM:
            return self._na(item, i, j)
        if v == c.NA_VIDEO:
            return f"묻지 않음({self.lab['gj_not']})"
        return "답 없음"

    def error_rows(self, vid, i, j, ex):
        g = self.lab["grade"]
        out = []
        for it in self.cfg.error_items(ex):
            v = self.p.ordinal[it][i, :]
            n = [int((v == k).sum()) for k in (0, 1, 2, self.c.NA_ITEM)]
            mine = int(v[j])
            own = {0: g["none"], 1: g["slight"], 2: g["marked"]}.get(mine) or self.own_common(mine, it, i, j)
            out.append(f"| {vid} | {esc(self.lab['items'][it]['label'])} | {n[0]} | {n[1]} | {n[2]} | {n[3]} | {esc(own)} |")
        return out

    def gj_row(self, vid, i, j):
        v = self.p.codes["G-J"][i, :]
        n_ok, n_not = int((v == self.c.NEG).sum()), int((v == self.c.POS).sum())
        r = self.p.gj_reason[i, j]
        if r == "ok":
            own = self.lab["gj_ok"]
        elif r:
            lab = self.lab["gj_reason"].get(r)
            own = self.lab["gj_not"] + (f"({lab})" if lab else "")
        else:
            own = "답 없음"
        return f"| {vid} | {esc(self.lab['gj_q'])} | {n_ok} | {n_not} | {esc(own)} |"

    def e0a_row(self, vid, i, j):
        c = self.c
        to = {"correct": c.NEG, "incorrect": c.POS, "na": c.NA_ITEM}
        v = self.p.codes["E0a"][i, :]
        n = [int((v == to[code]).sum()) for code, _ in self.lab["e0a_opts"]]
        mine = int(v[j])
        lab = {to[code]: l for code, l in self.lab["e0a_opts"] if code != "na"}
        own = lab.get(mine) or self.own_common(mine, "E0a", i, j)
        return f"| {vid} | {esc(self.lab['e0a_q'])} | " + " | ".join(str(x) for x in n) + f" | {esc(own)} |"

    def band_header(self, item):
        it = self.lab["items"][item]
        return "| 영상 번호 | 물음 | " + " | ".join(esc(o["label"]) for o in it["options"]) + " | 선생님의 답 |", len(it["options"])

    def band_row(self, vid, i, j, item):
        it = self.lab["items"][item]
        order = self.io.BAND_ORDER[item]
        v = self.p.ordinal[item][i, :]
        n, lab = [], {}
        for o in it["options"]:
            k = self.c.NA_ITEM if o["code"] == "na" else order[o["code"]]
            n.append(int((v == k).sum()))
            if o["code"] != "na":
                lab[k] = nfc(o["label"])
        mine = int(v[j])
        own = lab.get(mine) or self.own_common(mine, item, i, j)
        return f"| {vid} | {esc(it['label'])} | " + " | ".join(str(x) for x in n) + f" | {esc(own)} |"

    def table_fill(self, rater, my_rows, unit_of):
        """§1 의 [[표]] 채움 — 틀의 «| [[표]] | | | | | | |» 줄에서 [[표]] 만 바꾼다.
        첫 줄은 틀의 «| » 뒤에 이어 붙고, 끝은 «\\n|» 로 맺어 틀에 남는 « | | | | | | |» 가 마지막 표의 빈 줄 하나가 된다(틀 글은 바꾸지 않는다)."""
        j = self.p.raters.index(rater)
        seq = []
        for r in sorted(my_rows, key=lambda x: (int(x["seq"]), str(x["video_id"]))):
            i = self.uidx[unit_of[r["row_id"]]]
            seq.append((str(r["video_id"]), i, str(self.p.exercise[i])))
        main = []
        for vid, i, ex in seq:
            main += self.error_rows(vid, i, j, ex)
        tables = []
        gj = ["| 영상 번호 | 물음 | " + esc(self.lab["gj_ok"]) + " | " + esc(self.lab["gj_not"]) + " | 선생님의 답 |", "|---|---|---|---|---|"]
        tables.append(gj + [self.gj_row(vid, i, j) for vid, i, _ in seq])
        e0a = ["| 영상 번호 | 물음 | " + " | ".join(esc(l) for _, l in self.lab["e0a_opts"]) + " | 선생님의 답 |",
               "|" + "---|" * (3 + len(self.lab["e0a_opts"]))]
        tables.append(e0a + [self.e0a_row(vid, i, j) for vid, i, _ in seq])
        for item, ex_need in (("E0c", "arm"), ("E0d", "knee")):
            rows = [self.band_row(vid, i, j, item) for vid, i, ex in seq if ex == ex_need]
            if rows:
                h, k = self.band_header(item)
                tables.append([h, "|" + "---|" * (3 + k)] + rows)
        lines = main + [""]
        for t in tables:
            lines += t + [""]
        lines = lines[:-1]                     # 마지막 표 뒤 빈 줄은 빼고 «|» 로 맺는다(아래)
        if not lines[0].startswith("| "):
            raise RuntimeError("첫 줄 꼴")
        return lines[0][2:] + "\n" + "\n".join(lines[1:]) + "\n|"


def rate_fills(own, med):
    """§2 — 선생님 · 가운데 값 · 차(보이는 두 정수의 차 — 읽는 사람이 빼 보아도 맞게)."""
    a, b = pct_int(own), pct_int(med)
    sa = f"{a}%" if a is not None else "계산할 수 없음"
    sb = f"{b}%" if b is not None else "계산할 수 없음"
    if a is None or b is None:
        sd = "계산할 수 없음"
    else:
        d = a - b
        sd = (f"+{d}" if d > 0 else str(d)) + "%p"
    return [sa, sb, sd]


# ------------------------------------------------------------------ 본 흐름
def parse_args(argv):
    ap = argparse.ArgumentParser(prog="보정_판정.py", description="보정 바퀴 판정 + 이름 없는 되먹임(F1a ¶3.5 · A-5.4)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--data", help="서버 쓰기 폴더 사본(rounds/ · adoption.json)")
    g.add_argument("--export", help="export_results.py 내보내기 폴더(결과_*.json · 회차_대장_*.csv)")
    ap.add_argument("--key", required=True, help="열쇠 표(make_package.py 가 묶음 밖에 쓴 csv)")
    ap.add_argument("--table", required=True, help="분할 입력표(make_package.py --table) — row_id · exercise · bundle 만 읽는다")
    ap.add_argument("--round", type=int, choices=[1, 2], required=True,
                    help="1 → 되먹임 틀 07_보정_되먹임_틀.1바퀴.md · 2 → 07_보정_되먹임_틀.2바퀴.md(B_평가자_글)")
    ap.add_argument("--decisions", required=True, help="보정_결정.json — 보정 경로가 읽는 결정 전 칸 모두")
    ap.add_argument("--out", required=True, help="분석자 전용 출력 폴더(아직 없는 이름)")
    ap.add_argument("--date", default=None, help="되먹임 §3 «[[날짜]]부터 … 본 판정이 열립니다» 에 넣을 글(없으면 [[날짜]] 그대로)")
    return ap.parse_args(argv)


def guard(fn, *args, **kw):
    """분석 코드의 멈춤을 이 명령의 종료 코드로 옮긴다."""
    try:
        return fn(*args, **kw)
    except Stop:
        raise
    except DecisionMissing as e:
        raise Stop(2, f"보정 경로가 결정 전 칸 «{e}» 를 읽었다 — 결정 파일에 없는 칸이다(PATH_SWITCHES 를 다시 센다 · 자리값으로 돌지 않는다)")
    except Exception as e:  # noqa: BLE001 — 입력 꼴 오류는 모두 rc 2 로(경로 · 값은 찍지 않는다)
        if type(e).__name__ == "InputError":
            # 분석 코드가 rc 3 으로 멈추는 입력(한 기호 · 묶음에 채택 둘 · 같은 저장 둘이 다름)도 이 명령에서는 «입력»(rc 2) — rc 3 은 «파일 없음»만
            raise Stop(2, f"{e}(분석 코드 rc {getattr(e, 'rc', '?')})")
        raise Stop(2, f"입력 꼴: {type(e).__name__}: {e}")


def run(a):
    started = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    out = pathlib.Path(a.out)
    if out.exists() or out.is_symlink():
        raise Stop(4, f"출력 폴더가 이미 있다 — 덮어쓰지 않는다: {out.name}")
    src = pathlib.Path(a.data or a.export)
    mode = "server" if a.data else "export"
    tmpl = TEMPLATES[a.round]
    need = [("판정 자료 폴더", src, "dir"), ("열쇠 표", pathlib.Path(a.key), "file"), ("분할 입력표", pathlib.Path(a.table), "file"),
            ("결정 파일", pathlib.Path(a.decisions), "file"), (f"{a.round}바퀴 되먹임 틀", tmpl, "file"), ("기준표(통과판)", RUBRIC, "file"),
            ("분석 코드", D_DIR / "analysis" / "calibration.py", "file"), ("분석 설정", D_DIR / "분석_설정.json", "file")]
    for what, p, kind in need:
        if not (p.is_dir() if kind == "dir" else p.is_file()):
            raise Stop(3, f"파일 없음: {what}({p.name})")
    if mode == "server" and not (src / "rounds").is_dir():
        raise Stop(3, "파일 없음: 서버 쓰기 폴더에 rounds/ 가 없다")
    if mode == "export" and not any(nfc(f.name).startswith("결과_") and f.suffix == ".json" for f in src.iterdir()):
        raise Stop(3, "파일 없음: 내보내기 폴더에 결과_*.json 이 없다")
    date_text = None
    if a.date is not None:
        date_text = nfc(a.date).strip()
        if not date_text or "\n" in date_text or "[[" in date_text or "]]" in date_text or len(date_text) > 40:
            raise Stop(2, "--date 글은 한 줄 · 40자 안 · 자리표시 꼴 없이")

    calibration, codes, io, Config = load_analysis()
    base = Config.load()
    values, raw_dec, required = load_decisions(a.decisions, base.data)
    cfg = make_calib_config(Config)(base.data, base.path, values)
    rub, lab = load_rubric()
    grade_labels = [lab["grade"][k] for k in ("none", "slight", "marked", "na")]
    tmpl_bytes = tmpl.read_bytes()
    blk = rater_block_of(tmpl_bytes.decode("utf-8"))
    parts = parse_template(blk, grade_labels)
    check_round_text(blk, a.round, tmpl.name)
    for ex in ("arm", "knee"):
        want = [it["id"] for it in rub["items"] if it.get("kind") == "error" and it.get("exercise") == ex]
        if cfg.error_items(ex) != want:
            raise Stop(2, f"분석_설정.json 문항({ex})과 기준표 오류 문항 목록이 다르다")
    for b in ("E0c", "E0d"):
        opts = [o["code"] for o in lab["items"][b]["options"]]
        if sorted(x for x in opts if x != "na") != sorted(io.BAND_ORDER[b]) or opts[-1] != "na":
            raise Stop(2, f"기준표 {b} 보기와 분석 코드의 띠 서열이 다르다")

    log = {}
    pick, kind, title = ROUND_BUNDLE[a.round]
    key_rows = guard(io.read_key_table, a.key, log)
    table = guard(read_partition_table, a.table, io, log)
    round_rows = {rid: t for rid, t in table.items() if t["bundle"] == pick}
    n_want = int(cfg.k["calib_units_per_round"])
    by_ex = {ex: sorted(r for r, t in round_rows.items() if t["exercise"] == ex) for ex in ("arm", "knee")}
    if any(t["exercise"] not in ("arm", "knee") for t in round_rows.values()):
        raise Stop(2, f"분할 입력표 {pick} 줄의 exercise 가 arm | knee 가 아니다")
    if len(round_rows) != n_want or len(by_ex["arm"]) != n_want // 2 or len(by_ex["knee"]) != n_want // 2:
        raise Stop(2, f"분할 입력표 {pick} 줄 수가 {n_want}(팔 {n_want // 2} · 무릎 {n_want // 2})가 아니다 — "
                      f"지금 {len(round_rows)}(팔 {len(by_ex['arm'])} · 무릎 {len(by_ex['knee'])}) · F1a ¶2.2")
    krows = [r for r in key_rows if r["kind"] == kind]
    if not krows:
        raise Stop(2, f"열쇠 표에 «{title}» 묶음 줄이 없다")
    bundle_of, rows_of = {}, {}
    for r in krows:
        if not CODE_RE.match(r["rater"]):
            raise Stop(2, "열쇠 표 평가자 기호 꼴이 영문 · 숫자 16자 안쪽이 아니다")
        bundle_of.setdefault(r["rater"], set()).add(r["bundle"])
        rows_of.setdefault(r["rater"], []).append(r)
        ex_key = (r.get("exercise") or "").strip()
        t = round_rows.get(r["row_id"])
        if t is None:
            raise Stop(2, f"열쇠 표 «{title}» 줄의 row_id 가 분할 입력표 {pick} 줄이 아니다")
        if ex_key and ex_key != t["exercise"]:
            raise Stop(2, "열쇠 표와 분할 입력표의 exercise 가 다른 줄이 있다")
    for rt, bs in bundle_of.items():
        if len(bs) != 1:
            raise Stop(2, f"한 평가자에게 «{title}» 묶음이 둘 이상이다")
        if sorted(x["row_id"] for x in rows_of[rt]) != sorted(round_rows):
            raise Stop(2, f"«{title}» 묶음의 영상이 분할 입력표 {pick} {n_want}편과 같지 않은 평가자가 있다")
    cal_bundle = {rt: next(iter(bs)) for rt, bs in bundle_of.items()}
    unit_of = guard(io.unit_map, key_rows)
    video_table = {rid: {"row_id": rid, "exercise": t["exercise"]} for rid, t in table.items() if t["exercise"] in ("arm", "knee")}

    # 판정 자료 — 본 분석과 같은 읽기 함수(1-A · 1-B)
    reader = io._read_server if mode == "server" else io._read_export
    rounds_raw = guard(reader, src, log, cfg)
    test_raters = {r["rater"] for r in rounds_raw if r["kind"] != "real"}
    export_rubric = None
    if mode == "export":
        test_raters |= {rt for rt, ks in ledger_kinds(src).items() if "test" in ks}
        # 내보내기 결과에는 평가자 화면 도구의 기준표 지문이 적혀 있다 — 되먹임 글자(통과판 기준표)와 같은 판인지 잰다(--data 길에는 이 칸이 없다)
        seen = set()
        for f in sorted(src.iterdir(), key=lambda x: nfc(x.name)):
            if nfc(f.name).startswith("결과_") and f.suffix == ".json":
                seen.add((json.loads(f.read_text(encoding="utf-8")).get("rubric") or {}).get("sha256"))
        export_rubric = {"match": seen == {sha256_file(RUBRIC)}, "n_distinct": len(seen)}
    kept = guard(io.select_rounds, rounds_raw, {}, log)
    key_raters = {r["rater"] for r in key_rows}
    stray = sorted({r["rater"] for r in kept} - key_raters)
    if stray:
        raise Stop(2, f"열쇠 표에 없는 평가자의 채택 회차가 {len(stray)}명 있다 — 열쇠 표가 이 서버 자료의 것인가")
    cal_rounds = [r for r in kept if cal_bundle.get(r["rater"]) == r["bundle"]]
    final, key = guard(io.build_records, cal_rounds, key_rows, cfg, log)

    roster = sorted(rt for rt in cal_bundle if rt not in test_raters)
    has_round = {r["rater"] for r in cal_rounds}
    n_done = {rt: sum(1 for r in rows_of[rt] if (final.get((rt, r["video_id"])) or {}).get("status") == "done") for rt in roster}
    submitted = [rt for rt in roster if rt in has_round and n_done[rt] > 0]
    no_round = [rt for rt in roster if rt not in has_round]
    no_done = [rt for rt in roster if rt in has_round and n_done[rt] == 0]
    if not submitted:
        raise Stop(2, f"«{title}» 를 제출(채택)한 평가자가 없다 — 관리 화면에서 회차를 채택했나")

    items = io.panel_items(cfg)
    built = guard(io.build_panel, kind, final, key, unit_of, video_table, submitted, cfg, items)
    if built is None:
        raise Stop(2, "보정 단위로 패널을 만들지 못했다")
    p, plog = built
    if p.N != n_want:
        raise Stop(2, f"보정 단위 수가 {p.N} 이다(기대 {n_want}) — 보정 묶음 안에 바이트가 같은 사본이 있나")
    res = guard(calibration.pass_rule, p, cfg, raters=submitted)
    ml = guard(calibration.min_lift_choice, p, cfg, raters=submitted)
    st, sitems = guard(calibration.stacked_votes, p, submitted)
    rates = guard(lambda: calibration.rater_rates(st, sitems, cfg.get("calib_rate_items")))
    band = float(cfg.k["flag_band"])
    by_rater = {}
    for j, rt in enumerate(submitted):
        fb = res["feedback_by_rater"][rt]
        for k, mk, dk in (("positive", "median_positive", "positive_minus_median"), ("unjudgeable", "median_unjudgeable", "unjudgeable_minus_median")):
            x, m, d = rates[j][k], res[mk], fb[dk]
            same = (math.isnan(x - m) and math.isnan(d)) or abs((x - m) - d) < 1e-12
            if not same:
                raise RuntimeError("rater_rates 와 pass_rule 의 차가 맞지 않는다")
        dp, du = fb["positive_minus_median"], fb["unjudgeable_minus_median"]
        inside = bool(abs(dp) <= band and abs(du) <= band)      # NaN → False(pass_rule 과 같은 셈)
        by_rater[rt] = {"positive": rates[j]["positive"], "unjudgeable": rates[j]["unjudgeable"],
                        "positive_minus_median": dp, "unjudgeable_minus_median": du, "inside_band": inside, "n_done": n_done[rt]}
    if sum(1 for v in by_rater.values() if not v["inside_band"]) != res["n_raters_outside_band"]:
        raise RuntimeError("띠 밖 평가자 수가 pass_rule 과 맞지 않는다")
    unknown_items = sorted({k for rec in final.values() for k in list((rec.get("items") or {}).keys()) + list((rec.get("band") or {}).keys())
                            if k not in lab["items"]})

    # 되먹임 — 제출한 평가자마다(07 «맞춰 보기 묶음을 끝낸 평가자 한 분씩»)
    fbk = Feedback(p, lab, cfg, codes, io)
    texts = {}
    for rt in submitted:
        fills = [fbk.table_fill(rt, rows_of[rt], unit_of)]
        fills += rate_fills(by_rater[rt]["positive"], res["median_positive"])
        fills += rate_fills(by_rater[rt]["unjudgeable"], res["median_unjudgeable"])
        fills.append(date_text if date_text else "[[날짜]]")
        texts[rt] = fill_template(parts, fills).encode("utf-8")

    calib_gate = ({"round1": "pass" if res["passed"] else "fail"} if a.round == 1 else
                  {"round1": None, "note": "2바퀴 결과는 calib_gate.json 칸이 없다 — round1 은 fail 그대로 · 결과는 F2 에(미달이면 «보정 미달» · ¶3.5)"})
    judgment = {
        "round": a.round, "bundle_title": title, "passed": res["passed"], "alpha_stacked": res["alpha_stacked"],
        "n_stacked_rows": res["n_stacked_rows"], "alpha_ok": res["alpha_ok"], "n_raters_outside_band": res["n_raters_outside_band"],
        "median_positive": res["median_positive"], "median_unjudgeable": res["median_unjudgeable"], "rate_items": res["rate_items"],
        "feedback_by_rater": res["feedback_by_rater"], "rates_by_rater": by_rater,
        "thresholds": {"calib_alpha": float(cfg.k["calib_alpha"]), "flag_band": band},
        "panel": {"raters": submitted, "n_raters": len(submitted), "n_units": int(p.N),
                  "units_by_exercise": {ex: int((p.exercise == ex).sum()) for ex in ("arm", "knee")}},
        "not_submitted": {"n": len(no_round) + len(no_done), "raters": sorted(no_round + no_done),
                          "no_adopted_round": no_round, "adopted_but_no_done": no_done},
        "test_links_excluded": sorted(test_raters & set(cal_bundle)),
        "min_lift": ml, "calib_gate": calib_gate,
    }
    checks = {
        "key_columns_read": log["key"].get("read"), "key_columns_dropped_forbidden": log["key"].get("dropped_forbidden"),
        "table_columns_read": log["table"]["read"], "table_columns_dropped": log["table"]["dropped"],
        "table_columns_dropped_forbidden": log["table"]["dropped_forbidden"],
        "rounds": log.get("rounds"), "rounds_total": log["judgments"].get("rounds_total"), "path_kind": log["judgments"].get("path_kind"),
        "cal_rounds_used": len(cal_rounds), "same_save_twice": log.get("same_save_twice", 0), "dup_units_resolved": plog.get("dup_units_resolved"),
        "ai_confirm_false": sorted(r["rater"] for r in cal_rounds if not r.get("ai_confirm")), "unknown_item_keys": unknown_items,
        "export_rubric": export_rubric,
    }
    stamp = stamp_check([D_DIR / f for f in D_FILES] + [RUBRIC])
    tmpl_sha = sha256_bytes(tmpl_bytes)
    note2 = note2_check(tmpl, tmpl_sha)
    switches_read = sorted(set(cfg.read_log))
    result = {"judgment": judgment, "checks": checks,
              "decisions": {"values": values, "as_given": raw_dec, "required": required, "where": {k: PATH_SWITCHES[k] for k in sorted(PATH_SWITCHES)}},
              "switches_read": switches_read,
              "feedback_files": {f"되먹임_{a.round}바퀴_{rt}.md": sha256_bytes(b) for rt, b in texts.items()},
              "feedback_date_filled": bool(date_text)}
    me = pathlib.Path(__file__).resolve()
    provenance = {
        "created_at": started.isoformat(timespec="seconds"), "script": me.name, "script_sha256": sha256_file(me),
        "inputs": {"key": {"name": pathlib.Path(a.key).name, "sha256": sha256_file(a.key)},
                   "table": {"name": pathlib.Path(a.table).name, "sha256": sha256_file(a.table)},
                   "decisions": {"name": pathlib.Path(a.decisions).name, "sha256": sha256_file(a.decisions)},
                   "judgments": {"mode": mode, "folder": src.name, "files": data_files(src, mode)}},
        "analysis_code": {f: sha256_file(D_DIR / f) for f in D_FILES}, "config_sha256": base.sha256(),
        "template": {"file": tmpl.name, "round": a.round, "sha256": tmpl_sha, "block_sha256": sha256_bytes(blk.encode("utf-8"))},
        "rubric": {"file": f"_통과판/{TOOL_PASS}/{RUBRIC.name}", "sha256": sha256_file(RUBRIC), "version": rub.get("version")},
        "f1a_stamp_check": stamp, "note2_stamp_check": note2, "python": sys.version.split()[0],
    }
    doc = {"schema": SCHEMA, "result": result, "provenance": provenance}
    jbytes = dump_json(doc)
    summary = summary_text(a.round, title, judgment, values, raw_dec, required, stamp, texts, date_text, checks, tmpl.name, note2)

    out.mkdir(parents=True)
    (out / f"보정_{a.round}바퀴_판정.json").write_bytes(jbytes)
    for rt, b in texts.items():
        (out / f"되먹임_{a.round}바퀴_{rt}.md").write_bytes(b)
    (out / f"보정_{a.round}바퀴_요약.md").write_bytes(summary.encode("utf-8"))
    verdict = "통과" if res["passed"] else "미달"
    al = res["alpha_stacked"]
    print(f"보정 {a.round}바퀴: {verdict} · 묶음 α {al:.3f} · 띠 밖 {res['n_raters_outside_band']}명 · 미제출 {judgment['not_submitted']['n']}명 · 되먹임 {len(texts)}개"
          if math.isfinite(al) else f"보정 {a.round}바퀴: {verdict} · 묶음 α 낼 수 없음 · 띠 밖 {res['n_raters_outside_band']}명 · 미제출 {judgment['not_submitted']['n']}명 · 되먹임 {len(texts)}개")
    if a.round == 1:
        print(f"calib_gate.json round1 = \"{calib_gate['round1']}\"")
    if stamp["mismatch"] or stamp["not_listed"] or not stamp["list_found"]:
        print("⚠️ F1a 지문과 다른(또는 목록에 없는) 파일로 돌았다 — 요약 첫 줄을 본다", file=sys.stderr)
    if note2["mismatch"] or note2["not_listed"]:
        print("⚠️ 쪽지 2 지문과 다른(또는 목록에 없는) 되먹임 틀로 돌았다 — 요약 첫 줄을 본다", file=sys.stderr)
    print(f"되먹임 틀 {tmpl.name}" + ("" if note2["list_found"] else " · 쪽지 2 목록 없음 — 틀 지문은 provenance 에만"))
    print(f"판정 파일 sha256 {sha256_bytes(jbytes)[:16]} · 출력 폴더 {out.name}")
    return 0


def summary_text(rnd, title, jd, values, raw_dec, required, stamp, texts, date_text, checks, tmpl_name, note2):
    L = []
    warn = []
    if not stamp["list_found"]:
        warn.append("F1a 지문 목록(부록F_지문목록.sha256)을 찾지 못해 코드 · 설정 · 기준표 지문을 대 보지 못했다")
    if stamp["mismatch"]:
        warn.append("F1a 지문과 다른 파일로 돌았다: " + ", ".join(stamp["mismatch"]) + " — 정정 기록 없이 되먹임을 보내지 않는다")
    if stamp["not_listed"]:
        warn.append("F1a 지문 목록에 없는 파일: " + ", ".join(stamp["not_listed"]))
    if note2["mismatch"]:
        warn.append("쪽지 2 지문과 다른 되먹임 틀로 돌았다: " + ", ".join(note2["mismatch"]) + " — 정정 기록 없이 되먹임을 보내지 않는다")
    if note2["not_listed"]:
        warn.append("쪽지 2 지문 목록에 없는 되먹임 틀: " + ", ".join(note2["not_listed"]) + " — 찍히지 않은 틀이다 · 보내기 전에 메인이 본다")
    if checks.get("export_rubric") and not checks["export_rubric"]["match"]:
        warn.append(f"내보내기 결과에 적힌 기준표 지문이 통과판 {TOOL_PASS} 기준표(되먹임 글자를 가져온 것)와 다르다"
                    f"(지문 {checks['export_rubric']['n_distinct']}가지) — 평가자 화면의 글과 되먹임 글이 다를 수 있다 · 보내기 전에 판을 맞춘다")
    if checks["unknown_item_keys"]:
        warn.append("기준표에 없는 문항 칸이 기록에 있다(이 명령은 쓰지 않았다): " + ", ".join(checks["unknown_item_keys"]))
    L.append(f"# 보정 {rnd}바퀴 판정 요약 — 교수님 · 메인용(평가자에게 보내지 않는다)")
    L.append("")
    if warn:
        for w in warn:
            L.append(f"- ⚠️ {w}")
        L.append("")
    verdict = "통과" if jd["passed"] else "미달"
    L.append(f"- 판정: **{verdict}** ({title} · 통과 규칙 = 운동마다 관문 문항을 쌓은 묶음 α ≥ {jd['thresholds']['calib_alpha']:.2f} 이고 "
             f"모든 평가자의 양성 비율 · 판정 불가 비율이 각각 패널 중앙값 ±{jd['thresholds']['flag_band']:.2f} 안 — F1a ¶3.5)")
    al = jd["alpha_stacked"]
    L.append(f"- 묶음 α(쌓은 점추정): {al:.3f} · 쌓은 줄 {jd['n_stacked_rows']} · 문턱 이상: {'예' if jd['alpha_ok'] else '아니오'}"
             if al is not None and math.isfinite(al) else f"- 묶음 α: 낼 수 없음(쌓은 줄 {jd['n_stacked_rows']}) · 문턱 이상: 아니오")
    outside = [rt for rt, v in jd["rates_by_rater"].items() if not v["inside_band"]]
    def f3(x):
        return "—" if x is None or not math.isfinite(x) else f"{x:+.3f}"
    det = " · ".join(f"{rt}(양성 {f3(jd['rates_by_rater'][rt]['positive_minus_median'])} · 판정 불가 {f3(jd['rates_by_rater'][rt]['unjudgeable_minus_median'])})" for rt in outside)
    L.append(f"- 띠 밖 평가자: {len(outside)}명" + (f" — {det}" if outside else ""))
    m = lambda x: "—" if x is None or not math.isfinite(x) else f"{x:.3f}"
    L.append(f"- 패널 중앙값: 양성 비율 {m(jd['median_positive'])} · 판정 불가 비율 {m(jd['median_unjudgeable'])}(rate_items = {jd['rate_items']})")
    L.append(f"- 판정에 든 평가자: {jd['panel']['n_raters']}명 · 단위 {jd['panel']['n_units']}(팔 {jd['panel']['units_by_exercise']['arm']} · 무릎 {jd['panel']['units_by_exercise']['knee']})")
    ns = jd["not_submitted"]
    L.append(f"- 미제출 평가자: {ns['n']}명" + (f"({', '.join(ns['raters'])} — 채택된 회차 없음 {len(ns['no_adopted_round'])} · 채택됐으나 끝낸 영상 0 {len(ns['adopted_but_no_done'])})" if ns["n"] else "")
             + (f" · 연습용 링크로 보고 뺀 기호 {', '.join(jd['test_links_excluded'])}" if jd["test_links_excluded"] else ""))
    if rnd == 1:
        g = jd["calib_gate"]["round1"]
        L.append(f"- 서버 calib_gate.json 에 쓸 값: `\"round1\": \"{g}\"` — 꼴 `{{\"schema\": \"calib-gate/1\", \"round1\": \"{g}\", \"main_open\": [...]}}`")
        L.append("  - main_open(본 판정 첫 묶음을 열 기호)은 이 명령이 정하지 않는다 — 본 판정을 여는 날(되먹임 §3 의 날짜)에 맞춰 [session label withheld] 가 넣는다"
                 "(11-15 서버 원본: main_open 에 든 기호만, 앞 묶음을 낸 뒤 본 판정이 열린다)")
        if g == "fail":
            L.append("  - fail 이면 서버가 1바퀴를 낸 평가자에게 «연습 2바퀴»를 연다(11-15 서버 원본) → 2바퀴가 끝나면 이 명령을 --round 2 로 다시 돌린다")
    else:
        L.append("- 서버 calib_gate.json: 2바퀴 결과를 적는 칸은 없다 — round1 은 \"fail\" 그대로 두고 본 판정을 열 기호를 main_open 에 넣는다 · "
                 "2바퀴 결과는 F2 에 적는다(미달이면 «보정 미달» · 본 판정은 그대로 — ¶3.5)")
    L.append(f"- «최소 들림» 두 수준: {jd['min_lift']['choice']}({jd['min_lift']['why']} — 기록만 · 판정에 쓰지 않음)")
    L.append(f"- 되먹임 파일: {len(texts)}개(" + ", ".join(f"되먹임_{rnd}바퀴_{rt}.md" for rt in texts) + f") · 틀 {tmpl_name}"
             + (f" · [[날짜]] = «{date_text}»" if date_text else " · [[날짜]] 는 채우지 않았다 — 보내기 전에 채운다(--date)"))
    if not note2["list_found"]:
        L.append("- 쪽지 2 목록 없음 — 틀 지문은 provenance 에만(쪽지 2 를 찍은 뒤에 돌리면 그 목록과 대 본다)")
    if checks["ai_confirm_false"]:
        L.append(f"- ⚠️ «AI 도구를 쓰지 않았다» 확인이 없는 보정 회차: {', '.join(checks['ai_confirm_false'])} — 이 판정에서는 빼지 않았다"
                 "(A-5.1 의 제외는 primary analysis 규칙이고 보정 판정에는 따로 적힌 규칙이 없다 · 그 평가자에게 확인하고 사유는 U2 전에 기록)")
    L.append("- 쓴 결정 값(보정 경로가 읽는 결정 전 칸 · 메인이 찍은 쪽지와 같은지 본다):")
    for k in sorted(values):
        shown = raw_dec.get(k, values[k])
        L.append(f"  - {k} = {json.dumps(shown, ensure_ascii=False)}" + ("" if k in required else "(분석_설정.json 에서 이미 정해짐)"))
    L.append("- 자세한 값 · 입력 지문 · 코드 지문: 같은 폴더의 " + f"보정_{rnd}바퀴_판정.json")
    return "\n".join(L) + "\n"


def main(argv=None):
    try:
        a = parse_args(argv)
        return run(a)
    except Stop as e:
        print(f"멈춤(rc {e.rc}): {e}", file=sys.stderr)
        return e.rc


if __name__ == "__main__":
    sys.exit(main())
