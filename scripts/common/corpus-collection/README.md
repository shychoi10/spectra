# 3GPP NR 데이터 수집 프로젝트

3GPP 의 NR(5G) Rel-15 이후 표준화 활동 데이터를 WG 별로 수집하고 관리하는 독립 하위 프로젝트다.
SPECTRA 저장소 안에 있지만 폴더 구조와 규칙이 따로 있다. 이 프로젝트의 규칙은
[COLLECTION_RULES.md](COLLECTION_RULES.md) 에 있고, 저장소 전체 규칙과 충돌하면 저장소 루트의 규칙이 우선한다.

## 시작하기

SPECTRA 저장소 루트에서 Python 3.10 이상의 가상환경을 활성화한 뒤 아래 명령을 실행합니다. SPECTRA 구축에 쓸 회의 자료는 [Phase 0 안내](../../../docs/tsg/build/phase-0/step_1_meetings.md)를 따릅니다.

```bash
cd scripts/common/corpus-collection

# 환경 준비
python -m pip install -e .  # 또는 uv sync

# 프로젝트 구조와 관리 원칙
cat docs/directory-structure.md

# 수집 검증 방법
cat docs/cleanup-guide.md
```

## 데이터

수집 PC의 `data/`와 `logs/`는 각 PC에서 생성합니다. 현재 현황은 선택한 WG·자료 범위에 검증 도구를 실행한 결과로 확인합니다.

4개 종류(emails · meetings · change-requests · specs) × WG 를 수집한다.
수집 수량과 검증 결과는 대상 WG·자료 범위·실행 시점과 함께 각 PC의 로컬 기록에 남깁니다.

## WG 그룹

- **TSG RAN**: RAN1, RAN2, RAN3, RAN4, RAN5
- **Plenary(본회의)**: TSG_RAN

## 폴더 구조

```
data/data_raw/{cat}/{tsg_group}/{WG}/...   # 원본 (기준 데이터)
data/data_processed/{같은 구조}/...         # 파이프라인 산출물 (절대 삭제 금지)
logs/{cat}/{tsg_group}/{WG}/...
src/scripts/{cat}/...                      # 8개 종류 (emails/meetings/change-requests/specs/audit/survey/extract/cron)
docs/{tsg_ran,plenary}/...                 # TSG 별 수집 가이드
docs/specs/...                             # Specs 수집 가이드
```

`data/` 와 `logs/` 는 수집 PC 에서 이 프로젝트 루트 아래에 만들어지고, SPECTRA 저장소에는 들어 있지 않다.
자세한 구조와 관리 원칙은 [docs/directory-structure.md](docs/directory-structure.md) 에 있다.

## 핵심 원칙 (절대 규칙)

1. **NR Rel-15 이후만** — NR 이전 데이터는 수집하지 않는다
2. **선택 범위의 수집 완료** — 완료를 기록할 범위의 목록을 FTP·포털 원문과 전수 대조한다. 소량 기능 검증은 그 입력 범위의 결과로 구분한다
3. **Specs 는 release 별 최종본** — 각 spec 의 Rel-15 이후 release 마다 최종 버전을 하나씩 보관한다
4. **Meetings 는 Docs/ + Report/ 최종본만** — 회의마다 TDoc 과 최종 회의록만 보관한다

자세한 내용은 [COLLECTION_RULES.md](COLLECTION_RULES.md) 에 있다.

## 문서

- [docs/README.md](docs/README.md) — 문서 목록
- [docs/directory-structure.md](docs/directory-structure.md) — 프로젝트 구조와 관리 원칙
- [docs/cleanup-guide.md](docs/cleanup-guide.md) — 운영 가이드 (규칙 · 검증 도구 · cron 자동 실행 · 압축 해제)
- [docs/emails.md](docs/emails.md) — 이메일 수집 가이드

## 라이선스

내부 프로젝트다. 3GPP 데이터의 라이선스는 3GPP/ETSI 의 정책을 따른다.
