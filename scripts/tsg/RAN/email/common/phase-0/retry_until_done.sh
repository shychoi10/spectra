#!/bin/bash
# 메시지 상세 반복 재시도 - 남은 실패가 0 이 되거나 MAX_ROUNDS 까지 반복
# 종료 코드: 모든 WG 자식이 0 으로 끝나고 남은 실패가 0 일 때만 0, 그 밖에는 1.
# 남은 실패는 messages/ 파일 중 common.FAILED_FILE_STATUSES 에 드는 것이다(04_verify.py 와 같은 기준).
# no_body_url 은 본문 part 가 없다는 파싱 결과라 세지 않는다. 다시 받아도 바뀌지 않아서, 세면
# 실패가 0 에 닿지 못하고 MAX_ROUNDS 를 다 돈다.
# messages 디렉토리가 없는 WG 는 0건이 아니라 결과 없음으로 보고 멈춘다.
# P0 는 리포 루트 기준이므로 어디서 실행하든 루트로 옮겨 간다.
cd "$(dirname "$0")/../../../../../.." || exit 1
UNITS="RAN1 RAN2 RAN3 RAN4 RAN5 TSG_RAN"
P0=scripts/tsg/RAN/email/common/phase-0
MAX_ROUNDS=30
prev_failed=999999
status="unfinished"

# 인자: 출력 모드(count | final). count 는 "<남은 실패 수> <messages 가 없는 WG,...>" 한 줄을 낸다.
messages_stats() {
    python3 -B - "$P0" "$1" $UNITS <<'EOF'
import sys
from collections import Counter
sys.path.insert(0, sys.argv[1])
from common import FAILED_FILE_STATUSES, message_file_status, source_path

mode, units = sys.argv[2], sys.argv[3:]
failed, missing = 0, []
for wg in units:
    d = source_path(wg) / "messages"
    if not d.is_dir():
        missing.append(wg)
        if mode == "final":
            print(f"{wg}: messages 디렉토리 없음")
        continue
    stats = Counter(message_file_status(f) for f in d.rglob("*.json"))
    n_failed = sum(stats[s] for s in FAILED_FILE_STATUSES)
    failed += n_failed
    if mode == "final":
        total = sum(stats.values())
        ok = stats.get("ok", 0)
        pct = f"{ok * 100 / total:.1f}%" if total else "-"
        print(f"{wg}: ok={ok}/{total} ({pct}) | failed={n_failed} | {dict(sorted(stats.items()))}")
if mode == "count":
    print(failed, ",".join(missing) or "-")
EOF
}

for round in $(seq 1 $MAX_ROUNDS); do
    echo "===== 재시도 라운드 $round ====="

    pids=()
    wgs=()
    for wg in $UNITS; do
        python3 -B "$P0/03_crawl_message_detail.py" --wg "$wg" --workers 15 --retry-failed 2>&1 &
        pids+=($!)
        wgs+=($wg)
    done

    child_failed=()
    for i in "${!pids[@]}"; do
        wait "${pids[$i]}"
        rc=$?
        if [ "$rc" -ne 0 ]; then
            child_failed+=("${wgs[$i]}:exit$rc")
        fi
    done

    read -r failed missing < <(messages_stats count)
    if ! [[ "$failed" =~ ^[0-9]+$ ]]; then
        echo "✗ 남은 실패를 세지 못했다 — 중단."
        status="count_error"
        break
    fi

    echo "라운드 $round 끝: 남은 실패 = $failed (이전: $prev_failed), 비정상 종료 자식 = ${#child_failed[@]} ${child_failed[*]}"

    if [ "$missing" != "-" ]; then
        echo "✗ messages 디렉토리가 없는 WG: $missing — 결과를 알 수 없어 중단."
        status="no_report"
        break
    fi

    if [ "$failed" -eq 0 ] && [ "${#child_failed[@]}" -eq 0 ]; then
        echo "✓ 모든 메시지 성공!"
        status="ok"
        break
    fi

    if [ "$failed" -eq 0 ]; then
        echo "✗ 남은 실패는 없으나 자식이 비정상 종료했다: ${child_failed[*]} — 중단."
        status="child_failed"
        break
    fi

    prev_failed=$failed
    if [ "$round" -lt "$MAX_ROUNDS" ]; then
        echo "60초 대기 후 다음 라운드..."
        sleep 60
    fi
done

echo ""
echo "===== 최종 결과 ====="
messages_stats final
echo "상태: $status"
[ "$status" = "ok" ]
exit $?
