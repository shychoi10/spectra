# Phase-0, Step-7: TR (Technical Report) Download (RAN5)

## Objective

3GPP FTP 에서 RAN5 소속 TR 의 최신판을 하나씩 내려받는다. Release 별 판이 필요한 TR 은 `download_ts_releases.py --doc-type TR` 가 같은 폴더 아래 `Rel-N/` 에 따로 받는다(Step-3 과 같은 다운로더).

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**귀속 기준**: 3GPP `List_of_Specifications`의 `Responsible Primary` 필드.
TR 번호 대역과 WG는 1:1 매핑되지 않으므로 (인접 TR 번호가 서로 다른 WG에 귀속되는 경우가 흔함),
공식 DB 매핑이 유일한 기준.

## 수집 당시 상태

당시 매핑의 TR 3개를 모두 받았다. 아래 판과 FTP 비고는 수집 당시 관측이며, 현행 최신판은 다운로드 검증 기록으로 확인한다. 아래 판은 `data/corpus/tsg/RAN/formal/TR/RAN5/source/{TR}/` 에 있는 zip 기준이고, 제목은 받은 문서의 표지·본문에서 옮겼다.

| TR | 받은 판 | 내용 | 비고 |
|----|--------|------|------|
| 38.903 | j20 | UE 적합성 시험의 시험 허용오차와 측정 불확도 도출 | FTP 에 j40 있음. `_attachments.zip` 도 함께 있음 |
| 38.905 | j30 | UE 송수신 적합성 시험의 시험점 도출 | FTP 에 k01 있음. `_attachments.zip` 도 함께 있음 |
| 38.918 | i40 | 네트워크 슬라이싱 UE full stack 시험 study | |

## 실행 방법

```bash
# 전체 갱신
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN5

# FTP 최신판과 가진 판만 비교하고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN5 --dry-run
```

최신판 선정·원문 검증·교체와 이전 판 보존·부재 판정·`--dry-run`의 조회·선정 결과 기록은
[TR 최신판 수집 공통 동작](../../../../build/phase-0/README.md#tr-download)을 따른다.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN5/source/
├── 38.903/
├── 38.905/
└── 38.918/
```

각 폴더의 수집 ZIP과 해제본은 다운로드 검증 기록으로 확인한다. 위 표의 판 번호는 당시 보유판 기록이다.

뒤 단계 파서(Phase-5, Phase-11)는 이 폴더가 아니라 `ontology/input/tsg/RAN/formal/TR/RAN5/` 의 사본을 읽는다. 최초 구축의 `p0.prepare.tr` 단계는 `prepare_inputs.py --kind tr --wg RAN5`로 공식 다운로드 기록과 최신 flat 원문을 검증하고, 필요한 DOC 변환 후 이 입력을 준비한다.
입력·출력 SHA와 누락·부재 상태는 `logs/common/bootstrap/inputs/tr-RAN5.json`에서 확인한다([입력 준비 안내](../../../../../../ontology/input/README.md)). Phase-9 의 `02_parse_release_chunks.py` 는 이 폴더의 `Rel-N/` 하위 폴더를 읽는다.

## Troubleshooting

### Issue: TR 번호로 WG를 판별할 수 없음
- **배경**: TS는 번호 범위로 WG를 대략 추정 가능 (38.5xx ≈ RAN5). TR은 불가능
- **원인**: 인접한 TR 번호도 서로 다른 WG에 귀속되는 경우가 흔함
- **해결**: 3GPP 공식 DB `Responsible Primary` 필드 기반 매핑 JSON 사용
- **교훈**: TR의 WG 귀속은 반드시 공식 DB 참조. 번호 기반 추정 금지

### TR 3개의 해석 범위
- **집계 기준**: 위 3개는 당시 공식 WG-Spec 매핑의 TR 수다.
- **확인 방법**: 수집 범위는 매핑 JSON과 다운로드 검증 기록을 대조한다. WG의 전체 작업 구성은 같은 기간 TS·CR 기록과 함께 해석한다.
