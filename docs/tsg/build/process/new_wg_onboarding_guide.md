# 새 Working Group 데이터 투입 가이드

> 새 WG를 SPECTRA에 추가할 때 참고하는 가이드입니다.
> 레지스트리에 선언된 TSG와 WG에 적용합니다.
>
> **구조적 기준은 [`docs/common/standards/directory_structure_guide.md`](../../../common/standards/directory_structure_guide.md) 참조** (WG-first 원칙, 네이밍 컨벤션, 새 WG 추가 체크리스트)
>
> **경로·FTP URL·접두사의 기준은 `scripts/common/common/axis.py` 레지스트리입니다.**
> 아래 예시의 WG를 바꾸고 레지스트리 함수를 호출해 대상 경로를 확인하세요.

---

## 먼저 정할 사항

추가하려는 WG에서 어떤 질문을 해결할지, 어떤 공식 자료·메일을 받을지, 어느 회의·규격 판본부터 구축할지 정합니다. 이미 지원하는 WG의 범위만 바꾸려면 [에이전트 작업 안내](../../../common/process/internal_agent_workflow.md)를 먼저 따릅니다. 새 WG의 수집기·파서까지 추가할 때 이 문서의 레지스트리와 경로 규칙을 적용합니다.

작은 입력을 수집·파싱하고 KG와 Vector DB를 구축한 뒤, 목표 질문의 근거를 찾을 수 있는지 확인합니다. 이 검증을 마친 다음 범위를 넓힙니다. 기존 WG의 스키마·구축 단계는 참고하되, 새 자료의 형식·식별자·관계와 필요한 검증 질문은 실제 원문에 맞게 설계합니다.

## 1. 사전 조건

- 기준으로 삼을 WG 의 파이프라인이 정상 동작하는 상태
- 해당 WG 의 3GPP FTP/Portal 접근 가능
- `directory_structure_guide.md`의 "새 WG 추가 절차 체크리스트" 숙지

## 2. WG별 기본 정보 확인

WG의 TDoc 접두사·회의 폴더 접두사 집합·FTP 디렉터리·TSG 소속은 `axis.py`에서 관리합니다.
아래 코드로 확인하세요(`axis.py`는 CLI 진입점을 제공하지 않습니다).

```bash
python3 -c "
import sys; sys.path.insert(0, 'scripts/common/common'); import axis
for wg in sorted(axis.VALID_WGS):
    print(wg, axis.tsg_of(wg), axis.tdoc_pattern(wg).pattern,
          axis.meeting_folder_prefixes(wg), axis.ftp_url(wg, trailing_slash=True))
"
```

접두사는 WG별 레지스트리에서 확인하세요. `RAN5`는
`('TSGR5_', 'TSGR5__')` 두 종류이고 `TSG_RAN`은 `('TSGR_',)`입니다. `f"TSGR{wg[-1]}_"` 같은
유도식 대신 `axis.meeting_folder_prefixes()` / `axis.strip_meeting_prefix()`를 사용하세요.

**TS 시리즈는 `axis.ts_series(wg)`로 코퍼스에서 확인합니다.**
반환값 `None`은 디렉터리가 없다는 뜻입니다. 빈 튜플은 디렉터리는 있지만
두 자리 시리즈 번호 뒤에 `.` 또는 `_`가 오는 이름이 없다는 뜻입니다.

## 3. 디렉토리 구조

원본은 **코퍼스의 `source` 폴더**에 내려받습니다. 그중 파이프라인 입력으로 선택한 자료를 온톨로지 입력에 복사합니다. 코드의 `promote`나 승격은 이 복사를 뜻하며, 원본을 변경하거나 삭제하는 작업과 구분합니다.
두 경로는 서로 다른 트리이며 `doc_type` 값도 다릅니다(`corpus`는 `change-requests`,
`ontology_input`은 `CR`). 경로는 `axis.tree_path()`로 확인하세요:

```bash
python3 -c "
import sys; sys.path.insert(0, 'scripts/common/common'); import axis
wg = 'RAN1'   # ← 대상 WG
R = axis.PROJECT_ROOT
for dt in axis.DOC_TYPES_BY_TREE['corpus']:
    print('corpus  ', dt, axis.tree_path('corpus', wg=wg, doc_type=dt, slot='source').relative_to(R))
for dt in axis.DOC_TYPES_BY_TREE['ontology_input']:
    print('onto-in ', dt, axis.tree_path('ontology_input', wg=wg, doc_type=dt).relative_to(R))
for dt in axis.DOC_TYPES_BY_TREE['vectordb_parsed']:
    print('vdb     ', dt, axis.tree_path('vectordb_parsed', wg=wg, doc_type=dt).relative_to(R))
"
```

경로 구성 요소의 순서는 `axis.TREE_LAYOUT`에서 정의합니다. `ontology_instances`는
**phase가 wg 앞**에 오며, `vectordb_parsed`는 **doc_type과 wg로 구성**합니다.
레지스트리 수정 권한과 검증 의무는 [공통 실행 지침](../../../../AGENTS.md)의 §3.1을 따릅니다. Claude Code는 `CLAUDE.md`의 import를 통해 같은 지침을 읽습니다.

## 4. 새 WG 추가 작업 순서

### Step 1: 코퍼스 슬롯에 데이터 수집

내려받은 원본은 **코퍼스의 `source` 슬롯**에 저장합니다.
`ontology/input`에는 Step 5의 **승격 결과**가 저장됩니다.

- **FTP 기준 URL**: `axis.ftp_url(wg)`로 확인합니다. 스킴은 `https://`이며
  WG 디렉터리 이름은 `RAN1` → `.../ftp/tsg_ran/WG1_RL1/`,
  `RAN5` → `.../ftp/tsg_ran/WG5_Test_ex-T1/`입니다. 회의 폴더까지 붙이려면
  `axis.ftp_url(wg, folder, "Docs", trailing_slash=True)`처럼 경로 요소를 넘기세요.
- **배치 자리**: `axis.tree_path("corpus", wg=wg, doc_type=…, slot="source")`.
  `doc_type` 값은 §3 예제 코드로 확인하세요(`meetings` · `change-requests` · `TS` · `TR`).
  회의 원본은 그 아래 **FTP 폴더 이름 그대로** 하위 폴더에 저장합니다(`…/source/{FTP 폴더}/`).
- 제공된 RAN 수집 범위와 다운로드 대조·임시 파일 규칙은
  `scripts/common/corpus-collection/`을 따릅니다. 새 TSG/WG에는 먼저 대상 규격·회의·자료 유형을 정하고 수집 매핑과 검증 조건을 맞추세요.

### Step 2: 온톨로지 Spec 작성

**기준 WG**(구축을 마친 WG)의 Spec을 읽고 대상 WG의 Spec을 독립적으로 작성하세요.
아래 표의 항목은 WG별로 달라질 수 있으므로 실제 자료와 대조하세요.

| Phase | 기준 WG Spec 참조 | 새 WG 에서 달라지는 것 |
|-------|------------------|---------------------|
| Phase-1 | 회의/TDoc 구조 | TDoc 접두 · 회의 번호 체계 · **회의 폴더 접두가 WG 당 여러 벌일 수 있음** |
| Phase-2 | Resolution 파싱 | 리포트 형식이 다를 수 있음. **`Report/` 자체가 없는 회의 폴더도 실재** |
| Phase-3 | TS 구조 파싱 | 대상 TS 목록과 시리즈 범위를 WG별로 확인 |
| Phase-4 | CR 파싱 | CR Form 구조는 3GPP 공통이나 **CR 슬롯의 성격은 TSG 마다 다름** |
| Phase-5 | TR 파싱 | **대상 TR 목록이 다름** |
| Phase-6~9 | VectorDB | 자료별 청킹·메타데이터 계약을 확인하고 공통 필드와 WG 고유 필드를 구분 |

### Step 3: 코드 구현

- 기준 WG 코드를 읽고 대상 WG 특성에 맞게 작성하세요. 경로만 바꾼 사본은 자료 구조 차이를 반영하지 못하므로 사용하지 않습니다.
- Phase 1~9: WG-first — 스크립트 트리는 `axis.tree_path("scripts", wg=wg, phase="phase-N")`
  로 확인합니다(`scripts/tsg/{TSG}/{track}/{WG}/phase-N/기능/`).
- Phase 10~11: 해당 WG의 `pipelines/` 진입점을 사용하고 `--config`로 설정을 지정하세요. 설정은 해당 WG 트리 안에 있습니다:
  `{스크립트 트리}/phase-10/{config/pipeline_config.json, core/config_loader.py}` ·
  `phase-11/core/config_ext.py`
- `data/inventory/{TSG}/wg_spec_mapping.json` 에 해당 WG 의 TS/TR 목록 추가

### Step 4: CQ 설계 + 검증

- 해당 WG 용 CQ 설계 (기준 WG 의 CQ 패턴 참고)
- Cypher/Qdrant 검증을 실행하고 해당 Phase의 완료 게이트와 [공통 실행 지침](../../../../AGENTS.md) §3.1의 CQ 완료 기준을 충족하세요. PASS·FAIL·WARN·SKIP과 적용 대상 자료를 함께 기록해 필요한 검증이 실제로 수행됐는지 확인하세요.
- Phase-3 의 entity 적재(Step 8)와 Phase-3 CQ 는 Phase-7 이 만드는 TS 절 컬렉션(`{wg}_ts_sections`)과
  ASN.1 컬렉션을 읽습니다. 따라서 이 둘은 Phase-7 적재 뒤에 실행하고 검증하세요(bootstrap `stages.yaml`의
  `p3.entities` · `p3.cq`와 같은 순서입니다). TS 구조 파싱·적재(`p3.load`까지)는 bootstrap에서 Phase-4 앞에 실행합니다.

### Step 5: 파이프라인 연동과 입력 승격

- Phase-10: 대상 WG의 `pipeline_config.json`에서 WG, 입력 경로, 연결 환경을 확인하세요.
- Phase-11: 대상 WG 설정으로 실행하면 상태 관리자가 WG별 실행 이력을 생성·갱신합니다.
  기본 저장 디렉터리는 `axis.tree_path("logs", wg=wg, phase=11)`이 반환합니다.
  상태 파일이 없으면 조회는 빈 초기 상태를 반환하고, 첫 실제 저장에서 파일을 만듭니다.
- 제공 WG의 최초 구축 입력은 `scripts/common/bootstrap/prepare_inputs.py --kind meetings --wg {WG}`로 준비하세요.
  이 도구는 현재 RAN 계열을 대상으로 하므로, 새 TSG/WG를 추가할 때 지원 범위·수집 매핑·입력 경로도 함께 확장하세요.
  회의별 입력 승격은 해당 WG의 `{스크립트 트리}/phase-10/pipelines/meeting_pipeline.py` 구현을 사용합니다:
  `{코퍼스 source|derived}/{FTP 폴더}/`에서 골라
  `axis.tree_path("ontology_input", wg=wg, doc_type="meetings")` 아래의 `TDoc_List/`와
  `Final_Report/`로 복사합니다. 새 WG를 추가할 때도 이 입력을 준비하세요.
  Phase-1 jsonld 01·02·03은 `.xlsx`·`.xlsm`이 0개이면 빈 결과를 저장하지 않고
  SystemExit로 멈춥니다.

## 5. 참고: 설정 인프라

| 파일 | 용도 |
|------|------|
| `scripts/common/common/axis.py` | TSG/WG 선언과 경로 생성 함수입니다. 새 WG의 TDoc·회의 폴더 접두사, FTP 디렉토리, Neo4j 인스턴스를 이 파일에 선언합니다. 경로 구성은 `TREE_LAYOUT`, 트리별 `doc_type`은 `DOC_TYPES_BY_TREE`, track별 차이는 `DOC_TYPES_BY_TRACK`에서 확인합니다. |
| `data/inventory/{TSG}/wg_spec_mapping.json` | WG별 대상 TS/TR 목록. `scripts/tsg/RAN/formal/common/phase-0/` 의 수집·갱신 스크립트가 이 목록을 사용 |
| `{스크립트 트리}/phase-10/config/pipeline_config.json` | 그 WG 의 Phase-10 파이프라인 설정 (`axis.tree_path("scripts", wg=wg)` 아래) |

## 6. 주의사항

- 대상 TS/TR 목록은 WG별 매핑으로 관리합니다. 일부 규격을 여러 WG가 함께 다루는 경우에도 각 WG의 수집·처리 범위를 따로 확인하세요.
- 리포트 형식·파싱 패턴이 WG 마다 다를 수 있으므로 샘플 데이터로 시험한 뒤 본 실행을 진행하세요.
- Phase-1(TDoc 메타)과 Phase-4(CR)는 WG 간 구조가 유사해 코드 재사용 범위를 검토할 수 있습니다.
- Phase-3(TS 파싱)은 WG 별 대상 Spec 목록이 다르므로 `data/inventory/{TSG}/wg_spec_mapping.json` 갱신이 필요합니다.
- 새 경로 예시를 추가할 때는 `axis.py`의 반환값과 대조하세요. 새 TSG/WG나 트리 문법이 필요하면 레지스트리를 먼저 확장하고 해당 경로를 사용하는 코드·가이드·경로 검증을 함께 갱신하세요.
