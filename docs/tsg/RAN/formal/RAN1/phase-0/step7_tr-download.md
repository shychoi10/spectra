# Phase-0, Step-7: TR (Technical Report) Download (RAN1)

## Objective

3GPP FTP 에서 RAN1 소속 TR 의 최신판을 하나씩 내려받는다. Release 별 판이 필요한 TR 은 `download_ts_releases.py --doc-type TR` 가 같은 폴더 아래 `Rel-N/` 에 따로 받는다(Step-3 과 같은 다운로더).

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**귀속 기준**: 3GPP `List_of_Specifications`의 `Responsible Primary` 필드.
TR 번호와 WG 사이에는 규칙성이 없으므로 공식 DB 매핑이 유일한 기준.

## 수집 결과 기록

문서 갱신 당시 매핑의 TR 26개를 모두 받았다. 아래 판은 당시 `data/corpus/tsg/RAN/formal/TR/RAN1/source/{TR}/` 의 ZIP 기준이다. 비고의 「FTP 에 … 있음」은 당시 `update_tr.py --wg RAN1 --dry-run` 이 보고한 FTP 최신판이다. 이후 확보판과 FTP 후보는 해당 실행의 다운로드 검증 기록으로 확인한다.

| TR | 받은 판 | 비고 |
|----|--------|------|
| 38.742 | 100 | FTP 에 k00 있음 |
| 38.760-1 | 010 | FTP 에 060 있음 |
| 38.765 | 100 | FTP 에 k00 있음 |
| 38.769 | k00 | 본문 zip 안에 절별 첨부 zip 6개가 있다 |
| 38.802 | e20 | |
| 38.808 | h00 | |
| 38.812 | g00 | |
| 38.824 | g00 | |
| 38.830 | h00 | |
| 38.838 | h00 | |
| 38.840 | g00 | |
| 38.843 | j00 | |
| 38.855 | g00 | |
| 38.857 | h00 | |
| 38.858 | i20 | |
| 38.859 | i10 | |
| 38.864 | i10 | |
| 38.865 | i00 | |
| 38.866 | g10 | |
| 38.867 | i00 | |
| 38.869 | i00 | |
| 38.875 | h00 | |
| 38.885 | g00 | |
| 38.889 | g00 | |
| 38.900 | f00 | |
| 38.901 | j30 | FTP 에 j50 있음 |

`source/` 에는 매핑 밖의 폴더(36.763 · 36.776 · 36.783 · 36.912 · 36.976 · 37.885 · 37.985)도 있다. 이 폴더들에는 `Rel-N/` 하위 폴더만 있다.

## 실행 방법

```bash
# 전체 갱신
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN1

# FTP 최신판과 가진 판만 비교하고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN1 --dry-run
```

최신판 선정·원문 검증·교체와 이전 판 보존·부재 판정·`--dry-run`의 조회·선정 결과 기록은
[TR 최신판 수집 공통 동작](../../../../build/phase-0/README.md#tr-download)을 따른다.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN1/source/
├── 38.742/
├── ...
└── 38.901/
```

각 폴더에 확보한 판의 ZIP을 둔다. 위 측정 당시 푼 파일까지 함께 있던 폴더는 38.742 · 38.765 · 38.769 · 38.901 넷이었다. 새 판을 받을 때는 다운로더가 압축을 푼다.

뒤 단계 파서(Phase-5, Phase-9 `01_parse_tr_chunks.py`, Phase-11)는 이 폴더가 아니라 `ontology/input/tsg/RAN/formal/TR/RAN1/` 의 사본을 읽는다. 최초 구축의 `p0.prepare.tr` 단계는 `prepare_inputs.py --kind tr --wg RAN1`로 공식 다운로드 기록과 최신 flat 원문을 검증하고, 필요한 DOC 변환 후 이 입력을 준비한다.
입력·출력 SHA와 누락·부재 상태는 `logs/common/bootstrap/inputs/tr-RAN1.json`에서 확인한다([입력 준비 안내](../../../../../../ontology/input/README.md)). Phase-9 의 `02_parse_release_chunks.py` 는 이 폴더의 `Rel-N/` 하위 폴더를 읽는다.

## Troubleshooting

### Issue: TR ZIP 에 본문 말고 TDoc 기고문이 함께 들어 있음
- **증상**: 38.769 의 입력 디렉토리에 TDoc 기고문 `R1-2601731.docx` 가 본문 대신 놓여, VDB 에 1 point 만 적재됐다
- **원인**: `sorted(glob("*.docx"))[-1]` 로 알파벳 순 마지막 파일을 골랐다. TDoc 이름이 본문 이름보다 뒤에 온다
- **해결**: spec 번호 패턴(`38769-*.docx`)으로 본문을 고른다
- **교훈**: TR ZIP 에는 본문 외 TDoc 기고문이 들어 있을 수 있다. 본문은 spec 번호로 식별한다. 38.760-1 의 입력 디렉토리에도 `R1-2601174_TR update.docx` 가 본문(`_cl` · `_rm`) 옆에 있다

### Issue: TR 번호로 WG를 판별할 수 없음
- **배경**: TR은 번호 범위 규칙으로 WG를 추정할 수 없음
- **해결**: 3GPP 공식 DB `Responsible Primary` 필드 기반 매핑 JSON 사용
- **교훈**: TR의 WG 귀속은 반드시 공식 DB 참조. 번호 기반 추정 금지
