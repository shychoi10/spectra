# Phase-0, Step-4: Extract Downloaded ZIP Files (RAN3)

## Objective

다운로드한 ZIP 파일을 추출하여 개별 문서 파일로 변환

## 저장된 추출 결과

아래 수치는 당시 입력의 추출 기록이다. 현재 입력은 추출기와 `check_unextracted_inputs.py`로 확인한다.

### Meetings

| 항목 | 값 |
|------|-----|
| 입력 (TDoc zip, `source/<회의>/Docs/*.zip`) | 59,188개 |
| `derived/` 회의 트리의 파일 (안쪽 zip · 회의 단위 파일 포함) | 87,878개 |
| nested ZIP | 포함 (재귀 추출) |
| 0-byte ZIP | 5건 (3GPP FTP 원본 문제) |

### Change Requests

| 항목 | 값 |
|------|-----|
| TSG zip (`source/Rel-*/TSG/*.zip`) | 682개, 풀린 폴더 682개 |
| `derived/` 파일 (변환 단계 뒤) | 6,911 files (`.docx` 5,223 · `.doc` 1,688), 870 MB |

CR 입력 범위·배치·재실행·오류 처리는 [압축 해제 공통 동작](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract)을 따른다. 이 WG의 실행 명령과 당시 관측은 아래에 둔다.

## 실행 방법

```bash
# RAN3 meetings 추출
python3 scripts/tsg/RAN/formal/RAN3/phase-0/extract/extract_meetings.py --workers 8

# RAN3 CR 추출 (source/derived 는 스크립트 상수, 인자는 --workers 와 --dest 뿐)
python3 scripts/tsg/RAN/formal/RAN3/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN3/derived/
├── TSGR3_91/
│   ├── Docs/{R3-NNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR3_130/

data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
└── Rel-19/TSG/{RP-NNNNNN}/{files...}
```

## 기술 사항

- nested ZIP: 재귀 추출 (max_depth=10)
- 0-byte ZIP: 당시 서버 재수집본도 0바이트였던 입력 5건. 원본 상태별로 분류한다.
- Resume: 이미 풀린 zip 은 다시 풀지 않고, 그 자리의 안쪽 zip 은 다시 본다

이 WG meetings 에서 안쪽 zip 이 풀리지 않은 채 남은 TDoc 폴더 3곳을 이 규칙으로 다시 풀어 폴더 8개가 새로 생겼고, 문서 선택이 바뀐 TDoc 은 없다. 지금 TDoc 폴더 안 zip 57개는 모두 같은 이름 폴더로 풀려 있다.

이 WG의 잘린 ZIP은 당시 대조에서 원격 판과 크기·끝 64바이트도 같았다. 이 WG meetings 에는 예전 일회성 복구(7z 종료코드 2 허용)가 남긴 잘린 문서가 2곳(TSGR3_95 R3-170839, TSGR3_107bis_e R3-202631)에 있었다. 지금 추출기로 같은 입력에서 다시 만들 수 없는 산출이라 지웠다. zipfile 이 거부하고 7z 가 종료코드 0 으로 푸는 zip 1개(Deflate64)는 지금 추출기로 빈 자리에 다시 풀어 견주었고 산출과 바이트가 같았다. 지운 자리는 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 '깨짐' 으로 센다.

이 WG 의 meetings · change-requests 입력에는 RAR 서명으로 시작하는 파일이 없다.

> 주의: TSGR3_120 R3-233368.zip 과 TSGR3_121 R3-234637.zip 은 zip 이 아니라 `<## NASCA DRM FILE - VER1.00 ##>` 머리로 시작하는 DRM 암호화 파일이다. 열쇠 없이는 풀 수 없어 `check_unextracted_inputs.py` 가 '비zip' 으로 센다.

## Troubleshooting

### Issue: 0-byte ZIP 파일 (5건)
- **증상**: ZIP 추출 시 "File is not a zip file" 에러
- **확인한 상태**: 당시 `curl`로 직접 재수집한 파일도 0바이트였다. 업로드 과정의 원인은 별도 근거로 확인한다.
- **규모와 처리**: 회의 TDoc ZIP 59,188개 중 5건(0.008%). 당시 입력에서는 문서를 추출할 수 없어 원본 상태로 구분하고 원격 갱신 시 다시 확인한다.
- **대상**: TSGR3_107_e 의 R3-201241 · R3-201352, TSGR3_108-e 의 R3-204134 · R3-204174 · R3-204258
- **교훈**: 0-byte ZIP은 FTP HEAD로 서버 원본 크기 확인 필요

> 주의: TSGR3_108-e R3-204262.zip(222바이트)은 0바이트 zip 이 아니다. 온전한 zip 이고, 담긴 항목 `R3-204262 was R3-203541 TP for TS36.423.docx` 가 0바이트다. 추출은 성공하고 빈 문서 하나가 남는다.
