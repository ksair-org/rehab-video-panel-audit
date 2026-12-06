#!/bin/bash
# M2 닫기 반복: «더 가릴 자리»가 0 이 될 때까지(또는 MAX 바퀴까지) 바뀐 영상만 한 바퀴씩 더 돈다 (2026-11-11 밤). 숫자만 찍는다.
# 사용: m2_closeloop.sh <wlu|controls> <갈래 수> <시작 바퀴 번호> <마지막 바퀴 번호> [꼬리표 — 기본 v31]
# 앞 바퀴가 closure/<set>_changed.txt 를 남겼어야 한다. 바퀴마다 그 목록을 closure/<set>_round<N>.txt 로 복사해 넘긴다(닫기가 changed 를 다시 쓰므로).
# 로그: logs/round<N>_<set>_<꼬리표>.txt (마지막 줄 rc=) · 요약: logs/closeloop_<set>_<꼬리표>.txt
# 종료: 0 = 닫힘 · 3 = MAX 바퀴까지 돌았는데 안 닫힘 · 그 밖 = 그 바퀴의 오류
set -u
T="$(cd "$(dirname "$0")" && pwd)"
S="$1"; M="$2"; R="$3"; MAX="$4"; TAG="${5:-v31}"
SUM="$T/logs/closeloop_${S}_${TAG}.txt"
rc=3
while [ "$R" -le "$MAX" ]; do
  if [ ! -s "$T/closure/${S}_changed.txt" ]; then echo "바퀴 $R: 바뀐 영상 목록이 비었다 — 멈춤" >> "$SUM"; rc=9; break; fi
  cp "$T/closure/${S}_changed.txt" "$T/closure/${S}_round${R}.txt"
  LOG="$T/logs/round${R}_${S}_${TAG}.txt"
  /bin/bash "$T/m2_round.sh" "$S" "$M" "$T/closure/${S}_round${R}.txt" > "$LOG" 2>&1
  rc=$?
  echo "rc=$rc" >> "$LOG"
  echo "바퀴 $R ($(date '+%H:%M:%S')) · 영상 $(grep -c . "$T/closure/${S}_round${R}.txt") · 종료 $rc · $(grep -v WARN "$LOG" | grep '더 가릴 자리' | tail -1 | cut -c1-200)" >> "$SUM"
  [ "$rc" -ne 3 ] && break
  R=$((R+1))
done
echo "닫기 반복 끝: $S · 마지막 바퀴 $R · 종료 $rc" >> "$SUM"
exit $rc
