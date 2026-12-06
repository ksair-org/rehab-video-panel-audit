#!/bin/bash
# M2 한 바퀴: 계획 → 렌더 → 검증 → 닫기 (2026-11-11 밤). 숫자만 찍는다.
# 사용: m2_round.sh <wlu|controls> <갈래 수> [id 목록 파일 — 그 영상만 다시]
# 닫기의 종료코드: 0 = 닫힘(더 가릴 자리 없음) · 3 = 한 바퀴 더(다음 목록은 closure/<set>_changed.txt 를 복사해 넘긴다)
set -u
T="$(cd "$(dirname "$0")" && pwd)"
P="$HOME/pose_models/rtm/bin/python"
S="$1"; M="${2:-3}"; IDS="${3:-}"
run() {
  local step="$1"; local t0; t0=$(date +%s); local pids=(); local bad=0
  for ((k=0; k<M; k++)); do
    if [ -n "$IDS" ]; then
      caffeinate -i "$P" -I "$T/m2_$step.py" "$S" "$k/$M" --ids "$IDS" > "$T/logs/${step}_${S}_${k}of${M}.log" 2>&1 &
    else
      caffeinate -i "$P" -I "$T/m2_$step.py" "$S" "$k/$M" > "$T/logs/${step}_${S}_${k}of${M}.log" 2>&1 &
    fi
    pids+=($!)
  done
  for p in "${pids[@]}"; do wait "$p" || bad=$((bad+1)); done
  echo "[$step] $(( $(date +%s) - t0 ))초 · 0 이 아닌 종료 $bad"
  for ((k=0; k<M; k++)); do grep -v WARN "$T/logs/${step}_${S}_${k}of${M}.log" | grep -v '^$' | tail -1 | cut -c1-220; done
}
echo "=== $S 한 바퀴 시작 $(date '+%H:%M:%S') ${IDS:+(일부 영상만: $(grep -c . "$IDS")편)} ==="
run plan;   "$P" -I "$T/m2_plan_report.py" "$S" 2>&1 | grep -v WARN
run render; "$P" -I "$T/m2_render_report.py" "$S" 2>&1 | grep -v WARN
run verify; "$P" -I "$T/m2_verify_report.py" "$S" 2>&1 | grep -v WARN
"$P" -I "$T/m2_close.py" "$S" > "$T/logs/close_${S}.txt" 2>&1; rc=$?
grep -v WARN "$T/logs/close_${S}.txt"
echo "=== 끝 $(date '+%H:%M:%S') · 닫기 종료코드 $rc ==="
exit $rc
