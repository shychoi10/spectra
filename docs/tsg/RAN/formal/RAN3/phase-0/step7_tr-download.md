# Phase-0, Step-7: TR (Technical Report) Download (RAN3)

## Objective

3GPP FTP 에서 RAN3 소속 TR 의 최신판을 하나씩 내려받는다. Release 별 판이 필요한 TR 은 `download_ts_releases.py --doc-type TR` 가 같은 폴더 아래 `Rel-N/` 에 따로 받는다(Step-3 과 같은 다운로더).

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**귀속 기준**: 3GPP `List_of_Specifications`의 `Responsible Primary` 필드.
TR 번호와 WG 사이에는 규칙성이 없으므로 공식 DB 매핑이 유일한 기준.

## 수집 당시 상태

당시 매핑의 TR 12개를 모두 받았다. 아래 판은 당시 `data/corpus/tsg/RAN/formal/TR/RAN3/source/{TR}/` 에 있는 zip 기준이다.

| TR | 받은 판 | 비고 |
|----|--------|------|
| 38.743 | j00 | |
| 38.745 | 200 | FTP 에 k00 있음 |
| 38.760-3 | 040 | FTP 에 070 있음. zip 에 본문과 표지 `.docx` 가 따로 들어 있음 |
| 38.799 | j00 | |
| 38.801 | e00 | `.doc` 로만 배포 |
| 38.806 | f00 | `.doc` 로만 배포 |
| 38.816 | f00 | `.doc` 로만 배포 |
| 38.821 | g20 | `.doc` 로만 배포 |
| 38.823 | g00 | |
| 38.856 | g00 | |
| 38.879 | i00 | |
| 38.890 | h00 | |

## 실행 방법

```bash
# 전체 갱신
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN3

# FTP 최신판과 가진 판만 비교하고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN3 --dry-run
```

최신판 선정·원문 검증·교체와 이전 판 보존·부재 판정·`--dry-run`의 조회·선정 결과 기록은
[TR 최신판 수집 공통 동작](../../../../build/phase-0/README.md#tr-download)을 따른다.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN3/source/
├── 38.743/
├── ...
└── 38.890/
```

각 폴더의 수집 ZIP과 해제된 `.docx`(또는 `.doc`)는 다운로드 검증 기록에서 확인한다.

뒤 단계 파서(Phase-5, Phase-9 `01_parse_tr_chunks.py`, Phase-11)는 이 폴더가 아니라 `ontology/input/tsg/RAN/formal/TR/RAN3/` 의 사본을 읽는다. 최초 구축의 `p0.prepare.tr` 단계는 `prepare_inputs.py --kind tr --wg RAN3`로 공식 다운로드 기록과 최신 flat 원문을 검증하고, 필요한 DOC 변환 후 이 입력을 준비한다.
입력·출력 SHA와 누락·부재 상태는 `logs/common/bootstrap/inputs/tr-RAN3.json`에서 확인한다([입력 준비 안내](../../../../../../ontology/input/README.md)). `.doc` 로만 배포된 TR 은 사본 쪽에 `.docx` 로 바꾼 파일이 있다.

## Troubleshooting

### Issue: TR 번호로 WG를 판별할 수 없음
- **배경**: TR은 번호 범위로 WG를 추정할 수 없음
- **예시**: 연번 TR이라도 WG 귀속이 서로 다를 수 있음 (공식 DB 확인 필수)
- **해결**: 3GPP 공식 DB `Responsible Primary` 필드 기반 매핑 JSON 사용
- **교훈**: TR의 WG 귀속은 반드시 공식 DB 참조. 번호 기반 추정 금지
