# Phase-0, Step-6: Data Transformation — DOC→DOCX (RAN3)

## Objective

`.doc` 파일을 LibreOffice headless로 `.docx`로 변환하고, `.docx`는 그대로 복사하여
`derived/`에 배치한다. 이 결과는 회의 보고서·CR·기고문 본문을 파싱하는 후속 단계의 입력이다. Phase-1은 별도로 준비한 TDoc List 엑셀을 읽는다.

## 저장된 변환 결과

아래는 당시 입력의 처리 집계이며, 미변환 14건은 마지막 결과 표에 구분한다. 현재 입력의 완료 여부는 공통 검증 절차로 확인한다.

### Meetings TDoc

| 항목 | 값 |
|------|-----|
| .doc 변환 대상 | 25,921 |
| .docx 복사 대상 | 32,188 |
| 총 파일 | 58,109 |

### Change Requests

| 항목 | 값 |
|------|-----|
| .doc 변환 대상 | 1,552 |
| .docx 복사 대상 | 2,967 |
| 총 파일 | 4,519 |



## 실행 방법

```bash
# 전체 변환 (meetings + CR)
python3 scripts/tsg/RAN/formal/RAN3/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# meetings만
python3 scripts/tsg/RAN/formal/RAN3/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# CR만
python3 scripts/tsg/RAN/formal/RAN3/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## 기술 사항

- **LibreOffice headless**: `soffice --headless --convert-to docx`
- **프로파일 분리**: `-env:UserInstallation=file:///tmp/lo_RAN3_*/` (병렬 실행 시 lock 충돌 방지)
- **Timeout**: 파일당 `SPECTRA_DOC_CONVERT_TIMEOUT` 초, 기본 600초 (초과 시 killpg로 강제 종료)
- **Resume**: 크기가 양수인 기존 변환물은 ZIP CRC와 XML 검증을 통과하면 건너뛴다. 기존 파일의 검증 실패는 오류로 기록한다.
- **대소문자**: `.DOC`, `.DOCX` 모두 처리 (`suffix.lower()`)
- **종료 판정**: 선택한 슬롯의 DOC/DOCX 입력과 양의 워커 수를 확인한다. 처리 오류·타임아웃·미변환 문서·누락 슬롯이 있으면 종료 코드 1을 반환한다.

## Output

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN3/derived/
│   ├── TSGR3_91/Docs/{R3-NNNNNN}/{file}.docx
│   ...
│   └── TSGR3_130/
└── change-requests/RAN3/derived/
    ├── Rel-15/TSG/{RP-NNNNNN}/{file}.docx
    ...
    └── Rel-19/
```

## 검증 방법

변환 검증·원본 형식 판별·미변환 원장 관리는 [DOC→DOCX 공통 검증과 원본 보존](../../../../build/phase-0/README.md#doc-conversion)을 따릅니다. 재현 명령과 이 WG의 당시 측정·고유 진단은 이 문서에 둡니다.

**WG별 진단·복구 기록**

이 WG 의 meetings · change-requests 에는 안쪽 ZIP 구성원과 풀린 파일의 크기가 어긋나거나 풀린 폴더가 없는 자리가 없었다.

이 WG 의 원장 행은 NASCA 표지 7 · 0바이트 3 · `WordDocument` 표지 없는 암호화 CFB 2 이다. 0바이트 가운데 R3-204262 는 배포 ZIP 의 구성원부터 0바이트다.

이 WG 의 DRM 래퍼 7건(meetings) 곁에는 옛 변환물이 없었다.


## Troubleshooting

### Issue: LibreOffice 프로파일 충돌
- **증상**: 다수 workers 동시 실행 시 변환 속도가 비정상적으로 느림
- **원인**: 모든 soffice 프로세스가 `~/.config/libreoffice/` 프로파일을 공유하며 lock 대기
- **해결**: `-env:UserInstallation=file:///tmp/lo_RAN3_*/` 옵션으로 worker별 독립 프로파일 생성
- **교훈**: LibreOffice 병렬 실행 시 반드시 프로파일 분리 필요. 모든 WG 스크립트에 적용 완료

### Issue: .DOC/.DOCX 대문자 확장자
- **배경**: 일부 TDoc 파일이 `.DOC`(45건) 및 `.DOCX`(230건) 대문자 확장자 사용
- **대응**: `file_path.suffix.lower()` 으로 대소문자 무관하게 처리
- **규모**: .DOC 45건 + .DOCX 230건 = 총 275건 대문자 확장자 파일

## 변환 결과

| 대상 | 변환 | 복사 | 에러 | 타임아웃 | 소요 |
|------|------|------|------|---------|------|
| Meetings | 25,907 | 32,188 | 11 | 3 | 264분 |
| CR | 1,552 | 2,967 | 0 | 0 | 16분 |

**변환율**: 62,614 / 62,628 = **99.98%** (미변환 14건)

### Issue: .doc/.rtf → .docx 변환 필요
- **증상**: Final Report에 .doc 4건 + .rtf 2건이 포함
- **원인**: 초기 미팅(#91~#98)의 Report가 .doc 형식, #97과 #121-bis는 .rtf
- **해결**: LibreOffice headless로 `.docx`를 준비하고 변환 결과를 검증한다. `source/`의 원문은 공통 원본 보존 규칙에 따라 유지한다.
- **교훈**: ontology/input 배치 전 파일 형식 통일 필수
