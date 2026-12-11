# Phase-0, Step-5: Data Cleanup (RAN3)

## Objective

파싱에 불필요한 시스템 파일 및 메타데이터 정리

## Cleanup Status

아래는 당시 RAN3 회의 자료의 `derived/`에서 수행한 정리 기록이다.

### 정리 대상

| 대상 | 수량 | 비고 |
|------|------|------|
| `__MACOSX/` 디렉토리 | 0 | 없음 |
| `.DS_Store` 파일 | 4 | macOS Finder 메타데이터 |
| **합계** | **4 items** | |

### 정리 후 검증

```
__MACOSX: 0 ✅
.DS_Store: 0 ✅
Thumbs.db: 0 ✅
```

## 실행 방법

```python
from pathlib import Path
import shutil

# __MACOSX 디렉토리 삭제
for d in Path("data/corpus/tsg/RAN/formal/meetings/RAN3/derived").rglob("__MACOSX"):
    shutil.rmtree(d)

# .DS_Store 삭제
for f in Path("data/corpus/tsg/RAN/formal/meetings/RAN3/derived").rglob(".DS_Store"):
    f.unlink()
```

## 상세 설명

### RAN3 특성

RAN3는 macOS 재압축 아카이브가 거의 없어 `__MACOSX/` 0건이 특징입니다. `.DS_Store`만 4건 발견되었으며 모두 최상위 또는 회의 루트 근처에 분포했습니다. RAN2의 당시 `__MACOSX` 정리 건수는 50건입니다.

### 적용 범위

- 대상 루트: `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/`
- 순회 방식: `Path.rglob()` 재귀 탐색
- 삭제 전후: 삭제 전 카운트 로그 → 삭제 후 재카운트 0 확인

## Troubleshooting

특별한 이슈 없음. __MACOSX, .DS_Store 정리만 수행.

### 재발 방지

Step-6(DOC→DOCX)·Step-7(TR 다운로드) 이후에도 재귀 검색을 재실행하여 새로 유입된 시스템 파일이 없는지 확인합니다. RAN3에서는 추가 발견 0건.

## 참고

- `docs/tsg/RAN/formal/RAN1/phase-0/step5_data-cleanup.md` (정책 기준)
- `docs/tsg/RAN/formal/RAN2/phase-0/step5_data-cleanup.md` (인접 WG 사례)
