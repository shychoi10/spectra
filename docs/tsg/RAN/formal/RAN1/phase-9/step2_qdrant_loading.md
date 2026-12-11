# RAN1 Phase-9 Step-2: Qdrant 적재

`scripts/tsg/RAN/formal/RAN1/phase-9/qdrant/01_load_qdrant.py`가 `vectordb/parsed/tr/RAN1/{TR}/chunks.json`을 읽어 `ran1_tr_sections`에 적재한다. 입력은 청크 목록과 `{"chunks": [...]}` 형식을 모두 받으며 알 수 없는 형식은 예외로 막는다.

## 초기화와 오류 처리

입력 읽기, 청크 선택, 필수필드 검증을 클라이언트 생성과 컬렉션 변경 전에 수행한다. 입력 없음·빈 선택·초기화 오류·최종 컬렉션 조회 오류는 실패 종료다. `release-aware`는 별도 release 계획 폴더이므로 기본 적재기의 문서 목록에서 제외한다. 그 밖의 대상 폴더에 `chunks.json`이 없으면 `--recreate`는 컬렉션 변경 전에 중단한다.

기본 실행은 비어 있는 본문을 제외한 수용 청크가 있어야 시작한다. 생성한 클라이언트는 정상 종료·오류·중단 때 모두 닫고, 정리 중 추가 오류가 나더라도 먼저 발생한 오류를 보존한다.

임베딩은 컬렉션 선언의 로컬 인코더를 쓴다. 현재 로더 설정은 묶음 128, GPU 미세배치 4이며 입력 한도·토크나이저·쉼 정책은 공통 임베딩 레지스트리와 `gpu_duty`가 정한다. 반환 벡터 수가 입력 청크 수와 다르면 `zip`으로 누락시키지 않고 중단한다. 빈 본문 제외와 같은 ID 재개 정책은 유지한다.

## 옵션과 포인트 식별자

| 옵션 | 현재 동작 |
|---|---|
| `--resume` | 같은 청크 ID가 있으면 건너뛴다. 본문·payload가 바뀌었는지는 보지 않는다 |
| `--recreate` | 컬렉션을 교체한다. release 포인트도 삭제 대상이다 |
| `--chunk-type header\|body` | `chunkType`로 선택한다. TR 파서는 이 필드를 만들지 않아 선택 결과가 비어 실행이 실패한다 |

Point ID는 `chunkId`의 MD5 앞 16자리를 64비트 정수로 변환한다. payload에는 `chunkId`, `trSectionId`, `trNumber`, `sectionNumber`, `sectionTitle`, `level`, `parentTrSectionId`, `release`, `status`, `isAnnex`, `sourceFile`, `chunkIndex`, `totalChunks`, `tokenCount`, `text`가 들어간다. `parentTrSectionId`의 null은 빈 문자열로 넣는다. `tokenCount`는 파일의 저장된 값이며 적재기가 본문을 다시 세어 검증하지 않는다.

저장된 실측 기록은 전체 3,242점, 최신층 3,143점, release 층 99점이다. 파일 3,323개와의 ID·본문 차이 및 대조 범위는 [개요](README.md)의 실측표에 있다. 파일과 payload의 동등성은 ID·본문을 직접 대조해 판정한다.

## release 적재

`02_load_release_points.py`는 계획을 읽고 인코더를 초기화한 다음 Qdrant snapshot·인덱스·payload 갱신을 수행한다. 기본 갱신은 `releaseAware=true`를 제외하며 새 포인트에는 `isLatest=false`, `releaseAware=true`, `specReleases`를 붙인다. 인덱스 생성 오류는 호출자에게 전파된다. 저장된 게이트와 현재 계획의 차이는 [개요](README.md)에 있다.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-9/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-9/qdrant/02_load_release_points.py --resume
```

이 명령은 선택한 컬렉션의 데이터를 갱신한다.

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
