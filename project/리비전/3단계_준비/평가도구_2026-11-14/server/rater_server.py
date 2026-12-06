#!/usr/bin/env python3
"""평가 도구 서버 판 v0.2 시제품 — «링크만 누르면 시작»(지시문 추가 요구 2).

표준 라이브러리만 쓴다(의존성 0). 화면은 로컬 판과 같은 app.js(dist/평가도구_v0.2_서버.html)이고,
이 서버는 읽기 · 저장 층만 맡는다.

  GET  /r/<토큰>        개인 링크 — 쿠키(HttpOnly · SameSite=Lax · https 면 Secure)로 옮기고 / 로 303(주소창에서 토큰이 사라진다) · 11-16 Strict→Lax: 웹메일 · 웹 메신저 화면에서 누른 링크도 열리게(관리 쿠키는 Strict 그대로)
  GET  /                쿠키가 없으면 404 · 약정서에 동의하기 전이면 동의 화면(약정서 전문 + 필수 동의 한 칸 + 고르는 동의 두 줄) · 동의한 뒤에만 도구(서버 판 html)
                        · 묶음에 약정서가 없으면 503(«준비 중» — 동의 없이 여는 길은 없다)
  POST /api/consent     동의 저장(11-15 교수님 결정 «시작전» 동의) — 필수 동의 true · 고르는 동의 둘 yes|no · 약정서 글 sha256 이 맞을 때만 · 한 번만(덮어쓰지 않음 · 거두기는 메일)
  GET  /판정기준         판정 기준 글(묶음 «판정기준.md») — 동의한 뒤에만
  동의 전에는 /api/session · /영상 · /안내 · /판정기준 · POST /api/save · /api/restart 를 내주지 않는다(화면이 아니라 서버에서 막는다 · GUARD:consent)
  GET  /api/session     그 평가자의 manifest · 진행 · 서버 시각(쿠키 · 동의 필요)
  POST /api/save        답 하나마다 — 멱등 키(cid, seq) · 덧붙이기 기록(JSONL) + 상태 파일(원자적 쓰기)
  GET  /영상/<번호>.mp4  Range 스트리밍 — 그 평가자 묶음의, 지금 열린 묶음의, 아직 끝내지 않은 영상만
  GET  /안내/<이름>      연습 영상 · 따라 하기 음성(안내/voice/<key>.mp3) — 정해진 이름만
  GET  /api/adj         조정 묶음(11-15 14:2x 교수님 결정 «도구에 조정 묶음» · 재설계서 4-9) — 그 평가자의 조정 목록 파일(--adj-dir/<기호>.json)이 있고
                        그 평가자가 마지막 묶음(재판정 · 없으면 본 판정 마지막 묶음)을 낸 뒤에만 영상 번호 · 물음 · 답 수(이름 없이)를 내준다(S5 보호 · GUARD:adj-gate).
                        그 전에는 목록이 있다는 것도 알리지 않는다(null). /api/session 에도 같은 칸(adjudication)이 그때만 붙는다.
  POST /api/adj/save    조정 답 — 본 판정과 같은 멱등 저장(cid · seq · JSONL) · 본 판정 기록(처음 답)과 따로(상태 파일의 adj 칸) · 목록 밖 영상 · 물음은 받지 않는다 · 마감(close_at) 뒤 422
  GET  /영상/<번호>.mp4  조정 묶음이 열린 동안에는 목록에 든 그 평가자 자신의 영상 가운데 끝내지 않은 것(+ 방금 끝낸 한 편)도
  GET  /a/<관리 토큰>    교수님 진행 화면 링크 — 관리 쿠키로 옮기고 /admin 으로 303
  GET  /admin           회차 대장(시각 · 편수 · 머문 시간 · 채택 상태) — 판정 내용은 어디에도 없다(추가 요구 3 C-5 · 5 G-5)
  GET  /admin/api/ledger · POST /admin/api/{adopt, adopt-recommended, new-attempt}   (관리 쿠키 · Path=/admin)
  POST /api/restart     연습용(test) 링크만 — 모든 묶음에 새 회차(실제 링크는 403)
  GET  /healthz         건강 확인({"ok": true} 만)
그 밖은 모두 404 — 목록 보기 없음. 평가자끼리는 서로의 자료에 닿지 못한다(쿠키 → 평가자 → 그 평가자 것만).

서버에 남는 것(기본값): 평가자 기호 · 서버 시각 · 답(JSONL · 상태 파일) · 신고 표식 · 동의 기록(기호 · 서버 시각 · 약정서 글 지문 · 고른 동의 둘). IP · User-Agent 는 남기지 않는다
(--log-ip · --log-ua 로만 켠다). 접근 기록(access log)은 기본으로 쓰지 않는다.

보정 관문(11-15 검수 H3 · F1a ¶3.5 · A-5.4 · ¶7.1 · GUARD:calib) — 운영자 파일 <--data>/calib_gate.json([session label withheld] 가 ssh 로 원자적으로 쓴다 · 서버는 읽기만 · 요청마다 다시 본다):
  {"schema": "calib-gate/1", "round1": "pending" | "pass" | "fail", "main_open": ["P01", ...]}
  - 묶음 역할은 제목으로 가른다: «연습 1바퀴» = 1바퀴 · «연습 2바퀴» = 2바퀴 · 연습 뒤 첫 비연습 묶음 = 본 판정 첫 묶음(연습 묶음이 없는 묶음에는 관문 없음).
  - 2바퀴: pass → 쓰지 않음(skipped · 열리지 않고 뒤를 막지 않음) · pending → 1바퀴를 낸 뒤 «보정 결과 기다림» · fail → 1바퀴를 내면 열림.
  - 본 판정 첫 묶음: pending → «보정 결과 기다림» · 그 기호가 main_open 에 없으면 «본 판정 열기 전» · 둘 다 아니면 실제 앞 묶음(pass 면 1바퀴 · fail 이면 2바퀴)을 낸 뒤.
  - 파일이 없으면 pending · [](닫힘이 기본) · 깨진 JSON · 다른 schema · 모르는 round1 도 닫힘 + 관리 화면 경고 + 서버 기록. 연습용(test) 링크는 관문 없이 차례만.
  - 닫힌 묶음의 영상은 내주지 않는다(gate_of_video · 404). 답 저장(POST /api/save)은 지금처럼 받는다(늦게 온 답을 잃지 않게).
조정 목록 파일(서버용 · 답 수가 들어 있다 — 사람이 열지 않는다 · 서버는 지문과 건수만 찍는다): --adj-dir(기본 <--data>/adjudication)/<기호>.json
  {"schema": "rater-adjudication/0.1", "rater": "P01", "close_at": "2026-11-30T23:59:00+09:00" | null,
   "videos": [{"video": "12345678", "copy_version": 1, "items": [{"item": "E0b", "votes": [["none", 4], ["slight", 3]]}]}]}
  - video = 그 평가자 묶음의 영상 번호(본 판정에서 본 그 번호) · copy_version = 지금 묶음의 판과 같아야 한다 · 60편까지(4-9 상한)
  - item = 기준표 문항 id(전체 판정 E0a · 그 운동의 문항 · 범위 띠) — G-J · 카메라는 받지 않는다 · votes = [보기 code, 표 수] 짝(그 문항의 보기만)
  - 꼴이 하나라도 틀리면 그 평가자의 조정 묶음을 열지 않는다(실패하면 닫음 · 관리 화면 «목록 오류»). 본 판정에서 그 평가자가 얼굴을 신고한 영상은 건너뛴다(둘째 그물).
  - 사람이 읽는 목록(영상 번호 · 문항만 · 답 수 없음)은 목록을 내는 고정 스크립트가 따로 낸다 — 서버는 읽지 않는다.
쓰는 법:
  python3 server/rater_server.py --pkg-root <make_package 의 --out> --data <쓰기 폴더> --tool dist/평가도구_v0.2_서버.html \
      [--host 127.0.0.1] [--port 0] [--port-file <경로>] [--adj-dir <조정 목록 폴더>]
토큰은 server/issue_links.py 로 만든다(서버는 토큰의 sha256 만 갖는다).
"""
import argparse
import datetime as dt
import hashlib
import hmac
import html as htmlmod
import http.cookies
import http.server
import json
import os
import pathlib
import re
import socketserver
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
SERVER_VERSION = "rater-server/0.3"
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{22,86}$")       # 128 비트 이상(issue_links 는 32 바이트 = 256 비트)
VID_RE = re.compile(r"^/영상/(\d{8})\.mp4$")
GUIDE_RE = re.compile(r"^/안내/((?:voice/)?[A-Za-z0-9가-힣_.-]{1,80})$")
RECKEY_RE = re.compile(r"^(\d{8})@v(\d{1,4})$")
CID_RE = re.compile(r"^[0-9a-f]{32}$")
CHUNK = 256 * 1024


ANSWER_FIELDS = ("status", "view", "judgeability", "items", "overall", "band", "items_asked", "face_flag", "fixing", "step")


def answer_sig(rec):
    """두 창 맞서기를 가르는 «답» — 머문 시간 · 연 횟수 · 재생 횟수 · 받기 기록 · 서버 시각은 넣지 않는다"""
    # 빈 값 · 처음 값(하는 중 · 첫 화면)은 빼고 잰다 — 다른 창이 영상을 «열기만» 한 새 기록(답 없음)은 답을 바꾼 것이 아니다(11-14 시험: 연 것만으로 맞춤이 일어났다)
    d = {f: (rec or {}).get(f) for f in ANSWER_FIELDS}
    d = {f: v for f, v in d.items() if v not in (None, {}, [], False, "") and not (f == "status" and v == "in_progress") and not (f == "step" and v == "main")}
    return json.dumps(d, sort_keys=True, ensure_ascii=False)


NO_LINK_HTML = "<!doctype html><meta charset=utf-8><title>링크</title><p>링크가 맞지 않습니다. 받은 링크를 그대로 열어 주세요.</p>".encode()
NO_AGREEMENT_HTML = "<!doctype html><meta charset=utf-8><title>준비 중</title><p>이 링크는 아직 열 수 없습니다(준비 중). 안내를 보낸 분께 알려 주세요.</p>".encode()

# ---------- 약정서 동의(11-15 교수님 결정 «동영상판정시 클릭한번으로» «시작전») — 평가 도구 첫 화면에서 한 번. GUARD:consent
# 근거(화면 글에는 조문을 넣지 않는다): 개인정보 보호법 시행령 제17조②4호(인터넷 홈페이지에 동의 내용을 싣고 동의 여부를 표시하게 하는 방법) ·
# 같은 조① 네 조건(자유로운 의사 · 구체적이고 명확 · 쉽게 읽을 문구 · 동의 여부를 명확히 표시) · ④ 고르는 동의는 고를 수 있다는 사실을 명확히(2026-11-10 시행판).
TEXT_FILES = {"agreement": "약정서.md", "criteria": "판정기준.md"}     # make_package.py 와 같은 이름(시험이 맞대 본다)
OPTIONAL_KEYS = ("publish_record", "acknowledge_name")                 # 약정서 9절 두 줄의 차례(공개 · 감사의 글)
CONSENT_SCHEMA = "rater-consent/0.1"
CONSENT_CHOICES = ("yes", "no")
REQUIRED_TEXT = "위 약정서의 내용(8절 개인정보 수집 · 이용 포함)에 동의합니다"

# ---------- 조정 묶음(11-15 14:2x 교수님 결정 «도구에 조정 묶음 (추천)» · 재설계서 v0.4 4-9 · F1a 부록 A-5.5 · 평가자 글 08) — GUARD:adj-gate
# 본 판정 · 재판정 묶음과 따로 둔다(상태 파일의 adj 칸 · 저장 길 /api/adj/save) — 처음 답(본 판정 기록 · 회차 파일)은 조정이 건드리지 않는다(08 «처음 답은 그대로 남습니다»).
ADJ_SCHEMA = "rater-adjudication/0.1"            # 서버용 목록 파일(답 수가 들어 있다 — 사람이 열지 않는다)
ADJ_STATE_SCHEMA = "rater-adj-state/0.1"
ADJ_PROGRESS_SCHEMA = "rater-adj-progress/0.1"   # app.js 와 같은 값
ADJ_BUNDLE = "adj"                               # 화면 · 기록의 묶음 이름(manifest 의 묶음이 아니다)
ADJ_MAX_VIDEOS = 60                              # 4-9 «한 사람 60편 상한» — 자르기는 목록을 내는 스크립트 몫 · 넘는 목록은 열지 않는다(둘째 그물)
ADJ_ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{3}|\.\d{6})?)?(Z|[+-]\d{2}:\d{2})")

# ---------- 보정 관문(11-15 20:10 검수 H3 · F1a ¶3.5 · 부록 A-5.4 · ¶7.1 · 평가자 글 02 16–17행 · 07 §3) — GUARD:calib
# 12 단위 1바퀴 → 이름 없는 되먹임 → 통과면 본 판정 · 아니면 다른 12 단위로 2바퀴 → 본 판정(«If round 1 passes there is no round 2»).
# 앞 묶음을 냈다고 다음 연습 · 본 판정 묶음이 저절로 열리지 않는다 — 운영자 파일이 열 때까지 닫혀 있다(닫힘이 기본 · fail-closed).
CALIB_FILE = "calib_gate.json"                   # <--data>/calib_gate.json — 운영자([session label withheld])가 ssh 로 원자적으로 쓴다 · 서버는 요청마다 다시 본다(mtime · ctime · 크기 · inode 캐시)
CALIB_SCHEMA = "calib-gate/1"
CALIB_ROUND1 = ("pending", "pass", "fail")       # 없는 파일 · 깨진 파일 · 모르는 값 = pending(닫힘)
CALIB_LOG = "_calib_gate.jsonl"                  # <--data>/log/ — 내용(바이트 지문)이 바뀐 것을 처음 볼 때마다 한 줄(서버 판만 · 내보내기는 쓰지 않는다)
PRACTICE_TITLES = ("연습 1바퀴", "연습 2바퀴")     # make_package.py(F1a 에 찍힘 · 고치지 않는다)의 묶음 제목 그대로 — 묶음 역할은 제목으로 가른다(app.js 와 같은 값)


def parse_tz_iso(s):
    """시간대가 붙은 ISO 시각(조정 목록 close_at) → ms · 시간대가 없거나 꼴이 틀리면 None(실패하면 닫음 — 목록 오류)"""
    if not isinstance(s, str) or not ADJ_ISO_RE.fullmatch(s):
        return None
    try:
        t = dt.datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)   # py3.9 의 fromisoformat 은 끝의 Z 를 모른다
    except ValueError:
        return None
    return t.timestamp() * 1000 if t.tzinfo else None


def md_inline(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", htmlmod.escape(s, quote=False))


def md_html(text):
    """평가자 글(B_평가자_글 꼴)에 쓰인 작은 마크다운만 — 제목(## · ###) · 문단 · 목록(두 칸 들여쓰기 한 단까지) · 표 · **굵게**. 나머지는 글자 그대로(모두 이스케이프)"""
    out, para, items, rows = [], [], [], []

    def close_para():
        if para:
            out.append("<p>" + " ".join(md_inline(x) for x in para) + "</p>")
            para.clear()

    def close_list():
        if not items:
            return
        buf, sub = ["<ul>"], False
        for n, (lvl, s) in enumerate(items):
            if lvl and n:                       # 두 칸 들여쓴 줄 = 바로 앞 줄 아래 목록
                if not sub:
                    buf.append("<ul>")
                    sub = True
                buf.append("<li>" + md_inline(s) + "</li>")
                continue
            if sub:
                buf.append("</ul></li>")
                sub = False
            elif n:
                buf.append("</li>")
            buf.append("<li>" + md_inline(s))
        buf.append("</ul></li></ul>" if sub else "</li></ul>")
        out.append("".join(buf))
        items.clear()

    def close_table():
        if not rows:
            return
        cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
        head, body = cells[0], cells[1:]
        if body and all(re.fullmatch(r":?-{2,}:?", c) for c in body[0]):
            body = body[1:]
        out.append("<div class=tbl><table><thead><tr>" + "".join(f"<th>{md_inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                   + "".join("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table></div>")
        rows.clear()

    for ln in text.splitlines():
        s = ln.rstrip()
        if not s.strip():
            close_para(), close_list(), close_table()
            continue
        mh = re.match(r"^(#{1,6})\s+(.*)$", s)
        if mh:
            close_para(), close_list(), close_table()
            n = min(max(len(mh.group(1)), 2), 4)     # 쪽 제목(h1)은 서버가 단다
            out.append(f"<h{n}>{md_inline(mh.group(2))}</h{n}>")
            continue
        if s.lstrip().startswith("|"):
            close_para(), close_list()
            rows.append(s)
            continue
        close_table()
        ml = re.match(r"^( *)- (.*)$", s)
        if ml:
            close_para()
            items.append((1 if len(ml.group(1)) >= 2 else 0, ml.group(2)))
            continue
        close_list()
        para.append(s.strip())
    close_para(), close_list(), close_table()
    return "\n".join(out)


PAGE_CSS = ("*{box-sizing:border-box}html,body{margin:0;background:#f3f4f1;color:#161b1a;font-family:-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR','Segoe UI',sans-serif;"
            "font-size:16px;line-height:1.5}h1{font-size:21px;margin:0 0 8px;letter-spacing:-0.01em}.doc h2{font-size:19px;margin:4px 0 8px}.doc h3{font-size:17px;margin:14px 0 6px}.doc h4{font-size:16px;margin:12px 0 4px}"
            ".doc p{margin:0 0 8px}.doc ul{margin:0 0 8px;padding-left:22px}.doc li{margin:2px 0}.tbl{overflow-x:auto;margin:0 0 10px}"
            "table{border-collapse:collapse;background:#fff}th,td{border:1px solid #d3d8d3;padding:5px 9px;text-align:left;vertical-align:top}thead th{background:#eceeeb}")
CONSENT_CSS = ("html,body{height:100%}#consent{display:flex;flex-direction:column;height:100vh;max-width:980px;margin:0 auto;padding:12px 16px}"
               "#agree-text{flex:1 1 auto;min-height:90px;overflow-y:auto;background:#fff;border:1px solid #d3d8d3;border-radius:8px;padding:10px 16px}"
               "#agree-form{flex:0 0 auto;padding-top:8px}.ch{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 12px;border:1px solid #d3d8d3;border-radius:8px;background:#fff;cursor:pointer}"
               ".ch input{width:20px;height:20px;margin:0;flex:0 0 auto;cursor:pointer}.ch.req{display:flex;width:100%}.optnote{margin:6px 0 2px;color:#5f6a67}"
               ".opt{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:4px 0}.otext{flex:1 1 260px}.go{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:8px}"
               "#btn-consent{min-height:48px;padding:0 28px;font:inherit;font-size:18px;font-weight:700;border-radius:8px;border:1px solid #0d5f57;background:#0d5f57;color:#fff;cursor:pointer}"
               "#btn-consent:disabled{opacity:.4;cursor:not-allowed}#c-msg{color:#5f6a67}"
               # 창 높이 420 이하(1280×720 · 배율 150 % → 853×369)에서 7px 넘쳤다(저사양 화면 훑기 11-15) — 제목만 줄인다
               "@media (max-height:420px){#consent h1{font-size:18px;line-height:1.3;margin:0 0 4px}}")
# 단추는 셋(필수 한 칸 · 고르는 동의 두 줄)이 다 골라져야 켜진다 · 서버가 받으면(또는 이미 동의함 409) 다시 열어 도구로 · 글은 미리 고르지 않는다
CONSENT_JS = r"""(() => {
const $ = (s) => document.querySelector(s);
const main = $('#consent'), btn = $('#btn-consent'), req = $('#c-required'), msg = $('#c-msg');
const KEYS = __KEYS__;
const pick = (k) => { const e = document.querySelector('input[name="' + k + '"]:checked'); return e ? e.value : null; };
function upd() { btn.disabled = !(req.checked && KEYS.every((k) => pick(k))); }
document.addEventListener('change', upd);
btn.addEventListener('click', async () => {
  if (btn.disabled) return;
  btn.disabled = true; msg.textContent = '저장하는 중…';
  const body = { required: req.checked === true, agreement_sha256: main.dataset.sha };
  for (const k of KEYS) body[k] = pick(k);
  let r = null;
  try { r = await fetch('api/consent', { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-Rater-Tool': '1' }, body: JSON.stringify(body) }); } catch (e) { r = null; }
  if (r && (r.ok || r.status === 409)) { msg.textContent = '저장되었습니다 — 판정 화면을 엽니다'; location.reload(); return; }
  msg.textContent = !r ? '서버에 닿지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.' : (r.status === 401 ? '받은 링크를 다시 눌러 주세요.' : '저장되지 않았습니다(' + r.status + '). 잠시 뒤 다시 눌러 주세요.');
  upd();
});
upd();
})();"""


def consent_page_html(agreement_text, sha, optional):
    """동의 화면(동의 전 / 에서) — 약정서 평가자 칸 전문 + 필수 동의 한 칸 + 고르는 동의 두 줄(예 · 아니오 · 미리 고르지 않음) + «동의하고 시작». 이름 · 연락처 칸 없음"""
    opts = "".join(
        f'<div class="opt" role="radiogroup" aria-labelledby="ot-{k}" data-key="{k}"><span class="otext" id="ot-{k}">{htmlmod.escape(t)}</span>'
        f'<label class="ch"><input type="radio" name="{k}" value="yes"> 예</label><label class="ch"><input type="radio" name="{k}" value="no"> 아니오</label></div>'
        for k, t in optional)
    js = CONSENT_JS.replace("__KEYS__", json.dumps([k for k, _ in optional]))
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>평가 약정서 — 동의</title>'
            f"<style>{PAGE_CSS}{CONSENT_CSS}</style></head><body>"
            f'<main id="consent" data-sha="{htmlmod.escape(sha)}"><h1>시작하기 전에 — 약정서를 읽고 동의해 주세요</h1>'
            f'<div id="agree-text" class="doc" tabindex="0" role="region" aria-label="약정서 전문">{md_html(agreement_text)}</div>'
            f'<div id="agree-form"><label class="ch req"><input type="checkbox" id="c-required"> <span>{htmlmod.escape(REQUIRED_TEXT)} <b>(필수)</b></span></label>'
            '<p class="optnote">고르는 동의 — «아니오»를 골라도 참여할 수 있습니다</p>'
            f'{opts}<div class="go"><button type="button" id="btn-consent" disabled>동의하고 시작</button><span id="c-msg" role="status"></span></div></div>'
            f"</main><script>{js}</script></body></html>").encode("utf-8")


def criteria_page_html(text):
    """판정 기준 글(동의한 뒤 · 도구의 «판정 기준 글 읽기» · 새 창) — 묶음 «판정기준.md» 그대로"""
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>판정 기준 글</title>'
            f"<style>{PAGE_CSS}main{{max-width:920px;margin:0 auto;padding:16px 20px 40px}}.note{{color:#5f6a67}}</style></head><body>"
            '<main id="criteria" class="doc"><h1>판정 기준 글</h1><p class="note">이 창(탭)을 닫으면 판정 화면으로 돌아갑니다.</p>'
            f"{md_html(text)}</main></body></html>").encode("utf-8")


def write_once(path: pathlib.Path, data: bytes):
    """새 파일로만 쓴다 — 있으면 FileExistsError(덮어쓰지 않는다). 임시 파일에 다 쓰고 fsync 한 뒤 하드 링크로 이름을 붙인다(반쯤 쓴 파일이 보이지 않게)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=path.suffix)   # 권한 600
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)                  # 이미 있으면 FileExistsError
        except FileExistsError:
            raise
        except OSError:                         # 하드 링크를 못 거는 파일 체계 — 배타적 만들기(O_EXCL)로 대신한다
            fd2 = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd2, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def safe_path(raw):
    """기록에 쓸 주소 — 링크 토큰(/r/ · /a/ 뒤)과 8자리 넘는 숫자를 가린다"""
    path = urllib.parse.unquote(raw.split("?")[0], errors="replace")
    path = re.sub(r"^/(r|a)/.*", r"/\1/*", path)
    return re.sub(r"\d{8}", "########", path)


def now_ms():
    # 시험에서만 서버 시계를 옮긴다(RATER_TEST_CLOCK_OFFSET_S) — 날짜 문이 서버 시계로 도는지 재려고
    return time.time() * 1000 + float(os.environ.get("RATER_TEST_CLOCK_OFFSET_S", "0")) * 1000


def iso(ms=None):
    ms = now_ms() if ms is None else ms
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(ms % 1000):03d}Z"


def parse_iso(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc).timestamp() * 1000
    except Exception:
        return None


def day_start(ms):
    d = dt.datetime.fromtimestamp(ms / 1000)          # 서버의 지역 시간(컨테이너는 TZ=Asia/Seoul)
    return dt.datetime(d.year, d.month, d.day).timestamp() * 1000


def parse_local_date(s):
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(s))
    if not m:
        return float("nan")
    try:
        return dt.datetime(int(m[1]), int(m[2]), int(m[3])).timestamp() * 1000
    except ValueError:
        return float("nan")


def calib_roles(bundles):
    """보정 관문의 묶음 역할(app.js calibRoles 와 같다) — {"r1": 자리, "r2": 자리 | None, "main": 자리 | None} · 연습 묶음이 없으면 None(관문 없음).
    r1 = 제목이 «연습 1바퀴»인 첫 묶음 · r2 = «연습 2바퀴»인 첫 묶음 · main = 마지막 연습 묶음 뒤 첫 비연습 묶음(본 판정 첫 묶음)."""
    r1 = r2 = None
    for i, b in enumerate(bundles):
        t = b.get("title")
        if t == PRACTICE_TITLES[0] and r1 is None:
            r1 = i
        elif t == PRACTICE_TITLES[1] and r2 is None:
            r2 = i
    if r1 is None and r2 is None:
        return None
    last = max(i for i in (r1, r2) if i is not None)
    main = next((i for i in range(last + 1, len(bundles)) if bundles[i].get("title") not in PRACTICE_TITLES), None)
    return {"r1": r1, "r2": r2, "main": main}


def calib_roles_line(rater, bundles):
    """서버 기록(stderr) 한 줄 — 그 평가자 묶음에서 찾은 보정 관문 역할(연습 묶음이 없으면 관문을 걸지 않는다는 것까지)"""
    ro = calib_roles(bundles)
    if ro is None:
        return f"[보정] 평가자 {rater} · 연습 묶음 없음 — 보정 관문 없음(차례 · 날짜 문만)"
    nm = lambda i: bundles[i]["id"] if i is not None else "없음"   # noqa: E731
    return f"[보정] 평가자 {rater} · 연습 1바퀴 {nm(ro['r1'])} · 연습 2바퀴 {nm(ro['r2'])} · 본 판정 첫 묶음 {nm(ro['main'])}"


def calib_view(bundles, calib):
    """(역할, round1) — calib 가 None(연습용 링크 · 옛 호출)이거나 연습 묶음이 없으면 (None, None) · 모르는 round1 은 pending(닫힘)"""
    roles = calib_roles(bundles) if calib is not None else None
    if roles is None:
        return None, None
    r1 = calib.get("round1")
    return roles, (r1 if r1 in CALIB_ROUND1 else "pending")


def prev_bundle(bundles, idx, prog_bundles, roles, r1):
    """«앞 묶음» 자리 — 쓰지 않는 2바퀴(1바퀴 통과 · 내지 않은 것 = skipped)는 건너뛴다 · 없으면 None"""
    i = idx - 1
    while i >= 0 and roles and i == roles["r2"] and r1 == "pass" and not ((prog_bundles or {}).get(bundles[i]["id"]) or {}).get("exported_at"):
        i -= 1
    return i if i >= 0 else None


def bundle_gate(bundles, idx, prog_bundles, now, sequential=True, closed_locked=True, ignore_dates=False, calib=None):
    """app.js bundleGate 와 같은 규칙 — 다만 서버 시계 · 서버가 받은 시각(server_exported_at)으로 잰다. GUARD:gate
    ignore_dates = 연습용(test) 링크 — 날짜 문을 무시한다(차례만 지킨다 · 추가 요구 5 G-4).
    calib = 보정 관문(실제 링크만 · GUARD:calib) {"round1": pending|pass|fail, "main_open": 이 평가자를 열었나} · None 이면 관문 없음.
      2바퀴: pass → skipped(열리지 않고 뒤를 막지 않음) · pending → 1바퀴를 냈으면 wait_calib(안 냈으면 wait_prev) · fail → 1바퀴를 내면 열림.
      본 판정 첫 묶음: pending → wait_calib · main_open 아님 → wait_main · 둘 다 아니면 실제 앞 묶음(pass 면 1바퀴 · fail 이면 2바퀴)을 냈을 때."""
    b = bundles[idx]
    pb = (prog_bundles or {}).get(b["id"]) or {}
    if pb.get("exported_at"):
        return "done"
    roles, r1 = calib_view(bundles, calib)
    if roles:
        if idx == roles["r2"] and r1 == "pass":
            return "skipped"
        if idx == roles["main"] and r1 == "pending":
            return "wait_calib"
        if idx == roles["main"] and calib.get("main_open") is not True:
            return "wait_main"
    prev_export = None
    pi = prev_bundle(bundles, idx, prog_bundles, roles, r1)
    if pi is not None:
        prev = (prog_bundles or {}).get(bundles[pi]["id"]) or {}
        prev_export = prev.get("server_exported_at") or prev.get("exported_at")
        if sequential and not prev_export:
            return "wait_prev"
    if roles and idx == roles["r2"] and r1 == "pending":
        return "wait_calib"
    if ignore_dates:
        return "open"
    opens = closes = None
    if b.get("opens_on"):
        opens = parse_local_date(b["opens_on"])
    if b.get("closes_on"):
        closes = parse_local_date(b["closes_on"]) + 86400000
    rule = b.get("open_rule")
    if rule and opens is None:
        if not prev_export:
            return "wait_prev"
        base_ms = parse_iso(prev_export)
        if base_ms is None:
            return "bad_date"
        opens = day_start(base_ms) + (rule.get("after_prev_export_days") or 0) * 86400000
        if rule.get("window_days"):
            closes = opens + rule["window_days"] * 86400000
    if (opens is not None and opens != opens) or (closes is not None and closes != closes):
        return "bad_date"
    if opens is not None and now < opens:
        return "not_yet"
    if closes is not None and now >= closes and closed_locked:
        return "closed"
    return "open"


def bundle_window(bundles, idx, prog_bundles, calib=None):
    """그 묶음이 열리는 때 · 닫히는 때(ms · 없으면 None) — bundle_gate 와 같은 셈(진행 화면 · 추가 요구 18 Z-4 · 앞 묶음은 skipped 를 건너뛴다)"""
    b = bundles[idx]
    opens = parse_local_date(b["opens_on"]) if b.get("opens_on") else None
    closes = parse_local_date(b["closes_on"]) + 86400000 if b.get("closes_on") else None
    rule = b.get("open_rule")
    pi = prev_bundle(bundles, idx, prog_bundles, *calib_view(bundles, calib))
    if rule and opens is None and pi is not None:
        prev = (prog_bundles or {}).get(bundles[pi]["id"]) or {}
        base_ms = parse_iso(prev.get("server_exported_at") or prev.get("exported_at"))
        if base_ms is not None:
            opens = day_start(base_ms) + (rule.get("after_prev_export_days") or 0) * 86400000
            if rule.get("window_days"):
                closes = opens + rule["window_days"] * 86400000
    return opens, closes


def atomic_write(path: pathlib.Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=path.suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def embedded_json(html, el_id):
    m = re.search(r'<script type="application/json" id="' + re.escape(el_id) + r'">(.*?)</script>', html, re.S)
    return json.loads(m.group(1).replace("<\\/", "</")) if m else None


ROW_RE = re.compile(r"^([A-Za-z0-9_-]{1,16})\|([A-Za-z0-9_-]{1,32})\|(\d{1,4})$")
ADOPT_STATUS = ("undecided", "adopted", "practice")
ADOPT_REASONS = ("끝까지 함", "연습으로 해 봄", "중간에 그만둠", "기타")
SEOUL = dt.timezone(dt.timedelta(hours=9))


def seoul(s):
    """서버 시각(UTC ISO) → 화면 · 대장용 Asia/Seoul 글"""
    ms = parse_iso(s) if s else None
    return dt.datetime.fromtimestamp(ms / 1000, SEOUL).strftime("%Y-%m-%d %H:%M:%S") if ms else ""


class Store:
    """서버 자료(쓰기 폴더 --data):
      tokens.json                 링크 토큰의 sha256 → {rater, kind(real|test)} · 관리 토큰 sha256
      state/<기호>.json           평가자 화면이 읽는 «지금 회차» 진행 + 회차 번호표(attempts) — 원자적 쓰기
      rounds/<기호>/<묶음>/a<n>.json  (기호 · 묶음 · 회차) 한 벌 — 그 회차가 지금일 때만 고쳐 쓴다 · 새 회차가 열리면 다시 쓰지 않는다
      log/<기호>.jsonl            받은 저장 한 건마다 한 줄(덧붙이기만 · t_server · t_client · 편 끝 · 묶음 끝 · 새 회차)
      adoption.json · adoption_log.jsonl   채택 상태 · 채택 결정 기록(덧붙이기만)
      flags/<기호>/<번호>_v<판>.flag   얼굴 신고 표식(빈 파일)
      consent/<기호>/<약정서 지문 앞 16>.json   동의 기록 — 한 번만 쓴다(덮어쓰지 않음 · 약정서 글이 바뀌면 새 글에 새로 동의 · 권한 600)
      calib_gate.json             보정 관문 운영자 파일(서버는 읽기만 · GUARD:calib) — {"schema": "calib-gate/1", "round1": "pending"|"pass"|"fail", "main_open": ["P01", …]}
      log/_calib_gate.jsonl       보정 관문 파일 내용이 바뀐 것을 서버가 처음 본 때마다 한 줄(덧붙이기만 · t_server · 지문 앞 16 · round1 · main_open · 파일 상태 · 경고)"""

    def __init__(self, a, serve=False):
        """serve = 서버 판으로 떠 있다(보정 관문 기록 줄을 쓴다) — export_results 는 serve 없이 부른다(읽기만)"""
        self.a = a
        self.serve = serve
        self.calib_lock = threading.Lock()
        self._calib, self._calib_key = None, None
        self._calib_logged, self._calib_seen_at = None, None   # 마지막으로 기록한 내용 표(지문 앞 16 · 파일 없음은 "missing") · 그 내용을 처음 본 서버 시각
        self.pkg_root = pathlib.Path(a.pkg_root).resolve()
        self.data = pathlib.Path(a.data).resolve()
        self.data.mkdir(parents=True, exist_ok=True)
        self.tool_bytes = pathlib.Path(a.tool).read_bytes()
        self.tool_sha = hashlib.sha256(self.tool_bytes).hexdigest()
        html = self.tool_bytes.decode("utf-8")
        self.build = embedded_json(html, "build-info") or {}
        self.config = embedded_json(html, "config-data") or {}
        self.rubric = embedded_json(html, "rubric-data") or {}     # 조정 목록의 문항 · 보기 code 를 대 본다(도구 안 기준표 = 평가자 화면의 기준표)
        # 조정 목록 폴더(기본 <--data>/adjudication) — export_results 는 Namespace(pkg_root, data, tool)로 부른다
        self.adj_dir = pathlib.Path(getattr(a, "adj_dir", None) or (pathlib.Path(a.data) / "adjudication")).resolve()
        self._adj_cache = {}
        if self.build.get("variant") != "server":
            sys.exit("--tool 이 서버 판 html 이 아니다(build-info.variant != server)")
        self.raters = {}
        self.guide = {}
        self._pkg_sig = None
        self._pkg_checked = 0.0
        self.pkg_lock = threading.Lock()
        self.scan_raters(strict=True)
        if not self.raters:
            sys.exit("--pkg-root 에 평가자 묶음(manifest.json)이 없다")
        self.tokens_path = self.data / "tokens.json"
        self._tok_mtime = None
        self._tokens = {}
        self._admins = set()
        self._kinds = {}
        self.admin_lock = threading.Lock()
        self.load_tokens()

    # ---------- 평가자 묶음 — 떠 있는 동안 새 기호 폴더가 생기면 다시 띄우지 않고 읽는다(추가 요구 15 U-2)
    def _load_one(self, d):
        m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        vids = {}
        for vid, meta in m["videos"].items():
            p = (d / meta["file"]).resolve()
            if d.resolve() not in p.parents or not p.is_file():   # 경로 조작 막기 — 그 평가자 폴더 안 파일만
                raise ValueError(f"{m['rater']}: 영상 경로가 폴더 밖이거나 없다")
            vids[vid] = p
        # 약정서 · 판정 기준 글(11-15) — 정해진 이름 · 폴더 안 · 지문이 manifest 와 같을 때만(아니면 이 묶음을 열지 않는다 · 실패하면 닫음)
        texts = {}
        for key, fname in TEXT_FILES.items():
            meta = m.get(key)
            if meta is None:
                continue
            p = (d / fname).resolve()
            if not isinstance(meta, dict) or meta.get("file") != fname or d.resolve() not in p.parents or not p.is_file():
                raise ValueError(f"{m['rater']}: {fname} 칸 · 파일이 올바르지 않다")
            b = p.read_bytes()
            if hashlib.sha256(b).hexdigest() != meta.get("sha256"):
                raise ValueError(f"{m['rater']}: {fname} 지문이 manifest 와 다르다")
            texts[key] = b.decode("utf-8")
        page = None
        if "agreement" in texts:
            opt = m["agreement"].get("optional")
            if not (isinstance(opt, list) and [o.get("key") for o in opt if isinstance(o, dict)] == list(OPTIONAL_KEYS)
                    and all(isinstance(o.get("text"), str) and o["text"] and ("- " + o["text"]) in texts["agreement"] for o in opt)):
                raise ValueError(f"{m['rater']}: 약정서 고르는 동의 두 줄이 약정서 글과 맞지 않다")
            page = consent_page_html(texts["agreement"], m["agreement"]["sha256"], [(o["key"], o["text"]) for o in opt])
        served = dict(m)
        for key in TEXT_FILES:                     # 평가자 화면에는 지문만(원본 파일 이름 · 고르는 동의 글은 동의 화면이 쓴다)
            if key in served:
                served[key] = {"sha256": m[key]["sha256"]}
        served["tool_file"] = None                 # 서버 판은 파일이 아니다 — 지문은 / 의 바이트로 잰다
        served["tool_version"] = self.build.get("tool_version")
        served["tool_sha256"] = self.tool_sha
        served["delivery"] = "server"
        guide = {}
        gd = d / "안내"
        for sub, exts in (("", (".mp4", ".vtt")), ("voice/", (".mp3",))):
            dd = gd / sub if sub else gd
            if dd.is_dir():
                for f in dd.iterdir():
                    if f.is_file() and f.suffix.lower() in exts:
                        guide[sub + f.name] = f.resolve()
        bundle_of = {vid: b["id"] for b in m["bundles"] for vid in b["videos"]}
        return {"manifest": m, "served": served, "videos": vids, "guide": guide, "bundle_of": bundle_of, "consent_page": page,
                "criteria_page": criteria_page_html(texts["criteria"]) if "criteria" in texts else None}

    def _pkg_signature(self):
        sig = []
        for d in sorted(self.pkg_root.iterdir()):
            if d.is_dir():
                try:
                    st = (d / "manifest.json").stat()
                    sig.append((d.name, st.st_mtime_ns, st.st_size))
                except FileNotFoundError:
                    sig.append((d.name, None, None))
        return tuple(sig)

    def scan_raters(self, strict=False):
        """묶음 폴더를 읽는다. 처음(strict)은 잘못된 묶음이면 멈추고, 떠 있는 동안은 그 기호만 건너뛰고(다음 요청 때 다시 본다) 나머지는 그대로 둔다.
        이미 읽은 평가자의 manifest 가 바뀌지 않았으면 그대로 둔다(잠금 · 진행 그대로) — --force 로 다시 만든 기호만 새로 읽는다."""
        with self.pkg_lock:
            sig = self._pkg_signature()
            if sig == self._pkg_sig:
                return False
            new, pending = dict(self.raters), False
            seen = set()
            for name, mt, size in sig:
                d = self.pkg_root / name
                if mt is None:
                    continue
                old = next((k for k, v in self.raters.items() if v.get("_dir") == name), None)
                if old and self.raters[old].get("_mt") == (mt, size):
                    seen.add(old)
                    continue
                try:
                    one = self._load_one(d)
                except (ValueError, json.JSONDecodeError, KeyError, OSError) as e:
                    if strict:
                        sys.exit(str(e) if isinstance(e, ValueError) else f"{name}: manifest.json 을 읽지 못했다")
                    pending = True            # 쓰는 중인 묶음 — 다음 요청 때 다시 본다
                    if old:
                        seen.add(old)
                    continue
                rater = one["manifest"]["rater"]
                one["_dir"], one["_mt"] = name, (mt, size)
                one["lock"] = self.raters[rater]["lock"] if rater in self.raters else threading.Lock()
                new[rater] = one
                seen.add(rater)
                if not strict:
                    print(f"[묶음] 평가자 {rater} 묶음을 {'다시 ' if rater in self.raters else '새로 '}읽음(다시 띄우지 않음)", file=sys.stderr)
                    print(calib_roles_line(rater, one["manifest"]["bundles"]), file=sys.stderr)
            for k in list(new):
                if k not in seen:             # 폴더가 사라진 기호 — 링크도 함께 끊긴다
                    new.pop(k)
            guide = {}
            for r in new.values():
                for n, p in r["guide"].items():
                    if n in guide and hashlib.sha256(guide[n].read_bytes()).digest() != hashlib.sha256(p.read_bytes()).digest():
                        if strict:
                            sys.exit(f"안내 파일 {n} 이 평가자마다 다르다")
                        continue              # 새 묶음의 안내가 다르면 앞 것을 그대로 쓴다(평가자마다 같은 안내)
                    guide.setdefault(n, p)
            self.raters, self.guide = new, guide
            self._pkg_sig = None if pending else sig
            self._tok_mtime = None            # 토큰 표는 «묶음에 있는 기호»만 받으므로 다시 거른다
            return True

    def refresh_raters(self):
        now = time.monotonic()
        if now - self._pkg_checked < 0.5:     # 요청마다 폴더를 훑지 않는다(0.5초에 한 번)
            return
        self._pkg_checked = now
        try:
            self.scan_raters()
        except OSError:
            pass                              # 묶음 폴더를 잠깐 못 읽어도 떠 있는 평가자는 그대로

    # ---------- 토큰 — 서버는 sha256 만 갖는다 · 파일이 바뀌면 다시 읽는다(링크 끊기 = 그 줄 지우기)
    def load_tokens(self):
        self.refresh_raters()
        try:
            mt = self.tokens_path.stat().st_mtime_ns
        except FileNotFoundError:
            self._tokens = {}
            return
        if mt != self._tok_mtime:
            d = json.loads(self.tokens_path.read_text(encoding="utf-8"))
            toks, kinds = {}, {}
            for k, v in d.get("tokens", {}).items():
                v = v if isinstance(v, dict) else {"rater": v, "kind": "real"}
                if v.get("rater") in self.raters:
                    toks[k] = v["rater"]
                    kinds[v["rater"]] = "test" if v.get("kind") == "test" else kinds.get(v["rater"], "real")
            self._tokens, self._kinds = toks, kinds
            self._admins = set(d.get("admin", []))
            self._tok_mtime = mt

    def kind(self, rater):
        self.load_tokens()
        return self._kinds.get(rater, "real")

    def rater_for(self, token):
        if not token or not TOKEN_RE.match(token):
            return None
        self.load_tokens()
        h = hashlib.sha256(token.encode()).hexdigest()
        for k, v in self._tokens.items():
            if hmac.compare_digest(k, h):
                return v
        return None

    def is_admin(self, token):
        if not token or not TOKEN_RE.match(token):
            return False
        self.load_tokens()
        h = hashlib.sha256(token.encode()).hexdigest()
        return any(hmac.compare_digest(k, h) for k in self._admins)

    def allow_restart(self, rater):
        return self.kind(rater) == "test" or bool(self.config.get("allow_rater_restart", False))

    # ---------- 상태
    def state_path(self, rater):
        return self.data / "state" / f"{rater}.json"

    def round_path(self, rater, bid, n):
        return self.data / "rounds" / rater / bid / f"a{n}.json"

    def load_state(self, rater):
        p = self.state_path(rater)
        if p.exists():
            st = json.loads(p.read_text(encoding="utf-8"))
        else:
            st = {"schema": "rater-server-state/0.2", "rater": rater, "clients": {}, "progress": None, "applied": 0}
        st.setdefault("attempts", {})
        return st

    def write_state(self, rater, st):
        atomic_write(self.state_path(rater), json.dumps(st, ensure_ascii=False, indent=1).encode("utf-8"))

    def attempt_of(self, st, bid):
        return int(st["attempts"].get(bid, 1))

    def load_round(self, rater, bid, n):
        p = self.round_path(rater, bid, n)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    # ---------- 약정서 동의(11-15) — 동의 기록이 없는 링크에는 도구 · 묶음 자료 · 영상 · 판정 기준 글을 내주지 않는다. GUARD:consent
    def consent_path(self, rater, sha):
        return self.data / "consent" / rater / f"{sha[:16]}.json"

    def consent_of(self, rater):
        """지금 묶음의 약정서 글에 대한 동의 기록 — 없거나 꼴이 틀리면 None. 약정서가 없는 묶음은 늘 None(동의 없이 여는 길 없음)"""
        meta = ((self.raters.get(rater) or {}).get("manifest") or {}).get("agreement")
        if not meta:
            return None
        try:
            rec = json.loads(self.consent_path(rater, meta["sha256"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not (isinstance(rec, dict) and rec.get("schema") == CONSENT_SCHEMA and rec.get("rater") == rater and rec.get("agreement_sha256") == meta["sha256"]
                and rec.get("required") is True and rec.get("publish_record") in CONSENT_CHOICES and rec.get("acknowledge_name") in CONSENT_CHOICES):
            return None
        return rec

    def consented(self, rater):
        return self.consent_of(rater) is not None

    def save_consent(self, rater, body):
        """동의 한 번 — (응답 번호, 몸). 꼴이 하나라도 틀리면 받지 않고, 이미 있으면 덮어쓰지 않는다(거두기는 메일 · 약정서 7절)"""
        r = self.raters[rater]
        meta = r["manifest"].get("agreement")
        if not meta:
            return 409, {"ok": False, "why": "약정서 없음"}
        if not isinstance(body, dict) or set(body) != {"required", "agreement_sha256", *OPTIONAL_KEYS}:
            return 422, {"ok": False, "why": "꼴"}
        if body["required"] is not True:                                    # 글자 "true" · 1 도 받지 않는다
            return 422, {"ok": False, "why": "필수 동의"}
        if any(body[k] not in CONSENT_CHOICES for k in OPTIONAL_KEYS):      # 고르는 동의 빈칸 · 다른 값 GUARD:consent-optional
            return 422, {"ok": False, "why": "고르는 동의"}
        if body["agreement_sha256"] != meta["sha256"]:
            return 409, {"ok": False, "why": "약정서 글이 바뀜"}
        with r["lock"]:
            p = self.consent_path(rater, meta["sha256"])
            if p.exists():                                                   # GUARD:consent-once
                return 409, {"ok": False, "why": "이미 동의함"}
            t_now = iso()
            rec = {"schema": CONSENT_SCHEMA, "rater": rater, "kind": self.kind(rater), "t_server": t_now,
                   "agreement_sha256": meta["sha256"], "agreement_made_from": meta.get("made_from"), "agreement_made_from_sha256": meta.get("made_from_sha256"),
                   "required": True, "required_text": REQUIRED_TEXT, **{k: body[k] for k in OPTIONAL_KEYS}}
            self.append_log(rater, {"t_server": t_now, "rater": rater, "kind": rec["kind"],
                                    "events": [{"event": "consent", "agreement_sha256": meta["sha256"], **{k: body[k] for k in OPTIONAL_KEYS}}]})
            write_once(p, (json.dumps(rec, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
            return 200, {"ok": True, "t_server": t_now}

    def consent_records(self):
        """동의 기록 전부(내보내기용 · 평가자 · 약정서 판마다 한 줄) — 지금 묶음의 약정서와 맞는지(current)를 함께"""
        out = []
        base = self.data / "consent"
        if not base.is_dir():
            return out
        for rd in sorted(x for x in base.iterdir() if x.is_dir()):
            for f in sorted(rd.glob("*.json")):
                if f.name.startswith("."):
                    continue
                try:
                    rec = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    rec = {"rater": rd.name, "bad_file": f.name}
                meta = ((self.raters.get(rec.get("rater")) or {}).get("manifest") or {}).get("agreement") or {}
                rec["current"] = bool(meta) and rec.get("agreement_sha256") == meta.get("sha256")
                out.append(rec)
        return out

    def touch_seen(self, rater):
        """마지막 접속 «날짜»만 남긴다(시각 · IP 없음)"""
        r = self.raters[rater]
        today = dt.datetime.fromtimestamp(now_ms() / 1000).strftime("%Y-%m-%d")
        with r["lock"]:
            st = self.load_state(rater)
            if st.get("last_seen_date") != today:
                st["last_seen_date"] = today
                self.write_state(rater, st)

    # ---------- 보정 관문(11-15 검수 H3) — 운영자 파일 <--data>/calib_gate.json 을 요청마다 다시 본다(mtime · ctime · 크기 · inode 캐시). GUARD:calib
    def _calib_last_logged(self):
        """마지막 기록 줄의 (내용 표, 서버 시각) — 다시 띄워도 같은 내용을 또 적지 않는다"""
        try:
            with open(self.data / "log" / CALIB_LOG, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 16384))
                tail = f.read()
            d = json.loads(tail.rstrip(b"\n").rsplit(b"\n", 1)[-1].decode("utf-8"))
            return (d.get("file_sha16") or ("unreadable" if d.get("file") == "bad" else "missing")), d.get("t_server")
        except (OSError, ValueError, AttributeError):
            return None, None

    def calib_file(self):
        """운영자 파일 → {"file": ok|missing|bad, "round1", "main_open": [기호 …], "sha16", "warnings", "changed_at"}.
        없으면 pending · [](닫힘이 기본) · 깨진 JSON · 객체 아님 · 다른 schema · 모르는 round1 · main_open 꼴 틀림 = pending · [](닫힘) + 경고.
        읽지 못함(권한 등) = bad · 닫힘 + «파일을 읽지 못함» · 지문 없음 — 권한을 고치면(ctime) 다시 읽는다.
        main_open 칸이 없으면 [] · 다른 칸이 더 있어도 받는다(시험 고정물의 fixture 표시). changed_at = 서버가 이 내용을 처음 본 때."""
        p = self.data / CALIB_FILE
        try:
            s_ = p.stat()
            key = (s_.st_mtime_ns, s_.st_ctime_ns, s_.st_size, s_.st_ino)   # ctime — 권한만 고쳐도(chmod · chown) 다시 읽는다(읽지 못한 «닫힘»이 남지 않게)
        except FileNotFoundError:
            key = "missing"
        except OSError:
            key = None                                   # 읽지 못함 — 캐시를 쓰지 않고 아래에서 닫힘으로
        with self.calib_lock:
            if key is not None and key == self._calib_key and self._calib is not None:
                return self._calib
            raw, warn, unreadable = None, [], False
            if key != "missing":
                try:
                    raw = p.read_bytes()
                except FileNotFoundError:
                    key = "missing"
                except OSError:
                    raw, unreadable = b"", True
                    warn.append("파일을 읽지 못함")
            state, r1, mo, sha16 = "missing", "pending", [], None
            if raw is not None:
                sha16 = None if unreadable else hashlib.sha256(raw).hexdigest()[:16]   # 읽지 못한 파일은 지문이 없다(빈 글의 지문을 적지 않는다)
                state = "bad"
                d = None
                if not warn:
                    try:
                        d = json.loads(raw.decode("utf-8-sig"))
                    except ValueError:
                        warn.append("JSON 을 읽지 못함")
                mo_raw = d.get("main_open", []) if isinstance(d, dict) else None
                if warn:
                    pass
                elif not isinstance(d, dict):
                    warn.append("꼴이 객체가 아님")
                elif d.get("schema") != CALIB_SCHEMA:
                    warn.append(f"schema 가 {CALIB_SCHEMA} 가 아님")
                elif d.get("round1") not in CALIB_ROUND1:
                    warn.append("round1 이 pending · pass · fail 가운데 하나가 아님")
                elif not (isinstance(mo_raw, list) and all(isinstance(x, str) for x in mo_raw)):
                    warn.append("main_open 이 기호 목록이 아님")
                else:
                    state, r1, mo = "ok", d["round1"], sorted(set(mo_raw))
            mark = sha16 or ("unreadable" if unreadable else "missing")
            if self._calib_logged is None:
                self._calib_logged, self._calib_seen_at = self._calib_last_logged()
            if mark != self._calib_logged or not self._calib_seen_at:
                t_now = iso()
                self._calib_seen_at = t_now
                if self.serve:
                    line = {"t_server": t_now, "file": state, "file_sha16": sha16, "round1": r1, "main_open": mo, "warnings": warn}
                    logp = self.data / "log" / CALIB_LOG
                    logp.parent.mkdir(parents=True, exist_ok=True)
                    with open(logp, "ab") as f:
                        f.write((json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
                        f.flush()
                        os.fsync(f.fileno())
                    print(f"[보정] 운영자 파일 {state} · round1 {r1} · 본 판정 연 기호 {len(mo)}명({', '.join(mo) or '없음'}) · 지문 {sha16 or '—'}"
                          + (" · 경고: " + " · ".join(warn) if warn else ""), file=sys.stderr, flush=True)
                self._calib_logged = mark
            self._calib = {"file": state, "round1": r1, "main_open": mo, "sha16": sha16, "warnings": warn, "changed_at": self._calib_seen_at}
            self._calib_key = key
            return self._calib

    def calib_for(self, rater):
        """그 평가자에게 거는 보정 관문 — 연습용(test) 링크는 None(관문 없음 · 차례만) · 실제 링크는 {"round1", "main_open": 이 기호를 열었나}(다른 기호는 넣지 않는다)"""
        if self.kind(rater) == "test":
            return None
        c = self.calib_file()
        return {"round1": c["round1"], "main_open": rater in c["main_open"]}

    def all_exported(self, rater, pb):
        """모든 묶음을 서버가 받았나 — 쓰지 않는 묶음(skipped · 1바퀴 통과로 건너뛴 2바퀴)은 막지 않는다(조정 묶음 문 · GUARD:calib)"""
        bs = self.raters[rater]["manifest"]["bundles"]
        now = now_ms()
        return all((pb.get(b["id"]) or {}).get("server_exported_at") or self.gate(rater, i, pb, now) == "skipped" for i, b in enumerate(bs))

    def calib_admin(self):
        """관리 화면 — 보정 관문 한 줄(읽기 전용) + 평가자마다 1바퀴 · 2바퀴 · 본 판정 첫 묶음 상태(묶음 · 상태 이름만 · 판정 값 없음 · GUARD:admin)"""
        c = self.calib_file()
        warn = list(c["warnings"])
        unknown = [x for x in c["main_open"] if x not in self.raters]
        if unknown:
            warn.append("묶음에 없는 기호(무시): " + ", ".join(unknown))
        rows = []
        now = now_ms()
        for rater in sorted(self.raters):
            m = self.raters[rater]["manifest"]
            ro = calib_roles(m["bundles"])
            row = {"rater": rater, "kind": self.kind(rater), "main_open": rater in c["main_open"], "roles": None}
            if ro is not None:
                pb = (self.load_state(rater).get("progress") or {}).get("bundles")
                row["roles"] = {k: (None if ro[k] is None else {"bundle": m["bundles"][ro[k]]["id"], "title": m["bundles"][ro[k]]["title"],
                                                             "state": self.gate(rater, ro[k], pb, now)}) for k in ("r1", "r2", "main")}
            rows.append(row)
        return {"file": c["file"], "round1": c["round1"], "main_open": c["main_open"], "sha16": c["sha16"], "changed_at": c["changed_at"], "warnings": warn, "raters": rows}

    def gate(self, rater, idx, prog_bundles, now):
        return bundle_gate(self.raters[rater]["manifest"]["bundles"], idx, prog_bundles, now, self.config.get("sequential_bundles", True),
                           self.config.get("closed_bundle_locked", True), ignore_dates=self.kind(rater) == "test", calib=self.calib_for(rater))

    def gate_of_video(self, rater, vid):
        r = self.raters[rater]
        m = r["manifest"]
        st = self.load_state(rater)
        prog = st.get("progress") or {}
        now = now_ms()
        recs = prog.get("records") or {}
        for i, b in enumerate(m["bundles"]):
            if vid in b["videos"]:
                g = self.gate(rater, i, prog.get("bundles"), now)
                k = f"{vid}@v{m['videos'][vid]['copy_version']}"
                rec = recs.get(k) or {}
                status = rec.get("status")
                if status == "done":
                    # «방금 영상 고치기»(D-6) — 가장 나중에 끝낸 영상 하나만 다시 내준다
                    done = [(rr.get("finished_at") or "", kk) for kk, rr in recs.items() if rr.get("status") == "done"]
                    if done and max(done)[1] == k:
                        status = "just_done"
                return g, status
        return None, None

    def apply_save(self, rater, item, extra):
        r = self.raters[rater]
        m = r["manifest"]
        with r["lock"]:
            st = self.load_state(rater)
            cid, seq = item["cid"], item["seq"]
            last = st["clients"].get(cid, 0)
            if seq <= last:                           # 멱등 — 같은 (cid, seq) 는 두 번 받지 않는다 GUARD:dedup
                return {"ok": True, "dup": True, "t_server": iso(), "rev": st.get("applied", 0)}
            # 같은 링크를 두 창(두 기기)에서 연 경우(추가 요구 15 U-4) — 창마다 cid 가 다르다.
            # 이 창이 서버 상태를 받은 뒤(base_rev) 다른 창이 «답»을 바꾼 영상 기록은 다른 답으로 덮어쓰지 않는다(기록에만 남김) · 이 창에는 «화면을 맞춥니다»(resync).
            # 머문 시간 · 연 횟수처럼 답이 아닌 칸만 바뀐 저장은 맞서지 않는다 — 두 창이 열려만 있어도 서로 맞추기를 되풀이하지 않게(11-14 첫 시험: 71번 되풀이)
            base = item.get("base_rev")
            base = base if isinstance(base, int) and not isinstance(base, bool) else None   # 옛 판 · 시험 직접 저장은 base 없음 = 예전처럼
            rec_rev = st.setdefault("rec_rev", {})          # 기록마다 [답을 마지막으로 바꾼 rev, 그 창 cid]
            client_rev = st.setdefault("client_rev", {})    # 창마다 답(· 묶음 값)을 마지막으로 바꾼 rev
            others_after = base is not None and any(v > base for c, v in client_rev.items() if c != cid)   # GUARD:twowin
            changed = False
            prog = st.get("progress")
            if not prog:
                prog = {"schema": "rater-progress/0.1", "package_id": m["package_id"], "rater": rater, "tool_version": self.build.get("tool_version"),
                        "rubric_sha256": self.build.get("rubric_sha256"), "created_at": iso(), "saved_at": None, "save_seq": 0,
                        "bundles": {}, "records": {}, "break_ms_total": 0}
            now = now_ms()
            t_now = iso(now)
            events, stale, touched, conflict = [], [], set(), []
            new_rev = st.get("applied", 0) + 1
            for k, rec in item["records"].items():
                vid = RECKEY_RE.match(k).group(1)
                bid = r["bundle_of"][vid]
                n = self.attempt_of(st, bid)
                if int(rec.get("attempt") or 1) != n:     # 앞 회차의 답이 늦게 왔다 — 기록에만 남기고 지금 회차에 넣지 않는다
                    stale.append(k)
                    continue
                prev = prog["records"].get(k) or {}
                same_ans = answer_sig(rec) == answer_sig(prev)
                w = rec_rev.get(k)
                if base is not None and not same_ans and w and w[0] > base and w[1] != cid:   # 다른 창이 그 뒤에 답을 바꾼 기록 — 뒤처진 창의 답으로 덮지 않는다
                    conflict.append(k)
                    continue
                if not same_ans:
                    rec_rev[k] = [new_rev, cid]
                    changed = True
                for f in ("t_server_first_saved", "t_server_finished"):
                    if prev.get(f) and not rec.get(f):
                        rec[f] = prev[f]
                rec.setdefault("t_server_first_saved", t_now)
                rec["t_server_saved"] = t_now
                if rec.get("status") in ("done", "flagged") and prev.get("status") != rec.get("status"):
                    rec["t_server_finished"] = t_now
                    events.append({"event": "video_end", "video_id": vid, "bundle": bid, "attempt": n, "status": rec["status"]})
                prog["records"][k] = rec
                touched.add(bid)
                if rec.get("face_flag") and rec.get("flag_file"):
                    fl = self.data / "flags" / rater / f"{vid}_v{rec.get('copy_version')}.flag"
                    if not fl.exists():
                        fl.parent.mkdir(parents=True, exist_ok=True)
                        fl.write_bytes(b"")
            for bid, v in item["bundles"].items():
                cur = prog["bundles"].get(bid, {})
                before = json.dumps(cur, sort_keys=True)
                # 뒤처진 창은 다른 창이 이미 채운 값(내보낸 시각 · AI 확인 등)을 지우거나 바꾸지 못한다 — 빈 칸만 채운다
                cur.update({kk: vv for kk, vv in v.items() if not kk.endswith("_server") and not (others_after and cur.get(kk))})
                if cur.get("exported_at") and not cur.get("server_exported_at"):
                    cur["server_exported_at"] = t_now   # 날짜 문은 서버가 받은 시각으로
                if cur.get("ai_confirm") and not cur.get("ai_confirm_at_server"):
                    cur["ai_confirm_at_server"] = t_now
                prog["bundles"][bid] = cur
                touched.add(bid)
                changed = changed or json.dumps(cur, sort_keys=True) != before
            bt = item.get("break_ms_total", prog.get("break_ms_total", 0))
            prog["break_ms_total"] = max(bt or 0, prog.get("break_ms_total") or 0) if others_after else bt
            if item.get("tutorial_done_at") and not prog.get("tutorial_done_at"):
                prog["tutorial_done_at"] = item["tutorial_done_at"]
            if isinstance(item.get("tutorial_log"), list) and len(item["tutorial_log"]) >= len(prog.get("tutorial_log") or []):
                prog["tutorial_log"] = item["tutorial_log"][-50:]
            prog["save_seq"] = max(prog.get("save_seq") or 0, item.get("save_seq") or 0)
            prog["saved_at"] = t_now
            if item.get("tool_check") is not None:
                st["tool_check"] = item["tool_check"]
            # 회차 한 벌씩 다시 쓴다 — «묶음 끝»은 그 묶음의 마지막 편이 끝난 순간 서버가 적는다(평가자가 누를 것 없음 · G-1)
            rounds = {}
            for bid in sorted(touched):
                n = self.attempt_of(st, bid)
                b = next(x for x in m["bundles"] if x["id"] == bid)
                rd = self.load_round(rater, bid, n) or {"schema": "rater-round/0.1", "rater": rater, "kind": self.kind(rater), "bundle": bid, "title": b["title"],
                                                         "attempt": n, "started_at_server": t_now, "ended": False, "ended_at_server": None}
                recs = {k: v for k, v in prog["records"].items() if r["bundle_of"][RECKEY_RE.match(k).group(1)] == bid}
                fin = sum(1 for v in recs.values() if v.get("status") in ("done", "flagged"))
                rd.update({"last_saved_at_server": t_now, "n_total": len(b["videos"]), "n_finished": fin,
                           "dwell_ms": sum(int(v.get("dwell_ms") or 0) for v in recs.values()), "break_ms": sum(int(v.get("break_ms") or 0) for v in recs.values()),
                           "bundle_meta": prog["bundles"].get(bid, {}), "records": recs})
                pbm = prog["bundles"].setdefault(bid, {})
                if fin == len(b["videos"]) and not rd["ended"]:
                    rd["ended"], rd["ended_at_server"] = True, t_now
                    pbm["completed_at_server"] = t_now
                    events.append({"event": "bundle_end", "bundle": bid, "attempt": n, "n": fin})
                rd["ai_confirm"] = bool(pbm.get("ai_confirm"))
                rd["bundle_meta"] = pbm
                rounds[(bid, n)] = rd
            st["progress"] = prog
            st["last_seen_date"] = dt.datetime.fromtimestamp(now / 1000).strftime("%Y-%m-%d")
            st["clients"][cid] = seq
            st["applied"] = new_rev
            if changed:
                client_rev[cid] = new_rev
            line = {"t_server": t_now, "t_client": item.get("client_at"), "rater": rater, "kind": self.kind(rater), "cid": cid, "seq": seq,
                    "save_seq": item.get("save_seq"), "attempts": {b: self.attempt_of(st, b) for b in sorted(touched)},
                    "records": {k: v for k, v in item["records"].items() if k not in stale and k not in conflict}, "bundles": item["bundles"], "break_ms_total": item.get("break_ms_total")}
            if events:
                line["events"] = events
            if stale:
                line["stale_attempt"] = {k: item["records"][k] for k in stale}
            if base is not None:
                line["base_rev"], line["rev"] = base, new_rev
            if conflict:
                line["other_window"] = {k: item["records"][k] for k in conflict}   # 뒤처진 창의 답 — 버리지 않고 기록에 남긴다(상태에는 넣지 않음)
            resync = bool(others_after or conflict)
            if resync:
                line["resync"] = True
            line.update(extra)
            self.append_log(rater, line)
            for (bid, n), rd in rounds.items():
                atomic_write(self.round_path(rater, bid, n), json.dumps(rd, ensure_ascii=False, indent=1).encode("utf-8"))
            self.write_state(rater, st)
            return {"ok": True, "dup": False, "t_server": t_now, "events": [e["event"] for e in events], "rev": new_rev, "resync": resync}

    def append_log(self, rater, line):
        logp = self.data / "log" / f"{rater}.jsonl"
        logp.parent.mkdir(parents=True, exist_ok=True)
        with open(logp, "ab") as f:              # 덧붙이기 기록 먼저 — 상태 · 회차 파일은 그 뒤 원자적으로
            f.write((json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())

    def current_bundle(self, rater, st):
        """«지금 열려 있는 묶음»(G-5 «새 회차 열기»의 대상) — 평가자가 지금 링크를 열면 하게 될 묶음.
        ① 지금 회차에서 시작했지만 끝내지 않은 묶음(차례상 첫 것) ② 없으면 가장 나중에 끝낸 묶음(방금 끝낸 것을 다시 하게)
        ③ 아무것도 시작하지 않았으면 차례상 첫 묶음.
        (11-14 고침: 전에는 «가장 나중에 저장한 회차»였다 — 묶음 1 의 AI 확인을 묶음 2 를 하다 말고 나중에 누르면 묶음 1 을 골랐다)"""
        m = self.raters[rater]["manifest"]
        ended = None
        for b in m["bundles"]:
            rd = self.load_round(rater, b["id"], self.attempt_of(st, b["id"]))
            if not rd:
                continue
            if not rd.get("ended"):
                return b["id"]
            if ended is None or (rd.get("ended_at_server") or "") > ended[0]:
                ended = (rd.get("ended_at_server") or "", b["id"])
        return ended[1] if ended else m["bundles"][0]["id"]

    def flags(self):
        """기호마다 얼굴 신고 — 영상 번호(무작위 번호) · 판 · 신고 시각(표식 파일을 서버가 만든 시각 · UTC)만. 판정 값 · 그림은 없다(추가 요구 6 H-3)"""
        out = {}
        for rater in sorted(self.raters):
            d = self.data / "flags" / rater
            lst = []
            if d.is_dir():
                for f in sorted(d.glob("*.flag")):
                    mm = re.fullmatch(r"(.+)_v(\d+)\.flag", f.name)
                    if mm:
                        lst.append({"video": mm.group(1), "copy_version": int(mm.group(2)), "t_server": iso(int(f.stat().st_mtime * 1000))})
            lst.sort(key=lambda x: x["t_server"])
            out[rater] = lst
        return out

    def targets(self):
        """기호마다 «새 회차 열기»가 다시 열 묶음 — 관리 화면 확인 창에 묶음 이름을 보인다(판정 값 없음)"""
        out = {}
        for rater in sorted(self.raters):
            bid = self.current_bundle(rater, self.load_state(rater))
            b = next(x for x in self.raters[rater]["manifest"]["bundles"] if x["id"] == bid)
            out[rater] = {"bundle": bid, "title": b["title"]}
        return out

    def new_attempt(self, rater, bids=None, who="admin"):
        """새 회차 — 그 묶음을 처음부터 다시 하게 한다. 앞 회차 파일 · 기록은 그대로 둔다(덧붙이기만 · G-3)"""
        r = self.raters[rater]
        with r["lock"]:
            st = self.load_state(rater)
            if bids is None:
                bids = [self.current_bundle(rater, st)]
            prog = st.get("progress") or {"records": {}, "bundles": {}}
            t_now = iso()
            done = []
            for bid in bids:
                n = self.attempt_of(st, bid)
                has = self.round_path(rater, bid, n).exists()
                if not has and who == "rater":
                    continue                       # 손대지 않은 묶음은 회차를 올리지 않는다
                st["attempts"][bid] = n + 1
                for k in [k for k in prog.get("records", {}) if r["bundle_of"][RECKEY_RE.match(k).group(1)] == bid]:
                    del prog["records"][k]
                prog.get("bundles", {}).pop(bid, None)
                done.append({"bundle": bid, "from": n, "to": n + 1})
            st["progress"] = prog if st.get("progress") else st.get("progress")
            self.append_log(rater, {"t_server": t_now, "rater": rater, "kind": self.kind(rater), "events": [{"event": "new_attempt", "by": who, **d} for d in done]})
            self.write_state(rater, st)
            return done

    # ---------- 관리(교수님 진행 화면) — 회차 대장 · 채택. 판정 값은 꺼내지 않는다(봉인). GUARD:admin
    def adoption(self):
        p = self.data / "adoption.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def ledger(self):
        rows = []
        adopt = self.adoption()
        now = now_ms()
        for rater in sorted(self.raters):
            m = self.raters[rater]["manifest"]
            st = self.load_state(rater)
            kind = self.kind(rater)
            pbs = (st.get("progress") or {}).get("bundles")
            for bi, b in enumerate(m["bundles"]):
                cur = self.attempt_of(st, b["id"])
                g = self.gate(rater, bi, pbs, now)     # 지금 회차 행의 묶음 문(보정 관문 포함 · 관리 화면 «상태» · 대장 CSV gate 칸 · GUARD:calib)
                for n in range(1, cur + 1):
                    rd = self.load_round(rater, b["id"], n)
                    if not rd and n < cur:
                        continue
                    key = f"{rater}|{b['id']}|{n}"
                    a = adopt.get(key) or {}
                    rows.append({
                        "row": key, "rater": rater, "kind": kind, "bundle": b["id"], "title": b["title"], "attempt": n, "current": n == cur,
                        "started_at_server": rd and rd.get("started_at_server"), "last_saved_at_server": rd and rd.get("last_saved_at_server"),
                        "n_finished": (rd or {}).get("n_finished", 0), "n_total": len(b["videos"]), "ended": bool(rd and rd.get("ended")),
                        "ended_at_server": rd and rd.get("ended_at_server"), "dwell_ms": (rd or {}).get("dwell_ms", 0),
                        "ai_confirm": bool(rd and rd.get("ai_confirm")),
                        "status": "practice_link" if kind == "test" else a.get("status", "undecided"), "reason": a.get("reason"),
                        "gate": g if n == cur else None,
                    })
            last = st.get("last_seen_date")
            for row in rows:
                if row["rater"] == rater:
                    row["last_seen_date"] = last
        # 추천 = real 링크에서 그 묶음을 끝까지 한 첫 회차
        firsts = {}
        for row in rows:
            if row["kind"] == "real" and row["ended"]:
                k = (row["rater"], row["bundle"])
                if k not in firsts or row["attempt"] < firsts[k]:
                    firsts[k] = row["attempt"]
        for row in rows:
            row["recommended"] = firsts.get((row["rater"], row["bundle"])) == row["attempt"] and row["kind"] == "real"
        return rows

    def windows(self):
        """평가자마다 날짜 문이 있는 묶음(재판정 묶음) — 열리는 때 · 닫히는 때 · 지금 상태 · 끝낸 수 / 전체. 판정 값은 없다(추가 요구 18 Z-4)"""
        out = []
        now = now_ms()
        for rater in sorted(self.raters):
            m = self.raters[rater]["manifest"]
            st = self.load_state(rater)
            prog = st.get("progress") or {}
            for i, b in enumerate(m["bundles"]):
                if not (b.get("open_rule") or b.get("opens_on") or b.get("closes_on")):
                    continue
                opens, closes = bundle_window(m["bundles"], i, prog.get("bundles"), self.calib_for(rater))
                recs = prog.get("records") or {}
                fin = sum(1 for v in b["videos"] if (recs.get(f"{v}@v{m['videos'][v]['copy_version']}") or {}).get("status") in ("done", "flagged"))
                out.append({"rater": rater, "kind": self.kind(rater), "bundle": b["id"], "title": b["title"],
                            "opens": iso(opens) if opens is not None else None, "closes": iso(closes) if closes is not None else None,
                            "state": self.gate(rater, i, prog.get("bundles"), now), "n_finished": fin, "n_total": len(b["videos"]),
                            "rule": b.get("open_rule"), "opens_on": b.get("opens_on"), "closes_on": b.get("closes_on")})   # 묶음을 만들 때 넘긴 값(메인 요구 2)
        return out

    def set_adoption(self, key, status, reason, by="admin"):
        mm = ROW_RE.match(str(key))
        if not mm or status not in ADOPT_STATUS or (reason is not None and reason not in ADOPT_REASONS):
            return "꼴"
        rater, bid, n = mm.group(1), mm.group(2), int(mm.group(3))
        if rater not in self.raters or self.kind(rater) == "test":
            return "연습용 링크는 채택하지 않는다"
        if not self.round_path(rater, bid, n).exists():
            return "없는 회차"
        with self.admin_lock:
            ad = self.adoption()
            before = ad.get(key)
            ad[key] = {"status": status, "reason": reason, "t_server": iso()}
            line = {"t_server": ad[key]["t_server"], "row": key, "from": (before or {}).get("status", "undecided"), "to": status, "reason": reason, "by": by}
            with open(self.data / "adoption_log.jsonl", "ab") as f:
                f.write((json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8"))
                f.flush()
                os.fsync(f.fileno())
            atomic_write(self.data / "adoption.json", json.dumps(ad, ensure_ascii=False, indent=1).encode("utf-8"))
        return None

    def validate_item(self, rater, item):
        m = self.raters[rater]["manifest"]
        if not isinstance(item, dict):
            return "꼴"
        if not CID_RE.match(str(item.get("cid", ""))):
            return "cid"
        if not isinstance(item.get("seq"), int) or item["seq"] < 1:
            return "seq"
        recs = item.get("records")
        if not isinstance(recs, dict) or not isinstance(item.get("bundles"), dict):
            return "꼴"
        for k, rec in recs.items():
            mm = RECKEY_RE.match(k)
            if not mm or mm.group(1) not in m["videos"] or int(mm.group(2)) != m["videos"][mm.group(1)]["copy_version"]:
                return "남의 영상"              # 그 평가자 묶음에 없는 영상 번호 — 받지 않는다
            if not isinstance(rec, dict) or rec.get("video_id") != mm.group(1):
                return "기록"
            if rec.get("bundle") != self.raters[rater]["bundle_of"][mm.group(1)]:
                return "묶음"
            if rec.get("attempt") is not None and (not isinstance(rec["attempt"], int) or rec["attempt"] < 1):
                return "회차"
        ids = {b["id"] for b in m["bundles"]}
        if any(b not in ids for b in item["bundles"]):
            return "묶음"
        return None

    # ---------- 조정 묶음(11-15 · 재설계서 4-9) — 목록 파일이 있고 그 평가자가 마지막 묶음까지 낸 뒤에만 연다. GUARD:adj-gate
    def adj_spec(self, item_id, exercise):
        """조정 물음 하나 — (화면 종류 main · band · overall, 보기 code 차례). 기준표에 없거나 그 운동의 문항이 아니면 None(G-J · 카메라는 받지 않는다)"""
        ov = self.rubric.get("overall") or {}
        if item_id == ov.get("id"):
            return "overall", [o["code"] for o in ov.get("options") or []]
        for it in self.rubric.get("items") or []:
            if it.get("id") == item_id and it.get("exercise") == exercise and it.get("screen") in ("main", "band"):
                return it["screen"], [o["code"] for o in (it.get("options") or (self.rubric.get("scale") or {}).get("levels") or [])]
        return None

    def adj_list(self, rater):
        """서버용 조정 목록 — 없으면 None · 꼴이 틀리면 {"bad": 까닭} · 맞으면 {sha256, close_at, close_ms, videos}.
        답 수는 어디에도 찍지 않는다(까닭 글은 칸 이름 · 차례 번호만). 파일이 바뀌면(mtime · 크기) 다시 읽는다"""
        p = self.adj_dir / f"{rater}.json"
        try:
            fs = p.stat()
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError:
            return {"bad": "읽기"}
        key = (fs.st_mtime_ns, fs.st_size, id((self.raters.get(rater) or {}).get("manifest")))
        hit = self._adj_cache.get(rater)
        if hit and hit[0] == key:
            return hit[1]
        try:
            raw = p.read_bytes()
            got = self._adj_parse(rater, json.loads(raw.decode("utf-8")))
            if "bad" not in got:
                got["sha256"] = hashlib.sha256(raw).hexdigest()
        except (OSError, ValueError):
            got = {"bad": "JSON"}
        self._adj_cache[rater] = (key, got)
        return got

    def _adj_parse(self, rater, d):
        m = (self.raters.get(rater) or {}).get("manifest") or {}
        if not isinstance(d, dict) or d.get("schema") != ADJ_SCHEMA or d.get("rater") != rater:
            return {"bad": "머리(schema · rater)"}
        close_ms = None
        if d.get("close_at") is not None:
            close_ms = parse_tz_iso(d["close_at"])
            if close_ms is None:
                return {"bad": "close_at(시간대가 붙은 ISO 시각)"}
        vids = d.get("videos")
        if not isinstance(vids, list) or not 1 <= len(vids) <= ADJ_MAX_VIDEOS:
            return {"bad": f"videos 편수(1~{ADJ_MAX_VIDEOS})"}
        # 날짜 문이 있는 묶음(재판정)의 번호는 받지 않는다 — 조정은 본 판정에서 본 그 번호로 묻는다
        dated = {v for b in m.get("bundles") or [] if b.get("open_rule") or b.get("opens_on") or b.get("closes_on") for v in b["videos"]}
        seen, out = set(), []
        for n, v in enumerate(vids, 1):
            if not isinstance(v, dict) or set(v) != {"video", "copy_version", "items"}:
                return {"bad": f"{n}번째 영상 칸"}
            vid, ver = v["video"], v["copy_version"]
            meta = (m.get("videos") or {}).get(vid) if isinstance(vid, str) else None
            if (not meta or vid in dated or vid in seen or not isinstance(ver, int) or isinstance(ver, bool) or ver != meta.get("copy_version")):
                return {"bad": f"{n}번째 영상(번호 · 판)"}
            seen.add(vid)
            if not isinstance(v["items"], list) or not v["items"]:
                return {"bad": f"{n}번째 영상 물음"}
            got, items = set(), []
            for x in v["items"]:
                if not isinstance(x, dict) or set(x) != {"item", "votes"} or not isinstance(x["item"], str) or x["item"] in got:
                    return {"bad": f"{n}번째 영상 물음 칸"}
                spec = self.adj_spec(x["item"], meta.get("exercise"))
                if not spec:
                    return {"bad": f"{n}번째 영상 물음 id"}
                if not isinstance(x["votes"], list) or not x["votes"]:
                    return {"bad": f"{n}번째 영상 답 수"}
                codes, tot = set(), 0
                for pr in x["votes"]:
                    if not (isinstance(pr, list) and len(pr) == 2 and isinstance(pr[0], str) and pr[0] in spec[1] and pr[0] not in codes
                            and isinstance(pr[1], int) and not isinstance(pr[1], bool) and pr[1] >= 0):
                        return {"bad": f"{n}번째 영상 답 수 꼴"}
                    codes.add(pr[0])
                    tot += pr[1]
                if tot < 1:
                    return {"bad": f"{n}번째 영상 답 수 합"}
                got.add(x["item"])
                items.append({"item": x["item"], "votes": [[c_, k_] for c_, k_ in x["votes"]]})
            out.append({"video": vid, "copy_version": ver, "exercise": meta.get("exercise"), "items": items})
        return {"close_at": d.get("close_at"), "close_ms": close_ms, "videos": out}

    def adj_past_close(self, rater, lst):
        return lst.get("close_ms") is not None and now_ms() >= lst["close_ms"] and self.kind(rater) != "test"   # 연습용 링크는 마감을 무시한다(날짜 문과 같이)

    def adj_entries(self, rater, st, lst):
        """이번에 볼 조정 영상 — 목록 차례 그대로 · 본 판정에서 그 평가자가 얼굴을 신고한 영상은 뺀다(둘째 그물)"""
        recs = (st.get("progress") or {}).get("records") or {}
        return [e for e in lst["videos"] if (recs.get(f"{e['video']}@v{e['copy_version']}") or {}).get("status") != "flagged"]

    def adj_state(self, rater, st=None):
        """조정 묶음 문(서버 시계 · 서버가 받은 시각으로) — (상태, 목록).
        None 목록 파일 없음 · wait 마지막 묶음(재판정 · 없으면 본 판정 마지막 묶음)까지 서버가 받기 전 — 재판정 전에는 절대 열리지 않는다(S5)
        · bad 목록 꼴 틀림(열지 않음) · empty 볼 영상 없음 · done 조정 묶음을 냄 · closed close_at 지남 · open"""
        lst = self.adj_list(rater)
        if lst is None:
            return None, None
        st = st if st is not None else self.load_state(rater)
        pb = (st.get("progress") or {}).get("bundles") or {}
        if not self.all_exported(rater, pb):            # 쓰지 않는 2바퀴(skipped)는 막지 않는다(GUARD:calib)
            return "wait", lst
        if "bad" in lst:
            return "bad", lst
        if not self.adj_entries(rater, st, lst):
            return "empty", lst
        if ((((st.get("adj") or {}).get("progress") or {}).get("bundles") or {}).get(ADJ_BUNDLE) or {}).get("exported_at"):
            return "done", lst
        if self.adj_past_close(rater, lst):
            return "closed", lst
        return "open", lst

    def adj_session(self, rater, st):
        """평가자 화면에 보낼 조정 칸 — 목록 없음 · 열리기 전 · 볼 영상 없음은 None(칸 자체가 없다 · 목록이 있다는 것도 알리지 않는다).
        영상 번호 · 물음 id · 답 수(이름 · 기호 없이 보기마다 표 수)만 — 그 평가자의 처음 답은 넣지 않는다(4-9 «익명 표 수와 동결된 글만»)"""
        state, lst = self.adj_state(rater, st)
        if state in (None, "wait", "empty"):
            return None
        if state == "bad":
            return {"state": "bad"}
        out = {"state": state, "close_at": lst.get("close_at"), "list_sha256": lst["sha256"]}
        if state == "open":
            adj = st.get("adj") or {}
            out["videos"] = [{"video": e["video"], "copy_version": e["copy_version"], "items": [{"item": x["item"], "votes": x["votes"]} for x in e["items"]]}
                             for e in self.adj_entries(rater, st, lst)]
            out["progress"] = adj.get("progress")
            out["rev"] = adj.get("applied", 0)
        return out

    def adj_video_ok(self, rater, vid):
        """조정 묶음이 열린 동안 — 목록에 든 그 평가자 자신의 영상 가운데 끝내지 않은 것(+ 방금 끝낸 한 편 · «방금 영상 고치기»)만 내준다"""
        st = self.load_state(rater)
        state, lst = self.adj_state(rater, st)
        if state != "open":
            return False
        e = next((x for x in self.adj_entries(rater, st, lst) if x["video"] == vid), None)
        if e is None:
            return False
        recs = (((st.get("adj") or {}).get("progress") or {}).get("records")) or {}
        k = f"{vid}@v{e['copy_version']}"
        now_st = (recs.get(k) or {}).get("status")
        if now_st == "flagged":
            return False
        if now_st == "done":
            fin = sorted((rr.get("finished_at") or "", kk) for kk, rr in recs.items() if rr.get("status") == "done")
            return bool(fin) and fin[-1][1] == k
        return True

    @staticmethod
    def _adj_answer_ok(ans, key, codes, na):
        return (isinstance(ans, dict) and set(ans) <= {key, "reason"} and ans.get(key) in codes
                and (ans.get("reason") is None or (ans.get(key) == "na" and ans["reason"] in na)))

    def adj_validate(self, rater, item, st, lst):
        """조정 저장의 꼴 — 목록 밖 영상 · 목록 밖 물음 · 그 문항의 보기가 아닌 답 · 카메라 · 판정 가능 칸은 받지 않는다"""
        if not isinstance(item, dict) or item.get("adj") is not True:
            return "꼴"
        if not CID_RE.match(str(item.get("cid", ""))):
            return "cid"
        if not isinstance(item.get("seq"), int) or isinstance(item["seq"], bool) or item["seq"] < 1:
            return "seq"
        for f in ("save_seq", "break_ms_total"):        # 숫자 칸(쉰 시간은 소수일 수 있다) — 글자 · 참거짓 · 음수 · NaN 은 받지 않는다(저장 중 예외가 나지 않게)
            v = item.get(f)
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v < 1e15):
                return "꼴"
        recs, bun = item.get("records"), item.get("bundles")
        if not isinstance(recs, dict) or not isinstance(bun, dict) or any(k != ADJ_BUNDLE or not isinstance(v, dict) for k, v in bun.items()):
            return "꼴"
        ents = {f"{e['video']}@v{e['copy_version']}": e for e in self.adj_entries(rater, st, lst)}
        na = {x["code"] for x in (self.rubric.get("scale") or {}).get("na_reasons") or []}
        for k, rec in recs.items():
            e = ents.get(k)
            if e is None:
                return "목록 밖 영상"
            if (not isinstance(rec, dict) or rec.get("video_id") != e["video"] or rec.get("bundle") != ADJ_BUNDLE or rec.get("adj") is not True
                    or rec.get("status") not in ("in_progress", "done", "flagged") or rec.get("view") is not None or rec.get("judgeability") is not None):
                return "기록"
            asked = {"main": {}, "band": {}, "overall": {}}
            for x in e["items"]:
                scr, codes = self.adj_spec(x["item"], e["exercise"])
                asked[scr][x["item"]] = codes
            for fld, scr in (("items", "main"), ("band", "band")):
                got = rec.get(fld) if rec.get(fld) is not None else {}
                if not isinstance(got, dict) or not set(got) <= set(asked[scr]):
                    return "목록 밖 물음"
                if not all(self._adj_answer_ok(ans, "grade", asked[scr][iid], na) for iid, ans in got.items()):
                    return "답"
            if rec.get("overall") is not None:
                if not asked["overall"]:
                    return "목록 밖 물음"
                if not self._adj_answer_ok(rec["overall"], "value", next(iter(asked["overall"].values())), na):
                    return "답"
        return None

    def adj_save(self, rater, item, extra):
        """조정 답 하나 — (응답 번호, 몸). 문(GUARD:adj-gate) → 꼴 → 마감 → 멱등 · 두 창 맞섬(본 판정과 같은 셈) → 덧붙이기 기록 → 상태 파일(adj 칸 · 원자적 쓰기)"""
        r = self.raters[rater]
        m = r["manifest"]
        with r["lock"]:
            st = self.load_state(rater)
            state, lst = self.adj_state(rater, st)
            if state in (None, "empty"):
                return 404, {"ok": False, "why": "조정 목록 없음"}
            if state == "wait":
                return 403, {"ok": False, "why": "열리기 전"}
            if state == "bad":
                return 409, {"ok": False, "why": "목록 오류"}
            why = self.adj_validate(rater, item, st, lst)
            if why:
                return 422, {"ok": False, "why": why}
            if state == "closed" or self.adj_past_close(rater, lst):     # 마감 뒤 — 받지 않고 기록에만 남긴다(상태에는 넣지 않음)
                self.append_log(rater, {"t_server": iso(), "t_client": item.get("client_at"), "rater": rater, "kind": self.kind(rater), "adj": True, "cid": item["cid"],
                                        "seq": item["seq"], "list_sha256": lst["sha256"], "rejected": "closed", "adj_records": item["records"], "adj_bundles": item["bundles"]})
                return 422, {"ok": False, "why": "닫힘"}
            adj = st.setdefault("adj", {"schema": ADJ_STATE_SCHEMA})
            clients = adj.setdefault("clients", {})
            cid, seq = item["cid"], item["seq"]
            if seq <= clients.get(cid, 0):            # 멱등 — 본 판정 저장과 같은 셈(같은 창의 같은 차례 번호는 한 번만)
                return 200, {"ok": True, "dup": True, "t_server": iso(), "rev": adj.get("applied", 0)}
            base = item.get("base_rev")
            base = base if isinstance(base, int) and not isinstance(base, bool) else None
            rrev = adj.setdefault("rec_rev", {})
            crev = adj.setdefault("client_rev", {})
            later = base is not None and any(v > base for c, v in crev.items() if c != cid)   # 이 창이 받은 뒤 다른 창이 답을 바꿨다(두 창 · 추가 요구 15 U-4)
            prog = adj.get("progress") or {"schema": ADJ_PROGRESS_SCHEMA, "package_id": m["package_id"], "rater": rater, "tool_version": self.build.get("tool_version"),
                                            "rubric_sha256": self.build.get("rubric_sha256"), "created_at": iso(), "saved_at": None, "save_seq": 0,
                                            "bundles": {}, "records": {}, "break_ms_total": 0}
            t_now = iso()
            new_rev = adj.get("applied", 0) + 1
            ents = {f"{e['video']}@v{e['copy_version']}": e for e in self.adj_entries(rater, st, lst)}
            events, conflict, changed = [], [], False
            for k, rec in item["records"].items():
                prev = prog["records"].get(k) or {}
                same = answer_sig(rec) == answer_sig(prev)
                ww = rrev.get(k)
                if base is not None and not same and ww and ww[0] > base and ww[1] != cid:   # 다른 창이 그 뒤에 바꾼 답 — 뒤처진 창의 답으로 덮지 않는다
                    conflict.append(k)
                    continue
                if not same:
                    rrev[k] = [new_rev, cid]
                    changed = True
                rec = dict(rec)
                for f in ("t_server_first_saved", "t_server_finished"):
                    if prev.get(f) and not rec.get(f):
                        rec[f] = prev[f]
                rec.setdefault("t_server_first_saved", t_now)
                rec["t_server_saved"] = t_now
                rec["targets"] = [x["item"] for x in ents[k]["items"]]    # 물은 것은 서버 목록에서(화면이 보낸 값이 아니라)
                rec["list_sha256"] = lst["sha256"]
                if rec.get("status") in ("done", "flagged") and prev.get("status") != rec.get("status"):
                    rec["t_server_finished"] = t_now
                    events.append({"event": "adj_video_end", "video_id": rec["video_id"], "status": rec["status"]})
                prog["records"][k] = rec
                if rec.get("face_flag") and rec.get("flag_file"):
                    fl = self.data / "flags" / rater / f"{rec['video_id']}_v{rec.get('copy_version')}.flag"
                    if not fl.exists():
                        fl.parent.mkdir(parents=True, exist_ok=True)
                        fl.write_bytes(b"")
            for bid, v in item["bundles"].items():
                cur = prog["bundles"].get(bid, {})
                before = json.dumps(cur, sort_keys=True)
                cur.update({kk: vv for kk, vv in v.items() if not kk.endswith("_server") and not (later and cur.get(kk))})
                if cur.get("exported_at") and not cur.get("server_exported_at"):
                    cur["server_exported_at"] = t_now
                if cur.get("ai_confirm") and not cur.get("ai_confirm_at_server"):
                    cur["ai_confirm_at_server"] = t_now
                prog["bundles"][bid] = cur
                changed = changed or json.dumps(cur, sort_keys=True) != before
            pbm = prog["bundles"].setdefault(ADJ_BUNDLE, {})
            fin = sum(1 for kk in ents if (prog["records"].get(kk) or {}).get("status") in ("done", "flagged"))
            if ents and fin == len(ents) and not pbm.get("completed_at_server"):   # 묶음 끝은 마지막 편이 끝난 순간 서버가 적는다(G-1)
                pbm["completed_at_server"] = t_now
                events.append({"event": "adj_bundle_end", "n": fin})
            bt = item.get("break_ms_total", prog.get("break_ms_total", 0))
            prog["break_ms_total"] = max(bt or 0, prog.get("break_ms_total") or 0) if later else bt
            prog["save_seq"] = max(prog.get("save_seq") or 0, item.get("save_seq") or 0)
            prog["saved_at"] = t_now
            adj["progress"] = prog
            adj["list_sha256"] = lst["sha256"]
            adj.setdefault("started_at_server", t_now)
            adj["last_saved_at_server"] = t_now
            if item.get("tool_check") is not None:
                adj["tool_check"] = item["tool_check"]
            clients[cid] = seq
            adj["applied"] = new_rev
            if changed:
                crev[cid] = new_rev
            st["last_seen_date"] = dt.datetime.fromtimestamp(now_ms() / 1000).strftime("%Y-%m-%d")
            line = {"t_server": t_now, "t_client": item.get("client_at"), "rater": rater, "kind": self.kind(rater), "adj": True, "cid": cid, "seq": seq,
                    "save_seq": item.get("save_seq"), "list_sha256": lst["sha256"], "adj_records": {k: v for k, v in item["records"].items() if k not in conflict},
                    "adj_bundles": item["bundles"], "break_ms_total": item.get("break_ms_total")}
            if events:
                line["events"] = events
            if base is not None:
                line["base_rev"], line["rev"] = base, new_rev
            if conflict:
                line["other_window"] = {k: item["records"][k] for k in conflict}
            resync = bool(later or conflict)
            if resync:
                line["resync"] = True
            line.update(extra)
            self.append_log(rater, line)
            self.write_state(rater, st)
            return 200, {"ok": True, "dup": False, "t_server": t_now, "events": [e["event"] for e in events], "rev": new_rev, "resync": resync}

    def adj_reset(self, rater):
        """연습용 링크의 «처음부터 다시 하기» — 조정 기록도 새로(앞 것은 상태 파일 adj_prev 로 옮겨 남긴다 · 덧붙이기 기록에 한 줄)"""
        r = self.raters[rater]
        with r["lock"]:
            st = self.load_state(rater)
            if not st.get("adj"):
                return
            st.setdefault("adj_prev", []).append(st.pop("adj"))
            self.append_log(rater, {"t_server": iso(), "rater": rater, "kind": self.kind(rater), "adj": True, "events": [{"event": "adj_reset", "by": "rater"}]})
            self.write_state(rater, st)

    def adj_admin(self):
        """관리 화면 — 조정 목록이 있는 평가자마다 상태 · 편수 · 서버 시각 · 머문 시간만(답 · 답 수 · 문항 · 영상 번호는 없다 · GUARD:admin).
        목록 크기(n_total)는 묶음이 열린 뒤에만 보인다 — 열리기 전에는 None(4-9 · 9-4 F-24 «목록 크기를 본 사람과 때»)"""
        out = []
        for rater in sorted(self.raters):
            lst = self.adj_list(rater)
            if lst is None:
                continue
            st = self.load_state(rater)
            state, lst = self.adj_state(rater, st)
            adj = st.get("adj") or {}
            recs = (adj.get("progress") or {}).get("records") or {}
            keys = [] if "bad" in lst else [f"{e['video']}@v{e['copy_version']}" for e in self.adj_entries(rater, st, lst)]
            pb = (((adj.get("progress") or {}).get("bundles")) or {}).get(ADJ_BUNDLE) or {}
            shown = state in ("open", "closed", "done")
            out.append({"rater": rater, "kind": self.kind(rater), "state": state, "list_ok": "bad" not in lst,
                        "n_total": len(keys) if shown else None,
                        "n_finished": sum(1 for k in keys if (recs.get(k) or {}).get("status") in ("done", "flagged")) if shown else None,
                        "started_at_server": adj.get("started_at_server"), "last_saved_at_server": adj.get("last_saved_at_server"),
                        "completed_at_server": pb.get("completed_at_server"), "exported_at_server": pb.get("server_exported_at"),
                        "dwell_ms": sum(int((recs.get(k) or {}).get("dwell_ms") or 0) for k in keys), "close_at": None if "bad" in lst else lst.get("close_at")})
        return out


SEC_HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
}

ADMIN_JS = r"""
(() => {
const $ = (s) => document.querySelector(s);
const REASONS = __REASONS__;
const LBL = { undecided: '미정', adopted: '채택', practice: '연습', practice_link: '연습용 링크' };
const CST = { wait_calib: '보정 결과 기다림', wait_main: '본 판정 열기 전', skipped: '쓰지 않음(1바퀴 통과)' }; /* 보정 관문 상태 이름(11-15 검수 H3 · GUARD:calib) */
function ms(m) { const s = Math.round((m || 0) / 1000); return Math.floor(s / 60) + '분 ' + (s % 60) + '초'; }
function ko(s) { if (!s) return '—'; const d = new Date(s); return isNaN(d) ? '—' : d.toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', hour12: false }); }
async function post(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-Rater-Tool': '1' }, body: JSON.stringify(body || {}) });
  let j = {}; try { j = await r.json(); } catch (e) { /* */ }
  if (!r.ok || !j.ok) alert('되지 않았습니다: ' + (j.why || r.status));
  await load();
}
function el(tag, attrs, ...kids) { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs || {})) { if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : v); } for (const c of kids) if (c !== null && c !== undefined) e.append(c); return e; }
async function load() {
  const r = await fetch('/admin/api/ledger', { credentials: 'same-origin', cache: 'no-store' });
  if (!r.ok) { $('#out').textContent = '관리 링크로 다시 들어와 주세요.'; return; }
  const j = await r.json();
  const tb = $('#rows'); tb.textContent = '';
  const raters = [];
  for (const row of j.rows) {
    if (!raters.includes(row.rater)) raters.push(row.rater);
    const reason = el('select', { 'data-row': row.row, class: 'reason', 'aria-label': '이유' }, ...REASONS.map((x) => el('option', { value: x, selected: row.reason === x }, x)));
    const acts = row.kind === 'test' ? el('span', { class: 'muted' }, '채택 안 함') : el('span', null,
      el('button', { type: 'button', class: 'adopt', 'data-row': row.row, disabled: row.status === 'adopted' || !row.started_at_server, onclick: () => post('/admin/api/adopt', { row: row.row, status: 'adopted', reason: reason.value }) }, '채택'), ' ',
      el('button', { type: 'button', class: 'practice', 'data-row': row.row, disabled: row.status === 'practice' || !row.started_at_server, onclick: () => post('/admin/api/adopt', { row: row.row, status: 'practice', reason: reason.value }) }, '연습으로'), ' ', reason);
    tb.append(el('tr', { 'data-row': row.row, class: row.recommended ? 'rec' : '' },
      el('td', null, row.rater), el('td', null, row.kind === 'test' ? '연습용' : '실제'), el('td', null, row.title), el('td', null, String(row.attempt) + (row.current ? ' (지금)' : '')),
      el('td', null, ko(row.started_at_server)), el('td', null, ko(row.last_saved_at_server)), el('td', null, `${row.n_finished} / ${row.n_total}`),
      el('td', { class: 'rstate' }, row.ended ? '끝남' : (row.started_at_server ? '하는 중' : (CST[row.gate] || '시작 전'))), el('td', null, ms(row.dwell_ms)), el('td', null, row.ai_confirm ? '예' : '—'),
      el('td', { class: 'st' }, LBL[row.status] + (row.recommended ? ' ★추천' : '')), el('td', null, acts)));
  }
  const na = $('#newatt'); na.textContent = '';
  for (const r of raters) {
    const kind = (j.rows.find((x) => x.rater === r) || {}).kind;
    if (kind === 'test') continue;
    na.append(el('button', { type: 'button', class: 'newatt', 'data-rater': r, onclick: () => { const t = (j.targets || {})[r] || {}; if (confirm(`${r} · ${t.title || '지금 묶음'} 을(를) 처음부터 다시 하게 합니다(새 회차). 앞 회차 기록은 남습니다.`)) post('/admin/api/new-attempt', { rater: r }); } }, `${r} 새 회차 열기`), ' ');
  }
  const fl = $('#flags'); fl.textContent = '';
  fl.append(el('span', { class: 'muted' }, '얼굴 신고(영상 번호 · 신고 시각만):'));
  for (const r of raters) {
    const lst = (j.flags || {})[r] || [];
    const ul = el('ul', { class: 'flaglist', 'data-rater': r, hidden: true }, ...lst.map((f) => el('li', { 'data-video': f.video }, `영상 ${f.video} (판 ${f.copy_version}) · 신고 ${ko(f.t_server)}`)));
    fl.append(el('div', { class: 'flagrow' }, el('button', { type: 'button', class: 'flags', 'data-rater': r, 'data-n': String(lst.length), disabled: !lst.length,
      onclick: () => { ul.hidden = !ul.hidden; } }, `${r} 얼굴 신고 ${lst.length}건`), ul));
  }
  const wd = $('#windows'); wd.textContent = '';
  const ST = { open: '열림', not_yet: '열리기 전', closed: '닫힘', wait_prev: '앞 묶음 끝나기 전', done: '끝냄', bad_date: '날짜 오류', ...CST };
  /* 보정 관문(11-15 검수 H3) — 운영자 파일 읽기 전용 한 줄 · 경고 · 평가자마다 1바퀴 · 2바퀴 · 본 판정 첫 묶음 상태(판정 값 없음 · 고치는 단추 없음) */
  const cb = $('#calib'); cb.textContent = '';
  const C = j.calib;
  if (C) {
    const R1 = { pending: '결과 기다림', pass: '1바퀴 통과', fail: '1바퀴 미달(2바퀴)' };
    const FL = { missing: '파일 없음 — 닫힘(기본)', bad: '파일 오류 — 닫힘' };
    cb.append(el('p', { id: 'calib-line' }, `보정 관문(읽기 전용 · calib_gate.json): ${R1[C.round1] || C.round1}${FL[C.file] ? ' · ' + FL[C.file] : ''} · 본 판정 연 기호 ${(C.main_open || []).length ? C.main_open.join(', ') : '없음'} · 지문 ${C.sha16 || '—'} · 바뀐 때 ${ko(C.changed_at)}`));
    for (const w of C.warnings || []) cb.append(el('p', { class: 'calib-warn' }, '⚠ ' + w));
    const cr = (C.raters || []).filter((x) => x.roles);
    if (cr.length) cb.append(el('table', { id: 'ctable' }, el('thead', null, el('tr', null, ...['평가자', '링크', '연습 1바퀴', '연습 2바퀴', '본 판정 첫 묶음', '본 판정 엶'].map((x) => el('th', null, x)))),
      el('tbody', null, ...cr.map((x) => el('tr', { 'data-rater': x.rater },
        el('td', null, x.rater), el('td', null, x.kind === 'test' ? '연습용(관문 없음)' : '실제'),
        ...['r1', 'r2', 'main'].map((k) => el('td', { class: 'c' + k }, x.roles[k] ? (ST[x.roles[k].state] || x.roles[k].state) : '—')),
        el('td', { class: 'copen' }, x.kind === 'test' ? '—' : (x.main_open ? '예' : '아니오')))))));
  }
  if ((j.windows || []).length) {
    wd.append(el('h3', null, '날짜 문이 있는 묶음(재판정) — 열리는 때 · 끝낸 수'));
    wd.append(el('table', { id: 'wtable' }, el('thead', null, el('tr', null, ...['평가자', '묶음', '열리는 때', '닫히는 때', '지금', '끝낸 수', '만든 값'].map((x) => el('th', null, x)))),
      el('tbody', null, ...j.windows.map((w) => el('tr', { 'data-rater': w.rater, 'data-bundle': w.bundle },
        el('td', null, w.rater), el('td', null, w.title), el('td', { class: 'wopen' }, w.opens ? ko(w.opens) : '앞 묶음을 끝내면 정해짐'), el('td', null, w.closes ? ko(w.closes) : '—'),
        el('td', { class: 'wstate' }, ST[w.state] || w.state), el('td', { class: 'wfin' }, `${w.n_finished} / ${w.n_total}`),
        el('td', { class: 'wrule' }, w.rule ? `앞 묶음을 낸 날 0시 +${w.rule.after_prev_export_days}일에 열고 ${w.rule.window_days}일 뒤 닫음` : `${w.opens_on || '—'} ~ ${w.closes_on || '—'}`))))));
  }
  /* 조정 묶음(11-15 · 4-9) — 상태 · 편수 · 시각 · 머문 시간만(답 · 답 수 · 문항 · 영상 번호 없음) · 편수는 묶음이 열린 뒤에만 */
  const ad = $('#adjud'); ad.textContent = '';
  const AST = { wait: '마지막 묶음을 내기 전', open: '열림', closed: '닫힘', done: '끝냄', bad: '목록 오류', empty: '볼 영상 없음' };
  if ((j.adjudication || []).length) {
    ad.append(el('h3', null, '조정 묶음 — 마지막 묶음을 낸 뒤에만 열림 · 편수 · 시각 · 머문 시간'));
    ad.append(el('table', { id: 'atable' }, el('thead', null, el('tr', null, ...['평가자', '링크', '지금', '끝낸 편수', '시작', '마지막 저장', '끝낸 때', '낸 때', '머문 시간', '마감'].map((x) => el('th', null, x)))),
      el('tbody', null, ...j.adjudication.map((x) => el('tr', { 'data-rater': x.rater },
        el('td', null, x.rater), el('td', null, x.kind === 'test' ? '연습용' : '실제'), el('td', { class: 'astate' }, x.list_ok ? (AST[x.state] || x.state) : AST.bad),
        el('td', { class: 'afin' }, x.n_total === null || x.n_total === undefined ? '—' : `${x.n_finished} / ${x.n_total}`), el('td', null, ko(x.started_at_server)),
        el('td', null, ko(x.last_saved_at_server)), el('td', null, ko(x.completed_at_server)), el('td', null, ko(x.exported_at_server)), el('td', null, ms(x.dwell_ms)),
        el('td', { class: 'aclose' }, x.close_at ? ko(x.close_at) : '—'))))));
  }
  $('#out').textContent = `회차 ${j.rows.length}줄 · 서버 시각 ${ko(j.server_now)}`;
}
$('#btn-recommended').addEventListener('click', () => post('/admin/api/adopt-recommended', {}));
load();
})();
"""


def make_handler(store: Store, a):
    csp = None
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', store.tool_bytes.decode("utf-8"))
    if m:
        csp = m.group(1) + "; frame-ancestors 'none'"

    class H(http.server.BaseHTTPRequestHandler):
        server_version = SERVER_VERSION
        sys_version = ""
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):     # 기본 접근 기록은 IP 를 찍는다 — 쓰지 않는다
            if a.access_log:
                path = safe_path(getattr(self, "path", "") or "")
                code = args[1] if len(args) > 1 and fmt.startswith('"%s"') else ""
                extra = f" ip={self.client_address[0]}" if a.log_ip else ""
                sys.stderr.write(f"{iso()} {getattr(self, 'command', '') or '-'} {path} {code}{extra}\n")

        def log_error(self, fmt, *args):       # 기본은 요청 줄(토큰이 든 주소)을 글로 찍는다 — 오류 번호만(GUARD:nolog)
            if a.access_log:
                code = args[0] if args and isinstance(args[0], int) else ""
                sys.stderr.write(f"{iso()} 요청 오류 {code}\n")

        # ---------- 보내기
        def send(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=None, head_only=False):
            self.send_response(code)
            for k, v in SEC_HEADERS.items():
                self.send_header(k, v)
            if csp:
                self.send_header("Content-Security-Policy", csp)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body and not head_only and self.command != "HEAD":
                self.wfile.write(body)

        def not_found(self):
            self.send(404, "없음\n".encode())

        def json_out(self, code, obj):
            self.send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        # ---------- 누구인가
        def is_https(self):
            if a.cookie_secure == "always":
                return True
            if a.cookie_secure == "never":
                return False
            return a.trust_proxy and self.headers.get("X-Forwarded-Proto", "").lower() == "https"

        def cookie(self, name):
            c = http.cookies.SimpleCookie()
            try:
                c.load(self.headers.get("Cookie", ""))
            except http.cookies.CookieError:
                return None
            v = c.get(name)
            return v.value if v else None

        def rater(self):
            return store.rater_for(self.cookie(a.cookie_name))

        def admin(self):
            return store.is_admin(self.cookie(a.cookie_name + "a"))

        def extra_log(self):
            e = {}
            if a.log_ip:
                e["ip"] = self.client_address[0]
            if a.log_ua:
                e["ua"] = self.headers.get("User-Agent", "")
            return e

        # ---------- GET / HEAD
        def do_HEAD(self):
            self.do_GET()

        def clean_path(self):
            raw = self.path
            if "?" in raw or "#" in raw:
                raw = raw.split("?")[0].split("#")[0]
            try:
                path = urllib.parse.unquote(raw, errors="strict")
            except UnicodeDecodeError:
                return None
            if "\x00" in path or "\\" in path or "/../" in path + "/" or "/./" in path + "/" or "//" in path:
                return None                       # 경로 조작 꼴은 모두 없음으로
            return path

        def do_GET(self):
            path = self.clean_path()
            if path is None:
                return self.not_found()
            if os.environ.get("RATER_TEST_RAISE") and path.startswith("/r/"):    # 시험에서만 — 예외 글에 토큰이 든 주소를 넣는다
                raise RuntimeError(f"시험 예외 {self.path} {self.client_address}")
            if path == "/healthz":
                return self.json_out(200, {"ok": True})
            if path == "/":                           # 토큰(쿠키) 없는 / 는 404 — 도구 화면도 주지 않는다([session label withheld] 11-14 · GUARD:root404)
                rater = self.rater()
                if not rater:
                    return self.send(404, NO_LINK_HTML, "text/html; charset=utf-8")
                if not store.consented(rater):        # 동의 전 — 도구(기준표 글) 대신 동의 화면 · 약정서가 없는 묶음은 열지 않는다(11-15 · GUARD:consent)
                    page = store.raters[rater].get("consent_page")
                    return self.send(200, page, "text/html; charset=utf-8") if page else self.send(503, NO_AGREEMENT_HTML, "text/html; charset=utf-8")
                return self.send(200, store.tool_bytes, "text/html; charset=utf-8")
            if path.startswith("/r/"):
                return self.link(path[3:])
            if path.startswith("/a/"):
                return self.admin_link(path[3:])
            if path == "/admin":
                return self.admin_page()
            if path == "/admin/api/ledger":
                if not self.admin():
                    return self.not_found()
                return self.json_out(200, {"ok": True, "rows": store.ledger(), "targets": store.targets(), "flags": store.flags(), "windows": store.windows(),
                                           "adjudication": store.adj_admin(), "calib": store.calib_admin(), "server_now": iso()})
            rater = self.rater()
            ok = bool(rater) and store.consented(rater)    # 동의한 평가자만 — 아래 묶음 자료 · 영상 · 안내 · 판정 기준 글(11-15 · GUARD:consent)
            if path == "/api/session":
                if not rater:
                    return self.json_out(401, {"ok": False})
                if not ok:
                    return self.json_out(403, {"ok": False, "consent": False})
                store.touch_seen(rater)
                st = store.load_state(rater)
                m = store.raters[rater]["manifest"]
                body = {"manifest": store.raters[rater]["served"], "progress": st.get("progress"), "server_now": iso(),
                        "kind": store.kind(rater), "allow_restart": store.allow_restart(rater), "rev": st.get("applied", 0),
                        "attempts": {b["id"]: store.attempt_of(st, b["id"]) for b in m["bundles"]},
                        "calib": store.calib_for(rater)}     # 보정 관문 — 이 평가자 것만(round1 · 이 기호를 열었나) · 연습용 링크는 null(GUARD:calib)
                adj_box = store.adj_session(rater, st)          # 조정 묶음 — 열린 뒤에만 칸이 붙는다(그 전에는 칸 자체가 없다 · GUARD:adj-gate)
                if adj_box is not None:
                    body["adjudication"] = adj_box
                return self.json_out(200, body)
            if path == "/api/adj":
                if not rater:
                    return self.json_out(401, {"ok": False})
                if not ok:
                    return self.json_out(403, {"ok": False, "consent": False})
                return self.json_out(200, {"ok": True, "adjudication": store.adj_session(rater, store.load_state(rater))})
            if path == "/판정기준":
                page = store.raters[rater].get("criteria_page") if ok else None
                return self.send(200, page, "text/html; charset=utf-8") if page else self.not_found()
            mv = VID_RE.match(path)
            if mv:
                if not ok:
                    return self.not_found()
                vid = mv.group(1)
                r = store.raters[rater]
                if vid not in r["videos"]:                    # 남의 영상 · 없는 번호 — 같은 «없음»
                    return self.not_found()
                gate, status = store.gate_of_video(rater, vid)
                if gate != "open" or status in ("done", "flagged"):   # 열리지 않은 묶음 · 끝낸(방금 것 하나 빼고) · 신고한 영상은 내주지 않는다
                    if not store.adj_video_ok(rater, vid):          # 조정 묶음이 열린 동안만 — 목록에 든 그 평가자 자신의 영상(GUARD:adj-gate)
                        return self.not_found()
                return self.file_range(r["videos"][vid], "video/mp4")
            mg = GUIDE_RE.match(path)
            if mg:
                if not ok:
                    return self.not_found()
                p = store.guide.get(mg.group(1))
                if not p:
                    return self.not_found()
                return self.file_range(p, {".vtt": "text/vtt; charset=utf-8", ".mp3": "audio/mpeg"}.get(p.suffix.lower(), "video/mp4"))
            return self.not_found()

        def admin_link(self, token):
            if not store.is_admin(token):
                time.sleep(0.05)
                return self.not_found()
            parts = [f"{a.cookie_name}a={token}", "Path=/admin", "HttpOnly", "SameSite=Strict", f"Max-Age={int(a.cookie_days * 86400)}"]
            if self.is_https():
                parts.append("Secure")
            return self.send(303, b"", headers={"Location": "/admin", "Set-Cookie": "; ".join(parts)})

        def admin_page(self):
            if not self.admin():
                return self.not_found()
            js = ADMIN_JS.replace("__REASONS__", json.dumps(list(ADOPT_REASONS), ensure_ascii=False))
            body = ("<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content='width=device-width'><title>진행 · 회차 대장</title>"
                    "<style>body{font-family:-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;margin:20px;background:#f3f4f1;color:#161b1a;font-size:16px}"
                    "table{border-collapse:collapse;background:#fff}th,td{border:1px solid #d3d8d3;padding:5px 9px;text-align:center;white-space:nowrap}thead th{background:#eceeeb}"
                    "tr.rec td{background:#fff6df}button{min-height:36px;padding:0 10px;font-size:15px;cursor:pointer}.muted{color:#6b7470}select{min-height:34px}"
                    "#top{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:10px 0}#flags{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-start;margin:10px 0}.flaglist{margin:4px 0 0 18px;padding:0;font-size:14px}"
                    "#calib{margin:10px 0}#calib p{margin:4px 0}.calib-warn{color:#9a3b12;font-weight:600}</style>"
                    "<h1>진행 · 회차 대장</h1><p>판정 내용(답 · 문항별 분포 · 일치도)은 이 화면 어디에도 없습니다(개봉 전 봉인). 보이는 것은 시각 · 편수 · 머문 시간뿐입니다.</p>"
                    "<div id=top><button type=button id=btn-recommended>추천대로 채택</button><span class=muted>추천 = 실제 링크에서 그 묶음을 끝까지 한 첫 회차(★)</span></div>"
                    "<div id=calib></div><div id=newatt></div><div id=flags></div><div id=windows></div><div id=adjud></div>"
                    "<table><thead><tr><th>평가자</th><th>링크</th><th>묶음</th><th>회차</th><th>시작</th><th>마지막 저장</th><th>끝낸 편수</th><th>상태</th><th>머문 시간(쉼 제외)</th><th>AI 확인</th><th>채택</th><th></th></tr></thead>"
                    "<tbody id=rows></tbody></table><p id=out class=muted></p><script>" + js + "</script></html>")
            return self.send(200, body.encode("utf-8"), "text/html; charset=utf-8")

        def link(self, token):
            rater = store.rater_for(token)
            if not rater:
                time.sleep(0.05)
                return self.send(404, NO_LINK_HTML, "text/html; charset=utf-8")
            parts = [f"{a.cookie_name}={token}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={int(a.cookie_days * 86400)}"]   # 11-16 Lax — Strict 이면 다른 사이트 화면(웹메일 · 메신저)에서 누른 링크의 303 뒤 / 에 쿠키가 실리지 않아 404 · 관리 쿠키(admin_link)는 Strict 그대로
            if self.is_https():
                parts.append("Secure")
            return self.send(303, b"", headers={"Location": "/", "Set-Cookie": "; ".join(parts)})

        def file_range(self, p: pathlib.Path, ctype):
            size = p.stat().st_size
            rng = self.headers.get("Range")
            start, end, code = 0, size - 1, 200
            if rng:
                mm = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
                if not mm or (mm.group(1) == "" and mm.group(2) == ""):
                    return self.send(416, b"", headers={"Content-Range": f"bytes */{size}"})
                if mm.group(1) == "":
                    n = int(mm.group(2))
                    start, end = max(0, size - n), size - 1
                else:
                    start = int(mm.group(1))
                    end = int(mm.group(2)) if mm.group(2) else size - 1
                    if not mm.group(2):
                        end = min(end, start + a.max_range - 1)   # 열린 범위는 잘라 보낸다(프록시 시간 제한 · 브라우저가 이어서 묻는다)
                if start >= size or end < start:
                    return self.send(416, b"", headers={"Content-Range": f"bytes */{size}"})
                end = min(end, size - 1)
                code = 206
            length = end - start + 1
            self.send_response(code)
            for k, v in SEC_HEADERS.items():
                self.send_header(k, v)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with open(p, "rb") as f:
                    f.seek(start)
                    left = length
                    while left > 0:
                        b = f.read(min(CHUNK, left))
                        if not b:
                            break
                        self.wfile.write(b)
                        left -= len(b)
            except (BrokenPipeError, ConnectionResetError):
                pass

        # ---------- POST
        def read_json(self):
            """남의 사이트에서 오는 요청 막기 — SameSite(평가자 Lax · 관리 Strict — 둘 다 남의 사이트의 POST 에는 쿠키가 실리지 않는다 · 11-16) 위에 한 겹 더(머리 · Origin · 꼴)"""
            if self.headers.get("X-Rater-Tool") != "1" or not self.headers.get("Content-Type", "").startswith("application/json"):
                return 403, None
            origin = self.headers.get("Origin")
            if origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"):
                return 403, None
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return 400, None
            if n <= 0 or n > a.max_body:
                return 413, None
            try:
                return 200, json.loads(self.rfile.read(n))
            except Exception:
                return 400, None

        def do_POST(self):
            path = self.clean_path()
            if path is None:
                return self.not_found()
            if path.startswith("/admin/api/"):
                if not self.admin():
                    return self.not_found()
                code, body = self.read_json()
                if code != 200:
                    return self.json_out(code, {"ok": False})
                if path == "/admin/api/adopt":
                    why = store.set_adoption(body.get("row"), body.get("status"), body.get("reason"))
                    return self.json_out(422 if why else 200, {"ok": not why, "why": why})
                if path == "/admin/api/adopt-recommended":
                    n = 0
                    for row in store.ledger():
                        if row["recommended"] and row["status"] == "undecided":
                            if not store.set_adoption(row["row"], "adopted", "끝까지 함", by="admin:recommended"):
                                n += 1
                    return self.json_out(200, {"ok": True, "adopted": n})
                if path == "/admin/api/new-attempt":
                    rater = body.get("rater")
                    if rater not in store.raters or store.kind(rater) == "test":
                        return self.json_out(422, {"ok": False, "why": "기호"})
                    return self.json_out(200, {"ok": True, "opened": store.new_attempt(rater)})
                return self.not_found()
            if path not in ("/api/save", "/api/restart", "/api/consent", "/api/adj/save"):
                return self.not_found()
            rater = self.rater()
            if not rater:
                return self.json_out(401, {"ok": False})
            if path != "/api/consent" and not store.consented(rater):     # 동의 전에는 저장 · 다시 하기를 받지 않는다(11-15 · GUARD:consent)
                return self.json_out(403, {"ok": False, "consent": False})
            code, item = self.read_json()
            if code != 200:
                return self.json_out(code, {"ok": False})
            if path == "/api/consent":
                try:
                    c, obj = store.save_consent(rater, item)
                except FileExistsError:
                    c, obj = 409, {"ok": False, "why": "이미 동의함"}
                except OSError:
                    c, obj = 503, {"ok": False}
                return self.json_out(c, obj)
            if path == "/api/adj/save":                # 조정 묶음 저장(GUARD:adj-gate) — 동의 문은 위에서 이미 지났다
                try:
                    c, obj = store.adj_save(rater, item, self.extra_log())
                except OSError:
                    c, obj = 503, {"ok": False}
                return self.json_out(c, obj)
            if path == "/api/restart":
                if not store.allow_restart(rater):     # 실제 링크는 평가자 스스로 처음부터 다시 할 수 없다(G-4)
                    return self.json_out(403, {"ok": False})
                bids = [b["id"] for b in store.raters[rater]["manifest"]["bundles"]]
                opened = store.new_attempt(rater, bids, who="rater")
                store.adj_reset(rater)                 # 조정 기록도 새로(앞 것은 adj_prev 로 남긴다)
                return self.json_out(200, {"ok": True, "opened": opened})
            why = store.validate_item(rater, item)
            if why:
                return self.json_out(422, {"ok": False, "why": why})
            try:
                return self.json_out(200, store.apply_save(rater, item, self.extra_log()))
            except OSError:
                return self.json_out(503, {"ok": False})

        def do_PUT(self):
            self.send(405, b"")

        do_DELETE = do_PATCH = do_OPTIONS = do_PUT

    return H


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        """기본은 «… from ('IP', 포트)» + traceback(예외 글에 주소 · 토큰이 들 수 있다)을 찍는다 — 예외 이름과 자리만(GUARD:nolog)"""
        et, ev, tb = sys.exc_info()
        where = ""
        while tb is not None:
            where = f"{pathlib.Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}"
            tb = tb.tb_next
        sys.stderr.write(f"{iso()} 요청 처리 중 예외 {et.__name__ if et else '?'} @ {where}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pkg-root", required=True, help="make_package 의 --out(평가자 폴더들)")
    ap.add_argument("--data", required=True, help="쓰기 폴더(tokens.json · state/ · log/ · flags/)")
    ap.add_argument("--tool", default=str(HERE.parent / "dist/평가도구_v0.2_서버.html"))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0, help="0 이면 안 쓰는 포트")
    ap.add_argument("--port-file", default=None, help="고른 포트를 적을 파일")
    ap.add_argument("--adj-dir", default=None, help="조정 목록 폴더(서버용 <기호>.json · 기본 <--data>/adjudication · 재설계서 4-9)")
    ap.add_argument("--allow-any-host", action="store_true", help="0.0.0.0 으로 열기(컨테이너 안에서만 — compose 가 127.0.0.1 로만 내보낸다)")
    ap.add_argument("--cookie-name", default="rt")
    ap.add_argument("--cookie-days", type=float, default=60)
    ap.add_argument("--cookie-secure", choices=("auto", "always", "never"), default="auto", help="auto = 프록시가 https 라고 알릴 때만 Secure")
    ap.add_argument("--trust-proxy", action="store_true", default=True)
    ap.add_argument("--max-range", type=int, default=8 * 1024 * 1024)
    ap.add_argument("--max-body", type=int, default=2_000_000)
    ap.add_argument("--access-log", action="store_true", help="접근 기록(IP 없이 · 번호 가림)")
    ap.add_argument("--log-ip", action="store_true", help="IP 를 남긴다(기본 끔)")
    ap.add_argument("--log-ua", action="store_true", help="User-Agent 를 남긴다(기본 끔)")
    a = ap.parse_args(argv)
    if a.host not in ("127.0.0.1", "::1", "localhost") and not a.allow_any_host:
        sys.exit("127.0.0.1 밖으로 열지 않는다(--allow-any-host 는 컨테이너 안에서만)")
    store = Store(a, serve=True)
    for r_ in sorted(store.raters):                    # 보정 관문(GUARD:calib) — 평가자마다 찾은 묶음 역할 한 줄 · 운영자 파일 첫 상태 한 줄(기록 줄과 함께)
        print(calib_roles_line(r_, store.raters[r_]["manifest"]["bundles"]), file=sys.stderr)
    store.calib_file()
    srv = Server((a.host, a.port), make_handler(store, a))
    port = srv.server_address[1]
    if a.port_file:
        pathlib.Path(a.port_file).write_text(str(port), encoding="utf-8")
    print(f"서버 판 {store.build.get('tool_version')} · {a.host}:{port} · 평가자 {len(store.raters)} · 도구 {store.tool_sha[:16]}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
