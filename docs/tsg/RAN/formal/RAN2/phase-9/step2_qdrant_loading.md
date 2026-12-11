# RAN2 Phase-9 Step-2: Qdrant 적재

`scripts/tsg/RAN/formal/RAN2/phase-9/qdrant/01_load_qdrant.py`가 `vectordb/parsed/tr/RAN2/{TR}/chunks.json`의 목록 또는 `{"chunks": [...]}` 형식을 읽는다. 컬렉션은 `ran2_tr_sections`다.

## 실행과 오류 처리

입력 읽기·선택·필수필드 검증을 클라이언트 생성과 컬렉션 변경 전에 수행한다. 입력 없음·빈 선택·초기화·최종 컬렉션 조회 오류는 실패 종료다. 임베딩 반환 수가 입력 청크 수와 다르면 중단한다.

묶음 128, GPU 미세배치 4를 쓰며 인코더와 입력 한도는 공통 임베딩 레지스트리, 쉼 정책은 `gpu_duty`가 정한다. 빈 본문 제외 정책은 유지한다.

| 옵션 | 현재 동작 |
|---|---|
| `--resume` | 같은 청크 ID를 건너뛰며 본문·payload 변경을 감지하지 않는다 |
| `--recreate` | 최신 입력으로 교체하며 기존 release 층도 정리한다. 완료 후 release 적재기를 다시 실행한다. 대상 폴더의 청크 파일이 없으면 변경 전에 막는다 |
| `--chunk-type header\|body` | TR 파서에 없는 `chunkType` 필드로 선택해 빈 선택으로 실패한다 |

최신 청크 로더는 `release-aware` 폴더를 입력에서 제외합니다. 그 밖의 대상 폴더에 청크 파일이 없으면 누락 입력으로 집계합니다. Point ID는 `chunkId`의 MD5 앞 16자리를 64비트 정수로 바꾼 값이다. payload는 절 ID·TR·제목·계층·release·status·Annex·원본 파일·조각 순번·저장된 토큰 수·본문을 담는다. 부모 ID의 null은 빈 문자열로 저장한다. 적재기가 본문을 다시 토큰화해 파일의 `tokenCount`를 검증하지 않는다.

이전 개발 환경에서는 전체 700점·최신층 692점·release 층 8점이 관측됐고, 당시 파일 청크 수는 696개였다. 현재 PC에서는 최신층과 release 층을 나누어 파일과 DB의 ID·본문·판본 정보를 직접 대조한다.

## release 적재

`02_load_release_points.py`는 계획과 인코더를 준비한 뒤 snapshot·인덱스·payload 변경을 수행한다. 기본 갱신은 `releaseAware=true`를 제외하며 새 포인트에는 `isLatest=false`, `releaseAware=true`, `specReleases`를 붙인다. 인덱스 생성 오류는 실행 실패로 전달됩니다. 재개는 ID 존재만 확인하므로 같은 ID의 본문 변경을 반영할 때는 해당 적재 범위를 다시 검토합니다. 기본 로더가 같은 포인트를 다시 쓰면 release 적재가 붙인 필드가 사라질 수 있다.

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-9/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN2/phase-9/qdrant/02_load_release_points.py --resume
```

위 명령은 Qdrant에 데이터를 쓰므로 대상 컬렉션·파싱 산출물·release 계획을 확인한 뒤 실행한다.

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
