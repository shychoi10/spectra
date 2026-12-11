# Phase-0, Step-5: Data Cleanup (RAN2)

## Objective

파싱에 불필요한 시스템 파일 및 메타데이터 정리

## Cleanup Status

아래는 당시 RAN2 회의 자료의 `derived/`에서 수행한 정리 기록이다.

### 정리 대상

| 대상 | 수량 | 비고 |
|------|------|------|
| `__MACOSX/` 디렉토리 | 50 | macOS ZIP 아카이브 부산물 |
| `.DS_Store` 파일 | 1 | macOS Finder 메타데이터 |
| **합계** | **51 items** | |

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
for d in Path("data/corpus/tsg/RAN/formal/meetings/RAN2/derived").rglob("__MACOSX"):
    shutil.rmtree(d)

# .DS_Store 삭제
for f in Path("data/corpus/tsg/RAN/formal/meetings/RAN2/derived").rglob(".DS_Store"):
    f.unlink()
```

## 상세 설명

### 왜 필요한가

3GPP TDoc ZIP 아카이브는 macOS 환경에서 재압축된 경우가 많아 `__MACOSX/` 보조 디렉토리와 `.DS_Store` 메타 파일이 섞여 들어옵니다. 이 항목들은 실제 DOC/DOCX/PPT 본문이 아니면서 `rglob("*.docx")` 등 파싱 스캔에 허위 매칭을 유발할 수 있습니다.

### 적용 범위

- 대상 루트: `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/`
- 순회 방식: `Path.rglob()` 재귀 탐색
- 삭제 방식: 디렉토리는 `shutil.rmtree`, 파일은 `Path.unlink`

## Troubleshooting

특별한 이슈 없음. __MACOSX, .DS_Store 정리만 수행.

### 재발 방지

이후 Step-6(DOC→DOCX 변환), Step-7(TR 다운로드)에서 새로 압축 해제가 일어나면 동일 클린업을 1회 더 반복합니다. RAN2는 50개 `__MACOSX/`가 초기 1회에 집중되어 있어 이후 재발 사례는 없었습니다.

## 참고

- `docs/tsg/RAN/formal/RAN1/phase-0/step5_data-cleanup.md` (정책 기준)
- Phase-0 Step-6, Step-7 산출물 클린업 절차
