// h3_score.js — 1차 판정 v2 특징(02_하니스/판정v2/features.py · common.py)과 H3 점수(G lib/features_h3.py h3_score)의 JS 판.
// 담당 H 초안(2026-11-15). 재설계서 v0.4 6-1 397행 «같은 정의를 Python 과 JS 로 둘 다 구현» · 398행 «Python 과 JS 둘 다».
// Python 원본을 한 줄씩 옮겼다(줄 번호는 Python 쪽). 브라우저에서도 돌도록 함수 안에는 Node 전용 코드가 없다.
// 정본은 Python(1차 사전고정 C 절 해시 · G 하니스가 두 파이프라인에 쓰는 코드)이다 — 이 파일은 대조용 짝이다.
'use strict';

// common.py 15행 — rawLM.p 의 순서(배포 페이지 LMK = [11,12,13,14,15,16,23,24,25,26,27,28])
const [LSH, RSH, LEL, REL, LWR, RWR, LHIP, RHIP, LKN, RKN, LAN, RAN] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
const LR_PAIRS = [[LSH, RSH], [LEL, REL], [LWR, RWR], [LHIP, RHIP], [LKN, RKN], [LAN, RAN]];   // common.py 18행
const DESWAP_KEYS = { arm: [LEL, REL, LWR, RWR], knee: [LKN, RKN, LAN, RAN] };                 // common.py 22행
const TRAVEL_FLOOR = 0.5;                                                                       // features.py 13행

function pq(a, q) {                       // common.py 25–36행 — 인덱스 floor(q(n−1)+0.5) = JS Math.round 꼴
  if (!a || a.length === 0) return null;
  const s = a.slice().sort((x, y) => x - y);
  const i = Math.min(s.length - 1, Math.max(0, Math.floor(q * (s.length - 1) + 0.5)));
  return s[i];
}
function median(a) { return pq(a, 0.5); } // common.py 39–42행(짝수 개여도 평균하지 않는다 — Python 과 같게)
function mid(a, b) { return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; }
function dist(a, b) { return Math.hypot(a[0] - b[0], a[1] - b[1]); }
function swapLR(p) {                      // common.py 53–58행
  const o = p.slice();
  for (const [l, r] of LR_PAIRS) { const t = o[l]; o[l] = o[r]; o[r] = t; }
  return o;
}
function deswap(frames, ex) {             // common.py 61–95행(world 없이)
  const [pL, pR, dL, dR] = DESWAP_KEYS[ex];
  const out = [];
  let prev = null;
  for (const [t, p0] of frames) {
    let p = p0.slice();
    if (prev !== null) {
      const keep = dist(p[pL], prev[pL]) + dist(p[pR], prev[pR]) + dist(p[dL], prev[dL]) + dist(p[dR], prev[dR]);
      const swap = dist(p[pR], prev[pL]) + dist(p[pL], prev[pR]) + dist(p[dR], prev[dL]) + dist(p[dL], prev[dR]);
      if (swap < keep) p = swapLR(p);
    }
    out.push([t, p]);
    prev = p;
  }
  return out;
}
function box(xs, ys) {                    // common.py 98–102행
  if (xs.length < 3) return 0.0;
  return 2 * Math.hypot(pq(xs, 0.75) - pq(xs, 0.25), pq(ys, 0.75) - pq(ys, 0.25));
}
function smooth(xs) {                     // features.py 36–42행
  const n = xs.length;
  if (n < 3) return xs.slice();
  const m = [xs[0]];
  for (let i = 1; i < n - 1; i++) m.push([xs[i - 1], xs[i], xs[i + 1]].sort((x, y) => x - y)[1]);
  m.push(xs[n - 1]);
  const o = [m[0]];
  for (let i = 1; i < n - 1; i++) o.push((m[i - 1] + m[i] + m[i + 1]) / 3);
  o.push(m[n - 1]);
  return o;
}

function features(d) {                    // features.py 16–25행(load) · 45–116행(features) — d = 좌표 덤프 JSON 객체
  if (!d || ('err' in d) || !d.rawLM || d.rawLM.length === 0) return null;
  const ar = d.aspect;
  let frames = d.rawLM.map(f => [f.t, f.p.map(q => [q[0] * ar, q[1], q[2]])]);
  const ex = d.ex;
  if (frames.length < 5) return null;
  frames = deswap(frames, ex);
  const TL = median(frames.map(([, p]) => dist(mid(p[LSH], p[RSH]), mid(p[LHIP], p[RHIP]))));
  if (!TL || TL < 1e-4) return null;
  const tip = ex === 'arm' ? [LWR, RWR] : [LAN, RAN];
  const ref = ex === 'arm' ? [LSH, RSH] : [LHIP, RHIP];
  const amps = [];
  for (const s of [0, 1]) {
    const xs = frames.map(([, p]) => (p[tip[s]][0] - p[ref[s]][0]) / TL);
    const ys = frames.map(([, p]) => (p[tip[s]][1] - p[ref[s]][1]) / TL);
    amps.push(box(xs, ys));
  }
  const s = amps[0] >= amps[1] ? 0 : 1;
  const T = frames.map(([t]) => t);
  const X = smooth(frames.map(([, p]) => (p[tip[s]][0] - p[ref[s]][0]) / TL));
  const Y = smooth(frames.map(([, p]) => (p[tip[s]][1] - p[ref[s]][1]) / TL));
  const travel = amps[s];
  const up = [], down = [];
  for (let i = 1; i < T.length - 1; i++) {
    const dt = T[i + 1] - T[i - 1];
    if (dt <= 0) continue;
    const vx = (X[i + 1] - X[i - 1]) / dt;
    const vy = (Y[i + 1] - Y[i - 1]) / dt;
    const sp = Math.hypot(vx, vy);
    (vy < 0 ? up : down).push(sp);
  }
  const den = Math.max(travel, TRAVEL_FLOOR);
  const upN = up.length ? pq(up, 0.95) / den : 0.0;
  const downN = down.length ? pq(down, 0.95) / den : 0.0;
  const f = { id: d.id, ex, TL, side: 'LR'[s], travel, upN, downN, n: frames.length,
              detRate: d.quality ? d.quality.detRate : undefined, gate: d.quality ? d.quality.gatePassed : undefined };
  if (ex === 'knee') {
    const kn = [LKN, RKN][s], hp = [LHIP, RHIP][s];
    const rel = frames.map(([, p]) => (p[kn][1] - p[hp][1]) / TL);
    f.kneeRise = pq(rel, 0.75) - pq(rel, 0.05);
  } else {
    let top = 0;
    for (let i = 1; i < Y.length; i++) if (Y[i] < Y[top]) top = i;      // min(range, key=Y) — 같으면 앞 프레임
    const asc = [], dsc = [];
    for (let i = 0; i <= top; i++) asc.push([Y[i], X[i]]);
    for (let i = top; i < Y.length; i++) dsc.push([Y[i], X[i]]);
    const gaps = [];
    if (asc.length >= 3 && dsc.length >= 3) {
      const lo = Math.max(Math.min(...asc.map(v => v[0])), Math.min(...dsc.map(v => v[0])));
      const hi = Math.min(Math.max(...asc.map(v => v[0])), Math.max(...dsc.map(v => v[0])));
      let b = lo;
      while (b < hi) {
        const a_ = asc.filter(([y]) => b <= y && y < b + 0.1).map(v => v[1]);
        const d_ = dsc.filter(([y]) => b <= y && y < b + 0.1).map(v => v[1]);
        if (a_.length && d_.length) gaps.push(Math.abs(median(a_) - median(d_)));
        b += 0.1;
      }
    }
    f.pathGap = gaps.length ? median(gaps) : 0.0;
  }
  return f;
}

function h3Score(f, spec) {               // G lib/features_h3.py 148–163행 — 반환 [점수 또는 null, 까닭]
  if (f === null || f === undefined) return [null, '특징 계산 불가(프레임 < 5 · 몸통 길이 0 · 자세 없음)'];
  const vals = [];
  for (const it of spec.features) {
    const x = f[it.name];
    if (x === null || x === undefined || (typeof x === 'number' && !Number.isFinite(x))) return [null, `특징 ${it.name} 없음`];
    if (!(it.scale && it.scale > 0)) throw new Error(`척도가 0 이하: ${it.name}`);
    vals.push(it.direction * (x - it.threshold) / it.scale);
  }
  if ((spec.combine === undefined ? 'max' : spec.combine) !== 'max') throw new Error('h3_score.combine 은 «max» 만(6-1 398행)');
  return [Math.max(...vals), ''];
}

if (typeof module !== 'undefined') module.exports = { pq, median, deswap, box, smooth, features, h3Score };

// 대조용 명령줄: node h3_score.js <좌표 폴더> <h3_score_제안.json> <출력 json>
// 파일 이름은 출력하지 않는다 — 정렬된 이름 목록의 sha256 만 남긴다(Python 쪽과 차례가 같은지 보려고).
if (typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) {
  const fs = require('fs'), path = require('path'), crypto = require('crypto');
  const [dir, propPath, outPath] = process.argv.slice(2);
  const prop = JSON.parse(fs.readFileSync(propPath, 'utf8'));
  const spec = prop.h3_score['추천'];
  const alt = prop.h3_score['선택지'][2].spec;
  const names = fs.readdirSync(dir).map(x => x.normalize('NFC')).filter(x => x.endsWith('.json'))
    .sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  const rows = [];
  for (const nm of names) {
    const d = JSON.parse(fs.readFileSync(path.join(dir, nm), 'utf8'));
    const f = features(d);
    const row = { f: f ? { ex: f.ex, TL: f.TL, side: f.side, travel: f.travel, upN: f.upN, downN: f.downN, n: f.n,
                           pathGap: f.pathGap === undefined ? null : f.pathGap, kneeRise: f.kneeRise === undefined ? null : f.kneeRise } : null };
    if (f && f.ex === 'arm') { row.score = h3Score(f, spec)[0]; row.score_alt = h3Score(f, alt)[0]; }
    rows.push(row);
  }
  const sha = crypto.createHash('sha256').update(names.join('\n')).digest('hex');
  fs.writeFileSync(outPath, JSON.stringify({ names_sha256: sha, n: names.length, rows }));
  console.log(`JS: 파일 ${names.length} · 특징 계산 ${rows.filter(r => r.f).length} · 팔 점수 ${rows.filter(r => r.score !== undefined).length}`);
}
