# Step-2: TS 청크 임베딩과 Qdrant 적재

`vectordb/parsed/ts/RAN1/{specNumber}/chunks.json`을 읽어 `ran1_ts_sections`에 적재한다. 모델·차원은 `scripts/common/common/embedding_registry.py`의 컬렉션 선언을 따른다. 로컬 인코더만 허용하며 적재 기본 묶음은 128, GPU 미세배치는 4다.

## 입력 확인과 실패 처리

기본 적재기는 청크를 읽고 chunkType 필터와 신원 검사를 적용한 뒤 클라이언트와 컬렉션을 준비한다. 입력·필터 결과가 비거나 임베딩할 본문이 하나도 없으면 DB에 접근하기 전에 종료 코드 1을 반환한다. 교체 입력은 모든 청크에 본문이 있어야 한다. 인코더·클라이언트 초기화 실패, 임베딩 누락, 입력·처리 청크 수 불일치, 마지막 컬렉션 정보 조회 실패도 실패 종료에 반영된다. 실행이 끝나거나 예외·중단이 발생하면 이번 실행의 Qdrant 클라이언트를 닫는다.

배치의 본문 수·청크 수·임베딩 결과 수를 확인한 뒤 PointStruct를 만든다. 수가 일치할 때 포인트를 구성한다. 본문 수용·오류와 중단 시 정리·재시도는 기존 `test_selected_plan_contracts.py`의 오프라인 회귀에서 실제 적재 함수를 호출해 확인한다. DB와 인코더 경계는 모의 객체를 사용하며, 실제 적재는 별도로 실행한다.

`--resume`은 chunkId에서 만든 point ID가 이미 있는지 조회한다. 기존 점의 본문·payload는 비교하지 않으므로 같은 ID의 본문 변경은 건너뛴다. Qdrant 전송 오류는 공용으로 정한 120초 누적 대기 한도 안에서 재시도한다.

## 청크 본문과 payload

`embed_local`은 인코더 자신의 토크나이저로 입력 한도를 확인·절단한다. 적재 배치 사이의 쉼은 `scripts/common/common/gpu_duty.py`가 담당한다.

| 필드 | 설명 |
|------|------|
| chunkId / sectionId | 청크와 절 식별자 |
| specNumber / sectionNumber / sectionTitle | TS 번호·절 번호·제목 |
| level / parentSectionId | 절 계층 |
| chunkIndex / totalChunks | 절 안의 청크 순서와 수 |
| text | 청크 본문 |
| tokenCount | 저장할 text를 공용 count_tokens로 다시 센 토큰 수 |

인덱스는 specNumber·sectionNumber·parentSectionId·sectionId·level에 생성한다. isAnnex는 payload에도 인덱스에도 없다. 입력에 `chunkType`이 있으면 같은 값을 payload에 보존한다. `--chunk-type header/body`는 입력 선택과 해당 타입의 부분 삭제에 쓴다. 현재 TS 파서는 이 필드를 만들지 않아 정규 산출물에서는 header/body 선택 결과가 비어 실행이 실패한다. 명시 타입 입력의 저장과 다음 부분 교체는 격리 합성 조건에서 확인했으며, 기존 저장 포인트에 타입을 보강한 것은 아니다.

Point ID는 chunkId의 MD5 앞 16자리에서 만든 64비트 정수다. `sectionId`가 Phase-3 release-aware 절 ID와 다르다는 점은 [README](README.md)에 있다.

## release별 추가 적재

`02_load_release_points.py`는 계획의 중복 chunkId·point ID 충돌을 검사하고, 인코더를 초기화한 뒤 DB에 접근한다. 기본적으로 snapshot을 만들고 최신층 payload를 보완한 뒤 과거 release 청크를 추가한다. 기존 releaseAware 포인트가 최신판 payload 갱신에 섞이지 않도록 필터로 제외한다. 임베딩 결과 길이가 배치와 다르면 upsert 전에 실패한다.

현재 코드의 게이트는 최신층 수 유지, 합계 일치, 임베딩 실패 없음, 입력·성공·실패·제외 건수의 합 일치, releaseAware 포인트 수와 계획의 서로 다른 point ID 수 일치다. 리포트는 `logs/common/RAN1/release-aware-migration/vdb_report.json`에 쓴다. 인덱스 생성이 실패하면 예외를 전달해 실행을 중단한다.

## 저장된 비교 기록

기록 당시 읽기 비교에서 디스크 최신판은 1,169청크, Qdrant 최신판은 994포인트였다. 추가 계획은 1,363청크, 과거 release 포인트는 1,057개였다. 동기화 여부는 선택한 입력의 ID·본문·payload와 적재 결과를 함께 대조해 판정한다. 상세 비교는 [README](README.md)에 있다.

처음 적재의 940포인트·약 2분이라는 옛 문서 수치는 현행 상태가 아니며, 확인 가능한 실행 리포트 없이 현재 실측으로 재사용하지 않는다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/02_load_release_points.py --resume
```

기본 적재기의 `--recreate`는 새 세대로 교체한다. 벡터 설정이 같으면 같은 컬렉션에 새 포인트를 올리고, 성공한 뒤 이번 입력 범위 밖의 기존 포인트를 정리한다. 설정이 다르면 임시 컬렉션에 적재한 뒤 원 이름으로 옮긴다. `--chunk-type header/body` 교체는 해당 타입을 범위로 삼으며, 벡터 설정이 달라진 경우에는 전체 교체가 필요하다. 적재 도중 실패한 같은 설정의 실행에서 이미 upsert한 포인트는 남을 수 있다. 위 명령은 DB에 쓰며, 이번 정리에서는 실행하지 않았다.

## 관련 문서

- [README](README.md)
- [파싱](step1_ts_parsing.md)
- [검증](step3_validation.md)
