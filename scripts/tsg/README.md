# scripts/tsg/ — TSG 별 스크립트의 최상위 폴더

TSG별 스크립트를 모은 폴더입니다. 코퍼스 종류와 WG의 배치 순서는 아래 공통 레지스트리를 따릅니다.

폴더 단계의 순서는 `scripts/common/common/axis.py`의 `TREE_LAYOUT`에서 관리합니다.
코드에서 경로를 만들 때는 `axis.tree_path()`를 사용하고, 배치 규칙은 `check_tsg_axis_adoption.py`로 검사합니다.

## 현재 구성

| TSG | 코퍼스 종류 |
|---|---|
| `RAN/` | `formal/` · `email/` · `domain-vocab/` |

`formal/`과 `email/`에는 WG별 도구가 있고, `domain-vocab/`에는 RAN 전체에서 공유하는 도구가 있습니다. 공유 도구도 WG별 사전·매핑 입력을 구별해서 읽습니다. 실제 경로는 `axis.tree_path()`로 구합니다.

정형 파이프라인의 공유 모듈·운영 도구·회귀 시험은
[RAN formal 공용 도구 안내](RAN/formal/common/README.md)에서 역할별로 찾을 수 있습니다.

**폴더는 그 안에 넣을 스크립트가 생길 때 만듭니다.** 아직 작업하지 않은 TSG 의 빈 폴더를 미리 만들지
않습니다. 그래서 위 표는 계획이 아니라 지금 실제로 있는 폴더이고, 최신 목록은 `ls -1 scripts/tsg` 로
확인합니다.

## 여기에 두지 않는 것

특정 TSG 에 속하지 않는 것은 모두 다른 곳에 둡니다. 여러 곳에서 함께 쓰는 도구는
`scripts/common/` 에, TSG 와 관계없는 기능(capability)과 저장소 밖 독자를 위한 산출물은 `scripts/` 바로 아래의
해당 폴더에 둡니다. 어디에 둘지 판단하는 기준과 전체 폴더 구조는
`docs/common/standards/directory_structure_guide.md` 에 있습니다.
