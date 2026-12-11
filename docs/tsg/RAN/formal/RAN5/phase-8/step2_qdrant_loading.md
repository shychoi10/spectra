# RAN5 Phase-8 Step-2: Qdrant 적재

`qdrant/01_load_qdrant.py`가 `vectordb/parsed/cr/RAN5/ran5_cr_chunks.json`을 `ran5_cr_chunks`에 적재합니다. 모델·차원은 공통 임베딩 레지스트리의 컬렉션 선언을 사용합니다. 기본 묶음은 128개, GPU 미세배치는 4개이며 실행 전에 여유 메모리를 확인합니다.

## 입력과 검색 필드

입력·선택 타입·ID·본문을 검사한 뒤 인코더와 DB를 준비합니다. 읽기 실패·빈 입력·빈 선택 결과·임베딩 개수 불일치·인덱스 생성과 최종 조회 오류는 실행 실패로 처리합니다.

청크 필드와 본문을 payload에 보존하고, 타입·규격·TDoc·CR 번호·category·workItem·meeting·strategy·절 참조·조각·토큰 수에 검색 인덱스를 만듭니다. RAN5는 release와 sectionTitle도 인덱싱합니다. point ID는 `chunkId`의 MD5 앞 16자리로 만든 64비트 정수입니다.

## 재개와 교체

`--resume`은 기존 point ID를 건너뜁니다. 같은 ID의 본문 변경은 별도 교체가 필요합니다. `--chunk-type body`는 `body`와 `body_section`을 함께 선택하고 교체 범위도 두 타입으로 제한합니다.

`--recreate`는 같은 벡터 설정에서 새 적재를 확인한 뒤 이전 포인트를 정리합니다. 설정이 다르면 staging 컬렉션에서 준비 후 승격합니다. `--recreate`와 `--resume`을 함께 지정하면 재개 옵션을 사용하지 않습니다. 벡터 설정을 바꾸는 교체에는 타입별 부분 교체를 사용할 수 없습니다.

일반 upsert와 같은 컬렉션 교체에서는 이미 전송한 배치가 남을 수 있습니다. 승격도 삭제·재생성·복사로 진행하므로 먼저 [백업](../../../../../common/process/internal_backup_guide.md)을 준비합니다. 실패 시 리포트와 원래·staging 컬렉션 상태를 대조해 재개 범위를 정합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/qdrant/01_load_qdrant.py --resume
```

컬렉션은 해당 WG의 선언을 따릅니다. 다른 컬렉션을 사용하려면 해당 도구의 실제 CLI와 임베딩 프로필 지원을 확인합니다. 다음 단계는 [검색·KG 검증](step3_validation.md)입니다.
