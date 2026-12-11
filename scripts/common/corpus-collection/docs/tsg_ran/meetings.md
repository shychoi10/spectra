# RAN 회의 자료 수집

## 데이터 위치

`data/data_raw/meetings/tsg_ran/{WG}/{MEETING_CODE}/`
- `Docs/*.zip` — TDoc 파일들 (기술 제안, 토론 문서, 결정 사항)
- `Report/*.zip` — 최종 회의록 (Meeting Reports)

## 수집 대상

`COLLECTION_RULES.md`의 규칙 4에 따라 `Docs/`의 TDoc과 `Report/`의 최종 회의록을 수집합니다. 다음 폴더는 수집 대상에서 제외합니다.

- `Report/History/`: 회의록 초안 이력
- `Report/Archive/`, `Report/Reports/`: 이력 보관 폴더
- `Inbox/`, `INBOX/`, `templates/`, `invitation/`, `agenda/`, `LSin/`, `LSout/`, `Tdoclist/`, `Index/`: 회의 본문 자료 이외의 폴더

기준: `<meeting>/Docs/`와 `<meeting>/Report/` 두 폴더입니다. 정식 보고서는 보존하고 같은 보고서의 초안·중간본은 [운영 가이드](../cleanup-guide.md) §6c의 분류 규칙으로 정리합니다.

## 대상 Working Groups

| WG | 담당 분야 | FTP 경로 | NR 시작 |
|---|---|---|---|
| RAN1 | 물리 계층 (PHY) | `tsg_ran/WG1_RL1/` | #88+ |
| RAN2 | Layer 2/3 및 RRC | `tsg_ran/WG2_RL2/` | #97+ |
| RAN3 | NG-RAN 아키텍처 | `tsg_ran/WG3_Iu/` | #95+ |
| RAN4 | RF 요구사항 | `tsg_ran/WG4_Radio/` | #82+ |
| RAN5 | 프로토콜 적합성 | `tsg_ran/WG5_Test_ex-T1/` | #76+ |

## 수집 방법

### 1단계: URL 수집

수집 하위 프로젝트인 `scripts/common/corpus-collection/`에서 WG별 실행기를 호출합니다. 다음은 RAN2 예시입니다. 이 실행기는 해당 WG의 설정 범위를 조회하므로, 새 PC의 소량 설치 검증과 선택 범위 구축은 [사내 설치 가이드](../../../../../docs/common/process/internal_install_guide.md)를 먼저 따릅니다.

```bash
python3 -B src/scripts/meetings/ran2/collect_urls.py
```

실행기는 다음 순서로 처리합니다.

1. FTP 서버에서 각 WG의 NR 시작 회의 이후 디렉토리 목록을 조회합니다.
2. 회의별 설정 폴더를 순회합니다. `ran2`·`ran3`·`ran5`는 `Docs/`·`Report/`를, `ran4`는 `Reports/`도 조회합니다.
3. 파일 URL 목록을 `logs/meetings/tsg_ran/{WG}/urls/urls_aria2.txt`에 저장합니다.

현재 공용 수집기는 하위 폴더도 재귀 탐색하며 `History/`·`Archive/` 제외나 최종 회의록 판별을 자동으로 수행하지 않습니다. 접근 실패·빈 listing 응답·재귀 깊이 초과는 오류로 보고하며, 조회에 실패한 폴더가 있으면 URL 명세를 빈 목록으로 갱신하고 종료 코드 1을 반환합니다. 이 트리의 WG별 실행기는 RAN2~RAN5입니다.

### 2단계: aria2c 다운로드

```bash
aria2c \
  --input-file=logs/meetings/tsg_ran/RAN2/urls/urls_aria2.txt \
  --continue=true \
  --max-concurrent-downloads=20 \
  --max-connection-per-server=16 \
  --auto-file-renaming=false
```

### 3단계: 검증

이 트리에는 과거 `verify_*_docs_report.py`가 없습니다. 수집 PC에서 FTP listing과 디스크 목록을 전수 비교하고, 접근 오류와 실제 누락을 구분합니다. 현재 검증 도구의 범위는 [운영 가이드](../cleanup-guide.md) §7을 따릅니다.

## 데이터 구조 (정상)

```
data/data_raw/meetings/tsg_ran/{WG}/
├── {MEETING}/
│   ├── Docs/              # TDoc 파일들 (회의당 500~3,000)
│   │   ├── R{N}-{number}.zip
│   │   └── ...
│   └── Report/            # 발행된 최종 회의록 (같은 보고서의 최신 판본)
│       └── Final_MeetingReport_v100.zip
└── ... (NR 미팅들만)
```

`COLLECTION_RULES.md`의 규칙 1에 따라 NR 시작 이전 회의는 수집 대상에서 제외합니다. 예를 들어 RAN1은 #88부터 수집합니다.

## 관련 가이드

- [디렉토리 구조](../directory-structure.md)
- [운영 규칙 + 검증 도구](../cleanup-guide.md)
- [plenary/meetings.md](../plenary/meetings.md)
