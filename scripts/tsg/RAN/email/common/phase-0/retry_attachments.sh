#!/bin/bash

# 첨부 다운로드 반복 재시도 - 실패 수가 줄지 않을 때까지
# 종료 코드: 모든 WG 자식이 0 으로 끝나고 남은 실패가 0 일 때만 0, 그 밖에는 1.
# 실패 수는 이번 라운드에 07 이 원자적으로 새로 게시한 실패 목록에서만 센다.
# 기존 목록을 보존하고 inode 교체로 새 게시를 확인한다. 보고 없음은 실패로 처리한다.
# 아래 경로는 리포 루트 기준이므로 어디서 실행하든 루트로 옮겨 간다.
cd "$(dirname "$0")/../../../../../.." || exit 1
UNITS="RAN1 RAN2 RAN3 RAN4 RAN5 TSG_RAN"
MAX_ROUNDS=10
prev_failed=""
status="unfinished"

for round in $(seq 1 $MAX_ROUNDS); do
    echo "===== 첨부 재시도 라운드 $round ====="

    reports_before=()
    for wg in $UNITS; do
        report="logs/tsg/RAN/email/$wg/07_failed_attachments.jsonl"
        identity="-"
        if [ -e "$report" ] || [ -L "$report" ]; then
            if [ -L "$report" ] || [ ! -f "$report" ] || ! identity=$(stat -c '%d:%i' -- "$report"); then
                echo "✗ 기존 실패 목록이 일반 파일이 아니거나 읽을 수 없음: $report"
                exit 1
            fi
        fi
        reports_before+=("$identity")
    done

    pids=()
    wgs=()
    for wg in $UNITS; do
        python3 -B scripts/tsg/RAN/email/common/phase-0/07_download_attachments.py --wg "$wg" --workers 10 2>&1 &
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

    # 실패 수 집계
    failed=0
    no_report=()
    for i in "${!wgs[@]}"; do
        wg=${wgs[$i]}
        f="logs/tsg/RAN/email/$wg/07_failed_attachments.jsonl"
        if [ -f "$f" ] && [ ! -L "$f" ] && identity=$(stat -c '%d:%i' -- "$f") && \
                [ "$identity" != "${reports_before[$i]}" ] && c=$(awk 'END {print NR}' "$f"); then
            failed=$((failed + c))
        else
            no_report+=("$wg")
        fi
    done

    echo "라운드 $round 끝: 남은 실패 = $failed (이전: $prev_failed), 비정상 종료 자식 = ${#child_failed[@]} ${child_failed[*]}"

    if [ "${#no_report[@]}" -ne 0 ]; then
        echo "✗ 실패 목록을 남기지 않은 WG: ${no_report[*]} — 결과를 알 수 없어 중단."
        status="no_report"
        break
    fi

    if [ "$failed" -eq 0 ] && [ "${#child_failed[@]}" -eq 0 ]; then
        echo "✓ 모든 첨부 다운로드 성공!"
        status="ok"
        break
    fi

    if [ "$failed" -eq 0 ]; then
        echo "✗ 실패 목록은 비었으나 자식이 비정상 종료했다: ${child_failed[*]} — 중단."
        status="child_failed"
        break
    fi

    if [ -n "$prev_failed" ] && [ "$failed" -ge "$prev_failed" ]; then
        echo "⚠ 더 이상 개선 없음. 중단."
        status="no_progress"
        break
    fi

    prev_failed=$failed
    if [ "$round" -lt "$MAX_ROUNDS" ]; then
        echo "60초 대기..."
        sleep 60
    fi
done

echo ""
echo "===== 최종 결과 ====="
for wg in $UNITS; do
    count=$(find data/corpus/tsg/RAN/email/$wg/source/attachments -type f 2>/dev/null | wc -l)
    size=$(du -sh data/corpus/tsg/RAN/email/$wg/source/attachments/ 2>/dev/null | cut -f1)
    failed=0
    f="logs/tsg/RAN/email/$wg/07_failed_attachments.jsonl"
    [ -f "$f" ] && failed=$(awk 'END {print NR}' "$f")
    echo "$wg: $count files, $size, failed=$failed"
done
echo "상태: $status"
[ "$status" = "ok" ]
exit $?
