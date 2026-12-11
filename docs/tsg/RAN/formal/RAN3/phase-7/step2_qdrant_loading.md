# Step-2: TS 청크 임베딩과 Qdrant 적재

`vectordb/parsed/ts/RAN3/{specNumber}/chunks.json`을 `ran3_ts_sections`에 적재합니다. 모델·차원은 `scripts/common/common/embedding_registry.py`의 선언을 따릅니다. 로컬 인코더를 사용하며, 기본 적재 묶음은 128개·GPU 미세배치는 4개입니다. 실행 전에 사용 가능한 메모리와 다른 서비스의 사용량을 확인합니다.

## 입력과 payload

빈 입력·빈 `chunkType` 필터 결과는 DB 접근 전에 거절합니다. 배치의 본문·청크·임베딩 개수가 일치하는지 확인한 뒤 포인트를 만듭니다. 인코더·클라이언트 초기화, 임베딩, 처리 수지 검사, 마지막 컬렉션 조회에서 발생한 오류는 실행 실패로 처리합니다.

payload에는 `chunkId`·`sectionId`·`specNumber`·절 번호·제목·계층·본문·인코더 기준 `tokenCount`·`chunkIndex`·`totalChunks`를 저장합니다. `specNumber`·`sectionNumber`·`parentSectionId`·`sectionId`·`level`에 인덱스를 만듭니다. 기본 파서가 생성하지 않는 `isAnnex`는 payload와 인덱스에 추가하지 않습니다.

입력에 `chunkType`이 있으면 보존합니다. `--chunk-type header/body`는 해당 타입의 입력 선택과 부분 교체에 사용합니다. 정규 TS 파서는 이 필드를 생성하지 않으므로, 이 옵션은 해당 타입을 명시한 별도 입력이 있을 때 사용합니다.

## 재개와 release 적재

`--resume`은 point ID의 존재를 확인합니다. 같은 ID의 본문 변경은 별도 갱신 대상으로 선택합니다. Qdrant 전송은 공통 재시도 정책을 따르며, 임베딩 입력 한도와 배치 간 대기는 공통 인코더·`gpu_duty.py`에서 관리합니다.

`02_load_release_points.py`는 계획의 중복 `chunkId`·point ID 충돌을 확인하고 인코더를 준비한 뒤 DB에 접근합니다. snapshot을 만들고 최신층 payload 보완·과거 release 본문 적재를 수행합니다. 인덱스 생성 오류는 실행 실패로 전달합니다.

완료 시 최신층 수 보존·합계 일치·임베딩 실패 없음·처리 수지 일치·과거층 point ID와 계획의 일치를 확인합니다. 실행 리포트와 실제 컬렉션을 함께 대조합니다.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/02_load_release_points.py --resume
```

`--recreate`는 벡터 설정이 같으면 새 포인트 적재 성공 후 교체 범위의 이전 포인트를 정리합니다. 설정이 다르면 staging 컬렉션 적재 후 기존 이름으로 승격합니다. 여러 DB 작업을 하나로 되돌리는 기능은 제공하지 않으므로, 실행 전에 [백업](../../../../../common/process/internal_backup_guide.md)과 교체 범위를 확인합니다. 최신판 교체 후 release 적재를 다시 실행합니다.

다음 단계는 [검색 검증](step3_validation.md)입니다.
