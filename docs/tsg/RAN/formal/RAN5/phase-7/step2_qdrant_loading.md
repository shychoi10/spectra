# RAN5 Phase-7 Step-2: Qdrant 적재

`qdrant/01_load_qdrant.py`가 규격별 `chunks.json`을 `ran5_ts_sections`에 적재합니다. 모델·차원은 공통 `embedding_registry.py`의 컬렉션 선언을 따릅니다. 기본 적재 묶음은 128개, GPU 미세배치는 4개이며 실행 전에 여유 메모리를 확인합니다.

## 입력과 payload

입력·선택 타입·ID·본문을 검사한 뒤 인코더와 DB를 준비합니다. 빈 입력·빈 선택 결과, 임베딩 개수 불일치, 인덱스 생성과 최종 조회 오류는 실행 실패로 처리합니다.

payload에는 규격·절 번호·제목·계층·본문·인코더로 다시 센 `tokenCount`·조각 번호를 기록합니다. `specNumber`·`sectionNumber`·`parentSectionId`·`sectionId`에는 keyword, `level`에는 integer 인덱스를 만듭니다. `hasTables`·`hasFigures`·`isAnnex`는 입력 청크의 필수 값입니다. `isAnnex`에는 boolean 인덱스도 만듭니다.

`--chunk-type header/body`는 명시 타입이 있는 입력을 선택할 때 사용합니다. 일반 TS 파서는 해당 타입을 만들지 않으므로 기본 산출물에는 이 필터를 생략합니다.

## 최신판 교체와 과거 release

`--resume`은 기존 point ID를 건너뜁니다. 같은 ID의 본문 변경에는 교체가 필요합니다. `--recreate`는 같은 벡터 설정에서 새 포인트를 적재한 뒤 교체 범위의 이전 포인트를 정리합니다. 설정이 다르면 staging 컬렉션에서 준비한 뒤 기존 이름으로 승격합니다. 승격은 여러 DB 작업이므로 실행 전에 [백업](../../../../../common/process/internal_backup_guide.md)과 교체 범위를 확인합니다.

기본 적재 뒤 `02_load_release_points.py`로 최신층의 release 정보를 보완하고 과거 본문을 추가합니다. 계획의 ID 중복·충돌과 임베딩 수를 검사하고, 최신층 보존·처리 수지·과거층 ID와 계획의 일치를 리포트로 확인합니다. 인덱스 생성 오류도 실행 실패로 전달합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/qdrant/02_load_release_points.py --resume
```

최신판을 교체하면 release 계획 생성과 추가 적재도 다시 확인합니다. 다음 단계는 [검색 검증](step3_validation.md)입니다.
