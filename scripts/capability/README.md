# scripts/capability/ — 기능별 코드

**이 폴더에는 SPECTRA 가 사용자에게 제공하는 기능 하나에 속한 코드를 둔다.** 판단 기준은
[`../common/common/axis.py`](../common/common/axis.py) 의 `FUNCTIONAL_AXES` 에 있고, 이 폴더의 기준은
**"그 기능 하나에만 쓰이는가"** 다. `docs/` · `logs/` 의 같은 이름 폴더와 같은 구조를 쓰며, 그 규칙은
여기 다시 적지 않는다(두 곳에 적으면 서로 달라진다).

## 지금 있는 것

| 기능 | 폴더 | 들어 있는 코드 |
|---|---|---|
| B — 질의응답 | [`answer/`](answer/) | 답변 파이프라인(`answer_pipeline/`) · 보고서 생성(`reports/`) |
| C — feature 기획 | [`feature-planning/`](feature-planning/) | 기획 파이프라인 모듈 · 검사 · 반증 시험 |

**폴더는 그 안에 둘 코드가 생길 때 만든다.** 목록의 기준은 실제 폴더이고 `ls -1 scripts/capability` 로
확인한다(개수를 여기 적지 않는다).

## 여기 두지 않는 것

TSG 코퍼스에 따라 달라지는 도구는 [`../tsg/`](../tsg/), 두 가지 이상의 작업이 함께 쓰는 도구와 검사는
[`../common/`](../common/), 저장소 밖 독자를 위한 산출물을 만드는 도구는 `../publication/` (개발 원본의 역사·참고 자료, 배포 제외: `scripts/publication`)
에 둔다. 판단 기준과 전체 구조는 `docs/common/standards/directory_structure_guide.md` 에 있다.
