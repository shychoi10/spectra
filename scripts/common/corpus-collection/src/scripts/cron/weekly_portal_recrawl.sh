#!/bin/bash
# 매주 일요일 02:00 RAN portal 재크롤 + 신규 CR 자동 다운로드
#
# 등록 (crontab -e) — {PROJECT_ROOT}는 프로젝트 루트의 실제 절대경로로 치환.
# 이 스크립트는 자기 위치에서 루트를 역산하므로 프로젝트를 옮겨도 수정 불필요하지만,
# crontab 등록 줄은 절대경로라 옮길 때 함께 갱신해야 한다:
#   0 2 * * 0 {PROJECT_ROOT}/scripts/common/corpus-collection/src/scripts/cron/weekly_portal_recrawl.sh
set -uo pipefail
WS="$(cd "$(dirname "$0")/../../.." && pwd)" || exit 1
export WS
TS=$(date -u +%Y%m%d_%H%M%SZ)
LOGDIR="$WS/logs/cron/runs/portal_weekly_$TS"
export LOGDIR
mkdir -p "$LOGDIR" || exit 1

cd "$WS" || exit 1
# 수집·분류 실패 뒤에는 기존 입력으로 후속 다운로드를 시작하지 않는다.
FAIL=0
finish() {
    local status=$?
    [ "$status" -eq 0 ] || FAIL=1
    if [ "$FAIL" -ne 0 ]; then
        echo "[$(date -u +%FT%TZ)] portal_weekly $TS FAIL — check $LOGDIR/run.log" >> "$WS/logs/cron/changes_summary.txt" || FAIL=1
    else
        echo "[$(date -u +%FT%TZ)] portal_weekly $TS done — see $LOGDIR/diff.txt" >> "$WS/logs/cron/changes_summary.txt" || FAIL=1
    fi
    echo "[$(date -u +%FT%TZ)] FINISH (FAIL=$FAIL)" | tee -a "$LOGDIR/run.log" || FAIL=1
    trap - EXIT
    [ "$FAIL" -eq 0 ] || exit 1
}
trap finish EXIT

# 1. 백업
cp data/data_raw/change-requests/portal_data_all_ran.json   "$LOGDIR/portal_ran_before.json" 2>/dev/null || exit 1

# 2. RAN portal 재크롤
echo "[$(date -u +%FT%TZ)] START portal recrawl RAN" | tee "$LOGDIR/run.log"
python3 -B -u src/scripts/change-requests/01_crawl_portal_ran.py >> "$LOGDIR/ran.log" 2>&1
RC=$?; [ $RC -ne 0 ] && FAIL=1
echo "[$(date -u +%FT%TZ)] RAN done (exit $RC)" | tee -a "$LOGDIR/run.log"
[ "$RC" -eq 0 ] || exit 1
echo "[$(date -u +%FT%TZ)] portal recrawl done" | tee -a "$LOGDIR/run.log"

# 3. diff: 신규 CR 추출
python3 -B -u - > "$LOGDIR/diff.txt" 2>&1 <<'PY'
import json, os
from pathlib import Path
WS = Path(os.environ['WS'])

def load(p):
    with open(p) as f: return json.load(f)

for tag, fresh in [('ran','data/data_raw/change-requests/portal_data_all_ran.json')]:
    old_p = Path(os.environ['LOGDIR']) / f'portal_{tag}_before.json'
    before = load(old_p)
    after = load(WS/fresh)
    print(f"\n=== {tag.upper()} ===")
    for wg, items in after.items():
        before_tdocs = set()
        for it in before.get(wg, []):
            for k in ('wg_tdoc','tsg_tdoc'):
                t = (it.get(k) or '').strip()
                if t: before_tdocs.add(t)
        after_tdocs = set()
        for it in items:
            for k in ('wg_tdoc','tsg_tdoc'):
                t = (it.get(k) or '').strip()
                if t: after_tdocs.add(t)
        new = after_tdocs - before_tdocs
        print(f"{wg}: before={len(before_tdocs)}, after={len(after_tdocs)}, new={len(new)}")
        if new:
            print(f"   samples: {sorted(new)[:5]}")
PY

DIFF_RC=$?
[ "$DIFF_RC" -ne 0 ] && FAIL=1
[ "$DIFF_RC" -eq 0 ] || exit 1

# 4. 분류 (cr_list.csv를 portal JSON과 동기화. 빠지면 stale cr_list 사고 재발)
echo "[$(date -u +%FT%TZ)] START classify RAN" | tee -a "$LOGDIR/run.log"
python3 -B -u src/scripts/change-requests/02_classify_and_distribute_ran.py \
    >> "$LOGDIR/classify_ran.log" 2>&1
RC=$?; [ $RC -ne 0 ] && FAIL=1
echo "[$(date -u +%FT%TZ)] classify RAN done (exit $RC)" | tee -a "$LOGDIR/run.log"
[ "$RC" -eq 0 ] || exit 1

# 4b. 누락 검출 + 다운로드
echo "[$(date -u +%FT%TZ)] START missing detection + download" | tee -a "$LOGDIR/run.log"
python3 -B -u src/scripts/change-requests/03b_generate_missing_download_list.py \
    >> "$LOGDIR/missing_detect.log" 2>&1
RC=$?; [ $RC -ne 0 ] && FAIL=1
echo "[$(date -u +%FT%TZ)] missing detect done (exit $RC)" | tee -a "$LOGDIR/run.log"
[ "$RC" -eq 0 ] || exit 1
python3 -B -u src/scripts/change-requests/04b_download_missing.py \
    >> "$LOGDIR/missing_download.log" 2>&1
RC=$?; [ $RC -ne 0 ] && FAIL=1
echo "[$(date -u +%FT%TZ)] download done (exit $RC)" | tee -a "$LOGDIR/run.log"
[ "$RC" -eq 0 ] || exit 1

# 4c. 파이프라인 무결성 감사 (보존·3,000캡·신선도 — FAIL 시 changes_summary에 표시)
python3 -B -u src/scripts/change-requests/verify_pipeline_integrity.py \
    >> "$LOGDIR/integrity.log" 2>&1
RC=$?; [ $RC -ne 0 ] && FAIL=1
echo "[$(date -u +%FT%TZ)] integrity check done (exit $RC)" | tee -a "$LOGDIR/run.log"
[ "$RC" -eq 0 ] || exit 1

# 5. 사전 스냅샷 압축 (diff는 위에서 비압축본을 이미 사용)
gzip -f "$LOGDIR"/portal_*_before.json 2>/dev/null || FAIL=1

# 종료 trap이 성공·실패 요약을 같은 경로에 남긴다.
exit "$FAIL"
