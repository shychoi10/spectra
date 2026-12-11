# 3GPP NR 데이터 수집 프로젝트 — 문서 목록

3GPP 의 NR(5G) Rel-15 이후 표준화 활동 데이터를 WG 별로 수집하고 관리하는 프로젝트의 문서들이다.

## 문서 목록

| 항목 | 문서 |
|---|---|
| **프로젝트 구조와 관리 원칙** | [directory-structure.md](directory-structure.md) |
| **운영 가이드 (규칙 · 검증 도구 · cron 자동 실행 §9 · 압축 해제 §10)** | [cleanup-guide.md](cleanup-guide.md) |
| **Specs 수집 가이드 (release 별 최종본)** | [specs/release-aware-collection.md](specs/release-aware-collection.md) |
| 이메일 수집 가이드 (모든 WG 공통) | [emails.md](emails.md) |

## TSG 별 가이드

| TSG | 폴더 | 소속 WG |
|---|---|---|
| **RAN** (Radio Access Network) | [tsg_ran/](tsg_ran/) | RAN1, RAN2, RAN3, RAN4, RAN5 |
| **Plenary** (TSG 본회의) | [plenary/](plenary/) | TSG_RAN |

**문서 배치 원칙**: 모든 WG 에 공통인 가이드(이메일 · Specs · 운영)는 docs 바로 아래와 [specs/](specs/) 에
한 벌만 두고, TSG 폴더에는 그 TSG 에만 해당하는 내용(README · meetings.md · 포털별 CR 상세)만 둔다. CR 수집
상세는 [tsg_ran/change-requests.md](tsg_ran/change-requests.md) 에 있다.

## Specs 수집 가이드

[specs/](specs/) 에 TSG · WG 구조 개요([README.md](specs/README.md))와 수집 · 검증 가이드
([release-aware-collection.md](specs/release-aware-collection.md))가 있다. WG 별로 보유한 spec 과 release
수치는 선택한 WG·자료 범위·실행 시점별로 각 PC의 로컬 검증 기록에 남깁니다.

## 수집 현황 기록

현황과 조사 문서는 각 기록 시점의 수집 범위·용량·검증 결과를 담고 있습니다. 현재 환경의 수집 현황은 검증 도구로 확인합니다.

**수치는 선택한 WG·자료 범위·실행 시점별로 각 PC의 로컬 검증 기록에 남깁니다.** 데이터 종류는 이메일(메시지 ·
첨부) · 회의 ZIP · Specs release 별 최종본 · CR ZIP 이고, RAN WG 와 본회의가 대상이다.

검증 도구는 [cleanup-guide.md](cleanup-guide.md) §7 에 있다.

## 핵심 원칙 (절대 규칙)

1. **NR Rel-15 이후만**: NR 이전 데이터는 수집하거나 보관하지 않는다
2. **수집 완료 판정**: 선택한 범위를 완료했다고 기록할 때는 그 범위의 크롤링·인덱스 목록을 FTP·포털 원문과 전수 비교한다. 설치·기능 검증은 별도로 정한 작은 입력으로 수행하고, 검증한 범위와 결과를 기록한다.
3. **Specs 는 release 별 최종본**: 각 spec 의 Rel-15 이후 release 마다 최종 버전을 하나씩 보관한다 —
   [specs/release-aware-collection.md](specs/release-aware-collection.md)
4. **Meetings 는 Docs/ + Report/ 최종본만**: 회의마다 TDoc 과 최종 회의록 1개만 보관한다

규칙 전문은 프로젝트 루트의 [COLLECTION_RULES.md](../COLLECTION_RULES.md) 에 있다.

## 폴더 구조 (최상위)

```
workspace/
├── data/
│   ├── data_raw/{emails,meetings,change-requests,specs}/{tsg_ran,plenary}/{WG}/
│   └── data_processed/...   # 파이프라인 산출물 (절대 삭제 금지)
├── logs/{같은 구조}/
├── src/scripts/{emails,meetings,change-requests,specs,audit,survey,extract,cron}/...
└── docs/  (이 폴더)
```

압축 해제는 `src/scripts/extract/`로 실행한다 — [cleanup-guide.md](cleanup-guide.md) §10.

자세한 구조와 관리 원칙은 [directory-structure.md](directory-structure.md) 에 있다.
