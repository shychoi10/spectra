#!/usr/bin/env python3
"""
블록 보고서 검수 자동화 스크립트 (Layer 1~4)

Layer 1: 데이터 정합성 — 보고서 헤더 수치 vs KG 재쿼리
Layer 2: 블록 간 교차 검증 — Agreement 중복률, 커버리지
Layer 3: 작성 결과 검사 — 인용 ID, LaTeX 잔존, 섹션 구조
Layer 4: 근거 반영 검사 — FFS 언급 수, VDB 태그 대응

사용법:
    python3 validate_block_report.py --meeting "RAN1#122b"                  # 해당 미팅의 발견한 보고서 전체
    python3 validate_block_report.py --meeting "RAN1#122b" --block RX-D     # 단일 블록
    python3 validate_block_report.py --meeting "RAN1#122b" --skip-neo4j     # KG 대조를 명시적으로 생략

Spec: docs/capability/answer/reports/block_report_guide.md
Ontology: Agreement 식별자·보고서 건수·요청 회의·블록을 대조한다.
Cycle: 보고서 입력 검사 → KG·본문·부록 대조 → 결과의 원자적 저장.
배경: 관측 실패와 잘못된 입력을 검증 성공으로 처리하지 않는다.
LLM 호출: 없음. ID·형식 검사는 원문의 의미 검토와 별도로 수행한다.
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ═══════════════════════════════════════════════════════════════
#  상수
# ═══════════════════════════════════════════════════════════════

# 상위 경로에서 .git 표식을 찾아 디렉터리 깊이와 관계없이 저장소 루트를 얻는다.
PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
DEFAULT_REPORT_DIR = PROJECT_ROOT / "logs" / "capability" / "answer" / "reports" / "block"
BLOCK_IDS = ["RX-A", "RX-B", "RX-C", "RX-D", "RX-E", "RX-F", "TX-A", "TX-B", "TX-C"]

from dotenv import load_dotenv

# 자격증명은 공통 credentials 모듈에서 읽으며, 호출부에 별도 기본값을 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
from common.markdown_structure import fence_mask  # noqa: E402
load_dotenv(PROJECT_ROOT / ".env")

# 이 보고서는 RAN1을 조회한다. axis 레지스트리의 주소로 다른 WG에 접속하는 오류를 막는다.
WG = "RAN1"
NEO4J_URI = axis.bolt_uri(WG)


# ═══════════════════════════════════════════════════════════════
#  데이터 클래스
# ═══════════════════════════════════════════════════════════════

@dataclass
class Finding:
    check_id: str
    layer: int
    description: str
    severity: str  # PASS / WARN / FAIL
    expected: str = ""
    actual: str = ""
    detail: str = ""


@dataclass
class BlockValidation:
    block_id: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def pass_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "PASS")

    @property
    def warn_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "WARN")

    @property
    def fail_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "FAIL")


# ═══════════════════════════════════════════════════════════════
#  보고서 파서
# ═══════════════════════════════════════════════════════════════

class BlockReportParser:
    """마크다운 보고서에서 헤더 수치, 부록 ID, LLM 인용 ID, VDB 태그 추출."""

    def __init__(self, report_path: Path):
        self.path = report_path
        self.text = report_path.read_text(encoding="utf-8")
        lines = self.text.split("\n")
        self.lines = ["" if fenced else line for line, fenced in zip(lines, fence_mask(lines))]
        self._parse()

    def _parse(self):
        self._parse_header()
        self._parse_sections()
        self._parse_appendix_a()
        self._parse_appendix_b()
        self._parse_appendix_c()
        self._parse_llm_citations()

    # ── 헤더 수치 ──

    def _parse_header(self):
        """헤더 블록에서 데이터 규모 수치 추출."""
        self.header = {}
        patterns = {
            "agreement_count": r'블록 관련 Agreement \| (\d+)건',
            "ffs_count": r'FFS: (\d+)건',
            "conclusion_count": r'Conclusion/WA \| (\d+)건',
            "cr_count": r'관련 CR \| 총 (\d+)건',
            "cr_target": r'이번 미팅 (\d+)',
            "cr_recent": r'최근 (\d+)',
            "cr_history": r'이력 (\d+)',
            "tr_count": r'관련 TR \| (\d+)건',
            "total_tdoc": r'미팅 전체 TDoc \| (\d+)건',
            "vdb_tdoc": r'TDoc 원문 검색 \| (\d+)건',
            "vdb_ts": r'TS 조문 검색 \| (\d+)건',
            "vdb_cr": r'CR 변경 본문 검색 \| (\d+)건',
            "vdb_tr": r'TR 연구 검색 \| (\d+)건',
        }
        # 생성기의 첫 구분선·본문 헤딩 앞까지 읽어 본문 수치를 헤더로 쓰지 않는다.
        header_lines = []
        for line in self.lines:
            if line.strip() == "---" or line.startswith("## "):
                break
            header_lines.append(line)
        header_text = "\n".join(header_lines)
        for key, pattern in patterns.items():
            matches = re.findall(pattern, header_text)
            if len(matches) > 1:
                raise ValueError(f"헤더 수치가 중복됩니다: {key}")
            self.header[key] = int(matches[0]) if matches else None

        # 블록 ID
        blocks = re.findall(r'\*\*블록\*\*:\s*(\S+)\s*—', header_text)
        if len(blocks) > 1:
            raise ValueError("블록 헤더가 중복됩니다")
        self.block_id = blocks[0] if blocks else ""

        # 미팅
        meetings = re.findall(r'\*\*미팅\*\*:\s*(.+)', header_text)
        if len(meetings) > 1:
            raise ValueError("미팅 헤더가 중복됩니다")
        self.meeting = meetings[0].strip() if meetings else ""

    # ── 섹션 ──

    def _parse_sections(self):
        """§0~§5 섹션 존재 여부 + 비어있는지 검사."""
        self.sections = {}
        section_pattern = re.compile(r'^## §(\d)\s+(.+)')
        current_section = None
        current_content = []

        for line in self.lines:
            m = section_pattern.match(line)
            if m:
                if current_section is not None:
                    self.sections[current_section] = "\n".join(current_content).strip()
                current_section = int(m.group(1))
                current_content = []
            elif current_section is not None:
                # 다음 ## 수준 헤딩 또는 부록에 도달하면 종료
                if line.startswith("## ") and not line.startswith("## §"):
                    self.sections[current_section] = "\n".join(current_content).strip()
                    current_section = None
                    current_content = []
                elif line.strip() == "---":
                    self.sections[current_section] = "\n".join(current_content).strip()
                    current_section = None
                    current_content = []
                else:
                    current_content.append(line)

        if current_section is not None:
            self.sections[current_section] = "\n".join(current_content).strip()

    # ── 부록 A: Agreement 목록 ──

    def _parse_appendix_a(self):
        """부록 A에서 Agreement ID 목록 추출."""
        self.appendix_a_ids = []
        self.appendix_a_meetings = []
        self.appendix_a_row_count = 0

        in_appendix_a = False
        for line in self.lines:
            if "부록 A:" in line and "Agreement" in line:
                in_appendix_a = True
                continue
            if in_appendix_a:
                if line.startswith("## ") or line.strip() == "---":
                    break
                # 테이블 행 파싱: | # | ID | 미팅 | FFS | 내용 |
                m = re.match(r'\|\s*\d+\s*\|\s*(\S+)\s*\|\s*(\S+)\s*\|', line)
                if m:
                    self.appendix_a_ids.append(m.group(1))
                    self.appendix_a_meetings.append(m.group(2))
                    self.appendix_a_row_count += 1

    # ── 부록 B: Conclusion/WA 목록 ──

    def _parse_appendix_b(self):
        """부록 B에서 Conclusion/WA ID 목록 추출."""
        self.appendix_b_ids = []
        self.appendix_b_row_count = 0

        in_appendix_b = False
        for line in self.lines:
            if "부록 B:" in line and "Conclusion" in line:
                in_appendix_b = True
                continue
            if in_appendix_b:
                if line.startswith("## ") or line.strip() == "---":
                    break
                m = re.match(r'\|\s*\d+\s*\|\s*(\S+)\s*\|', line)
                if m:
                    self.appendix_b_ids.append(m.group(1))
                    self.appendix_b_row_count += 1

    # ── 부록 C: VDB 검색 결과 ──

    def _parse_appendix_c(self):
        """부록 C에서 VDB 컬렉션별 결과 존재 여부와 출처 태그(`VDB-종류:식별자`)를 모은다."""
        self.appendix_c_collections = set()
        self.appendix_c_vdb_tags = set()
        vdb_labels = {
            "TDoc 원문": "ran1_tdoc_chunks",
            "TS Section": "ran1_ts_sections",
            "CR 변경 본문": "ran1_cr_chunks",
            "TR Section": "ran1_tr_sections",
        }
        in_appendix_c = False
        for line in self.lines:
            if "부록 C:" in line and "VectorDB" in line:
                in_appendix_c = True
                continue
            if in_appendix_c:
                if line.startswith("## ") and "부록" not in line:
                    break
                for label, coll_name in vdb_labels.items():
                    if label in line:
                        self.appendix_c_collections.add(coll_name)
                for m in re.finditer(r'\[VDB-(\w+):([^\]]+)\]', line):
                    self.appendix_c_vdb_tags.add(f"VDB-{m.group(1)}:{m.group(2)}")

    # ── LLM 인용 ID ──

    def _parse_llm_citations(self):
        """본문(§0~§5)에서 [AGR-*], [VDB-*:*] 인용 추출."""
        self.llm_agr_ids = set()
        self.llm_vdb_tags = set()
        self.llm_con_ids = set()

        body_text = ""
        for sec_num in range(6):
            body_text += self.sections.get(sec_num, "") + "\n"

        # Agreement ID: [AGR-122-10.3.1-027] 또는 유사 패턴
        # ASCII만 매칭하여 한국어 조사(과, 의, 는 등) 포함 방지
        for m in re.finditer(r'\[?(AGR-[A-Za-z0-9.\-]+)\]?', body_text):
            self.llm_agr_ids.add(m.group(1))

        # VDB 태그: [VDB-TS:38.214-5.2.1] 등
        for m in re.finditer(r'\[VDB-(\w+):([^\]]+)\]', body_text):
            self.llm_vdb_tags.add(f"VDB-{m.group(1)}:{m.group(2)}")

        # Conclusion ID: [CON-*] 또는 [WA-*]
        for m in re.finditer(r'\[?((?:CON|WA)-[\w.\-]+)\]?', body_text):
            self.llm_con_ids.add(m.group(1))


# ═══════════════════════════════════════════════════════════════
#  Layer 1: 데이터 정합성 (KG 교차 검증)
# ═══════════════════════════════════════════════════════════════

def layer1_data_integrity(parser: BlockReportParser, neo4j_driver=None,
                          block_config: dict | None = None) -> list[Finding]:
    """필수 헤더·내부 수치·부록 행수와 KG 재쿼리 결과를 대조한다."""
    findings = []

    required_headers = (
        "agreement_count", "ffs_count", "conclusion_count", "cr_count",
        "cr_target", "cr_recent", "cr_history", "tr_count", "total_tdoc",
    )
    missing_headers = [key for key in required_headers if parser.header.get(key) is None]
    if missing_headers:
        findings.append(Finding("L1-header", 1, "필수 헤더 수치 누락", "FAIL",
                                detail="누락 필드: " + ", ".join(missing_headers)))

    cr_keys = ("cr_count", "cr_target", "cr_recent", "cr_history")
    if all(parser.header.get(key) is not None for key in cr_keys):
        tier_total = sum(parser.header[key] for key in cr_keys[1:])
        if tier_total != parser.header["cr_count"]:
            findings.append(Finding("L1-CR-tiers", 1, "CR 기간별 합계와 총건수 불일치", "FAIL",
                                    expected=str(parser.header["cr_count"]), actual=str(tier_total)))
    header_ffs = parser.header.get("ffs_count")
    header_agr = parser.header.get("agreement_count")
    if header_ffs is not None and header_agr is not None and header_ffs > header_agr:
        findings.append(Finding("L1-FFS-count", 1, "FFS 건수가 Agreement 총건수를 초과", "FAIL",
                                expected=f"<= {header_agr}", actual=str(header_ffs)))

    # L1-05: 부록 A 행 수 = 헤더 Agreement 건수
    header_agr = parser.header.get("agreement_count")
    if header_agr is not None:
        if parser.appendix_a_row_count == header_agr:
            findings.append(Finding("L1-05", 1,
                "부록 A 행 수 = 헤더 Agreement 건수",
                "PASS", str(header_agr), str(parser.appendix_a_row_count)))
        else:
            findings.append(Finding("L1-05", 1,
                "부록 A 행 수 ≠ 헤더 Agreement 건수",
                "FAIL", str(header_agr), str(parser.appendix_a_row_count)))

    # L1-06: 부록 B 행 수 = 헤더 Conclusion/WA 건수
    header_con = parser.header.get("conclusion_count")
    if header_con is not None:
        if parser.appendix_b_row_count == header_con:
            findings.append(Finding("L1-06", 1,
                "부록 B 행 수 = 헤더 Conclusion/WA 건수",
                "PASS", str(header_con), str(parser.appendix_b_row_count)))
        else:
            findings.append(Finding("L1-06", 1,
                "부록 B 행 수 ≠ 헤더 Conclusion/WA 건수",
                "FAIL", str(header_con), str(parser.appendix_b_row_count)))

    # 같은 ID의 중복 행은 헤더 건수를 맞춰도 서로 다른 근거를 대신할 수 없다.
    for appendix, ids, check_id in (
        ("A", parser.appendix_a_ids, "L1-05-duplicates"),
        ("B", parser.appendix_b_ids, "L1-06-duplicates"),
    ):
        seen, duplicates = set(), set()
        for identifier in ids:
            if identifier in seen:
                duplicates.add(identifier)
            seen.add(identifier)
        if duplicates:
            findings.append(Finding(check_id, 1, f"부록 {appendix} ID 중복", "FAIL",
                                    detail=f"중복 ID {len(duplicates)}건: {sorted(duplicates)[:5]}"))

    # L1-08: 부록 A 모든 meeting = 요청 미팅
    if parser.appendix_a_meetings and parser.meeting:
        bad_meetings = [m for m in parser.appendix_a_meetings if m != parser.meeting]
        if not bad_meetings:
            findings.append(Finding("L1-08", 1,
                "부록 A 모든 미팅 = 요청 미팅",
                "PASS", parser.meeting, f"전부 일치 ({len(parser.appendix_a_meetings)}건)"))
        else:
            findings.append(Finding("L1-08", 1,
                "부록 A에 다른 미팅 포함",
                "FAIL", parser.meeting, f"불일치 {len(bad_meetings)}건: {bad_meetings[:5]}"))

    # L1-01 ~ L1-04: KG 재쿼리 (Neo4j 필요)
    if neo4j_driver and block_config:
        try:
            _verify_kg_counts(parser, neo4j_driver, block_config, findings)
        except Exception as e:
            findings.append(Finding("L1-KG", 1,
                f"KG 재쿼리 실패: {e}", "FAIL"))

    return findings


def _verify_kg_counts(parser, driver, block_config, findings):
    """Neo4j 재쿼리로 보고서 수치 교차 검증."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from generate_block_report import (
        expand_block_keywords, fetch_block_agreements,
        fetch_block_conclusions, fetch_block_crs,
        filter_by_primary_keywords
    )

    expanded = expand_block_keywords(block_config)
    neo4j_regex = expanded["neo4j_regex"]
    noise_regex = expanded["noise_regex"]
    primary_kw = expanded.get("primary_keywords", [])
    meeting = parser.meeting

    from neo4j import READ_ACCESS
    with driver.session(default_access_mode=READ_ACCESS) as session:
        # L1-01: Agreement 건수
        raw_agrs = session.execute_read(fetch_block_agreements, neo4j_regex, noise_regex, meeting)
        agrs = filter_by_primary_keywords(raw_agrs, primary_kw)
        header_agr = parser.header.get("agreement_count")
        if header_agr is not None:
            if len(agrs) == header_agr:
                findings.append(Finding("L1-01", 1,
                    "헤더 Agreement 건수 = KG 재쿼리",
                    "PASS", str(header_agr), str(len(agrs))))
            else:
                findings.append(Finding("L1-01", 1,
                    "헤더 Agreement 건수 ≠ KG 재쿼리",
                    "FAIL", str(header_agr), str(len(agrs))))

        # L1-02: FFS 건수
        ffs_kg = sum(1 for a in agrs if a.get("hasFFS"))
        header_ffs = parser.header.get("ffs_count")
        if header_ffs is not None:
            if ffs_kg == header_ffs:
                findings.append(Finding("L1-02", 1,
                    "헤더 FFS 건수 = KG 재쿼리",
                    "PASS", str(header_ffs), str(ffs_kg)))
            else:
                findings.append(Finding("L1-02", 1,
                    "헤더 FFS 건수 ≠ KG 재쿼리",
                    "FAIL", str(header_ffs), str(ffs_kg)))

        # L1-03: Conclusion/WA 건수
        raw_cons = session.execute_read(fetch_block_conclusions, neo4j_regex, noise_regex, meeting)
        cons = filter_by_primary_keywords(raw_cons, primary_kw)
        header_con = parser.header.get("conclusion_count")
        if header_con is not None:
            if len(cons) == header_con:
                findings.append(Finding("L1-03", 1,
                    "헤더 Conclusion/WA = KG 재쿼리",
                    "PASS", str(header_con), str(len(cons))))
            else:
                findings.append(Finding("L1-03", 1,
                    "헤더 Conclusion/WA ≠ KG 재쿼리",
                    "FAIL", str(header_con), str(len(cons))))

        # L1-04: CR 건수 (시간축 3-Tier)
        crs_tiered = session.execute_read(
            fetch_block_crs, neo4j_regex, noise_regex, meeting)
        cr_identities = {}
        for tier in ("target", "recent", "history"):
            identities = set()
            for cr in crs_tiered.get(tier, []):
                identity = (cr.get("crNumber"), cr.get("meeting"))
                if any(not isinstance(value, str) or not value.strip() for value in identity):
                    raise ValueError("CR verification requires crNumber and meeting identifiers")
                identities.add(identity)
            if any(identities & other for other in cr_identities.values()):
                raise ValueError("The same CR and meeting occur in multiple time tiers")
            cr_identities[tier] = identities
        kg_cr_total = sum(map(len, cr_identities.values()))
        header_cr = parser.header.get("cr_count")
        if header_cr is not None:
            if kg_cr_total == header_cr:
                findings.append(Finding("L1-04", 1,
                    "헤더 CR 총건수 = KG 재쿼리",
                    "PASS", str(header_cr), str(kg_cr_total)))
            else:
                findings.append(Finding("L1-04", 1,
                    "헤더 CR 총건수 ≠ KG 재쿼리",
                    "FAIL", str(header_cr), str(kg_cr_total)))
        for tier in ("target", "recent", "history"):
            reported = parser.header.get("cr_" + tier)
            observed = len(cr_identities[tier])
            if reported is not None and reported != observed:
                findings.append(Finding("L1-04-" + tier, 1, "CR 기간별 건수와 KG 재쿼리 불일치", "FAIL",
                                        expected=str(reported), actual=str(observed)))

        # 생성기와 같은 미팅·블록·primary 필터를 적용한 전체 ID 집합을 대조한다.
        for appendix, reported, rows, check_id in (
            ("A", parser.appendix_a_ids, agrs, "L1-07"),
            ("B", parser.appendix_b_ids, cons, "L1-09"),
        ):
            kg_ids = {row["id"] for row in rows}
            reported_ids = set(reported)
            missing_ids = sorted(kg_ids - reported_ids)
            extra_ids = sorted(reported_ids - kg_ids)
            if not missing_ids and not extra_ids:
                findings.append(Finding(check_id, 1,
                    f"부록 {appendix} ID 집합 = 같은 범위 KG 전체 ID 집합",
                    "PASS", f"{len(kg_ids)}건", f"{len(reported_ids)}건"))
            else:
                findings.append(Finding(check_id, 1,
                    f"부록 {appendix} ID 집합과 같은 범위 KG 전체 ID 집합 불일치",
                    "FAIL", f"{len(kg_ids)}건", f"{len(reported_ids)}건",
                    detail=f"누락 {len(missing_ids)}건: {missing_ids[:5]}; "
                           f"범위 밖 ID {len(extra_ids)}건: {extra_ids[:5]}"))


# ═══════════════════════════════════════════════════════════════
#  Layer 2: 블록 간 교차 검증
# ═══════════════════════════════════════════════════════════════

def layer2_cross_block(parsers: dict[str, BlockReportParser],
                       neo4j_driver=None, meeting: str = "") -> list[Finding]:
    """L2-01 ~ L2-04: 블록 간 Agreement 중복률 + 커버리지."""
    findings = []
    if len(parsers) < 2:
        findings.append(Finding("L2-00", 2,
            "블록 2개 미만 — 교차 검증 생략", "WARN"))
        return findings

    # 블록별 Agreement 집합
    block_agr_sets = {}
    for bid, p in parsers.items():
        block_agr_sets[bid] = set(p.appendix_a_ids)

    # L2-01: 블록 간 최대 중복률
    max_overlap = 0.0
    max_pair = ("", "")
    block_ids_list = list(block_agr_sets.keys())
    for i in range(len(block_ids_list)):
        for j in range(i + 1, len(block_ids_list)):
            a_id, b_id = block_ids_list[i], block_ids_list[j]
            a_set, b_set = block_agr_sets[a_id], block_agr_sets[b_id]
            if not a_set or not b_set:
                continue
            overlap = len(a_set & b_set) / min(len(a_set), len(b_set))
            if overlap > max_overlap:
                max_overlap = overlap
                max_pair = (a_id, b_id)

    if max_overlap < 0.30:
        findings.append(Finding("L2-01", 2,
            f"블록 간 최대 중복률 < 30%",
            "PASS", "< 30%", f"{max_overlap:.1%} ({max_pair[0]}↔{max_pair[1]})"))
    else:
        findings.append(Finding("L2-01", 2,
            f"블록 간 최대 중복률 ≥ 30%",
            "WARN", "< 30%", f"{max_overlap:.1%} ({max_pair[0]}↔{max_pair[1]})"))

    # L2-02: RX/TX 체인 내 인접 블록 중복
    chain_pairs = [
        ("RX-A", "RX-B"), ("RX-B", "RX-C"), ("RX-C", "RX-D"),
        ("RX-D", "RX-E"), ("RX-E", "RX-F"),
        ("TX-A", "TX-B"), ("TX-B", "TX-C"),
    ]
    adj_overlaps = []
    for a_id, b_id in chain_pairs:
        if a_id in block_agr_sets and b_id in block_agr_sets:
            a_set, b_set = block_agr_sets[a_id], block_agr_sets[b_id]
            if a_set and b_set:
                overlap = len(a_set & b_set) / min(len(a_set), len(b_set))
                adj_overlaps.append((a_id, b_id, overlap))

    if adj_overlaps:
        avg_adj = sum(o[2] for o in adj_overlaps) / len(adj_overlaps)
        worst = max(adj_overlaps, key=lambda x: x[2])
        if avg_adj < 0.25:
            findings.append(Finding("L2-02", 2,
                "인접 블록 평균 중복률 정상 범위",
                "PASS", "< 25%", f"avg={avg_adj:.1%}, worst={worst[2]:.1%} ({worst[0]}↔{worst[1]})"))
        else:
            findings.append(Finding("L2-02", 2,
                "인접 블록 평균 중복률 높음",
                "WARN", "< 25%", f"avg={avg_adj:.1%}, worst={worst[2]:.1%} ({worst[0]}↔{worst[1]})"))

    # L2-03: union(9블록) / 미팅 전체 Agreement 커버리지
    union_agrs = set()
    for s in block_agr_sets.values():
        union_agrs.update(s)

    if neo4j_driver and meeting:
        try:
            from neo4j import READ_ACCESS
            with neo4j_driver.session(default_access_mode=READ_ACCESS) as session:
                result = session.run("""
                    MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
                    WHERE m.meetingNumber = $meeting
                    RETURN count(a) AS cnt
                """, meeting=meeting)
                total = result.single()["cnt"]
                if type(total) is not int or total < 0:
                    raise ValueError("Agreement 총건수는 0 이상의 정수여야 합니다")
                if len(union_agrs) > total:
                    raise ValueError("블록별 Agreement 합집합이 KG의 미팅 총건수를 초과합니다")
                if total > 0:
                    coverage = len(union_agrs) / total
                    if coverage > 0.40:
                        findings.append(Finding("L2-03", 2,
                            "블록 union 커버리지 > 40%",
                            "PASS", "> 40%", f"{coverage:.1%} ({len(union_agrs)}/{total})"))
                    else:
                        findings.append(Finding("L2-03", 2,
                            "블록 union 커버리지 ≤ 40%",
                            "WARN", "> 40%", f"{coverage:.1%} ({len(union_agrs)}/{total})"))
                else:
                    findings.append(Finding("L2-03", 2,
                        "KG Agreement 0건 — 커버리지 계산 생략", "WARN"))
        except Exception as e:
            findings.append(Finding("L2-03", 2,
                f"커버리지 계산 실패: {e}", "FAIL"))

    # L2-04: 블록별 할당 및 중복 통계 (정보성)
    total_assigned = sum(len(s) for s in block_agr_sets.values())
    unique_assigned = len(union_agrs)
    findings.append(Finding("L2-04", 2,
        "블록별 Agreement 할당·중복 통계 (정보성)",
        "PASS",
        detail=f"총 할당={total_assigned}, 유니크={unique_assigned}, "
               f"중복 할당={total_assigned - unique_assigned}"))

    return findings


# ═══════════════════════════════════════════════════════════════
#  Layer 3: LLM 품질 검증
# ═══════════════════════════════════════════════════════════════

def layer3_llm_quality(parser: BlockReportParser) -> list[Finding]:
    """L3-01 ~ L3-06: LLM 출력 품질 검증."""
    findings = []

    # L3-01: LLM 본문 [AGR-*] ID가 부록 A에 존재
    appendix_a_set = set(parser.appendix_a_ids)
    if parser.llm_agr_ids:
        invalid = parser.llm_agr_ids - appendix_a_set
        if not invalid:
            findings.append(Finding("L3-01", 3,
                "LLM 인용 Agreement ID 전부 부록 A에 존재",
                "PASS", "100%", f"{len(parser.llm_agr_ids)}건 전부 유효"))
        else:
            findings.append(Finding("L3-01", 3,
                "LLM 인용 Agreement ID 일부 부록 A에 미존재",
                "WARN", "100%",
                f"미존재 {len(invalid)}건: {list(invalid)[:5]}",
                detail="LLM 환각 또는 부록 누락 가능성"))
    else:
        findings.append(Finding("L3-01", 3,
            "LLM 본문에 Agreement ID 인용 없음",
            "WARN", "> 0건", "0건"))

    # L3-04: LaTeX 잔존 ($...$)
    body_text = "\n".join(parser.sections.get(i, "") for i in range(6))
    latex_matches = re.findall(r'\$[^$]+\$', body_text)
    if not latex_matches:
        findings.append(Finding("L3-04", 3,
            "LaTeX 잔존 없음", "PASS", "0건", "0건"))
    else:
        findings.append(Finding("L3-04", 3,
            "LaTeX 잔존 발견",
            "WARN", "0건", f"{len(latex_matches)}건",
            detail=f"샘플: {latex_matches[:3]}"))

    # L3-05: 6개 섹션(§0~§5) 전부 비어있지 않음
    empty_sections = [i for i in range(6) if not parser.sections.get(i, "").strip()]
    present_count = 6 - len(empty_sections)
    if present_count == 6:
        findings.append(Finding("L3-05", 3,
            "§0~§5 전부 내용 있음",
            "PASS", "6/6", "6/6"))
    else:
        findings.append(Finding("L3-05", 3,
            "일부 섹션 비어있음",
            "FAIL", "6/6", f"{present_count}/6",
            detail=f"빈 섹션: §{empty_sections}"))

    # L3-06: 다른 블록명 혼입
    other_blocks = [bid for bid in BLOCK_IDS if bid != parser.block_id]
    contaminations = []
    for bid in other_blocks:
        # 블록 ID 직접 언급 (비교 맥락이 아닌 곳에서)
        # 부록이나 헤더 제외한 본문(§0~§5)에서만 확인
        count = body_text.count(bid)
        if count > 2:  # 2회 이하는 비교 언급 허용
            contaminations.append((bid, count))

    if not contaminations:
        findings.append(Finding("L3-06", 3,
            "다른 블록명 혼입 없음", "PASS", "0건", "0건"))
    else:
        findings.append(Finding("L3-06", 3,
            "다른 블록명 과다 언급",
            "WARN", "0건",
            f"{len(contaminations)}개 블록",
            detail=str(contaminations)))

    # L3-03: §0 수치가 헤더와 일치 (간접 확인)
    sec0 = parser.sections.get(0, "")
    header_agr = parser.header.get("agreement_count")
    if header_agr and sec0:
        if str(header_agr) in sec0:
            findings.append(Finding("L3-03", 3,
                "§0에 Agreement 건수 포함",
                "PASS", str(header_agr), "본문에 포함"))
        else:
            findings.append(Finding("L3-03", 3,
                "§0에 Agreement 건수 미포함",
                "WARN", str(header_agr), "본문에 미포함"))

    return findings


# ═══════════════════════════════════════════════════════════════
#  Layer 4: 커버리지 검증
# ═══════════════════════════════════════════════════════════════

def layer4_coverage(parser: BlockReportParser) -> list[Finding]:
    """L4-01 ~ L4-04: 커버리지 검증. L4-02 는 본문 VDB 태그 ↔ 부록 C 태그 매칭이다."""
    findings = []

    # L4-01: §1/§5의 FFS 용어 언급 수를 헤더 건수와 대조한다.
    ffs_count = parser.header.get("ffs_count")
    if ffs_count is None:
        findings.append(Finding("L4-01-header", 4, "FFS 헤더 수치 누락", "FAIL"))
    elif ffs_count > 0:
        sec1 = parser.sections.get(1, "")
        sec5 = parser.sections.get(5, "")
        combined = sec1 + sec5
        ffs_mentions = len(re.findall(r'FFS|미확정|ffs', combined, re.IGNORECASE))
        # FFS가 있으면 §1이나 §5의 언급 수를 헤더 건수의 50%와 대조한다.
        if ffs_mentions >= ffs_count * 0.5:  # 최소 50% (각 FFS를 한 번씩 언급하면 100%)
            findings.append(Finding("L4-01", 4,
                "§1/§5 FFS 언급 수 기준 충족",
                "PASS", f"≥ {ffs_count}건의 50%", f"FFS 언급 {ffs_mentions}회"))
        else:
            findings.append(Finding("L4-01", 4,
                "§1/§5 FFS 언급 수 기준 미달",
                "WARN", f"≥ {ffs_count}건의 50%", f"FFS 언급 {ffs_mentions}회"))
    else:
        findings.append(Finding("L4-01", 4,
            "FFS Agreement 없음 — 인용률 검증 생략",
            "PASS", detail="ffs_count=0"))

    # L4-02: 본문(§0~§5)의 VDB 태그가 부록 C 의 태그와 맞는가.
    # 본문 태그가 부록 태그와 같거나, 부록 태그가 본문 태그에 `-절번호` 를 붙인 것이면 맞는 것으로 본다
    # (본문이 절 번호 없이 문서만 인용한 경우). 종류(TS · CR · TR · TDoc)가 다르면 맞지 않는다.
    body_tags = parser.llm_vdb_tags
    appendix_tags = parser.appendix_c_vdb_tags
    if body_tags:
        unmatched = sorted(t for t in body_tags
                           if t not in appendix_tags
                           and not any(a.startswith(t + "-") for a in appendix_tags))
        if not appendix_tags:
            findings.append(Finding("L4-02", 4,
                "본문 VDB 태그가 있으나 부록 C 에 VDB 태그 없음",
                "WARN", "부록 C 태그 > 0건", "0건",
                detail=f"본문 태그 {len(body_tags)}건"))
        elif not unmatched:
            findings.append(Finding("L4-02", 4,
                "본문 VDB 태그 전부 부록 C 에 매칭",
                "PASS", "100%", f"{len(body_tags)}건 전부 매칭"))
        else:
            findings.append(Finding("L4-02", 4,
                "본문 VDB 태그 일부 부록 C 에 없음",
                "WARN", "100%",
                f"미매칭 {len(unmatched)}/{len(body_tags)}건: {unmatched[:5]}",
                detail="LLM 이 검색 결과에 없는 출처를 인용했거나 부록 누락"))
    else:
        findings.append(Finding("L4-02", 4,
            "본문에 VDB 태그 인용 없음 — 매칭 검증 생략",
            "PASS", detail=f"부록 C 태그 {len(appendix_tags)}건"))

    # L4-03: CR/TR 건수 반영
    cr_total = parser.header.get("cr_count")
    tr_count = parser.header.get("tr_count")
    if cr_total is None or tr_count is None:
        findings.append(Finding("L4-03-header", 4, "CR/TR 헤더 수치 누락", "FAIL",
                                detail="필수 헤더를 파싱한 뒤 건수와 본문을 대조한다"))
    cr_total = cr_total or 0
    tr_count = tr_count or 0
    sec3 = parser.sections.get(3, "")
    sec4 = parser.sections.get(4, "")

    if cr_total > 0:
        if sec3 and "(블록 관련 CR 없음)" not in sec3:
            findings.append(Finding("L4-03a", 4,
                "CR 데이터 §3에 반영",
                "PASS", f"CR 총 {cr_total}건", "§3 내용 있음"))
        else:
            findings.append(Finding("L4-03a", 4,
                "CR 데이터 있으나 §3 비어있음",
                "FAIL", f"CR 총 {cr_total}건", "§3 내용 없음"))

    if tr_count > 0:
        if sec4 and "(블록 관련 TR 없음)" not in sec4:
            findings.append(Finding("L4-03b", 4,
                "TR 데이터 §4에 반영",
                "PASS", f"TR {tr_count}건", "§4 내용 있음"))
        else:
            findings.append(Finding("L4-03b", 4,
                "TR 데이터 있으나 §4 비어있음",
                "FAIL", f"TR {tr_count}건", "§4 내용 없음"))

    # L4-04: VDB 4개 컬렉션 부록 C에 존재
    header_collections = {"vdb_tdoc": "ran1_tdoc_chunks", "vdb_ts": "ran1_ts_sections",
                          "vdb_cr": "ran1_cr_chunks", "vdb_tr": "ran1_tr_sections"}
    missing_headers = [key for key in header_collections if parser.header.get(key) is None]
    if missing_headers:
        findings.append(Finding("L4-04-header", 4, "VDB 헤더 수치 누락", "FAIL",
                                detail="누락 필드: " + ", ".join(missing_headers)))
    # 미회수 수치는 위에서 FAIL로 남기고, 실제로 읽은 양수 헤더의 컬렉션을 대조한다.
    used_colls = {collection for key, collection in header_collections.items()
                  if parser.header.get(key) is not None and parser.header[key] > 0}

    if used_colls:
        missing = used_colls - parser.appendix_c_collections
        if not missing:
            findings.append(Finding("L4-04", 4,
                "사용된 VDB 컬렉션 전부 부록 C에 존재",
                "PASS", f"{len(used_colls)}개", f"{len(parser.appendix_c_collections)}개"))
        else:
            findings.append(Finding("L4-04", 4,
                "VDB 컬렉션 부록 C 누락",
                "WARN", f"{len(used_colls)}개", f"누락: {missing}"))
    elif not missing_headers:
        findings.append(Finding("L4-04", 4,
            "VDB 미사용 — 부록 C 검증 생략",
            "PASS", detail="VDB 0건"))

    return findings


# ═══════════════════════════════════════════════════════════════
#  결과 출력
# ═══════════════════════════════════════════════════════════════

def print_findings(block_id: str, findings: list[Finding]):
    """검증 결과 콘솔 출력."""
    icons = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌"}

    print(f"\n{'─'*60}")
    print(f"  {block_id} 검증 결과")
    print(f"{'─'*60}")

    for f in sorted(findings, key=lambda x: (x.layer, x.check_id)):
        icon = icons.get(f.severity, "?")
        line = f"  {icon} [{f.check_id}] L{f.layer} {f.description}"
        if f.expected and f.actual:
            line += f" — 기대: {f.expected}, 실제: {f.actual}"
        elif f.detail:
            line += f" — {f.detail}"
        print(line)

    pass_c = sum(1 for f in findings if f.severity == "PASS")
    warn_c = sum(1 for f in findings if f.severity == "WARN")
    fail_c = sum(1 for f in findings if f.severity == "FAIL")
    total = len(findings)
    print(f"\n  합계: {total}건 — ✅ {pass_c} PASS / ⚠️ {warn_c} WARN / ❌ {fail_c} FAIL")


def save_json_result(validations: list[BlockValidation], output_path: Path):
    """검증 결과를 JSON으로 저장."""
    result = {
        "summary": {
            "total_blocks": sum(v.block_id != "CROSS-BLOCK" for v in validations),
            "total_findings": sum(len(v.findings) for v in validations),
            "total_pass": sum(v.pass_count for v in validations),
            "total_warn": sum(v.warn_count for v in validations),
            "total_fail": sum(v.fail_count for v in validations),
        },
        "blocks": {}
    }
    for v in validations:
        result["blocks"][v.block_id] = {
            "pass": v.pass_count,
            "warn": v.warn_count,
            "fail": v.fail_count,
            "findings": [
                {
                    "check_id": f.check_id,
                    "layer": f.layer,
                    "severity": f.severity,
                    "description": f.description,
                    "expected": f.expected,
                    "actual": f.actual,
                    "detail": f.detail,
                }
                for f in v.findings
            ]
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output_path, result)
    print(f"\n📄 검증 결과 저장: {output_path}")


# ═══════════════════════════════════════════════════════════════
#  보고서 파일 탐색
# ═══════════════════════════════════════════════════════════════

def find_report_files(meeting: str, block_id: str | None = None,
                      report_dir: Path = DEFAULT_REPORT_DIR) -> dict[str, Path]:
    """미팅에 해당하는 보고서 파일 탐색."""
    meeting_safe = meeting.replace("#", "").replace(" ", "_")
    found = {}

    if not report_dir.exists():
        print(f"⚠️ 보고서 디렉토리 없음: {report_dir}")
        return found

    with os.scandir(report_dir) as entries:
        candidates = sorted(entries, key=lambda entry: entry.name)
    for entry in candidates:
        if not entry.name.startswith(meeting_safe + "_") or not entry.name.endswith(".md"):
            continue
        # 파일명에서 블록 ID 추출: RAN1122b_RX_D_*.md
        for bid in BLOCK_IDS:
            bid_safe = bid.replace("-", "_")
            if f"_{bid_safe}_" in entry.name:
                if block_id is None or bid == block_id:
                    f = Path(entry.path)
                    if not entry.is_file():
                        raise ValueError(f"보고서 파일을 읽을 수 없습니다: {f}")
                    if bid in found:
                        raise ValueError(f"{bid} 보고서가 둘 이상입니다: {found[bid].name}, {f.name}")
                    found[bid] = f
                break

    return found


# ═══════════════════════════════════════════════════════════════
#  메인
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="블록 보고서 검수 자동화 (Layer 1~4)")
    parser.add_argument("--meeting", required=True, help='미팅 번호 (예: "RAN1#122b")')
    parser.add_argument("--block", choices=BLOCK_IDS, help="단일 블록 검증 (예: RX-D)")
    parser.add_argument("--report-dir", type=str, help="보고서 디렉토리 (기본: logs/capability/answer/reports/block)")
    parser.add_argument("--skip-neo4j", action="store_true", help="Neo4j 없이 실행 (L1 KG 검증 생략)")
    parser.add_argument("--output", type=str, help="결과 JSON 저장 경로")
    args = parser.parse_args()

    meeting = args.meeting
    report_dir = Path(args.report_dir) if args.report_dir else DEFAULT_REPORT_DIR

    # 보고서 파일 탐색
    try:
        report_files = find_report_files(meeting, args.block, report_dir)
    except (OSError, ValueError) as exc:
        print(f"❌ 보고서 탐색 실패: {exc}")
        return 1
    if not report_files:
        print(f"❌ '{meeting}' 보고서 파일을 찾을 수 없습니다 (경로: {report_dir})")
        return 1

    print(f"📋 검증 대상: {len(report_files)}개 블록 보고서")
    for bid, path in sorted(report_files.items()):
        print(f"    {bid}: {path.name}")

    # KG 대조 생략은 --skip-neo4j로 선택한다. 연결 실패는 결과에 남긴다.
    neo4j_driver = None
    try:
        kg_error = None
        if not args.skip_neo4j:
            try:
                from neo4j import GraphDatabase
                neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=credentials.neo4j_auth())
                neo4j_driver.verify_connectivity()
                print("✅ Neo4j 연결 성공")
            except Exception as exc:
                kg_error = str(exc)
                print(f"❌ Neo4j 연결 실패: {exc}")
        return _validate_report_set(args, report_files, report_dir,
                                    neo4j_driver if kg_error is None else None, kg_error)
    finally:
        if neo4j_driver is not None:
            neo4j_driver.close()


def _validate_report_set(args, report_files, report_dir, neo4j_driver, kg_error):
    """선택한 보고서의 입력·조회 결과를 대조하고 검사 범위와 실패를 저장한다."""
    meeting = args.meeting

    # 각 블록 파싱 + Layer 1/3/4 검증
    parsers = {}
    validations = []

    for bid, path in sorted(report_files.items()):
        print(f"\n{'='*60}")
        print(f"  {bid} 검증 시작")
        print(f"{'='*60}")

        try:
            p = BlockReportParser(path)
            parsers[bid] = p
        except Exception as e:
            print(f"  ❌ 파싱 실패: {e}")
            validations.append(BlockValidation(bid, [
                Finding("PARSE", 0, f"보고서 파싱 실패: {e}", "FAIL")
            ]))
            continue

        findings = []
        if p.block_id != bid:
            findings.append(Finding("INPUT-block", 0, "보고서 블록과 요청 블록 불일치", "FAIL",
                                    expected=bid, actual=p.block_id or "헤더 없음"))
        if p.meeting != meeting:
            findings.append(Finding("INPUT-meeting", 0, "보고서 회의와 요청 회의 불일치", "FAIL",
                                    expected=meeting, actual=p.meeting or "헤더 없음"))
        if kg_error is not None:
            findings.append(Finding("L1-KG", 1, f"KG 연결 실패: {kg_error}", "FAIL"))
        elif args.skip_neo4j:
            findings.append(Finding("L1-KG", 1, "--skip-neo4j: KG 대조를 명시적으로 생략", "WARN"))

        block_cfg = None
        if not args.skip_neo4j:
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                from generate_block_report import load_block_config
                block_cfg = load_block_config(bid)
                if not isinstance(block_cfg, dict) or not block_cfg:
                    raise ValueError("블록 설정은 비어 있지 않은 객체여야 합니다")
            except Exception as exc:
                findings.append(Finding("L1-config", 1, f"블록 설정 읽기 실패: {exc}", "FAIL"))
                block_cfg = None

        # Layer 1
        findings.extend(layer1_data_integrity(p, neo4j_driver, block_cfg))

        # Layer 3
        findings.extend(layer3_llm_quality(p))

        # Layer 4
        findings.extend(layer4_coverage(p))

        v = BlockValidation(bid, findings)
        validations.append(v)
        print_findings(bid, findings)

    # Layer 2: 블록 간 교차 검증 (2개 이상일 때)
    if len(parsers) >= 2:
        print(f"\n{'='*60}")
        print(f"  Layer 2: 블록 간 교차 검증 ({len(parsers)}개 블록)")
        print(f"{'='*60}")
        l2_findings = layer2_cross_block(parsers, neo4j_driver, meeting)
        # 교차 검증 결과는 별도 블록으로 저장
        l2_validation = BlockValidation("CROSS-BLOCK", l2_findings)
        validations.append(l2_validation)
        print_findings("CROSS-BLOCK", l2_findings)

    # 최종 요약
    total_findings = sum(len(v.findings) for v in validations)
    total_pass = sum(v.pass_count for v in validations)
    total_warn = sum(v.warn_count for v in validations)
    total_fail = sum(v.fail_count for v in validations)

    print(f"\n{'═'*60}")
    print(f"  최종 요약: {len(report_files)}개 블록, {total_findings}건 검사")
    print(f"  ✅ {total_pass} PASS / ⚠️ {total_warn} WARN / ❌ {total_fail} FAIL")
    print(f"{'═'*60}")

    # JSON 저장
    output_path = Path(args.output) if args.output else (
        report_dir / f"validation_{meeting.replace('#', '').replace(' ', '_')}.json"
    )
    save_json_result(validations, output_path)

    return 1 if total_fail > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
