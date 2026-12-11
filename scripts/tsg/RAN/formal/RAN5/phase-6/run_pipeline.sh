#!/bin/bash
# Phase-6 RAN5 자동 파이프라인 (WG별 독립, Neo4j bolt://localhost:7691)
# 파싱 완료 대기 → 검수 → 후처리 → 메타데이터 → Qdrant → 검증
#
# Usage:
#   bash scripts/tsg/RAN/formal/RAN5/phase-6/run_pipeline.sh

set -e

WG="RAN5"

WG_LOWER=$(echo "$WG" | tr '[:upper:]' '[:lower:]')
COLLECTION="${WG_LOWER}_tdoc_chunks"

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../../../.." && pwd)"
LOG="${PROJECT_ROOT}/logs/tsg/RAN/formal/${WG}/phase-6/${WG}_pipeline.log"
mkdir -p "$(dirname "$LOG")"

cd "$PROJECT_ROOT"

log() { echo "[$(date '+%H:%M:%S')] $1" | tee -a "$LOG"; }

log "===== ${WG} Phase-6 Pipeline Start ====="

# 1. 파싱 완료 대기
log "Step 0: 파싱 완료 대기 중..."
while ps aux | grep -E "${WG}/phase-6/tdoc-parser/[0]3_parse_full_scope.py|[0]3_parse_full_scope.py.*${WG}" > /dev/null 2>&1; do
    PARSED=$(find "vectordb/parsed/tdocs/${WG}/" -name "chunks.json" 2>/dev/null | wc -l)
    MEETINGS=$(ls "vectordb/parsed/tdocs/${WG}/" 2>/dev/null | wc -l)
    log "  대기 중... ${MEETINGS}개 미팅, ${PARSED}개 파일 파싱됨"
    sleep 300
done
TOTAL_PARSED=$(find "vectordb/parsed/tdocs/${WG}/" -name "chunks.json" 2>/dev/null | wc -l)
TOTAL_MEETINGS=$(ls "vectordb/parsed/tdocs/${WG}/" 2>/dev/null | wc -l)
log "Step 0 완료: ${TOTAL_MEETINGS}개 미팅, ${TOTAL_PARSED}개 파일 파싱됨"

# 여기부터 파이프 실패를 단계 실패로 받는다. 각 단계는 `| tail | tee` 를 거치므로 pipefail 이 없으면
# 파이프의 종료 코드가 tee 의 것이 되어 python 단계가 실패해도 set -e 가 멈추지 않는다.
# 위 Step 0 의 진행 카운터(find/ls | wc -l)는 파싱 디렉토리가 아직 없거나 파서가 파일을 쓰는 중이면
# find/ls 가 0 이 아닌 값을 낼 수 있어, 그보다 앞에서 켜면 set -e 가 로그 없이 스크립트를 끝낸다.
set -o pipefail

# 2. 파싱 결과 검수
log "===== Step 1 검수 ====="
WG_ENV="$WG" python3 -c "
import os, json
from pathlib import Path
wg = os.environ['WG_ENV']
base = Path(f'vectordb/parsed/tdocs/{wg}')
files = sorted(base.glob('*/*/chunks.json'))
if not files:
    raise SystemExit(f'파싱 결과가 없습니다: {base}')
meetings = {f.parent.parent.name for f in files}
print(f'미팅: {len(meetings)}')
print(f'파싱 파일: {len(files)}')
for path in files[:1]:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not isinstance(data.get('chunks'), list):
        raise SystemExit(f'잘못된 chunks.json 구조: {path}')
    print(f'샘플 {path.parent.name}: chunks={len(data[\"chunks\"])}')
" 2>&1 | tee -a "$LOG"

# 3. Figure enhancement
log "===== Step 1-2: Figure Enhancement ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/04_enhance_figures.py --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"

# 4. Equation enhancement
log "===== Step 1-3: Equation Enhancement ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/05_enhance_equations.py --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"

# 5. Update chunks
log "===== Step 1-4: Update Chunks ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/06_update_chunks.py --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"

# 6. Rechunk
log "===== Step 1-5: Rechunk All ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/07_rechunk_all.py --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"

# 7. Metadata enrichment
log "===== Step 2-1: Metadata Enrichment ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/metadata/01_enrich_metadata.py --wg "$WG" 2>&1 | tail -30 | tee -a "$LOG"

# 8. Qdrant loading (임베딩 + 적재, 장시간)
log "===== Step 2-2: Qdrant Loading (임베딩 생성, 장시간 소요) ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/qdrant/02_load_qdrant.py --wg "$WG" --collection "$COLLECTION" --recreate 2>&1 | tail -30 | tee -a "$LOG"

# 9. Validation
log "===== Step 3: Validation ====="
python3 scripts/tsg/RAN/formal/RAN5/phase-6/validation/01_validate_data_integrity.py --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"
log "--- Metadata Filter ---"
python3 scripts/tsg/RAN/formal/RAN5/phase-6/validation/02_validate_metadata_filters.py --wg "$WG" --collection "$COLLECTION" 2>&1 | tail -20 | tee -a "$LOG"
log "--- KG Consistency ---"
python3 scripts/tsg/RAN/formal/RAN5/phase-6/validation/03_validate_kg_consistency.py --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"
log "--- Search Validation ---"
python3 scripts/tsg/RAN/formal/RAN5/phase-6/validation/04_validate_search.py --collection "$COLLECTION" --wg "$WG" 2>&1 | tail -20 | tee -a "$LOG"

log "===== ${WG} Phase-6 Pipeline 완료 ====="
