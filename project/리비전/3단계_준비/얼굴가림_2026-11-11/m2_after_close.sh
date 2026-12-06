#!/bin/bash
# M2 — 닫힌 뒤 한 번씩 다시 재는 묶음(계획·렌더·검증 집계 · 관절 덮임 · 가림 넓이 · 남은 검출 · 소리·태그 · 확인율 · 양성 대조). 숫자만 낸다.
# 사용: /bin/bash m2_after_close.sh <wlu|controls> [양성 대조 갈래 수 — 기본 4 · 0 이면 양성 대조를 건너뜀]
# 산출: logs/<이름>_<set>_닫힌뒤.txt (끝 줄 rc=) · 요약 logs/after_close_<set>.txt
# ⚠️ 닫기 반복(m2_closeloop.sh)이 끝난 뒤에만 돌린다 — 도는 중에는 계획·검증 파일이 다시 쓰여 섞인다.
set -u
T="$(cd "$(dirname "$0")" && pwd)"; S="$1"; M="${2:-4}"
PY="$HOME/pose_models/rtm/bin/python"
SUM="$T/logs/after_close_${S}.txt"
: > "$SUM"
run() {
  name="$1"; shift
  out="$T/logs/${name}_${S}_닫힌뒤.txt"
  "$PY" -I "$@" > "$out.raw" 2>&1; rc=$?
  grep -v WARN "$out.raw" > "$out"; rm -f "$out.raw"
  echo "rc=$rc" >> "$out"
  echo "$(date '+%H:%M:%S') $name rc=$rc" >> "$SUM"
}
cd "$T" || exit 9
run plan_report   m2_plan_report.py "$S"
run render_report m2_render_report.py "$S"
run verify_report m2_verify_report.py "$S"
run joint_report  m2_joint_report.py "$S"
run area_report   m2_area_report.py "$S" --top 15
run resid_diag    m2_resid_diag.py "$S"
run m3_check      m3_check.py "$S"
run conf_diag     m2_conf_diag.py "$S"
if [ "$M" -gt 0 ]; then
  find "$T/logs" -maxdepth 1 -name "leak_calib_${S}_*of*.json" -delete
  pids=""
  k=0
  while [ "$k" -lt "$M" ]; do
    "$PY" -I m2_leak_calib.py "$S" "$k/$M" > "$T/logs/leak_calib_${S}_run${k}.txt" 2>&1 &
    pids="$pids $!"
    k=$((k+1))
  done
  bad=0
  for p in $pids; do wait "$p" || bad=$((bad+1)); done
  echo "$(date '+%H:%M:%S') leak_calib 갈래 $M · 0 이 아닌 종료 $bad" >> "$SUM"
  run leak_calib_report m2_leak_calib.py "$S" --report
fi
echo "$(date '+%H:%M:%S') 끝" >> "$SUM"
