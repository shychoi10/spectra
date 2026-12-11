#!/bin/bash
# 매주 일요일 04:00 audit (디스크 정합성 + magic 검증)
#
# 등록 (crontab -e) — {PROJECT_ROOT}는 프로젝트 루트의 실제 절대경로로 치환.
# 이 스크립트는 자기 위치에서 루트를 역산하므로 프로젝트를 옮겨도 수정 불필요하지만,
# crontab 등록 줄은 절대경로라 옮길 때 함께 갱신해야 한다:
#   0 4 * * 0 {PROJECT_ROOT}/scripts/common/corpus-collection/src/scripts/cron/weekly_audit.sh
set -u
WS="$(cd "$(dirname "$0")/../../.." && pwd)" || exit 1
export WS
TS=$(date -u +%Y%m%d_%H%M%SZ)
LOGDIR="$WS/logs/cron/runs/audit_weekly_$TS"
export LOGDIR
mkdir -p "$LOGDIR" || exit 1

cd "$WS" || exit 1

echo "[$(date -u +%FT%TZ)] START weekly audit" | tee "$LOGDIR/run.log"

# 1. 전체 카운트·magic 무결성 audit (소요 시간은 수집 범위에 따라 달라진다)
#    audit_all_files.py 는 logs/audit/audit_full_*.json 에 쓴다(교차 감사 자리, cleanup-guide §6b).
#    실행 전에 시작 시각을 표시하는 파일을 만들고, 그보다 새 보고서만 찾는다.
#    감사가 실패했거나 새 파일이 없으면 지난 보고서를 가져다 쓰지 않는다.
AUDIT_FAIL=0
AUDIT_DIR="$WS/logs/audit"
MARK="$LOGDIR/.audit_start"
touch "$MARK" || exit 1
python3 -B -u src/scripts/audit/audit_all_files.py >> "$LOGDIR/audit.log" 2>&1
AUDIT_RC=$?
echo "[$(date -u +%FT%TZ)] audit done (exit $AUDIT_RC)" | tee -a "$LOGDIR/run.log"
[ $AUDIT_RC -ne 0 ] && AUDIT_FAIL=1

# 2. 이번 실행의 audit JSON을 압축 보관용으로 복사
LATEST=""
if [ -d "$AUDIT_DIR" ]; then
    LATEST=$(find "$AUDIT_DIR" -maxdepth 1 -name 'audit_full_*.json' -newer "$MARK" -printf '%T@ %p\n' | sort -n | tail -1 | cut -d' ' -f2-)
fi
if [ $AUDIT_FAIL -eq 0 ] && [ -n "$LATEST" ]; then
    cp "$LATEST" "$LOGDIR/audit_full.json" || AUDIT_FAIL=1
else
    [ -z "$LATEST" ] && echo "[$(date -u +%FT%TZ)] 이번 실행이 쓴 audit_full_*.json 없음" | tee -a "$LOGDIR/run.log"
    AUDIT_FAIL=1
fi
rm -f "$MARK"

# 3. 이전 주 audit과 diff (변화 요약) — 이번 보고서가 없으면 비교하지 않는다
if [ $AUDIT_FAIL -ne 0 ]; then
    echo "(audit 실패, diff 없음)" > "$LOGDIR/diff.txt"
else
python3 -B -u - > "$LOGDIR/diff.txt" 2>&1 <<'PY'
import json, os
from pathlib import Path
WS = Path(os.environ['WS'])
current = Path(os.environ['LOGDIR']) / 'audit_full.json'
prev_runs = sorted(p for p in WS.glob('logs/cron/runs/audit_weekly_*/audit_full.json')
                   if p.parent.name < current.parent.name)
if not prev_runs:
    print("(첫 audit run, diff 없음)")
else:
    with open(prev_runs[-1], encoding='utf-8') as f: prev = json.load(f)
    with open(current, encoding='utf-8') as f: curr = json.load(f)
    print(f"=== Diff: {prev_runs[-1].parent.name} → {current.parent.name} ===")
    for cat in ('cr','meeting','spec','email'):
        prev_t = sum(r.get('zip_total', r.get('msg_files',0)) for r in prev.get(cat,[]))
        curr_t = sum(r.get('zip_total', r.get('msg_files',0)) for r in curr.get(cat,[]))
        print(f"{cat}: {prev_t} → {curr_t} (diff {curr_t - prev_t:+d})")
PY
[ "$?" -ne 0 ] && AUDIT_FAIL=1
fi

# 4. ZIP CRC 표본 검사 (세 범주별 최대 3,000개)
python3 -B -u - >> "$LOGDIR/unzip_sample.log" 2>&1 <<'PY'
import zipfile, os
from pathlib import Path
import random
random.seed(42)
WS = Path(os.environ['WS'])
samples = []
for cat in ('change-requests','meetings','specs'):
    files = [p for p in (WS / f'data/data_raw/{cat}').rglob('*.zip')
             if '_archive' not in str(p)]
    samples += random.sample(files, min(3000, len(files)))
ok = bad = 0
for p in samples:
    try:
        with zipfile.ZipFile(p) as zf:
            if zf.testzip(): bad += 1
            else: ok += 1
    except Exception:
        bad += 1
print(f"Sample unzip test: ok={ok} bad={bad} ({len(samples)} 샘플)")
raise SystemExit(1 if bad else 0)
PY
CRC_RC=$?

# 5. Report/ 규칙4 강제 — 신규 수집 미팅의 draft/skeleton/interim 노트 자동 정리
#    (분류는 COLLECTION_RULES.md 규칙4 표 = clean_report_dirs.py에 인코딩;
#     안전가드: 빈 dir 방지·날짜리비전 충돌 보류·interim-only 보존·전건 로깅)
python3 -B -u src/scripts/meetings/clean_report_dirs.py --apply >> "$LOGDIR/report_clean.log" 2>&1
CLEAN_RC=$?
echo "[$(date -u +%FT%TZ)] report clean done (exit $CLEAN_RC)" | tee -a "$LOGDIR/run.log"

# 6. cron run 로그 보존 정책: 12주(84일) 초과 run 디렉토리 삭제 (무한 증가 방지)
find "$WS/logs/cron/runs" -maxdepth 1 -type d -name '*_*Z' -mtime +84 -exec rm -rf {} + 2>/dev/null || true

# 6b. 워크스페이스 배치·명명 규약 감사 (directory-structure §6 코드 강제)
python3 -B -u src/scripts/audit/verify_workspace_conventions.py >> "$LOGDIR/conventions.log" 2>&1
CONV_RC=$?
echo "[$(date -u +%FT%TZ)] conventions audit done (exit $CONV_RC)" | tee -a "$LOGDIR/run.log"

# 7. changes_summary append (단계 실패 시 FAIL 표기 — 무음 실패 금지)
FAIL_TAGS=""
[ $AUDIT_FAIL -ne 0 ] && FAIL_TAGS="$FAIL_TAGS AUDIT"
[ $CLEAN_RC -ne 0 ] && FAIL_TAGS="$FAIL_TAGS REPORT_CLEAN"
[ $CONV_RC -ne 0 ] && FAIL_TAGS="$FAIL_TAGS CONVENTIONS"
[ $CRC_RC -ne 0 ] && FAIL_TAGS="$FAIL_TAGS ZIP_CRC"
if [ -n "$FAIL_TAGS" ]; then
    for tag in $FAIL_TAGS; do
        echo "[$(date -u +%FT%TZ)] audit_weekly $TS **$tag FAIL** — check "$LOGDIR/run.log"" >> "$WS/logs/cron/changes_summary.txt"
    done
else
    echo "[$(date -u +%FT%TZ)] audit_weekly $TS done — see "$LOGDIR/diff.txt"" >> "$WS/logs/cron/changes_summary.txt"
fi
echo "[$(date -u +%FT%TZ)] FINISH (FAIL=${FAIL_TAGS:-none})" | tee -a "$LOGDIR/run.log"
[ -z "$FAIL_TAGS" ]
exit $?
