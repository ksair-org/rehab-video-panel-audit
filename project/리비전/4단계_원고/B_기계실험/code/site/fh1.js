// FH1 — 두 경로(브라우저 · Python)가 똑같이 쓰는 프레임 해시. 정의는 sealed_run/lib/fh1.py 머리말과 한 줄씩 같다.
// 이 파일은 배포 페이지 코드를 바꾸지 않는다 — 하니스가 page.evaluate 로 넣는 계측(frame_guard.py 와 같은 방식)이다.
//   __fh1.vecFromRGBA(data, W, H)  : RGBA 바이트(getImageData) → 256 값
//   __fh1.install(video)           : seeked 때마다(페이지의 onseeked 보다 먼저 등록됨) 원 해상도로 그려 FH1 을 재고,
//                                    WebCodecs VideoFrame(video).timestamp 와 requestVideoFrameCallback 의 mediaTime 을 함께 남긴다.
//   __fh1.reset() · __fh1.read()
(() => {
  if (window.__fh1) return;
  const G = 16;
  function vecFromRGBA(d, W, H) {
    const out = new Uint8Array(G * G);
    let k = 0;
    for (let i = 0; i < G; i++) {
      const r0 = Math.floor(i * H / G), r1 = Math.floor((i + 1) * H / G);
      for (let j = 0; j < G; j++) {
        const c0 = Math.floor(j * W / G), c1 = Math.floor((j + 1) * W / G);
        let s = 0;
        for (let y = r0; y < r1; y++) {
          let p = (y * W + c0) * 4;
          for (let x = c0; x < c1; x++, p += 4) {
            s += (77 * d[p] + 150 * d[p + 1] + 29 * d[p + 2] + 128) >> 8;
          }
        }
        const n = (r1 - r0) * (c1 - c0);
        out[k++] = n ? Math.floor(s / n) : 0;
      }
    }
    return out;
  }
  function fnv(vec) {
    let h = 0x811c9dc5;
    for (let i = 0; i < vec.length; i++) { h ^= vec[i]; h = Math.imul(h, 16777619); }
    return ('00000000' + (h >>> 0).toString(16)).slice(-8);
  }
  function hex(vec) { let s = ''; for (let i = 0; i < vec.length; i++) s += ('0' + vec[i].toString(16)).slice(-2); return s; }
  const st = { v: null, cv: null, cx: null, rows: [], rvfc: [], err: null, armed: false };
  function arm(v) {
    if (st.armed) return;   // 콜백 사슬은 하나만(영상이 바뀌어도 이어진다 — 두 번 걸면 기록이 겹친다)
    if (!v.requestVideoFrameCallback) { st.err = 'no-rVFC'; return; }
    const cb = (now, md) => {
      st.rvfc.push({ mediaTime: md.mediaTime, presentedFrames: md.presentedFrames, ct: v.currentTime });
      v.requestVideoFrameCallback(cb);
    };
    v.requestVideoFrameCallback(cb);
    st.armed = true;
  }
  function install(v) {
    if (st.v === v) return 'already';
    st.v = v;
    st.cv = document.createElement('canvas');
    st.cx = st.cv.getContext('2d', { willReadFrequently: true });
    v.addEventListener('loadeddata', () => { try { arm(v); } catch (e) { st.err = String(e); } });
    v.addEventListener('seeked', () => {
      const row = { ct: v.currentTime, rs: v.readyState };
      try {
        const W = v.videoWidth, H = v.videoHeight;
        if (v.readyState >= 2 && W > 0 && H > 0) {
          if (st.cv.width !== W || st.cv.height !== H) { st.cv.width = W; st.cv.height = H; }
          st.cx.drawImage(v, 0, 0, W, H);
          const vec = vecFromRGBA(st.cx.getImageData(0, 0, W, H).data, W, H);
          row.fh1 = hex(vec); row.d = fnv(vec);
        }
        if (typeof VideoFrame !== 'undefined') {
          try { const f = new VideoFrame(v); row.vf_ts = f.timestamp; row.vf_dur = f.duration; f.close(); }
          catch (e) { row.vf_err = String(e).slice(0, 80); }
        }
      } catch (e) { row.err = String(e).slice(0, 120); }
      st.rows.push(row);
    });
    return 'installed';
  }
  window.__fh1 = {
    vecFromRGBA, fnv, hex, install,
    reset: () => { st.rows = []; st.rvfc = []; st.err = null; },
    read: () => ({ rows: st.rows, rvfc: st.rvfc, err: st.err, armed: st.armed }),
  };
})();
