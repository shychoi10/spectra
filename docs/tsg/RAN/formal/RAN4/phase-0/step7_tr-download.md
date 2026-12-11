# Phase-0, Step-7: TR (Technical Report) Download (RAN4)

## Objective

3GPP FTP 에서 RAN4 소속 TR 의 최신판을 하나씩 내려받는다. Release 별 판이 필요한 TR 은 `download_ts_releases.py --doc-type TR` 가 같은 폴더 아래 `Rel-N/` 에 따로 받는다(Step-3 과 같은 다운로더).

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**귀속 기준**: 3GPP `List_of_Specifications`의 `Responsible Primary` 필드.
TR 번호와 WG 사이에는 규칙성이 없어 공식 DB 매핑이 유일한 기준이다.

## 수집 당시 상태

아래 수량은 당시 `data/corpus/tsg/RAN/formal/TR/RAN4/source/{TR}/`의 ZIP을 집계한 기록이다.

| 항목 | 값 |
|------|-----|
| 전체 TR | 101개 |
| 받은 TR | 100개 |
| 받지 않은 TR | 38.818 (당시 미발행으로 기록, 아래 Troubleshooting) |
| `.doc` 로만 배포된 TR | 38.819 · 38.826 · 38.873 |
| FTP 에 더 새 판이 있는 TR | 10개 — 38.719-03-01 · 38.741 · 38.761 · 38.763 · 38.768 · 38.774 · 38.803 · 38.863 · 38.870 · 38.908 |
| 밴드 조합 TR | 20개 (38.716~719 시리즈) |
| 일반 TR | 81개 |

## 구성

### 밴드 조합 TR (20개)
38.716~719 시리즈. RF 밴드 조합 관련 테이블/조합 Spec 위주.

### 일반 TR (81개)
RF performance, EMC, conformance 관련 study/test 보고서.

## 실행 방법

```bash
# 전체 갱신
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN4

# FTP 최신판과 가진 판만 비교하고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN4 --dry-run
```

최신판 선정·원문 검증·교체와 이전 판 보존·부재 판정·`--dry-run`의 조회·선정 결과 기록은
[TR 최신판 수집 공통 동작](../../../../build/phase-0/README.md#tr-download)을 따른다.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN4/source/
├── 38.716-xx/          # 밴드 조합 TRs
├── 38.717-xx/
├── 38.718-xx/
├── 38.719-xx/
├── 38.803/             # 일반 TRs
├── 38.810/
...
└── (총 100개 폴더)
```

각 폴더의 수집 ZIP과 해제된 `.docx`(또는 `.doc`)는 다운로드 검증 기록에서 확인한다.

뒤 단계 파서(Phase-5, Phase-9 `01_parse_tr_chunks.py`, Phase-11)는 이 폴더가 아니라 `ontology/input/tsg/RAN/formal/TR/RAN4/` 의 사본을 읽는다. 최초 구축의 `p0.prepare.tr` 단계는 `prepare_inputs.py --kind tr --wg RAN4`로 공식 다운로드 기록과 최신 flat 원문을 검증하고, 필요한 DOC 변환 후 이 입력을 준비한다.
입력·출력 SHA와 누락·부재 상태는 `logs/common/bootstrap/inputs/tr-RAN4.json`에서 확인한다([입력 준비 안내](../../../../../../ontology/input/README.md)). `.doc` 로만 배포된 TR 은 사본 쪽에 `.docx` 로 바꾼 파일이 있다. Phase-9 의 `02_parse_release_chunks.py` 는 이 폴더의 `Rel-N/` 하위 폴더를 읽는다.

## Troubleshooting

### Issue: TR 번호로 WG를 판별할 수 없음
- **배경**: TR 번호만으로는 귀속 WG를 판별할 수 없음 (연번이어도 WG가 달라지는 구조)
- **해결**: 3GPP 공식 DB `Responsible Primary` 필드 기반 매핑 JSON 사용
- **교훈**: TR의 WG 귀속은 반드시 공식 DB 참조. 번호 기반 추정 금지

### Issue: 밴드 조합 TR의 대량 존재 (20개)
- **배경**: 38.716~719 시리즈는 RAN4에서 관리하는 RF 밴드 조합 관련 TR
- **특성**: 대부분 테이블/조합 데이터. 일반 TR과 구조가 다름
- **현행**: Phase-5 파서(`phase-5/tr-parser/01_parse_tr_docs.py`)가 이 20개를 계속 갱신되는 Living TR 목록으로 따로 다룬다

### Issue: TR 38.818의 당시 미발행 기록
- **당시 관측**: `wg_spec_mapping.json`에 등록된 38.818의 FTP 접근에서 403을 보았고, Portal의 v4.0.0 등록과 함께 미발행으로 기록했다
- **당시 처리**: JSON에서 제외하지 않고 미발행 상태를 남기고, 발행 시 `update_tr.py`로 수집하기로 했다
- **현재 판정**: 403만으로 부재를 확정하지 않는다. `update_tr.py`는 성공한 공식 상위 archive 목록의 부재 근거를 요구하며, 접근·목록 확인 실패는 실패로 센다([공통 안내](../../../../build/phase-0/README.md#tr-download)). 당시 기록은 이번에 재측정한 발행 상태가 아니다
- **교훈**: spec 등록과 원문 존재는 별도로 확인하고, 실제 조회 근거와 판정 범위를 함께 남긴다
