#!/usr/bin/env bash
# release-aware spec 수집. 인자로 WG를 선택하며 기본 범위는 RAN1~5다.
# 사용: bash src/scripts/specs/run_all_release_finals.sh [RAN1 RAN4 ...]
# 멱등: 이미 받은 release final은 skip. 중단 시 재실행하면 이어서 진행.
set -u
if [ "$#" -eq 0 ]; then set -- RAN1 RAN2 RAN3 RAN4 RAN5; fi
for wg in "$@"; do
  case "$wg" in
    RAN[1-5]) ;;
    *) echo "지원하는 WG: RAN1 RAN2 RAN3 RAN4 RAN5 (입력: $wg)" >&2; exit 2 ;;
  esac
done
ROOT=$(cd "$(dirname "$0")/../../.." && pwd) || exit 1
cd "$ROOT" || exit 1
mkdir -p logs/audit || exit 1
TS=$(date +%Y%m%d_%H%M%S)
LOG="logs/audit/specs_release_ALL_${TS}.log"
failed=0
echo "=== release-final 선택 WG 수집 시작 $TS: $* ===" | tee -a "$LOG"
for wg in "$@"; do
  echo "" | tee -a "$LOG"
  echo "########## WG=$wg $(date +%H:%M:%S) ##########" | tee -a "$LOG"
  python3 -B -u src/scripts/specs/collect_release_finals.py --wg "$wg" --workers 6 >> "$LOG" 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then failed=1; fi
  echo "########## WG=$wg DONE rc=$rc $(date +%H:%M:%S) ##########" | tee -a "$LOG"
done
echo "=== 선택 WG 수집 종료 $(date +%H:%M:%S) ===" | tee -a "$LOG"
echo "LOGDONE:$LOG"
exit "$failed"
