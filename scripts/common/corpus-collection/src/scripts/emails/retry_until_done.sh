#!/bin/bash
# 실패 메시지를 제한된 횟수만큼 재시도합니다.
set -u
WS="$(cd "$(dirname "$0")/../../.." && pwd)" || exit 1
cd "$WS" || exit 1
MAX_ROUNDS=30
failed=1
for ((round=1; round<=MAX_ROUNDS; round++)); do
    echo "메시지 재시도 $round/$MAX_ROUNDS"
    child_failed=0
    for wg in RAN1 RAN2 RAN3 RAN4 RAN5; do
        python3 -B src/scripts/emails/03_crawl_message_detail.py --wg "$wg" --workers 15 --retry-failed || child_failed=1
    done
    failed=$(python3 -B - <<'PYCOUNT'
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent / 'common'))
from email_fetch_status import FAILED_FILE_STATUSES, message_file_status
total = 0
for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
    root = Path('data/data_raw/emails/tsg_ran') / wg / 'messages'
    if not root.is_dir():
        raise SystemExit(1)
    for p in root.rglob('*.json'):
        total += message_file_status(p) in FAILED_FILE_STATUSES
print(total)
PYCOUNT
    ) || exit 1
    echo "저장된 메시지의 실패: $failed"
    if [ "$failed" -eq 0 ] && [ "$child_failed" -eq 0 ]; then
        break
    fi
    [ "$round" -lt "$MAX_ROUNDS" ] && sleep 60
done
python3 -B - <<'PYSUMMARY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent / 'common'))
from email_fetch_status import message_file_status
for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
    stats = {}
    for p in (Path('data/data_raw/emails/tsg_ran') / wg / 'messages').rglob('*.json'):
        status = message_file_status(p)
        stats[status] = stats.get(status, 0) + 1
    print(wg, stats)
PYSUMMARY
[ "$failed" -eq 0 ] && [ "$child_failed" -eq 0 ]
