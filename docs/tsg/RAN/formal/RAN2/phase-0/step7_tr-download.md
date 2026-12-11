# Phase-0, Step-7: TR (Technical Report) Download (RAN2)

## Objective

3GPP FTP 에서 RAN2 소속 TR 의 최신판을 하나씩 내려받는다. Release 별 판이 필요한 TR 은 `download_ts_releases.py --doc-type TR` 가 같은 폴더 아래 `Rel-N/` 에 따로 받는다(Step-3 과 같은 다운로더).

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**귀속 기준**: 3GPP `List_of_Specifications`의 `Responsible Primary` 필드.
TR 번호와 WG 사이에는 규칙성이 없으므로 공식 DB 매핑이 유일한 기준.

## 수집 당시 상태

당시 매핑의 TR 8개를 모두 받았다. 아래 판은 당시 `data/corpus/tsg/RAN/formal/TR/RAN2/source/{TR}/` 에 있는 zip 기준이다.

| TR | 받은 판 | 비고 |
|----|--------|------|
| 38.744 | j01 | |
| 38.804 | e00 | `.doc` 로만 배포 |
| 38.822 | j00 | FTP 에 j10 있음 |
| 38.825 | g00 | |
| 38.832 | h00 | |
| 38.835 | i01 | |
| 38.836 | h00 | |
| 38.874 | g00 | `.doc` 로만 배포 |

## 실행 방법

```bash
# 전체 갱신
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN2

# FTP 최신판과 가진 판만 비교하고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN2 --dry-run
```

최신판 선정·원문 검증·교체와 이전 판 보존·부재 판정·`--dry-run`의 조회·선정 결과 기록은
[TR 최신판 수집 공통 동작](../../../../build/phase-0/README.md#tr-download)을 따른다.

## Output

```
data/corpus/tsg/RAN/formal/TR/RAN2/source/
├── 38.744/
├── ...
└── 38.874/
```

각 폴더의 수집 ZIP과 해제된 `.docx`(또는 `.doc`)는 다운로드 검증 기록에서 확인한다.

뒤 단계 파서(Phase-5, Phase-9 `01_parse_tr_chunks.py`, Phase-11)는 이 폴더가 아니라 `ontology/input/tsg/RAN/formal/TR/RAN2/` 의 사본을 읽는다. 최초 구축의 `p0.prepare.tr` 단계는 `prepare_inputs.py --kind tr --wg RAN2`로 공식 다운로드 기록과 최신 flat 원문을 검증하고, 필요한 DOC 변환 후 이 입력을 준비한다.
입력·출력 SHA와 누락·부재 상태는 `logs/common/bootstrap/inputs/tr-RAN2.json`에서 확인한다([입력 준비 안내](../../../../../../ontology/input/README.md)). `.doc` 로만 배포된 TR 은 사본 쪽에 `.docx` 로 바꾼 파일이 있다.

## Troubleshooting

### Issue: TR 번호로 WG를 판별할 수 없음
- **배경**: TR은 번호 범위 규칙으로 WG를 추정할 수 없음
- **해결**: 3GPP 공식 DB `Responsible Primary` 필드 기반 매핑 JSON 사용
- **교훈**: TR의 WG 귀속은 반드시 공식 DB 참조. 번호 기반 추정 금지
