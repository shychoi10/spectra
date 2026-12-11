# Phase-0, Step-5: Data Cleanup (RAN4)

## Objective

파싱에 불필요한 시스템 파일 및 메타데이터 정리

## Cleanup Status

아래는 당시 RAN4 회의 자료의 `derived/`에서 수행한 정리 기록이다.

### 정리 대상

| 대상 | 수량 | 비고 |
|------|------|------|
| `__MACOSX/` 디렉토리 | 0 | 없음 |
| `.DS_Store` 파일 | 28 | macOS Finder 메타데이터 |
| **합계** | **28 items** | |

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
for d in Path("data/corpus/tsg/RAN/formal/meetings/RAN4/derived").rglob("__MACOSX"):
    shutil.rmtree(d)

# .DS_Store 삭제
for f in Path("data/corpus/tsg/RAN/formal/meetings/RAN4/derived").rglob(".DS_Store"):
    f.unlink()
```

## Troubleshooting

특별한 이슈 없음. __MACOSX, .DS_Store 정리만 수행.
