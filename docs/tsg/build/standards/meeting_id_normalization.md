# 회의 식별자와 폴더 이름의 정규화 기준

**상위 문서**: `docs/tsg/build/phase-0/wg_report_naming_patterns.md` (부분 정리만 있어 본 문서로 보강)

---

## 1. 문제 의식

5개 WG는 전자회의와 개최지를 서로 다르게 표기한다. 회의 식별자에서 실제 폴더를 찾을 때는
단순한 `-e`와 `_e` 치환에 더해 각 WG의 표기를 처리해야 한다. 이 조회는 그림·수식 보강
단계에서 원본 DOCX를 찾는 데 사용된다.

**과거 단순 변환이 실패한 사례**:
- RAN1 `meeting_id_to_folder("RAN1#101-e")` → `TSGR1_101_e` (반환) vs **실제 `TSGR1_101-e`** (mismatch)
- RAN5 `meeting_id_to_folder("RAN5#80")` → `TSGR5_80` (반환) vs **실제 `TSGR5_80_Gothenburg`** (mismatch)
- RAN4 `meeting_id_to_folder("RAN4#100-e")` → `TSGR4_100_e` (반환) vs **실제 `TSGR4_100-e`** (mismatch)

**기존 측정 범위**: 아래 수량은 개발 환경에서 RAN1~5와 TSG_RAN의 회의 폴더 335개를
조사한 기록이다. 각 PC에서는 선택한 회의와 실제 폴더 목록을 기준으로 다시 확인한다.
§2.1~§2.5는 WG별 전자회의 표기이고, §2.6은 공통 정규식으로 집계할 때의 주의사항이다.

---

## 2. 폴더 명명 패턴 실측

### 2.1 RAN1 (e-meeting 16개 중)

| 패턴 | 사용 | 예시 |
|---|---|---|
| `_e` (legacy) | 2개 | `TSGR1_100_e`, `TSGR1_100b_e` |
| `-e` (이후) | 14개 | `TSGR1_101-e`, `TSGR1_104b-e`, `TSGR1_112b-e` |
| location suffix | 0개 | (없음) |

**전환점**: #101부터 `-e`로 전환. #100, #100b만 legacy.

### 2.2 RAN2 (e-meeting 16개)

| 패턴 | 사용 | 예시 |
|---|---|---|
| `_e` | 1개 | `TSGR2_109_e` |
| `-e` | 15개 | `TSGR2_110-e`, `TSGR2_109bis-e`, `TSGR2_121bis-e` |

**전환점**: #109bis부터 `-e`. bis는 항상 `-e`.

### 2.3 RAN3 (e-meeting 15개)

| 패턴 | 사용 | 예시 |
|---|---|---|
| `_e` | 2개 | `TSGR3_107_e`, `TSGR3_107bis_e` |
| `-e` | 13개 | `TSGR3_108-e`, `TSGR3_117bis-e`, `TSGR3_119bis-e` |

**전환점**: #108부터 `-e`.

### 2.4 RAN4 (e-meeting 15개)

| 패턴 | 사용 | 예시 |
|---|---|---|
| `_e` | 6개 | `TSGR4_94_e`, `TSGR4_98bis_e` |
| `-e` | 9개 | `TSGR4_99-e`, `TSGR4_104bis-e`, `TSGR4_101-bis-e` (특이) |

**특이**: `TSGR4_101-bis-e` (bis 양쪽에 하이픈), `TSGR4_92Bis` (대문자 B, 실제로는 e-meeting 아님)

### 2.5 RAN5 (e-meeting 11개 + 일반 hybrid)

RAN5는 회의 번호 뒤에 개최지 이름을 붙이며, 100번대부터는 접두사의 밑줄 수가 달라진다.

| 번호 | 패턴 | 예시 |
|---|---|---|
| 1~99 | `TSGR5_{N}_{Location}` (single `_`) | `TSGR5_80_Gothenburg`, `TSGR5_86_Electronic` |
| 100+ | `TSGR5__{N}_{Location}` (**double `__`**) | `TSGR5__100_Toulouse`, `TSGR5__108_Bangalore` |
| e-meeting | `_Electronic` suffix | `TSGR5_86_Electronic`, `TSGR5_96_Electronic` |

### 2.6 공통 정규식으로 집계할 때의 주의사항

다음 표는 WG별 표기를 모두 처리하지 않는 공통 정규식으로 집계한 과거 기록이다.
TSG_RAN의 상세 명명 규칙을 검증한 결과와 구분한다. 당시 집계는 WG 접두사를 제거한 뒤
숫자를 회의 번호, 뒤따르는 문자를 추가 표기, 밑줄 뒤 문자열을 개최지로 읽고,
전자회의 표시(`e`·`E`·`Electronic`)를 제거하는 방식이었다.

| 파티션 | 폴더 | 번호 추출 실패 | 정규화 후 중복 수 | 표기 보존 후 중복 수 | 정규화 결과가 같은 식별자 |
|---|---|---|---|---|---|
| RAN1 | 69 | 0 | 4 | 0 | `RAN1#100`, `RAN1#100b`, `RAN1#101`, `RAN1#102` |
| RAN2 | 63 | 0 | 2 | 0 | `RAN2#109`, `RAN2#111` |
| RAN3 | 64 | 0 | 3 | 0 | `RAN3#107bis`, `RAN3#108`, `RAN3#109` |
| RAN4 | 64 | 0 | 3 | 1 | `RAN4#94`, `RAN4#95` |
| RAN5 | 37 | 0 | 0 | 0 | — |
| TSG_RAN | 38 | 0 | 0 | 0 | — |
| **합** | **335** | **0** | **12** | **1** | |

- **정규화 후 중복 수**는 같은 식별자로 변환된 폴더마다 첫 폴더를 제외하고 센 수다.
- **표기 보존 후 중복 수**는 전자회의 표시를 유지해도 결과가 같은 경우다. 당시 공통
  정규식은 RAN4의 `TSGR4_94_eBis`를 처리하지 못해 `TSGR4_94`와 구분하지 못했다.
- **번호 추출 실패**가 0이라는 결과는 모든 폴더에서 번호를 읽었다는 뜻이다. 전체 이름을
  올바르게 해석했다는 뜻까지 포함하지는 않는다.

**이 표의 중복 수 12는 결함 수로 사용할 수 없다.** 공통 정규식이 서로 다른 폴더를
합치거나 같은 회의의 변형을 놓칠 수 있으므로, 해당 WG의 실제 변환 함수와 폴더를
대조해 확인할 대상을 찾는 용도로 사용한다.

> **집계 재현** — 위 세 가지 처리를 구현해 `data/corpus/tsg/RAN/formal/meetings/*/source`
> 의 디렉토리를 읽는다(접두는 `axis.strip_meeting_prefix()`). **당시 입력을 재현할 때**의 대조값은
> 폴더 합 335·보유형 충돌 1(`TSGR4_94_eBis`)이다. 각 PC에서는 선택한 회의 범위와 원본 폴더 목록을
> 먼저 기록하고 그 범위의 수량으로 대조한다. 집계 규칙을 수정한 결과와 입력이 달라진 결과를 구분한다.

---

## 3. 정규화 규칙

### 3.1 정방향: meeting_id → folder

**입력**: `RAN{1-5}#{회의번호와 추가 표기}[-e]`. 추가 표기의 예는 `b`와 `bis`다.
**출력**: 실제로 찾은 폴더명. 조회에 실패하면 계산한 후보 이름이므로 호출부에서 경로를 확인한다.

**알고리즘**:
1. 실제 폴더 조회에는 `base_dir`를 전달한다. 함수 자체는 이 인자를 생략하면 계산한 후보 이름을 반환한다.
2. `base_dir`의 실제 폴더에서 역변환 식별자 일치를 먼저 찾는다. 이어서 `{prefix}{number}{suffix}` 후보를 확인한다.
3. 후보 폴더의 실제 존재 여부를 확인한다
4. 실패 시 alt 패턴 시도:
   - `-e ↔ _e` 양쪽 변환
   - RAN5: `_*` glob (location suffix), `__{N}_*` (이중 언더스코어)
   - RAN4 bis 특이: `-bis-e`, `bis-e`, `bis_e` 모두 시도
5. 일치하는 폴더를 찾지 못하면 계산한 후보 이름을 반환한다. 호출부에서 해당 경로의 존재 여부를 확인한다.

### 3.2 역방향: folder → meeting_id

**입력**: `TSGR{N}_{...}` 폴더명
**출력**: 두 가지다 — 어느 쪽을 뜻하는지 부르는 쪽이 정해야 한다.

| 형태 | 모양 | 만드는 곳 | 저장 위치 |
|---|---|---|---|
| **보유형** | `RAN{N}#{NUM}[bis][-e]` — 폴더의 개최 형식 표시를 **남긴다** | phase-6 `parse_tdoc_lib.convert_meeting_id` | 파싱 트리 디렉토리명 · Qdrant `payload.meetingId` · KG `Meeting.meetingNumber` |
| **정본형** | `RAN{N}#{NUM}[bis]` — 그 표시를 **지운다** | phase-10 `config_loader.normalize_meeting_id` | KG `Meeting.canonicalMeetingNumber` |

보유형은 폴더의 개최 형식 표기를 유지하는 식별자이고, 정본형은 조회와 조인에 사용하는
정규화 식별자다. 같은 회의가 두 형태로 저장될 수 있으므로 비교 전에 정규화한다.
예를 들어 `RAN5#86`과 `RAN5#86-e`는 문자열이 다르지만 같은 회의를 가리킨다.

**규칙**:
1. WG_FOLDER_PREFIX 매칭 + suffix 추출
2. RAN5 개최지 접미사(`_Gothenburg` 등)를 지우고, 100번대 이중 언더스코어를 흡수한다
3. e-meeting 표시(`-e` · `_e` · `_Electronic`)는 — 보유형이면 꼬리의 `-e` 로 모으고,
   정본형이면 지운다. 표시가 꼬리가 아니라 bis 앞에 끼어드는 폴더가 있다(`94_eBis`).
4. 정본형에서는 bis 표시를 하이픈 없이 소문자로 붙인다. 보유형에는 `121-bis`처럼
   폴더의 구분자가 남을 수 있으며, `94_eBis`는 `94bis-e`로 변환한다.

```
폴더                 보유형            정본형
TSGR1_123        →   RAN1#123      →  RAN1#123
TSGR1_105-e      →   RAN1#105-e    →  RAN1#105
TSGR3_121-bis    →   RAN3#121-bis  →  RAN3#121bis
TSGR4_94_eBis    →   RAN4#94bis-e  →  RAN4#94bis
TSGR5__107_Malta →   RAN5#107      →  RAN5#107
```

**왜 정본형에서 개최 형식을 지우는가.** 같은 회의를 가리키는 이름이 폴더 쪽에서 여러
갈래(`_e`/`-e`/`_Electronic`)로 갈린다. 그 갈래를 정본 이름에 남기면 한 회의가 KG 에서
두 노드로 생성되고, `meetingId` 필터가 한쪽만 조회한다. 개최 형식은 회의의 **속성**이지
이름이 아니다.

**기존 측정 기록**: 5 WG Neo4j 의 `Meeting.canonicalMeetingNumber` 270건 중 `-e`/`_e` 를
남긴 것은 **0건**(RAN1 61 · RAN2 58 · RAN3 58 · RAN4 58 · RAN5 35). 같은 270건에
정본화 규칙을 `meetingNumber` 에 적용한 결과가 `canonicalMeetingNumber` 와 어긋나는
노드는 **1건**(`RAN3#127-bis`)이었다.
bis 54건 중 하이픈형은 그 `RAN3#127-bis` 하나이고, 이는 `RAN3#127bis` 와 같은 회의를
두 노드로 나누어 생성한 알려진 결함이지 표기 표준이 아니다.

기존 문서의 `_e`를 `-e`로 바꾸는 규칙은 보유형에 해당한다. 정본형에서는 전자회의
표시를 제거하며, 실제 저장 필드는 위 표를 기준으로 구분한다.

<a id="33-조인-규칙--견주기-전에-정본형으로-접는다"></a>
### 3.3 조인 규칙 — 비교하기 전에 정본형으로 정규화한다

KG와 VDB를 대조할 때는 양쪽 문자열을 **정본형으로 정규화한 뒤** 비교한다.

| WG | 현행 생성기가 VDB `payload.meetingId`에 쓰는 형태 |
|---|---|
| RAN1 · RAN2 · RAN3 · RAN4 | 보유형 (`RAN1#100-e`, `RAN3#121-bis`, `RAN4#78Bis`) |
| RAN5 | 보유형 (`RAN5#86-e`, `RAN5#107`) |

이전 구축본의 `RAN5#86` 같은 표기도 정본형으로 정규화해 비교한다.

`scripts/common/data-integrity/check_meeting_consistency.py`는 정규화 후에도
불일치하는 항목을 보고한다. 회의 노드의 개최 형식과 실제 폴더를 비교하는 검사도 포함한다.

---

## 4. 코드베이스 적용 현황

### 4.1 변환 함수와 호출 위치

| 위치 | 역할 |
|---|---|
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-6/tdoc-parser/parse_tdoc_lib.py` | `meeting_id_to_folder`는 실제 폴더를 찾고, `convert_meeting_id`는 폴더명에서 보유형을 만든다 |
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-10/core/config_loader.py` | `normalize_meeting_id`는 폴더명에서 정본형을 만들고, `meeting_id_to_ftp_folder`는 대응 폴더를 찾는다 |
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-1/jsonld/meeting_id.py` | `extract_meeting_from_filename`은 TDoc List 파일명에서 보유형을 읽고, `canonical_meeting_id`는 정본형을 만든다 |
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-1/jsonld/02_reference_classes.py` | 같은 WG의 `meeting_id.py`를 호출한다 |
| `scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py` | `_normalize_canonical_meeting`은 조회 키를 Phase-1의 정본형에 맞춘다 |
| `scripts/common/data-integrity/check_meeting_consistency.py` | 검사에 사용하는 식별자를 정규화한다 |

RAN1~4 phase-2 에는 헬퍼가 없다. 산출물의 `madeAt`(Phase-1 이 지은 `Meeting.id`)을 그대로 넘겨
`MATCH (m:Meeting {id: r.meetingId})` 로 붙이므로 변환할 것이 없다. 정본형 키(`canonicalMeetingNumber`)로 붙는 자리는 RAN5 뿐이다.

현재 WG별 구현은 `directory_structure_guide.md`의 독립 파이프라인 구조를 따른다. 공통화 여부는
각 WG의 폴더 문법·호출 계약·변경 범위를 대조해 판단한다. 구현을 유지하거나 통합할 때 모두
§4.3의 검사로 정규화 결과가 일치하는지 확인한다.

### 4.2 fs glob 기반 조회 (5 WG 적용 완료)

식별자에서 폴더 이름을 문자열로 **계산**하지 않고, 후보를 만들어 실제 파일시스템을 **조회한다**.
`-e`/`_e`, RAN5 개최지 접미사, RAN4 bis 변형이 폴더마다 갈리므로 계산으로는 맞출 수 없다.

- `scripts/tsg/RAN/formal/RAN{1-5}/phase-6/tdoc-parser/parse_tdoc_lib.py` — `base_dir` glob
  (RAN5 는 개최지 접미사, RAN4 는 `-e`/`_e` 양쪽 + bis 변형까지 시도)
- caller 10곳 — RAN1~5 의 `04_enhance_figures.py` · `05_enhance_equations.py` 가 `base_dir=data_base` 전달

### 4.3 정규화 결과 검사

WG별 구현이나 공통 모듈을 변경하면 실제 식별자와 저장 결과를 대조한다.

| 검사 | 무엇을 잡는가 | 상태 |
|---|---|---|
| `scripts/common/data-integrity/check_meeting_consistency.py` | KG 두 필드 상호 대조(A) · 회의 노드 중복(B) · KG에 없는 VDB 회의 이름(C) · 청크 0인 회의(D, `--strict`) · 개최 형식과 실제 폴더 대조(E) | 무결성 묶음 등록 · 차단 |
| `scripts/common/validation/check_meeting_folders.py` | 폴더 명명 · source↔derived 대응 · TDoc List 유무 · 중복 회의번호 (RAN2~5) | 자문 전용 · 항상 exit 0 · 어느 묶음에도 미등록 |

검사 A는 조회 범위의 각 Meeting에 대해 `canonical(meetingNumber)`와 `canonicalMeetingNumber`를
대조한다. 각 PC에서는 현재 조회 범위의 노드 수와 검사 결과를 기록한다. 검사 A는 두 필드가
서로 일치하는지 확인하며, 둘 다 잘못된 경우는 실제 폴더를 대조하는 검사 E로 확인한다.

`check_meeting_folders.py`의 기본 범위는 RAN2~5이며 정상 종료 시 issue 수와 관계없이 exit 0이다.
기존 실행에서 센 issue 64건에는 `TSGR5__107_Malta`의 이중 언더스코어 등 실제 FTP 표기도
포함되어 있었다. 차단 게이트로 바꾸려면 지원하는 정상 표기와 실제 오류를 먼저 구분한다.

### 4.4 과거 오류와 적용 원칙

- **Phase 간 조회 키 불일치**: Phase-2는 Phase-1에서 생성한 회의 식별자를 조회에 사용한다.
  RAN1~4의 `Meeting.id` 조회와 RAN5의 `canonicalMeetingNumber` 조회를 구분하고,
  정본형으로 조회하는 경로에서는 같은 정규화 함수를 적용한다. 기존 노드의 병합이 필요하면
  원래 회의와 연결된 TDoc을 확인하고 별도 검토 후 적용한다.
- **사용하지 않는 중복 구현**: 정규화 규칙을 추가할 때는 위 표의 구현을 먼저 확인한다.
  폴더 접두사·경로 등 WG 설정은 `scripts/common/common/axis.py`에서 조회한다.
- **bis 앞에 있는 전자회의 표시**: `TSGR4_94_eBis`도 처리하며 결과를 `RAN4#94bis-e`로 저장한다.
  생성 코드를 바꾼 뒤에는 기존 파싱 폴더와 Qdrant의 `meetingId`도 확인한다. 기존 산출물은
  코드를 고쳐도 자동으로 변경되지 않는다. 완료된 질의의 `retrieval_log.json`은 당시 실행
  기록으로 보존하고, 새 처리 결과와 구분한다.

---

## 5. 검증 도구

### 5.1 fs ↔ canonical 일관성 점검

```bash
python3 scripts/common/validation/check_meeting_folders.py            # 기본 범위
python3 scripts/common/validation/check_meeting_folders.py --wg RAN1  # 한 파티션
python3 scripts/common/validation/check_meeting_folders.py --tsg RAN  # 한 TSG
```

폴더를 정본형으로 정규화해 실제 폴더명과 맞춰 보고, 원본·파싱 폴더 대응·TDoc List 유무·중복 회의번호·
bis 표기를 같이 센다. **기본 범위는 `DEFAULT_SCOPE = ("RAN2","RAN3","RAN4","RAN5")` 네
파티션뿐**이다 — RAN1 과 TSG_RAN 은 `--wg`/`--tsg` 로 불러야 돈다. 접두는 코드가 계산하지
않고 축 레지스트리(`scripts/common/common/axis.py` 의 `meeting_folder_prefixes()`)에서 조회하기
때문에 6 파티션 어디서도 그대로 돈다. 자문 전용이라 **언제나 exit 0** 이고,
중복 회의번호는 세어 인쇄하되 `issue_count` 에는 더하지 않는다.

### 5.2 enhance 출력 검증

```bash
# RAN5 enhance 출력 샘플
.venv/bin/python -B - <<'PYTHON'
import json
from pathlib import Path

for path in sorted(Path("logs/tsg/RAN/formal/RAN5/phase-6").glob("enhance_figures_*.json")):
    report = json.loads(path.read_text())
    print(path.name, report["summary"], {"total_images": report["stats"]["total_images"]})
PYTHON
# 선택한 입력의 total·success·errors와 추출 이미지를 함께 확인한다.
# 그림이 있는 원문에서 total_images가 0이면 경로 조회와 추출 결과를 대조한다.
```

---

## 6. 향후 신규 데이터 추가 시

신규 전자회의 폴더를 추가할 때는 다음을 확인한다.

1. 해당 WG의 실제 폴더 이름과 원본 회의 자료를 대조한다. 새 패턴이 있으면 §2에 추가한다.
   공통 정규식의 집계만으로 WG별 명명 규칙을 확정하지 않는다.
2. `base_dir`를 전달해 식별자에서 실제 폴더를 찾는지 확인한다.
3. 새 변형을 처리하지 못하면 폴더 조회 후보와 역변환 규칙을 함께 보완한다. 기존의
   `-e`·`_e`·`_Electronic`, RAN5 개최지 접미사, RAN4 bis 표기도 회귀 검사한다.
4. 구축 후 `check_meeting_consistency.py`로 KG·VDB·폴더를 대조한다. 해당 PC에서 선택한
   회의 범위와 실제 검사 대상을 결과에 함께 기록한다.

신규 패턴 발견 시 본 문서 + 5 RAN parse_tdoc_lib.py 동기 갱신.

---

## 7. 관련 사고 이력

| 일자 | WG | 당시 영향 | 원인 |
|---|---|---|---|
| 2026-04-15 | RAN5 | TDoc의 그림·수식 추출 누락 | `meeting_id_to_folder`가 개최지 접미사 미처리 |
| 2026-04-28 | RAN1/2/3 | e-meeting #100+ 일부 enhance 미실행 (caption-only) | `-e/_e` 단순 replace, fs glob 미수행 |
| 2026-04-13 | RAN4 | 수식의 LaTeX 변환 누락 | RAN4 폴더 `-e/_e` 혼재 + `meeting_id_to_folder` 단순 변환 |

관련 처리 원칙은 `docs/common/process/lessons_learned.md`에서 확인한다.
