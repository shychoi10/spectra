# RAN2 Phase-8 Step-2: Qdrant 적재

## 최신 측정과 확인 범위

최신 측정 수치와 확인 범위는 이 블록 및 연결한 근거를 기준으로 읽습니다. 아래 기존 본문의 수치와 ‘현재’ 또는 ‘일치’ 판정은 이전 입력과 실행의 기록으로 보존하며, 이 블록과 같은 상태를 뜻하지 않습니다.

저장된 청크는 53,377개입니다. 유형별 수는 body 47,421개, header 5,956개이며 TDoc 5,939개, 규격 28개, CR pack 602개입니다.

Qdrant CR point는 53,377개이며 source의 유형별 개수와 일치합니다. TS point는 4,817개입니다. Neo4j의 TDoc 또는 CR 노드 존재 확인은 5,939/5,939, 규격은 28/28, CR pack은 602/602입니다.

source 절 식별자 2,897개에서 TS exact는 1,555개, prefix only는 278개, neither는 1,064개입니다. 규격 접두사 기준 in scope는 1,970개, out of scope는 927개입니다.

링크 수치는 순차 조회 집계입니다. 같은 개수의 내용 변화, 노드 유일성, TDoc의 소속 관계 또는 vector parity를 증명하지 않으며, TS 범위는 규격 접두사 기준으로 release와 version 일치를 판정하지 않습니다.

근거: 5WG 청크·저장 토큰 집계의 RAN2 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`), DB와 절 연결 집계 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_links.json`).

`scripts/tsg/RAN/formal/RAN2/phase-8/qdrant/01_load_qdrant.py`는 `vectordb/parsed/cr/RAN2/ran2_cr_chunks.json`를 `ran2_cr_chunks`에 적재한다. 이전 입력의 측정에서 파일은 53,377개, 컬렉션은 53,373개로 수가 달랐다. ID와 본문 해시가 모두 일치했다는 비교는 두 쪽이 53,372개로 같던 앞 세대의 측정이며 해당 입력 세대로 다시 재지 않았다. [README](README.md)에 비교 근거를 적었다.

## 설정과 payload

인코더는 공용 `embedding_registry.py`의 컬렉션 선언을 따르는 로컬 bge-m3, 1,024차원이며 거리는 Cosine이다. 기본 적재 묶음은 128개, 미세배치는 4개다. 토큰 절단과 GPU 쉼은 공용 인코더·`gpu_duty`에서 처리한다. 이번에 속도·전체 적재 시간은 측정하지 않았다.

청크 필드를 그대로 payload에 복사하고 `text`도 저장한다. keyword 인덱스는 chunkType·specNumber·tdocNumber·crNumber·category·workItem·meeting·strategy·chunkSectionId·clausesAffected, integer 인덱스는 chunkIndex·totalChunks·tokenCount다.

점 ID는 chunkId의 MD5 앞 16자리를 64비트 정수로 바꾼 값이다. 같은 점 ID의 upsert는 기존 내용을 바꾼다. `--resume`은 ID 존재만 확인해 건너뛰므로 같은 ID의 변경 본문이나 Qdrant 전용 ID를 해결하는 옵션이 아니다. `--recreate`와 함께 주면 `--resume`은 무시된다.

## 실행 순서

입력·선택된 타입·ID·본문을 확인한 뒤 인코더·클라이언트·컬렉션을 준비한다. 입력 없음·읽기 실패·빈 입력·필터 결과 없음은 DB 준비 전에 실패한다. 초기화 실패, 임베딩 결과 개수 불일치, 최종 컬렉션 조회 실패도 성공으로 처리하지 않는다. 개별 None 임베딩은 실패 수로 남긴다. 전송 오류는 대기 예산 안에서 재시도한다.

실패 시 되돌림은 적재 방식에 따라 다르다. 일반 적재와 같은 컬렉션 교체(벡터 설정이 같을 때)는 이미 전송한 배치를 되돌리지 않는다. 같은 ID는 새 값으로 바뀌고, 이번에 올리지 못한 이전 세대의 점은 그대로 남는다. 옆 컬렉션 교체(벡터 설정이 다를 때)에서는 임베딩 실패가 있거나 올린 점이 0이면 `abandon_replace`가 옆 컬렉션을 지우고 원 컬렉션을 그대로 둔다. 적재 중 예외로 멈추면 `abandon_replace`를 부르지 않으므로 옆 컬렉션은 다음 옆 컬렉션 교체가 지울 때까지 남는다. 원 이름으로 옮기는 `promote_staging`은 옆 컬렉션의 점 수가 올린 수와 다르면 원 컬렉션을 건드리지 않고 멈춘다. 옮기기 시작하면 원 컬렉션을 지우고 같은 이름으로 곧바로 다시 만든 뒤 점을 복사하므로, 다시 만들거나 복사하는 도중 실패하면 원 이름에는 덜 채워진 새 컬렉션이 남거나(다시 만들기 전에 실패하면 이름이 비고) 완결된 새 세대는 옆 컬렉션에만 남는다. 복사 뒤 원 이름의 점 수가 옆 컬렉션과 다를 때도 옆 컬렉션을 남기고 멈춘다. 같은 컬렉션 교체에서 임베딩 실패가 있으면 `abandon_replace`가 할 일이 없어 이번에 올린 새 점은 남고, 이전 세대도 걷지 않은 채 적재기가 실패(exit 1)로 끝난다. 빈 본문의 제외와 성공 판정, 본문 변경 감지는 결정 큐에 있다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/qdrant/01_load_qdrant.py --resume
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/qdrant/01_load_qdrant.py --chunk-type header --recreate
```

명령은 Qdrant를 변경한다. `--recreate`는 기존 점을 먼저 지우지 않는다. 컬렉션이 없으면 만들어 바로 적재한다. 벡터 설정(차원 · 거리)이 같으면 같은 컬렉션에 새 세대를 upsert하고, 모든 배치가 임베딩 실패 없이 올라간 뒤 `prune_outside`가 이번 실행이 올리지 않은 점을 지운다. `--chunk-type header` 또는 `body`와 함께 주면 지우는 범위를 그 chunkType으로 좁힌다. 벡터 설정이 다르면 옆 컬렉션(`<컬렉션>__replace_staging`)에 적재하고 점 수를 확인한 뒤 원 이름으로 옮긴다(`promote_staging`). 이 경우 타입 지정 교체는 거부한다. 적재 도중 실패하면 이전 세대가 남는다(예외는 위 실패 처리). 이번 정리에서는 적재하지 않았다. 과거 중복 upsert를 근거로 데이터 손실이 없다고 단정하지 않는다.

[파싱](step1_cr_parsing.md), [검증](step3_validation.md), [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를 참조한다.


## 본문 경계와 문자 복원 측정

본문 경계와 문자 복원을 반영한 측정은 이 절과 연결된 근거를 기준으로 읽습니다. 앞선 측정 절은 각 근거 파일에 대응하는 입력 이력을 보존합니다.

검토한 변경 청크 12개와 기존 포인트 12개를 선택 적재했습니다. 실제 분류는 본문 갱신 12개, payload 갱신 0개이며, 실제 적재의 세 단계 종료코드는 모두 0입니다.

완료 후 CR 포인트 53,377개와 청크 53,377개를 대조했고 19개 검사를 통과했습니다. KG와 TS 연결의 직접 측정은 8개 검사를 통과했으며 절 식별자 2,897개 중 정확 연결 1,555개, 접두 연결 278개, 별도 연결 분류 1,064개를 기록했습니다.

> 주의: 선택 적재는 검토한 chunkId와 기존 point ID 집합을 고정하고 반영 직전에 같은 입력 세대와 분류를 확인합니다. 기존 적재기의 snapshot과 resume 절차를 사용하며 GPU는 공통 flock 아래에서 하나씩 실행합니다. DB 대조는 적재기 소유 payload와 payload로 복원한 임베딩 입력을 확인하는 범위입니다.

근거: 운영 청크 측정 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_measurement.json`), 본문 경계와 실제 반영 근거 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_repair.json`), KG와 절 연결 측정 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_links.json`), 검색 DB 대조 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_vdb.json`), rerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/cq_del_c1_rerank.json`), norerank CQ 결과 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN2/phase-8/cq_del_c1_norerank.json`).
