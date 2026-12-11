# Step 1: Ontology 구축

## 개요

RAN3 TDoc List 엑셀 63개(xlsx 56 · xlsm 7, 회의 60개)에서 Tdoc · CR · LS 메타데이터와 참조 클래스(Meeting, Company 등)를 뽑아 JSON-LD 인스턴스를 만든다.

## Stage

| Stage | 스크립트 | 산출물 |
|-------|---------|--------|
| A | `01_company_normalization.py` | `company_raw.json` · `company_aliases.json` · `company_aliases_significant.json` (Company 188개) |
| B | `02_reference_classes.py` | 참조 클래스 8개 JSON-LD (5,827개) |
| C | `03_tdoc_instances.py` | Tdoc · CR · LS JSON-LD (60,566개) |
| D | `04_validation.py` | 검증 리포트 `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md` |

모든 단계가 규칙 기반이다. LLM 을 부르는 단계는 없다. 아래 수치는 지금 디스크의 출력 파일에서 센 값이다. Neo4j 의 수치는 Phase-2~11 적재가 같은 DB 에 쌓여 이보다 크다([step2_database.md](step2_database.md)).

## Company 정규화 (Stage A)

- Source 칸에서 역할 표기(괄호, 역할 접미사)를 떼어 내고 회사 이름을 하나씩 나눈다(`submitter_roles.py`).
- 코드의 별칭 사전(`KNOWN_ALIASES`)과 RAN1 의 `company_aliases_significant.json` 으로 이름을 묶는다.
- Source 칸에서 나온 고유 이름은 935개다(`company_raw.json` 의 `by_frequency`). 별칭을 묶은 대표 이름은 730개다(`company_aliases.json`).
- 별칭을 합친 뒤 `--min-company-tdocs` 기준(기본 10건)을 적용한다. 기존 기본값 산출물은 Company 188개다(`company_aliases_significant.json`).
- 지금 JSON-LD 에서 `submittedBy` 에 회사가 둘 이상 들어 있는 TDoc 은 16,553건(27.3%)이다.

## 참조 클래스 (Stage B)

| 클래스 | 인스턴스 |
|--------|---------|
| Meeting | 60 |
| Release | 13 |
| Company | 188 |
| Contact | 425 |
| WorkItem | 570 |
| AgendaItem | 4,200 |
| Spec | 129 |
| WorkingGroup | 242 |
| **합계** | **5,827** |

- AgendaItem 은 회의와 안건 번호를 묶은 키로 중복을 없앤다.
- Spec 번호는 끝자리 0 이 빠진 숫자 셀(38.3 → 38.300)과 `TS` · `TR` 접두사를 고치고, spec 번호 꼴이 아닌 값은 버린다.

## TDoc 인스턴스 (Stage C)

| 클래스 | 인스턴스 |
|--------|---------|
| Tdoc (직접) | 31,399 |
| CR (CR 16,937 + pCR 3,802 + draftCR 3,265) | 24,004 |
| LS (LS out 3,003 + LS in 2,160) | 5,163 |
| **합계** | **60,566** |

같은 회의의 목록이 두 벌 들어온 #121 · #125bis · #129bis 에서 겹친 2,840행(1,144 · 864 · 832)을 앞 행에 열 단위로 합친다. 빈 칸을 채운 기록, Status 가 `available` 에서 결정 값으로 바뀐 기록 143건, 둘 다 실질값인데 달라 먼저 온 값을 남긴 기록 1,174건이 출력 폴더의 `duplicate_input_merge.txt` 에 있다. 회의가 다른데 tdocNumber 가 겹친 경우는 없다.

워크북에 시트가 여럿이면 이름에 `tdoc` 과 `list` 가 든 시트를 읽는다. #129 는 그 시트(963건)가 `Final_All TDocs` 시트의 진부분집합이라, 뒤에 `Final_All TDocs` 를 이어 읽어 그 시트에만 있는 88건을 더한다. #125bis · #127-bis · #127 은 다른 시트에 읽는 시트에 없는 TDoc 이 있지만(5 · 11 · 1건) 어느 쪽도 다른 쪽을 다 담지 않아 다른 시트를 읽지 않는다. 이 처리 기록은 출력 폴더의 `skipped_non_tdoc_files.txt` 에 있다.

## 검증 (Stage D)

| 항목 | 결과 |
|------|------|
| 클래스별 인스턴스 수와 합계 | PASS (Tdoc 31,399 · CR 24,004 · LS 5,163) |
| 필수 속성 | PASS — `hasContact` 가 빈 TDoc 5,808건은 Spec §9.2 가 `hasContact` 를 0..* 로 두어 검사하지 않는다 |
| 내부 참조 | WARN — 없는 대상을 가리키는 `hasContact` 11 · `replyTo` 1 |
| Enum 값 | WARN — For 열 4가지 1,417건 · Status 10가지 88건 |

두 WARN 은 `04_validation.py` 의 `KNOWN_WARN_AXES` 에 선언돼 있어 종료 코드는 0 이다. 건수와 값의 목록은 [README.md](README.md) 「알려진 한계」에 있다.

## JSON-LD 출력 파일

| 파일 | 인스턴스 | 크기 |
|------|----------|------|
| tdocs.jsonld | 60,566 | 45.5 MB |
| agenda_items.jsonld | 4,200 | 0.9 MB |
| contacts.jsonld | 425 | 0.1 MB |
| work_items.jsonld | 570 | 0.1 MB |
| companies.jsonld | 188 | 0.0 MB |
| working_groups.jsonld | 242 | 0.0 MB |
| specs.jsonld | 129 | 0.0 MB |
| meetings.jsonld | 60 | 0.0 MB |
| releases.jsonld | 13 | 0.0 MB |
| **총계** | **66,393** | **약 46.6 MB** |

크기는 MiB 다. 출력 폴더에는 이 밖에 처리 기록 `duplicate_input_merge.txt` · `skipped_non_tdoc_files.txt` 가 있다.

## 실행 방법

```bash
# 1. Company 정규화
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/01_company_normalization.py

# 2. 참조 클래스 생성
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/02_reference_classes.py

# 3. TDoc 인스턴스 생성
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/03_tdoc_instances.py

# 4. 검증
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/04_validation.py
```

## 파일 위치

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN3/TDoc_List/  # 입력: 엑셀 63개
├── intermediate/tsg/RAN/formal/RAN3/phase-1/      # 중간: company_raw · company_aliases · company_aliases_significant
└── output/tsg/RAN/formal/instances/phase-1/RAN3/  # 출력: JSON-LD 9개 + 처리 기록 2개

scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # 파일 이름에서 회의 id 를 뽑는다 (02 · 03 공용)
├── submitter_roles.py      # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
├── date_swap.py            # 날짜 열의 일·월 뒤바뀜을 열 단위로 판정한다 (03 사용)
└── tdoc_list_binding.py    # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다 (01 · 02 · 03 공용)
```
