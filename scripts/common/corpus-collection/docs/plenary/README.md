# TSG Plenary

3GPP 의 TSG(Technical Specification Group) 본회의 중 수집 대상은 다음이다.
- **TSG_RAN**: Radio Access Network 본회의

본회의는 소속 WG 가 만든 결과물을 최종 승인한다. CR 은 WG 가 작성하고 TSG 본회의에서 승인된다.

## 데이터 위치

```
data/data_raw/{emails,meetings,specs}/plenary/TSG_RAN/
```
CR 은 작성 WG별로 모은다. 현재 RAN CR 생성기(`03_generate_download_list_ran.py`, `03b_generate_missing_download_list.py`)는 본회의 승인 TDoc(RP-)도 `data/data_raw/change-requests/tsg_ran/{WG}/{Release}/TSG/`에 저장하도록 지정한다. WG TDoc은 같은 릴리스의 `wg_docs/`에 저장한다.

## 보유 데이터

수치는 [data-status-report.md — 현재 수집 범위 검증](../cleanup-guide.md) 에만 적는다(그룹별 표가 있다).

## FTP 경로

| Plenary | FTP 경로 |
|---|---|
| TSG_RAN | `tsg_ran/TSG_RAN/` |

본회의 TDoc 번호 앞부분: RP-(RAN).

## 가이드
- [meetings.md](meetings.md) — 본회의 문서 수집
- CR: RAN 포털 수집 절차는 [docs/tsg_ran/change-requests.md](../tsg_ran/change-requests.md)
- Specs: [docs/specs/release-aware-collection.md](../specs/release-aware-collection.md) (현재 기준 문서)
- 이메일: [docs/emails.md](../emails.md) (WG 공통 가이드)
