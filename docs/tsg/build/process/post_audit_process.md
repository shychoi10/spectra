# WG 사후 품질 감사와 릴리스 판정

> rigorous_review_guide.md 5영역 검수 통과 후, **Level A 품질 감사 + Release 판정** 가이드.
> rigorous review는 "Spec/구현/docs/인스턴스/CQ 정합성"을 보지만, 이 audit은 "숨은 품질 이슈, 교차검증 일관성, 설계 판단의 건전성"을 본다.

---

## 트리거

- rigorous_review_guide.md 5영역 × Phase 0~11 검수 완료 후
- Cross-WG snapshot 전
- Release readiness 판정 전

## Audit 항목 (Level A)

### A-1: Cross-Phase 일관성 검증

**목적**: Phase N output이 Phase M input과 일치하는지 **교차 검증**.

**체크리스트**:
- [ ] 같은 WG·입력 범위·판본에서 Phase-1 Tdoc의 파싱 대상 ID 집합과 Phase-6 VDB의 고유 tdocNumber 집합 대조
- [ ] Phase-3의 본문 청킹 대상 Section과 Phase-7의 spec·release·section 대응 대조(절 하나가 여러 청크로 나뉘는 경우 구분)
- [ ] Phase-4의 파싱 대상 CR ID 집합과 Phase-8의 고유 tdocNumber 집합 대조
- [ ] Phase-5의 파싱 대상 TR·판본 집합과 Phase-9의 trNumber·release 대응 대조
- [ ] Phase-2 결의는 MADE_AT, 표·그림은 CONTAINED_IN으로 해당 Phase-1 Meeting에 연결되는지 대조
- [ ] Phase-10 Task 3 output ⊆ Phase-2 JSON-LD (증분 안전성 — 교훈 33)
- [ ] Phase-11 TS-1 output ⊆ Phase-3 parsed_ts (동일 파서 결과)

**방법**: Neo4j Cypher와 Qdrant scroll로 ID 집합·판본·개수를 직접 비교한다. 각 Phase의 파서 입력과 제외 규칙을 먼저 고정하고, 본문 없는 절(void)·미지원 문서 형식·파싱 실패·컨테이너 절을 사유별로 기록한다. 같은 자료를 기준으로 한 예상 출력과 실제 출력의 설명되지 않은 차이는 후속 조사 대상으로 남긴다. 전체 KG 노드 수와 VDB 청크 수를 같은 단위로 간주하지 않는다.

### A-2: 데이터 품질 "의도 vs 버그" 판단

**목적**: rigorous review에서 발견된 이상값이 **설계상 의도**인지 **파서 버그**인지 판단.

**판단 기준**:
| 상황 | 판단 | 예시 |
|------|------|------|
| Spec에 명시적 제외 | 의도 | Phase-2 Summary 0건 (Moderator 없음) |
| Phase-4가 Phase-1 분류를 content 기반으로 보정 | 의도 | CR 474건 type='other' → :CR label |
| Neo4j 속성 null | 조사 필요 | Tdoc.status null 14건 |
| CQ expected_min_rows=0 | Spec 요구사항 확인 | Phase-5 CQ2-4 NewSection 0건 |
| VDB payload 빈값 | 파서 미주입 여부 확인 | Phase-9 release/status 빈값 |

**절차**: 각 이상값에 대해 (a) Spec 참조 → (b) 파서 코드 확인 → (c) "의도" / "버그 수정" / "known-limitation 등록" 결론.

### A-3: CQ 독립성 감사

**목적**: CQ expected_tdocs/expected_sections이 **순환검증** 아닌지 확인.

**순환검증 패턴** (교훈 29):
- expected를 검색 결과에서 복사 → 항상 PASS (무의미)
- expected를 top-K × KG title 교집합으로 선정 → 부분 순환

**독립 설계 기준**:
1. expected는 **Neo4j KG 쿼리** 또는 **수동 전문가 선정**으로 결정
2. 검색 결과와 독립적으로 선정 (top-K를 보기 전에 결정)
3. `selection_method` 필드에 KG 쿼리 또는 선정 근거 기록
4. recall threshold는 해당 Spec과 검증기의 평가 계약에 명시한다. 명칭·지표·기준값과 적용 대상을 함께 기록한다.

### A-4: Parser Coverage 최대치 탐색

**목적**: 파서가 추출 가능한 **최대 범위**까지 추출하고 있는지 확인.

**방법**: 특정 속성의 null/빈값 비율 → 해당 데이터가 원본에 정말 없는지 샘플 확인.

**예시**:
- Phase-5 studyItemRpNumber: 0/100 → 전 문서 스캔으로 53/100 달성
- Phase-9 release/status: 0% → Phase-5 메타데이터 연동으로 100%

### A-5: Phase-10/11 증분 안전성 검증

**목적**: 증분 파이프라인이 기존 데이터를 **파괴하지 않는지** end-to-end 검증.

**방법** (교훈 33 방어):
1. 대상 회의와 보존할 기존 회의를 구분하고, Phase-2 JSON-LD의 ID·속성·관계와 해당 파일 해시를 기록한다.
2. 해당 WG의 Phase-10 `pipelines/meeting_pipeline.py`에 `{existing_meeting}`을 위치 인자로 전달하고, `--config`로 개인 설정을 지정해 실행
3. 재실행 후 대상 회의의 예상 변경을 대조하고, 다른 회의의 JSON-LD 내용이 유지됐는지 확인한다.
4. Neo4j의 ID·속성·관계를 전후 대조한다. 승인된 정정·중복 제거는 별도 목록으로 확인하고, 보존 대상의 예상치 못한 삭제·덮어쓰기를 검사한다. 라벨별 건수는 보조 지표로 기록한다.

**Phase-6 VDB(Task 4)에도 같은 범위 대조를 수행한다.** 포인트 ID·payload·모델/판본 정보와 대상 밖 포인트의 보존을 확인한다.

---

## 산출물

```
logs/common/{WG}/verification/full-review/
├── level_a_audit.md          # A-1~A-5 결과
├── known_limitations.md      # "의도" + "수용한 제약" 등록
└── release_readiness.md      # 졸업 판정
```

## 릴리스 준비 판정

사후 감사 결과와 아래 체크리스트를 근거로 한 WG의 운영·기능 인수 준비를 판정한다. 필수 항목 R-1~R-9는 전부 PASS여야 하며, 권장·선택 항목은 아래 구분을 유지한다.

<a id="졸업-기준"></a>
## 릴리스 판정 기준

### 🔴 필수 (전부 PASS 필요)

| # | 항목 | 검증 방법 | 비고 |
|---|------|-----------|------|
| R-1 | Phase 0~9 CQ 100% PASS | CQ 전수 재실행 | 평가 지표·임계값은 해당 Spec과 검증기 계약을 함께 기록 |
| R-2 | Phase 0~9 docs ↔ Neo4j/Qdrant 수치 일치 | rigorous_review_guide 영역 3+4 | 불일치 0건 |
| R-3 | Spec Appendix A 실측치 갱신 완료 | 영역 1 검수 결과 | 구 수치 잔류 0건 |
| R-4 | 잘못 복사된 이전 WG 도메인 잔류 0건 | `rg`로 위치를 찾은 뒤 문맥 전수 확인 | scripts + docs + config의 실제 교차 WG 참조와 구분 |
| R-5 | Path 버그 0건 | PROJECT_ROOT 전수 검증 | parents[N] → resolve() = spectra |
| R-6 | Phase-10/11 dry-run 성공 | 파이프라인 구조 검증 | V-1~V-7 PASS |
| R-7 | 교훈 33 방어 검증 | 증분 모드 JSON-LD 보존 테스트 | generate_jsonld_incremental |
| R-8 | Summary.md 최종 작성 | `logs/common/{WG}/verification/full-review/summary.md` | |
| R-9 | Action items 미해결 Critical 0건 | action_items.md 확인 | 나머지는 영향·수용 근거·후속 조치를 개별 판정 |

### 🟡 권장 (최대한 PASS)

| # | 항목 | 검증 방법 | 비고 |
|---|------|-----------|------|
| O-1 | Phase-10/11 실제 실행 (1+ 미팅/TS/TR/CR) | end-to-end 실행 | dry-run과 다름 |
| O-2 | Level A Post-Audit 완료 | post_audit_process.md 5항목 | |
| O-3 | Cross-WG Snapshot 이상 0건 | multi_wg_verification_guide.md §B | 다른 WG와 구조 정합 |
| O-4 | Known-limitations 등록 | known_limitations.md | 수용한 제약 문서화 |
| O-5 | 사용하는 질의 인터페이스의 실제 동작 | 목표 질문의 입력·질의·근거·응답 대조 | 승인된 에이전트 연결은 AGENTS.md §1.2의 호출 정책에 따라 확인 |

### 🟢 선택 (업무별 추가 분석이 필요할 때)

| # | 항목 | 비고 |
|---|------|------|
| P-1 | 도메인 분석 리포트 | WG 특화 cross-phase 통계 |
| P-2 | 임베딩 캐시 구현 | 재파싱 시 비용 절감 |
| P-3 | 증분 로딩 (delta upsert) | Phase-6 --meetings 외 추가 |

---

<a id="졸업-선언-양식"></a>
## 릴리스 선언 양식

```markdown
# {WG} Release 선언

- **일시**: YYYY-MM-DD
- **검수자**: Claude / 사용자
- **검수 근거**: `logs/common/{WG}/verification/full-review/`

## 필수 (R-1 ~ R-9)
| # | 결과 | 비고 |
|---|------|------|
| R-1 | {실측 결과} | {실행 문항 수와 상태별 건수} |
| R-2 | {실측 결과} | {대조 범위와 불일치 건수} |
| ... | | |

## 권장 (O-1 ~ O-5)
| # | 결과 | 비고 |
|---|------|------|
| O-1 | {실측 결과} | {실행한 회의·TS·TR·CR 범위} |
| ... | | |

## Known Limitations
1. ...
2. ...

## 졸업 판정: ✅ RELEASE / ⚠️ CONDITIONAL / ❌ NOT READY
```


---

## 관련 문서

- `rigorous_review_guide.md` — 선행 5영역 검수
- [구현 과정과 교훈 — 배포 운영 규칙](../../../common/process/spectra_operations_rulebook.md) — 교훈 29(순환검증), 교훈 33(증분 덮어쓰기)
- `multi_wg_verification_guide.md` §B — 후행 Cross-WG 스냅샷
- [릴리스 판정 기준](#릴리스-판정-기준) — 필수·권장·선택 항목과 선언 양식
