# Phase-0, Step-4: Extract Downloaded ZIP Files (RAN4)

## Objective

다운로드한 ZIP 파일을 추출하여 개별 문서 파일로 변환

## 저장된 추출 결과

아래 수치는 당시 입력의 추출 기록이다. 현재 입력은 추출기와 `check_unextracted_inputs.py`로 확인한다.

### Meetings

| 항목 | 값 |
|------|-----|
| 입력 (TDoc zip, `source/<회의>/Docs/*.zip`) | 156,473개 |
| `derived/` 회의 트리의 파일 (안쪽 zip · 회의 단위 파일 포함) | 262,507개 |
| nested ZIP | 포함 (재귀 추출) |
| 0-byte ZIP | 43건 (3GPP FTP 원본 문제) |

### Change Requests

| 항목 | 값 |
|------|-----|
| TSG zip (`source/Rel-*/TSG/*.zip`) | 2,442개, 풀린 폴더 2,442개 |
| `derived/` 파일 (변환 단계 뒤) | 64,642 files (`.docx` 33,279 · `.json` 27,982 · `.doc` 2,619 · `.zip` 647 · 그 밖 115), 5,627 MB |

CR 입력 범위·배치·재실행·오류 처리는 [압축 해제 공통 동작](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract)을 따른다. 이 WG의 실행 명령과 당시 관측은 아래에 둔다.

> 주의: 이 WG 의 CR 산출에는 `.json` 이 문서 수만큼 많다. 밴드 조합 CR 이 조합마다 붙인 기계 판독용 첨부(`R4-2509550_n7A-n12A.json` 과 견줌 결과 `.json.diff`, Rel-17 `RP-252381`)이고 CR 본문이 아니다. 변환 단계는 `.doc` 만 `.docx` 로 바꾸고 이 첨부는 그대로 둔다.

## 실행 방법

```bash
# RAN4 meetings 추출
python3 scripts/tsg/RAN/formal/RAN4/phase-0/extract/extract_meetings.py --workers 8

# RAN4 CR 추출 (source/derived 는 스크립트 상수, 인자는 --workers 와 --dest 뿐)
python3 scripts/tsg/RAN/formal/RAN4/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN4/derived/
├── TSGR4_78/
│   ├── Docs/{R4-NNNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR4_117/

data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
├── Rel-19/TSG/{RP-NNNNNN}/{files...}
└── Rel-20/TSG/{RP-NNNNNN}/{files...}
```

## 기술 사항

- nested ZIP: 재귀 추출 (max_depth=10)
- 0-byte ZIP: 당시 서버 재수집본도 0바이트였던 입력 43건. 원본 상태별로 분류한다.
- Resume: 이미 풀린 zip 은 다시 풀지 않고, 그 자리의 안쪽 zip 은 다시 본다

이 WG meetings 에는 안쪽 zip 이 풀리지 않은 채 남은 자리가 없었다. 지금 TDoc 폴더 안 zip 45개는 모두 같은 이름 폴더로 풀려 있다.

이 WG의 잘린 ZIP은 당시 대조에서 원격 판과 크기·끝 64바이트도 같았다. 이 WG meetings 에는 예전 일회성 복구(7z 종료코드 2 허용)가 남긴 잘린 문서가 18곳(TSGR4_79 ~ TSGR4_113)에 있었다. 지금 추출기로 같은 입력에서 다시 만들 수 없는 산출이라 지웠다. zipfile 이 거부하고 7z 가 종료코드 0 으로 푸는 zip 1개(TSGR4_97_e R4-2016377)는 지금 추출기로 빈 자리에 다시 풀어 견주었고, 회의 변환 단계가 만든 `.docx` 를 빼면 산출과 바이트가 같았다. 지운 자리는 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 '깨짐' 으로 센다.

이 WG meetings의 RAR 기고 30개(RAR5 20 · RAR 4.x 10)는 당시 p7zip의 `7z t`에서 모두 `Unsupported Method`로 끝났다. 29개는 예전에 다른 도구로 풀어 둔 산출이 있었고 libarchive 로 다시 푼 것과 바이트가 같았다. 산출이 없던 TSGR4_118 R4-2600913 은 이 경로로 풀었다. Docs 에는 `.rar` 확장자로 따로 올라온 파일도 7개(TSGR4_80Bis R4-167381, TSGR4_81 R4-1610779, TSGR4_85 R4-1713907, TSGR4_86 R4-1803112, TSGR4_90 R4-1902058, TSGR4_95_e R4-2008768 · R4-2008803) 있다. 모두 같은 번호의 `.zip` 이 함께 올라와 있고 추출기는 `.zip` 만 TDoc 입력으로 받으며, 산출은 그 `.zip` 쪽과 바이트가 같다. `.rar` 쪽 문서는 다섯은 바이트가 같고, R4-2008768 은 바이트는 같지만 항목 이름이 제목을 담은 긴 이름이며, R4-1902058 은 다른 판이다(`word/document.xml` 이 다르다). libarchive 로도 읽히지 않는 RAR 만 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 '열 수 없음' 으로 센다.

> 주의: TSGR4_89 R4-1816558.zip 은 zip 의 꼬리만 올라온 파일이다. 343,153바이트인데 끝의 중앙 목록 끝 표시는 항목 1개 · 중앙 목록 위치 4,537,344바이트를 가리켜, 원래 약 4.5 MB 였던 zip 의 앞부분이 없다. TSGR4_82 R4-1702258.zip(35,178바이트)은 처음부터 끝까지 알려진 압축 형식의 머리도 중앙 목록도 없는 바이트다. 둘 다 원격에서 처음부터 다시 받은 판이 바이트가 같아 고칠 수 없다. `check_unextracted_inputs.py` 가 '비zip' 으로 센다.

## Troubleshooting

### Issue: 0-byte ZIP 파일 (43건)
- **증상**: ZIP 추출 시 "File is not a zip file" 에러
- **확인한 상태**: 당시 `curl`로 직접 재수집한 파일도 0바이트였다. 업로드 과정의 원인은 별도 근거로 확인한다.
- **규모**: 43건
- **처리**: 회의 TDoc ZIP 156,473개 중 43건(0.027%). 당시 입력에서는 문서를 추출할 수 없어 원본 상태로 구분하고 원격 갱신 시 다시 확인한다.

### Issue: 정상 ZIP 안의 0바이트 문서 3건
- **입력**: R4-2404168(220바이트), R4-2120213(236바이트), R4-1814144(128바이트)의 ZIP은 각각 문서 1개를 담는다.
- **검증**: 세 ZIP 모두 CRC 검사를 통과하지만, 내부 `.docx` 항목의 크기가 0바이트다. ZIP 추출 성공과 문서 본문 유무를 구분한다.
- **처리**: 빈 문서는 변환·파싱 입력의 원본 상태로 기록한다. 다시 수집할 때는 ZIP 크기뿐 아니라 내부 항목의 크기·CRC도 대조한다.
