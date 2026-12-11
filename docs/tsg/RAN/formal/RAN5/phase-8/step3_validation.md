# RAN5 Phase-8 Step-3: 파싱·검색·KG 검증

`validation/01_validate_search.py`는 파싱 산출을 검사하고 CQ 검색과 KG 연결을 대조합니다. CQ 입력과 결과는 `logs/tsg/RAN/formal/RAN5/phase-8/`에서 관리합니다. 자신의 입력 범위에 맞는 CQ를 준비하고 기존 결과를 보존한 뒤 실행합니다.

## CQ와 파싱

`criteria_gold`에 원문 기준의 기대 범위와 라벨 검토 상태를 기록합니다. `strict`·`lenient` 판정, 기대 집합의 크기와 표본 기준을 구분하며, 라벨 미검토·기대 집합 누락·사후에 만든 기준은 정식 PASS로 세지 않습니다. 검색된 결과에 맞춰 기대 절이나 통과 조건을 바꾸지 않습니다.

RAN5의 `contains_any`와 기본 기대 집합 비교는 적중 비율 0.5 이상이면 PASS, 일부만 찾으면 PARTIAL, 찾지 못하면 FAIL입니다. 기대 집합이 비면 `UNVERIFIED_LABELS`, 지원하지 않는 모드는 `UNKNOWN`입니다. 파싱 검사는 필수 `tdocNumber`·`specNumber`·본문과 본문 청크의 토큰 조건을 확인하며, `body_section`의 토큰 분포는 일반 `body` 집계와 구분합니다.

## KG와 완료 조건

KG 검사는 K1에서 최대 100개 TDoc 표본의 존재 비율을 대조하고 90% 이상을 PASS로 봅니다. K2는 38.5·38.9 계열 규격의 존재를 규격별로 확인합니다. 다른 WG의 K1~K5 전체 검사와 구분해 결과를 해석합니다.

완료에는 파싱 상태 OK, 실제 평가 대상 CQ 한 건 이상과 전부 PASS, 실행한 KG 검사 한 건 이상과 전부 PASS가 필요합니다. `SKIP`·`PARTIAL`·라벨 보류는 PASS가 아닙니다. `--skip-kg`는 KG 검사를 생략한 실행임을 결과와 함께 기록합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/validation/01_validate_search.py
```

실패한 경우 원문·식별자·본문·필터·기대 집합을 대조해 원인을 해결한 뒤 같은 범위를 재검사합니다. 다음 검토에는 생성 답변의 인용과 판본 확인도 포함합니다. 설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28CR%29.md)에 있습니다.
