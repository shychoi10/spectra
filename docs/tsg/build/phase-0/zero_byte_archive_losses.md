# 0-byte TDoc ZIP — 원본 아카이브의 빈 파일 조사

## 진단 결과

5 WG TDoc archive **고유 TDoc 60건**이 0-byte. 조사는 `data/` 축 재편 이전의 2-tier 배치(WG별 회의 디렉토리 아래 원본 ZIP)에서 했고,
재편 뒤 현재 자리는 `data/corpus/tsg/RAN/formal/{meetings,change-requests}/RAN{N}/source/**/*.zip` 다. 공식 FTP는 60건 전부를 재시도했고, Wayback Machine은 5건을 표본 조회했다. 아래는 기존 조사 기록이며, 조회 일시는 이 문서에 남아 있지 않다.

### 1차 시도: 3GPP 공식 FTP 직접 재다운로드 (aria2c × 60)

- 5 WG URL prefix 매핑 (`WG1_RL1`/`WG2_RL2`/`WG3_Iu`/`WG4_Radio`/`WG5_Test_ex-T1`) 정확
- aria2c 모두 OK 반환, 하지만 모든 다운 후에도 0-byte
- HTTP 응답 검증: `HTTP/1.1 200 OK` + `Content-Length: 0` + `last-modified: 2022-08-28`
- 당시 공식 서버의 응답 본문은 0-byte였고, 응답의 `last-modified`는 2022년이었다. 이 헤더는 조회 당시 빈 파일의 상태를 설명한다.

### 2차 시도: Wayback Machine CDX 검색 (sample 5개)

| URL | Wayback cached? | digest |
|---|---|---|
| RAN1 TSGR1_110/R1-2207628.zip | 없음 | — |
| RAN4 TSGR4_88/R4-1811637.zip | 있음 (2018-11-19) | `3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ` |
| RAN3 TSGR3_107_e/R3-201352.zip | 없음 | — |
| RAN2 TSGR2_97/R2-1701317.zip | 있음 (2018-11-19) | `3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ` |
| RAN5 TSGR5_75e/R5-176062.zip | Wayback 504 timeout | — |

**표본 관측**: 위 두 URL의 digest `3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ`는 **빈 바이트의 SHA1**이다. 해당 보관본도 2018년 시점에 0-byte였음을 나타낸다. 나머지 표본은 보관본 미발견 2건과 504 timeout 1건이며, 60건 전체의 보관 상태나 최초 게시 상태는 이 표본으로 확정하지 않는다.

## 조사 결과와 처리 범위

공식 FTP 재시도에서 60개 ZIP 모두 빈 본문이 반환됐고, Wayback 표본 조회에서는 본문을 복구하지 못했다. 이를 Phase-0 baseline의 알려진 원본 누락 항목(`known missing entries`)으로 보존한다. 파서는 0-byte 입력을 건너뛰며, 해당 TDoc의 본문은 후속 추출 대상에 포함되지 않는다. 다른 복구 경로의 존재 여부와 향후 원본 정정 여부는 이 기록의 판정 범위 밖이다.

## WG/Meeting 분포

| WG | 건수 | 주요 미팅 |
|---|---|---|
| RAN1 | 4 | TSGR1_96/96b/110 (Rel-15 NR/Rel-17 timeline) |
| RAN2 | 5 | TSGR2_97/101bis/121 |
| RAN3 | 5 | TSGR3_107_e (Rel-16 e-meeting) |
| RAN4 | 43 | TSGR4_78~117 (가장 많음 — RF/EMC 영역) |
| RAN5 | 3 | TSGR5_75e 등 |

## 권장 조치

1. **현행 유지** — 0-byte ZIP 파일 그대로 보존 (재현성: 동일 archive에서 같은 결과 산출)
2. Phase-0 parser는 이미 0-byte skip 처리 (별도 fix 불필요)
3. 이 문서의 조사 범위와 원본 근거를 해당 누락 항목의 처리 기록으로 유지한다.

## Trace 보존

- aria2c retry log: 60 URLs all HTTP 200 / Content-Length 0
- Wayback CDX log: 4/5 samples confirmed empty digest or no cache; 1/5 returned HTTP 504 and remains unconfirmed
- 확인한 공식 경로와 Wayback 5개 표본에서는 복구 본문을 확보하지 못함

본 60개 항목은 다음 cycle에서 반복 조회하지 않는다. 3GPP의 archive 보정 발표가 있으면 재시도한다.

## 저장된 재집계 — 축 재편 후 확인

축 재편 후 저장된 재집계에서 RAN 파티션의 0-byte ZIP은 **파일 63 · 고유 TDoc 60**이었고, WG 분포는 위 표와 같았다
(RAN1 4 · RAN2 5 · RAN3 5 · RAN4 43 · RAN5 3). 파일이 3 많은 것은 RAN5의 같은 TDoc 3건이
`change-requests/RAN5/source/Rel-16/wg_docs/` 와 `meetings/RAN5/source/TSGR5_89_Electronic/Docs/` 두 자리에 놓여서다.
이 재집계는 현 경로의 빈 파일 수와 TDoc 분포를 확인한 결과이며, 원격 복구 가능성을 다시 조회한 결과와 구분한다.

조사 범위는 **RAN 파티션 한정**이고, 위 「재시도하지 않는다」는 RAN 60 건에만 걸린다.
