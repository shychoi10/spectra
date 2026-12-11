# Phase-0, Step-6: Data Transformation — DOC→DOCX (RAN4)

## Objective

`.doc` 파일을 LibreOffice headless로 `.docx`로 변환하고, `.docx`는 그대로 복사하여
`derived/`에 배치한다. 이 결과는 회의 보고서·CR·기고문 본문을 파싱하는 후속 단계의 입력이다. Phase-1은 별도로 준비한 TDoc List 엑셀을 읽는다.

## 저장된 변환 결과

아래는 당시 입력의 처리 집계다(168,052/168,390 = 99.80%, 미변환 338건). 현재 입력의 완료 여부는 공통 검증 절차로 확인한다.

### Meetings TDoc

| 항목 | 값 |
|------|-----|
| .doc 변환 대상 | 37,871 |
| .docx 복사 대상 | 109,905 |
| 총 파일 | 147,776 |

### Change Requests

| 항목 | 값 |
|------|-----|
| .doc 변환 대상 | 1,472 |
| .docx 복사 대상 | 19,142 |
| 총 파일 | 20,614 |



> 당시 회의 입력의 `.doc` 비율은 약 26%(37,871/147,776)였다.

## 실행 방법

```bash
# 전체 변환 (meetings + CR)
python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# meetings만
python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# CR만
python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## 기술 사항

- **LibreOffice headless**: `soffice --headless --convert-to docx`
- **프로파일 분리**: `-env:UserInstallation=file:///tmp/lo_RAN4_*/` (병렬 실행 시 lock 충돌 방지)
- **Timeout**: 파일당 `SPECTRA_DOC_CONVERT_TIMEOUT` 초, 기본 600초 (초과 시 killpg로 강제 종료)
- **Resume**: 크기가 양수인 기존 변환물은 ZIP CRC와 XML 검증을 통과하면 건너뛴다. 기존 파일의 검증 실패는 오류로 기록한다.
- **대소문자**: `.DOC`, `.DOCX` 모두 처리 (`suffix.lower()`)
- **종료 판정**: 처리 오류·타임아웃·미변환 문서·누락 슬롯이 있으면 종료 코드 1을 반환한다.

## Output

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN4/derived/
│   ├── TSGR4_78/Docs/{R4-NNNNNNN}/{file}.docx
│   ...
│   └── TSGR4_117/
└── change-requests/RAN4/derived/
    ├── Rel-15/TSG/{RP-NNNNNN}/{file}.docx
    ...
    └── Rel-19/
```

## 검증 방법

변환 검증·원본 형식 판별·미변환 원장 관리는 [DOC→DOCX 공통 검증과 원본 보존](../../../../build/phase-0/README.md#doc-conversion)을 따릅니다. 재현 명령과 이 WG의 당시 측정·고유 진단은 이 문서에 둡니다.

**WG별 진단·복구 기록**

이 WG 의 meetings · change-requests 에는 안쪽 ZIP 구성원과 풀린 파일의 크기가 어긋나거나 풀린 폴더가 없는 자리가 없었다.

이 WG 의 원장 행은 `WordDocument` 표지 없는 암호화 CFB 17 · 0바이트 17 · 변환 예산 초과 7 · NASCA 표지 3 · 머리 표지 없는 균등 분포 3 · TSD 표지 2 이다. 머리 표지 없는 셋은 TSGR4_105 의 R4-2218615 · R4-2218616 · R4-2218619 이고 배포 ZIP 의 구성원과 바이트가 같아 해제 과정에서 생긴 손상이 아니다. 0바이트 가운데 R4-2120213 · R4-2404168 · R4-1814144 는 배포 ZIP 의 구성원부터 0바이트다.

> 주의: 변환 예산 초과는 그 실행의 결과일 뿐 문서의 성질이 아니다. 회의 트랙의 R4-2114538(`.doc`)은 예산 초과로 원장에 올라 있었지만, 바이트가 같은 CR 트랙의 짝은 변환되어 있었다. 그래서 원장의 예산 초과 행은 같은 바이트(sha256)의 변환물이 다른 트랙에 있는지 먼저 대조하고, 있으면 그 변환물을 회의 트랙에 옮긴 뒤 원장 행을 지우고 해당 TDoc 에 한해 phase-6 을 다시 실행한다(`03 --meetings <폴더> --resume` 뒤 04 · 05 · 06 · 07 · metadata · `qdrant/02_load_qdrant.py --tdocs`). 원장 전체를 같은 방식으로 대조했을 때 짝이 있는 행은 이 하나뿐이었다.

이 WG 의 DRM 래퍼 5건(meetings) 곁에는 옛 변환물이 없었다.


## Troubleshooting

### Issue: LibreOffice 프로파일 충돌
- **증상**: 다수 workers 동시 실행 시 변환 속도가 비정상적으로 느림
- **원인**: 모든 soffice 프로세스가 `~/.config/libreoffice/` 프로파일을 공유하며 lock 대기
- **해결**: `-env:UserInstallation=file:///tmp/lo_RAN4_*/` 옵션으로 worker별 독립 프로파일 생성
- **교훈**: LibreOffice 병렬 실행 시 반드시 프로파일 분리 필요. 모든 WG 스크립트에 적용 완료

### Issue: .DOC 대문자 확장자
- **배경**: 일부 TDoc 파일이 `.DOC` (대문자) 확장자 사용
- **대응**: `file_path.suffix.lower()` 으로 대소문자 무관하게 처리
- **규모**: RAN4 meetings에서 .DOC 대문자 파일 144건

## 변환 결과

| 대상 | 변환 | 복사 | 에러 | 타임아웃 | 소요 |
|------|------|------|------|---------|------|
| Meetings | 37,534 | 109,905 | 282 | 55 | 464분 |
| CR | 1,471 | 19,142 | 0 | 1 | 11분 |

**변환율**: 168,052 / 168,390 = **99.80%** (미변환 338건, #117 추가 변환 포함)
