# RAN3 Phase-9 Step-2: Qdrant 적재

`scripts/tsg/RAN/formal/RAN3/phase-9/qdrant/01_load_qdrant.py`가 `vectordb/parsed/tr/RAN3/{TR}/chunks.json`의 목록 또는 `{"chunks": [...]}`를 읽어 `ran3_tr_sections`에 넣는다.

## 실행과 오류 처리

입력·청크 선택·필수필드를 클라이언트 생성과 컬렉션 변경 전에 검사한다. 입력 없음·빈 선택·초기화·최종 조회 오류는 실패 종료다. 임베딩 반환 수가 입력 청크 수와 다르면 중단한다. 빈 본문 제외 정책은 유지했다.

인코더·입력 한도는 공통 임베딩 레지스트리에서, 배치 간 대기는 `gpu_duty`에서 정합니다. 적재 묶음 128·GPU 미세배치 4이며 본문 `text`만 임베딩한다. 실행 전 여유 메모리와 다른 서비스의 사용량을 확인합니다.

| 옵션 | 현재 동작 |
|---|---|
| `--resume` | 같은 ID를 건너뛰며 본문·payload 변경을 감지하지 않는다 |
| `--recreate` | 컬렉션을 교체한다. 청크 파일이 없는 대상 폴더가 있으면 변경 전에 막는다 |
| `--chunk-type header\|body` | TR 파서에 없는 `chunkType`로 선택해 빈 선택으로 실패한다 |

Point ID는 `chunkId`의 MD5 앞 16자리를 64비트 정수로 바꾼 값이다. payload는 절·TR·제목·계층·release·status·Annex·원본 파일·조각 순번·저장된 토큰 수·본문이다. 부모 ID의 null은 빈 문자열로 저장한다. 적재기가 파일의 토큰 수를 다시 검증하지 않는다.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-9/qdrant/01_load_qdrant.py --resume
```

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
