# Release별 Spec 수집

수집 규칙은 [../../COLLECTION_RULES.md](../../COLLECTION_RULES.md)에 있습니다. 이 문서는 SPECTRA의 `scripts/common/corpus-collection/`을 기준으로 `src/scripts/specs/`의 동작과 검증 범위를 설명합니다. 명령은 이 수집 하위 프로젝트에서 실행하고, 현재 수집 상태는 아래 검증 도구로 확인합니다.

## 선택과 저장

`collect_release_finals.py`는 spec의 FTP archive에서 `{spec}-{XYZ}.zip` 형식의 접미사를 읽습니다. 첫 글자를 base-36 release 번호로 보고 Rel-15 이상을 고른 뒤, 같은 release 안에서 대소문자를 무시한 사전식 최댓값을 선택합니다. TS/TR과 frozen 상태를 별도로 검사하지 않습니다. 따라서 여기서 말하는 final은 파일명 선택 결과이며 표준의 동결 상태를 확인했다는 뜻이 아닙니다.

저장 위치는 `data/data_raw/specs/{tsg_group}/{WG}/{spec_number}/Rel-NN/{spec}-{version}.zip`입니다. `--wg`는 디스크에 이미 있는 spec 폴더를 열거합니다. `--specs`도 해당 spec 폴더가 있어야 수집합니다. 같은 spec이 여러 WG에 있으면 첫 검색 결과를 사용합니다.

다운로드한 ZIP은 임시 파일을 교체하기 전에 ZIP·CRC 검사를 합니다. 기존 destination이 있으면 다운로드를 건너뛰고 무결성을 보고하며, 손상된 기존 ZIP은 확인 후 별도로 복구합니다. spec 폴더 직속(loose)에 선택된 최종본 ZIP이 있으면 release 폴더로 이동해 재사용하고, 다른 loose 판본은 원래 위치에 보존합니다. 같은 release 폴더에 다른 최종본 ZIP이 이미 있으면 `other_final_present`와 종료 코드 1로 알립니다. 판 교체는 기존 파일을 확인한 뒤 따로 수행합니다. 다운로드 실패나 `other_final_present` 행이 같은 `(spec_number, release)`의 기존 인덱스 행을 대체하는 것은 아닙니다.

인덱스는 `data/data_raw/specs/spec_release_index.csv`이고 키는 `(spec_number, release)`입니다. WG를 키에 포함하지 않으며, 기존 행에 새 처리 행을 합칩니다. 단일 파일 저장은 원자적이지만 원본 ZIP·인덱스·여러 수집 프로세스 사이의 트랜잭션은 없습니다. 다운로드 실패, ZIP 검사 실패, 수집 결과가 없는 spec은 종료 코드 1로 기록합니다.

## 도구

| 파일 | 범위 |
|---|---|
| `collect_release_finals.py` | `--specs`, `--wg`, 양수 `--workers`로 수집합니다. |
| `run_all_release_finals.sh` | 인자로 선택한 WG를 순차 실행하고 자식 실패를 종료 코드로 전달합니다. 인자를 생략하면 RAN1~5를 수집합니다. |
| `verify_release_finals.py` | WG별 폴더 구조와 ZIP을 검사하고 cover·FTP 완전성을 표본으로 비교합니다. 빈 범위나 제외된 항목도 함께 확인합니다. |
| `verify_completeness_all.py` | 디스크의 spec 폴더에서 release 집합과 FTP listing을 대조합니다. listing 요청 실패를 제외한 출력만으로 전체 완료를 판정하지 않습니다. |
| `sweep_new_specs.py` | FTP 시리즈와 master를 비교해 신규 폴더를 보고합니다. master나 WG 폴더를 만들지 않습니다. 결과 JSON을 저장하며 요청 오류가 있으면 종료 코드 1을 반환합니다. |

```bash
python3 -B src/scripts/specs/collect_release_finals.py --wg RAN2 --workers 6
bash src/scripts/specs/run_all_release_finals.sh RAN2 RAN4
python3 -B src/scripts/specs/verify_release_finals.py --wg RAN2
python3 -B src/scripts/specs/verify_completeness_all.py
python3 -B src/scripts/specs/sweep_new_specs.py 8
```

## 검증 범위와 결과 해석

수집기·두 verifier·sweep은 `collect_release_finals.py`의 버전 판정을 공유합니다. 3자리 base-36 접미사에서 알려진 `SDL` 부속 파일을 제외하고 Rel-15 이상을 선택하며, 미래 release도 같은 방식으로 판정합니다. release별 최종본 선택은 대소문자를 무시하고 서버의 실제 접미사 표기를 유지합니다. sweep은 multipart spec 번호의 하이픈도 유지합니다. 수집기는 선택하지 않은 loose 판본을 보존하고, verifier는 유효한 NR 버전의 loose ZIP을 구조 확인 항목으로 보고합니다. 관련 합성 입력 회귀 검사는 `src/scripts/specs/test_spec_verification.py`에 있습니다.

cover 표본에서 읽지 못한 구형 문서, FTP 접근 오류, 빈 카탈로그, 디스크의 추가 파일은 별도 상태로 기록해야 합니다. 단일 release TR이 완전한지 여부는 해당 FTP 원문과 대조해야 하며 폴더 수만으로 판단하지 않습니다. 모든 WG의 수집 완료·현재 FTP 상태·처리 시간은 이 검토에서 측정하지 않았습니다.
