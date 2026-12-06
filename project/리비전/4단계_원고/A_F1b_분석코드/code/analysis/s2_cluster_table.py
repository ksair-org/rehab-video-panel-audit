"""S2 세션 군집 표(vid,cluster) — 담당 B 의 s2_flips 가 읽는다(B 출력_규격.md 8절 «받을 표»). 판정 자료 · 원 라벨을 읽지 않는다.

  python -B -m analysis.s2_cluster_table --videos <영상표.csv> --rowmap <vid,row_id CSV> --out <없는 새 파일>

- 영상표.csv 는 read_video_table 로 읽는다(row_id · exercise · session_coarse 등 허용 칸만 — 원 라벨 · 층 칸은 이름으로 버린다).
- cluster = 영상표의 session_coarse 그대로(재설계서 3-1 179행 거친 판). U4 의 S2 셈과 `U4/S2_세션군집표.csv`(row_id,cluster)와 같은 값이다.
- 잇는 표는 U4 의 `--rowmap` 과 같은 파일 · 같은 읽기(io_tool.read_rowmap — 빈 칸 · 같은 vid 두 줄이면 rc 2).
- 쓰는 꼴: UTF-8 · 머리 줄 `vid,cluster` · vid 차례 · 줄 끝 \\n. 군집이 빈(session_coarse 빈 칸) 영상은 줄을 빼고 그 수를 화면에 낸다.
- 화면에는 수만 낸다(vid · row_id · 군집 값을 찍지 않는다).
rc: 0 = 씀 · 2 = 입력 꼴(빈 칸 · 같은 vid 두 줄 · 잇는 표의 row_id 가 영상표에 없음 · 영상표에 없는 열 · --out 이 이미 있음).
"""
import argparse
import pathlib
import sys

from . import io_tool as io


def build_rows(video_table, rowmap):
    """→ (줄 목록 [(vid, cluster)], 점검 사전). 잇는 표의 row_id 가 영상표에 없으면 rc 2."""
    missing = sorted({rid for rid in rowmap.values() if rid not in video_table})
    if missing:
        raise io.InputError(f"잇는 표의 row_id {len(missing)}개가 영상표에 없다 — 잇는 표를 확인한다")
    rows, dropped = [], 0
    for vid in sorted(rowmap):
        c = str(video_table[rowmap[vid]].get("session_coarse") or "").strip()
        if not c:
            dropped += 1
            continue
        rows.append((vid, c))
    mapped = set(rowmap.values())
    check = {"rowmap_rows": len(rowmap), "rows_written": len(rows), "rows_dropped_no_cluster": dropped,
             "video_table_rows": len(video_table), "video_table_rows_without_vid": sum(1 for r in video_table if r not in mapped),
             "n_clusters": len({c for _, c in rows})}
    return rows, check


def main(argv=None):
    ap = argparse.ArgumentParser(description="S2 세션 군집 표(vid,cluster) — B s2_flips 용")
    ap.add_argument("--videos", required=True)
    ap.add_argument("--rowmap", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    try:
        if out.exists():
            raise io.InputError("--out 이 이미 있다 — 덮어쓰지 않는다(새 파일 이름을 준다)")
        log = {}
        vt = io.read_video_table(a.videos, log)
        lack = [h for h in ("row_id", "session_coarse") if h not in log["video_table"]["read"]]
        if lack:
            raise io.InputError(f"영상표에 {' · '.join(lack)} 칸이 없다")
        rm = io.read_rowmap(a.rowmap, log)
        if not {"vid", "row_id"} <= set(log["rowmap"]["read"]):
            raise io.InputError("잇는 표에 vid · row_id 칸이 없다")
        rows, check = build_rows(vt, rm)
    except io.InputError as e:
        print(f"rc {e.rc}: {e}", file=sys.stderr)
        return e.rc
    out.write_text("vid,cluster\n" + "".join(f"{v},{c}\n" for v, c in rows), encoding="utf-8")
    print(" · ".join(f"{k} {v}" for k, v in check.items()) + f" · 영상표 sha256 앞 16 {log['video_table']['file_sha256'][:16]}"
          f" · 잇는 표 sha256 앞 16 {log['rowmap']['file_sha256'][:16]} · 쓴 파일 sha256 앞 16 {io.sha256_file(out)[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
