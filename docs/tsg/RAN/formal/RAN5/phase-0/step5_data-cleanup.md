# Phase-0, Step-5: Data Cleanup (RAN5)

## Objective

파싱에 불필요한 시스템 파일 및 메타데이터 정리

## Cleanup Status

아래는 당시 RAN5 회의 자료의 `derived/`에서 수행한 정리 기록이다.

### 정리 대상

| 대상 | 수량 | 비고 |
|------|------|------|
| `__MACOSX/` 디렉토리 | 59 | macOS가 ZIP에 추가한 메타데이터 |
| `.DS_Store` 파일 | 21 | macOS Finder 메타데이터 |
| **합계** | **80 items** | |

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

# 압축 해제·변환 결과만 대상으로 한다.
derived = Path("data/corpus/tsg/RAN/formal/meetings/RAN5/derived")

# __MACOSX 디렉토리 삭제
for d in derived.rglob("__MACOSX"):
    shutil.rmtree(d)

# .DS_Store 삭제
for f in derived.rglob(".DS_Store"):
    f.unlink()
```

## Troubleshooting

당시 정리 대상은 `__MACOSX/`와 `.DS_Store`였다. 재실행할 때는 대상 경로와 해당 항목의 역할을 먼저 확인한다.
