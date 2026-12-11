#!/usr/bin/env python3
"""새 알고리즘 반영 워크플로우 CQ(WF-NA-01~10)의 단계별 Cypher.

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: relatedCRs follows explicit decision REFERENCES; section results retain release identity.
Cycle: authored workflow questions → provenance-linked Cypher → read-only validation.
배경: meeting grouping retains evidence linkage and release-aware Section identity.
사용: validate_workflow_cq.py loads this query registry.
LLM 호출: 없음.

질문 문장은 `logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json` 에 있고, 이 파일은
그 질문마다 RAN1 KG 에서 근거를 꺼내는 Cypher 만 갖는다. 두 자리의 (워크플로우, Step) 키는
일대일이어야 하며, `validate_workflow_cq.py` 가 이 쿼리를 미리 실행해 0건 · 정렬 위반을 찾고
키 어긋남도 함께 잡는다.
"""

WORKFLOW_CYPHER_QUERIES = {
    "WF-NA-01": {  # CSI Port Evolution 분석
        1: """
// Step 1: CSI port 관련 최신 Agreement (128-port, 64-port, 48-port 포함)
// port 수를 직접 언급한 Agreement 만 잡는다
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(128|64|48)[-\\\\s]*(CSI[-\\\\s]?RS)?\\\\s*port.*'
   OR a.content =~ '(?i).*port.*(128|64|48).*'
   OR a.content =~ '(?i).*CSI[-\\\\s]?RS.*port.*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: Rel.19 관련 CSI Agreement 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE (a.content CONTAINS 'CSI' OR a.content =~ '(?i).*port.*(32|48|64|128).*')
  AND (a.content CONTAINS 'Rel-19' OR a.content CONTAINS 'Release 19'
       OR a.content CONTAINS 'R19' OR m.meetingNumberInt >= 110)
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 350) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: 38.214 CSI 관련 Section 구조
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: '38.214'})
WHERE sec.sectionTitle =~ '(?i).*(CSI|channel state|report).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle,
       sec.level AS level
ORDER BY sec.sectionNumber
        """,
        4: """
// Step 4: CSI port 관련 CR 변경 이력
MATCH (cr:CR)-[:MODIFIES_SECTION]->(sec:Section)
WHERE sec.sectionTitle =~ '(?i).*(CSI|channel state).*'
   OR cr.summaryOfChange =~ '(?i).*(CSI|port).*'
RETURN cr.tdocNumber AS crNumber,
       cr.summaryOfChange AS summary,
       cr.reasonForChange AS reason,
       sec.sectionId AS section
ORDER BY cr.tdocNumber DESC
LIMIT 50
        """,
        5: """
// Step 5: CSI 관련 종합
// port 수를 직접 언급한 Agreement 만 잡는다
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(128|64|48|32)[-\\\\s]*(CSI[-\\\\s]?RS)?\\\\s*port.*'
   OR a.content =~ '(?i).*port.*(128|64|48|32).*'
   OR a.content =~ '(?i).*CSI[-\\\\s]?RS.*port.*'
OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)
WITH a, m, collect(DISTINCT t.tdocNumber)[..3] AS relatedTdocs
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       relatedTdocs,
       substring(a.content, 0, 250) AS content
ORDER BY meetingOrder DESC
LIMIT 50
        """
    },
    "WF-NA-02": {  # Multi-TRP 기술 동향
        1: """
// Step 1: Multi-TRP 관련 최신 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(multi.?TRP|MTRP|multiple TRP|multi.?panel).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: Multi-TRP 기술 유형별 분류 (SFN, SDM, URLLC)
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(multi.?TRP|MTRP).*'
WITH a, m,
     CASE
       WHEN a.content =~ '(?i).*SFN.*' THEN 'SFN'
       WHEN a.content =~ '(?i).*SDM.*' THEN 'SDM'
       WHEN a.content =~ '(?i).*URLLC.*' THEN 'URLLC'
       WHEN a.content =~ '(?i).*reliability.*' THEN 'Reliability'
       ELSE 'General'
     END AS category
RETURN category,
       count(*) AS count,
       collect(a.resolutionId)[..5] AS sampleAgreements
ORDER BY count DESC
        """,
        3: """
// Step 3: Multi-TRP 관련 Spec Section (38.214, 38.212)
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sp.specNumber IN ['38.214', '38.212', '38.211']
  AND sec.sectionTitle =~ '(?i).*(TRP|panel|transmission|reception point).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle
ORDER BY sp.specNumber, sec.sectionNumber
        """,
        4: """
// Step 4: Multi-TRP 관련 CR
MATCH (cr:CR)
WHERE cr.reasonForChange =~ '(?i).*(multi.?TRP|MTRP).*'
   OR cr.summaryOfChange =~ '(?i).*(multi.?TRP|MTRP).*'
RETURN cr.tdocNumber AS crNumber,
       cr.reasonForChange AS reason,
       cr.summaryOfChange AS summary
ORDER BY cr.tdocNumber DESC
LIMIT 50
        """,
        5: """
// Step 5: Multi-TRP 종합 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(multi.?TRP|MTRP|multiple TRP|multi.?panel).*'
OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
WITH a, m, collect(DISTINCT c.companyName)[..3] AS companies
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       companies,
       substring(a.content, 0, 250) AS content
ORDER BY meetingOrder DESC
LIMIT 50
        """
    },
    "WF-NA-03": {  # NTN Data Rate Enhancement
        1: """
// Step 1: NTN 관련 최신 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(NTN|satellite|non.?terrestrial|LEO|GEO).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: NTN Data Rate/throughput 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(NTN|satellite).*'
  AND a.content =~ '(?i).*(data rate|throughput|capacity|bandwidth|spectral efficiency).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 350) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: NTN 관련 Spec Section
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sec.sectionTitle =~ '(?i).*(NTN|satellite|non.?terrestrial).*'
   OR sec.content =~ '(?i).*(NTN|satellite).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle
ORDER BY sp.specNumber, sec.sectionNumber
LIMIT 50
        """,
        4: """
// Step 4: NTN 종합 권고
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(NTN|satellite|non.?terrestrial).*'
OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)
WITH m, collect(DISTINCT a) AS agreements, collect(DISTINCT t.tdocNumber) AS tdocs
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements,
       tdocs[..7] AS relatedTdocs
ORDER BY meetingOrder DESC
LIMIT 20
        """
    },
    "WF-NA-04": {  # XR 서비스 지원 분석
        1: """
// Step 1: XR 관련 최신 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*((?<![a-z0-9])XR(?![a-z0-9])|extended reality|(?<![a-z0-9])VR(?![a-z0-9])|(?<![a-z0-9])AR(?![a-z0-9])|virtual reality|augmented reality|mixed reality|(?<![a-z0-9])MR(?![a-z0-9])).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: XR latency/capacity 요구사항 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*((?<![a-z0-9])XR(?![a-z0-9])|extended reality).*'
  AND a.content =~ '(?i).*(latency|delay|capacity|throughput|reliability).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 350) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: XR 관련 Spec Section (범위 확대: QoS, latency, capacity, reliability)
// XR 을 직접 언급하지 않아도 관련 기술 키워드로 찾는다
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sec.sectionTitle =~ '(?i).*(latency|capacity|reliability|QoS|quality of service|delay|throughput).*'
   OR sec.sectionTitle =~ '(?i).*(scheduling|resource allocation|HARQ).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle
ORDER BY sp.specNumber, sec.sectionNumber
LIMIT 50
        """,
        4: """
// Step 4: XR 종합 권고
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*((?<![a-z0-9])XR(?![a-z0-9])|extended reality|(?<![a-z0-9])VR(?![a-z0-9])|(?<![a-z0-9])AR(?![a-z0-9])|latency|capacity).*'
OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
WITH m, collect(DISTINCT a) AS agreements, collect(DISTINCT c.companyName) AS companies
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements,
       companies[..7] AS activeCompanies
ORDER BY meetingOrder DESC
LIMIT 20
        """
    },
    "WF-NA-05": {  # Rel.20 선제 대응 (AI/ML, MIMO Phase 6)
        1: """
// Step 1: AI/ML 관련 최신 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*((?<![a-z0-9])AI(?![a-z0-9])|(?<![a-z0-9])ML(?![a-z0-9])|artificial intelligence|machine learning|neural network).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: MIMO Phase 6 / advanced MIMO 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(MIMO.*phase|advanced MIMO|evolution|enhancement).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: Coverage enhancement 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(coverage.*enhancement|coverage.*improvement|cell.?edge|coverage extension).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 350) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        4: """
// Step 4: AI/ML, MIMO, Coverage 관련 Spec Section
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sec.sectionTitle =~ '(?i).*((?<![a-z0-9])AI(?![a-z0-9])|(?<![a-z0-9])ML(?![a-z0-9])|MIMO|coverage|channel).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle
ORDER BY sp.specNumber, sec.sectionNumber
LIMIT 50
        """,
        5: """
// Step 5: Rel.20 관련 종합 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumberInt >= 110
  AND (a.content =~ '(?i).*((?<![a-z0-9])AI(?![a-z0-9])|(?<![a-z0-9])ML(?![a-z0-9])|MIMO|coverage|6G|Rel.?20).*')
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements
ORDER BY meetingOrder DESC
LIMIT 20
        """
    },
    "WF-NA-06": {  # Enhanced Type-II 피드백 분석
        1: """
// Step 1: Type-II codebook 관련 최신 Agreement
// Doppler · port 수 같은 구체적 키워드로 좁힌다
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(Type.?II|eType.?II|enhanced Type|codebook).*'
   OR a.content =~ '(?i).*(Doppler|CSI.?RS.*(48|64|128).*port).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: Type-II 피드백 사이즈 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(Type.?II|codebook).*'
  AND a.content =~ '(?i).*(feedback|size|overhead|payload|bit).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 350) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: Type-II 관련 Spec Table (38.214)
MATCH (tbl:TSTable)-[:TABLE_IN_SECTION]->(sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sp.specNumber = '38.214'
  AND (tbl.tableCaption =~ '(?i).*(Type.?II|codebook|CSI).*'
       OR sec.sectionTitle =~ '(?i).*(Type.?II|codebook).*')
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS section,
       tbl.tableNumber AS tableNumber,
       tbl.tableCaption AS tableCaption
ORDER BY tbl.tableNumber
        """,
        4: """
// Step 4: 회의의 Agreement가 실제 참조하는 Type-II CR을 함께 조회한다
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(Type.?II|codebook|eType|Doppler).*'
WITH m, collect(DISTINCT a) AS agreements
UNWIND agreements AS agr
OPTIONAL MATCH (agr)-[:REFERENCES]->(cr:CR)
WHERE cr.reasonForChange =~ '(?i).*(Type.?II|codebook).*'
   OR cr.summaryOfChange =~ '(?i).*(Type.?II|codebook).*'
WITH m, agreements, cr ORDER BY cr.tdocNumber DESC
WITH m, agreements, collect(DISTINCT cr.tdocNumber)[..7] AS crNumbers
RETURN m.meetingNumber AS meeting,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements,
       crNumbers AS relatedCRs
ORDER BY m.meetingNumberInt DESC
LIMIT 20
        """
    },
    "WF-NA-07": {  # CSI-RS/CSI-IM 스케줄링 분석
        1: """
// Step 1: CSI-RS 관련 최신 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*CSI.?RS.*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: CSI-IM 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(CSI.?IM|interference measurement).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: CSI-RS/CSI-IM Spec Section 및 Table
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sec.sectionTitle =~ '(?i).*(CSI.?RS|CSI.?IM|reference signal|interference).*'
OPTIONAL MATCH (sec)-[:CONTAINS_TABLE]->(tbl:TSTable)
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle,
       collect(tbl.tableCaption)[..7] AS tables
ORDER BY sp.specNumber, sec.sectionNumber
        """,
        4: """
// Step 4: CSI-RS/CSI-IM 종합 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(CSI.?RS|CSI.?IM|reference signal|interference measurement).*'
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements
ORDER BY meetingOrder DESC
LIMIT 20
        """
    },
    "WF-NA-08": {  # Narrow BW & DSS 분석
        1: """
// Step 1: Narrow bandwidth 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(narrow.*bandwidth|reduced.*bandwidth|small.*bandwidth|limited.*bandwidth|5.*MHz|10.*MHz).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        2: """
// Step 2: DSS (Dynamic Spectrum Sharing) 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(DSS|dynamic spectrum sharing|LTE.?NR|spectrum sharing).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: Narrow BW, DSS 관련 Spec Section
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sec.sectionTitle =~ '(?i).*(bandwidth|spectrum|resource).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle
ORDER BY sp.specNumber, sec.sectionNumber
LIMIT 50
        """,
        4: """
// Step 4: Narrow BW & DSS 종합 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(bandwidth|DSS|spectrum).*'
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements
ORDER BY meetingOrder DESC
LIMIT 20
        """
    },
    "WF-NA-09": {  # 6G FR3 주파수 동향
        1: """
// Step 1: FR3 (7-24GHz) 또는 6GHz 이상 주파수 관련 Agreement
// 6G · FR3 관련 키워드를 넓혀 찾는다
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(FR3|FR.?3|6GHz|6 GHz|7.?24.*GHz|upper mid.?band|7GHz|7 GHz|sub.?7|above.?6).*'
   OR a.content =~ '(?i).*(frequency range 3|new spectrum|spectrum.*allocation).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: FR2 확장 (52.6-71GHz) 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(52.?6.*GHz|71.*GHz|60.*GHz|mmWave|mm.?Wave|FR2).*'
   OR a.content =~ '(?i).*(B52|above 52|beyond 52).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: 6GR (Rel.20) 초기 연구 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(6GR|6G|Rel.?20|Release.?20|next generation).*'
   OR a.content =~ '(?i).*(study item|research|feasibility).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 350) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        4: """
// Step 4: FR3 종합 분석
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(FR3|FR.?2|frequency|spectrum|GHz|MHz|band).*'
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements
ORDER BY meetingOrder DESC
LIMIT 20
        """
    },
    "WF-NA-10": {  # NR DSS Enhancement
        1: """
// Step 1: DSS (Dynamic Spectrum Sharing) 전용 Agreement
// DSS 만 따로 본다 (WF-NA-08 은 Narrow BW 와 DSS 를 함께 본다)
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(DSS|dynamic spectrum sharing|spectrum sharing|coexistence).*'
   OR a.content =~ '(?i).*(LTE.?NR|NR.?LTE|dual connectivity|shared spectrum).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 100
        """,
        2: """
// Step 2: FDSS-SE (Frequency Domain Spectrum Shaping) 관련 Agreement
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(FDSS|spectrum shaping|spectrum extension|(?<![a-z0-9])SE(?![a-z0-9])).*'
   OR a.content =~ '(?i).*(frequency domain.*shaping|spectral shaping).*'
RETURN a.resolutionId AS agreementId,
       m.meetingNumber AS meeting,
       substring(a.content, 0, 400) AS content
ORDER BY m.meetingNumberInt DESC
LIMIT 80
        """,
        3: """
// Step 3: DSS 관련 Spec Section
MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
WHERE sec.sectionTitle =~ '(?i).*(spectrum|coexistence|sharing|interference|coordination).*'
   OR sec.sectionTitle =~ '(?i).*(resource.*allocation|dynamic.*scheduling).*'
RETURN sp.specNumber AS spec,
       sp.specRelease AS specRelease,
       sec.sectionId AS sectionId,
       sec.sectionNumber AS sectionNumber,
       sec.sectionTitle AS sectionTitle
ORDER BY sp.specNumber, sec.sectionNumber
LIMIT 50
        """,
        4: """
// Step 4: DSS Enhancement 종합 분석
// 회사별 기여를 함께 센다
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
WHERE a.content =~ '(?i).*(DSS|spectrum sharing|coexistence|FDSS).*'
OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
WITH m, collect(DISTINCT a) AS agreements, collect(DISTINCT c.companyName) AS companies
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..10] AS sampleAgreements,
       companies[..7] AS activeCompanies
ORDER BY meetingOrder DESC
LIMIT 20
        """
    }
}
