# Feature 기획 운영 도구

입력 feature에서 실제 KG·VDB 근거를 모으고 구현 기획 자료를 만듭니다. 설치와 첫 입력 파일 작성은 [사용자 매뉴얼](../../../docs/common/process/internal_user_manual.md), Step별 계약은 [처리 절차](../../../docs/capability/feature-planning/steps/process.md)를 따릅니다.

`run_case.py`는 Step 0 해석, 1 레이어 조사, 2 교차 연결, 3 WI 활동, 4 study·웹 보강, 5a 제약 재검토, 5b 정의 위치, 6 합성을 실행합니다. 도구가 표시한 판단 필요 항목과 웹 근거 부족 항목은 승인 에이전트가 실제 근거로 해결하고 `synthesis.json` 입력으로 재생성합니다. 5a·5b는 재개 번호 5에 해당합니다.

유지보수 후보는 `synthesis.json`에 반영해 필요한 근거 조회와 Step 6 재렌더링을 수행합니다. `--close --evidence-workflow`는 최종 렌더 본문과 검토한 실행 기록을 해시로 연결합니다. [사용자 매뉴얼](../../../docs/common/process/internal_user_manual.md#evidence-workflows)의 입력·검토 절차를 따릅니다.

설치 안내와 사용자 매뉴얼의 데이터를 구축한 실행용 코드 폴더에서 절대 경로 `$PY`를 그대로 사용합니다. 첫 예제는 소량 검증으로 구축한 TS 38.211의 PUSCH를 사용합니다. LTM 등 다른 feature는 필요한 규격·회의를 구축한 업무 범위에서 선택합니다.

```bash
"$PY" -B scripts/capability/feature-planning/run_case.py --feature "PUSCH physical resource mapping" --case-id first_pusch --case-dir docs/capability/feature-planning/cases/first_pusch
```

합성·실제 근거 대조·필요 검사·독립 검토를 마친 뒤 본문 해시 기록 → UI 생성 → 최종 감사를 순서대로 실행합니다.

```bash
"$PY" -B scripts/capability/feature-planning/run_case.py --case-id first_pusch --case-dir docs/capability/feature-planning/cases/first_pusch --close
"$PY" -B scripts/capability/feature-planning/build_feature_ui.py --case-dir docs/capability/feature-planning/cases/first_pusch
"$PY" -B scripts/capability/feature-planning/audit_feature_plan.py --case-dir docs/capability/feature-planning/cases/first_pusch
```

기존 전체 색인을 보존할 때만 UI 명령에 `--no-index`를 붙입니다. `--close`는 본문 해시를 기록하며 품질 감사를 대신하지 않습니다. UI는 이 해시와 본문 일치를 요구합니다. 본문 해시 기록 전 감사는 해시 기록 누락·UI 실패가 나올 수 있는 진단이며 최종 인수는 위 순서의 마지막 감사로 확인합니다. 본문을 바꾸면 필요한 검토 후 본문 해시 기록·UI 생성·최종 감사를 다시 실행합니다. 새 판본은 `promote_case.py`, 실제 이전/현재 판본 비교는 `evaluate_evolution.py`의 현재 `--help`와 flywheel 스킬 절차를 사용합니다. 도구 종료·작업팩 준비와 본문 품질 인수는 각각 기록합니다.

`check_feature_*`와 `audit_feature_plan.py`가 원래 의미·인용·독자·레이어·판단·UI 계약을 평가합니다. 전체 검사 집합의 정본은 `scripts/common/data-integrity/run_all_integrity_checks.py`이며 `--strict`로 실패 종료코드를 받습니다. `test_*` 합성·변이 시험은 해당 경계 변경 때 실행하고 실제 검색·기획 검토 결과와 구분합니다.

## 배포용 flywheel 저장소

배포 준비기는 `prepare_flywheel_distribution.py`로 원래 교훈의 ID·참조·enforced·역사 상태·수치를 보존합니다. 제외한 개인 사례는 분류·해시·개수와 최소 이력 메타데이터로 표시합니다. 이 메타데이터는 새 PC의 실행·완료 근거와 구분합니다. 새 PC의 로컬 사이클은 빈 상태에서 시작합니다. Git clone 뒤 운영 디렉터리는 첫 feature 실행에서 생성되며 독립 저장소 검사는 아래 준비 명령을 사용할 수 있습니다.

```bash
"$PY" -B scripts/capability/feature-planning/prepare_flywheel_distribution.py --prepare-runtime .
"$PY" -B scripts/capability/feature-planning/check_feature_flywheel_store.py
```

실제 피드백은 `--target-root . --append-cycle <새_fp-cycle_ID> --feedback <저장소_내_UTF8파일> --name <검토명>`으로 append-only 기록합니다. 새 기록은 열린 사이클이며 품질 승인·개선 완료를 뜻하지 않습니다. 사이클 기록 변조·중단된 불완전 기록·기존 ID 덮어쓰기는 거절합니다. `test_flywheel_distribution.py`와 `test_flywheel_store_gate.py`는 생성·변조 거절 경계를 확인합니다. 논문·사내 비공개 사례 본문과 개발용 역사 replay는 이 전달본의 실행 입력에 포함하지 않습니다.
