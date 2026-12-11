# RAN4 Phase-6 Step-2: 메타데이터와 Qdrant 적재

파싱한 TDoc에 KG 메타데이터를 보완하고 로컬 인코더로 임베딩해 `ran4_tdoc_chunks`에 적재합니다. 모델·고정 revision·차원·입력 한도는 임베딩 레지스트리의 컬렉션 선언을 따릅니다.

## KG와 로컬 모델

`metadata/01_enrich_metadata.py --wg RAN4`는 해당 WG 레지스트리의 Neo4j 주소를 사용합니다. 파서의 `MetadataResolver`는 명시 URI·환경변수·레지스트리 순서로 주소를 선택하되, 선택 WG의 등록 포트와 다르면 연결 전에 거절합니다. 사용자 지정 호스트와 TLS scheme은 해당 주소 검사에 따라 사용할 수 있습니다.

기본 적재 묶음은 128개, GPU 미세배치는 4개입니다. 실행 전에 여유 메모리와 필요한 서비스만 떠 있는지 확인합니다. 입력 한도와 실제 절단 수는 적재기의 출력에서 확인하며, `gpu_duty.py`의 배치 사이 대기는 임베딩 내용과 별도로 자원 사용을 조절합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/metadata/01_enrich_metadata.py --wg RAN4
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/qdrant/02_load_qdrant.py --wg RAN4 --collection ran4_tdoc_chunks
```

처음 구축하는 범위와 기존 컬렉션의 교체는 구분합니다. 교체 옵션을 쓰기 전에는 [백업](../../../../../common/process/internal_backup_guide.md)과 영향을 받는 범위를 확인합니다. 메타데이터만 보완할 때에는 벡터를 유지하는 `qdrant/03_update_metadata.py --wg RAN4`를 사용하고, KG에 채울 값이 있는지 먼저 확인합니다.

## TDoc 선택 적재와 재청킹 결과 비교

`--tdocs`는 폴더의 TDoc 번호로 먼저 선택하므로 비대상 JSON은 열지 않는다. 같은 번호가 여러 회의에 있으면 기존 소유 회의 선택 규칙을 적용한다. 요청 문서의 JSON이 손상되었거나 문서·산출 파일이 없으면 DB 쓰기 전에 실패한다. 선택 입력의 청크가 없거나 본문이 전부 공백이면 모델·DB 객체를 만들기 전에 실패한다. 유효한 본문을 읽었으나 선언된 소유 회의 규칙에 따라 전부 제외된 경우는 정상적인 건너뛰기로 구분한다.

선택 적재는 같은 ID를 upsert한다. 재청킹으로 없어진 청크의 이전 포인트는 남으므로 새 시험 컬렉션에서 결과를 먼저 비교한다. `--tdocs`는 `--recreate`, `--resume`, `--meetings`, `--chunk-type`과 별도로 사용한다.

[임베딩 등록 안내](../../../../../common/process/internal_embedding_guide.md#3-추가-모델과-컬렉션-등록)에 따라 새 인코더 키와 `ran4_tdoc_trial_chunks`를 등록한 프로필을 먼저 준비한다. 같은 모델로 청킹만 비교할 때에는 현재 모델의 이름·고정 commit·차원·토큰 한도를 새 키에 동일하게 선언한다. 아래 프로필 경로와 TDoc 번호를 실제 준비한 값으로 바꾸고, 시험 컬렉션 이름이 Qdrant에서 사용 중이지 않은지 확인한다. `PY`는 설치한 Python의 절대 경로를 사용한다.

```bash
SPECTRA_EMBEDDING_CONFIG="$PWD/logs/common/embeddings/tdoc-trial-profile.json" \
  "$PY" -B scripts/tsg/RAN/formal/RAN4/phase-6/qdrant/02_load_qdrant.py \
  --collection ran4_tdoc_trial_chunks --tdocs R4-2500001
```

시험 컬렉션의 청크 ID·본문·검색 결과·KG 연결을 대조한다. 한 문서만 넣은 컬렉션은 그 문서의 비교용이다. 검색 경로를 전환하려면 필요한 자료 범위를 모두 적재하고 검증한 뒤 기존 컬렉션과 설정을 보관한 상태에서 변경한다. 이 명령은 기존 컬렉션의 이전 포인트를 삭제하거나 검색 경로를 자동 전환하지 않는다.

## 인프라

| 서비스 | 포트 | 컨테이너 | 스토리지 |
|--------|------|---------|---------|
| Qdrant | 6333 | qdrant | Docker named volume (선언 = `scripts/common/infra/qdrant/docker-compose.yml`) |
| Neo4j RAN4 | 7690 (bolt), 7477 (http) | neo4j-tdoc-ran4 | 기존 영구 경로 |
