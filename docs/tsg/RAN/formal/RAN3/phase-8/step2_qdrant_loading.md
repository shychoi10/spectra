# RAN3 Phase-8 Step-2: Qdrant 적재

`qdrant/01_load_qdrant.py`가 `vectordb/parsed/cr/RAN3/ran3_cr_chunks.json`을 `ran3_cr_chunks`에 적재합니다. 모델·차원은 공통 `embedding_registry.py`의 컬렉션 선언을 따릅니다. 기본 묶음은 128개·GPU 미세배치는 4개이며 실행 전에 여유 메모리를 확인합니다.

## 입력과 payload

입력·선택 타입·ID·본문을 검사한 뒤 인코더·클라이언트·컬렉션을 준비합니다. 읽기 실패·빈 입력·빈 필터 결과와 초기화·임베딩 개수 불일치·최종 조회 오류는 실행 실패로 처리합니다.

청크 필드와 `text`를 payload에 저장합니다. `chunkType`·규격·TDoc·CR 번호·category·workItem·meeting·strategy·절 참조와 조각·토큰 수에 검색용 인덱스를 만듭니다. point ID는 `chunkId`의 MD5 앞 16자리를 사용한 64비트 정수입니다.

## 재개와 교체

| 옵션 | 동작 |
|---|---|
| `--resume` | 기존 point ID를 건너뜀. 같은 ID의 본문 변경은 별도 갱신 필요 |
| `--recreate` | 새 적재를 확인한 뒤 이전 포인트 정리. 벡터 설정이 다르면 staging 컬렉션에서 준비 후 승격 |
| `--chunk-type header` 또는 `body` | 해당 타입만 선택. 같은 벡터 설정의 교체는 삭제 범위도 해당 타입으로 제한 |

`--recreate`와 `--resume`을 함께 주면 재개 옵션을 사용하지 않습니다. 벡터 설정을 바꾸는 교체에는 타입별 부분 교체를 사용할 수 없습니다.

일반 upsert와 같은 컬렉션의 교체에서는 이미 전송한 배치가 남습니다. staging 승격도 삭제·재생성·복사로 이루어지는 여러 작업이므로, 중간 실패 후 자동으로 이전 DB 전체가 복원되는 동작은 아닙니다. 먼저 [백업](../../../../../common/process/internal_backup_guide.md)을 확인하고, 실패 시 리포트와 원래·staging 컬렉션의 상태를 대조한 뒤 재개 범위를 정합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN3/phase-8/qdrant/01_load_qdrant.py --resume
```

범위를 정해 교체할 때만 `--recreate`를 사용합니다. 완료 후 [검색·KG 검증](step3_validation.md)으로 진행합니다.
