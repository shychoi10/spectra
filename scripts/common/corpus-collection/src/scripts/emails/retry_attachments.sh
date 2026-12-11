#!/bin/bash
# 첨부 다운로드를 재시도하고 실패를 종료 코드로 전달합니다.
set -u
WS="$(cd "$(dirname "$0")/../../.." && pwd)" || exit 1
cd "$WS" || exit 1
MAX_ROUNDS=10
prev_failed=-1
failed=1
for ((round=1; round<=MAX_ROUNDS; round++)); do
    echo "첨부 재시도 $round/$MAX_ROUNDS"
    failed=0
    for wg in RAN1 RAN2 RAN3 RAN4 RAN5; do
        python3 -B src/scripts/emails/07_download_attachments.py --wg "$wg" --workers 10 || failed=1
    done
    [ "$failed" -eq 0 ] && break
    # 현재 실행의 실패 목록만 합산합니다. 이전 목록은 다운로드 스크립트에서 갱신됩니다.
    count=0
    for wg in RAN1 RAN2 RAN3 RAN4 RAN5; do
        report="logs/emails/tsg_ran/$wg/07_failed_attachments.jsonl"
        if [ -f "$report" ]; then
            n=$(wc -l < "$report")
            count=$((count + n))
        fi
    done
    echo "현재 실행의 실패 첨부: $count"
    [ "$count" -eq "$prev_failed" ] && break
    prev_failed=$count
    [ "$round" -lt "$MAX_ROUNDS" ] && sleep 60
done
exit "$failed"
