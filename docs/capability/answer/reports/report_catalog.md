# SPECTRA 보고서 카탈로그

SPECTRA의 Knowledge Graph와 Vector DB를 활용하여 생성할 수 있는 보고서 유형을 정리합니다.

7개 생성 스크립트는 9가지 보고서 유형을 지원합니다. 기본 실행에서는 현재 대화 에이전트가 원래 프롬프트의 근거를 읽고 서술과 BW/SCS·변조 포지션 JSON을 작성하며, 생성기가 기존 근거 검증·계산·렌더링으로 연결합니다. 별도 CLI는 자동 위임을 선택할 때 사용합니다. `--no-llm`은 미완료 데이터 초안을 준비합니다. 대표 측정 대상은 회의 기술 분석 보고서입니다. 각 유형의 완료 여부는 사용한 데이터 범위, 완성 보고서의 실제 검사 결과와 독립 검토 결과로 확인합니다. 실행 점검과 완료 조건은 [배포 점검 안내](../../../common/process/internal_deployment_readiness.md)에서 확인합니다. 새 설치의 결과는 해당 환경에서 직접 확인합니다.

## 회의 보고서의 선행 조건

보고서에서 다룰 회의 KG와 유형별 VDB가 준비된 업무 소스를 사용합니다. `--smoke`는 TS·회의·TDoc·CR·TR·메일의 작은 대표 입력으로 구축·검색·갱신 연결을 확인합니다. 이 입력으로 질문·PUSCH 기능을 연습한 뒤, 회의 보고서에는 분석할 회의의 자료 범위를 별도로 준비합니다. 회의 자료를 준비할 때는 [설치 안내의 업무 범위·계획·실행·인수 절차](../../../common/process/internal_install_guide.md#52-실제-업무용-구축-범위를-선택한다)를 확인합니다.

<a id="승인-cli-설정과-실행-모드"></a>

## 현재 대화의 작업팩 작성과 재개

먼저 [설치 안내](../../../common/process/internal_install_guide.md#51-공식-ts-한-개로-처음-검증한다)에서 배포본 venv의 절대 경로 `PY`를 한 번 설정합니다. 아래 가이드에서도 이 변수를 유지합니다. 현재 폴더는 필요한 회의 자료와 DB에 맞는 `.env`가 있는 실행용 코드 폴더입니다. 소량 검증에서 유지한 `source_only_work_root`는 대표 자료를 사용한 질문·PUSCH 기능 연습에 사용하며, 회의 보고서는 해당 유형의 회의 KG·VDB 요건을 갖춘 업무용 코드 폴더에서 실행합니다.

기본 `session` 모드에서는 현재 VS Code 대화의 에이전트가 판단을 수행합니다. 이전에 자동 위임 모드를 설정했다면 다음과 같이 기본값으로 돌아옵니다.

```bash
: "${PY:?설치 안내에서 설정한 절대 경로 PY를 유지하세요}"
unset SPECTRA_REPORT_AGENT_MODE
```

1. 각 가이드의 생성 명령을 `--no-llm` 없이 실행합니다. 작성할 판단이 있으면 생성기는 종료 코드 **4**와 작업팩 경로를 표시하고 대기합니다.
2. 현재 대화 에이전트가 그 폴더의 `prompt.txt`와 `request.json`을 읽고, 원문·작성 규칙·자료 범위를 확인합니다.
3. `request.json`의 `response_template` 객체를 복사하여 실제 작성 신원을 `agent`에, 원래 요청 형식의 응답을 `text`에 채우고 같은 폴더의 `response.json`으로 저장합니다. `schema`·`prompt_sha256`·`requested_max_tokens`는 그대로 유지합니다. 포지션 JSON 요청은 원래 JSON 객체·배열을 `text` 문자열에 넣습니다.
4. 작업 폴더·자료 범위·인자를 유지하여 같은 생성 명령을 다시 실행합니다. 수용한 응답은 재사용하고, 다음 작업팩이 나오면 같은 절차를 반복합니다. 생성기가 응답을 기존 검증·계산 경로로 이어받고, 필요한 판단을 모두 수용한 뒤 보고서를 렌더링합니다.

작업팩은 기본적으로 `logs/capability/answer/reports/agent-calls/session-{프롬프트 SHA256}-{요청 한도}`에 저장됩니다. 동일 프롬프트와 요청 한도는 같은 폴더를 사용합니다. `SPECTRA_REPORT_AGENT_LOG_DIR`로 위치를 바꿀 때도 현재 실행용 코드 폴더의 `logs` 아래 경로를 지정합니다.

수용 시 `response.txt`를 저장하고 `receipt.json`에 원 프롬프트·요청·응답 JSON·본문·수용 코드의 SHA256을 연결합니다. `returned`는 응답 수용 상태이며, session 기록의 `report_validation`은 `pending`으로 유지됩니다. 입력 검증 오류는 종료 코드 **2**로 중단됩니다. 이미 수용한 응답과 실행 기록은 보존합니다. 응답을 수정하거나 수용 코드가 바뀌면 새 `SPECTRA_REPORT_AGENT_LOG_DIR`를 지정하여 다시 검토합니다. `requested_max_tokens` 대조는 요청 신원 검사입니다.

### 선택: 승인 CLI로 자동 위임

자동 위임을 선택하면 **`SPECTRA_REPORT_AGENT_MODE=cli`를 명시한 경우에만** 기존 승인 JSON CLI를 호출합니다. 다음은 회사 인증을 준비한 Codex 설정 예입니다. Claude를 사용한다면 `approved_agent_claude_json.json`을 선택합니다.

```bash
export SPECTRA_REPORT_AGENT_MODE=cli
export SPECTRA_AGENT_RUNNER_CONFIG=scripts/common/bootstrap/config/approved_agent_codex_json.json
"$PY" -B scripts/common/bootstrap/doctor.py --agent-only --probe-agent
```

이후 같은 생성 명령을 실행합니다. CLI 호출별로 `prompt.txt`·`response.txt`·`receipt.json`을 남기며, 응답 수신 뒤 기존 검사와 렌더링을 진행합니다. 기본 현재 대화 모드로 돌아가려면 `unset SPECTRA_REPORT_AGENT_MODE`를 실행합니다.

### 검사와 완료 확인

실행 기록과 JSON 형식은 다음 기준을 따릅니다.

- 설정·응답 JSON의 키는 중복 없이 사용하고, 수치는 유한수여야 합니다.
- 원래 포지션 JSON의 필수값·스키마와 기존 근거·수치 검사를 유지합니다. 검사별 FAIL·WARN과 자동 수정 결과를 확인하고 원문·독립 검토로 완료를 판단합니다.
- 시간 초과, 깨진 JSON, claim 필수값 누락은 실패로 처리합니다. 원인을 해결한 뒤 다시 실행하며, 이미 수용한 응답을 바꿀 때는 위의 새 로그 경로를 사용합니다.

`--no-llm`은 에이전트 판단을 생략하는 미완료 데이터 초안 옵션입니다. 특히 BW/SCS·변조의 회사 포지션 추출과 그에 의존하는 판단은 미완료로 취급합니다. 초안의 빈 결과를 회사의 실제 포지션 부재로 해석하지 않습니다. 미팅 기술 분석의 `--analysis-json`은 저장 자료와 검토한 분석을 DB 재조회·신규 에이전트 호출 각 0회로 재렌더하며 원래 검사와 최종 검사를 적용합니다. 완료를 확인할 때는 해당 DB 범위·원문·근거 ID, 적용 가능한 기존 검증기의 결과, 독립 검토 결과와 최종 파일 SHA를 함께 기록합니다.

---

## 회의 보고서

### 미팅 기술 분석 보고서
> 단일 RAN1 미팅의 전체 활동을 종합 분석한다. TDoc 처리 현황, Resolution(Agreement/Conclusion/WA) 전수, 도메인별 기술 합성, 회사 기여도, 부록 원문 색인을 포함한다. 특정 미팅에서 **무슨 결정이 내려졌고 누가 기여했는지** 한눈에 보여주는 문서.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_meeting_report.py` |
| 가이드 | `docs/capability/answer/reports/meeting_report_guide.md` |
| 데이터 소스 | Neo4j KG |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

### 미팅 브리핑
> 복수 미팅에 걸친 핵심 결정사항과 FFS(Further Study) 수렴 상태를 도메인별로 요약한다. 표준화 관리자가 **최근 미팅들에서 무슨 일이 있었는지 빠르게 파악**하기 위한 문서.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_trend_report.py --persona manager` |
| 가이드 | `docs/capability/answer/reports/meeting_brief_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (`tdoc_chunks`, `cr_chunks`) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

### Pre-Meeting TDoc 사전 검토
> 다음 회의에 제출된 TDoc 전체를 리스크 스코어링하고, 충돌 가능성·Spec 영향·회사별 포지션을 사전 분석한다. 회의 대응 전략 수립용.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_premeeting_review.py` |
| 가이드 | `docs/capability/answer/reports/premeeting_review_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (`ts_sections`, `cr_chunks`, `tr_sections`) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

---

## 기술 분석 보고서

### 표준화 추이 분석
> 도메인별 기고 성장률, FFS 수렴도, 경쟁사 제출 100건당 Agreement 참조 Tdoc 수를 시계열로 분석한다. 페르소나 3종 (strategy/manager/engineer) 지원. 기술 트렌드의 방향성과 경쟁 구도를 조망하는 전략/기획 대상.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_trend_report.py` |
| 가이드 | `docs/capability/answer/reports/trend_report_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (`tdoc_chunks`, `ts_sections`, `tr_sections`; strategy 기준) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

### Spec 변경 영향 분석
> CR 기반으로 사양서별 변경 내용을 집계하고, 각 변경의 구현 영향도(높음/중간/낮음)를 평가한다. PHY 구현 담당자가 **Spec의 변경사항과 구현에 반영할 사항을** 파악하기 위한 문서.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_trend_report.py --persona engineer` |
| 가이드 | `docs/capability/answer/reports/spec_impact_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (`ts_sections`, `cr_chunks`, `tr_sections`) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

---

## 기술 의사결정 보고서

### 기술 구현 방향 분석
> 특정 기술(예: CSI Port)에 대한 합의 이력을 장기 추적하고, 이슈별 확정도(확정/부분확정/방향확정/미확정)를 매트릭스로 정리한다. 구현 착수 가능 여부와 파라미터 선정의 판단 근거를 제공.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_csi_port_report.py` |
| 가이드 | `docs/capability/answer/reports/csi_port_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (4개) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

### 기술 Lock-in 권고 — BW/SCS
> 아직 표준화가 진행 중인 6G Channel Bandwidth & Subcarrier Spacing에 대해, 회사별 포지션을 추출하고 수렴도를 평가하여 선행 설계 Lock-in 시점을 권고한다. 판단 근거와 원문 확인 상태를 함께 제시한다.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_feature_decision_report.py` |
| 가이드 | `docs/capability/answer/reports/feature_decision_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (`tdoc_chunks`, `ts_sections`, `cr_chunks`, `tr_sections`) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

### 기술 Lock-in 권고 — Modulation
> 6G 변조 방식(PS vs GS vs Hybrid vs NR-baseline)에 대해, 계열별 회사 포지션을 추출하고 수렴도 및 성능 주장을 분석하여 Lock-in 시점을 권고한다.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_modulation_decision_report.py` |
| 가이드 | `docs/capability/answer/reports/modulation_decision_guide.md` |
| 데이터 소스 | Neo4j KG + Qdrant VDB (4개) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |

---

## 모뎀 구현 분석 보고서

### 모뎀 블록 기술 분석
> 모뎀 칩의 기능 블록(RX-A\~F, TX-A\~C) 각각에 대해 특정 RAN1 회의에서 논의된 표준화 동향을 분석한다. KG와 VectorDB에서 블록별 키워드·시맨틱 매칭으로 관련 Agreement, CR, TR을 자동 수집하고, 승인 에이전트가 기술 상세, CR 변경 영향, TR 연구 시사점, 구현 권고를 근거와 대조해 작성한다. 모뎀 PHY 블록 설계자가 **담당 블록의 변경사항, 진행 중인 연구, 구현 시 대비할 사항을** 파악하기 위한 문서.

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_block_report.py` |
| 검증기 | `scripts/capability/answer/reports/validate_block_report.py` |
| 가이드 | `docs/capability/answer/reports/block_report_guide.md` |
| 설정 | `ontology/config/block_keyword_mapping.json` |
| 데이터 소스 | Neo4j KG (Phase 1-5) + Qdrant VDB 4개 (Phase 6-9) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 검증 | L1 데이터 정합·L2 교차 검증·L3 서술 품질·L4 VDB 태그 검사. 실행 결과로 항목수와 상태 확인 |

---

## 데이터 소스 매핑

| 보고서 | KG | VDB (tdoc) | VDB (ts) | VDB (cr) | VDB (tr) | 승인 에이전트 서술 |
|--------|:--:|:----------:|:--------:|:--------:|:--------:|:---:|
| 미팅 기술 분석 | ● | | | | | ● |
| 미팅 브리핑 | ● | ● | | ● | | ● |
| Pre-Meeting 사전 검토 | ● | | ● | ● | ● | ● |
| 표준화 추이 분석 (strategy) | ● | ● | ● | | ● | ● |
| Spec 변경 영향 분석 | ● | | ● | ● | ● | ● |
| 기술 구현 방향 (CSI Port) | ● | ● | ● | ● | ● | ● |
| 기술 Lock-in (BW/SCS) | ● | ● | ● | ● | ● | ● |
| 기술 Lock-in (Modulation) | ● | ● | ● | ● | ● | ● |
| 모뎀 블록 기술 분석 | ● | ● | ● | ● | ● | ● |

---

서술 열의 ●는 작성 대상을 표시합니다. 스크립트 실행만으로 서술 완료를 의미하지 않습니다.
