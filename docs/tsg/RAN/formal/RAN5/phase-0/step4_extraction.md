# Phase-0, Step-4: Extract Downloaded ZIP Files (RAN5)

## Objective

다운로드한 ZIP 파일을 추출하여 개별 문서 파일로 변환

## Extraction Status

아래 수량과 복구 내역은 당시 추출·변환 실행의 기록이다. 실행 명령과 추출기의 재실행 기준은 별도로 설명한다.

### Meetings

| 항목 | 값 |
|------|-----|
| 입력 (TDoc zip, `source/<회의>/Docs/*.zip`) | 63,388개 |
| `derived/` 회의 트리의 파일 (안쪽 zip · 회의 단위 파일 포함) | 103,528개 |
| nested ZIP | 포함 (재귀 추출) |
| 0-byte ZIP | 3건 (당시 FTP 재수집본도 0바이트) |

### Change Requests

| 항목 | 값 |
|------|-----|
| TSG zip (`source/Rel-*/TSG/*.zip`) | 1,802개, 풀린 폴더 1,802개 |
| `derived/` 파일 (변환 단계 뒤) | 59,683 files (`.docx` 41,230 · `.doc` 11,210 · `.zip` 5,206 · `.xlsx` 1,232 · 기타 805), 8,859 MB |

CR 입력 범위·배치·재실행·오류 처리는 [압축 해제 공통 동작](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract)을 따른다. 이 WG의 실행 명령과 당시 관측은 아래에 둔다.

## 실행 방법

```bash
# RAN5 meetings 추출
python3 scripts/tsg/RAN/formal/RAN5/phase-0/extract/extract_meetings.py --workers 8

# RAN5 CR 추출 (source/derived 는 스크립트 상수, 인자는 --workers 와 --dest 뿐)
python3 scripts/tsg/RAN/formal/RAN5/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN5/derived/
├── TSGR5_76_Berlin/
│   ├── Docs/{R5-NNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR5__110_Gothenburg/

data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
└── Rel-19/TSG/{RP-NNNNNN}/{files...}
```

## 기술 사항

- nested ZIP: 재귀 추출 (max_depth=10)
- 0-byte ZIP: 당시 회의 TDoc에서 3건 확인(R5-205114, R5-205121, R5-205116 in TSGR5_89_Electronic). FTP 재수집본도 빈 파일이었다
- Resume: 비어 있지 않은 출력 폴더는 건너뛰고, 그 자리의 안쪽 ZIP은 다시 본다

### 중첩 ZIP과 재실행

**기존 복구 기록:** 내부 ZIP이 남아 있던 TDoc 폴더 103곳을 다시 처리해 폴더 146개가 생성됐다.
이때 문서가 생성된 R5-263952는 같은 회의 R5-263953과 바이트가 같은 사본이므로 Phase-6의 03 단계에서
다른 TDoc의 문서 사본으로 분류해 제외한다. 당시 확인한 TDoc 폴더 내 ZIP 421개는 모두 같은 이름의 폴더에 해제되어 있었다.

이 WG의 잘린 ZIP은 당시 대조에서 원격 판과 크기·끝 64바이트도 같았다. 이 WG meetings 에는 예전 일회성 복구(7z 종료코드 2 허용)가 남긴 잘린 문서가 2곳(TSGR5_98_Athens R5-231551, TSGR5_99_Incheon R5-233273)에 있었다. 지금 추출기로 같은 입력에서 다시 만들 수 없는 산출이라 지웠다. zipfile 이 거부하고 7z 가 종료코드 0 으로 푸는 zip 11개(Deflate64, TSGR5_90_Electronic 8 · TSGR5_91_Electronic 3)는 지금 추출기로 빈 자리에 다시 풀어 견주었다. 문서 바이트는 같았지만 안쪽 zip 이 TDoc 폴더 직속에 풀리고 zip 은 지워진 배치였다. 직속에 문서가 여럿 놓이면 phase-6 `find_docx_file` 이 고르는 후보가 늘어나므로, 지금 추출기의 배치(zip 은 남기고 옆의 제 이름 폴더에 푼다)로 바꿨다. 지운 자리는 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 '깨짐' 으로 센다.

이 WG meetings 에는 RAR 기고가 하나(TSGR5_96_Electronic R5-224813, RAR5) 있고, 예전에 다른 도구로 풀어 둔 산출이 libarchive 로 다시 푼 것과 바이트가 같다. `.rar` 확장자로 따로 올라온 TSGR5_97_Toulouse R5-227541.rar 는 같은 번호의 `.zip` 이 함께 올라와 있고 추출기는 `.zip` 만 TDoc 입력으로 받는다. 두 파일의 문서는 바이트가 같다.

이 WG meetings 에서는 바깥 ZIP 항목 79개(대응 변환본 `.docx` 22개 포함)와 안쪽 ZIP 항목 12개(쌍둥이 4개 포함, 예: R5-203867 안 R5-203866의 `–`, R5-195517 안 폴더 이름의 `”`)에 이름 인코딩 잔재가 있었다. 각 파일의 바이트가 ZIP 안의 원본 항목과 같은지 확인한 뒤 원래 이름으로 옮겼다.

## Troubleshooting

### Issue: 0-byte ZIP 파일 (3건)
- **증상**: 회의 TDoc zip 추출 시 "File is not a zip file" 에러
- **확인한 상태**: 당시 3GPP FTP에서 받은 원본 크기가 0 bytes였다.
- **재확인 방법**: 당시 `curl`로 직접 내려받은 파일도 0 bytes였다. 파일 생성·업로드 과정의 원인은 별도 근거로 확인한다.
- **위치**: TSGR5_89_Electronic의 R5-205114, R5-205121, R5-205116
- **규모와 처리**: 회의 TDoc ZIP 63,388개 중 3건(0.005%). 당시 원본에서는 문서를 추출할 수 없어 제외 목록에 기록했다. 원격 파일이 갱신되면 다시 수집·추출한다.
