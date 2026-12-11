# 기능별 문서

SPECTRA의 질의응답과 기능 기획 문서의 진입점입니다. 한 기능에서 쓰는 표준·케이스·평가·개선 기록은
그 기능 폴더 안에 함께 둡니다.

## 기능 안내

| 기능 | 폴더 | 하위 폴더 |
|---|---|---|
| 전문가 에이전트 질의응답 | [`answer/`](answer/README.md) | [`standards/`](answer/standards/) · [`reports/`](answer/reports/) · [`cases/`](answer/cases/) · `evaluation/` (개발 원본의 역사·참고 자료, 배포 제외: `docs/capability/answer/evaluation`) · [`flywheel/`](answer/flywheel/) |
| 기능 기획 | [`feature-planning/`](feature-planning/README.md) | [`steps/`](feature-planning/steps/) · `cases/` (개발 원본의 역사·참고 자료, 배포 제외: `docs/capability/feature-planning/cases`) · [`flywheel/`](feature-planning/flywheel/) |

## 여기에 두지 않는 문서

- TSG마다 내용이 달라지는 문서 → [`tsg/`](../tsg/)
- 특정 TSG에 속하지 않는 데이터 구축 절차 → [`tsg/build/`](../tsg/build/)
- 여러 작업에서 함께 쓰는 문서 → [`common/`](../common/)
- 외부 독자를 위한 산출물 → `publication/` (개발 원본의 역사·참고 자료, 배포 제외: `docs/publication`)

한 작업에서만 쓰는 문서는 그 작업에 둡니다. 폴더는 실제 파일을 만드는 작업이 시작될 때 만듭니다.
배치 기준은 [`directory_structure_guide.md`](../common/standards/directory_structure_guide.md),
허용된 기능·하위 종류는 [`axis.py`](../../scripts/common/common/axis.py)의 `FUNCTIONAL_AXES`·`KINDS_BY_PATH`를 따릅니다.
전체 문서 안내는 [`docs/README.md`](../README.md)에 있습니다.
