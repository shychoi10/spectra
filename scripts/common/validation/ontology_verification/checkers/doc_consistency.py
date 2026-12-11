#!/usr/bin/env python3
"""온톨로지 클래스와 Phase 표기를 설계 문서·README와 대조한다."""
import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import Set, List
import rdflib
from rdflib import RDF, OWL


@dataclass
class DocConsistencyResult:
    """Result of documentation consistency check."""
    passed: bool
    message: str
    ttl_classes: Set[str] = field(default_factory=set)
    doc_classes: Set[str] = field(default_factory=set)
    missing_in_docs: Set[str] = field(default_factory=set)
    missing_in_ttl: Set[str] = field(default_factory=set)
    phase_mismatches: List[str] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)


def check_doc_consistency(ttl_path: Path, project_root: Path) -> DocConsistencyResult:
    """문서의 명시적인 클래스 선언과 TTL의 Phase 주석을 대조한다.

    문서에서 선언한 클래스는 TTL에 있어야 하고, TTL의 Phase 표기는
    ontology/README.md에 있어야 한다. 누락과 읽기 오류는 실패로 반환한다.
    과거 Phase별 클래스·속성 건수는 이 검사에 포함하지 않는다.
    """
    try:
        g = rdflib.Graph()
        g.parse(ttl_path, format='turtle')

        issues = []
        phase_mismatches = []

        # Extract TTL classes (exclude blank nodes)
        ttl_classes = set()
        for s in g.subjects(RDF.type, OWL.Class):
            if isinstance(s, rdflib.BNode):
                continue
            local_name = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            ttl_classes.add(local_name)

        # 명시 선언은 TTL과 독립적으로 수집하고, 일반 문구는 알려진 클래스만 센다.
        doc_classes = _extract_doc_classes(project_root, ttl_classes)

        # Check 1: Classes in docs but not in TTL
        missing_in_ttl = doc_classes - ttl_classes
        if missing_in_ttl:
            issues.append(f"Classes in docs but not in TTL: {', '.join(sorted(missing_in_ttl))}")

        # Check 2: Phase annotations consistency
        phase_issues = _check_phase_annotations(ttl_path, project_root)
        phase_mismatches.extend(phase_issues)

        passed = len(issues) == 0 and len(phase_mismatches) == 0

        if passed:
            message = f"Documentation consistent ({len(ttl_classes)} TTL classes, {len(doc_classes)} doc references)"
        else:
            total_issues = len(issues) + len(phase_mismatches)
            message = f"Documentation inconsistencies: {total_issues} issue(s)"

        return DocConsistencyResult(
            passed=passed,
            message=message,
            ttl_classes=ttl_classes,
            doc_classes=doc_classes,
            missing_in_docs=ttl_classes - doc_classes,
            missing_in_ttl=missing_in_ttl,
            phase_mismatches=phase_mismatches,
            issues=issues
        )

    except Exception as e:
        return DocConsistencyResult(
            passed=False,
            message=f"Doc consistency check failed: {str(e)}",
            issues=[str(e)]
        )


def _extract_doc_classes(project_root: Path, known_classes: Set[str]) -> Set[str]:
    """Extract class names mentioned in spec documentation.

    명시적인 클래스 선언은 known_classes와 무관하게 수집한다.
    일반 문구의 대문자 단어는 TTL에 있는 이름만 참조로 센다.
    """
    doc_classes = set()

    # Spec files to scan (+ ontology README 클래스 표)
    spec_patterns = [
        'docs/tsg/RAN/formal/RAN[1-5]/phase-*/design-spec/*.md',
        'ontology/README.md',
    ]

    # Class name patterns
    class_patterns = [
        r'\b([A-Z][a-zA-Z]+(?:Item|Group|Pack|Report|Note|Figure|Table|Chart|Section|Resolution|Summary|Impact)?)\b',
        r'`([A-Z][a-zA-Z]+)`',
        r':([A-Z][a-zA-Z]+)\b',
    ]

    for pattern in spec_patterns:
        for spec_file in project_root.glob(pattern):
            content = spec_file.read_text(encoding='utf-8')
            doc_classes.update(_declared_doc_classes(content))
            for cls_pattern in class_patterns:
                matches = re.findall(cls_pattern, content)
                doc_classes.update(match for match in matches if match in known_classes)

    return doc_classes


def _declared_doc_classes(content: str) -> Set[str]:
    """문서의 클래스 열, 명시 클래스 제목, Turtle 클래스 선언을 읽는다."""
    classes = set()
    identifier = r'(?:tdoc:|:)?([A-Za-z_][A-Za-z0-9_]*)'

    def plain(text: str) -> str:
        text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
        return re.sub(r'[`*]', '', text).strip()

    def cell_classes(cell: str) -> Set[str]:
        cell = re.sub(r'<br\s*/?>', ',', cell, flags=re.IGNORECASE)
        cell = re.sub(r'\([^)]*\)', '', plain(cell))
        names = set()
        for token in re.split(r'[,/;·]', cell):
            match = re.fullmatch(identifier, token.strip())
            if match:
                names.add(match.group(1))
        return names

    class_columns = []
    pending_columns = []
    header_width = 0
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith('|'):
            cells = re.split(r'(?<!\\)\|', stripped.strip('|'))
            headers = [i for i, cell in enumerate(cells)
                       if plain(cell).casefold() in ('class', 'classes', '클래스', '클래스명', '상위 클래스', 'parent class')]
            if all(re.fullmatch(r'\s*:?-{3,}:?\s*', cell) for cell in cells):
                class_columns = pending_columns if len(cells) == header_width else []
                pending_columns = []
            elif headers:
                pending_columns = headers
                header_width = len(cells)
                class_columns = []
            elif class_columns:
                for column in class_columns:
                    if column < len(cells):
                        classes.update(cell_classes(cells[column]))
            else:
                pending_columns = []
        else:
            class_columns = []
            pending_columns = []
        if stripped.startswith('#'):
            heading = re.sub(r'^#+\s*', '', stripped)
            heading = re.sub(r'^\d+(?:\.\d+)*[.)]?\s+', '', plain(heading))
            for pattern in (rf'{identifier}\s+(?:클래스|[Cc]lass)(?:\s+(?:정의|속성))?(?:\s*\([^)]*\))?',
                            rf'(?:클래스|[Cc]lass)(?:\s*:\s*|\s+){identifier}(?:\s*\([^)]*\))?'):
                match = re.fullmatch(pattern, heading)
                if match:
                    classes.add(match.group(1))

    # 주석과 RDF 문자열 안의 예시는 클래스 선언으로 읽지 않는다.
    literals = (r'(?<!\w)(?:'
                r'"""(?:\\.|(?!""")[\s\S])*"""'
                r"|'''(?:\\.|(?!''')[\s\S])*'''"
                r'|"(?:\\.|[^"\\\r\n])*"'
                r"|'(?:\\.|[^'\\\r\n])*'"
                r'|(?<!\S)#[^\n]*)')
    turtle = re.sub(literals, lambda match: '\n' * match.group().count('\n'), content)
    classes.update(re.findall(r'^\s*(?:[A-Za-z_][A-Za-z0-9_.-]*:|:)([A-Za-z_][A-Za-z0-9_]*)'
                              r'\s+(?:a|rdf:type)\s+(?:owl:[A-Za-z_][A-Za-z0-9_]*\s*,\s*)*owl:Class\b',
                              turtle, flags=re.MULTILINE))
    return classes


def _check_phase_annotations(ttl_path: Path, project_root: Path) -> List[str]:
    """TTL의 Phase 주석 중 README에 없는 번호를 반환한다. 읽기 오류는 호출자에게 전달한다."""
    issues = []

    content = ttl_path.read_text(encoding='utf-8')
    ttl_phases = set(re.findall(r'#\s*Phase-(\d+)', content))
    readme_path = project_root / 'ontology' / 'README.md'
    readme_content = readme_path.read_text(encoding='utf-8')
    readme_phases = set(re.findall(r'[Pp]hase-(\d+)', readme_content))
    missing_phases = ttl_phases - readme_phases
    if missing_phases:
        issues.append(f"TTL has Phase-{', '.join(sorted(missing_phases))} annotations not in README")
    return issues
