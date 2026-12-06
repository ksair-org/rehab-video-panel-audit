/* 영상 평가 도구 v0.2 — «바쁜 사람이 배울 것 없이 클릭 클릭»(지시문 추가 요구 3) · 평가자 이름·연락처 없음.
 * 평가자가 알아야 할 것은 둘뿐이다: 영상을 끝까지 한 번 본다 · 오른쪽 물음을 위에서부터 차례로 누른다.
 * 두 판이 한 코드다(추가 요구 2-1): 서버가 내주면 서버 판(주 길 · 링크 한 번 · 답 하나마다 서버에 저장),
 * file:// 로 열면 로컬 판(예비 길 · 폴더 고르기 · 내보내기 · 표식 파일). 다른 것은 읽기 · 저장 층과 그 층을 가리키는 글뿐이다.
 * 규격 정본: 재설계서 v0.4 4-4 ~ 4-8 · 5-2 · 3-4 «더함 ③ · ④».
 * 시험의 양성 대조는 «GUARD:» 표시가 붙은 함수를 일부러 깬 사본으로 한다(tests/run_tests_v02.py).
 * 판정을 한쪽으로 미는 지름길(미리 골라진 답 · 모두 없음 한 번에 · 끌어서 채우기 · 앞 영상 베끼기 · 자동 채움)은 넣지 않는다(D-11). */
(() => {
'use strict';

const BUILD = JSON.parse(document.getElementById('build-info').textContent);
const RUBRIC = JSON.parse(document.getElementById('rubric-data').textContent);
const CONFIG = JSON.parse(document.getElementById('config-data').textContent);
const GUIDE = JSON.parse(document.getElementById('guide-data').textContent);
const RESULT_SCHEMA = 'rater-results/0.1';
const PROGRESS_SCHEMA = 'rater-progress/0.1';
const MANIFEST_SCHEMA = 'rater-manifest/0.1';
const ADJ_BUNDLE = 'adj'; /* 조정 묶음(11-15 14:2x 교수님 결정 «도구에 조정 묶음» · 재설계서 4-9) — 서버 판만 · 본 판정 기록과 따로(api/adj/save) */
const ADJ_PROGRESS_SCHEMA = 'rater-adj-progress/0.1';
const SERVER = location.protocol === 'http:' || location.protocol === 'https:';
let IGNORE_DATES = false; /* 연습용(test) 링크 — 날짜 문을 무시한다(차례만 · G-4) */
/* 보정 관문(11-15 20:10 검수 H3 · F1a ¶3.5 · A-5.4 · ¶7.1 · GUARD:calib) — 서버 판 실제 링크만: 세션의 calib {round1, main_open}(없거나 틀리면 닫힘 · fail-closed).
   로컬 판 · 연습용 링크는 null(관문 없음 · 차례만). 규칙은 server/rater_server.py bundle_gate 와 같다(시험이 맞대 본다). */
let CALIB = null;
const CALIB_ROUND1 = ['pending', 'pass', 'fail'];
const PRACTICE_TITLES = ['연습 1바퀴', '연습 2바퀴']; /* make_package.py(F1a 에 찍힘 · 고치지 않는다)의 묶음 제목 그대로 — 묶음 역할은 제목으로 가른다 */
let CLOCK_OFFSET = 0; /* 서버 시계 − 이 컴퓨터 시계(서버 판만 · 묶음 날짜 문은 서버 시계로 · 로컬 판은 늘 0) */
const nowMs = () => Date.now() + CLOCK_OFFSET;
const SERVER_SYNC = { status: 'server', service: null, reason: '서버 판 — 영상 파일을 이 컴퓨터에 받지 않습니다' };

/* ------------------------------------------------------------------ 작은 도구 */
const $ = (s, r = document) => r.querySelector(s);
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, '');
    else e.setAttribute(k, v);
  }
  for (const k of kids.flat()) {
    if (k === null || k === undefined || k === false) continue;
    e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
  return e;
}
const iso = (ms) => new Date(ms === undefined ? nowMs() : ms).toISOString();
const pad = (n) => String(n).padStart(2, '0');
function stamp(ms) { const d = new Date(ms === undefined ? nowMs() : ms); return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}T${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`; }
function koDate(ms) { const d = new Date(ms); return `${d.getMonth() + 1}월 ${d.getDate()}일`; }
function koDateTime(ms) { const d = new Date(ms); return `${koDate(ms)} ${d.getHours()}시${d.getMinutes() ? ` ${d.getMinutes()}분` : ''}`; }
function clone(o) { return JSON.parse(JSON.stringify(o)); }
async function sha256Hex(buf) {
  const d = await crypto.subtle.digest('SHA-256', buf);
  return Array.from(new Uint8Array(d)).map((b) => b.toString(16).padStart(2, '0')).join('');
}
function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 막혀 있으면 넘어간다 */ } }

/* ------------------------------------------------------------------ 순수 함수(시험 대상 · v0.1 과 같다) */

/* 동기화 폴더 판정 — 로컬 판만(3-4 더함 ④) */
const SYNC_PATTERNS = [
  [/\/Library\/Mobile Documents\//i, 'iCloud Drive'],
  [/\/iCloud ?Drive(\/|$)/i, 'iCloud Drive'],
  [/\/Library\/CloudStorage\/([^/]+)/i, 'CloudStorage'],
  [/\/Dropbox( \([^/]*\))?(\/|$)/i, 'Dropbox'],
  [/\/OneDrive( ?- ?[^/]*)?(\/|$)/i, 'OneDrive'],
  [/\/Google ?Drive(\/|$)/i, 'Google Drive'],
  [/\/GoogleDrive-[^/]*(\/|$)/i, 'Google Drive'],
  [/\/(My Drive|내 드라이브)(\/|$)/i, 'Google Drive'],
  [/\/Synology ?Drive(\/|$)/i, 'Synology Drive'],
  [/\/SynologyDrive[^/]*(\/|$)/i, 'Synology Drive'],
  [/(NAVER ?|네이버 ?)?MYBOX/i, '네이버 MYBOX'],
  [/\/Box( Sync| Drive)?(\/|$)/i, 'Box'],
  [/\/pCloud ?Drive(\/|$)/i, 'pCloud'],
];
function classifyPath(href, pickedFolderName) { /* GUARD:sync */
  try {
    if (typeof href !== 'string' || !href.startsWith('file:')) {
      return { status: 'unknown', service: null, reason: '파일(file://)로 열리지 않아 경로를 판정하지 못했습니다' };
    }
    const u = new URL(href);
    if (u.host && u.host !== 'localhost') {
      return { status: 'unknown', service: null, reason: '네트워크 공유 경로라 판정하지 못했습니다' };
    }
    const p = decodeURIComponent(u.pathname).normalize('NFC').replace(/\\/g, '/');
    for (const [re, name] of SYNC_PATTERNS) {
      const m = p.match(re);
      if (m) {
        let svc = name;
        if (name === 'CloudStorage' && m[1]) svc = 'CloudStorage(' + m[1].split('-')[0] + ')';
        return { status: 'sync', service: svc, reason: `알려진 동기화 폴더(${svc}) 안에 있습니다` };
      }
    }
    if (/^\/Users\/[^/]+\/(Desktop|Documents)(\/|$)/.test(p)) {
      return { status: 'unknown', service: null, reason: '«데스크탑»·«문서» 폴더는 iCloud 로 동기화될 수 있는데 경로만으로는 판정하지 못합니다' };
    }
    if (pickedFolderName) {
      const parts = p.split('/').filter(Boolean);
      const parent = parts.length >= 2 ? parts[parts.length - 2] : null;
      if (parent && parent.normalize('NFC') !== String(pickedFolderName).normalize('NFC')) {
        return { status: 'unknown', service: null, reason: '고른 묶음 폴더가 이 도구 파일이 있는 폴더와 달라 그 폴더의 경로를 판정하지 못했습니다' };
      }
    }
    return { status: 'ok', service: null, reason: '알려진 동기화 꼴이 아닙니다(경로 글자로만 판정)' };
  } catch (e) {
    return { status: 'unknown', service: null, reason: '경로를 읽다가 오류가 나 판정하지 못했습니다' };
  }
}

/* 묶음 문 — 순서 · 여는 날 · 닫는 날(재판정 묶음은 «다음 묶음»으로만 보인다 · 4-8) */
function dayStart(ms) { const d = new Date(ms); d.setHours(0, 0, 0, 0); return d.getTime(); }
function parseLocalDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s)); if (!m) return NaN;
  const d = new Date(+m[1], +m[2] - 1, +m[3]);
  if (d.getFullYear() !== +m[1] || d.getMonth() !== +m[2] - 1 || d.getDate() !== +m[3]) return NaN;
  return d.getTime();
}
/* 보정 관문의 묶음 역할 — r1 = «연습 1바퀴» 첫 묶음 · r2 = «연습 2바퀴» 첫 묶음 · main = 마지막 연습 묶음 뒤 첫 비연습 묶음 · 연습 묶음이 없으면 null(관문 없음) */
function calibRoles(bundles) {
  let r1 = null, r2 = null;
  bundles.forEach((b, i) => { if (b.title === PRACTICE_TITLES[0] && r1 === null) r1 = i; else if (b.title === PRACTICE_TITLES[1] && r2 === null) r2 = i; });
  if (r1 === null && r2 === null) return null;
  const last = Math.max(r1 === null ? -1 : r1, r2 === null ? -1 : r2);
  let main = null;
  for (let i = last + 1; i < bundles.length; i++) if (!PRACTICE_TITLES.includes(bundles[i].title)) { main = i; break; }
  return { r1, r2, main };
}
/* «앞 묶음» 자리 — 쓰지 않는 2바퀴(1바퀴 통과 · 내지 않은 것 = skipped)는 건너뛴다 · 없으면 null */
function prevBundleIdx(bundles, idx, progressBundles, roles, r1) {
  let i = idx - 1;
  while (i >= 0 && roles && i === roles.r2 && r1 === 'pass' && !(((progressBundles && progressBundles[bundles[i].id]) || {}).exported_at)) i--;
  return i >= 0 ? i : null;
}
function bundleGate(bundles, idx, progressBundles, now, calib = CALIB) { /* GUARD:gate */
  const b = bundles[idx];
  const pb = (progressBundles && progressBundles[b.id]) || {};
  if (pb.exported_at) return { state: 'done' };
  /* 보정 관문(GUARD:calib) — 2바퀴: pass → skipped · pending → 1바퀴를 낸 뒤 wait_calib · fail → 1바퀴를 내면 열림.
     본 판정 첫 묶음: pending → wait_calib · 이 평가자를 열지 않았으면 wait_main · 둘 다 아니면 실제 앞 묶음을 낸 뒤 */
  const roles = calib ? calibRoles(bundles) : null;
  const r1 = roles ? (CALIB_ROUND1.includes(calib.round1) ? calib.round1 : 'pending') : null;
  if (roles) {
    if (idx === roles.r2 && r1 === 'pass') return { state: 'skipped' };
    if (idx === roles.main && r1 === 'pending') return { state: 'wait_calib' };
    if (idx === roles.main && calib.main_open !== true) return { state: 'wait_main' };
  }
  let prevExport = null;
  const pi = prevBundleIdx(bundles, idx, progressBundles, roles, r1);
  if (pi !== null) {
    const prev = (progressBundles && progressBundles[bundles[pi].id]) || {};
    prevExport = prev.server_exported_at || prev.exported_at || null;
    if (CONFIG.sequential_bundles && !prevExport) return { state: 'wait_prev' };
  }
  if (roles && idx === roles.r2 && r1 === 'pending') return { state: 'wait_calib' };
  if (IGNORE_DATES) return { state: 'open' };
  let opens = null, closes = null;
  if (b.opens_on) opens = parseLocalDate(b.opens_on);
  if (b.closes_on) closes = parseLocalDate(b.closes_on) + 86400000;
  if (b.open_rule && opens === null) {
    if (!prevExport) return { state: 'wait_prev' };
    const base = dayStart(Date.parse(prevExport));
    opens = base + (b.open_rule.after_prev_export_days || 0) * 86400000;
    if (b.open_rule.window_days) closes = opens + b.open_rule.window_days * 86400000;
  }
  if ((opens !== null && isNaN(opens)) || (closes !== null && isNaN(closes))) return { state: 'bad_date' };
  if (opens !== null && now < opens) return { state: 'not_yet', opens, closes };
  if (closes !== null && now >= closes && CONFIG.closed_bundle_locked) return { state: 'closed', opens, closes };
  return { state: 'open', opens, closes };
}

/* 맹검 — manifest · 결과에 있으면 안 되는 칸 */
const FORBIDDEN_KEYS = ['label', 'labels', 'stratum', 'strata', 'layer', 'orig', 'original', 'original_name', 'orig_name', 'source', 'source_path', 'path_original', 'retest', 'is_retest', 'retest_of', 'duplicate', 'dup', 'dup_of', 'is_duplicate', 'overlap', 'class', 'correct', 'truth', '층', '라벨', '원래', '원래이름', '원래_이름', '재판정', '겹친', '겹친사본', '정답'];
function findForbiddenKeys(obj, path = '$', out = []) { /* GUARD:forbidden */
  if (Array.isArray(obj)) { obj.forEach((v, i) => findForbiddenKeys(v, `${path}[${i}]`, out)); return out; }
  if (obj && typeof obj === 'object') {
    for (const [k, v] of Object.entries(obj)) {
      if (FORBIDDEN_KEYS.includes(String(k).toLowerCase())) out.push(`${path}.${k}`);
      findForbiddenKeys(v, `${path}.${k}`, out);
    }
  }
  return out;
}

/* 한 장면(프레임) 이동 — 그 영상의 실제 fps(또는 ffprobe 로 잰 프레임 시각) */
function frameCount(meta) { return (meta.frame_times && meta.frame_times.length) || meta.frame_count || Math.max(1, Math.round((meta.duration || 0) * meta.fps)); }
function frameTimeFor(meta, k) { /* GUARD:fps */
  const n = frameCount(meta);
  k = Math.max(0, Math.min(n - 1, k));
  const ft = meta.frame_times;
  if (ft && ft.length) {
    const t0 = ft[k];
    const t1 = k + 1 < ft.length ? ft[k + 1] : t0 + (ft.length > 1 ? ft[ft.length - 1] - ft[ft.length - 2] : 1 / meta.fps);
    /* 그 프레임 시각 바로 뒤로 간다. 가운데로 가면 Chrome 은 VFR 에서 «가장 가까운» 다음 프레임을 보였다(잰 사실 · 2026-11-14) */
    return t0 + Math.min(0.002, (t1 - t0) / 4);
  }
  return k / meta.fps + Math.min(0.002, 0.25 / meta.fps);
}
function frameIndexAt(meta, t) {
  const n = frameCount(meta);
  const ft = meta.frame_times;
  if (ft && ft.length) {
    if (t < ft[0]) return 0;
    let lo = 0, hi = ft.length - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (ft[mid] <= t + 1e-6) lo = mid; else hi = mid - 1; }
    return lo;
  }
  return Math.max(0, Math.min(n - 1, Math.floor(t * meta.fps + 1e-6)));
}

/* 보는 규칙(5-2 의 6) */
function answersUnlocked(rec) { /* GUARD:watch */
  return !CONFIG.require_full_watch_before_answer || !!rec.watched_full;
}
function fullPlaysLeft(rec) { /* GUARD:plays — max_full_plays 가 null 이면 상한 없음(추가 요구 13 S · 계속 되풀이 재생) */
  if (CONFIG.max_full_plays == null) return Infinity;
  return Math.max(0, CONFIG.max_full_plays - (rec.full_plays_completed || 0));
}
const LOOP = !!CONFIG.loop_playback; /* GUARD:loop — 영상이 끝나면 저절로 처음부터 다시(추가 요구 13 S-1) · false 면 옛 동작(«다시 보기 (남은 N)») */
function aiConfirmOk(checked) { /* GUARD:ai */
  return checked === true;
}
function flagFileName(videoId, copyVersion) { /* GUARD:flagname */
  return `${videoId}_v${copyVersion}${CONFIG.flag_file_ext}`;
}

/* ------------------------------------------------------------------ 물음 */
const SCALE = RUBRIC.scale;
const NA_REASONS = SCALE.na_reasons;
const J = RUBRIC.judgeability;
function itemsFor(exercise, screen) { return RUBRIC.items.filter((it) => it.exercise === exercise && it.screen === screen); }
function gradeDone(a) { return !!(a && a.grade && (a.grade !== 'na' || a.reason)); }
function overallDone(a) { return !!(a && a.value && (a.value !== 'na' || a.reason)); }
function itemsAsked(rec) { return rec.judgeability === 'ok' || (!!rec.judgeability && CONFIG.ask_items_when_unjudgeable); }
function mainDone(rec) { return itemsFor(rec.exercise, 'main').every((it) => gradeDone(rec.items[it.id])) && overallDone(rec.overall); }
function bandDone(rec) { return itemsFor(rec.exercise, 'band').every((it) => gradeDone(rec.band[it.id])); }
/* ---------- 조정 묶음(11-15 · 4-9) — 목록에 든 영상마다 정해진 물음만 다시 묻는다. 물음 글 · 보기는 본 판정과 같다(카메라 · 판정 가능 줄은 없다).
   줄마다 «모든 평가자의 답 수»(이름 · 기호 없이 — 서버 목록 그대로)와 그 문항의 정의. 그 평가자의 처음 답은 화면 어디에도 없다(4-9 «익명 표 수와 동결된 글만») */
function adjSpec(id, ex) {
  if (id === RUBRIC.overall.id) return { kind: 'overall', opts: RUBRIC.overall.options, def: RUBRIC.overall.definition, name: RUBRIC.overall.question };
  const it = RUBRIC.items.find((x) => x.id === id && x.exercise === ex && (x.screen === 'main' || x.screen === 'band'));
  return it ? { kind: it.screen === 'band' ? 'band' : 'item', it, opts: it.options || SCALE.levels, def: it.definition, name: it.label || '' } : null;
}
/* 화면 차례 = 본 판정과 같은 차례(문항 → 전체 판정 → 범위) · 목록 파일의 차례가 아니다 */
function adjTargets(rec) {
  const ids = new Set(rec.targets || []), out = [];
  for (const it of itemsFor(rec.exercise, 'main')) if (ids.has(it.id)) out.push({ id: it.id, kind: 'item' });
  if (ids.has(RUBRIC.overall.id)) out.push({ id: RUBRIC.overall.id, kind: 'overall' });
  for (const it of itemsFor(rec.exercise, 'band')) if (ids.has(it.id)) out.push({ id: it.id, kind: 'band' });
  return out;
}
function adjAnswered(rec, t) { return t.kind === 'overall' ? overallDone(rec.overall) : gradeDone((t.kind === 'band' ? rec.band : rec.items)[t.id]); }
function adjDone(rec) { const ts = adjTargets(rec); return ts.length > 0 && ts.every((t) => adjAnswered(rec, t)); }
function adjNextTarget(rec, ui) {
  if (!answersUnlocked(rec)) return null;
  for (const t of adjTargets(rec)) if (!adjAnswered(rec, t)) return t.kind === 'overall' ? { row: 'overall' } : { row: t.kind === 'band' ? 'band' : 'item', id: t.id };
  if (ui.fixing) return { row: 'fixdone' };
  return null;
}
/* 답 수 한 줄 — 기준표 보기 차례대로 · 목록 파일에 있는 보기만 «보기 이름 표 수»를 « · »로 잇는다(예 «없음 4 · 약간 3») */
function voteText(id, ex, votes) {
  const sp = adjSpec(id, ex); if (!sp) return '';
  const n = new Map((votes || []).map((v) => [v[0], v[1]]));
  return sp.opts.filter((o) => n.has(o.code)).map((o) => `${o.label} ${n.get(o.code)}`).join(' · ');
}
function recDone(rec) {
  if (rec.adj) return adjDone(rec);
  if (!rec.view || !rec.judgeability) return false;
  if (!itemsAsked(rec)) return true;
  return mainDone(rec) && bandDone(rec);
}
/* 다음에 누를 줄 — 위에서부터 차례로(D-1 «다음에 누를 줄이 저절로 도드라진다») */
function nextTarget(rec, ui) {
  if (rec.adj) return adjNextTarget(rec, ui);
  if (!rec.view) return { row: 'view' };
  if (!answersUnlocked(rec)) return null;
  if (!rec.judgeability) return ui.hard ? { row: 'jreason' } : { row: 'judg' };
  if (itemsAsked(rec)) {
    if (ui.screen === 'band') {
      for (const it of itemsFor(rec.exercise, 'band')) if (!gradeDone(rec.band[it.id])) return { row: 'band', id: it.id };
    } else {
      for (const it of itemsFor(rec.exercise, 'main')) if (!gradeDone(rec.items[it.id])) return { row: 'item', id: it.id };
      if (!overallDone(rec.overall)) return { row: 'overall' };
      if (!bandDone(rec)) return { row: 'toband' };
    }
  }
  if (ui.fixing && recDone(rec)) return { row: 'fixdone' };
  return null;
}

/* ------------------------------------------------------------------ 저장소 */
const IDB_NAME = 'rater-tool-v0';
let idbP = null;
function idb() {
  if (!idbP) idbP = new Promise((res, rej) => {
    const q = indexedDB.open(IDB_NAME, 1);
    q.onupgradeneeded = () => q.result.createObjectStore('kv');
    q.onsuccess = () => res(q.result);
    q.onerror = () => rej(q.error);
  });
  return idbP;
}
async function idbGet(k) { const db = await idb(); return new Promise((res, rej) => { const r = db.transaction('kv').objectStore('kv').get(k); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); }
async function idbSet(k, v) { const db = await idb(); return new Promise((res, rej) => { const tx = db.transaction('kv', 'readwrite'); tx.objectStore('kv').put(v, k); tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error); tx.onabort = () => rej(tx.error); }); }

/* 로컬 판 — 폴더 접근 API(FSA) 또는 대체 길(폴더 고르기 입력) */
function fsaSource(dir) {
  async function walk(parts, create) {
    let d = dir;
    for (const p of parts) d = await d.getDirectoryHandle(p, { create });
    return d;
  }
  return {
    kind: 'fsa', name: dir.name, canWrite: true, handle: dir,
    async getFile(path) {
      const parts = path.split('/'); const fname = parts.pop();
      const d = await walk(parts, false);
      return (await d.getFileHandle(fname)).getFile();
    },
    async exists(path) { try { await this.getFile(path); return true; } catch (e) { return false; } },
    async readText(path) { return (await this.getFile(path)).text(); },
    async writeText(path, text) {
      const parts = path.split('/'); const fname = parts.pop();
      const d = await walk(parts, true);
      const fh = await d.getFileHandle(fname, { create: true });
      const w = await fh.createWritable();
      await w.write(text); await w.close();
    },
  };
}
function listSource(fileList) {
  const map = new Map();
  let root = null;
  for (const f of fileList) {
    const rp = (f.webkitRelativePath || f.name).normalize('NFC');
    const parts = rp.split('/');
    if (parts.length > 1) { root = root || parts[0]; parts.shift(); }
    map.set(parts.join('/'), f);
  }
  return {
    kind: 'fallback', name: root || '', canWrite: false,
    async getFile(path) { const f = map.get(path.normalize('NFC')); if (!f) throw new Error('없음: ' + path); return f; },
    async exists(path) { return map.has(path.normalize('NFC')); },
    async readText(path) { return (await this.getFile(path)).text(); },
    async writeText() { throw new Error('이 길에서는 폴더에 쓸 수 없습니다'); },
  };
}
/* 서버 판 — 같은 상대 주소(영상/<번호>.mp4 · 안내/…)를 자기 서버에서 읽는다. 쓰기는 저장 줄(enqueueSave)로만 */
function serverSource() {
  return {
    kind: 'server', name: '서버', canWrite: false,
    async getFile(path) {
      const r = await fetch(encodeURI(path), { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.blob();
    },
    async exists() { return false; },
    async readText(path) { return (await this.getFile(path)).text(); },
    async writeText() { throw new Error('서버 판은 파일을 쓰지 않습니다'); },
  };
}
function download(name, text, type) {
  const blob = new Blob([text], { type: type || 'application/octet-stream' });
  const a = h('a', { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
}

/* ------------------------------------------------------------------ 상태 */
const S = {
  src: null, manifest: null, progress: null, practice: false,
  toolCheck: null, sync: SERVER ? SERVER_SYNC : classifyPath(location.href, null),
  cur: null, player: null, ui: { screen: 'main', hard: false, fixing: false, mainWasDone: false }, ptr: null, defHover: null,
  saveChain: Promise.resolve(), dirty: false,
  activeMs: 0, sessionNoticeShown: false,
  prefetch: null, prev: null, sessionStartDone: null, flashT: null, homeAct: null,
  queue: [], cid: null, qseq: 0, sent: {}, sentBundles: '', sentMeta: '', flushing: false, retryMs: 0, retryT: null, rejected: 0,
  tut: null, muted: lsGet('rater_mute') === '1', audio: null,
  kind: 'real', attempts: {}, allowRestart: false, lastSave: null,
  rev: null, needResync: false, resyncs: 0,
  /* 조정 묶음 — adjData = 서버가 보낸 칸(열린 때만 영상 · 답 수) · adjMode 동안 manifest · progress 는 조정 묶음 하나짜리로 바뀐다(본 판정 것은 main*) */
  adjData: null, adjMode: false, adjProg: null, adjBase: null, adjRev: null, adjEntries: null, adjReboot: false, mainManifest: null, mainProgress: null,
};
function progKey() { return `progress:${S.manifest.package_id}:${S.manifest.rater}`; }
function progPath() { return `결과/진행_${S.manifest.rater}.json`; }
function recKey(vid, ver) { return `${vid}@v${ver}`; }

function setSaveState(cls, text) { const e = $('#savestate'); if (!e) return; e.className = 'savestate ' + cls; e.textContent = text; }
function save() {
  if (!S.progress || S.practice) return Promise.resolve();
  S.progress.save_seq = (S.progress.save_seq || 0) + 1;
  S.progress.saved_at = iso();
  S.dirty = false;
  if (S.src && S.src.kind === 'server') return enqueueSave();
  const snap = clone(S.progress);
  const text = JSON.stringify(snap, null, 1);
  S.saveChain = S.saveChain.then(async () => {
    const where = [];
    let err = null;
    try { await idbSet(progKey(), snap); where.push('브라우저'); } catch (e) { err = e; }
    if (S.src && S.src.canWrite) { try { await S.src.writeText(progPath(), text); where.push('폴더'); } catch (e) { err = e; } }
    if (err && where.length === 0) setSaveState('err', '저장 실패 — 창을 닫지 마세요');
    else setSaveState(err ? 'err' : '', `저장됨${err ? ' (일부 실패)' : ''}`);
  });
  return S.saveChain;
}

/* ---------- 서버 판 저장 줄 — 답 하나마다 보낸다 · 실패하면 이 브라우저에 쌓아 두고 순서대로 다시 보낸다(판정은 막지 않는다 · 추가 요구 2-4) ---------- */
function queueKey() { return `queue:${S.manifest.package_id}:${S.manifest.rater}`; }
function saveLabel() {
  if (S.queue.length) return ['wait', `저장 대기 ${S.queue.length}`];
  if (S.rejected) return ['err', `저장 거부 ${S.rejected} — 연구 담당에게`];
  return ['', '저장됨'];
}
async function persistQueue() { try { await idbSet(queueKey(), S.queue); } catch (e) { /* 브라우저 저장소가 막혀 있으면 메모리에만 둔다 */ } }
function metaOf(p) { return JSON.stringify([p.break_ms_total || 0, p.tutorial_done_at || null, p.tutorial_log || [], S.toolCheck]); }
function rememberSent(p) {
  S.sent = {};
  for (const [k, r] of Object.entries(p.records || {})) S.sent[k] = JSON.stringify(r);
  S.sentBundles = JSON.stringify(p.bundles || {});
  S.sentMeta = metaOf(p);
}
function applyItem(p, it) {
  for (const [k, r] of Object.entries(it.records || {})) p.records[k] = r;
  for (const [b, v] of Object.entries(it.bundles || {})) p.bundles[b] = Object.assign({}, p.bundles[b] || {}, v);
  if (typeof it.break_ms_total === 'number') p.break_ms_total = it.break_ms_total;
  if (it.tutorial_done_at) p.tutorial_done_at = it.tutorial_done_at;
  if (Array.isArray(it.tutorial_log) && it.tutorial_log.length >= (p.tutorial_log || []).length) p.tutorial_log = it.tutorial_log;
}
function enqueueSave() {
  const p = S.progress;
  const recs = {};
  for (const [k, r] of Object.entries(p.records)) { const s = JSON.stringify(r); if (S.sent[k] !== s) { recs[k] = JSON.parse(s); S.sent[k] = s; } }
  const bs = JSON.stringify(p.bundles);
  const meta = metaOf(p);
  if (!Object.keys(recs).length && bs === S.sentBundles && meta === S.sentMeta) return S.saveChain;
  S.sentBundles = bs; S.sentMeta = meta;
  S.qseq += 1;
  /* 조정 묶음의 답은 따로(api/adj/save · 서버의 조정 기록) — 같은 저장 줄 · 같은 멱등 키(cid, seq) · 차례는 그대로 */
  if (S.adjMode) S.queue.push({ adj: true, cid: S.cid, seq: S.qseq, base_rev: S.adjRev, client_at: iso(), save_seq: p.save_seq, records: recs, bundles: JSON.parse(bs), break_ms_total: p.break_ms_total || 0, tool_check: S.toolCheck });
  else S.queue.push({ cid: S.cid, seq: S.qseq, base_rev: S.rev, client_at: iso(), save_seq: p.save_seq, records: recs, bundles: JSON.parse(bs), break_ms_total: p.break_ms_total || 0, tutorial_done_at: p.tutorial_done_at || null, tutorial_log: p.tutorial_log || [], tool_check: S.toolCheck });
  const [c, txt] = saveLabel(); setSaveState(c, txt);
  S.saveChain = S.saveChain.then(persistQueue).then(() => { flushQueue(); });
  return S.saveChain;
}
async function flushQueue() {
  if (S.flushing) return;
  S.flushing = true;
  clearTimeout(S.retryT);
  let stopped = null;
  try {
    while (S.queue.length) {
      const it = S.queue[0];
      let status = 0, r = null;
      try {
        r = await fetch(it.adj ? 'api/adj/save' : 'api/save', { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-Rater-Tool': '1' }, body: JSON.stringify(it) });
        status = r.status;
      } catch (e) { status = 0; }
      if (status === 200) {
        try { const j = await r.json(); if (j && j.t_server) S.lastSave = j.t_server; if (j && typeof j.rev === 'number') { if (it.adj) S.adjRev = j.rev; else S.rev = j.rev; } if (j && j.resync) S.needResync = true; } catch (e) { /* */ }
        S.queue.shift(); await persistQueue(); continue;
      }
      /* 조정 묶음이 닫혔거나(마감 422 «닫힘») 목록이 사라졌다(404 · 409) — 받지 않은 답은 따로 두고 화면을 서버 상태로 다시 연다(막다른 화면 0) */
      if (it.adj && (status === 404 || status === 409 || status === 422)) {
        let why = null; try { why = (await r.json()).why; } catch (e) { /* */ }
        if (status !== 422 || why === '닫힘') S.adjReboot = true;
      }
      if (status === 400 || status === 413 || status === 422 || (it.adj && (status === 404 || status === 409))) { /* 서버가 받지 않는 것은 따로 두고 다음으로(줄이 막히지 않게) */
        S.queue.shift(); S.rejected++;
        try { const k = 'rejected:' + queueKey(); const old = (await idbGet(k)) || []; await idbSet(k, old.concat([it]).slice(-500)); } catch (e) { /* */ }
        await persistQueue(); continue;
      }
      stopped = status; break; /* 0(연결 끊김) · 401/403(링크) · 5xx — 쌓아 두고 다시 */
    }
  } finally { S.flushing = false; }
  const [c, txt] = saveLabel();
  setSaveState(c, stopped === 401 || stopped === 403 ? `저장 대기 ${S.queue.length} — 받은 링크로 다시 들어와 주세요` : txt);
  if (stopped !== null && S.queue.length) {
    S.retryMs = Math.min(15000, Math.max(1000, (S.retryMs || 500) * 2));
    S.retryT = setTimeout(flushQueue, S.retryMs);
  } else S.retryMs = 0;
  if (S.needResync && !S.queue.length) resyncFromServer();
  else if (S.adjReboot && !S.queue.length) { S.adjReboot = false; stopPlayer(); bootServer(); }
}
/* 같은 링크를 다른 창(다른 기기)에서 이어 했으면 — 이 창의 화면을 서버 상태로 맞춘다(추가 요구 15 U-4 · 막다른 화면 0).
   서버는 이 창이 늦게 보낸 답으로 다른 창의 기록을 덮지 않고(기록에만 남김) resync 를 돌려준다 → 한 줄 알림 뒤 서버 상태로 다시 연다. */
function showResyncNote() {
  let n = $('#resync-note');
  if (!n) { n = h('div', { class: 'resync-note', id: 'resync-note', role: 'status' }); document.body.append(n); }
  n.textContent = '다른 창에서 이어 하셨습니다 — 화면을 맞춥니다';
  n.hidden = false;
  clearTimeout(S.resyncT);
  S.resyncT = setTimeout(() => { n.hidden = true; }, 4000);
}
async function resyncFromServer() {
  S.needResync = false;
  if (S.resyncing) return;
  S.resyncing = true;
  S.resyncs += 1;
  showResyncNote();
  try { stopPlayer(); await bootServer(); } finally { S.resyncing = false; }
}
window.addEventListener('online', () => { if (S.queue.length) flushQueue(); });
function newProgress(m) {
  return {
    schema: PROGRESS_SCHEMA, package_id: m.package_id, rater: m.rater,
    tool_version: BUILD.tool_version, rubric_sha256: BUILD.rubric_sha256,
    created_at: iso(), saved_at: null, save_seq: 0, bundles: {}, records: {}, break_ms_total: 0, tutorial_done_at: null,
  };
}

/* ------------------------------------------------------------------ 소리 · 자막(따라 하기 · E) */
const CUES = {};
for (const c of (GUIDE.cues || [])) CUES[c.key] = c;
function cueSeconds(text) { return Math.max(CONFIG.caption_min_s, (text || '').length / CONFIG.caption_chars_per_s); }
function stopVoice() { if (S.audio) { try { S.audio.pause(); } catch (e) { /* */ } S.audio = null; } }
/* 자막은 늘 보이고, 음성 파일이 있으면 그 목소리로 읽는다 — 없거나 소리를 껐으면 자막만(막지 않는다 · E-3) */
/* 따라 하기 상황 1 — 음성은 «다음에 누를 줄»의 종류가 바뀔 때만 그 줄의 음성을 튼다(추가 요구 11 P-1).
   음성이 말하는 줄 = 깜박이는 줄(.tutfree .row.next) — 카메라를 안 누른 채 영상이 끝나도 p02 를 틀지 않는다 · p02 는 영상이 끝나기 전에는 틀지 않는다(잠긴 동안 다음 줄 없음) */
const TUT1_CUE = { view: 'p01', judg: 'p02', jreason: 'p02', item: 'p03', overall: 'p04', toband: 'p05', band: 'p05' };
function tutCueSync() {
  const t = S.tut; if (!t || t.scen !== 1 || !S.cur || S.cur.rec.status !== 'in_progress') return;
  const tg = nextTarget(S.cur.rec, S.ui); if (!tg) return;
  const key = TUT1_CUE[tg.row]; if (!key || t.cue1 === key) return;
  t.cue1 = key; playCue(key); /* 앞 음성이 나오는 중이면 끊고 새 음성 · 자막도 같이 바뀐다(playCue 의 stopVoice) */
}
function playCue(key) {
  if (!S.tut) return Promise.resolve('not_tutorial'); /* 실제 판정 화면에서는 어떤 소리도 내지 않는다(F-5) */
  const c = CUES[key];
  stopVoice();
  const cap = $('#caption');
  if (cap) { cap.hidden = !c; cap.textContent = c ? c.caption : ''; cap.dataset.cue = key; }
  if (S.tut) { S.tut.cue = key; S.tut.cues = (S.tut.cues || []).concat([key]); }
  if (!c) return Promise.resolve('none');
  return new Promise((res) => {
    let done = false;
    const fin = (how) => { if (!done) { done = true; if (S.tut) S.tut.voice = how; res(how); } };
    const est = cueSeconds(c.caption) * 1000;
    if (S.muted || !c.audio) { setTimeout(() => fin('muted_or_none'), est); return; }
    const a = new Audio(CONFIG.voice_dir + c.audio);
    S.audio = a;
    a.addEventListener('ended', () => fin('voice'));
    a.addEventListener('error', () => { if (S.audio === a) S.audio = null; setTimeout(() => fin('no_file'), est); });
    const pr = a.play();
    if (pr && pr.catch) pr.catch(() => setTimeout(() => fin('blocked'), est));
    setTimeout(() => fin('timeout'), est + 25000);
  });
}
function toggleMute() {
  S.muted = !S.muted; lsSet('rater_mute', S.muted ? '1' : '0');
  if (S.muted) stopVoice();
  const b = $('#btn-mute'); if (b) b.textContent = S.muted ? '소리 켜기' : '소리 끄기';
}

/* ------------------------------------------------------------------ 머리 줄 */
function renderHeader(mode) {
  const top = $('#top'); top.textContent = '';
  top.append(h('span', { class: 'brand', text: '영상 판정' }));
  top.classList.toggle('practicing', !!S.tut);
  if (S.tut) {
    /* 따라 하기 띠(F-3) — 한눈에 연습인 줄 알게 · 건너뛰기 · 끝내기 */
    const n = Math.min(7, Math.max(1, S.tut.scen || 1));
    top.append(h('span', { class: 'practice-tag', id: 'practice-tag', text: `연습 ${n} / 7` }));
    if (S.tut.scen < 7) top.append(h('button', { class: 'tbtn', type: 'button', id: 'btn-tutskip', onclick: tutSkip }, '이 상황 건너뛰기 ▶'));
    if (S.tut.scen < 7 && !S.tut.only) top.append(h('button', { class: 'tbtn', type: 'button', id: 'btn-tutend', onclick: tutEndAll }, '연습 끝내기'));
  } else top.append(h('span', { class: 'hpos', id: 'hdr-pos', text: posText() }));
  if (!S.tut && S.kind === 'test') top.append(h('span', { class: 'practice-tag test', id: 'test-tag', text: '연습용 링크' }));
  if (!S.tut && S.adjMode) top.append(h('span', { class: 'practice-tag adj', id: 'adj-tag', text: '조정 묶음' }));
  top.append(h('span', { class: 'spacer' }));
  if (!S.practice && S.progress) {
    const [c, txt] = S.src && S.src.kind === 'server' ? saveLabel() : ['', '저장됨'];
    top.append(h('span', { class: 'savestate ' + c, id: 'savestate', text: txt }));
  }
  if (mode === 'rate' && S.ui && S.ui.fixing && S.cur) {
    /* 고치는 동안 위쪽 같은 자리에 «다음 영상으로 ▶»(I-2 · 문항 칸 맨 아래를 못 봐도 보이게) */
    top.append(h('button', { class: 'tbtn fixnext', type: 'button', id: 'btn-fixnext', disabled: !recDone(S.cur.rec), onclick: () => { noteInput(); finishVideo(true); } }, '다음 영상으로 ▶'));
  } else if (mode === 'rate' || mode === 'end') {
    top.append(h('button', { class: 'tbtn', type: 'button', id: 'btn-fixprev', disabled: !canFixPrev(), onclick: fixPrevious }, '방금 영상 고치기'));
  }
  if (mode === 'rate') top.append(h('button', { class: 'tbtn danger', type: 'button', id: 'btn-flag', disabled: !S.cur || S.cur.rec.status !== 'in_progress', onclick: openFlagDialog }, '얼굴이 보인다'));
  top.append(h('button', { class: 'tbtn', type: 'button', id: 'btn-help', onclick: openHelp }, '도움말'));
  if (S.tut) top.append(h('button', { class: 'tbtn', type: 'button', id: 'btn-mute', onclick: toggleMute }, S.muted ? '소리 켜기' : '소리 끄기')); /* 따라 하기 화면에만(F-5) */
}
function leftInBundle(b) {
  let left = 0;
  for (const vid of b.videos) { const r = S.progress.records[recKey(vid, S.manifest.videos[vid].copy_version)]; if (!r || r.status === 'in_progress') left++; }
  return left;
}
function finishedTotal() { return Object.values(S.progress.records).filter((r) => r.status === 'done' || r.status === 'flagged').length; }
function posText() {
  if (!S.manifest || !S.progress || !S.cur) return '';
  const b = S.manifest.bundles[S.cur.bi];
  const left = leftInBundle(b);
  if (S.sessionStartDone) return `지난번 ${S.sessionStartDone}편까지 · 남은 ${left}편`;
  const dw = Object.values(S.progress.records).filter((r) => r.status === 'done' && r.dwell_ms > 0).map((r) => r.dwell_ms).sort((a, c) => a - c);
  const per = dw.length >= 3 ? dw[Math.floor(dw.length / 2)] : CONFIG.default_seconds_per_video * 1000;
  return `남은 ${left}편 · 약 ${Math.max(1, Math.round((left * per) / 60000))}분`;
}

/* 좁은 화면(휴대전화)은 막는다 — 덮개 하나(C-6) */
function checkNarrow() {
  const narrow = window.innerWidth < CONFIG.block_below_width;
  let ov = $('#narrow');
  if (narrow && !ov) {
    /* 11-15 저사양 점검 제안 1: 노트북 화면 배율 150 % · 브라우저 확대 134 % 이상이면 노트북에서도 여기에 걸린다 — 줄이는 법 한 줄(흐름은 그대로) */
    ov = h('div', { class: 'narrow', id: 'narrow' }, h('div', null, h('h2', { text: 'PC 나 노트북에서 열어 주세요' }), h('p', { text: `화면 폭이 ${CONFIG.block_below_width}px 이상이어야 합니다. 가로로 둔 태블릿도 됩니다.` }), h('p', { id: 'narrow-zoom', text: '노트북인데 이 글이 보이면 Ctrl 키를 누른 채 - 키를 눌러(맥은 ⌘ 키를 누른 채 - 키) 화면을 줄여 주세요. 그래도 보이면 한 번 더 누릅니다.' })));
    document.body.append(ov);
  } else if (!narrow && ov) ov.remove();
}
window.addEventListener('resize', checkNarrow);

/* ------------------------------------------------------------------ 첫 쪽 */
function page(cls) {
  S.cur = null; stopPlayer(); S.homeAct = null;
  const app = $('#app'); app.textContent = ''; app.className = 'page ' + (cls || '');
  return app;
}
function msgBox(id, title, ...kids) { return h('div', { class: 'card msg', id }, h('h1', { text: title }), ...kids); }
/* 운영 주체 한 줄(메인 11-14 요구 8 · [organization name withheld] 창 조건) — 글은 guide/guide_text.json 의 operator_note(화면 글 파일 · 메인이 글만 바꾼다). 비면 줄 자체가 없다.
   시작 화면 · 묶음 끝 · 다 끝남 화면에만(판정 · 따라 하기 화면에는 없다 · 누를 것 0) */
function opNote() { const t = String(GUIDE.operator_note || '').trim(); return t ? h('p', { class: 'opnote', id: 'op-note', text: t }) : null; }
function renderNoLink(msg) {
  S.manifest = null; S.progress = null;
  const app = page(); renderHeader('start');
  app.append(msgBox('nolink', '받은 링크로 들어와 주세요', h('p', { class: 'lead', text: msg || '이 브라우저에 들어온 기록이 없거나 링크가 맞지 않습니다. 받은 메일이나 문자의 링크를 그대로 눌러 주세요.' })));
}
/* 보정 관문 — 서버 판 실제 링크: 세션에 보정 상태가 없거나 꼴이 틀리면 닫힘(pending · 본 판정 닫힘 · fail-closed · GUARD:calib) */
function calibFrom(c) {
  if (!c || typeof c !== 'object' || !CALIB_ROUND1.includes(c.round1)) return { round1: 'pending', main_open: false };
  return { round1: c.round1, main_open: c.main_open === true };
}
/* 서버 판 — 열면 바로 그 평가자의 자료를 받아 이어 할 영상으로 간다(두 번째부터 누를 것 0 · C-1) */
async function bootServer() {
  let r, j;
  try { r = await fetch('api/session', { credentials: 'same-origin', cache: 'no-store', headers: { 'X-Rater-Tool': '1' } }); }
  catch (e) { return renderNoLink('서버에 닿지 못했습니다. 인터넷 연결을 확인하고 이 쪽을 새로 고쳐 주세요.'); }
  if (r.status === 401 || r.status === 403) return renderNoLink();
  if (!r.ok) return renderNoLink(`서버가 답하지 않았습니다(${r.status}). 잠시 뒤 새로 고쳐 주세요.`);
  try { j = await r.json(); } catch (e) { return renderNoLink('서버 답을 읽지 못했습니다. 잠시 뒤 새로 고쳐 주세요.'); }
  const m = j.manifest;
  const bad = findForbiddenKeys(m);
  if (bad.length) return renderNoLink(`묶음 목록에 맹검을 깨는 칸이 ${bad.length}개 있어 열지 않았습니다. 연구 담당에게 알려 주세요.`);
  const errs = validateManifest(m);
  if (errs.length) return renderNoLink('묶음 목록이 올바르지 않습니다: ' + errs.slice(0, 3).join(' · '));
  if (m.rubric_sha256 !== BUILD.rubric_sha256 && CONFIG.block_on_rubric_mismatch) return renderNoLink('기준표 지문이 이 도구와 맞지 않아 열지 않았습니다. 연구 담당에게 알려 주세요.');
  const sNow = Date.parse(j.server_now);
  CLOCK_OFFSET = isNaN(sNow) ? 0 : sNow - Date.now();
  S.src = serverSource(); S.manifest = m; S.practice = false; S.sync = SERVER_SYNC;
  S.kind = j.kind === 'test' ? 'test' : 'real'; IGNORE_DATES = S.kind === 'test';
  CALIB = S.kind === 'test' ? null : calibFrom(j.calib); /* 보정 관문 — 다시 불러오면(새로 고침 · 화면 맞춤) 서버의 지금 값으로 바뀐다 */
  S.attempts = j.attempts || {}; S.allowRestart = !!j.allow_restart;
  S.rev = typeof j.rev === 'number' ? j.rev : null;
  S.toolCheck = { expected: m.tool_sha256 || null, measured: null, match: null, note: '' };
  try {
    const tr = await fetch('./', { credentials: 'same-origin', cache: 'no-store' });
    S.toolCheck.measured = await sha256Hex(await tr.arrayBuffer());
    S.toolCheck.match = S.toolCheck.measured === S.toolCheck.expected;
  } catch (e) { S.toolCheck.note = '서버의 도구 파일을 재다가 오류'; }
  if (S.toolCheck.match === false && CONFIG.block_on_tool_hash_mismatch) return renderNoLink('도구 지문이 맞지 않습니다.');
  const ok = (p) => p && p.schema === PROGRESS_SCHEMA && p.package_id === m.package_id && p.rater === m.rater;
  const base = ok(j.progress) ? j.progress : newProgress(m);
  const p = clone(base);
  let pending = [];
  try { pending = (await idbGet(`queue:${m.package_id}:${m.rater}`)) || []; } catch (e) { pending = []; }
  let q = S.queue.length ? S.queue : pending; /* 지난번에 보내지 못한 답을 서버 상태 위에 얹고 이어서 보낸다 */
  /* 그 사이 새 회차가 열렸으면 앞 회차의 답은 얹지 않는다(서버도 받지 않는다 · G-3) */
  const attOf = (r) => S.attempts[r.bundle] || 1;
  /* 조정 묶음의 답(it.adj)은 본 판정 진행에 얹지 않는다 — 조정 기록 위에만(adjSetup) */
  q = q.map((it) => it.adj ? it : Object.assign({}, it, { records: Object.fromEntries(Object.entries(it.records || {}).filter(([, r]) => (r.attempt || 1) === attOf(r))) }));
  for (const it of q) if (!it.adj) applyItem(p, it);
  S.queue = q;
  S.cid = Array.from(crypto.getRandomValues(new Uint8Array(16))).map((b) => b.toString(16).padStart(2, '0')).join('');
  S.qseq = 0;
  S.progress = p;
  rememberSent(base);
  if (S.adjMode) S.prev = null; /* 조정 기록 키는 본 판정 키와 꼴이 같다 — 조정 묶음에서 다시 열면 «방금 영상» 짝을 잊는다 */
  S.mainManifest = m; S.mainProgress = p;
  adjSetup(j.adjudication, m, q.filter((it) => it.adj));
  if (S.queue.length) flushQueue();
  enterFlow();
}
/* ---------- 조정 묶음 — 서버가 보낸 칸(본 판정 · 재판정을 모두 낸 뒤에만 온다 · GUARD:adj-gate 는 서버)을 받아 둔다.
   열린 때만 영상 · 물음 · 답 수가 있다. 꼴이 틀리면 열지 않는다(실패하면 닫음 — «연구 담당에게») */
function adjSetup(A, m, pendingAdj) {
  S.adjMode = false; S.adjData = null; S.adjProg = null; S.adjBase = null; S.adjRev = null; S.adjEntries = null;
  if (!A || typeof A !== 'object') return;
  if (A.state !== 'open') { S.adjData = { state: String(A.state || 'bad'), close_at: A.close_at || null }; return; }
  const bad = findForbiddenKeys(A).length > 0 || !Array.isArray(A.videos) || !A.videos.length || A.videos.some((e) => {
    const meta = e && m.videos[e.video];
    return !meta || meta.copy_version !== e.copy_version || !Array.isArray(e.items) || !e.items.length
      || e.items.some((x) => !x || !adjSpec(x.item, meta.exercise) || !Array.isArray(x.votes) || !x.votes.length || !voteText(x.item, meta.exercise, x.votes));
  });
  if (bad) { S.adjData = { state: 'bad' }; return; }
  S.adjData = A;
  S.adjEntries = {};
  for (const e of A.videos) S.adjEntries[e.video] = e;
  const okp = (p) => p && p.schema === ADJ_PROGRESS_SCHEMA && p.package_id === m.package_id && p.rater === m.rater;
  const base = okp(A.progress) ? A.progress : { schema: ADJ_PROGRESS_SCHEMA, package_id: m.package_id, rater: m.rater, tool_version: BUILD.tool_version, rubric_sha256: BUILD.rubric_sha256,
    created_at: iso(), saved_at: null, save_seq: 0, bundles: {}, records: {}, break_ms_total: 0 };
  const p = clone(base);
  for (const it of pendingAdj || []) applyItem(p, it); /* 지난번에 보내지 못한 조정 답 */
  S.adjBase = base; S.adjProg = p;
  S.adjRev = typeof A.rev === 'number' ? A.rev : null;
}
/* 마지막 묶음을 낸 저장이 서버에 닿은 뒤 — 조정 묶음이 열렸는지 묻는다(줄이 비지 않으면 묻지 않는다 · 다음에 링크를 열면 서버가 알려 준다) */
async function adjFetch() {
  for (let k = 0; k < 40 && (S.queue.length || S.flushing); k++) await new Promise((res) => setTimeout(res, 150));
  if (S.queue.length) return null;
  let j = null;
  try { const r = await fetch('api/adj', { credentials: 'same-origin', cache: 'no-store', headers: { 'X-Rater-Tool': '1' } }); if (r.ok) j = await r.json(); } catch (e) { j = null; }
  if (!j || !j.ok) return null;
  adjSetup(j.adjudication, S.mainManifest || S.manifest, []);
  return S.adjData;
}
/* 조정 묶음으로 — 묶음 하나(«조정 묶음»)짜리 manifest · 진행은 조정 기록. 처음이면 안내 화면, 이어 하면 곧바로 이어 할 영상 */
function adjEnter() {
  if (S.adjMode || !S.adjData || S.adjData.state !== 'open' || !S.adjProg) return false;
  const mm = S.mainManifest || S.manifest;
  S.manifest = Object.assign({}, mm, { bundles: [{ id: ADJ_BUNDLE, title: '조정 묶음', videos: S.adjData.videos.map((e) => e.video) }] });
  S.progress = S.adjProg;
  S.adjMode = true; S.prev = null;
  rememberSent(S.adjBase);
  S.progress.opened = (S.progress.opened || []).concat([iso()]).slice(-200);
  const fin = finishedTotal();
  S.sessionStartDone = fin > 0 ? fin : null;
  if (!Object.keys(S.progress.records).length) renderAdjIntro();
  else goToWork();
  return true;
}
function renderAdjIntro() {
  const app = page('start adjintro'); renderHeader('start');   /* adjintro — 낮은 창에서 이 화면만 여백을 줄인다(style.css «조정 안내» · 글은 그대로) */
  const n = S.manifest.bundles[0].videos.length;
  const go = h('button', { class: 'btn primary huge', id: 'btn-adjstart', type: 'button', onclick: () => goToWork() }, '시작');
  const crit = criteriaLink('btn-criteria');
  const close = S.adjData && S.adjData.close_at ? Date.parse(S.adjData.close_at) : NaN;
  /* 글은 평가자 글 08(서면 조정 안내)의 평가자 칸과 같은 뜻 · 같은 말(메인이 08 을 고치면 이 글도 같이) */
  app.append(msgBox('adj-intro', '조정 묶음 — 판정이 갈린 영상 다시 보기',
    h('p', { class: 'lead', id: 'adj-lead', text: `평가자들의 답이 고르게 갈린 영상 ${n}편을 한 번 더 판정해 주세요. 영상마다 몇 개 물음만 다시 묻습니다.` }),
    h('p', { id: 'adj-how', text: '물음마다 모든 평가자의 답 수(이름 없이 — 예: «없음 4 · 약간 3»)가 보이고, 그 문항의 정의는 본 판정처럼 물음 칸 아래에 보입니다. 그것을 보시고 선생님의 판단으로 다시 답해 주세요. 처음 답과 같아도 됩니다.' }),
    h('p', { id: 'adj-rule', text: '다른 평가자나 저자와 상의하지 않습니다. 답 수는 참고일 뿐 많은 쪽을 따르라는 뜻이 아닙니다.' }),
    h('p', { class: 'muted', id: 'adj-keep', text: '처음 답은 그대로 남습니다. 다시 하신 답은 따로 기록됩니다. 얼굴이 보이면 이때도 «얼굴이 보인다»를 눌러 주세요.' }),
    isNaN(close) ? null : h('p', { class: 'muted', id: 'adj-close', text: `마감 ${seoulTime(S.adjData.close_at)} — 그때까지 같은 링크로 이어 하실 수 있습니다.` }),
    crit ? h('p', { class: 'muted critline', id: 'criteria-note' }, '판정 기준 글을 다시 읽으실 수 있습니다(새 창에서 열립니다). ', crit) : null,
    go, opNote()));
  S.homeAct = go;
}
/* 로컬 판 첫 쪽 — 폴더 고르기(예비 길 · C-4) */
async function renderStartLocal(msg) {
  const app = page('start'); renderHeader('start');
  if (msg) app.append(h('div', { class: 'banner danger', id: 'start-error' }, msg));
  const fsaOk = typeof window.showDirectoryPicker === 'function';
  let last = null;
  try { last = await idbGet('lastdir'); } catch (e) { last = null; }
  const acts = h('div', { class: 'gactions' });
  if (fsaOk && last && last.handle) acts.append(h('button', { class: 'btn primary big', id: 'btn-resume', type: 'button', onclick: () => resumeFSA(last.handle) }, `이어서 하기 (${last.handle.name})`));
  if (fsaOk) acts.append(h('button', { class: `btn ${last && last.handle ? '' : 'primary'} big`, id: 'btn-pick', type: 'button', onclick: pickFSA }, '받은 묶음 폴더 고르기'));
  const fb = h('details', { class: 'fallback', id: 'fallback', open: !fsaOk },
    h('summary', { text: '폴더 고르기가 안 될 때' }),
    h('p', { class: 'small', text: '같은 묶음 폴더를 아래에서 고릅니다. 답은 브라우저 안에 자동 저장되고 결과는 내려받기 파일로 나옵니다. Chrome 이 «업로드» 확인 창을 띄울 수 있지만 파일은 이 컴퓨터 밖으로 나가지 않습니다.' }),
    h('input', { type: 'file', id: 'inp-folder', webkitdirectory: true, multiple: true, onchange: (e) => { if (e.target.files.length) openPackage(listSource(e.target.files)); } }));
  app.append(msgBox('local-start', '받은 묶음 폴더를 골라 주세요',
    h('p', { class: 'muted', text: '이 도구는 이 컴퓨터의 브라우저에서만 돌고 인터넷으로 아무것도 보내지 않습니다.' }), acts, fb, syncBanner()));
}
function syncBanner() {
  const s = S.sync;
  if (s.status === 'server') return null;
  if (s.status === 'ok') return h('div', { class: 'banner info small', id: 'sync-banner', 'data-status': 'ok' }, '묶음은 동기화되지 않는 폴더에 풀고, 끝나면 그 폴더째 지웁니다.');
  return h('div', { class: 'banner warn small', id: 'sync-banner', 'data-status': s.status },
    h('b', { text: '동기화 폴더 경고 — ' }), s.reason, '. 영상 사본이 클라우드로 올라갈 수 있으니 동기화되지 않는 폴더로 옮겨 여는 것을 권합니다(판정은 그대로 됩니다).');
}
async function pickFSA() {
  let dir;
  try { dir = await window.showDirectoryPicker({ mode: 'readwrite', id: 'rater-pkg' }); }
  catch (e) { if (e && e.name === 'AbortError') return; return renderStartLocal('폴더를 열지 못했습니다(' + (e && e.name) + '). «폴더 고르기가 안 될 때»를 써 주세요.'); }
  openPackage(fsaSource(dir));
}
async function resumeFSA(handle) {
  try {
    let p = await handle.queryPermission({ mode: 'readwrite' });
    if (p !== 'granted') p = await handle.requestPermission({ mode: 'readwrite' });
    if (p !== 'granted') return renderStartLocal('폴더 사용을 허락하지 않아 열지 못했습니다. 다시 골라 주세요.');
    openPackage(fsaSource(handle));
  } catch (e) { renderStartLocal('지난번 폴더를 열지 못했습니다(' + (e && e.name) + '). 다시 골라 주세요.'); }
}
function validateManifest(m) {
  const errs = [];
  if (!m || m.schema !== MANIFEST_SCHEMA) errs.push('manifest 판이 맞지 않습니다');
  if (!m.rater || !/^[A-Za-z0-9_-]{1,16}$/.test(m.rater)) errs.push('평가자 기호가 없습니다');
  if (!m.package_id) errs.push('묶음 번호가 없습니다');
  if (!Array.isArray(m.bundles) || !m.bundles.length) errs.push('묶음 목록이 없습니다');
  if (!m.videos || typeof m.videos !== 'object') errs.push('영상 목록이 없습니다');
  else for (const b of m.bundles || []) for (const v of b.videos || []) {
    const meta = m.videos[v];
    if (!meta) { errs.push('목록에 없는 영상 ' + v); continue; }
    if (!(meta.fps > 0)) errs.push('fps 없음 ' + v);
    if (!meta.file) errs.push('파일 없음 ' + v);
    if (meta.exercise !== 'arm' && meta.exercise !== 'knee') errs.push('운동 없음 ' + v);
  }
  return errs;
}
async function openPackage(src) {
  let m;
  try { m = JSON.parse(await src.readText('manifest.json')); }
  catch (e) { return renderStartLocal('고른 폴더에서 manifest.json 을 읽지 못했습니다. 받은 묶음 폴더를 그대로 골라 주세요.'); }
  const bad = findForbiddenKeys(m);
  if (bad.length) return renderStartLocal(`manifest 에 맹검을 깨는 칸이 ${bad.length}개 있어 열지 않았습니다. 연구 담당에게 알려 주세요.`);
  const errs = validateManifest(m);
  if (errs.length) return renderStartLocal('manifest 가 올바르지 않습니다: ' + errs.slice(0, 3).join(' · '));
  if (m.rubric_sha256 !== BUILD.rubric_sha256 && CONFIG.block_on_rubric_mismatch) {
    return renderStartLocal('기준표 지문이 이 도구와 맞지 않아 열지 않았습니다(도구와 묶음의 판이 다릅니다). 연구 담당에게 알려 주세요.');
  }
  S.src = src; S.manifest = m; S.practice = false;
  S.sync = classifyPath(location.href, src.name);
  S.toolCheck = { expected: m.tool_sha256 || null, measured: null, match: null, note: '' };
  try {
    if (m.tool_file && await src.exists(m.tool_file)) {
      S.toolCheck.measured = await sha256Hex(await (await src.getFile(m.tool_file)).arrayBuffer());
      S.toolCheck.match = S.toolCheck.measured === S.toolCheck.expected;
    } else S.toolCheck.note = '폴더에서 도구 파일을 찾지 못해 재지 못함';
  } catch (e) { S.toolCheck.note = '도구 파일을 재다가 오류'; }
  if (S.toolCheck.match === false && CONFIG.block_on_tool_hash_mismatch) return renderStartLocal('도구 지문이 맞지 않습니다.');
  let pIdb = null, pDir = null;
  try { pIdb = await idbGet(`progress:${m.package_id}:${m.rater}`); } catch (e) { pIdb = null; }
  try { if (await src.exists(`결과/진행_${m.rater}.json`)) pDir = JSON.parse(await src.readText(`결과/진행_${m.rater}.json`)); } catch (e) { pDir = null; }
  const ok = (p) => p && p.schema === PROGRESS_SCHEMA && p.package_id === m.package_id && p.rater === m.rater;
  let p = null;
  if (ok(pIdb) && ok(pDir)) p = (pDir.save_seq >= pIdb.save_seq) ? pDir : pIdb;
  else p = ok(pDir) ? pDir : (ok(pIdb) ? pIdb : null);
  S.progress = p || newProgress(m);
  if (src.kind === 'fsa') { try { await idbSet('lastdir', { handle: src.handle, package_id: m.package_id, rater: m.rater }); } catch (e) { /* */ } }
  enterFlow();
}

/* ------------------------------------------------------------------ 흐름: 처음이면 인사 + 따라 하기 · 아니면 곧바로 이어 할 영상 */
function enterFlow() {
  S.progress.opened = (S.progress.opened || []).concat([iso()]).slice(-200);
  const fin = finishedTotal();
  S.sessionStartDone = fin > 0 ? fin : null;
  if (CONFIG.tutorial_first_time && !S.progress.tutorial_done_at && fin === 0) { pfFirst(); return renderGreeting(); } /* 시작 화면 · 따라 하기 동안 첫 실제 영상을 받아 둔다(추가 요구 15 Y-1) */
  goToWork();
}
/* 판정 기준 글(12) — 서버 판 · 묶음에 글이 있을 때만(동의한 뒤에만 서버가 내준다 · 새 창 · 11-15 교수님 결정 «시작전» 동의) */
function criteriaLink(id) {
  return SERVER && S.manifest && S.manifest.criteria ? h('a', { class: 'btn', id, href: '판정기준', target: '_blank', rel: 'noopener' }, '판정 기준 글 읽기') : null;
}
function renderGreeting() {
  const app = page('start'); renderHeader('start');
  const go = h('button', { class: 'btn primary huge', id: 'btn-start', type: 'button', onclick: () => startTutorial(false) }, '시작');
  const crit = criteriaLink('btn-criteria');
  app.append(msgBox('greeting', '안녕하세요',
    h('p', { class: 'lead', text: '영상을 끝까지 한 번 보시고, 오른쪽 물음을 위에서부터 차례로 누르시면 됩니다.' }),
    crit ? h('p', { class: 'muted critline', id: 'criteria-note' }, '판정하기 전에 판정 기준 글을 한 번 읽어 주세요(새 창에서 열립니다). ', crit) : null,
    h('p', { class: 'muted', text: '«시작»을 누르면 연습 영상 하나로 같이 해 봅니다(1분 남짓 · 소리가 납니다).' }), go, opNote()));
  S.homeAct = go;
}
/* 지금 할 묶음 — 평가자에게 묶음 목록은 없다. «지금 할 영상 N편»만(C-2) */
function workState() {
  const m = S.manifest, now = nowMs();
  for (let i = 0; i < m.bundles.length; i++) {
    const g = bundleGate(m.bundles, i, S.progress.bundles, now);
    if (g.state === 'done' || g.state === 'skipped') continue; /* skipped = 1바퀴 통과로 쓰지 않는 2바퀴 — 끝낸 묶음처럼 건너뛴다(GUARD:calib) */
    if (g.state === 'open') return { bi: i, gate: g };
    return { bi: null, wait: { idx: i, gate: g } };
  }
  return { bi: null, all: true };
}
function goToWork() {
  stopVoice();
  const w = workState();
  /* 본 판정 · 재판정을 모두 냈고 조정 묶음이 열려 있으면 그리로(서버가 마지막 묶음을 받은 뒤에만 열린다 · 4-9) */
  if (w.bi === null && w.all && !S.adjMode && S.adjData && S.adjData.state === 'open' && adjEnter()) return;
  if (w.bi === null) return renderFinished(w);
  const b = S.manifest.bundles[w.bi];
  const i = nextVideoIdx(b);
  if (i < 0) return renderBundleEnd(w.bi);
  showVideo(w.bi, i);
}
function nextVideoIdx(b) {
  for (let i = 0; i < b.videos.length; i++) {
    const vid = b.videos[i];
    const r = S.progress.records[recKey(vid, S.manifest.videos[vid].copy_version)];
    if (!r || r.status === 'in_progress') return i;
  }
  return -1;
}
/* 보정 관문 기다림(wait_calib · wait_main — 11-15 검수 H3 · 평가자 글 02 16–17행 · 07 §3) — «재판정» · 다른 평가자의 답 · 통과 문턱 수치 · «통과 · 미달»은 넣지 않는다 */
const CALIB_WAIT_TEXT = '연습 묶음을 마쳤습니다. 창을 닫으셔도 됩니다. 모든 분이 마치면 연구 담당이 결과를 메일로 보내 드리고, 그 뒤 같은 링크에서 다음 묶음이 열립니다.';
function renderFinished(w, extra) {
  const app = page(); renderHeader('done');
  let text;
  const adjSt = !S.adjMode && S.adjData ? S.adjData.state : null; /* 조정 묶음이 닫혔거나(마감) 목록이 맞지 않을 때만 다른 글 */
  if (w.all && adjSt === 'closed') text = '조정 묶음의 기간이 지났습니다. 고맙습니다. 연구 담당이 따로 연락드립니다.';
  else if (w.all && adjSt === 'bad') text = '조정 묶음을 지금 열 수 없습니다. 연구 담당에게 알려 주세요.';
  else if (w.all) text = '모두 끝났습니다. 고맙습니다. 창을 닫으셔도 됩니다.';
  /* 남은 묶음(재판정)도 «남은 묶음»으로만 — «재판정» · «다시 보는 영상» · 앞 판정 값은 어디에도 없다(4-8 · 추가 요구 18 Z-2 · 글은 초안) */
  else if (w.wait && w.wait.gate.state === 'not_yet') text = `끝났습니다. 창을 닫으셔도 됩니다. 남은 묶음이 ${koDateTime(w.wait.gate.opens)}에 같은 링크에서 열립니다.`;
  else if (w.wait && w.wait.gate.state === 'closed') text = '지금 열린 묶음이 없습니다(기간이 지났습니다). 연구 담당이 따로 연락드립니다.';
  else if (w.wait && (w.wait.gate.state === 'wait_calib' || w.wait.gate.state === 'wait_main')) text = CALIB_WAIT_TEXT;
  else text = '지금 할 영상이 없습니다. 연구 담당이 따로 연락드립니다.';
  const title = extra ? (S.src && S.src.kind === 'server' ? '모두 저장되었습니다 ✓' : '이 묶음을 마쳤습니다') : '지금 할 영상이 없습니다';
  app.append(msgBox('finished', title, h('p', { class: 'lead', id: 'finished-text', text }), extra || null, opNote()));
}

/* ------------------------------------------------------------------ 영상 판정 화면 */
function getRec(bi, i) {
  const b = S.manifest.bundles[bi];
  const vid = b.videos[i];
  const meta = S.manifest.videos[vid];
  const k = recKey(vid, meta.copy_version);
  let r = S.progress.records[k];
  if (!r && S.adjMode) r = S.progress.records[k] = adjNewRec(b, i, vid, meta);
  if (r && S.adjMode && S.adjEntries && S.adjEntries[vid]) r.targets = S.adjEntries[vid].items.map((x) => x.item); /* 물을 것은 지금 목록에서 */
  if (!r) {
    r = S.progress.records[k] = {
      video_id: vid, copy_version: meta.copy_version, bundle: b.id, attempt: S.attempts[b.id] || 1, seq: i + 1, exercise: meta.exercise,
      status: 'in_progress', step: 'main',
      view: null, judgeability: null, items: {}, overall: null, band: {},
      items_asked: null, face_flag: false, face_flag_at: null, flag_file: null,
      started_at: iso(), finished_at: null, dwell_ms: 0, break_ms: 0,
      full_plays_started: 0, full_plays_completed: 0, watched_full: false, frame_moves: 0, opens: 0, edits: [],
    };
  }
  r.opens = (r.opens || 0) + 1;
  return r;
}
/* 조정 기록 한 편 — 본 판정 기록과 같은 꼴(재생 · 머문 시간 · 고친 기록) · 카메라 · 판정 가능 칸은 비어 있다 · 회차 없음 */
function adjNewRec(b, i, vid, meta) {
  return {
    video_id: vid, copy_version: meta.copy_version, bundle: b.id, adj: true, seq: i + 1, exercise: meta.exercise,
    targets: ((S.adjEntries || {})[vid] || { items: [] }).items.map((x) => x.item),
    status: 'in_progress', step: 'main', view: null, judgeability: null, items: {}, overall: null, band: {},
    face_flag: false, face_flag_at: null, flag_file: null, started_at: iso(), finished_at: null, dwell_ms: 0, break_ms: 0,
    full_plays_started: 0, full_plays_completed: 0, watched_full: false, frame_moves: 0, opens: 0, edits: [],
  };
}
function practiceRec(vid, meta, preset) {
  return Object.assign({ video_id: vid, copy_version: 1, bundle: 'practice', seq: 1, exercise: meta.exercise, status: 'in_progress', step: 'main', view: null, judgeability: null, items: {}, overall: null, band: {}, dwell_ms: 0, break_ms: 0, full_plays_started: 0, full_plays_completed: 0, watched_full: false, frame_moves: 0, opens: 0, edits: [] }, clone(preset || {}));
}
/* ---------- 미리 받기(A-4 · 추가 요구 15 Y) — 통째로 받아 둔 사본(blob)으로 새 영상이 바로 뜨게.
   ① 첫 실제 영상은 시작 화면 · 따라 하기 동안 받는다 ② 판정 중에는 두 편 앞까지(한 번에 하나씩 차례로 — 다음 편이 먼저 오게)
   ③ 지금 영상을 흘려 받는 중이면 다 받을 때까지 미리 받기를 미룬다(회선을 나눠 지금 영상이 끊기지 않게)
   ④ 받는 중인 영상을 열면 그 받기는 끊고 흘려 받는다(두 번 받지 않게) · 메모리는 미리 받은 두 편 + 보는 영상만 */
const PF_MAX = 2;
S.pf = []; S.pfWant = []; S.pfFail = {};
function pfFind(file) { return S.pf.find((e) => e.file === file); }
function pfDrop(e) {
  if (e.ctrl && !e.done) { try { e.ctrl.abort(); } catch (x) { /* */ } }
  if (e.url) URL.revokeObjectURL(e.url);
  S.pf = S.pf.filter((x) => x !== e);
}
function pfStart(file) {
  if (!S.src || pfFind(file)) return;
  const e = { file, url: null, ctrl: null, t0: performance.now(), ms: null, done: false, bytes: 0 };
  S.pf.push(e);
  let pr;
  if (S.src.kind === 'server') {
    e.ctrl = new AbortController();
    pr = fetch(encodeURI(file), { credentials: 'same-origin', cache: 'no-store', signal: e.ctrl.signal }).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); });
  } else pr = S.src.getFile(file);
  pr.then((b) => {
    if (!S.pf.includes(e)) return;
    e.url = URL.createObjectURL(b); e.done = true; e.bytes = b.size; e.ms = Math.round(performance.now() - e.t0);
    pfPump();
  }).catch(() => {
    if (!S.pf.includes(e)) return; /* 끊은 받기 */
    S.pf = S.pf.filter((x) => x !== e);
    S.pfFail[file] = (S.pfFail[file] || 0) + 1;
    if (S.pfFail[file] < 3) setTimeout(pfPump, 2000); else pfPump();
  });
}
/* 받을 차례 — 받는 중인 것이 없을 때만 하나 시작한다 */
function pfPump() {
  if (S.pf.some((e) => !e.done)) return;
  if (S.player && !S.practice && S.player.streaming && !S.player.buffered) return;
  const f = S.pfWant.find((x) => !pfFind(x) && (S.pfFail[x] || 0) < 3);
  if (f) pfStart(f);
}
function pfFiles(bi, i, n) {
  const b = S.manifest.bundles[bi], out = [];
  for (let k = i; k < b.videos.length && out.length < n; k++) {
    const r = S.progress.records[recKey(b.videos[k], S.manifest.videos[b.videos[k]].copy_version)];
    if (!r || r.status === 'in_progress') out.push(S.manifest.videos[b.videos[k]].file);
  }
  return out;
}
/* 시작 화면 · 따라 하기 동안 — 따라 하기 뒤에 열 실제 영상을 미리 받는다(①) */
function pfFirst(ret) {
  if (!S.manifest || !S.progress || !S.src || S.src.kind !== 'server') return;
  let want = [];
  if (ret) want = [S.manifest.videos[S.manifest.bundles[ret.bi].videos[ret.i]].file];
  else { const w = workState(); if (w.bi !== null) { const i = nextVideoIdx(S.manifest.bundles[w.bi]); if (i >= 0) want = pfFiles(w.bi, i, 1); } }
  S.pfWant = want;
  for (const e of S.pf.slice()) if (!want.includes(e.file)) pfDrop(e);
  pfPump();
}
async function videoUrl(meta, net) {
  net = net || {};
  if (S.practice) { net.how = 'practice'; return encodeURI(meta.file); }
  const e = pfFind(meta.file);
  if (e && e.done) { S.pf = S.pf.filter((x) => x !== e); net.how = 'prefetch'; net.fetch_ms = e.ms; return e.url; }
  if (e) pfDrop(e);
  if (S.src.kind === 'server') { net.how = 'stream'; return encodeURI(meta.file); } /* 미리 받지 못한 영상은 Range 로 흘려 받는다 */
  net.how = 'file';
  return URL.createObjectURL(await S.src.getFile(meta.file));
}
/* 다음 두 편을 미리 받는다(②) — 받아 둔 것 가운데 이제 쓰지 않을 것은 버린다 */
function prefetchNext() {
  if (S.practice || !S.cur) return;
  const want = pfFiles(S.cur.bi, S.cur.i + 1, PF_MAX);
  S.pfWant = want;
  for (const e of S.pf.slice()) if (!want.includes(e.file)) pfDrop(e);
  pfPump();
}
/* 받는 중이라 멈추면 «불러오는 중…»(0.5초 넘을 때만 · 깜박이지 않음) · 받기 실패면 «다시 시도»(③ · 막다른 화면 0) */
function netRec() {
  const r = S.cur && S.cur.rec;
  if (!r || S.practice) return null;
  if (!r.net) r.net = { how: null, fetch_ms: null, load_ms: null, start_wait_ms: null, stalls: 0, stall_ms: 0, errors: 0, retries: 0 };
  return r.net;
}
function setLoading(on) {
  const p = S.player; if (!p) return;
  clearTimeout(p.loadingT);
  const el = $('#vloading');
  if (!on) { if (el) el.hidden = true; return; }
  p.loadingT = setTimeout(() => { const x = $('#vloading'); if (x && S.player === p && p.waitingSince) x.hidden = false; }, 500);
}
function showLoadFail() {
  const p = S.player; if (!p) return;
  p.failed = true;
  p.waitingSince = null; setLoading(false);
  const n = netRec(); if (n) { n.errors = (n.errors || 0) + 1; S.dirty = true; }
  const el = $('#vfail'); if (el) el.hidden = false;
  updateControls();
}
function retryVideo() {
  const p = S.player; if (!p || !S.cur) return;
  const n = netRec(); if (n) { n.retries = (n.retries || 0) + 1; S.dirty = true; }
  const el = $('#vfail'); if (el) el.hidden = true;
  p.failed = false;
  /* 화면째 다시 연다 — 답 · 재생 횟수 · 고치는 중은 기록에 있으므로 그대로 이어진다 */
  showVideo(S.cur.bi, S.cur.i, { fixing: S.cur.fixing });
}
function showVideo(bi, i, opt) {
  opt = opt || {};
  stopPlayer();
  clearTimeout(S.flashT);
  const b = S.practice ? S.practiceBundle : S.manifest.bundles[bi];
  const vid = b.videos[i];
  const meta = S.practice ? S.practiceVideos[vid] : S.manifest.videos[vid];
  const rec = S.practice ? practiceRec(vid, meta, opt.preset) : getRec(bi, i);
  /* 고치는 중은 기록에 남겨 다시 열어도 그대로(I-3) · 다 답한 채 열린 기록은 어떤 길로 왔든 «다음 영상으로 ▶»(I-1) GUARD:fixreopen */
  const fixing = !!opt.fixing || (!S.practice && rec.status === 'in_progress' && (!!rec.fixing || recDone(rec)));
  S.cur = { bi, i, vid, meta, rec, b, openedAt: performance.now(), touched: false, fixing };
  S.ui = { screen: 'main', hard: !!(rec.judgeability && rec.judgeability !== 'ok'), fixing, mainWasDone: rec.judgeability === 'ok' && mainDone(rec), justOverall: false };
  S.homeAct = null;
  save();
  const app = $('#app'); app.textContent = ''; app.className = 'rating' + (S.tut && S.tut.scen >= 2 ? ' tutguided' : '') + (S.tut && S.tut.scen < 2 ? ' tutfree' : '') + (S.adjMode && !S.practice ? ' adjmode' : '');
  renderHeader('rate');
  const video = h('video', { id: 'vid', muted: true, playsinline: true, preload: 'auto', disablepictureinpicture: true, disableremoteplayback: true, controlslist: 'nodownload nofullscreen noremoteplayback noplaybackrate', oncontextmenu: (e) => e.preventDefault() });
  video.muted = true;
  const stage = h('section', { class: 'stage', id: 'stage' },
    h('div', { class: 'vidbox' }, video, h('div', { class: 'veil', id: 'veil', hidden: true }, '신고한 영상입니다 — 화면을 가렸습니다.'), h('div', { class: 'flash', id: 'flash', hidden: true }),
      /* 따라 하기 · 연습의 예시는 코드로 그린 막대 사람(추가 요구 16 V-3) — 영상 안에 글자를 굽지 않고 DOM 글로 · 실제 판정 화면에는 없다 */
      S.practice ? h('div', { class: 'practice-note', id: 'practice-note' }, '연습용 그림 — 실제 영상이 아닙니다') : null,
      /* 받는 중이라 멈췄을 때 · 받기 실패(추가 요구 15 Y-3) — 영상 칸 안에만 뜬다(판정 줄을 가리지 않는다) */
      h('div', { class: 'vloading', id: 'vloading', role: 'status', hidden: true }, '불러오는 중…'),
      h('div', { class: 'vfail', id: 'vfail', role: 'alert', hidden: true }, h('span', { text: '영상을 불러오지 못했습니다' }),
        h('button', { class: 'btn primary', type: 'button', id: 'btn-vretry', onclick: (e) => { e.currentTarget.blur(); retryVideo(); } }, '다시 시도'))),
    h('div', { class: `ctrl ${LOOP ? 'loop' : ''}` },
      LOOP ? null : h('button', { class: 'cbtn wide', type: 'button', id: 'btn-full' }, '▶ 다시 보기'),
      h('button', { class: `cbtn ${LOOP ? 'wide' : ''}`, type: 'button', id: 'btn-pause', disabled: true }, LOOP ? '❚❚ 멈춤' : '⏸ 멈춤'),
      h('button', { class: 'cbtn', type: 'button', id: 'btn-prev', 'aria-label': '한 장면 뒤로' }, '◀ 한 장면'),
      h('button', { class: 'cbtn', type: 'button', id: 'btn-next', 'aria-label': '한 장면 앞으로' }, '한 장면 ▶')),
    /* 따라 하기 중 화면을 다시 그려도(상황 5 의 «다음 영상으로 넘어간 꼴» · «고치는 화면») 지금 음성의 자막은 그대로 보인다(11-14 O-3 시험이 잡음 — 상황 5 단계 1 · 2 에서 자막이 사라졌다) */
    (() => { const c = S.tut && S.tut.cue && CUES[S.tut.cue]; return h('div', { class: 'caption', id: 'caption', hidden: !c, 'data-cue': c ? S.tut.cue : null }, c ? c.caption : ''); })());
  const panel = h('section', { class: 'panel', id: 'panel' },
    h('div', { class: 'qa', id: 'qa' }),
    /* 정의 칸(11-15) — 물음 칸 아래 · 높이 고정 · 지금 답할 줄(마우스가 올라간 줄)의 «이름 — 정의»(defSync) */
    h('div', { class: 'defbox', id: 'defbox' }, h('span', { class: 'dtxt', id: 'def-txt' })),
    /* 잠금 글은 장면 번호 줄 가운데(추가 요구 17 X) — 어떤 물음 줄도 덮지 않는다(4판에서 «판정할 수 있습니까?» 줄을 덮었다) */
    h('div', { class: 'pfoot' }, h('span', { class: 'frameind', id: 'frame-ind' }), h('div', { class: 'lockline', id: 'lockline', role: 'status', hidden: true }), h('button', { class: 'linkbtn', type: 'button', id: 'btn-keys', onclick: openKeys }, '단축키')));
  app.append(stage, panel);
  S.player = { video, fullActive: false, frame: 0, url: null, tick: Date.now(), timer: null, moveSaveT: null, idle: 0, inBreak: false,
    t0: performance.now(), net: {}, streaming: false, buffered: false, everPlayed: false, waitingSince: null, failed: false };
  const pl = S.player;
  videoUrl(meta, pl.net).then((u) => { if (!S.player || S.player.video !== video) { if (u.startsWith('blob:')) URL.revokeObjectURL(u); return; } S.player.url = u; video.src = u; if (S.player.autoPlay) { S.player.autoPlay = false; startFullPlay(); } })
    .catch(() => { if (S.player === pl) showLoadFail(); });
  pl.streaming = pl.net.how === 'stream';
  { const n = netRec(); if (n) { n.how = pl.net.how; if (pl.net.fetch_ms != null) n.fetch_ms = pl.net.fetch_ms; } }
  wirePlayer();
  renderPanel();
  S.player.timer = setInterval(dwellTick, 1000);
  /* 첫 재생은 주소를 붙인 뒤에 건다(주소 없이 play() 를 부르면 브라우저가 거절한다) */
  if (!opt.holdPlay && rec.status === 'in_progress' && (LOOP || (!rec.watched_full && fullPlaysLeft(rec) > 0))) S.player.autoPlay = true; /* 되풀이 재생이면 어느 영상이든 열리면 재생(S-3 다음 영상 자동 재생) */
  prefetchNext();
}
function stopPlayer() {
  if (!S.player) return;
  dwellTick();
  clearInterval(S.player.timer);
  clearTimeout(S.player.loadingT);
  try { S.player.video.pause(); S.player.video.removeAttribute('src'); S.player.video.load(); } catch (e) { /* */ }
  if (S.player.url && S.player.url.startsWith('blob:')) URL.revokeObjectURL(S.player.url);
  S.player = null;
}
/* 머문 시간 · 쉼 — 쉬어 가기 단추 없이 도구가 가른다(C-3): 탭이 가려진 시간 · 멈춘 채 입력 없이 auto_break_idle_s 넘은 구간 = 쉼 */
function dwellTick() {
  if (!S.player || !S.cur) return;
  const p = S.player, rec = S.cur.rec;
  const now = Date.now();
  let d = now - p.tick;
  p.tick = now;
  if (d > 5000) d = 5000; /* 잠자기 뒤 큰 뜀은 자른다 */
  if (rec.status !== 'in_progress' || d <= 0) return;
  const playing = !p.video.paused && !p.video.ended;
  if (document.visibilityState !== 'visible') { addBreak(d); return; }
  if (playing) { rec.dwell_ms += p.idle + d; p.idle = 0; p.inBreak = false; S.dirty = true; }
  else if (p.inBreak) addBreak(d);
  else {
    p.idle += d;
    if (p.idle >= CONFIG.auto_break_idle_s * 1000) { addBreak(p.idle); p.idle = 0; p.inBreak = true; rec.auto_breaks = (rec.auto_breaks || 0) + 1; }
  }
  S.activeMs += d;
  if (!S.sessionNoticeShown && !S.practice && S.activeMs >= CONFIG.session_notice_minutes * 60000) {
    S.sessionNoticeShown = true;
    const n = h('div', { class: 'toast', id: 'session-toast' }, `${CONFIG.session_notice_minutes}분 하셨습니다 — 창을 닫고 쉬었다 같은 링크로 이어 하셔도 됩니다. `, h('button', { class: 'tbtn', type: 'button', onclick: () => n.remove() }, '닫기'));
    document.body.append(n);
  }
}
function addBreak(d) {
  const rec = S.cur.rec;
  rec.break_ms = (rec.break_ms || 0) + d;
  if (!S.practice) S.progress.break_ms_total = (S.progress.break_ms_total || 0) + d;
  S.dirty = true;
}
function noteInput() {
  const p = S.player; if (!p || !S.cur) return;
  dwellTick();
  if (!p.inBreak && p.idle && S.cur.rec.status === 'in_progress') S.cur.rec.dwell_ms += p.idle;
  p.idle = 0; p.inBreak = false;
}
document.addEventListener('visibilitychange', () => { if (S.player) { dwellTick(); if (document.visibilityState !== 'visible' && S.dirty) save(); } });
setInterval(() => { if (S.dirty && S.progress) save(); }, 15000);

function startFullPlay() {
  const p = S.player; if (!p) return;
  const rec = S.cur.rec;
  if (p.fullActive || fullPlaysLeft(rec) <= 0 || rec.status !== 'in_progress') return;
  p.fullActive = true; p.partial = false;
  rec.full_plays_started++;
  save();
  const v = p.video;
  v.playbackRate = CONFIG.full_play_rate;
  try { v.currentTime = 0; } catch (e) { /* */ }
  const pr = v.play();
  if (pr && pr.catch) pr.catch(() => { p.fullActive = false; rec.full_plays_started = Math.max(0, rec.full_plays_started - 1); updateControls(); });
  if (S.tut && S.tut.scen <= 1 && !rec.watched_full) { S.tut.scen = 1; S.tut.cue1 = null; tutCueSync(); }
  updateControls();
}
function togglePause() {
  const p = S.player; if (!p) return;
  if (!LOOP) { if (!p.fullActive) return; if (p.video.paused) p.video.play(); else p.video.pause(); return; }
  /* 되풀이 재생(S-2): «❚❚ 멈춤» ↔ «▶ 재생» 하나 — 한 장면 이동으로 멈춘 뒤 «▶ 재생»은 그 자리에서 이어 본다(처음부터 본 것이 아니므로 끝나도 «끝까지 본 횟수»에 넣지 않는다) */
  if (S.cur.rec.status !== 'in_progress') return;
  const v = p.video;
  if (!v.paused && !v.ended) { v.pause(); return; }
  if (p.fullActive || p.partial) { v.play(); return; }
  if (v.ended || p.frame >= frameCount(S.cur.meta) - 1) return startFullPlay();
  p.partial = true;
  v.playbackRate = CONFIG.full_play_rate;
  const pr = v.play(); if (pr && pr.catch) pr.catch(() => { p.partial = false; updateControls(); });
  updateControls();
}
function updateControls() {
  const p = S.player; if (!p || !S.cur) return;
  const rec = S.cur.rec, meta = S.cur.meta;
  const stopped = rec.status !== 'in_progress';
  const left = fullPlaysLeft(rec);
  const bf = $('#btn-full');
  if (bf) {
    bf.textContent = p.fullActive ? '▶ 보는 중' : `▶ 다시 보기 (남은 ${left})`;
    bf.disabled = stopped || p.fullActive || left <= 0;
  }
  const bp = $('#btn-pause');
  if (LOOP) {
    const playing = !p.video.paused && !p.video.ended;
    bp.disabled = stopped;
    bp.textContent = playing ? '❚❚ 멈춤' : '▶ 재생';
    bp.setAttribute('aria-pressed', playing ? 'false' : 'true');
    for (const id of ['#btn-prev', '#btn-next']) $(id).disabled = stopped; /* 누르면 멈추고 한 장면 이동(S-2) */
  } else {
    bp.disabled = !p.fullActive;
    bp.textContent = (p.fullActive && p.video.paused) ? '▶ 계속' : '⏸ 멈춤';
    for (const id of ['#btn-prev', '#btn-next']) $(id).disabled = stopped || p.fullActive;
  }
  const n = frameCount(meta);
  const shown = (p.fullActive || p.partial) ? frameIndexAt(meta, p.video.currentTime) : p.frame;
  $('#frame-ind').textContent = `장면 ${shown + 1} / ${n}`;
  $('#veil').hidden = !(stopped && rec.status === 'flagged' && CONFIG.hide_video_after_face_flag);
  const lk = $('#lockline');
  if (!answersUnlocked(rec) && !stopped) {
    const rem = Math.max(0, (p.video.duration || meta.duration || 0) - (p.video.currentTime || 0));
    lk.hidden = false;
    lk.textContent = (p.fullActive && !p.video.paused) ? `영상을 끝까지 보시면 열립니다 — ${Math.ceil(rem)}초` : (LOOP ? '영상을 끝까지 보시면 열립니다 — «▶ 재생»' : '영상을 끝까지 보시면 열립니다 — «▶ 다시 보기»');
  } else if (!stopped && CONFIG.sequential_rows && !rec.view && (S.seqMsgUntil || 0) > Date.now()) {
    /* «위에서부터 차례로 선택해 주세요» — 카메라 답 없이 첫 재생이 끝났을 때 · 잠긴 줄을 눌렀을 때 2.5초만(X · 깜박이지 않음) */
    lk.hidden = false;
    lk.textContent = '위에서부터 차례로 선택해 주세요';
  } else lk.hidden = true;
}
function flashSeqMsg() {
  if (!CONFIG.sequential_rows) return;
  S.seqMsgUntil = Date.now() + 2500;
  clearTimeout(S.seqT); S.seqT = setTimeout(updateControls, 2600);
  updateControls();
}
/* 잠긴 줄을 누르면(disabled 단추 자리 포함) 잠금 글을 잠깐 — 답은 바뀌지 않는다(R-5) */
document.addEventListener('pointerdown', (e) => {
  if (!S.cur || !S.player || S.cur.rec.status !== 'in_progress' || !answersUnlocked(S.cur.rec) || S.cur.rec.view) return;
  const r = e.target && e.target.closest ? e.target.closest('#qa .row.locked') : null;
  if (r) flashSeqMsg();
}, true);
function wirePlayer() {
  const p = S.player, v = p.video;
  v.playbackRate = CONFIG.full_play_rate;
  v.addEventListener('ratechange', () => { if (v.playbackRate !== CONFIG.full_play_rate) v.playbackRate = CONFIG.full_play_rate; });
  v.addEventListener('loadedmetadata', () => { if (!p.fullActive) seekFrame(0, false); updateControls(); });
  v.addEventListener('pause', () => { endWait(false); updateControls(); });
  v.addEventListener('play', updateControls);
  /* 받는 시간 · 끊김 기록(추가 요구 15 Y-4 · 분석 보조 — 판정 내용이 아니다) */
  const mine = () => S.player === p;
  const endWait = (resumed) => {
    if (!p.waitingSince) return;
    const d = Math.round(performance.now() - p.waitingSince);
    p.waitingSince = null; setLoading(false);
    const n = netRec();
    if (n && p.everPlayed) { n.stalls = (n.stalls || 0) + 1; n.stall_ms = (n.stall_ms || 0) + d; S.dirty = true; }
    return resumed;
  };
  v.addEventListener('waiting', () => { if (!mine() || v.paused || p.failed) return; if (!p.waitingSince) p.waitingSince = performance.now(); setLoading(true); });
  v.addEventListener('playing', () => {
    if (!mine()) return;
    endWait(true);
    if (!p.everPlayed) { p.everPlayed = true; const n = netRec(); if (n && n.start_wait_ms == null) { n.start_wait_ms = Math.round(performance.now() - p.t0); S.dirty = true; } }
  });
  v.addEventListener('loadeddata', () => { if (!mine()) return; const n = netRec(); if (n && n.load_ms == null) { n.load_ms = Math.round(performance.now() - p.t0); S.dirty = true; } });
  const fullBuf = () => {
    if (!mine() || p.buffered) return;
    const b = v.buffered, du = v.duration;
    if (b.length && isFinite(du) && b.start(0) <= 0.05 && b.end(b.length - 1) >= du - 0.05) { p.buffered = true; pfPump(); } /* 지금 영상을 다 받았다 — 다음 편 받기 시작(③) */
  };
  v.addEventListener('progress', fullBuf);
  v.addEventListener('canplaythrough', fullBuf);
  v.addEventListener('error', () => { if (mine() && v.getAttribute('src')) showLoadFail(); });
  v.addEventListener('timeupdate', () => { if (p.fullActive) updateControls(); });
  v.addEventListener('ended', () => {
    if (!S.player || S.player.video !== v) return;
    if (p.fullActive) {
      p.fullActive = false;
      const rec = S.cur.rec;
      rec.full_plays_completed++;
      const first = !rec.watched_full;
      rec.watched_full = true;
      p.frame = frameCount(S.cur.meta) - 1;
      save();
      if (first) { renderPanel(); tutCueSync(); if (!rec.view && !rec.adj) flashSeqMsg(); } /* p02 는 카메라를 누른 뒤에만(추가 요구 11 P-1) — 다음에 누를 줄이 바뀌었을 때만 튼다 */
    }
    p.partial = false;
    /* 되풀이 재생(S-1): 끝나면 저절로 처음부터 — 신고 등으로 멈춘 영상은 다시 틀지 않는다 */
    if (LOOP && S.player === p && S.cur.rec.status === 'in_progress') { startFullPlay(); return; }
    updateControls();
  });
  const bfull = $('#btn-full'); if (bfull) bfull.addEventListener('click', (e) => { e.currentTarget.blur(); noteInput(); startFullPlay(); });
  $('#btn-pause').addEventListener('click', (e) => { e.currentTarget.blur(); noteInput(); togglePause(); });
  $('#btn-prev').addEventListener('click', (e) => { e.currentTarget.blur(); noteInput(); stepFrame(-1); });
  $('#btn-next').addEventListener('click', (e) => { e.currentTarget.blur(); noteInput(); stepFrame(1); });
  updateControls();
}
function seekFrame(k, counted) {
  const p = S.player; if (!p) return;
  const meta = S.cur.meta;
  k = Math.max(0, Math.min(frameCount(meta) - 1, k));
  p.video.pause();
  p.frame = k;
  p.video.currentTime = frameTimeFor(meta, k);
  if (counted) {
    S.cur.rec.frame_moves++;
    S.dirty = true;
    clearTimeout(p.moveSaveT); p.moveSaveT = setTimeout(() => save(), 2000);
  }
  updateControls();
}
function stepFrame(d) {
  const p = S.player; if (!p || S.cur.rec.status !== 'in_progress') return;
  if (LOOP && (p.fullActive || p.partial || !p.video.paused)) {
    /* 재생 중에 누르면 멈추고 지금 장면에서 한 장면 이동(S-2) — 이 회는 끝까지 본 것으로 세지 않는다 */
    p.video.pause();
    p.frame = frameIndexAt(S.cur.meta, p.video.currentTime);
    p.fullActive = false; p.partial = false;
  } else if (p.fullActive) return;
  seekFrame(p.frame + d, true);
}

/* ---------- 답 칸: 모든 물음이 처음부터 한 칸에(D-1) · 단추는 세로 한 줄로 · 다음 줄이 도드라진다 ---------- */
function optBtn(key, label, selected, onPick, extra) {
  return h('button', { class: `obtn ${selected ? 'sel' : ''} ${extra || ''}`, type: 'button', 'data-key': String(key), 'aria-pressed': selected ? 'true' : 'false',
    onclick: (e) => { e.stopPropagation(); e.currentTarget.blur(); onPick(); } }, label);
}
/* 범위 보기의 정의 도식(추가 요구 8 K) — 코드로 그린 막대 사람 · 기하는 rubric 의 pict(kind · angle_deg)에서만 읽는다.
   그림의 자세는 그 구간의 대표 자세이지 경계가 아니다(figure_status). 외부 파일 · 그림 파일 · 글꼴 0 */
const SVGNS = 'http://www.w3.org/2000/svg';
const FIG_INK = '#161b1a', FIG_GRAY = '#8a9490', FIG_REF = '#4a5552', FIG_HI = '#c0390b';
const FIG = {
  /* 앞에서 본 사람 · 어깨점에서 길이 36 · 수평에서 위로 angle_deg(K-3) */
  arm_front: { pivot: [72, 40], len: 36, sign: -1, ref: { y: 40, x1: 8, x2: 112, lines: ['어깨', '높이'], tx: 117, ty: [25, 33.2], fs: 8.5 } },   /* 글자 칸 x≥100 · y 17~35.2 — 어깨쯤 팔의 손 점(위 끝 35.4) · 위로 든 손(x≤99.7)과 겹치지 않음(Chrome getBBox 실측) */
  /* 옆에서 본 앉은 사람 · 무릎에서 길이 34 · 수평에서 아래로 angle_deg(K-4) */
  knee_side: { pivot: [70, 60], len: 34, sign: 1, ref: { y: 60, x1: 70, x2: 114, lines: ['다 편 높이'], tx: 114, ty: [53], fs: 9.5 } },   /* 글자 아래 끝 55.5 — 거의 다 편 종아리(위 끝 56.75)와 겹치지 않음 */
};
function svgEl(tag, attrs, text) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
  if (text) e.textContent = text;
  return e;
}
function figEnd(p) {
  const g = FIG[p.kind]; const t = p.angle_deg * Math.PI / 180;
  const r2 = (x) => Math.round(x * 100) / 100;
  return [r2(g.pivot[0] + g.len * Math.cos(t)), r2(g.pivot[1] + g.sign * g.len * Math.sin(t))];
}
function drawPict(p, label) {
  const g = p && FIG[p.kind];
  if (!g || typeof p.angle_deg !== 'number' || !isFinite(p.angle_deg)) return null;
  const [ex, ey] = figEnd(p);
  const s = svgEl('svg', { viewBox: '0 0 120 120', class: 'pict', role: 'img', 'aria-label': label, focusable: 'false',
    'data-kind': p.kind, 'data-angle': p.angle_deg, 'data-end-x': ex, 'data-end-y': ey, 'data-ref-y': g.ref.y, 'data-pivot-x': g.pivot[0], 'data-pivot-y': g.pivot[1] });
  const line = (x1, y1, x2, y2, stroke, w, cls) => svgEl('line', { x1, y1, x2, y2, stroke, 'stroke-width': w, 'stroke-linecap': 'round', class: cls || '' });
  /* 기준선(점선)과 글자는 맨 아래 층 */
  s.append(svgEl('line', { x1: g.ref.x1, y1: g.ref.y, x2: g.ref.x2, y2: g.ref.y, stroke: FIG_REF, 'stroke-width': 1.6, 'stroke-dasharray': '4 3', class: 'ref' }));
  g.ref.lines.forEach((t, k) => s.append(svgEl('text', { x: g.ref.tx, y: g.ref.ty[k], 'text-anchor': 'end', 'font-size': g.ref.fs, 'font-weight': 700, fill: FIG_REF, class: 'reftxt' }, t)));
  if (p.kind === 'arm_front') {
    s.append(svgEl('circle', { cx: 60, cy: 22, r: 10, fill: 'none', stroke: FIG_INK, 'stroke-width': 3.5 }));
    s.append(line(60, 34, 60, 86, FIG_INK, 4));
    s.append(line(48, 40, 72, 40, FIG_INK, 4));
    s.append(line(48, 40, 44, 74, FIG_GRAY, 4, 'other'));
  } else {
    s.append(line(20, 66, 66, 66, FIG_GRAY, 4, 'chair'));
    s.append(line(23, 66, 23, 100, FIG_GRAY, 3.5, 'chair'));
    s.append(line(63, 66, 63, 100, FIG_GRAY, 3.5, 'chair'));
    s.append(svgEl('circle', { cx: 34, cy: 16, r: 9, fill: 'none', stroke: FIG_INK, 'stroke-width': 3.5 }));
    s.append(line(34, 60, 34, 26, FIG_INK, 4));
    s.append(line(34, 60, 70, 60, FIG_INK, 4.5));
  }
  /* 움직인 팔다리 — 도드라진 색 · 굵게 · 끝에 점(손 · 발) */
  s.append(line(g.pivot[0], g.pivot[1], ex, ey, FIG_HI, 6.5, 'limb'));
  s.append(svgEl('circle', { cx: g.pivot[0], cy: g.pivot[1], r: 3, fill: FIG_INK, class: 'pivot' }));
  s.append(svgEl('circle', { cx: ex, cy: ey, r: 4.6, fill: FIG_HI, class: 'endpt' }));
  return s;
}
function pictBtn(key, o, selected, onPick, extra) {
  const b = optBtn(key, '', selected, onPick, `${extra || ''} pbtn`);
  const fig = drawPict(o.pict, o.label);
  if (fig) b.append(h('span', { class: 'ofig' }, fig));
  b.append(h('span', { class: 'olbl', text: o.label }));
  return b;
}
/* 위에서 내려다본 카메라 방향(L-4) — 사람 중심 (30,22) · 앞(아래쪽)에서 angle_deg 만큼 돈 자리에 카메라 · 거리 24 */
function camEnd(p) { const t = p.angle_deg * Math.PI / 180; const r2 = (x) => Math.round(x * 100) / 100; return [r2(30 + 24 * Math.sin(t)), r2(22 + 24 * Math.cos(t))]; }
function drawCam(p, label) {
  if (!p || p.kind !== 'cam_top' || typeof p.angle_deg !== 'number' || !isFinite(p.angle_deg)) return null;
  const [cx, cy] = camEnd(p);
  const s = svgEl('svg', { viewBox: '0 0 60 60', class: 'pict cam', role: 'img', 'aria-label': label, focusable: 'false', 'data-kind': p.kind, 'data-angle': p.angle_deg, 'data-cam-x': cx, 'data-cam-y': cy });
  /* 사람 쪽으로 가는 점선(카메라 → 사람 중심 · 어깨 타원 밖에서 멈춘다) */
  const t = p.angle_deg * Math.PI / 180, stop = 13;
  s.append(svgEl('line', { x1: cx, y1: cy, x2: 30 + stop * Math.sin(t), y2: 22 + stop * Math.cos(t), stroke: FIG_REF, 'stroke-width': 1.6, 'stroke-dasharray': '3 2.2', class: 'sight' }));
  s.append(svgEl('ellipse', { cx: 30, cy: 22, rx: 12, ry: 6, fill: '#fff', stroke: FIG_INK, 'stroke-width': 2.2 }));
  s.append(svgEl('circle', { cx: 30, cy: 22, r: 5, fill: FIG_INK, class: 'head' }));
  s.append(svgEl('line', { x1: 30, y1: 27, x2: 30, y2: 32, stroke: FIG_INK, 'stroke-width': 2.4, 'stroke-linecap': 'round', class: 'face' }));
  s.append(svgEl('rect', { x: cx - 4, y: cy - 3, width: 8, height: 6, rx: 1.2, fill: FIG_HI, class: 'camera', transform: `rotate(${-p.angle_deg} ${cx} ${cy})` }));
  return s;
}
function camRow(rec, target) {
  const opts = RUBRIC.view.options.map((o, k) => {
    const b = optBtn(k + 1, '', rec.view === o.code, () => pickView(o.code), 'view pbtn side');
    const fig = drawCam(o.pict, o.label);
    if (fig) b.append(h('span', { class: 'ofig' }, fig));
    b.append(h('span', { class: 'olbl', text: o.label }));
    b.disabled = rec.status !== 'in_progress';
    return b;
  });
  return h('div', { class: `camrow row ${target && target.row === 'view' ? 'next' : ''} ${rec.view ? 'done' : ''}`, id: 'row-view', 'data-row': 'view' },
    h('div', { class: 'rname' }, h('b', { class: 'lbl', text: RUBRIC.view.question })),
    h('div', { class: 'ropts c3', id: 'view-opts' }, opts));
}
function isPlaceholderDef(d) { return !d || (!!RUBRIC.placeholder_definition && String(d).startsWith(RUBRIC.placeholder_definition)); }
function gradeRow(it, store, screen, target, locked) {
  const a = store[it.id];
  const isNext = !!target && (target.row === 'item' || target.row === 'band') && target.id === it.id;
  locked = locked || !seqOpen(a, isNext); /* R — 답한 줄 · 차례인 줄만 */
  const showReasons = !!(a && a.grade === 'na');
  const pictRow = !!(it.options && it.options.some((o) => o.pict));
  let opts;
  if (showReasons) { /* 같은 줄 안에서 이유 셋(D-4) — 줄 높이는 그대로 */
    opts = NA_REASONS.map((r, k) => optBtn(k + 1, r.label, a.reason === r.code, () => pickReason(screen, it.id, r.code), 'reason'));
    opts.push(optBtn(4, '↩ 등급', false, () => clearNa(screen, it.id), 'undo'));
  } else {
    /* 범위 문항은 자기 보기(options · J-4) · 나머지는 공통 척도 */
    /* 보기에 정의 도식(pict)이 있으면 단추 안 위쪽에 그림 · 아래에 보기 글(K-1) */
    opts = (it.options || SCALE.levels).map((l, k) => (pictRow ? pictBtn : optBtn)(k + 1, pictRow ? l : l.label, !!a && a.grade === l.code, () => pickGrade(screen, it.id, l.code), l.code === 'na' ? 'na' : ''));
  }
  return h('div', { class: `row item ${pictRow ? 'prow' : ''} ${gradeDone(a) ? 'done' : ''} ${isNext ? 'next' : ''} ${locked ? 'locked' : ''}`, 'data-row': screen === 'band' ? 'band' : 'item', 'data-item': it.id },
    /* 화면 글은 label 만(J-1 · short · id 는 화면에 없다) · 정의는 줄 안에 두지 않고 물음 칸 아래 «정의 칸» 하나에 보인다(11-15 · defSync) */
    h('div', { class: 'rname' }, h('b', { class: 'lbl', text: it.label || '' })),
    h('div', { class: `ropts c4 ${showReasons ? 'reasons' : ''}` }, opts));
}
function fixdoneRow(target) {
  return h('div', { class: `row fixdone ${target && target.row === 'fixdone' ? 'next' : ''}`, 'data-row': 'fixdone' },
    h('div', { class: 'rname' }, h('b', { text: '다 고쳤으면 눌러 주세요' })),
    h('div', { class: 'ropts c1' }, optBtn(1, '다음 영상으로 ▶', false, () => { noteInput(); finishVideo(true); }, 'wide')));
}
/* ---------- 정의 칸(11-15) — 줄마다 있던 정의 줄(한 줄 · 약 14자)을 없애고 물음 칸 아래 높이가 고정된 칸 하나에 «이름 — 정의»를 보인다.
   보이는 줄 = 물음 칸에서 마우스가 올라가 있는 줄 · 아니면 지금 답할 줄(.row.next). 칸 높이는 글과 상관없이 늘 같다 — 다음 줄로 넘어가도 단추 자리가 안 바뀐다(D-1).
   정의가 자리표시(isPlaceholderDef)이거나 정의가 없는 줄(«마지막 물음이 남았습니다» · «다 고쳤으면»)이면 칸을 비운다(높이 그대로).
   숫자 키로 답하면 마우스 자리를 잊는다(지금 답할 줄로) · 터치는 따라가지 않는다(누른 줄이 아니라 다음 줄을 보인다). GUARD:defbox */
function rowDef(row) {
  const k = row && row.dataset.row;
  if (k === 'view') return { key: 'view', name: RUBRIC.view.question, def: RUBRIC.view.definition };
  if (k === 'judg' || k === 'jreason') return { key: 'judg', name: J.question, def: J.definition };
  if (k === 'overall') return { key: 'overall', name: RUBRIC.overall.question, def: RUBRIC.overall.definition };
  if ((k === 'item' || k === 'band') && row.dataset.item) {
    const it = RUBRIC.items.find((x) => x.id === row.dataset.item);
    if (it) return { key: `${k}:${it.id}`, name: it.label || '', def: it.definition };
  }
  return null;
}
function defRowAt(p) {
  if (!p) return null;
  const el = document.elementFromPoint(p.x, p.y);
  return el && el.closest ? el.closest('#qa .row[data-row]') : null;
}
function defSync() {
  const t = $('#def-txt'); if (!t) return;
  const hover = defRowAt(S.ptr);
  S.defHover = hover;   /* 칸이 지금 따르는 줄(마우스 아래) — 화면을 다시 그려 줄이 마우스 아래로 와도 이 줄이다 */
  const d = rowDef(hover || document.querySelector('#qa .row.next'));
  const show = !!d && !isPlaceholderDef(d.def);
  const key = show ? d.key : '', src = show ? (hover ? 'hover' : 'next') : '';
  if (t.dataset.for === key && t.dataset.src === src && t.dataset.def === (show ? d.def : '')) return;
  t.textContent = '';
  if (show) t.append(h('b', { class: 'dname', text: d.name }), ' — ', h('span', { class: 'ddef', text: d.def }));
  t.dataset.for = key; t.dataset.src = src; t.dataset.def = show ? d.def : '';
  t.parentElement.classList.toggle('has', show);
}
document.addEventListener('pointermove', (e) => {
  if (e.pointerType === 'touch') return;
  S.ptr = { x: e.clientX, y: e.clientY };
  const r = e.target && e.target.closest ? e.target.closest('#qa .row[data-row]') : null;
  if (r !== S.defHover) defSync();   /* 칸이 따르는 줄과 마우스 아래 줄이 다를 때만 다시 쓴다 */
}, { capture: true, passive: true });
document.addEventListener('mouseout', (e) => { if (!e.relatedTarget && S.ptr) { S.ptr = null; defSync(); } }, true); /* 창 밖으로 나가면 지금 답할 줄로 */
/* 낮은 창 맞춤(저사양 점검 11-15 · GUARD:fitpanel) — 물음 칸이 넘칠 때만 오른쪽 칸 전체를 같은 비율로 줄여 한 화면에 넣는다.
   잰 것: 1280×609(1920×1080 화면 · 배율 150% · 흔한 노트북)에서 «← 앞 물음 보기»로 돌아온 화면이 45px 넘쳐 «범위 화면으로» 단추가 잘렸고,
   1093×503(1366×768 · 125%)에서는 전체 판정 줄이 창 밖(103px 넘침)이었다 — 물음 칸이 overflow:hidden 이라 마우스로 누를 길이 없었다.
   넘치지 않는 창(1366×657 이상 · 지금 시험의 다섯 창)에서는 아무것도 바꾸지 않는다(zoom 없음). 글 · 단추 · 차례는 그대로이고 크기만 준다.
   CSS zoom 을 모르는 브라우저(Firefox 126 앞)나 FIT_MIN 까지 줄여도 넘치면 물음 칸을 스크롤로 연다(fail-open — 단추에 닿을 길을 남긴다).
   한 번 줄인 비율은 창 크기가 그대로인 동안 유지한다(줄기만 · 화면마다 단추 크기가 바뀌지 않게 — D-1). 창 크기가 바뀌면 처음부터 다시 잰다. */
const FIT_MIN = 0.6;
function fitPanel() {
  const panel = $('#panel'), qa = $('#qa');
  if (!panel || !qa) return;
  const key = window.innerWidth + 'x' + window.innerHeight;
  if (!S.fit || S.fit.key !== key) S.fit = { key, z: 1 };
  let z = S.fit.z;
  panel.style.zoom = z < 1 ? String(z) : ''; qa.style.overflowY = '';
  for (let k = 0; k < 8; k++) {
    const need = qa.scrollHeight, have = qa.clientHeight;
    if (need - have <= 1 || z <= FIT_MIN) break;
    z = Math.max(FIT_MIN, Math.floor(z * Math.min(have / need, 0.99) * 100) / 100);
    panel.style.zoom = String(z);
  }
  if (qa.scrollHeight - qa.clientHeight > 1) qa.style.overflowY = 'auto';
  S.fit.z = z;
  panel.classList.toggle('fit', z < 1);
}
window.addEventListener('resize', () => fitPanel());
function renderPanel() { renderPanelBody(); fitPanel(); }
/* 조정 묶음의 물음 칸 — 머리 한 줄 · (문항이 있으면) 본 판정의 머리 물음 · 물을 줄만(본 판정 차례) · 줄 이름 아래 «답 수» 한 줄.
   정의는 본 판정처럼 물음 칸 아래 정의 칸 하나에(지금 답할 줄 · 마우스가 올라간 줄 · GUARD:defbox) — 줄마다 정의를 두면 낮은 창(1024×465)에서 넘쳤다(11-15 잰 값) */
function adjVotes(rec, id) {
  const e = (S.adjEntries || {})[rec.video_id];
  const x = e && e.items.find((y) => y.item === id);
  return h('div', { class: 'adjvotes', 'data-item': id, title: '모든 평가자의 답 수(이름 없이)' },
    h('span', { class: 'k', text: '답 수 ' }), h('span', { class: 'vt', text: x ? voteText(id, rec.exercise, x.votes) : '' }));
}
function adjOverallRow(rec, target, locked) {
  const ov = rec.overall;
  const ovNa = !!(ov && ov.value === 'na');
  let opts;
  if (ovNa) {
    opts = NA_REASONS.map((r, k) => optBtn(k + 1, r.label, ov.reason === r.code, () => pickOverallReason(r.code), 'reason'));
    opts.push(optBtn(4, '↩ 다시', false, () => { noteInput(); rec.overall = null; answered(); }, 'undo'));
  } else opts = RUBRIC.overall.options.map((o, k) => optBtn(k + 1, o.label, !!ov && ov.value === o.code, () => pickOverall(o.code), o.code === 'na' ? 'na' : ''));
  const isNext = !!target && target.row === 'overall';
  const lk = locked || !seqOpen(ov, isNext);
  return h('div', { class: `row overall ${overallDone(ov) ? 'done' : ''} ${isNext ? 'next' : ''} ${lk ? 'locked' : ''}`, 'data-row': 'overall' },
    h('div', { class: 'rname' }, h('b', { text: RUBRIC.overall.question })),
    h('div', { class: `ropts c4 ${ovNa ? 'reasons' : ''}` }, opts));
}
function renderAdjPanel() {
  const rec = S.cur.rec, qa = $('#qa');
  qa.textContent = '';
  const locked = !answersUnlocked(rec) || rec.status !== 'in_progress';
  const target = rec.status === 'in_progress' ? nextTarget(rec, S.ui) : null;
  qa.classList.toggle('locked', locked);
  const ts = adjTargets(rec);
  qa.append(h('div', { class: 'adjhead', id: 'adj-head' }, `판정이 갈린 물음 ${ts.length}개 — 선생님의 판단으로 다시 답해 주세요`));
  if (rec.status !== 'in_progress') {
    if (rec.status === 'flagged') qa.append(h('div', { class: 'flagged', id: 'flag-notice' }, h('b', { text: '신고했습니다 — 이 영상의 판정을 멈췄습니다.' }), h('br'), '다음 영상으로 갑니다.'));
    updateControls(); defSync();
    return;
  }
  const fx = $('#btn-fixnext'); if (fx) fx.disabled = !recDone(rec);
  let asked = false;
  for (const t of ts) {
    let row;
    if (t.kind === 'overall') row = adjOverallRow(rec, target, locked);
    else {
      if (t.kind === 'item' && !asked && RUBRIC.items_question) { qa.append(h('div', { class: 'itemsq', id: 'items-q', text: RUBRIC.items_question })); asked = true; }
      const it = RUBRIC.items.find((x) => x.id === t.id);
      row = gradeRow(it, t.kind === 'band' ? rec.band : rec.items, t.kind === 'band' ? 'band' : 'main', target, locked);
    }
    row.classList.add('adj');
    const rn = row.querySelector('.rname');
    (rn || row).append(adjVotes(rec, t.id));
    qa.append(row);
  }
  if (S.ui.fixing && recDone(rec)) qa.append(fixdoneRow(target));
  lockRows(qa); updateControls(); defSync();
}
function renderPanelBody() {
  if (!S.cur) return;
  if (S.cur.rec.adj) return renderAdjPanel();
  const rec = S.cur.rec;
  const qa = $('#qa');
  qa.textContent = '';
  const locked = !answersUnlocked(rec) || rec.status !== 'in_progress';
  /* 범위 화면에서 범위는 다 답했는데 앞 물음이 비었으면 앞 화면으로(막다른 화면 0 · I-1) */
  if (S.ui.screen === 'band' && rec.status === 'in_progress' && itemsAsked(rec) && bandDone(rec) && !mainDone(rec)) S.ui.screen = 'main';
  const target = rec.status === 'in_progress' ? nextTarget(rec, S.ui) : null;
  qa.classList.toggle('locked', locked);
  /* 카메라 줄 — 오른쪽 물음 칸의 첫 줄(추가 요구 9 L-2) · 첫 재생 동안에도 열려 있고 그동안 이 줄만 도드라진다 · 어느 화면에서든 보이고 고칠 수 있다(L-5) */
  qa.append(camRow(rec, target));
  if (rec.status !== 'in_progress') {
    if (rec.status === 'flagged') qa.append(h('div', { class: 'flagged', id: 'flag-notice' }, h('b', { text: '신고했습니다 — 이 영상의 판정을 멈췄습니다.' }), h('br'),
      S.practice || S.src.kind === 'server' ? '다음 영상으로 갑니다.' : `표식 파일 «${rec.flag_file}» 을 올리기 링크에 올려 주세요(${S.src.kind === 'fsa' ? '고른 폴더 안 «올리기» 폴더' : '내려받기 폴더'}에 있습니다). 다음 영상으로 갑니다.`));
    updateControls(); defSync();
    return;
  }
  const fx = $('#btn-fixnext'); if (fx) fx.disabled = !recDone(rec);
  if (S.ui.screen === 'band' && itemsAsked(rec)) {
    qa.append(h('h2', { class: 'qtitle', id: 'band-title', text: RUBRIC.band_screen_title || '움직인 범위' }));
    /* 범위 화면에는 범위 물음만(추가 요구 14 T-1) — 답한 카메라 줄은 숨긴다(답은 그대로 · 고치는 길은 «← 앞 물음 보기» 하나 · T-2).
       답이 비었으면 숨기지 않는다(fail-open — 차례 잠금을 끈 설정에서도 막다른 화면 0) */
    { const cr = qa.querySelector('#row-view'); if (cr && rec.view) cr.hidden = true; }
    for (const it of itemsFor(rec.exercise, 'band')) qa.append(gradeRow(it, rec.band, 'band', target, locked));
    if (CONFIG.band_screen_allows_back) qa.append(h('div', { class: 'bandback' }, h('button', { class: 'btn', type: 'button', id: 'btn-bandback', onclick: () => { noteInput(); S.ui.screen = 'main'; renderPanel(); } }, '← 앞 물음 보기')));
    if (S.ui.fixing && recDone(rec)) qa.append(fixdoneRow(target));
    lockRows(qa); updateControls(); tutHl(); defSync();
    return;
  }
  /* ① 판정할 수 있나 */
  const hard = S.ui.hard;
  const judgLock = locked || !seqOpen(rec.judgeability || hard, target && (target.row === 'judg' || target.row === 'jreason'));
  qa.append(h('div', { class: `row judg ${rec.judgeability ? 'done' : ''} ${target && target.row === 'judg' ? 'next' : ''} ${judgLock ? 'locked' : ''}`, 'data-row': 'judg' },
    h('div', { class: 'rname' }, h('b', { text: J.question })),
    h('div', { class: 'ropts c2' },
      optBtn(1, J.ok.label, rec.judgeability === 'ok', () => pickJudg('ok'), 'wide2'),
      optBtn(2, J.not_ok_label || '판정하기 어렵다', hard, () => pickJudg('hard'), 'wide2 hardbtn'))));
  if (hard) {
    /* 같은 자리에서 이유 여섯(D-4) — 고르면 문항 · 전체 판정을 건너뛰고 끝난다 */
    qa.append(h('div', { class: `row jreasons ${target && target.row === 'jreason' ? 'next' : ''} ${rec.judgeability ? 'done' : ''} ${locked ? 'locked' : ''}`, 'data-row': 'jreason' },
      h('div', { class: 'rname' }, h('b', { text: '어떤 까닭입니까?' })),
      h('div', { class: 'ropts c1 vlist' }, J.not_ok_reasons.map((r, k) => optBtn(k + 1, r.label, rec.judgeability === r.code, () => pickJReason(r.code), 'reason')))));
  } else {
    /* ② 문항 여섯 줄 — 위에 머리 물음 한 줄(J-2 · 작게) */
    if (RUBRIC.items_question) qa.append(h('div', { class: 'itemsq', id: 'items-q', text: RUBRIC.items_question }));
    for (const it of itemsFor(rec.exercise, 'main')) qa.append(gradeRow(it, rec.items, 'main', target, locked || !rec.judgeability));
    /* ③ 전체 판정 */
    const ov = rec.overall;
    const ovNa = !!(ov && ov.value === 'na');
    let opts;
    if (ovNa) {
      opts = NA_REASONS.map((r, k) => optBtn(k + 1, r.label, ov.reason === r.code, () => pickOverallReason(r.code), 'reason'));
      opts.push(optBtn(4, '↩ 다시', false, () => { noteInput(); rec.overall = null; answered(); }, 'undo'));
    } else opts = RUBRIC.overall.options.map((o, k) => optBtn(k + 1, o.label, !!ov && ov.value === o.code, () => pickOverall(o.code), o.code === 'na' ? 'na' : ''));
    const ovLock = locked || !rec.judgeability || !seqOpen(ov, target && target.row === 'overall');
    qa.append(h('div', { class: `row overall ${overallDone(ov) ? 'done' : ''} ${target && target.row === 'overall' ? 'next' : ''} ${ovLock ? 'locked' : ''}`, 'data-row': 'overall' },
      h('div', { class: 'rname' }, h('b', { text: RUBRIC.overall.question })),
      h('div', { class: `ropts c4 ${ovNa ? 'reasons' : ''}` }, opts)));
    if (target && target.row === 'toband') {
      qa.append(h('div', { class: 'row toband next', 'data-row': 'toband' }, h('div', { class: 'rname' }, h('b', { text: '마지막 물음이 남았습니다' })),
        h('div', { class: 'ropts c1' }, optBtn(1, `${RUBRIC.band_screen_title || '움직인 범위'} →`, false, () => { noteInput(); S.ui.screen = 'band'; renderPanel(); }, 'wide'))));
    }
  }
  if (S.ui.fixing && recDone(rec)) qa.append(fixdoneRow(target));
  lockRows(qa); updateControls(); tutHl(); defSync();
}
function lockRows(qa) { qa.querySelectorAll('.row.locked .obtn').forEach((b) => { b.disabled = true; }); }
function answered() {
  const rec = S.cur.rec;
  S.cur.touched = true;
  if (!S.practice) rec.last_answer_at = iso();
  const fp = $('#btn-fixprev'); if (fp) fp.disabled = true;
  save();
  if (rec.status !== 'in_progress') return;
  /* 문항 · 전체 판정을 다 누르면 범위 화면으로(D-5) */
  const md = itemsAsked(rec) && rec.judgeability === 'ok' && mainDone(rec);
  if (S.ui.screen === 'main' && md && (!S.ui.mainWasDone || S.ui.justOverall) && itemsFor(rec.exercise, 'band').length && !bandDone(rec)) {
    S.ui.screen = 'band';
  }
  S.ui.mainWasDone = md;
  S.ui.justOverall = false;
  tutCueSync();
  if (recDone(rec) && !S.ui.fixing) return finishVideo();
  renderPanel();
}
/* 위에서부터 차례로만 열린다(추가 요구 13 R) — 이미 답한 줄 · 지금 차례인 줄만 열린다 GUARD:seq */
function seqOpen(answeredAlready, isTarget) { return !CONFIG.sequential_rows || !!answeredAlready || !!isTarget; }
function seqTarget(rec) { return rec && rec.status === 'in_progress' ? nextTarget(rec, S.ui) : null; }
function canAnswer() { const rec = S.cur && S.cur.rec; return !!rec && rec.status === 'in_progress'; }
function pickView(code) { if (!canAnswer()) return; noteInput(); S.cur.rec.view = code; answered(); }
function pickJudg(v) {
  if (!canAnswer() || !answersUnlocked(S.cur.rec)) return;
  { const tg = seqTarget(S.cur.rec); if (!seqOpen(S.cur.rec.judgeability || S.ui.hard, tg && (tg.row === 'judg' || tg.row === 'jreason'))) return; }
  noteInput();
  const rec = S.cur.rec;
  if (v === 'ok') { S.ui.hard = false; rec.judgeability = 'ok'; answered(); return; }
  S.ui.hard = true;
  if (rec.judgeability === 'ok') rec.judgeability = null;
  answered();
}
function pickJReason(code) { if (!canAnswer() || !answersUnlocked(S.cur.rec) || !seqOpen(S.cur.rec.judgeability, S.ui.hard)) return; noteInput(); S.cur.rec.judgeability = code; answered(); }
function storeOf(screen) { return screen === 'band' ? S.cur.rec.band : S.cur.rec.items; }
function mainItemsDone() { const rec = S.cur.rec; return itemsFor(rec.exercise, 'main').every((it) => gradeDone(rec.items[it.id])); }
function pickGrade(screen, id, code) {
  if (!canAnswer() || !answersUnlocked(S.cur.rec) || !(S.cur.rec.judgeability || S.cur.rec.adj)) return; /* 조정 기록에는 판정 가능 칸이 없다 */
  { const tg = seqTarget(S.cur.rec); if (!seqOpen(storeOf(screen)[id], tg && tg.id === id)) return; }
  noteInput();
  storeOf(screen)[id] = { grade: code, reason: null };
  answered();
}
function pickReason(screen, id, reason) {
  if (!canAnswer()) return;
  noteInput();
  storeOf(screen)[id] = { grade: 'na', reason };
  answered();
}
function clearNa(screen, id) { if (!canAnswer()) return; noteInput(); delete storeOf(screen)[id]; answered(); }
function pickOverall(code) {
  if (!canAnswer() || !answersUnlocked(S.cur.rec) || !(S.cur.rec.judgeability || S.cur.rec.adj)) return;
  { const tg = seqTarget(S.cur.rec); if (!seqOpen(S.cur.rec.overall, tg && tg.row === 'overall')) return; }
  noteInput();
  S.cur.rec.overall = { value: code, reason: null };
  if (code !== 'na') S.ui.justOverall = true;
  answered();
}
function pickOverallReason(reason) { if (!canAnswer()) return; noteInput(); S.cur.rec.overall = { value: 'na', reason }; S.ui.justOverall = true; answered(); }

/* 마지막 답을 누르면 저절로 다음 영상(D-6) — «다음» 단추 없음 */
function finishVideo(force) {
  const rec = S.cur.rec;
  if (rec.status !== 'in_progress' || !answersUnlocked(rec) || !recDone(rec)) return;
  if (S.ui.fixing && !force) return;
  if (!rec.adj) { /* 조정 기록은 물은 것만 담는다(판정 가능 칸이 없어 지우지 않는다) */
    const asked = itemsAsked(rec);
    rec.items_asked = asked;
    if (!asked) { rec.items = {}; rec.overall = null; rec.band = {}; }
  }
  dwellTick();
  rec.status = 'done'; rec.step = 'end'; rec.finished_at = iso(); delete rec.fixing;
  rec.op_ms = Math.round(performance.now() - S.cur.openedAt);
  if (!S.practice) S.prev = { bi: S.cur.bi, i: S.cur.i, key: recKey(rec.video_id, rec.copy_version) };
  save();
  renderPanel();
  const f = $('#flash'); if (f) { f.textContent = '저장했습니다 ✓'; f.hidden = false; }
  if (S.player) S.player.video.pause();
  S.flashT = setTimeout(() => { if (S.practice) return tutVideoEnded(); goToWork(); }, CONFIG.done_flash_ms);
}
/* «방금 영상 고치기» — 바로 앞 영상 하나 · 새 영상에서 아무것도 누르기 전까지(D-6) · 고친 사실과 앞 답을 남긴다 */
function canFixPrev() {
  if (!CONFIG.allow_fix_previous_video || S.practice || !S.prev || !S.progress || !S.manifest) return false;
  if (S.cur && S.cur.touched) return false;
  const r = S.progress.records[S.prev.key];
  if (!r || r.status !== 'done') return false;
  const pb = S.progress.bundles[S.manifest.bundles[S.prev.bi].id] || {};
  return !pb.exported_at;
}
function fixPrevious() {
  if (!canFixPrev()) return;
  const r = S.progress.records[S.prev.key];
  r.edits = (r.edits || []).concat([{ at: iso(), before: clone({ view: r.view, judgeability: r.judgeability, items: r.items, overall: r.overall, band: r.band, finished_at: r.finished_at }) }]);
  r.status = 'in_progress'; r.finished_at = null; r.step = 'main'; r.fixing = true;
  const { bi, i } = S.prev;
  S.prev = null;
  showVideo(bi, i, { fixing: true });
}

/* ---------- 키보드 — 가르치지 않는다(D-8). 숫자 = 도드라진 줄의 단추(왼쪽부터) · 스페이스 = 멈춤/재생(옛 설정은 다시 보기/멈춤) · ← → = 한 장면 ---------- */
function onKey(e) {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const dlg = $('#dlg');
  if (dlg.open) return;
  const t = e.target;
  if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')) return;
  if (!S.cur || !S.player) {
    if (e.key === 'Enter' && S.homeAct && document.body.contains(S.homeAct)) { e.preventDefault(); S.homeAct.click(); }
    return;
  }
  const rec = S.cur.rec;
  const k = e.key;
  if (k === ' ') { e.preventDefault(); noteInput(); if (LOOP || S.player.fullActive) togglePause(); else startFullPlay(); return; }
  if (k === 'ArrowRight') { e.preventDefault(); noteInput(); stepFrame(1); return; }
  if (k === 'ArrowLeft') { e.preventDefault(); noteInput(); stepFrame(-1); return; }
  if (rec.status !== 'in_progress') return;
  if (/^[1-9]$/.test(k)) {
    e.preventDefault();
    S.ptr = null; /* 키로 답하면 정의 칸은 지금 답할 줄을 따른다(마우스를 다시 움직이면 그 줄로) */
    const row = document.querySelector('.row.next');
    const btn = row && row.querySelector(`.obtn[data-key="${k}"]`);
    if (btn && !btn.disabled) btn.click();
  }
}
document.addEventListener('keydown', onKey, true);

/* ---------- 얼굴 신고(3-4 더함 ③ · E-5) ---------- */
function openFlagDialog() {
  if (!S.cur || S.cur.rec.status !== 'in_progress') return;
  const wasPlaying = S.player && !S.player.video.paused;
  if (wasPlaying) S.player.video.pause();
  const d = $('#dlg'); d.textContent = '';
  d.append(h('h2', { text: '얼굴이 보입니까?' }),
    h('p', { text: RUBRIC.face_definition }),
    h('p', { class: 'muted', text: '신고하면 이 영상의 판정이 멈추고 다음 영상으로 갑니다.' }),
    h('div', { class: 'row end' },
      h('button', { class: 'btn big', type: 'button', id: 'flag-cancel', onclick: () => { d.close(); if (wasPlaying && S.player) S.player.video.play(); } }, '취소'),
      h('button', { class: 'btn danger big', type: 'button', id: 'flag-confirm', onclick: () => { d.close(); doFlag(); } }, '신고하기')));
  d.showModal();
}
async function doFlag() {
  const rec = S.cur.rec;
  if (rec.status !== 'in_progress') return;
  const name = flagFileName(rec.video_id, rec.copy_version);
  if (S.player) { S.player.video.pause(); S.player.fullActive = false; }
  dwellTick();
  S.cur.touched = true;
  rec.status = 'flagged'; rec.face_flag = true; rec.face_flag_at = iso(); rec.finished_at = rec.face_flag_at; rec.flag_file = name;
  if (!S.practice && S.src.kind === 'server') save(); /* 서버가 표식을 만든다 */
  else if (!S.practice) {
    save();
    try {
      if (S.src.canWrite) await S.src.writeText(`올리기/${name}`, '');
      else download(name, '', 'application/octet-stream');
    } catch (e) { download(name, '', 'application/octet-stream'); }
  }
  S.prev = null;
  renderPanel();
  const fb = $('#btn-flag'); if (fb) fb.disabled = true;
  const fp = $('#btn-fixprev'); if (fp) fp.disabled = true;
  S.flashT = setTimeout(() => { if (S.practice) return tutVideoEnded(); goToWork(); }, S.src && S.src.kind !== 'server' && !S.practice ? CONFIG.flag_flash_ms * 2 : CONFIG.flag_flash_ms);
}

/* ------------------------------------------------------------------ 묶음 끝 — AI 확인 한 번(C-2) · 결과 꼴(로컬 판 · 서버 내보내기 같음) */
function buildResults(forBundleId) {
  const m = S.manifest, p = S.progress;
  const records = [];
  for (const b of m.bundles) for (const vid of b.videos) {
    const r = p.records[recKey(vid, m.videos[vid].copy_version)];
    if (r) records.push(clone(r));
  }
  return {
    schema: RESULT_SCHEMA,
    exported_at: iso(),
    export_for_bundle: forBundleId,
    rater: m.rater,
    package_id: m.package_id,
    tool: { version: BUILD.tool_version, sha256_in_manifest: m.tool_sha256 || null, sha256_measured: S.toolCheck.measured, match: S.toolCheck.match, note: S.toolCheck.note || null },
    rubric: { id: RUBRIC.rubric_id, version: RUBRIC.version, sha256: BUILD.rubric_sha256, sha256_in_manifest: m.rubric_sha256 },
    config: { sha256: BUILD.config_sha256, values: CONFIG },
    storage_mode: S.src.kind,
    sync_check: S.sync,
    break_ms_total: p.break_ms_total || 0,
    bundles: m.bundles.map((b) => ({ bundle: b.id, title: b.title, n_videos: b.videos.length, ...(p.bundles[b.id] || {}) })),
    records,
  };
}
function csvEscape(v) { if (v === null || v === undefined) return ''; const s = String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }
function buildCsv(res) {
  const itemIds = RUBRIC.items.map((it) => it.id);
  const head = ['rater', 'bundle', 'seq', 'video_id', 'copy_version', 'exercise', 'status', 'view', 'judgeability', 'items_asked'];
  for (const id of itemIds) head.push(`${id}_grade`, `${id}_reason`);
  head.push('overall', 'overall_reason', 'face_flag', 'started_at', 'finished_at', 'dwell_ms', 'break_ms', 'full_plays_started', 'full_plays_completed', 'frame_moves', 'n_edits');
  const rows = [head.join(',')];
  for (const r of res.records) {
    const row = [res.rater, r.bundle, r.seq, r.video_id, r.copy_version, r.exercise, r.status, r.view, r.judgeability, r.items_asked];
    for (const id of itemIds) { const a = (r.items && r.items[id]) || (r.band && r.band[id]) || {}; row.push(a.grade, a.reason); }
    row.push(r.overall && r.overall.value, r.overall && r.overall.reason, r.face_flag, r.started_at, r.finished_at, r.dwell_ms, r.break_ms, r.full_plays_started, r.full_plays_completed, r.frame_moves, (r.edits || []).length);
    rows.push(row.map(csvEscape).join(','));
  }
  return '﻿' + rows.join('\n') + '\n';
}
/* 서버 시각(UTC) → Asia/Seoul «11월 14일 17:14» (브라우저 지역과 상관없이) */
function seoulTime(s) {
  const ms = s ? Date.parse(s) : nowMs();
  const d = new Date((isNaN(ms) ? nowMs() : ms) + 9 * 3600000);
  const p2 = (n) => String(n).padStart(2, '0');
  return `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일 ${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}`;
}
function renderBundleEnd(bi) {
  const m = S.manifest, b = m.bundles[bi];
  let done = 0, flagged = 0;
  for (const vid of b.videos) { const r = S.progress.records[recKey(vid, m.videos[vid].copy_version)]; if (r && r.status === 'done') done++; if (r && r.status === 'flagged') flagged++; }
  if (S.src.kind === 'server') {
    /* 서버 판 — 판정은 이미 모두 저장됐다(편 끝 · 묶음 끝은 서버가 적는다 · G-1). 남은 것은 AI 확인 한 번뿐 · 누르지 않고 닫아도 판정은 남는다 */
    const app = page(); renderHeader('end');
    const btn = h('button', { class: 'btn primary big', type: 'button', id: 'btn-aiok', onclick: () => { if (aiConfirmOk(true)) doExport(bi); } }, '판정에 AI 도구를 쓰지 않았습니다');
    app.append(h('div', { class: 'card msg', id: 'bundle-end' },
      h('h1', { text: `${b.videos.length}편 — 모두 저장되었습니다 ✓` }),
      h('p', { class: 'muted', id: 'saved-at', text: `판정 ${done}편${flagged ? ` · 얼굴 신고 ${flagged}편` : ''} · 저장 ${seoulTime(S.lastSave)}` }),
      h('p', { class: 'lead', text: '마지막으로 하나만 확인해 주세요 — 영상을 AI 도구에 넣거나 AI 에게 판정을 묻지 않았습니까?' }),
      h('div', { class: 'row' }, btn), opNote()));
    S.homeAct = btn;
    return;
  }
  const app = page(); renderHeader('end');
  const cb = h('input', { type: 'checkbox', id: 'ai-confirm' });
  const btn = h('button', { class: 'btn primary big', type: 'button', id: 'btn-export', disabled: true }, S.src.kind === 'server' ? '확인' : '확인하고 결과 내보내기');
  cb.addEventListener('change', () => { btn.disabled = !aiConfirmOk(cb.checked); });
  btn.addEventListener('click', () => { if (!aiConfirmOk(cb.checked)) return; doExport(bi); });
  app.append(h('div', { class: 'card msg', id: 'bundle-end' },
    h('h1', { text: `${b.videos.length}편을 마쳤습니다` }),
    h('p', { class: 'muted', text: `판정 ${done}편${flagged ? ` · 얼굴 신고 ${flagged}편` : ''}` }),
    h('label', { class: 'checkline', for: 'ai-confirm' }, cb, h('span', null, h('b', { text: '판정에 AI 도구를 쓰지 않았다' }), h('br'), h('span', { class: 'small muted', text: '영상을 AI 도구에 넣거나 AI 에게 판정을 묻지 않았습니다.' }))),
    h('div', { class: 'row' }, btn), opNote()));
}
async function doExport(bi) {
  const m = S.manifest, b = m.bundles[bi];
  const now = nowMs();
  const pb = S.progress.bundles[b.id] = S.progress.bundles[b.id] || {};
  pb.ai_confirm = true; pb.ai_confirm_at = iso(now);
  if (!pb.exported_at) pb.exported_at = iso(now);
  pb.last_exported_at = iso(now);
  pb.export_count = (pb.export_count || 0) + 1;
  S.prev = null;
  await save();
  let extra = null;
  if (S.src.kind !== 'server') { /* 로컬 판만 — 결과 파일(C-4) */
    const res = buildResults(b.id);
    const base = `결과_${m.rater}_${b.id}_${stamp(now)}`;
    const json = JSON.stringify(res, null, 1);
    let where;
    if (S.src.canWrite) {
      try {
        await S.src.writeText(`결과/${base}.json`, json);
        if (CONFIG.export_csv_too) await S.src.writeText(`결과/${base}.csv`, buildCsv(res));
        where = '고른 폴더 안 «결과» 폴더';
      } catch (e) { download(base + '.json', json, 'application/json'); where = '내려받기 폴더'; }
    } else { download(base + '.json', json, 'application/json'); where = '내려받기 폴더'; }
    extra = h('div', { class: 'banner info', id: 'export-notice' }, '결과 파일 ', h('span', { class: 'mono', id: 'export-name', text: base + '.json' }), ` 을(${where}) 올리기 링크에 올려 주세요.`);
  } else extra = h('div', { class: 'banner info small', id: 'export-notice' }, S.queue.length ? `아직 보내지 못한 답 ${S.queue.length}개는 연결되면 저절로 보냅니다.` : `모두 저장되었습니다 ✓ (${seoulTime(S.lastSave)}) 창을 닫으셔도 됩니다.`);
  const w = workState();
  if (w.bi === null && w.all && S.src.kind === 'server' && !S.adjMode) {
    /* 마지막 묶음을 냈다 — 서버가 받은 뒤 조정 묶음이 열렸으면 «이어서 하기»(열리지 않았으면 지금 화면 그대로 · 다음에 링크를 열면 이어진다) */
    const A = await adjFetch();
    if (A && A.state === 'open') {
      const app = page(); renderHeader('done');
      const go = h('button', { class: 'btn primary big', type: 'button', id: 'btn-continue', onclick: () => { adjEnter(); } }, '이어서 하기');
      app.append(msgBox('finished', '모두 저장되었습니다 ✓', h('p', { class: 'lead', id: 'finished-text', text: '고맙습니다. 이어서 «조정 묶음»(판정이 갈린 영상 다시 보기)이 있습니다. 그만하시려면 창을 닫으셔도 됩니다 — 같은 링크로 이어 하실 수 있습니다.' }),
        h('div', { class: 'banner info small', id: 'export-notice' }, `모두 저장되었습니다 ✓ (${seoulTime(S.lastSave)})`), go, opNote()));
      S.homeAct = go;
      return;
    }
  }
  if (w.bi !== null) {
    /* 다음 묶음이 지금 열려 있다 — 이어 하거나 창을 닫는다 */
    const app = page(); renderHeader('done');
    const go = h('button', { class: 'btn primary big', type: 'button', id: 'btn-continue', onclick: () => goToWork() }, '이어서 하기');
    app.append(msgBox('finished', S.src.kind === 'server' ? '모두 저장되었습니다 ✓' : '이 묶음을 마쳤습니다', h('p', { class: 'lead', id: 'finished-text', text: '고맙습니다. 그만하시려면 창을 닫으셔도 됩니다 — 같은 링크로 이어 하실 수 있습니다.' }), extra, go));
    S.homeAct = go;
    return;
  }
  renderFinished(w, extra);
}

/* ------------------------------------------------------------------ 따라 하기(E) — 진짜 화면 · 합성 연습 영상 한 편을 상황마다 다시 쓴다 · 기록하지 않는다
   차례와 글은 guide/voice/cues.json(메인이 만든 음성 목록)을 따른다:
   0 인사(w01) → 1 보통의 영상(p01~p05 · 평가자가 처음부터 끝까지) → 2 판정하기 어려운 영상(s2) → 3 한 항목만 알 수 없을 때(s3)
   → 4 영상을 멈추고 한 장면씩(s4 · 옛 설정은 다시 보기 · 한 장면씩) → 5 잘못 눌렀을 때(s5) → 6 얼굴이 보일 때(s6) → 7 끝(s7 · 음성이 끝나면 «시작»)
   상황 2~6 은 도드라진 단추만 눌린다(다른 단추는 그 동안 듣지 않는다) — 누르면 다음 안내로. */
function tutItem1() { const pv = S.practiceVideos && Object.values(S.practiceVideos)[0]; const it = pv && itemsFor(pv.exercise, 'main')[0]; return it ? it.id : ''; }
function tutDonePreset(seen, view) {
  const pv = (GUIDE.practice || [])[0]; const ex = pv ? pv.exercise : 'arm';
  const items = {}, band = {};
  for (const it of itemsFor(ex, 'main')) items[it.id] = { grade: SCALE.levels[0].code, reason: null };
  for (const it of itemsFor(ex, 'band')) band[it.id] = { grade: (it.options || SCALE.levels)[0].code, reason: null };
  return Object.assign({}, seen, { view, judgeability: 'ok', items, overall: { value: RUBRIC.overall.options[0].code, reason: null }, band });
}
function tutScenarios() {
  const view = RUBRIC.view.options[0].code, id1 = tutItem1();
  const seen = { view, watched_full: true, full_plays_started: 1, full_plays_completed: 1 };
  const row1 = `.row.item[data-item="${id1}"]`;
  return {
    2: { cue: 's2', preset: Object.assign({}, seen), steps: ['.row.judg .hardbtn', '.row.jreasons .obtn'] },
    3: { cue: 's3', preset: Object.assign({ judgeability: 'ok' }, seen), steps: [`${row1} .obtn.na`, `${row1} .obtn.reason`] },
    4: { cue: 's4', preset: Object.assign({}, seen), steps: LOOP ? ['#btn-pause', '#btn-next', '#btn-pause'] : ['#btn-full', '#btn-next'] }, /* 되풀이 재생이면 멈춤 → 한 장면 ▶ → ▶ 재생(S-4) */
    5: { cue: 's5', preset: Object.assign({ judgeability: 'ok', items: { [id1]: { grade: SCALE.levels[0].code, reason: null } } }, seen),
      steps: [`${row1} .obtn[data-key="2"]`, '#btn-fixprev', '#btn-fixnext, .row.fixdone .obtn'],
      onStep: { 1: () => { /* 다음 영상으로 넘어간 꼴 — 아무것도 누르기 전이라 «방금 영상 고치기»가 켜져 있다 */
        showVideo(0, 0, { holdPlay: !LOOP });
        const fp = $('#btn-fixprev'); if (fp) fp.disabled = false;
        tutHl();
      }, 2: () => { /* 앞 영상을 다시 연 꼴(고치는 화면) — 다 답한 기록 · 위쪽과 맨 아래 «다음 영상으로 ▶»(추가 요구 9 M-3 · 음성 «고친 뒤 다음 영상으로») */
        showVideo(0, 0, { holdPlay: !LOOP, fixing: true, preset: tutDonePreset(seen, view) });
        tutHl();
      } } },
    6: { cue: 's6', preset: Object.assign({}, seen), steps: ['#btn-flag', '#flag-confirm'] },
  };
}
/* mode: 'first'(처음 · 인사부터) · 'again' · only = 상황 번호 하나만(도움말에서 · 끝나면 하던 영상으로 그대로 · F-4) */
function startTutorial(again, only) {
  const pv = (GUIDE.practice || [])[0];
  if (!pv) { if (S.progress) { S.progress.tutorial_done_at = S.progress.tutorial_done_at || iso(); save(); } return goToWork(); }
  const ret = S.cur && !S.practice ? { bi: S.cur.bi, i: S.cur.i } : null;
  if (S.cur && !S.practice) stopPlayer();
  if (!S.practice) pfFirst(ret); /* 따라 하기 뒤에 열 실제 영상(처음 = 첫 영상 · 도움말에서 다시 = 하던 영상)을 그동안 받아 둔다(Y-1) */
  S.tut = { scen: 0, step: 0, again: !!again, only: only || null, ret, startedAt: performance.now(), started_at: iso(), cue: null, voice: null, cues: [], clicks: 0, skipped: [], done: [] };
  S.practice = true;
  S.practiceVideos = { [pv.id]: pv };
  S.practiceBundle = { id: 'practice', title: '연습', videos: [pv.id] };
  if (only === 7) return tutorialOutro();
  if (only && only >= 2) return tutScenario(only);
  if (only === 1) { S.tut.scen = 1; return showVideo(0, 0, {}); }
  showVideo(0, 0, { holdPlay: true });
  playCue('w01').then(() => { if (S.tut && S.tut.scen === 0) startFullPlay(); });
}
function tutSkip() {
  const t = S.tut; if (!t) return;
  const n = Math.max(1, t.scen);
  t.skipped.push(n);
  if (t.only) return tutReturn();
  tutScenario(n + 1);
}
function tutEndAll() {
  const t = S.tut; if (!t) return;
  for (let n = Math.max(1, t.scen); n <= 6; n++) if (!t.skipped.includes(n)) t.skipped.push(n);
  tutorialOutro();
}
function tutLog(completed) {
  const t = S.tut; if (!t || !S.progress) return;
  const e = { mode: t.only ? 'single' : (t.again ? 'again' : 'first'), only: t.only, started_at: t.started_at, ended_at: iso(), skipped: t.skipped.slice(), completed: !!completed };
  S.progress.tutorial_log = (S.progress.tutorial_log || []).concat([e]).slice(-50); /* 시각 · 건너뛴 상황만 — 연습의 답은 남기지 않는다(F-6) */
}
/* 상황 하나만 다시 본 뒤 — 하던 실제 영상으로 그대로(답 · 재생 횟수 · 잠김을 바꾸지 않는다: 자동 재생하지 않는다) */
function tutReturn() {
  const t = S.tut; if (!t) return goToWork();
  tutLog(true);
  stopVoice(); clearTimeout(t.nextT); clearTimeout(S.flashT);
  S.tut = null; S.practice = false;
  if (!S.progress) return SERVER ? bootServer() : renderStartLocal();
  save();
  if (t.ret) return showVideo(t.ret.bi, t.ret.i, { holdPlay: true });
  goToWork();
}
/* 연습 영상이 끝났다(저장 깜박임 · 신고 뒤) — 상황 1 만 여기서 다음으로 간다(2~6 은 단추가 넘긴다) */
function tutVideoEnded() {
  if (!S.tut) return goToWork();
  if (S.tut.scen === 1) { S.tut.done.push(1); if (S.tut.only) return tutReturn(); tutScenario(2); }
}
function tutScenario(n) {
  if (!S.tut) return;
  clearTimeout(S.tut.nextT);
  if (n >= 7) return tutorialOutro();
  const sc = tutScenarios()[n];
  S.tut.scen = n; S.tut.step = 0;
  showVideo(0, 0, { holdPlay: !LOOP, preset: sc.preset });
  playCue(sc.cue);
  tutHl();
}
function tutWantSel() {
  const t = S.tut; if (!t || t.scen < 2 || t.scen > 6) return null;
  return tutScenarios()[t.scen].steps[t.step] || null;
}
function tutHl() {
  document.querySelectorAll('.hl').forEach((e) => e.classList.remove('hl'));
  const sel = tutWantSel(); if (!sel) return;
  const els = Array.from(document.querySelectorAll(sel)).filter((e) => !e.closest('dialog:not([open])'));
  if (!els.length && S.tut.step > 0 && !S.tut.pending) { S.tut.step = 0; return tutHl(); } /* 창을 닫는 등으로 그 단추가 사라졌으면 그 상황의 첫 단추로 */
  els.forEach((e) => e.classList.add('hl'));
}
function tutStepDone() {
  const t = S.tut; if (!t) return;
  t.pending = false;
  const sc = tutScenarios()[t.scen];
  t.step += 1;
  if (t.step >= sc.steps.length) {
    document.querySelectorAll('.hl').forEach((e) => e.classList.remove('hl'));
    const n = t.scen + 1;
    t.done.push(t.scen);
    t.nextT = setTimeout(() => { if (S.tut && S.tut.scen === n - 1) { if (S.tut.only) tutReturn(); else tutScenario(n); } }, CONFIG.done_flash_ms + 300);
    return;
  }
  if (sc.onStep && sc.onStep[t.step]) sc.onStep[t.step]();
  tutHl();
}
/* 상황 2~6 — 도드라진 단추만 받는다(도움말 · 소리 끄기 · 단축키는 늘 된다) */
document.addEventListener('click', (e) => {
  const t = S.tut;
  if (!t) return;
  const el = e.target && e.target.closest ? e.target.closest('button, input, label, summary, a') : null;
  if (!el) return;
  t.clicks += 1;
  if (t.scen < 2 || t.scen > 6) return;
  if (el.closest('#btn-help, #btn-mute, #help-close, #help-criteria, #keys-close, #btn-keys, #btn-tutskip, #btn-tutend')) return;
  const sel = tutWantSel();
  if (sel && el.matches(sel) && !el.disabled) { t.pending = true; setTimeout(tutStepDone, 0); return; }
  e.preventDefault(); e.stopImmediatePropagation();
}, true);
document.addEventListener('close', () => { if (S.tut) tutHl(); }, true); /* 확인 창을 닫으면(Esc 포함) 그 상황의 첫 단추로 */
function tutorialOutro() {
  if (!S.tut) return goToWork();
  clearTimeout(S.flashT);
  S.tut.scen = 7;
  stopPlayer();
  const app = $('#app'); app.textContent = ''; app.className = 'page tut-outro';
  S.cur = null; S.homeAct = null;
  renderHeader('start');
  /* 끝 화면(F-2) — 글 한 줄 + 단추 하나. 단추는 바로 보인다(음성은 들어도 되고 안 들어도 된다) */
  const back = S.tut.only || S.tut.again;
  const go = h('button', { class: 'btn primary huge', type: 'button', id: 'btn-begin', onclick: () => { if (S.tut && (S.tut.only || S.tut.ret)) tutReturn(); else endTutorial(); } }, back ? '돌아가기' : '실제 판정 시작');
  app.append(h('div', { class: 'card msg', id: 'tut-outro' }, h('h1', { text: '연습 끝' }),
    h('p', { class: 'lead', id: 'outro-text', text: '여기부터는 실제 판정입니다. 누르는 답이 그대로 저장됩니다.' }),
    h('div', { class: 'caption big', id: 'caption' }), h('div', { class: 'row', id: 'outro-acts' }, go)));
  S.homeAct = go;
  playCue('s7');
}
function endTutorial() {
  stopVoice();
  if (S.tut) { clearTimeout(S.tut.nextT); tutLog(S.tut.skipped.length === 0); }
  S.tut = null; S.practice = false;
  if (S.progress && !S.progress.tutorial_done_at) S.progress.tutorial_done_at = iso();
  if (!S.progress) return SERVER ? bootServer() : renderStartLocal();
  save();
  goToWork();
}

/* ------------------------------------------------------------------ 도움말 · 단축키 */
/* 도움말의 «문항 정의» 목록(11-15) — 지금 영상의 운동에서 판정 화면에 나오는 줄 차례 그대로(카메라 · 판정할 수 있나 · 문항 · 전체 · 범위) · 이름 + 정의 전문 ·
   자리표시는 뺀다. 영상이 없는 화면(시작 · 묶음 끝)은 목록 없이 한 줄 */
function allDefsPlaceholder() { return [RUBRIC.view.definition, J.definition, RUBRIC.overall.definition].concat(RUBRIC.items.map((it) => it.definition)).every(isPlaceholderDef); }
function helpDefEntries() {
  const ex = S.cur && S.cur.rec && S.cur.rec.exercise;
  if (!ex) return null;
  if (S.cur.rec.adj) return adjTargets(S.cur.rec).map((t) => adjSpec(t.id, ex)).filter((sp) => sp && !isPlaceholderDef(sp.def)).map((sp) => ({ name: sp.name, def: sp.def })); /* 조정 — 지금 묻는 물음만 */
  return [{ name: RUBRIC.view.question, def: RUBRIC.view.definition }, { name: J.question, def: J.definition }]
    .concat(itemsFor(ex, 'main').map((it) => ({ name: it.label || '', def: it.definition })), [{ name: RUBRIC.overall.question, def: RUBRIC.overall.definition }],
      itemsFor(ex, 'band').map((it) => ({ name: it.label || '', def: it.definition })))
    .filter((r) => !isPlaceholderDef(r.def));
}
function openHelp() {
  const d = $('#dlg'); d.textContent = '';
  const wasPlaying = S.player && !S.player.video.paused;
  if (wasPlaying) S.player.video.pause();
  const canRedo = !!S.progress && !S.tut;
  const scen = (GUIDE.scenarios || []).filter((s) => s.n >= 1 && s.n <= 7);
  const list = canRedo && !S.adjMode && scen.length ? h('div', { class: 'scenlist', id: 'help-scen' }, /* 따라 하기는 본 판정 화면을 가르친다 — 조정 묶음에서는 보이지 않는다 */ h('p', { class: 'small muted', text: '상황 하나를 다시 볼 수 있습니다(소리가 납니다). 끝나면 하던 영상으로 그대로 돌아옵니다.' }),
    ...scen.map((s) => h('button', { class: 'btn scen', type: 'button', 'data-scen': String(s.n), onclick: () => { d.close(); startTutorial(true, s.n); } }, `${s.n}. ${s.title.replace(/^상황 \d+ — /, '')}`))) : null;
  const restart = canRedo && S.src && S.src.kind === 'server' && S.allowRestart
    ? h('button', { class: 'btn danger', type: 'button', id: 'help-restart', onclick: async () => { d.close(); await restartAll(); } }, '처음부터 다시 하기(연습용 링크)') : null;
  const allPh = allDefsPlaceholder();
  const ents = allPh ? null : helpDefEntries();
  const defs = ents && ents.length ? h('div', { class: 'helpdefs', id: 'help-defs' }, h('h3', { text: '문항 정의' }),
    h('dl', { class: 'deflist' }, ents.flatMap((r) => [h('dt', { text: r.name }), h('dd', { text: r.def })]))) : null;
  const note = allPh ? ' — 문항 정의는 아직 자리표시입니다.' : (defs ? '' : ' — 문항 정의는 판정 화면에서 도움말을 누르면 보입니다.');
  d.classList.toggle('helpwide', !!defs);   /* 정의 목록이 있으면 넓은 창(한 정의 = 한 줄 · 스크롤 0) */
  d.append(h('div', { class: 'help' }, h('h2', { text: '도움말' }),
    h('p', { class: 'lead', text: '영상을 끝까지 한 번 보시고, 오른쪽 물음을 위에서부터 차례로 누르시면 됩니다. 마지막 답을 누르면 다음 영상이 저절로 나옵니다.' }),
    h('p', { class: 'small', text: '잘못 눌렀으면 같은 줄을 다시 누르시고, 이미 넘어갔으면 위쪽 «방금 영상 고치기». 그만하실 때는 창을 닫으시면 됩니다 — 답은 누를 때마다 저장됩니다.' }),
    defs,
    list,
    h('div', { class: 'row end' }, restart, criteriaLink('help-criteria'),
      h('button', { class: 'btn primary big', type: 'button', id: 'help-close', onclick: () => { d.close(); } }, '닫기')),
    h('p', { class: 'small muted', id: 'help-ver', text: `도구 ${BUILD.tool_version} · 기준표 ${RUBRIC.version}${note}` })));
  d.addEventListener('close', () => { d.classList.remove('helpwide'); if (wasPlaying && S.player && !S.tut) S.player.video.play(); }, { once: true });
  d.showModal();
}
/* 연습용(test) 링크만 — 모든 묶음에 새 회차(앞 회차는 서버에 남는다 · G-4) */
async function restartAll() {
  await flushQueue();
  let ok = false;
  try { const r = await fetch('api/restart', { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-Rater-Tool': '1' }, body: '{}' }); ok = r.ok; } catch (e) { ok = false; }
  if (!ok) { alert('지금은 처음부터 다시 할 수 없습니다.'); return; }
  S.queue = []; await persistQueue();
  stopPlayer(); S.prev = null; S.cur = null;
  bootServer();
}
function openKeys() {
  const d = $('#dlg'); d.textContent = '';
  d.append(h('h2', { text: '단축키' }),
    h('ul', { class: 'keylist' }, h('li', { text: '숫자 1 · 2 · 3 · 4 — 도드라진 줄의 단추(왼쪽부터)' }), h('li', { text: LOOP ? '스페이스 — 멈춤 · 재생' : '스페이스 — 다시 보기 · 멈춤' }), h('li', { text: '← → — 한 장면' })),
    h('div', { class: 'row end' }, h('button', { class: 'btn primary big', type: 'button', id: 'keys-close', onclick: () => d.close() }, '닫기')));
  d.showModal();
}

/* 시험에서 읽는 묶음별 문 상태(본 판정 묶음 · 지금 보정 관문 값) — 묶음이 아직 없으면 null */
function gatesNow() {
  try {
    const m = S.adjMode ? S.mainManifest : S.manifest, p = S.adjMode ? S.mainProgress : S.progress;
    if (!m || !p) return null;
    const now = nowMs();
    return m.bundles.map((b, i) => bundleGate(m.bundles, i, p.bundles, now).state);
  } catch (e) { return null; }
}
/* 시험에서 읽는 창(도구 바이트는 평가자마다 같다 · 상태는 읽기 전용 사본) */
Object.defineProperty(window, '__raterTool', { value: Object.freeze({
  build: BUILD, classifyPath, bundleGate, calibRoles, findForbiddenKeys, frameTimeFor, frameIndexAt, mode: SERVER ? 'server' : 'local',
  state: () => clone({ mode: SERVER ? 'server' : 'local', queue: S.queue.length, rejected: S.rejected, clock_offset: CLOCK_OFFSET, cid: S.cid, rev: S.rev, resyncs: S.resyncs, pf: (S.pf || []).map((e) => ({ file: e.file, done: e.done, ms: e.ms, bytes: e.bytes })), pfWant: S.pfWant, net: S.player && S.player.net, streaming: !!(S.player && S.player.streaming),
    manifest_rater: S.manifest && S.manifest.rater, progress: S.progress, practice: S.practice, toolCheck: S.toolCheck, sync: S.sync, screen: S.ui.screen, hard: S.ui.hard,
    adj: S.adjMode, adj_state: S.adjData ? S.adjData.state : null, adj_rev: S.adjRev, calib: CALIB, gates: gatesNow(),
    target: S.cur && S.cur.rec.status === 'in_progress' ? nextTarget(S.cur.rec, S.ui) : null, tut: S.tut, muted: S.muted, canFixPrev: canFixPrev(),
    cur: S.cur && { bi: S.cur.bi, i: S.cur.i, vid: S.cur.vid, rec: S.cur.rec, frame: S.player && S.player.frame, fullActive: S.player && S.player.fullActive, touched: S.cur.touched, fixing: S.cur.fixing } }),
}) });

checkNarrow();
if (SERVER) bootServer(); else renderStartLocal();
})();
