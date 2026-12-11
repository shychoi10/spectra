# Zero-byte TDoc ZIPs — empty files in the source archive

**English** · [한국어](../../../../tsg/build/phase-0/zero_byte_archive_losses.md)

## Findings

The archives contained **60 distinct TDocs** with zero-byte ZIPs across the five WGs. The investigation used the old two-tier layout, which put source ZIPs beneath each WG's meeting directory. After the `data/` reorganizing, the corresponding files are under `data/corpus/tsg/RAN/formal/{meetings,change-requests}/RAN{N}/source/**/*.zip`. The investigation retried all 60 files on the official FTP server and sampled five of them in the Wayback Machine. The original record does not give the date of these requests.

### Attempt 1: Direct download from official 3GPP FTP (aria2c × 60)

- The URL prefixes for all five WGs matched (`WG1_RL1`/`WG2_RL2`/`WG3_Iu`/`WG4_Radio`/`WG5_Test_ex-T1`).
- aria2c returned OK for every download, but every file remained empty.
- The verified response was `HTTP/1.1 200 OK` with `Content-Length: 0` and `last-modified: 2022-08-28`.
- The official server returned a zero-byte body at the time of the request, with a 2022 modification date. Those headers describe the empty file as it was observed.

### Attempt 2: Wayback Machine CDX search (five samples)

| URL | Wayback cached? | Digest |
|---|---|---|
| RAN1 TSGR1_110/R1-2207628.zip | No | — |
| RAN4 TSGR4_88/R4-1811637.zip | Yes (2018-11-19) | `3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ` |
| RAN3 TSGR3_107_e/R3-201352.zip | No | — |
| RAN2 TSGR2_97/R2-1701317.zip | Yes (2018-11-19) | `3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ` |
| RAN5 TSGR5_75e/R5-176062.zip | Wayback 504 timeout | — |

**What the sample showed.** The digest `3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ` is the SHA-1 of empty bytes. It shows that the two cached responses were already empty in 2018. The other three samples returned two missing snapshots and one 504 timeout. The sample does not establish the cache status or original publication state of all 60 documents.

## Outcome and processing scope

The official FTP retries returned empty bodies for all 60 ZIPs. None of the Wayback samples yielded recoverable content. The Phase-0 baseline records the documents as `known missing entries`. The parser skips zero-byte inputs, so their bodies are outside subsequent extraction. The investigation does not address alternative recovery channels or future changes to the archive.

## Distribution by WG and meeting

| WG | Count | Main meetings |
|---|---|---|
| RAN1 | 4 | TSGR1_96/96b/110 (Rel-15 NR and Rel-17 timeline) |
| RAN2 | 5 | TSGR2_97/101bis/121 |
| RAN3 | 5 | TSGR3_107_e (Rel-16 electronic meeting) |
| RAN4 | 43 | TSGR4_78–117 (largest count, RF/EMC) |
| RAN5 | 3 | TSGR5_75e and others |

## Recommended handling

1. Preserve the zero-byte ZIPs so the same archive can reproduce the result.
2. Keep the Phase-0 parser's existing rule to skip zero-byte inputs.
3. Preserve the scope of this investigation and its source evidence as the handling record for these entries.

## Retained evidence

- aria2c retry log: 60 URLs, all HTTP 200 with Content-Length 0.
- Wayback CDX log: four of five samples had an empty digest or no cached entry. One returned HTTP 504 and remains unconfirmed.
- Neither the official paths checked nor the five Wayback samples returned recoverable bodies.

Subsequent runs do not repeat requests for these 60 entries. Retry if 3GPP announces an archive correction.

## Saved recount after the layout change

The saved recount found **63 ZIP files for 60 distinct TDocs** in the RAN partition, with the same WG counts listed above (RAN1 4, RAN2 5, RAN3 5, RAN4 43, RAN5 3). The extra three files come from the same three RAN5 TDocs appearing in both `change-requests/RAN5/source/Rel-16/wg_docs/` and `meetings/RAN5/source/TSGR5_89_Electronic/Docs/`. This confirms the empty file count and TDoc distribution at the new local paths. It was not another attempt to recover them from the remote archive.

The investigation covers only the **RAN partition**. The decision not to retry applies only to these 60 RAN TDocs.
