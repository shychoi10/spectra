# RAN5 Phase-9 Step-2: Qdrant 적재

`qdrant/01_load_qdrant.py`가 최신판 청크를 `ran5_tr_sections`에 적재합니다. 공통 임베딩 레지스트리의 로컬 모델·차원·한도를 사용합니다. 기본 묶음은 128개, GPU 미세배치는 4개이며 실행 전에 여유 메모리를 확인합니다.

## 입력·payload

기본 적재기는 `release-aware` 하위 폴더를 제외합니다. 입력·필터 결과·ID·본문을 먼저 검사하고 비어 있거나 잘못된 입력은 DB 쓰기 전에 거절합니다. 인코더·클라이언트 초기화와 인덱스 생성, 임베딩 개수 불일치·최종 조회 오류는 실행 실패로 처리합니다.

청크의 본문·토큰 수·판본·절 계층을 payload에 저장합니다. RAN5의 절 식별 필드는 `sectionId`·`parentSectionId`입니다. RAN5는 TR·절·version·status, level·tokenCount·조각 번호, 표 포함 여부에도 인덱스를 만듭니다.

## 재개·교체·release

`--resume`은 기존 point ID만 확인해 건너뜁니다. 같은 ID의 본문 변경은 교체가 필요합니다. `--chunk-type`은 입력에 해당 필드가 있는 경우에 사용하며, 기본 TR 산출물에 필드가 없으면 선택 결과가 비어 실패합니다.

`--recreate`는 기존 과거 release 포인트도 정리합니다. 먼저 [백업](../../../../../common/process/internal_backup_guide.md)을 준비하고, 최신판 교체 후 release 계획 생성과 추가 적재를 다시 실행합니다. 벡터 설정이 다를 때의 staging 승격은 여러 DB 작업으로 진행되므로 실패 시 컬렉션 상태를 확인합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/qdrant/02_load_release_points.py --resume
```

추가 적재는 최신층에 `specReleases`를 보완하고, 과거 본문에 `releaseAware=true`·`isLatest=false`를 기록합니다. 최신층 payload 갱신에서 과거 release 포인트를 제외합니다. 입력 판본·청크 수와 적재 리포트를 대조한 뒤 [검색 검증](step3_validation.md)으로 진행합니다.
