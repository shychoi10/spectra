# Phase-0, Step-6: Data Transformation — DOC→DOCX (RAN5)

## Objective

`derived/` 안의 구형 Word 문서를 LibreOffice headless로 `.docx`로 변환합니다.
이미 DOCX 형식인 파일은 같은 위치에 보존해 후속 파싱 단계에서 사용합니다.

## Transformation Status

아래 대상 수량·변환 결과·복구 내역은 당시 실행 기록이다. 현행 실행 옵션과 종료 조건은 실행 방법·기술 사항에 적는다.

### Meetings TDoc

| 항목 | 값 |
|------|-----|
| .doc 변환 대상 | 23,078 |
| .docx 복사 대상 | 37,579 |
| 총 파일 | 60,657 |

### Change Requests

| 항목 | 값 |
|------|-----|
| .doc 변환 대상 | 9,838 |
| .docx 복사 대상 | 24,303 |
| 총 파일 | 34,141 |



당시 CR 입력의 `.doc` 비율은 28.8%(9,838/34,141)였다.

## 실행 방법

```bash
# 전체 변환 (meetings + CR)
python3 scripts/tsg/RAN/formal/RAN5/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# meetings만
python3 scripts/tsg/RAN/formal/RAN5/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# CR만
python3 scripts/tsg/RAN/formal/RAN5/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## 기술 사항

- **LibreOffice headless**: `soffice --headless --convert-to docx`
- **프로파일 분리**: 변환 호출마다 임시 디렉터리를 만들고 `-env:UserInstallation=file://{profile_dir}`로 전달한다
- **Timeout**: 파일당 `SPECTRA_DOC_CONVERT_TIMEOUT` 초, 기본 600초 (초과 시 killpg로 강제 종료)
- **Resume**: 크기가 양수인 기존 출력은 DOCX의 ZIP CRC와 XML 검증을 통과하면 건너뛴다. 검증 실패는 오류로 기록하며 원본 대응은 공통 검증 절차로 확인한다
- **대소문자**: `.DOC`, `.DOCX` 모두 처리 (`suffix.lower()`)
- **종료 조건**: 오류·시간 초과·미변환 DOC·출력 슬롯 누락 중 하나라도 집계되면 exit 1로 끝난다

## Output

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN5/derived/
│   ├── TSGR5_76_Berlin/Docs/{R5-NNNNNN}/{file}.docx
│   ...
│   └── TSGR5__110_Gothenburg/
└── change-requests/RAN5/derived/
    ├── Rel-15/TSG/{RP-NNNNNN}/{file}.docx
    ...
    └── Rel-19/
```

## 검증 방법

변환 검증·원본 형식 판별·미변환 원장 관리는 [DOC→DOCX 공통 검증과 원본 보존](../../../../build/phase-0/README.md#doc-conversion)을 따릅니다. 재현 명령과 이 WG의 당시 측정·고유 진단은 이 문서에 둡니다.

**WG별 진단·복구 기록**

이 WG meetings 에서는 `TSGR5_84_Ljubljana` 10 곳과 `TSGR5_87_Electronic` 의 `R5-201325` 에서 덮어쓴 배포본을 되살렸고, `TSGR5_87` 의 4 곳(`R5-201764` · `R5-201766` · `R5-201768` · `R5-201770`)에서 옛 `X.doc.docx` 를 지웠다.

이 WG meetings 에서는 `TSGR5_92_Electronic` 의 `R5-215434` 와 `TSGR5__107_Malta` 의 `R5-252974` 에서 덮어쓴 안쪽 배포본(`38.533 … TT.docx`)을 안쪽 ZIP 에서 되살리고 `.doc` 을 `X.doc.docx` 로 다시 변환했다. `TSGR5__104_Maastricht` 의 `R5-245196` 은 안쪽 ZIP(`38.533 5.4.1.1+7.4.1.1 TT_V1.zip.zip`)이 풀리지 않은 채여서 해제기 자리 규칙(`<ZIP 이름에서 끝 .zip 하나를 뗀 폴더>`)대로 풀고 `.doc` 을 변환했다. 풀리지 않았던 까닭은 기록으로 확인하지 못했다.

당시 이 WG의 원장 행은 변환 예산 초과 45(meetings 28 · change-requests 17) · `WordDocument` 표지 없는 암호화 CFB 10 · 0바이트 1이었다.

당시 조사에서 DRM 래퍼는 관측되지 않았다.


## Troubleshooting

### Issue: LibreOffice 프로파일 충돌
- **증상**: 다수 workers 동시 실행 시 변환 속도가 비정상적으로 느림
- **원인**: 모든 soffice 프로세스가 `~/.config/libreoffice/` 프로파일을 공유하며 lock 대기
- **해결**: 변환 호출별 임시 프로파일을 `-env:UserInstallation`에 전달하고 종료 시 정리한다
- **적용**: 병렬 실행의 각 변환 호출에 독립 프로파일을 사용한다

### Issue: CR .doc 비율이 높음 (9,838건)
- **배경**: 당시 RAN5 CR 입력 중 `.doc` 파일이 9,838건이었다
- **영향**: 변환 소요시간 증가. 전체 CR 파일의 28.8%가 .doc
- **대응**: 병렬 workers 활용 및 Resume 로직으로 중단 후 재실행 가능
- **적용**: 처리 예산은 해당 입력 집합의 파일 수와 실제 변환 시간을 기준으로 정한다

### Issue: .DOC 대문자 확장자
- **배경**: 일부 TDoc 파일이 `.DOC` (대문자) 확장자 사용
- **대응**: `file_path.suffix.lower()` 으로 대소문자 무관하게 처리

## 변환 결과

| 대상 | 변환 | 복사 | 에러 | 타임아웃 | 소요 |
|------|------|------|------|---------|------|
| Meetings | 22,841 | 37,579 | 2 | 235 | 318분 |
| CR | 9,802 | 24,303 | 0 | 36 | 103분 |

**표의 처리 합계**: 변환·복사 94,525 / 입력 94,798 = **99.71%**, 오류·시간 초과 273건(2 + 235 + 36)이다. 별도 요약에 남은 94,510 / 94,798(99.70%)·미변환 288건은 이 표와 15건 차이가 나는 당시 기록으로 구분한다.

### Issue: RAN5 Conformance Testing 문서 타임아웃
- **증상**: DOC→DOCX 변환 시 타임아웃 271건 (meetings 235 + CR 36)
- **실행 조건**: 기존 문서에는 60초 예산이 기재돼 있다. 현재 기본 예산은 파일당 600초다
- **처리**: 입력 94,798건 중 시간 초과는 271건(0.29%)이다. 원장과 원본을 보존하고 해당 입력을 다시 실행해 결과를 확인한다
- **원인 확인**: 문서 크기·표 구조·변환기 상태를 해당 입력의 실행 기록과 대조한다
