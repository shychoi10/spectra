# Step-1: Ontology 구축

## 개요

RAN5 TDoc List에서 Tdoc · CR · LS 메타데이터와 참조 클래스(Meeting, Company 등)를 뽑아 JSON-LD 인스턴스를 만든다. 아래 입력 38개(회의 37개)와 출력 수치는 원문 보완 전 엑셀 기준선이다. 현행 원문 보완 7건과 재생성·신원 검증 절차는 [README의 원문 보완과 신원 검증](README.md#원문-보완과-신원-검증)을 따른다. 열 구성이 다른 목록을 어떻게 읽고 어떤 목록을 합치는지는 [README.md](README.md) 「입력 데이터」에 있다.

## Stage

| Stage | 스크립트 | 산출물 |
|-------|---------|--------|
| A | `01_company_normalization.py` | `company_raw.json` · `company_aliases.json` · `company_aliases_significant.json` (Company 188개) |
| B | `02_reference_classes.py` | 참조 클래스 8개 JSON-LD (10,447개) |
| C | `03_tdoc_instances.py` | Tdoc · CR · LS JSON-LD (65,375개) |
| D | `04_validation.py` | 검증 리포트 `logs/tsg/RAN/formal/RAN5/phase-1/VALIDATION_REPORT.md` |

모든 단계가 규칙 기반이다. LLM 을 부르는 단계는 없다. 아래 수치는 당시 출력 파일에서 센 기준선이다. Neo4j 의 누적 수치는 Phase-2~11 적재도 포함한다([step2_database.md](step2_database.md)).

## Company 정규화 (Stage A)

- Source 칸에서 역할 표기(괄호, 역할 접미사)를 떼어 내고 회사 이름을 하나씩 나눈다(`submitter_roles.py`).
- 코드의 별칭 사전(`KNOWN_ALIASES`), 기존 RAN1 의 `company_aliases_significant.json` 보조 맵, 대소문자만 다른 이름 순으로 이름을 묶는다. RAN1 보조 파일이 없는 환경에서는 내장 별칭과 RAN5 입력으로 정규화한다.
- Source 칸에서 나온 고유 이름은 600개다(`company_raw.json` 의 `by_frequency`). 별칭을 묶은 대표 이름은 430개다(`company_aliases.json`).
- `--min-company-tdocs`로 별칭까지 합친 최소 기고 수를 정한다(기본 10, 소량 검증 1). 당시 기본값 기준선은 Company 188개다(`company_aliases_significant.json`).
- 이 기준선의 JSON-LD 에서 `submittedBy` 에 회사가 둘 이상 들어 있는 TDoc 은 18,050건(27.6%)이다.

## 참조 클래스 (Stage B)

| 클래스 | 인스턴스 |
|--------|---------|
| Meeting | 37 |
| Release | 13 |
| Company | 188 |
| Contact | 327 |
| WorkItem | 407 |
| AgendaItem | 9,246 |
| Spec | 77 |
| WorkingGroup | 152 |
| **합계** | **10,447** |

- AgendaItem 은 회의와 안건 번호를 묶은 키로 중복을 없앤다.
- Spec 번호는 끝자리 0 이 빠진 숫자 셀(38.3 → 38.300)과 `TS` · `TR` 접두사를 고치고, spec 번호 꼴이 아닌 값은 버린다. Spec 칸에 릴리스 값이 밀려 들어온 행은 Version 칸에서 spec 번호를 되찾는다.
- Release 는 Release 칸 값 가운데 `Rel-` 로 시작하는 것만 남긴다.

## TDoc 인스턴스 (Stage C)

| 클래스 | 인스턴스 |
|--------|---------|
| Tdoc (직접) | 8,750 |
| CR (CR 54,094 + pCR 1,959 + draftCR 34) | 56,087 |
| LS (LS in 354 + LS out 184) | 538 |
| **합계** | **65,375** |

같은 회의의 목록이 두 벌인 #98 은 뒤에 읽힌 목록을 앞 목록에 열 단위로 합친다. 합친 기록은 출력 폴더의 `duplicate_input_merge.txt` 에 있다. 건너뛴 파일은 없다.

## 검증 (Stage D)

| 항목 | 결과 |
|------|------|
| 클래스별 인스턴스 수와 합계 | PASS (Tdoc 8,750 · CR 56,087 · LS 538) |
| 필수 속성 | PASS |
| 내부 참조 | PASS — Company 인스턴스가 없는 저빈도 회사의 `submittedBy` 595건, 3GPP 밖 문서를 가리키는 `originalLS` 68건 · `replyTo` 12건은 참고로만 적는다 |
| Enum 값 | WARN — Release 인스턴스 `Rel-20` · `Rel-21` 이 Spec 의 releaseName 값 목록에 없다 |

당시 Enum WARN은 `04_validation.py`의 `KNOWN_WARN_AXES`에 선언돼 종료 코드 0이었다. 현행 검증은 입력 자료 기준 예상 건수·WARN 선언을 `phase1_count_contract`로 읽으며, 선언과 실제 WARN 축이 일치할 때 종료 코드 0이다. `Rel-20` 을 고른 TDoc 은 23건, `Rel-21` 을 고른 TDoc 은 `R5-264018` 1건이다.

## JSON-LD 출력 파일

| 파일 | 인스턴스 | 크기 |
|------|----------|------|
| tdocs.jsonld | 65,375 | 56.6 MB |
| agenda_items.jsonld | 9,246 | 1.9 MB |
| contacts.jsonld | 327 | 0.1 MB |
| work_items.jsonld | 407 | 0.1 MB |
| companies.jsonld | 188 | 0.0 MB |
| working_groups.jsonld | 152 | 0.0 MB |
| specs.jsonld | 77 | 0.0 MB |
| meetings.jsonld | 37 | 0.0 MB |
| releases.jsonld | 13 | 0.0 MB |
| **총계** | **75,822** | **약 58.8 MB** |

크기는 MiB 다. 출력 폴더에는 이 밖에 처리 기록 `duplicate_input_merge.txt` 가 있다.

## 실행 방법

```bash
# 1. Company 정규화
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/01_company_normalization.py

# 2. 참조 클래스 생성
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/02_reference_classes.py

# 3. TDoc 인스턴스 생성
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/03_tdoc_instances.py

# 4. 검증
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/04_validation.py
```

## 파일 위치

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN5/TDoc_List/  # 입력: 엑셀 38개
├── intermediate/tsg/RAN/formal/RAN5/phase-1/      # 중간: company_raw · company_aliases · company_aliases_significant
└── output/tsg/RAN/formal/instances/phase-1/RAN5/  # 출력: JSON-LD 9개 + 처리 기록 1개

scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # 파일 이름에서 회의 id 를 뽑는다 (02 · 03 공용)
├── submitter_roles.py      # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
└── tdoc_list_binding.py    # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다 (01 · 02 · 03 공용)
```

온톨로지 스키마는 `ontology/schema/tdoc-ontology.ttl` 로 5 WG 가 함께 쓴다. Spec 은 [design-spec/tdoc_ontology_specs(Tdoc_list).md](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md) 다.
