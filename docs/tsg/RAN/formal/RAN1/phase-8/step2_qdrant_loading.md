# RAN1 Phase-8 Step-2: Qdrant 적재

## 저장된 측정과 확인 범위

다음 수치는 연결한 기록의 입력·실행 시점에 측정한 값입니다. 그 아래의 이전 세대 비교는 별도 측정으로 구분합니다. 새 적재에서는 같은 입력·컬렉션을 대상으로 비교합니다.

저장된 청크는 12,506개입니다. 유형별 수는 body 10,379개, header 2,127개이며 TDoc 2,120개, 규격 22개, CR pack 522개입니다.

Qdrant CR point는 12,506개이며 source의 유형별 개수와 일치합니다. TS point는 2,548개입니다. Neo4j의 TDoc 또는 CR 노드 존재 확인은 2,120/2,120, 규격은 22/22, CR pack은 522/522입니다.

source 절 식별자 1,013개에서 TS exact는 683개, prefix only는 50개, neither는 280개입니다. 규격 접두사 기준 in scope는 763개, out of scope는 250개입니다.

링크 수치는 순차 조회 집계입니다. 같은 개수의 내용 변화, 노드 유일성, TDoc의 소속 관계 또는 vector parity를 증명하지 않으며, TS 범위는 규격 접두사 기준으로 release와 version 일치를 판정하지 않습니다.

근거: 5WG 청크·저장 토큰 집계의 RAN1 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`), DB와 절 연결 집계 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN1/phase-8/p8_links.json`).

`qdrant/01_load_qdrant.py`는 `vectordb/parsed/cr/RAN1/ran1_cr_chunks.json`의 청크를 읽어 `ran1_cr_chunks`에 적재한다. 이전 세대 비교에서는 파일 12,506개, 컬렉션 12,513개였다. ID·본문 해시의 일치는 두 쪽 수가 같던 그 앞 세대에서 측정했다. 자세한 ID·본문 비교는 [README](README.md)에 있다.

## 임베딩과 점 ID

인코더는 `scripts/common/common/embedding_registry.py`의 컬렉션 선언을 따른다. 현재 선언은 로컬 `BAAI/bge-m3`, 1,024차원이며 거리는 Cosine이다. 로컬 기본 적재 묶음은 128개, 인코딩 미세배치는 4개다. 입력 한도와 절단은 공용 인코더가 적용한다. GPU 쉼은 `common.gpu_duty.rested`가 담당한다.

점 ID는 `int(hashlib.md5(chunkId.encode()).hexdigest()[:16], 16)`이다. RAN1 청크 ID에는 Spec 번호가 들어간다. 같은 ID를 다시 적재하면 기존 점의 벡터와 payload가 바뀐다.

`--resume`은 점 ID가 존재하면 건너뛴다. 본문이 바뀐 동일 ID를 찾아 갱신하는 옵션이 아니다. 동일 ID의 본문 불일치를 이 옵션으로 해결할 수 없다. `--recreate`와 함께 주면 `--resume`은 무시된다. 같은 수였던 앞 세대의 ID·본문 대조에서는 불일치 0개를 기록했다.

## 적재 순서와 실패 처리

1. 입력 파일을 읽어 선택된 타입의 청크 수와 ID·본문을 확인한다.
2. 인코더와 Qdrant 클라이언트를 초기화한다.
3. 컬렉션과 payload 인덱스를 준비한다. `--recreate`이면 이 준비를 첫 배치의 임베딩이 끝난 뒤, 첫 upsert 직전으로 미룬다(`_replace_before_first_upsert`).
4. 청크를 배치로 임베딩하고 적재한다. `--recreate`이면 끝까지 올린 뒤 이전 세대를 걷거나 옮긴다(아래 실행 절).
5. 최종 컬렉션 정보를 조회하고 결과를 출력한다.

입력 없음·읽기 실패·빈 입력·필터 결과 없음·선택한 본문의 전부 공백은 DB 준비 전에 실패한다. 초기화 실패, 임베딩 결과 개수 불일치, 마지막 컬렉션 조회 실패도 성공으로 처리하지 않는다. 개별 `None` 임베딩은 실패 수에 포함한다. 전송 오류는 정해진 대기 예산 안에서 재시도한다.

실패 시 되돌림은 적재 방식에 따라 다르다. 일반 적재와 같은 컬렉션 교체(벡터 설정이 같을 때)는 이미 전송한 배치를 되돌리지 않는다. 같은 ID는 새 값으로 바뀌고, 이번에 올리지 못한 이전 세대의 점은 그대로 남는다. 옆 컬렉션 교체(벡터 설정이 다를 때)에서는 임베딩 실패가 있거나 올린 점이 0이면 `abandon_replace`가 옆 컬렉션을 지우고 원 컬렉션을 그대로 둔다. 적재 중 예외(`SystemExit`·`KeyboardInterrupt` 포함)에는 이번 실행의 `abandon_replace`를 호출하고 원래 예외를 보존한다. 이미 승격을 시작한 옆 컬렉션은 새 세대 복구용으로 보존한다. 원 이름으로 옮기는 `promote_staging`은 옆 컬렉션의 점 수가 올린 수와 다르면 원 컬렉션을 건드리지 않고 멈춘다. 옮기기 시작하면 원 컬렉션을 지우고 같은 이름으로 곧바로 다시 만든 뒤 점을 복사하므로, 다시 만들거나 복사하는 도중 실패하면 원 이름에는 덜 채워진 새 컬렉션이 남거나(다시 만들기 전에 실패하면 이름이 비고) 완결된 새 세대는 옆 컬렉션에만 남는다. 복사 뒤 원 이름의 점 수가 옆 컬렉션과 다를 때도 옆 컬렉션을 남기고 멈춘다. 같은 컬렉션 교체에서 임베딩 실패가 있으면 `abandon_replace`가 할 일이 없어 이번에 올린 새 점은 남고, 이전 세대도 걷지 않은 채 적재기가 실패(exit 1)로 끝난다. 선택한 본문이 모두 공백이면 초기화 전에 실패하고, 혼합 입력의 빈 본문은 제외 수로 집계한다. `--resume`의 동일 ID 본문 비교 범위는 위 설명을 따른다. 생성한 Qdrant 클라이언트는 정상·오류·중단 경로에서 닫으며, 종료 오류와 적재 오류가 함께 발생하면 적재 오류를 보존한다.

## Payload

청크 필드를 그대로 payload에 복사하며 `text`도 포함한다. header/body, TDoc·Spec·CR 번호, category·workItem·meeting, strategy·절 ID, chunkIndex·totalChunks·tokenCount를 사용한다.

keyword 인덱스는 `chunkType`, `specNumber`, `tdocNumber`, `crNumber`, `category`, `workItem`, `meeting`, `strategy`, `chunkSectionId`, `clausesAffected`에 만든다. integer 인덱스는 `chunkIndex`, `totalChunks`, `tokenCount`에 만든다.

## 실행

아래 명령은 Qdrant를 변경한다. 현재 비교값을 확인한 뒤 해당 적재 작업에서 사용한다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN1/phase-8/qdrant/01_load_qdrant.py --resume
python3 -B scripts/tsg/RAN/formal/RAN1/phase-8/qdrant/01_load_qdrant.py --chunk-type header --recreate
```

`--recreate`는 기존 점을 먼저 지우지 않는다. 컬렉션이 없으면 만들어 바로 적재한다. 벡터 설정(차원 · 거리)이 같으면 같은 컬렉션에 새 세대를 upsert하고, 모든 배치가 임베딩 실패 없이 올라간 뒤 `prune_outside`가 이번 실행이 올리지 않은 점을 지운다. `--chunk-type header` 또는 `body`와 함께 주면 지우는 범위를 그 chunkType으로 좁힌다. 벡터 설정이 다르면 옆 컬렉션(`<컬렉션>__replace_staging`)에 적재하고 점 수를 확인한 뒤 원 이름으로 옮긴다(`promote_staging`). 이 경우 타입 지정 교체는 거부한다. 적재 도중 실패하면 이전 세대가 남는다(예외는 위 실패 처리). 이전 적재 시간과 속도는 현재 파일에 대한 측정으로 쓰지 않는다.

[파싱](step1_cr_parsing.md), [검증](step3_validation.md), [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를 참조한다.
