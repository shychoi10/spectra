# docs/tsg/build/ — 데이터 구축 문서: 온톨로지 · KG · VDB

3GPP 원문(TS/TR/CR/TDoc)을 Neo4j 지식그래프와 Qdrant 벡터DB 에 **적재**하는 작업의 표준 · 계획 · 검수 가이드를
둡니다.

**이 폴더를 `docs/tsg/` 아래, `RAN/` 옆에 두는 이유**(`axis.TSG_HEADS` 에 정의): 적재 규칙은 TSG 마다 달라지지
않습니다. 예를 들어 청킹 표준은 TSG 마다 따로 만들지 않습니다. 이 폴더는 TSG 별 문서들에 공통으로 걸리는 상위
문서이므로, TSG 폴더 `RAN/` 과 **나란히** 둡니다. 위치가 이 관계를 보여 주므로 이름은 `build` 하나로 충분합니다.

**`build` 는 TSG 가 아닙니다.** `axis.VALID_TSGS` 에 넣지 않고, 경로를 만들 때는 `tree_path(..., head="build")`
를 쓰며, `tree_parse` 는 이 폴더를 `tsg` 키가 아니라 `head` 키로 돌려줍니다. 한 단계를 두 가지 뜻으로 읽으면 TSG
목록을 차례로 도는 코드가 존재하지 않는 TSG 하나를 더 세게 됩니다.

**이 폴더에 둘 문서인지 판단하는 기준**: 그 문서의 규칙이 **적재 작업에만** 적용되는가. 적재 작업에만 적용되면
여기, 질의응답 작업이면 `docs/capability/answer/`, 기능 기획 작업이면 `docs/capability/feature-planning/`, 독자가
저장소 밖에 있으면 `docs/publication/`, 두 가지 이상의 작업에서 쓰이면 `docs/common/` 에 둡니다.

여기에는 **적재 작업을 어떻게 하는가**(표준 · 절차 · 계획)를 둡니다. 적재의 *결과*는
`docs/tsg/{TSG}/formal/{WG}/phase-{N}/` 에 둡니다.

**하위 폴더는 서로 다른 기준으로 문서를 구분합니다.** 분류 기준이 중복되면 문서의 위치를 결정하기 어렵기
때문입니다.

| 하위 폴더 | 답하는 질문 |
|---|---|
| `phase-0/` | 원문 수집이 **어느 단계**인가 (Phase → Step 순서) |
| `standards/` | 결과물이 **어떤 형태**여야 하는가 |
| `process/` | 작업을 **어떤 순서와 방법**으로 하는가 |
| `improvement-plans/` | 앞으로 **무엇을 바꿀** 것인가 |
| `known-limitations/` | 조사한 원본 제약·평가 조건과 채택한 운영 방침 |

전체 파일 수는 저장소 루트에서 다음 명령으로 확인합니다.

```bash
find docs/tsg/build -type f | wc -l
```

## standards/ — 구축 표준

| 파일 | 내용 |
|---|---|
| `chunking_standards.md` | VDB 청킹 정책 (HARD_MAX 6,500 토큰, 아주 긴 문단 나누기) |
| `extraction_policy.md` | 문서 추출 정책 (zip/docx 추출 검사, P7-V13/V14/V15) |
| [`decision_disposition_contract.md`](standards/decision_disposition_contract.md) | 회의 결정의 대상별 처분·원문 근거·생성 및 적재 규약 |
| [`tr_source_evidence_contract.md`](standards/tr_source_evidence_contract.md) | TR 주장·검증 범위·원문 파일·해시 검증 기록과 생성·적재 계약 |
| `reembedding_policy.md` | 재임베딩 판단 기준 (필요한 부분만 다시 임베딩하는 것이 먼저, 전체는 마지막 수단) |
| `meeting_id_normalization.md` | Meeting ID 정규화 (_e/-e/_Electronic 표기가 섞인 경우 처리) |
| `data_collection_scope.md` | 데이터 수집 범위 (TSG_RAN Plenary 미수집 결정 §2.1 포함) |
| `cq_validation_workflow.md` | CQ 검증 4단계 절차 (설계 → 사전 점검 → 수정 → 재검증) |
| `spec_chapter_map.yaml` | 규격 목록의 기준 파일 (규격 → `wg` / `role` / chapters). 질의응답에서 검색을 시작할 때도 쓰지만, **만드는 쪽이 데이터 구축**이므로 여기에 둡니다 |

## improvement-plans/ — 앞으로 바꿀 것 (적재 작업에 한정)

위의 판단 기준이 이 폴더에도 그대로 적용됩니다. **규칙이 적재 작업에만 적용되는** 계획만 여기에 둡니다. 저장소
전체 폴더 구조나 공용 코드를 바꾸는 계획은 두 가지 이상의 작업에 걸치므로
`../../common/improvement-plans/` (개발 원본의 역사·참고 자료, 배포 제외: `docs/common/improvement-plans`) 에 둡니다.

| 파일 | 상태 (각 문서 첫머리 기준) |
|---|---|
| [release-aware-redesign-plan.md](improvement-plans/release-aware-redesign-plan.md) | TS release-aware 전환의 설계·기존 실행 근거. 수집·파싱·가산 적재 스크립트가 `Spec:`으로 참조합니다 |
| `tr-release-aware-plan.md` | TR의 release별 확장 — 기존 실행·검증 결과 보존. 다시 실행할 수 있는 스크립트들이 docstring 의 `Spec:` 항목에 이 문서를 적고 있어 계속 남겨 둡니다 |

TS의 Release별 코퍼스를 구축하거나 갱신할 때는 [갱신 안내](../../common/process/internal_update_guide.md)를 따릅니다.

`tr-release-aware-plan.md` 를 `Spec:` 으로 적은 스크립트는 다음 명령으로 확인합니다.

```bash
rg -l 'Spec:.*tr-release-aware-plan' scripts
```

## phase-0/ — 원문 수집 단계의 공통 가이드 (WG 와 관계없음)

`Phase-0` 는 원문을 **모으는** 단계이고 절차가 WG 마다 같으므로 한 곳에 둡니다. WG 별 실행 기록은
`docs/tsg/{TSG}/formal/{WG}/phase-0/` 에 있고, 그 문서들이 **상위 문서**로 이 폴더를 가리킵니다
(`meeting_id_normalization.md` 첫머리, RAN1~5 의 phase-0 문서들).

| 파일 | 내용 |
|---|---|
| `README.md` | 수집 작업 전체 개요 (step 1~4 순서) |
| `step_1_meetings.md` | 회의 목록 · 회의 리포트 수집 |
| `step_2_change_requests.md` | CR 수집 |
| `step_3_specs_download.md` | TS/TR 내려받기 |
| `step_4_extraction.md` | 압축 풀기 · 본문 추출 (알려진 문제 포함) |
| `wg_report_naming_patterns.md` | WG 별 리포트 파일 이름 패턴 (FTP 구조 · TDoc 번호 체계) |
| `zero_byte_archive_losses.md` | 3GPP 아카이브에서 크기가 0 인 TDoc ZIP 을 조사하고 다시 받을 수 없다고 확인한 기록 |

## process/ — 작업 순서와 방법

전체 파일 목록은 [`process/README.md`](process/README.md) 에 있습니다. 큰 순서만 적으면 다음과 같습니다.
새 WG 추가(`new_wg_onboarding_guide.md`) → 여러 WG 비교 검증(`multi_wg_verification_guide.md`) → 작업을 마치기 전
꼼꼼한 검수(`rigorous_review_guide.md`) → [사후 품질 감사와 릴리스 판정](process/post_audit_process.md). 그 밖에 Spec 수치 관리(`spec_improve_guide.md`), orphan 찾기와 복구
(`orphan_detection_guide.md`)가 있습니다.

## known-limitations/ — 원본 제약과 평가·운영 방침

원본 자료에서 확인한 제약, 과거 평가의 적용 범위와 채택한 운영 방침을 적습니다. 파일 목록과 항목별
처리 방법은 [`known-limitations/README.md`](known-limitations/README.md)에 있습니다.

## 관련 문서

- `docs/common/standards/` — 이름 붙이기 · 버전 · 기록물에 관한 저장소 전체 표준
- `docs/common/baselines/` — 회귀 비교에 쓰는 기준 스냅샷
- `scripts/common/` — 실행 스크립트 (폴더 구조는 `docs/common/standards/directory_structure_guide.md` §2)
