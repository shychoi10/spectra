# ontology/input/ — 이 PC에서 준비하는 파서 입력

이 폴더는 다운로드한 원문을 기존 파서의 입력 형식과 경로에 맞춰 놓는 자리입니다.
설치용 소스 묶음에는 이 안내만 전달하고, 문서·제목 목록·TR 매핑은 각 PC의 새로 받은 자료에서 만듭니다.
최초 설치는 [설치 안내](../../docs/common/process/internal_install_guide.md)를 따릅니다.

모든 원문이 이 폴더를 거치는 것은 아닙니다. TS 구조·절 파서와 CR 파서는 `data/corpus/`를
직접 읽습니다. 원문 준비, 파싱, DB 적재와 CQ 통과는 각각 다른 상태입니다.

## 경로와 실행 순서의 정본

WG·문서 유형별 경로는 [axis.py](../../scripts/common/common/axis.py), 최초 구축의 입력·출력 관계와
실행 순서는 [stages.yaml](../../scripts/common/bootstrap/stages.yaml)이 선언합니다.
[입력 출처 분류](../../scripts/common/bootstrap/seeds/input_provenance.json)는 기존 파일의 반입 여부와
새 파일을 생성하는 단계를 기록합니다. `{WG}`·`{spec}`·`{Rel-N}`은 경로 형식을 설명하는 자리입니다.

```text
ontology/input/
├── README.md
├── spec_titles.json                         # 새 TS·TR 표지에서 만든 제목 목록
└── tsg/RAN/formal/
    ├── meetings/{WG}/
    │   ├── TDoc_List/                       # 선택 회의의 TDoc 목록
    │   └── Final_Report/                    # 선택 회의의 최종 보고서
    └── TR/{WG}/
        ├── {spec}/*.docx                    # 검증한 최신 flat TR 입력
        ├── tr_impact_mapping.csv            # RAN1~5: 원문 판정·독립 검토 후 생성
        ├── tr_workitem_mapping.csv          # RAN1만: 같은 절차의 WorkItem 매핑
        └── tr_impact_grounded.json          # TSG_RAN만: 벡터 구축 뒤의 topical 판정
```

위 트리는 최초 구축이 생성하는 입력을 설명합니다. 새 설치 직후에는 파일이 아직 없습니다.
`TS/{WG}/` 같은 증분 처리의 작업 경로와 기존 개발 폴더에 남은 사본은 아래 최초 구축 입력과
구분합니다. 현재 파일의 존재만으로 출처나 준비 완료를 판정하지 않습니다.

## 원문 유형별 준비·사용 단계와 검증 기록

입력 준비 과정에서 원문·출력 경로와 SHA 등을 담은 검증 기록(receipt)을 남깁니다.
공통 저장 위치는 `logs/common/bootstrap/inputs/`이며, 아래 표의 파일은 각 PC에서 해당 단계를
실행할 때 생깁니다. 실행 순서와 인자는 `stages.yaml`을 따릅니다.

| 입력 | 준비 단계와 확인 내용 | 사용하는 단계 | 검증 기록 |
|---|---|---|---|
| `meetings/{WG}/TDoc_List/`, `Final_Report/` | `p0.prepare.meetings` → `prepare_inputs.py --kind meetings`. 선택 회의의 해제·변환 결과를 검사하고 Phase-10의 귀속·목록 선택·보고서 판본 규칙으로 입력 준비 | Phase 1의 TDoc·회사·참조 클래스, Phase 2의 결정 추출 | `meetings-{WG}.json`: 선택 원문과 출력 경로·SHA |
| `TR/{WG}/{spec}/*.docx` | `p0.prepare.tr` → `prepare_inputs.py --kind tr`. 공식 다운로드 검증 기록과 최신 flat 원문을 대조하고 필요한 DOC 변환 뒤 입력 준비 | Phase 5의 TR 구조, Phase 9의 TR 절 | `tr-{WG}.json`: 원문·변환 문서·출력 SHA, `missing_flat_specs`, `unavailable_specs`, 다운로드 검증 기록 |
| `spec_titles.json` | `p0.prepare.titles` → `prepare_inputs.py --kind titles --wg common`. 새 TS·TR 표지의 규격 번호·판·release·제목을 읽음 | Phase 1·4·5 등 제목을 사용하는 생성기 | `titles.json`: 채택 문서와 표지 정보, `missing`, `rejected`, 출력 SHA |
| RAN1~5의 `tr_impact_mapping.csv`, RAN1의 `tr_workitem_mapping.csv` | `p5.prepare.mappings` → `prepare_tr_mappings.py --mode build`. 승인 CLI의 원문 기반 작성과 별도 호출의 독립 검토를 검증한 뒤 생성 | Phase 5의 파서·JSON-LD 생성·적재; RAN5는 파서부터 impact CSV를 읽음 | `tr-mappings-{WG}.json`: `status: accepted`, 작성·검토·출력 SHA와 coverage. 작업 자료는 `logs/common/bootstrap/tr-evidence/{WG}/` |
| TSG_RAN의 `tr_impact_grounded.json` | `p5.tsgran.impact_evidence`·`cluster` 뒤 `adjudicate`. TR 절과 RAN1~5 TS 절의 로컬 벡터 증거 manifest를 검사하고 고정 규칙 적용 | `p5.tsgran.grounded_jsonld`와 영향 엣지 적재 | 출력 `meta.sourceEvidenceManifest`, `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/`의 현재 manifest와 팩, 단계 로그 |

TR 다운로드에서 공식 목록으로 확인한 부재와 전송·권한·구조 오류를 구분합니다. TR 입력 준비의
`unavailable_specs`와 제목 준비의 `missing`·`rejected`를 읽고, 필요한 자료와 후속 gate의 조건을
확인합니다. 파일 수나 폴더 생성만으로 전체 자료가 준비됐다고 기록하지 않습니다.

### 이 폴더를 거치지 않는 최초 구축 입력

| 유형 | 실제 입력과 사용 단계 | 먼저 확인할 기록 |
|---|---|---|
| TS 구조·TS 절 | `data/corpus/tsg/RAN/formal/TS/{WG}/source/{spec}/{Rel-N}/`와 해당 변환 결과. Phase 3의 구조 파서, Phase 7의 절 파서·release 절 파서가 사용 | `spec-archive-TS-{WG}.json`, TS 변환·표지 검사와 각 파서의 단계 로그 |
| CR | `data/corpus/tsg/RAN/formal/change-requests/{WG}/derived/Rel-*/TSG/…`. [cr_inputs.py](../../scripts/tsg/RAN/formal/common/cr_inputs.py)가 Phase 4·8의 문서 선택·변환 누락 처리를 공통화 | `cr-{WG}-{release}.json`, 공식 release·HTTP 기록, 다운로드 검증·해제·변환과 파서 로그 |
| 회의 TDoc 본문 | `data/corpus/tsg/RAN/formal/meetings/{WG}/derived/{회의}/Docs/`. Phase 6의 본문 파서가 사용 | `logs/tsg/RAN/formal/{WG}/phase-0/urls/`의 다운로드·파일 검증 기록과 단계 로그 |

기존 개발 폴더의 `ontology/input/tsg/RAN/formal/CR/{WG}/`는 과거에 만든 별도 사본입니다.
최초 구축은 이를 복사하거나 채우지 않고 위 CR `derived` 경로를 사용합니다. 사본의 존재를
현재 파서의 입력 범위로 세지 않습니다. 원문 보존과 기존 자산 정리는 별도 작업으로 다룹니다.

## 파생 입력을 준비한 상태와 검증을 통과한 상태

`prepare_inputs.py`는 파일 준비와 출처 확인을 수행합니다. 입력 검증 기록이 생긴 뒤에도 파싱·
JSON-LD 검사·적재·CQ는 각 단계에서 실행합니다. TR CSV는 인용·원문 해시·전수 coverage·
독립 검토가 수용되어야 `accepted`로 생성합니다. 근거가 부족한 `unresolved`는 해당 생성 단계의
미결 상태로 남습니다. TSG_RAN의 `TopicalCandidate`는 원문 기반 주제 관련성 판정이며,
과거의 실제 편집 결과를 증명하는 RAN1~5의 CSV 판정과 구분합니다.

Phase 1은 선택 TDoc 자료와 정규화 규칙에서
[prepare_phase1_counts.py](../../scripts/common/bootstrap/prepare_phase1_counts.py)가 기대 신원·건수를
먼저 계산하고 `logs/common/bootstrap/formal-p1-contracts/{WG}/expected-counts.json`에 자료·규칙 해시와 함께 기록합니다.
기존 개발 DB나 과거 JSON-LD의 총계를 새 설치의 정답으로 가져오지 않습니다.

CQ(Competency Question)는 구축된 지식 기반이 답해야 하는 검증 질문입니다.
[materialize_formal_cq.py](../../scripts/common/bootstrap/materialize_formal_cq.py)는 작성된 CQ 정의와
질문·판정 계약의 SHA를 보존해 기존 검증기 입력을 준비합니다. `formal-cq-{WG}.json`의
`definitions_ready`는 질문 준비 상태입니다. CQ 통과는 후속 gate가 자신의 새 DB·컬렉션에서
측정한 결과이며, 기대 건수 준비나 입력 파일 생성과 함께 세지 않습니다.

실행기의 계획·단계 상태와 `logs/common/bootstrap/steps/`를 함께 읽고, 자신이 선택한 WG와
회의 범위의 gate 결과를 확인합니다. 재개·부분 실행·CQ 필수 회의 조건은
[설치 안내](../../docs/common/process/internal_install_guide.md)에 있습니다.

## 읽기 전용으로 경로와 계약 확인

저장소 루트에서 실행합니다. `PY`는 `install.sh --plan`으로 준비한 가상환경입니다.
아래 명령은 CLI 사용법과 입력 순서를 조회하며 원문 수집·파싱·DB 적재를 시작하지 않습니다.

```bash
PY=scripts/common/bootstrap/.venv/bin/python
"$PY" -B scripts/common/bootstrap/prepare_inputs.py --help
"$PY" -B scripts/common/bootstrap/prepare_tr_mappings.py --help
"$PY" -B scripts/common/bootstrap/check_input_stage_order.py
```

`rg`가 있는 환경에서는 다음과 같이 생성 도구와 실제 읽기 경로를 찾을 수 있습니다.
검색 결과를 볼 때에는 `source`·`derived`·파생 출력과 실행 이력을 구분합니다.

```bash
rg -n 'p0[.]prepare|p5[.]prepare[.]mappings|p5[.]tsgran' scripts/common/bootstrap/stages.yaml
rg -n 'ontology.*input|ontology_input|SOURCE_DIR|RAW_DIR' \
  scripts/common/bootstrap/prepare_inputs.py scripts/tsg/RAN/formal/common/cr_inputs.py \
  scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser
```

## 운영 중 보존할 것

다운로드·변환 원문과 준비 검증 기록은 재개 시 출처와 SHA를 대조하는 입력입니다. 실행 중에는
지우지 않습니다. 문서·CSV·JSON을 수동으로 바꾸어 완료 처리하지 않고 해당 생성 도구와 검증기로
재생성합니다. 관리하지 않는 기존 파일과의 충돌은 원문·검증 기록을 보존한 채 확인합니다.

macOS 부속 파일, Word 잠금 파일, 부분 다운로드와 0바이트 문서는 파서 입력과 구분합니다.
추출 결과의 잔재 검사는
[check_corpus_extraction_residue.py](../../scripts/common/data-integrity/check_corpus_extraction_residue.py)가
`data/corpus/**/derived/`를 대상으로 수행합니다. 이 폴더의 입력 준비 여부는 위 생성 검증 기록과
후속 파서·gate로 확인합니다. 정리할 때에는 실제 사용 관계와 보존 기간을 확인하며 원문이나
실행 중인 검증 기록을 임시 파일로 간주하지 않습니다.
