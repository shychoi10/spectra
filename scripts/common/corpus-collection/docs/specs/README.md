# 3GPP 표준 문서(TS/TR) 수집 개요

NR(Rel-15) 이후에도 활동 중인 TSG RAN 의 TS/TR 을 어떻게 수집하고 어디에 저장하는지 정리한다.

## 수집 원칙

- **각 spec 은 release 별 최종 버전** (`COLLECTION_RULES.md` 절대 규칙 3) — 가이드: [release-aware-collection.md](release-aware-collection.md)
- **NR(Rel-15) 이후에도 유지되는 spec 만** 대상
- 전체 spec 목록: `data/data_raw/specs/spec_master_list.csv` + release 색인 `data/data_raw/specs/spec_release_index.csv`

## TSG 구조

### TSG RAN (Radio Access Network)
- **RAN1**: 물리 계층 (PHY) — 38.21x 시리즈
- **RAN2**: 무선 프로토콜 (MAC/RLC/PDCP/RRC) — 38.30x, 38.32x, 38.33x
- **RAN3**: NG-RAN 아키텍처/인터페이스 — 38.4xx
- **RAN4**: RF/무선 성능 — 38.10x, 38.521 등
- **RAN5**: 적합성 테스트 — 38.5xx
- **RAN Plenary**: 21.xxx (Vocabulary), work plan

## 통계

WG 별 spec 수와 release 별 최종본 파일 수는 [data-status-report.md — 현재 수집 범위 검증](../cleanup-guide.md) 에만 적는다(여러 곳에 적으면 일부만 갱신돼 서로 어긋나므로 여기에는 적지 않는다).

## 저장 경로

경로는 모두 **수집 프로젝트 루트 기준 상대경로**이고, spec 아래에 release 폴더가 한 단계 더 있다(절대 규칙 3 — release 마다 최종본 1개).

| TSG | 경로 |
|-----|------|
| RAN1~5 | `data/data_raw/specs/tsg_ran/RAN{N}/{spec}/Rel-NN/{spec}-{version}.zip` |
| RAN Plenary | `data/data_raw/specs/plenary/TSG_RAN/{spec}/Rel-NN/{spec}-{version}.zip` |

## 데이터 소스

- **TS/TR 분류**: 3GPP status report (https://www.3gpp.org/dynareport?code=status-report.htm)
- **버전 정보**: FTP `https://www.3gpp.org/ftp/Specs/archive/{NN}_series/{spec}/`
- **WG 담당**: 3GPP work plan
