# Baselines — 기준값과 스냅샷

RAN1~5 의 Phase 별 KG · VDB 수치를 특정 시점에 기록해 둔 **기준 스냅샷**과, 데이터 무결성 검사 스크립트가 비교에
쓰는 **기준값 파일(JSON)**을 두는 폴더입니다. 회귀 검증을 하거나 CQ 기준값을 바꿀 때 참고합니다.

> **파일 목록** — 이 폴더의 **모든 파일**을 아래 두 표(스냅샷 · 검사 기준값) 중 하나에 적습니다.
> 파일을 추가·이동·삭제할 때 두 표를 함께 갱신합니다. (`README.md`는 이 안내 문서입니다.)

## 소스 배포본의 기준값

소스 배포본은 이 안내와 검사 코드를 제공합니다. 개발 PC에서 측정한 DB·파일 수치와 기준값 JSON은
각 PC의 데이터 범위에 맞춰 관리하며, 배포본에서는 제외합니다. 아래 표는 기준값의 용도와 과거 기록을
설명하는 목록입니다. 표에 이름이 있다는 이유만으로 해당 파일이 배포본에 포함되는 것은 아닙니다.

`check_dead_code.py --strict`는 `dead_code_baseline.json`이 없거나 읽을 수 없어도 실패합니다.
이는 유지보수 검사의 기준값을 준비해야 한다는 뜻이며, 설치 전에 `--freeze`를 실행하라는 지시는 아닙니다.
설치 안내의 소스 정적 검사 세 가지는 이 기준값을 사용하지 않습니다.

유지보수 담당자는 미사용 후보의 실제 호출 경로와 보존 사유를 먼저 검토하고, 결함을 고친 뒤 해당 소스
판본의 기준값을 명시적으로 확정합니다. `--freeze`는 현재 후보 전체를 기준값으로 저장하므로, 실패를
통과시키기 위한 자동 실행이나 설치 단계에 포함하지 않습니다.

## 스냅샷

| 파일 | 시점 | 내용 | 상태 |
|---|---|---|---|
| `baseline_snapshot_2026-09-15.md` | 2026-09-15 | phase-2 재파싱 · 재적재 당시의 기준값 변경과 후속 수리 이력. 문서 안의 시점별 측정과 판단을 보존하며, 현행 실행값은 후보 생성기와 후보 파일에서 확인함 | **기준값 변경 이력** |

<a id="cr-zip-recovery-measurement"></a>
## 과거 CR ZIP 복구의 측정 근거

2026-05-05 CR ZIP 본문 복구 당시 `ran4_cr_chunks`는 154,814 → 172,679(고아 포인트 33개 제거 후),
`ran5_cr_chunks`는 112,524 → 113,567(고아 포인트 3개 제거 후)이었다.
RAN4 Phase-8 Appendix의 P8-V10에 적힌 172,679는 이때의 측정값이며, 함께 적힌 청크 유형별 분포는
복구 후 다시 측정하지 않았다. 이 기록은 현재 데이터 수나 무결성 검사의 통과 여부를 뜻하지 않는다.
현재 구축의 Phase 완료 검증과 재임베딩 절차는
[운영 규칙서](../process/spectra_operations_rulebook.md)의 §3.5·§3.6을 따릅니다.

## 검사 기준값 (JSON)

위 스냅샷이 KG · VDB 수치를 기록해 둔 것이라면, 이 JSON 파일들은 **데이터 무결성 검사 스크립트가 지금 비교에 쓰는
기준값**입니다. 기준값과 다를 때의 처리는 스크립트마다 다릅니다. 예를 들어 `check_tdoc_input_coverage.py` 는 늘든
줄든 실패(exit 1)로 처리하고, `check_dead_code.py` 는 새로 생긴 것만 실패로 처리합니다. 기준값은 정해진 옵션으로만
다시 고정합니다. 대부분 `--freeze` 이고 `audit_doc_inline_dates.py` 만 `--write-baseline` 입니다. 줄었다고 해서
조용히 갱신하면 다음 회귀를 가리게 되기 때문입니다(AGENTS.md §5.2).

**이 표는 손으로 관리하는 목록이 아니라 코드에 적힌 파일 이름을 옮긴 것입니다.** 검사 스크립트마다 자기 기준값 파일
이름을 코드에 적어 두므로, 이 표가 맞는지는 표를 읽어서가 아니라 코드에서 다시 뽑아서 확인합니다.

```bash
/usr/bin/grep -oh '[a-z0-9][a-z0-9_]*_baseline\.json' \
  scripts/common/data-integrity/*.py | sort -u
```

아래 표의 행은 이 출력과 **같은 파일들이 같은 순서**로 있어야 합니다. 두 칸을 파일 이름만이 아니라 **저장소 경로**로
적는 것도 같은 이유입니다. 파일 이름만 적으면 `check_broken_refs.py` 가 경로로 알아보지 못해, 표가 없는 파일을
가리켜도 어떤 검사에도 걸리지 않습니다. 경로로 적으면 `check_broken_refs.py` 가 이 표의 경로를 검사합니다.

다만 `check_broken_refs.py` 는 "개명" · "미생성" · "옛 이름" 같은 단어가 들어 있는 줄을 "일부러 없는 경로를 적은
줄"로 보고 검사에서 뺍니다(단어 목록은 그 스크립트의 `ABSENT_KEYWORDS`). 표의 한 행에 이런 단어가 들어가면 그 행의
경로는 검사를 받지 않게 되므로, 아래 표의 **기록하는 것** 칸에는 이런 단어를 쓰지 않습니다.

| 파일 | 검사 스크립트 | 기록하는 것 |
|---|---|---|
| `docs/common/baselines/archive_format_mismatch_baseline.json` | `scripts/common/data-integrity/check_archive_format_mismatch.py` | 확장자와 실제 압축 형식이 다른 파일 목록 |
| `docs/common/baselines/axis_grammar_baseline.json` | `scripts/common/data-integrity/check_axis_grammar.py` | `data/` 경로 규칙에 맞지 않는 경로 |
| `docs/common/baselines/corpus_bundle_loss_baseline.json` | `scripts/common/data-integrity/check_corpus_bundle_loss.py` | 파서가 구조상 읽지 못하는 문서의 분기별 개수 + 손실 위치 목록의 지문(해시) |
| `docs/common/baselines/corpus_input_promotion_baseline.json` | `scripts/common/data-integrity/check_corpus_input_promotion.py` | 코퍼스에 TDoc 목록이 있는데도 phase-1 결과에 한 건도 들어가지 않은 회의 목록(회의마다 사유 포함) |
| `docs/common/baselines/dead_code_baseline.json` | `scripts/common/data-integrity/check_dead_code.py` | 정의만 되고 어디서도 이름이 나오지 않는 함수 목록(`경로::함수` 형식, 줄 번호는 기록하지 않음) |
| `docs/common/baselines/directory_naming_baseline.json` | `scripts/common/data-integrity/check_directory_policy.py` | `naming_conventions.md` §7.5 의 kebab-case 규칙에 맞지 않지만 이름을 그대로 두기로 한 디렉토리 목록 |
| `docs/common/baselines/doc_conversion_debt_baseline.json` | `scripts/common/data-integrity/check_doc_conversion_debt.py` | 변환하지 못한 문서와 그 사유 |
| `docs/common/baselines/doc_inline_dates_baseline.json` | `scripts/common/data-integrity/audit_doc_inline_dates.py` | 문서 본문에 남아 있는 날짜 · 버전 표기(AGENTS.md §0.7) |
| `docs/common/baselines/kg_output_parity_baseline.json` | `scripts/common/data-integrity/check_kg_output_parity.py` | phase-1 결과와 Neo4j 적재본이 다른 항목 목록(이미 알고 있는 차이. 적재 스크립트가 추가만 하므로 개수만으로는 보이지 않음) |
| `docs/common/baselines/kg_parsed_tdoc_parity_baseline.json` | `scripts/common/data-integrity/check_kg_parsed_tdoc_parity.py` | 파싱 결과에는 있는데 KG 가 같은 회의의 TDoc 으로 설명하지 못하는 TDoc 목록(KG 에 없음 · 다른 회의에 연결됨 · 모르는 회의) |
| `docs/common/baselines/meeting_regenerability_baseline.json` | `scripts/common/data-integrity/check_meeting_regenerability.py` | KG 에 있는 회의 중 지금의 입력으로 다시 만들 수 없는 회의 |
| `docs/common/baselines/producer_artifact_naming_baseline.json` | `scripts/common/data-integrity/check_producer_artifact_naming.py` | 지금의 생성 스크립트가 쓸 회의 이름과 결과 폴더의 디렉토리 이름이 같은 이름으로 맞춰지지 않는 경우(예전 표기가 남음 · 결과가 아직 나오지 않음) |
| `docs/common/baselines/tdoc_absence_accounting_baseline.json` | `scripts/common/data-integrity/check_tdoc_absence_accounting.py` | 알려진 어떤 사유로도 설명되지 않는 TDoc 과 그 사유(목록에 없는 실제 파일 · 적재본에만 있음) |
| `docs/common/baselines/tdoc_input_coverage_baseline.json` | `scripts/common/data-integrity/check_tdoc_input_coverage.py` | 입력 엑셀에는 있는데 phase-1 결과에 들어가지 않은 TDoc 목록 |
| `docs/common/baselines/unextracted_inputs_baseline.json` | `scripts/common/data-integrity/check_unextracted_inputs.py` | 결과 폴더로 풀리지 못하고 남은 입력 zip 목록(사유 포함) |

### 기준값 재고정 기록

`--freeze` 는 의도한 변화에만 쓰고, **무엇이 왜 바뀌었는지를 여기에 남깁니다**. 이 JSON 파일들은 대부분 git 으로
관리하지 않아 예전 값이 남지 않으므로, 이 표가 유일한 이력입니다. git 으로 관리하는 파일은
`git ls-files docs/common/baselines` 로 확인합니다.

| 일자 | 파일 | 사유 | 이전 → 이후 |
|---|---|---|---|
| 2026-09-03 | `corpus_bundle_loss_baseline.json` | Phase-10 시범 실행으로 `RAN1#124b` 를 실제로 수집해 `RAN/meetings/RAN1` 분기가 커졌습니다. 차이가 **새 회의 하나 때문인지**를 개수가 아니라 지문으로 확인했습니다. 현재 손실 위치에서 `TSGR1_124b` 만 뺀 지문이 예전 기준값의 지문 `1537ac6980394149` 와 정확히 같았으므로, 기존 손실 위치는 하나도 바뀌지 않았다는 것을 다시 확인할 수 있는 방법으로 확인했습니다. | 위치 116473→118166 · 문서 117696→119398 · 읽기 불가 1600→1639 · 손실 위치 1124→1160 · 전혀 보이지 않음 377→407 · 지문 `1537ac6980394149`→`614d93027d1b62d8` |
| 2026-10-12 | `corpus_bundle_loss_baseline.json` | 세 가지가 겹쳤습니다. ① **파서 규칙 변경**: phase-6 `find_docx_file` 이 직속에 문서가 없고 직속 파일이 zip 뿐이면 하위 폴더로 내려가 읽게 되었고, 검사기도 규칙을 흉내내지 않고 배포된 파서의 `find_docx_file` 을 그대로 불러 쓰게 바꿨습니다. 같은 코퍼스에서 옛 규칙과 새 규칙을 나란히 재어 보니 meetings 분기의 읽기 불가가 정확히 RAN1 473 · RAN2 112 · RAN3 65 · RAN4 517 · RAN5 119 만큼 줄었고, 그 수가 곧 전혀 보이지 않던 위치의 감소입니다. RAN5 의 남은 25곳은 직속에 pptx · xlsx 바탕 문서가 있어 내려가지 않는 자리입니다. ② **경로 재편**: 코퍼스가 `data/corpus/` 에서 `data/corpus/tsg/` 아래로 옮겨져 지문이 경로 문자열째 바뀌었습니다. change-requests 분기는 앞머리만 되돌리면 지문이 예전과 같았습니다. ③ **코퍼스 변화**: 기준값 이후 최신 회의 수집·재추출과 개별 폴더 회수가 있었습니다. 옛 규칙으로 잰 현재 손실 위치에서 기준일 뒤에 바뀐 폴더를 빼고 앞머리를 되돌리면 RAN1(그중 `TSGR1_124b` 36곳은 유지) · RAN2(`TSGR2_93` 유지) · RAN3 은 예전 지문과 정확히 같았습니다. RAN4 · RAN5 는 같은 방법으로 재구성되지 않았습니다(기준일 뒤 바뀐 옛 회의 폴더가 RAN4 6곳 · RAN5 48곳이라 어느 것이 예전에 손실이었는지 지문만으로는 가릴 수 없습니다). change-requests RAN4 의 문서 4건 감소는 `RP-252394`(Rel-18 · Rel-19) 묶음의 안쪽 zip 두 개가 묶음 직속에 풀린 결과입니다. | meetings 읽기 불가 RAN1 1639→1298 · RAN2 2173→2173 · RAN3 1923→1927 · RAN4 3176→2815 · RAN5 3720→3890 · 전혀 보이지 않음 407·99·65·440·124 → 0·0·0·0·25 · 위치 118166·116209·57014·144654·56944 → 121520·120273·59029·151293·61398 · change-requests RAN4 문서 29608→29604 |
| 2026-10-12 | `corpus_bundle_loss_baseline.json` | **안쪽 zip 해제 수리**: phase-0 · phase-10 회의 추출기가 이미 풀린 TDoc zip 을 건너뛸 때 그 안의 zip 까지 건너뛰어, TDoc 폴더 안 zip 이 풀리지 않은 채 남아 있었습니다. 추출기를 고친 뒤 남아 있던 안쪽 zip 을 같은 이름 폴더로 풀었습니다(TDoc 폴더 RAN1 508 · RAN2 1 · RAN3 3 · RAN5 103 곳, RAN4 는 남은 것 없음). 풀린 것은 대부분 다른 TDoc · 초안 CR 첨부라 파서가 고르지 않는 하위 문서로 세어져 읽기 불가가 늘었습니다. 수리 기록의 새 폴더 아래 파일을 빼고 수리 전 선택을 넣어 다시 재면 10개 분기 모두 예전 기준값(계수와 지문)과 정확히 같았으므로, 어긋남은 이 수리에서만 왔습니다. RAN5 의 완전 불가시 1곳 증가는 `R5-261116` 처럼 TDoc 본문이 pptx 이고 하위에 풀린 첨부만 docx 인 자리로, 직속에 다른 형식의 바탕 문서가 있으면 내려가지 않는 규칙대로입니다. | meetings 위치 RAN1 121520→121526 · RAN5 61398→61400 · 문서 RAN1 122818→123222 · RAN2 122446→122447 · RAN3 60956→60964 · RAN5 65263→65342 · 읽기 불가 RAN1 1298→1696 · RAN2 2173→2174 · RAN3 1927→1935 · RAN5 3890→3968 · 손실 위치 RAN1 853→1126 · RAN3 1160→1163 · RAN5 3112→3180 · 전혀 보이지 않음 RAN5 25→26 · 지문 RAN1 `8a35fea4cd295b52`→`a7f3b6026a20af91` · RAN3 `04885c20d7968eb3`→`6ec11aaa4c47cf0d` · RAN5 `1f3b584cd8436acd`→`4b36bd2f4b9e37dd` |
| 2026-10-13 | `unextracted_inputs_baseline.json` | **잘린 TDoc zip 의 부분 산출 제거**: 회의 TDoc zip 가운데 끝이 잘려 zipfile 도 7z 도 종료코드 0 으로 풀지 못하는 32개(RAN1 8 · RAN2 2 · RAN3 2 · RAN4 18 · RAN5 2)는 원격 판과 크기·끝 64바이트가 같아 다시 받아도 고쳐지지 않습니다. 그런데 `derived` 에는 예전 일회성 복구(7z 종료코드 2 허용)가 남긴 잘린 문서가 한 건씩 있었습니다. 지금 회의 추출기는 7z 가 0 으로 끝나지 않으면 부분 산출을 지우므로, 같은 입력에서 다시 만들 수 없는 산출이었습니다. 백업 뒤 지웠고 이 32개가 '깨짐' 으로 새로 잡혔습니다. 함께 검사기가 목록만 열리면 '미해제' 로 적던 것을, 항목을 끝까지 읽고(CRC) 안 되면 7z 로 한 번 더 시험해 둘 다 실패하면 '깨짐' 으로 적도록 고쳤습니다(잘린 zip 안에 같은 zip 의 앞부분이 한 벌 더 든 R1-2103795 가 '미해제' 로 읽혔습니다). 빠진 신원 · 사유가 바뀐 신원은 없습니다. | 74 → 106 |
| 2026-10-13 | `unextracted_inputs_baseline.json` | **RAR 기고 8개 해제**: RAN 회의 입력에 `.zip` 이름으로 올라온 RAR 기고 41개(RAN1 9 · RAN2 1 · RAN4 30 · RAN5 1) 가운데 8개(RAN1 7 · RAN4 1)는 산출이 없어 '열 수 없음 · RAR' 로 얼려 있었습니다. 이 저장소의 p7zip(16.02+dfsg)은 RAR 압축 해제 코덱이 빠진 배포판이라 41개 모두를 `Unsupported Method` 로 풀지 못합니다(나머지 33개는 예전에 다른 도구로 푼 산출이 남아 있던 것입니다). OS 의 libarchive 3.6.0 은 41개 전부를 오류 없이 읽고, 그 33개에서는 항목마다 기존 산출과 바이트가 같았습니다. 회의 · CR · phase-10 추출기에 7z 다음 경로로 `scripts/common/common/rar_archive.py` 를 넣고 8개를 배포된 추출기로 풀었습니다(RAN1 7개는 `.doc` 이라 같은 단계의 변환기로 `.docx` 를 만들었습니다). 검사기도 libarchive 로 읽히는 RAR 는 '열 수 없음' 이 아니라 '미해제' 로 적도록 같은 판정(`rar_archive.reads`)을 씁니다. 빠진 신원은 이 8개뿐이고 새로 들어오거나 사유가 바뀐 신원은 없습니다. | 106 → 98 |
| 2026-10-14 | `corpus_bundle_loss_baseline.json` | 규칙 변화와 코퍼스 변화가 겹쳤고, 둘을 따로 재서 갈랐습니다. ① **규칙 변화**: meetings 분기는 바탕 문서 하나 대신 파서의 묶음(`tdoc_documents` — 바탕 문서 + 표지)이 읽는 문서 수를 세고, 한 문서를 두 형식에 담은 배포 쌍(`X.docx` · 변환본 `X.doc.docx`)은 파서처럼 한 판만 셉니다(`docx_pick.drop_shipped_twins`). change-requests 분기는 직속 문서만이 아니라 CR 파서들이 함께 쓰는 `cr_inputs.collect` 가 모은 문서(팩 안 하위 폴더 포함)를 도달로 셉니다. 동결 당시 규칙을 지금 코퍼스에 그대로 적용한 값과 현재 규칙의 값을 나란히 재면, 현재 규칙은 손실 자리를 새로 만들지 않고(새로 들어온 자리 10개 분기 모두 0) 빼기만 했습니다. meetings 읽기 불가는 표지 규칙으로 RAN1 −201 · RAN2 −120 · RAN3 −336 · RAN4 −525 · RAN5 −185, 쌍둥이 거르기로 RAN5 −11(문서 수도 −11) 줄었습니다. change-requests 읽기 불가는 옛 규칙 값 RAN1 1 · RAN2 23 · RAN3 0 · RAN4 670 · RAN5 4,714 에서 0 · 0 · 0 · 0 · 4 가 되었고, RAN5 는 그 가운데 쌍둥이 거르기 몫이 −2(문서 42,695→42,693)입니다. 남은 RAN5 4건은 `Rel-18/TSG/RP-240174` 의 이름만 `.docx` 인 IRM 암호화 OLE 파일 R5-241785~R5-241788 입니다. ② **코퍼스 변화**: 옛 규칙으로 잰 지금 코퍼스의 meetings 손실 지문은 RAN2 · RAN3 · RAN4 가 예전 기준값과 정확히 같았습니다(위치 −1 · −1 · −2 는 낡은 폴더 삭제). RAN1 은 읽기 불가 1,696→1,923 · 손실 위치 1,126→1,228, RAN5 는 3,968→3,992 · 3,180→3,199 로 늘었습니다. 동결 뒤 바뀐 폴더(폴더나 그 아래 항목의 ctime 이 동결 시각보다 뒤)는 RAN1 178 · RAN5 94 곳이고 그중 옛 규칙의 손실 위치가 RAN1 125 · RAN5 47 곳입니다. RAN1 은 LS 안쪽 묶음 해제로 하위 `S2-…` 폴더가 생긴 122곳이 대부분이고, RAN5 는 `.doc.docx` 쌍 16 · 하위 폴더 + zip 11(R5-210435) · 하위 폴더 11(`TSGR5__112` TPanalysis) · `_cl`/`_rm` 판 5(R5-202517) 등입니다. 바뀐 폴더를 빼면 RAN1 1,103 · RAN5 3,152 로, 예전 손실 위치 1,126 · 3,180 과의 차 23 · 28 이 동결 때 이미 손실이었던 바뀐 폴더 수로 추정됩니다. 다만 동결 때 손실 위치 목록을 남기지 않아 어느 폴더인지는 지문으로 확인할 수 없고, RAN1 위치 −10 · RAN5 −2 도 하나하나 대조하지 못했습니다. change-requests 는 동결 뒤 파생 트리를 모두 다시 지어(모든 폴더의 ctime 이 뒤) 같은 방법으로 가를 수 없고, 옛 규칙 값의 증가가 곧 코퍼스 변화입니다. 완전 불가시 RAN5 26 · 깨진 링크 0 은 그대로입니다. | meetings 위치 RAN1 121526→121516 · RAN2 120273→120272 · RAN3 59029→59028 · RAN4 151293→151291 · RAN5 61400→61398 · 문서 RAN1 123222→123439 · RAN2 122447→122446 · RAN3 60964→60963 · RAN4 154108→154106 · RAN5 65342→65353 · 읽기 불가 RAN1 1696→1722 · RAN2 2174→2054 · RAN3 1935→1599 · RAN4 2815→2290 · RAN5 3968→3796 · 손실 위치 RAN1 1126→1063 · RAN2 1386→1307 · RAN3 1163→1017 · RAN4 2027→1740 · RAN5 3180→3055 · CR 위치 RAN1 640→709 · RAN2 802→922 · RAN3 604→682 · RAN4 2040→2442 · RAN5 1522→1802 · CR 문서 RAN1 3267→3445 · RAN2 9070→9675 · RAN3 4848→5223 · RAN4 29604→33285 · RAN5 36190→42693 · CR 읽기 불가 RAN4 1→0 · RAN5 37→4 · CR 손실 위치 RAN4 1→0 · RAN5 18→1 |
| 2026-10-14 | `corpus_bundle_loss_baseline.json` | **풀리지 않은 안쪽 ZIP 하나를 풀었습니다.** RAN5 meetings `TSGR5__104_Maastricht/Docs/R5-245196` 의 배포 ZIP 에 든 안쪽 ZIP `38.533 5.4.1.1+7.4.1.1 TT_V1.zip.zip` 이 처리 산출물 슬롯에 풀린 적이 없었습니다. 배포 ZIP 안의 ZIP 구성원과 풀린 자리를 다섯 WG 의 meetings · change-requests 전체에서 대조해 찾은 한 곳입니다. 해제기 자리 규칙대로 풀고 그 안의 `.doc` 을 변환하자 문서 하나가 늘었고, 파서 묶음이 읽지 않는 중첩 첨부라 도달 불가로 셉니다. 고정 시점 손실 목록과 대조하면 늘어난 손실 자리는 이 한 곳이고 빠진 자리는 없습니다. 같은 작업에서 `R5-215434` · `R5-252974` 에서 `.doc` 변환물이 덮어쓴 안쪽 배포본을 되살리고 `X.doc.docx` 를 더했지만, 배포 쌍 규칙(`drop_shipped_twins`)이 한 판으로 접어 수는 그대로입니다. | RAN5 meetings 문서 65353→65354 · 도달 불가 3796→3797 · 손실 자리 3055→3056 · 완전 불가시 26 · 깨진 연결 0 과 다른 아홉 분기는 그대로 |
| 2026-10-16 | `doc_conversion_debt_baseline.json` | **게이트 규칙 변화와 원장 기록이 겹쳤습니다.** ① **규칙 변화**: 이전 동결값은 게이트가 `.docx`/`.docm` 의 머리 바이트를 읽어 ZIP 표지(PK)가 없는 문서를 미변환 후보로 남기기 전에 잡은 값이라, 그 뒤로 드러난 PK 표지 없는 `.docx` 58건과 0바이트 `.docx` 4건이 계수에 없었습니다. ② **원장 기록**: 새로 드러난 미설명 62건을 손으로 적지 않고 `record_unconvertible_reasons.py --write` 로 원장에 적었습니다. 증상은 머리 바이트 · UTF-16LE 이름 표지 · 변환기의 예산 기록에서 본 관측이며 (WordDocument 표지 없이 `EncryptedPackage`·`DRMEncryptedTransform` 표지만 있는 CFB 39 · NASCA 12 · TSD 4 · 0바이트 4 · 알려진 머리 표지 없음과 균등한 바이트 분포 3), 원인을 단정하지 않습니다. 동결 뒤 미설명은 0이고, 원장에 없는 미변환이 새로 생기면 계수와 무관하게 게이트가 실패합니다. | pending 85 · explained 85 · unexplained 0 · zero_byte 18 → pending 129 · explained 129 · unexplained 0 · zero_byte 22 |
| 2026-10-17 | `axis_grammar_baseline.json` | **새 경로 포인터 13건을 나눠 처리했습니다.** 실제 자리를 가리켜야 하는 3건은 고쳤습니다. RAN4 · RAN5 `phase-0/README.md` 의 줄임 표기 `data/corpus/.../change-requests/RAN{4,5}/source` 를 실재 경로 `data/corpus/tsg/RAN/formal/change-requests/RAN{4,5}/source` 로, `scripts/common/bootstrap/stages.yaml` 주석의 `tsg` 단이 빠진 domain_synonyms 경로를 실재 경로 `ontology/config/tsg/RAN/formal/RAN{N}/` 로 바꿨습니다. 남은 10건(키 6개)은 옛 경로가 서술 대상이라 얼렸습니다. RAN1 `phase-0/step4_extraction.md` 의 넷은 커밋 8a1dea3c 에서 지워진 옛 phase-0 로그 자리의 RAN1 회의 보고서를 「당시 … git history 에만 있다」로 적은 줄이고(`git show` 명령이 함께 있음), RAN2 `phase-10/step4_meeting-pipeline.md` 의 둘은 Task 4 가 축 재구성 전의 옛 RAN2 TDoc 파서 경로로 실패한 이력(W-3)을 적은 줄입니다. `CP_SW_case_003` 의 `retrieval_log.json` 은 완료된 답변의 검색 기록이라 고쳐 쓰지 않습니다. | frozen 106 → 112 |
| 2026-10-17 | `archive_format_mismatch_baseline.json` | **영구 손실 8건이 빠지고 회수 판정 규칙이 바뀌었습니다.** ① **코퍼스 변화**: RAN1 회의 zip 8개(`TSGR1_100_e/R1-2000165` · `TSGR1_105-e/R1-2106242` · `TSGR1_106b-e/R1-2110427` · `TSGR1_107-e/R1-2110805` · `TSGR1_118/R1-2406107` · `TSGR1_119/R1-2410926` · `TSGR1_120b/R1-2503045` · `TSGR1_84/R1-160281`)의 source 파일이 2026-10-12 에 올바른 ZIP(PK) 으로 바뀌어 있었습니다. CRC 검사가 통과하고 모든 멤버가 derived 슬롯에 있습니다. 누가 다시 내려받았는지 남은 기록은 찾지 못했습니다. ② **규칙 변화**: RAN2 `wg_docs/` 의 7z 전용 zip 5개(R2-1816286 · R2-1816287 · R2-1816290 · R2-1816292 · R2-1817912)는 derived 가 비어 실패로 잡혔지만, sha256 이 `meetings/RAN2/source/TSGR2_104/Docs/` 의 원본과 같고 그 원본의 derived 에는 내용이 있습니다. CR 추출기는 `Rel-*/TSG/` 만 읽으므로 `wg_docs` 슬롯은 처음부터 풀리지 않습니다. 게이트와 회수 도구가 같은 판정(`filled_twin`: 바이트가 같은 다른 회수 대상의 슬롯에 내용이 있으면 가져온 것으로 본다)을 쓰도록 했습니다. 이름 목록이 아니라 바이트로 가르므로 다른 내용의 파일은 그대로 실패로 잡힙니다. | dead 134 → 126 · undecodable 45 · empty 70 그대로 |
| 2026-10-17 | `kg_parsed_tdoc_parity_baseline.json` | **알려진 어긋남 4건이 수리되어 빠졌습니다(들어온 것 0).** RAN3 의 둘은 phase-6 파싱 트리가 문서를 다른 회의 폴더에 두던 것입니다. R3-202018 은 RAN3#119bis-e 아래에서 RAN3#107bis-e 아래로, R3-230849 는 RAN3#123 아래에서 RAN3#119 아래로 옮겨 다시 파싱되어 KG 의 회의와 같아졌습니다. RAN1 의 둘은 트리 폴더 이름이 정본형이 아니어서(소문자 `r1-1713016`, 끝에 점이 붙은 `R1-1814136.`) KG 에서 찾지 못하던 것입니다. 재파싱이 폴더를 `R1-1713016` · `R1-1814136` 으로 다시 만들어 KG 와 맞습니다. 남은 52건(RAN1 3 · RAN2 47 · RAN3 1 · RAN5 1, 모두 「KG 에 있으나 다른 회의」)은 그대로입니다. | known 56 → 52 |
| 2026-10-17 | `tdoc_absence_accounting_baseline.json` | **phase-6 전면 재파싱으로 파싱 공백이 크게 줄었고, 새로 든 자리는 모두 사유를 하나씩 확인했습니다.** ① **빠진 것(3,169)**: 파싱 공백 3,158(RAN1 467 · RAN2 123 · RAN3 67 · RAN4 784 · RAN5 1,717)은 재파싱이 산출을 만들어 메운 자리이고, 실물 없음 11(RAN1 7 · RAN2 2 · RAN4 2)은 실물이 올라온 자리입니다. ② **새로 든 파싱 공백(153)**: 파서가 남의 문서 사본으로 판정해 일부러 뺀 것 25(파싱 기록의 「남의 문서 사본」 목록과 하나하나 대조했고, 표본 두 쌍은 원본 파일의 sha256 이 같음), DRM 보호 · IRM 보호 · 0바이트 · Word 아님처럼 파싱 기록에 오류 사유가 남은 것, 그리고 RAN5#112 의 70(실물이 xlsx · xlsm · pptx · ppt 뿐이거나, 든 docx 가 다른 번호의 사본이거나 본문 pptx 에 딸린 첨부)입니다. 이전 파싱본이 있던 자리도 그 파싱본은 비어 있었거나 사본의 글이었습니다. ③ **새로 든 실물 없음(71)**: 원본 zip 이 깨졌거나 암호화되어 `unextracted_inputs_baseline.json` 과 `archive_format_mismatch_baseline.json` 에 이미 기록된 33(RAN1 9 · RAN2 2 · RAN3 2 · RAN4 18 · RAN5 2), 그리고 RAN5#112 목록에서 withdrawn 35 · postponed 2 · not pursued 1 이라 원본이 배포되지 않은 38 입니다. 파서 회귀로 볼 자리는 찾지 못했습니다 | 신원 45,211 → 42,266 |
| 2026-10-19 | `doc_conversion_debt_baseline.json` | **변환 예산 초과로 원장에 있던 1건이 변환되어 빠졌습니다(들어온 것 0).** RAN4 회의 트랙의 R4-2114538(`.doc`)은 변환 예산 초과로 원장에 올라 있었지만, 바이트(sha256)가 같은 CR 트랙의 짝은 이미 변환되어 있었습니다. 그 변환물을 회의 트랙에 옮기고 원장 행을 지운 뒤 phase-6 을 그 TDoc 만 다시 돌렸습니다(청크 40 적재 · 임베딩 실패 0). 원장의 다른 행에서는 같은 바이트의 변환물이 다른 트랙에 있는 경우를 찾지 못했습니다. 절차는 `docs/tsg/RAN/formal/RAN4/phase-0/step6_data-transformation.md` 의 주의에 적었습니다. | pending 129 · explained 129 · unexplained 0 · zero_byte 22 → pending 128 · explained 128 · unexplained 0 · zero_byte 22 |
| 2026-10-19 | `tdoc_absence_accounting_baseline.json` | **파싱 공백 하나가 메워지고 하나가 새로 들었으며, 둘 다 사유를 확인했습니다.** ① **빠진 것**: RAN4 `ran4100e/R4-2114538` 은 같은 날 `doc_conversion_debt_baseline.json` 기록의 변환물을 회의 트랙에 옮겨 phase-6 이 파싱 산출을 만든 자리입니다. ② **새로 든 것**: RAN2 `ran299/R2-1708441` 은 NASCA DRM 래퍼(원장 행 있음)이고, 이전 동결 뒤 옛 변환기가 래퍼 곁에 남긴 DRM 바이트 글자의 `.docx` 와 그 파싱 폴더를 지운 자리입니다(`docs/tsg/RAN/formal/RAN2/phase-0/step6_data-transformation.md` 의 주의). TDoc 컬렉션에 그 번호의 점은 0입니다 | 신원 42,266 → 42,266 |
| 2026-10-21 | `corpus_bundle_loss_baseline.json` | **이미 기록한 오변환 제거와 정상 복구의 계수 반영입니다.** 위의 변환 부채 및 파싱 공백 기록에 적힌 RAN2 `TSGR2_99/Docs/R2-1708441`의 DRM 오변환 DOCX 제거와 RAN4 `TSGR4_100-e/Docs/R4-2114538`의 정상 변환물 복구를 반영합니다. 배포된 검사기의 `measure`와 `_seal`로 전체 10개 RAN 분기를 다시 측정하고 정식 `--freeze`로 기록했습니다. 바뀐 것은 두 분기의 폴더 및 문서 계수 네 필드뿐이며, 손실 위치 집합의 지문과 다른 모든 계수는 같고 깨진 링크는 0입니다. 기본 검사도 exit 0으로 대조했습니다. 원본 파일이나 파서 선택 규칙을 이 갱신 때문에 바꾸지 않았습니다. | RAN2 위치 120272→120271 · 문서 122446→122445 / RAN4 위치 151291→151292 · 문서 154106→154107 |

`RAN1#124b` 때문에 늘어난 손실 위치 36개의 내용(기록 당시): **전혀 보이지 않음 30**(docx 가 한 단계 아래 폴더에 들어
있어 `iterdir()` 이 찾지 못함) + **일부 손실 6**(한 위치에 docx 가 2~3건인데 첫 번째만 읽음). 여기에 docx · docm 이 아예
없어 개수에서 빠지는 위치 13건(pptx 7 · pdf 5 · xlsx 1)을 더하면 FTP 폴더 1,706 = 세는 대상 1,693 + 제외 13 이고,
1,693 − 전혀 보이지 않음 30 = **파싱된 1,663** 으로 파싱 리포트의 수와 정확히 맞습니다.

### CQ 기준값 재고정 기록

위 기록이 JSON 기준값을 다룬다면, 이 표는 후보 생성기(`scripts/common/cq/data-quality/generate_*.py`) 안에
**파이썬 코드로 적힌 기준값**을 다룹니다. 코드는 git 으로 관리하므로 예전 값은 git 이력에 남습니다. 그래서 여기에는 값이
아니라 **왜 이 값으로 바꿨는지, 그리고 그 변화를 얼마나 설명했는지**를 남깁니다.

| 파일 | 항목 | 이전 → 이후 | 근거 | 설명된 비율 |
|---|---|---|---|---|
| `generate_candidates.py` | RAN5 `tdoc` | 62069 → 65375 | 회의 #111(Tdoc 1,660) · #112(1,642) 적재. 같은 시점에 비교용으로 본 `section` 76,749 · `tr` 3 은 기준값과 같았으므로, 바뀐 것은 코퍼스 규모뿐이라는 근거가 됩니다 | +3,302 / +3,306 = **99.88%** · 남은 +4 는 원인 미확인 |
| `generate_candidates.py` | RAN5 `cr` | 53309 → 56150 | 회의 #111(CR 1,416) · #112(1,379) 적재 | +2,795 / +2,841 = **98.38%** · 남은 +46 은 원인 미확인 |
| `generate_candidates.py` | RAN5 `section` | 76749 → 84103 | Phase-3 파서를 근본적으로 고친 뒤 다시 파싱. 같은 번호의 제목이 다시 나오면 본문을 앞 절에 붙이던 것을 그 번호의 절로 나눔(`_N` 시험 절 +6,628 · 범위 제목 「7.3 – 7.4 FFS」 −1) · 번호 앞 쉼표 · 뒤 붙임표 같은 조판 흔적 처리 +5 · 번호 복구 +27 · 제목 스타일이 아닌 제목 문단을 제목으로 인식 +695(인식 698 중 3 은 같은 번호 절에 합쳐짐 — 중복 번호 경고 225 → 228). 중복 제목 · 조판 흔적은 재파싱 전후 파싱 결과를, 제목 인식은 `parsed_ts` 전후를 비교(추가 695 · 삭제 0) | +7,354 / +7,354 = **100%** · 번호 복구 +27 은 경고 수와 절 수가 맞는 것으로 확인했고, 절 하나하나를 대조하지는 못함 |
| `generate_candidates.py` | RAN5 `cr` | 56150 → 59282 | Phase-4 전체 동기화. 예전 그래프에는 재파싱 결과가 다 들어가 있지 않았습니다(확장 CR 23,192 · 동기화 보류). 전체를 적재하자 Phase-1 Tdoc List 에 없는 CR 이 `_createdBy='phase-4-backfill'` 노드로 생겼습니다 — 실측 `:Tdoc:CR` 56,087 + backfill 3,195. 예전 backfill 은 56,150 − 56,087 = 63 이고, 같은 시점에 비교용으로 본 `tdoc` 65,375 가 그대로이므로 `:Tdoc:CR` 도 그대로라는 근거가 됩니다. 재파싱 전 입력으로 센 backfill 후보는 3,193으로 DB 실측 3,195와 2건 차이가 있습니다. 두 입력 집합의 차이를 확인한 뒤 파서 변화와 적재 범위의 기여를 구분해야 합니다 | +3,132 순증의 산술 일치 · 입력 집합 2건 차이 미해명 |
| `generate_tier2.py` | CQ-RAN5-P4-DQ-T2-01 | 5004 → 5545 | 위 `cr` 과 같은 전체 동기화. backfill CR 이 AFFECTS_TEST_SPEC 관계 525개를 가짐 | +525 / +541 = **97.0%** · 남은 +16(`:Tdoc:CR` 쪽)은 원인 미확인 |
| `generate_tier2.py` | CQ-RAN4-P4-DQ-T2-01 | 6234 → 7137 | Phase-0 CR 추출 범위 변경. 추출기가 예전에는 CR 목록이 가리키는 TSG zip 만 풀었고(2,040 · 목록 밖 394 는 풀지 않음) 지금은 전부 풉니다(2,442). 새로 풀린 zip 에서 CRPack 168 · CR 1,638 이 생겼고, 옛 파싱본(6,252 쌍)과 지금 파싱본의 (CR, Spec) 쌍을 대조하면 늘어난 885 쌍이 모두 이 새 CR 에서 나오며 사라진 쌍은 0 입니다. DB 수는 파싱본이 요구하는 쌍 집합과 같습니다 | +885 / +903 = **98.0%** · 남은 +18 은 옛 기준값 6,234 와 옛 파싱본 6,252 의 차로 이번 변경 전부터 있었고 원인 미확인 |
| `generate_tier2.py` | CQ-RAN5-P4-DQ-T2-01 | 5545 → 6292 | RAN4 와 같은 추출 범위 변경(TSG zip 1,522 → 1,802 · 목록 밖 280 이 새로 풀림). 새 CRPack 197 의 CR 과 기존 Pack 에 새로 붙은 CR 14, 합 3,111 건이 늘어난 747 쌍 전부를 설명합니다. 사라진 쌍은 0 | +747 / +747 = **100%** |
| `generate_tier3.py` | CQ-RAN4-P1-DQ-T3-02 | 3527 → 2948 | 디스크 후보 파일은 이미 대역 [2800, 3095] 로 재고정돼 있었고 생성기 리터럴만 옛 대역에 남아 있어 디스크에 맞췄습니다. RAN4 의 APOC mergeNodes 가 phase-4 · phase-6 backfill 이 겹친 Tdoc 의 `_createdBy` 를 리스트 `['phase-4-backfill', 'phase-6-backfill']` 로 합쳐, 문자열 일치 gate 가 그 노드들을 세지 않게 됐습니다 — 실측 리스트형 579건(다른 WG 0건). 대역은 절단 관례로 2,948 하나로 풀리고 2,948 = 3,527 − 579 입니다 | −579 / −579 = **100%** · 지금 실측 2,920 이 2,948 보다 28 작은 것은 리스트까지 센 수(3,499 대 3,527)에도 같게 나타나며 원인 미확인 |

설명하지 못한 나머지를 "오차"라고 부르지 않습니다. 원인을 나누어 확인하지 못한 부분입니다. Phase-11 이 기존 회의의
CR 을 갱신하고, 회의에 연결되지 않은 CR 이 따로 63건 있어서 같은 방향으로 늘어난 것처럼 보이지만 확인하지는
않았습니다.

당시 RAN5 `REFERENCES_SECTION` 두 항목(CQ-RAN5-P3-DQ-T2-02 42,706 → 79,042 · T2-03 16,157 → 20,492)은 다시 고정하지
않았습니다. 같은 재파싱이 절을 더 잘게 나누었고(쌍 단위로 세므로 참조 수가 늘어남), 다른 규격을 가리키는 인용을
자기 규격의 절로 잘못 잇던 것을 끊었습니다(38.533 대상이 줄어듦). 하지만 재파싱 전의 RAN5 파싱 결과가 남아 있지
않아 증감을 원인별로 나눌 수 없습니다. 작업 중 보관한 Phase-3 파싱 스냅샷 가운데 가장 이른 것도 이미 재파싱 뒤의 것이라(참조 52,377 · 38.533 대상 12,676), 그 뒤 52,600 · 12,785 까지의 +223 · +109 만 따로 볼 수 있습니다. 그다음 다른 문서 인용 읽기(`ts_citation`)를 고친 재파싱은 전후 파싱본을 남겨 두고 쌍 단위로 대조했습니다. 52,600 → 79,042 는 더한 쌍 26,634 · 뺀 쌍 192 이고, 38.533 대상 12,785 → 20,492 는 더한 쌍 7,735(이 가운데 38.533 안의 절끼리 7,713) · 뺀 쌍 28 입니다. 당시 파싱본에서 로더 규칙대로 (출발 절, 도착 절) 쌍을 세면 79,042 · 20,492 로 당시 DB 와 같았습니다. 기준값 42,706 · 16,157 에서 52,377 · 12,676 까지의 차는 여전히 나눌 수 없습니다. 원인을 수치로 나누지 못한 채 기준값을 옮기면 이 지표로 회귀를 잡을 수 없게
되므로, 당시에는 두 항목을 검사 실패로 남겨 두었습니다.

이후 새 측정 세대의 독립 사후 대조를 근거로 현행 기준값은 각각 **78,912(±5%, 74,966–82,857)**과
**20,476(±10%, 18,428–22,523)**으로 채택됐습니다. 채택 근거와 측정·적재 기록의 경로 및 SHA256은
[현행 생성기의 `NOTES`](../../../scripts/common/cq/data-quality/generate_tier2.py)에 있습니다.
위의 과거 수치와 미해명 증감은 역사적 기록으로 유지하며, 현행 검사는 새 측정 세대의 기준값을 사용합니다.

### RAN1 orphan CQ의 참조 무결성 정의

RAN1 `CQ-RAN1-P1-DQ-01`과 `CQ-RAN1-P1-DQ-T4-04`는 관계 없는 노드의 원시 건수를
항상 보고하고, 문항의 typed `evaluation` 선언으로 참조 무결성을 판정합니다.
[공유 평가자](../../../scripts/common/cq/data-quality/reference_integrity.py)는 실제 source와
현재 canonical 생성 규칙·생성 세대·소유 속성·예상 연결을 검증합니다. 이 근거로 설명되지 않는
결함과 source-generation 오류가 모두 0일 때 PASS입니다. source가 있는 참조 노드도
원시 건수에는 포함하며, 라벨이나 backfill 표지 자체를 면제 근거로 사용하지 않습니다.
source가 요구하는 각 참조 ID는 현재 그래프에 정확히 한 개씩 존재하고 선언된 label과 일치해야 합니다.

이 변경은 기준값 상향이나 재고정이 아닌 CQ 정의·형식 개선입니다. `BASELINES`의 RAN1 orphan
72와 과거 상한 79, Tier 4의 과거 0건 기준, 후보 파일의 생성일·사람이 남긴 근거는 보존합니다.
현재 두 문항의 판정은 `source_grounded_reference_integrity` 계약을 따릅니다.
다른 WG의 기존 수치 비교와 `ACKNOWLEDGED_STALE`은 그대로 유지합니다.
생성기 사전 검증, CQ 실행기, drift 검사는 같은 평가자를 사용하며 raw 건수와 실제 결함 진단을 함께 보고합니다.

### 다시 고정하지 않고 둔 차이

검사 스크립트가 STALE(기준값과 다름)로 표시하는데도 **다시 고정하지 않기로** 판단한 항목의 기록입니다. 기준이 되는
선언은 `generate_candidates.py` 의 `ACKNOWLEDGED_STALE` 이고, 이 표는 그 선언의 목록입니다.

| 항목 | 기준값 → 실측 | 기록 |
|---|---|---|
| RAN4 `orphan` | 41 → 46 → 38 | 46 에서 해 두었던 승인은 **만료**됐습니다. 실측이 38 로 바뀌어 허용 범위(≤ 45) 안으로 돌아왔으므로 검사는 승인 없이 통과하고, `ACKNOWLEDGED_STALE` 에서 항목을 뺐습니다. 기준값 41 은 그대로 둡니다. 41 → 46 과 46 → 38 모두 원인을 나누어 확인하지 못했습니다. 검사가 개수만 기록하고 어떤 노드인지는 기록하지 않기 때문입니다. 지금 남은 38건은 Feature 14 · Company 7 · Spec 6 · Contact 4 · AgendaItem 4 · WorkItem 3 이고, Spec 6개는 모두 Phase-1 목록에 있어 Phase-4 의 동적 Spec 정리 대상이 아닙니다. 따라서 줄어든 8건을 그 정리의 효과로 볼 근거가 없습니다 |

승인은 적어 둔 실측값에서만 유효합니다. 그 값이 또 바뀌면 승인은 만료되고 검사는 다시 실패합니다. 승인은 허용
범위를 넓히지 않습니다. 승인이 막는 것은, 원인을 모르는 항목 때문에 다른 항목의 재고정까지 막히는 일뿐입니다.
지금 `ACKNOWLEDGED_STALE` 은 비어 있으므로 유효한 승인은 없습니다.

승인을 항목 단위로 두는 이유는 판단과 차단의 단위를 맞추기 위해서입니다. 판단은 (WG, 지표) 항목 단위로 하는데
차단만 저장소 전체 단위로 하면, 원인을 모르는 항목 하나가 원인을 밝힌 다른 항목의 재고정을 계속 막게 됩니다. 같은
문제가 `metadata.baseline_date` 에도 있었습니다. 재고정은 항목 단위인데 이 필드는 파일마다 하나뿐이라, 이름과 달리
기준값을 고정한 날짜를 담을 수 없습니다(담으면 바뀌지 않은 항목들이 다른 항목의 날짜를 갖게 됩니다). 그래서 이
필드는 파일을 처음 만든 날짜로 두고, 기준값을 고정한 시점은 이 문서에 기록합니다.

## 쓰는 곳

- Phase 완료 검사에서 기준값 비교
- `logs/tsg/RAN/formal/RAN{M}/phase-{N}/cq_test_dataset.dq*_candidates.json` 의 CQ 기준값을 바꿀 때 참고
- RAN1~5 의 Phase 별 수치가 서로 맞는지 검수할 때 기준으로 비교

## 관리 방법

- 새 스냅샷 파일 이름은 `baseline_snapshot_YYYY-MM-DD.md` (ISO 날짜) 형식으로 합니다.
- 과거 스냅샷은 현재 운영·재현·진행 중인 연구에 필요한 내용이 있는지 본문과 현행 자료를 대조해 판단합니다.
  참조가 있다는 이유만으로 전체 파일을 보존하지 않습니다. 필요한 근거 일부만 남아 있으면 현행 문서로 옮기고
  참조를 정리한 뒤 나머지를 삭제합니다. 제출·출원 원본과 현행 검사 입력은 역할을 확인해 보존합니다.
- 일회성 감사 결과도 같은 기준으로 판단합니다. 중복된 완료 기록은 삭제하고, 유효한 측정 근거와 미해결 조건은
  해당 현행 문서에서 관리합니다.

## 기준값 차이 자동 감지

기준값이 낡았는지 찾아 주는 도구입니다.

```bash
python3 scripts/common/data-integrity/detect_baseline_drift.py
```

- **하는 일**: `cq_test_dataset.dq*_candidates.json` 의 cypher 에서 WHERE 조건을 떼어 낸 값을 실제로 측정하고, 기준값
  범위와 비교해 차이를 보고합니다. 위 RAN1 두 문항은 `evaluation` 선언으로 공유 평가자를 실행해
  원시 건수·설명된 노드·실제 결함·source-generation 오류를 보고합니다.
- **출력**: 실행 시 생성되는 `logs/common/data-integrity/baseline_drift_report.json` + 콘솔 표
- **결과 분류**:
  - `in_range`: 기준값 범위 안 (정상)
  - `drift`: 범위 밖 (기준값이 낡았을 수 있음. 갱신 여부는 사람이 판단)
  - `skipped`: WHERE 조건 형식이 맞지 않거나(orphan · 무결성 cypher) 쿼리가 실패해 비교하지 못함. **통과가 아니라
    검사하지 않은 것**입니다
- **자동으로 갱신하지 않습니다.** 회귀를 가릴 위험이 있으므로 차이를 보고만 하고, 사람이 검토한 뒤 기준값
  갱신을 정합니다.

### 실행 시점

- **재적재 뒤**: Phase-1~5 노드 · 관계를 다시 적재하면 바로 실행
- **Phase-7 · Phase-11 증분 갱신 뒤**: 증분 적재로 노드 수가 바뀌었을 때
- **회귀 검증 때**: `run_all.py` 에서 NO_DATA 가 나오면 이 도구로 원인을 찾음
- **정기 실행**: 한 달에 한 번. 자동 실행(cron)은 설정돼 있지 않으므로 직접 실행합니다

### 사례 (2026-04-27)

RAN5 Phase-3 Section 수의 기준값이 10,349 였는데 실측은 33,948(3.28배)이었습니다. 이 도구로 자동으로 찾았다면 더
빨리 알아챘을 차이입니다.
