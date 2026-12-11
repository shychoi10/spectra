# Phase-0, Step-4: Extract Downloaded ZIP Files (RAN2)

## Objective

다운로드한 ZIP 파일을 추출하여 개별 문서 파일로 변환

## 저장된 추출 결과

아래 수치는 당시 입력의 추출 기록이다. 현재 입력은 추출기와 `check_unextracted_inputs.py`로 확인한다.

### Meetings

| 항목 | 값 |
|------|-----|
| 입력 (TDoc zip, `source/<회의>/Docs/*.zip`) | 120,670개 |
| `derived/` 회의 트리의 파일 (안쪽 zip · 회의 단위 파일 포함) | 167,459개 |
| nested ZIP | 포함 (재귀 추출) |
| 0-byte ZIP | 5건 (3GPP FTP 원본 문제) |

### Change Requests

| 항목 | 값 |
|------|-----|
| TSG zip (`source/Rel-*/TSG/*.zip`) | 922개, 풀린 폴더 922개 |
| `derived/` 파일 (변환 단계 뒤) | 11,322 files (`.docx` 9,675 · `.doc` 1,624 · `.zip` 23), 1,771 MB |

CR 입력 범위·배치·재실행·오류 처리는 [압축 해제 공통 동작](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract)을 따른다. 이 WG의 실행 명령과 당시 관측은 아래에 둔다.

## 실행 방법

```bash
# RAN2 meetings 추출
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_meetings.py --workers 8

# RAN2 CR 추출 (source/derived 는 스크립트 상수, 인자는 --workers 와 --dest 뿐)
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN2/derived/
├── TSGR2_93/
│   ├── Docs/{R2-NNNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR2_132/

data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
└── Rel-19/TSG/{RP-NNNNNN}/{files...}
```

## 기술 사항

- nested ZIP: 재귀 추출 (max_depth=10)
- 0-byte ZIP: 당시 서버 재수집본도 0바이트였던 입력 5건. 원본 상태별로 분류한다.
- Resume: 이미 풀린 zip 은 다시 풀지 않고, 그 자리의 안쪽 zip 은 다시 본다

이 WG meetings 에서 안쪽 zip 이 풀리지 않은 채 남은 TDoc 폴더 1곳을 이 규칙으로 다시 풀어 폴더 1개가 새로 생겼고, 문서 선택이 바뀐 TDoc 은 없다. 지금 TDoc 폴더 안 zip 93개는 모두 같은 이름 폴더로 풀려 있다.

이 WG의 잘린 ZIP은 당시 대조에서 원격 판과 크기·끝 64바이트도 같았다. 이 WG meetings 에는 예전 일회성 복구(7z 종료코드 2 허용)가 남긴 잘린 문서가 2곳(TSGR2_98 R2-1705945, TSGR2_99bis R2-1712010)에 있었다. 지금 추출기로 같은 입력에서 다시 만들 수 없는 산출이라 지웠다. zipfile 이 거부하고 7z 가 종료코드 0 으로 푸는 zip 1개는 지금 추출기로 빈 자리에 다시 풀어 견주었고 산출과 바이트가 같았다. 지운 자리는 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 '깨짐' 으로 센다.

이 WG meetings 에는 RAR 기고가 하나(TSGR2_103bis R2-1814205, RAR 4.x) 있고, 예전에 다른 도구로 풀어 둔 산출이 libarchive 로 다시 푼 것과 바이트가 같다.

> 주의: TSGR2_109_e R2-2000293.zip 은 zip 의 꼬리만 올라온 파일이다. 220,366바이트인데 끝의 중앙 목록 끝 표시는 항목 1개 · 중앙 목록 위치 2,317,348바이트를 가리켜, 원래 약 2.3 MB 였던 zip 의 앞부분이 없다. 원격에서 처음부터 다시 받은 판도 바이트가 같아 고칠 수 없다. `check_unextracted_inputs.py` 가 '비zip' 으로 센다.

이 WG meetings 에서는 바깥 ZIP 항목 91개(대응 변환본 `.docx` 20개 포함)와 안쪽 ZIP 항목 2개(R2-161959 · R2-161855 안의 R2-157109, 중국어 「副本」)에 이름 인코딩 잔재가 있었다. 각 파일의 바이트가 ZIP 안의 원본 항목과 같은지 확인한 뒤 원래 이름으로 옮겼다.

## Troubleshooting

### Issue: 0-byte ZIP 5건 (3GPP FTP 서버 원본)
- **증상**: 5개 미팅의 ZIP 파일이 0 bytes. ZIP 추출 시 "File is not a zip file" 에러
- **확인한 상태**: 당시 `curl`로 직접 재수집한 파일도 0바이트였다. 업로드 과정의 원인은 별도 근거로 확인한다.
- **규모와 처리**: 회의 TDoc ZIP 120,670개 중 5건(0.004%). 당시 입력에서는 문서를 추출할 수 없어 원본 상태로 구분했다. 대상은 R2-1701317, R2-2301086, R2-2301087, R2-2301090, R2-1806156이며 원격 갱신 시 다시 확인한다.
- **교훈**: 0-byte ZIP은 서버 원본 확인 필요 (FTP HEAD 요청으로 Content-Length 확인)
