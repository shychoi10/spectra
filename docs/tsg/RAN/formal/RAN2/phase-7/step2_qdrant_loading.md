# Step-2: TS 청크 임베딩과 Qdrant 적재

`vectordb/parsed/ts/RAN2/{specNumber}/chunks.json`을 `ran2_ts_sections`에 적재한다. 모델·차원은 `scripts/common/common/embedding_registry.py`의 컬렉션 선언을 따른다. 로컬 인코더만 허용하며 적재 기본 묶음은 128, GPU 미세배치는 4다.

## 입력과 오류 처리

기본 적재기는 입력을 읽고 chunkType 필터를 적용한 뒤 클라이언트·컬렉션을 준비한다. 빈 입력·빈 필터 결과는 DB 접근 전에 종료 코드 1을 반환한다. 인코더·클라이언트 초기화 실패, 임베딩 실패, 처리 수지 불일치, 마지막 컬렉션 정보 조회 실패도 종료 코드 1에 반영한다.

배치의 본문 수·청크 수·임베딩 결과 수를 검사한 뒤 포인트를 만듭니다. 결과 배열 길이가 다르면 upsert 전에 실패합니다.

`--resume`은 point ID가 있는지만 확인한다. 본문 변경을 비교하지 않으므로 현재의 같은 ID 본문 불일치를 갱신하지 않는다. Qdrant 전송 오류는 공용 120초 누적 대기 한도 안에서 재시도한다.

## 본문·payload

`embed_local`이 인코더 토크나이저로 입력 한도를 확인·절단한다. 배치 사이의 쉼은 공용 `gpu_duty.py`가 담당한다. payload에는 chunkId·sectionId·specNumber·절 번호·제목·계층·본문·인코더 기준 tokenCount·chunkIndex·totalChunks를 저장한다.

인덱스는 specNumber·sectionNumber·parentSectionId·sectionId·level에 만든다. isAnnex는 payload에도 인덱스에도 없다. 입력에 `chunkType`이 있으면 같은 값을 payload에 보존한다. `--chunk-type header/body`는 입력 선택과 해당 타입의 부분 삭제에 쓴다. 현재 TS 파서는 이 필드를 만들지 않아 정규 산출물의 header/body 선택은 비고 실행이 실패한다. 명시 타입 입력의 저장과 다음 부분 교체는 격리 합성 조건에서 확인했으며, 기존 저장 포인트에 타입을 보강한 것은 아니다. Point ID는 chunkId의 MD5 앞 16자리에서 만든 64비트 정수다.

## release별 추가 적재

`02_load_release_points.py`는 계획 중복 chunkId·point ID 충돌을 검사하고, 인코더를 초기화한 뒤 DB에 접근한다. 기본 snapshot을 만든 다음 최신층 payload를 보완하고 과거 release 청크를 추가한다. 임베딩 결과 길이가 배치와 다르면 upsert 전에 실패한다. 적재 리포트에서 최신층 수 보존·합계 일치·임베딩 오류·처리 수지·과거층 ID와 계획의 일치를 확인합니다.

인덱스 생성 오류는 실행 실패로 전달됩니다. 실패 원인을 해결한 뒤 같은 범위를 다시 실행하고 결과를 확인합니다.

자신의 파싱 계획과 적재 리포트를 대조해 최신판과 과거 release의 범위를 확인합니다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/01_load_qdrant.py
python3 scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/02_load_release_points.py --resume
```

`--recreate`는 벡터 설정이 같으면 새 포인트 적재가 성공한 뒤 교체 범위의 이전 포인트를 정리합니다. 설정이 다르면 별도 staging 컬렉션에 적재한 뒤 기존 이름으로 승격합니다. 승격 과정의 삭제·복사는 여러 작업으로 진행되므로 전체 교체의 자동 롤백을 보장하지 않습니다. 실행 전 백업과 교체 범위를 확인합니다. 위 명령은 DB에 쓰므로 대상 컬렉션과 자원 상태를 확인한 뒤 실행합니다.

## 관련 문서

- [README](README.md)
- [파싱](step1_ts_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
