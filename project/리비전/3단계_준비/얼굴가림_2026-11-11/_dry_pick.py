# 눈 확인 화면을 만들기 전에 칸 고르기(pick_cells)만 실제 자료에서 돌려 본다 — 그림을 만들지 않는다. 건수만 낸다.
import collections, os, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import m2_grid as G
from m2_common import ids_of
which = sys.argv[1]
K = collections.Counter(); tot = collections.Counter(); err = collections.Counter(); n = 0; per = []; t0 = time.time()
for vid in ids_of(which):
    try:
        cells, info = G.pick_cells(which, vid)
    except Exception as e:
        err[type(e).__name__ + ": " + str(e)[:80].replace(vid, "<id>")] += 1
        continue
    n += 1
    for c in cells:
        K[c[0]] += 1
    for k, v in info.items():
        tot[k] += int(v)
    per.append(len(cells))
per.sort()
print(f"{which}: 고른 영상 {n} · 오류 {sum(err.values())} · {time.time()-t0:.0f}초")
for k, v in err.most_common(5):
    print("  오류:", v, k)
print("  종류별 칸:", dict(sorted(K.items())))
print("  합계:", dict(sorted(tot.items())))
if per:
    print(f"  영상당 칸 수: 최소 {per[0]} · 중앙 {per[len(per)//2]} · 최대 {per[-1]} · 합 {sum(per)}")
