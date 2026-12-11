# TSG RAN (Radio Access Network)

3GPP TSG RAN 은 무선 접속망 표준을 다루며 RAN1~5 의 5개 WG 로 이루어진다.

## 데이터 위치

```
data/data_raw/{emails,meetings,change-requests,specs}/tsg_ran/{RAN1..5}/
logs/{...}/tsg_ran/{WG}/
```

## WG 별 역할과 NR 수집 시작 시점

| WG | 역할 | FTP 경로 | 이메일 NR 시작 | 주요 스펙 |
|----|-----|---------|--------------|---------|
| RAN1 | 물리 계층 | `tsg_ran/WG1_RL1/` | 1604A (2016-04) | 38.211, 38.212 등 |
| RAN2 | L2/L3 (MAC, RLC, PDCP, RRC) | `tsg_ran/WG2_RL2/` | 1605A (2016-05) | 38.300, 38.321 등 |
| RAN3 | 네트워크 아키텍처 | `tsg_ran/WG3_Iu/` | 1606A (2016-06) | 38.401, 38.413 등 |
| RAN4 | RF/성능 요구사항 | `tsg_ran/WG4_Radio/` | 1612A (2016-12) | 38.101-1, 38.104 등 |
| RAN5 | 적합성 테스트 | `tsg_ran/WG5_Test_ex-T1/` | 1709A (2017-09) | 38.508, 38.521 등 |

## 보유 데이터

수치는 [data-status-report.md — 현재 수집 범위 검증](../cleanup-guide.md) 에만 적는다(WG 별 표가 있다).

## 가이드
- [meetings.md](meetings.md) — 회의 문서 수집
- [change-requests.md](change-requests.md) — CR 수집 절차 상세
- Specs: [docs/specs/release-aware-collection.md](../specs/release-aware-collection.md) (현재 기준 문서)
- 이메일: [docs/emails.md](../emails.md) (WG 공통 가이드)
