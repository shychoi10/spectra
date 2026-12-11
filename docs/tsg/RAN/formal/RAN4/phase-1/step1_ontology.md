# Step-1: Ontology 구축

## 개요

RAN4 TDoc List 엑셀 65개(xlsx 55 · xlsm 10, 회의 61개)에서 Tdoc · CR · LS 메타데이터와 참조 클래스(Meeting, Company 등)를 뽑아 JSON-LD 인스턴스를 만든다. 어떤 파일을 건너뛰고 어떤 목록을 합치는지는 [README.md](README.md) 「입력 데이터」에 있다.

## Stage

| Stage | 스크립트 | 산출물 |
|-------|---------|--------|
| A | `01_company_normalization.py` | `company_raw.json` · `company_aliases.json` · `company_aliases_significant.json` (Company 301개) |
| B | `02_reference_classes.py` | 참조 클래스 8개 JSON-LD (23,823개) |
| C | `03_tdoc_instances.py` | Tdoc · CR · LS JSON-LD (174,739개) |
| D | `04_validation.py` | 검증 리포트 `logs/tsg/RAN/formal/RAN4/phase-1/VALIDATION_REPORT.md` |

모든 단계가 규칙 기반이다. LLM 을 부르는 단계는 없다. 아래 수치는 지금 디스크의 출력 파일에서 센 값이다. Neo4j 의 수치는 Phase-2~11 적재가 같은 DB 에 쌓여 이보다 크다([step2_database.md](step2_database.md)).

## Company 정규화 (Stage A)

- Source 칸에서 역할 표기(괄호, 역할 접미사)를 떼어 내고 회사 이름을 하나씩 나눈다(`submitter_roles.py`).
- 코드의 별칭 사전(`KNOWN_ALIASES`)과 RAN1 의 `company_aliases_significant.json` 으로 이름을 묶는다.
- Source 칸에서 나온 고유 이름은 1,218개다(`company_raw.json` 의 `by_frequency`). 별칭을 묶은 대표 이름은 882개다(`company_aliases.json`).
- `--min-company-tdocs`로 별칭 합산 최소 기고 수를 지정한다(기본 10, 소량 검증 1). 기존 기본 기준의 출력은 Company 301개(`company_aliases_significant.json`).
- 지금 JSON-LD 에서 `submittedBy` 에 회사가 둘 이상 들어 있는 TDoc 은 39,284건(22.5%)이다.

## 참조 클래스 (Stage B)

| 클래스 | 인스턴스 |
|--------|---------|
| Meeting | 61 |
| Release | 14 |
| Company | 301 |
| Contact | 887 |
| WorkItem | 1,284 |
| AgendaItem | 20,680 |
| Spec | 334 |
| WorkingGroup | 262 |
| **합계** | **23,823** |

- AgendaItem 은 회의와 안건 번호를 묶은 키로 중복을 없앤다.
- Spec 번호는 끝자리 0 이 빠진 숫자 셀(38.3 → 38.300)과 `TS` · `TR` 접두사를 고치고, spec 번호 꼴이 아닌 값은 버린다.

## TDoc 인스턴스 (Stage C)

| 클래스 | 인스턴스 |
|--------|---------|
| Tdoc (직접) | 92,031 |
| CR (CR 36,625 + draftCR 25,191 + pCR 15,585) | 77,401 |
| LS (LS out 3,760 + LS in 1,547) | 5,307 |
| **합계** | **174,739** |

같은 회의의 목록이 두 벌인 #114bis · #115 · #117 은 뒤에 읽힌 목록을 앞 목록에 열 단위로 합친다. 한 파일 안에서 같은 TDoc 이 여러 행에 나오는 경우도 같은 방식으로 합친다. 회의가 다른데 tdocNumber 가 겹친 경우는 없다. 합친 기록은 출력 폴더의 `duplicate_input_merge.txt` 에, 건너뛴 파일은 `skipped_non_tdoc_files.txt` 에 있다.

## 검증 (Stage D)

| 항목 | 결과 |
|------|------|
| 클래스별 인스턴스 수와 합계 | PASS (Tdoc 92,031 · CR 77,401 · LS 5,307) |
| 필수 속성 | WARN — #82bis 에서 제목이 `Void` 인 13행의 상태 · 예약일 누락 26건. `hasContact` 가 빈 TDoc 2,304건은 검사하지 않는다 |
| 내부 참조 | WARN — 없는 대상을 가리키는 `revisedTo` 1 |
| Enum 값 | WARN — type 5가지 1,399건 · status 6가지 41건 · For 6가지 614건 · releaseName 1가지 1건 |

세 WARN 은 `04_validation.py` 의 `KNOWN_WARN_AXES` 에 선언돼 있어 종료 코드는 0 이다. 건수와 값의 목록, 그리고 Spec 과 맞지 않는 검사 기준은 [README.md](README.md) 「알려진 한계」에 있다.

## JSON-LD 출력 파일

| 파일 | 인스턴스 | 크기 |
|------|----------|------|
| tdocs.jsonld | 174,739 | 131.5 MB |
| agenda_items.jsonld | 20,680 | 4.6 MB |
| contacts.jsonld | 887 | 0.2 MB |
| work_items.jsonld | 1,284 | 0.2 MB |
| companies.jsonld | 301 | 0.1 MB |
| working_groups.jsonld | 262 | 0.0 MB |
| specs.jsonld | 334 | 0.0 MB |
| meetings.jsonld | 61 | 0.0 MB |
| releases.jsonld | 14 | 0.0 MB |
| **총계** | **198,562** | **약 136.6 MB** |

크기는 MiB 다. 출력 폴더에는 이 밖에 처리 기록 `duplicate_input_merge.txt` · `skipped_non_tdoc_files.txt` 가 있다.

## 실행 방법

```bash
# 1. Company 정규화
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/01_company_normalization.py

# 2. 참조 클래스 생성
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/02_reference_classes.py

# 3. TDoc 인스턴스 생성
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/03_tdoc_instances.py

# 4. 검증
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/04_validation.py
```

## 파일 위치

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN4/TDoc_List/  # 입력: 엑셀 65개
├── intermediate/tsg/RAN/formal/RAN4/phase-1/      # 중간: company_raw · company_aliases · company_aliases_significant
└── output/tsg/RAN/formal/instances/phase-1/RAN4/  # 출력: JSON-LD 9개 + 처리 기록 2개

scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # 파일 이름에서 회의 id 를 뽑는다 (02 · 03 공용)
├── submitter_roles.py      # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
└── tdoc_list_binding.py    # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다 (01 · 02 · 03 공용)
```

온톨로지 스키마는 `ontology/schema/tdoc-ontology.ttl` 로 5 WG 가 함께 쓴다. Spec 은 [design-spec/tdoc_ontology_specs(Tdoc_list).md](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md) 다.
