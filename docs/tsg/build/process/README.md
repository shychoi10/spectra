# 데이터 구축 작업의 절차

이 폴더에는 데이터 구축 작업의 순서와 방법을 설명하는 문서를 둡니다.

관련 폴더는 다음 내용을 다룹니다.

- [`standards/`](../standards/): 산출물의 형식과 검사 기준
- [`improvement-plans/`](../improvement-plans/): 개선 과제와 구현 계획
- [`phase-0/`](../phase-0/): 데이터 수집 단계의 구성

이 폴더에 문서를 추가하거나 삭제할 때는 아래 목록도 함께 갱신합니다.

## 문서 목록

| 파일 | 언제 보는가 · 무엇을 다루는가 |
|---|---|
| `README.md` | 이 안내 문서 |
| [`new_wg_onboarding_guide.md`](new_wg_onboarding_guide.md) | 새 WG의 수집·폴더·적재 경로를 추가할 때 사용합니다. |
| [`multi_wg_verification_guide.md`](multi_wg_verification_guide.md) | 한 WG의 누적 결과를 검증하고, 여러 WG의 범위·구조·CQ 결과를 함께 확인합니다. |
| [`rigorous_review_guide.md`](rigorous_review_guide.md) | WG를 마무리하기 전에 명세·코드·문서·데이터·CQ를 직접 읽고 대조합니다. |
| [`post_audit_process.md`](post_audit_process.md) | 추가 품질 감사와 릴리스 판정의 필수·권장·선택 항목을 확인합니다. |
| [`spec_improve_guide.md`](spec_improve_guide.md) | 명세의 검증 항목 식별자(V-ID)와 기준값을 정리할 때 사용합니다. |
| [`orphan_detection_guide.md`](orphan_detection_guide.md) | 그래프에서 필요한 연결이 없는 노드를 분류하고 원인·처리 방법을 확인합니다. |

## 관련 문서를 둘 위치

- 특정 WG·Phase의 절차는 `docs/tsg/RAN/formal/RAN{N}/phase-{N}/`에 둡니다.
- 명세 작성·구현·문서 작성처럼 저장소 전반에 적용되는 절차는 [`common/process/`](../../../common/process/)에 둡니다.
