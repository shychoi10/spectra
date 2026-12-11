#!/usr/bin/env python3
"""기존 654 Cypher CQ의 지식 표현 검증 범위를 재현 가능하게 분류한다.

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: 구조·근거 탐색과 규범적 도메인 규칙 평가를 각각 측정한다.
Cycle: authored phase1~5 CQ + core schema → 규칙 기반 inventory/대표 검토.
배경: query 실행 성공만으로 의미 정확성이나 규칙 추론을 입증하지 않는다.
사용: python3 scripts/common/ontology/review_cq_competency.py --out /tmp/cq-competency.json
LLM 호출: 없음. 자동분류는 의미 정답의 사람 평가로 간주하지 않는다.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(PROJECT_ROOT / 'scripts/common'))
from common import axis
DOMAIN_CLASSES = {'RRCParameter', 'CapabilityItem', 'Feature', 'Procedure', 'PerformanceRequirement', 'ConformanceTest'}
RULE_TERMS = {'precondition', 'postcondition', 'appliesUnder', 'hasCondition', 'conditionOperator', 'thresholdValue', 'quantityValue', 'measurementUnit', 'validFrom', 'validUntil', 'requiresCapability', 'hasTransition', 'initialState', 'nextState', 'verifiesRequirement'}


def classify(query, phase):
    classes = set(re.findall(r'\([A-Za-z_0-9 ]*:\s*([A-Za-z_]\w*)', query))
    # Entity-integrity queries intentionally enumerate labels as strings.
    domains = {c for c in DOMAIN_CLASSES if re.search(r'\b' + c + r'\b', query)}
    properties = set(re.findall(r'\b[A-Za-z_]\w*\.([A-Za-z_]\w*)', query))
    relationships = set()
    for rel in re.findall(r'\[([^\]]+)\]', query):
        relationships.update(re.findall(r'(?:[:|])\s*([A-Za-z_]\w*)', rel))
    if domains:
        primary = 'domain_entity_registry_and_bridges'
    elif 'TechnicalReport' in classes or 'TRImpact' in classes:
        primary = 'study_report_and_asserted_impact'
    elif phase == 4:
        primary = 'change_document_and_decision_provenance'
    elif classes & {'Section', 'TSTable', 'TSFigure'}:
        primary = 'spec_structure_and_references'
    elif classes & {'Resolution', 'Agreement', 'Conclusion', 'WorkingAssumption'}:
        primary = 'meeting_decision_and_contribution_links'
    elif relationships & {'REVISED_TO', 'IS_REVISION_OF', 'REPLY_TO', 'REPLY_IN'}:
        primary = 'document_revision_or_reply_navigation'
    else:
        primary = 'document_metadata_lookup_and_aggregation'
    flags = {
        'aggregate_or_statistic': bool(re.search(r'\b(count|sum|avg|min|max)\s*\(', query, re.I)),
        'lexical_text_filter': bool(re.search(r'\bCONTAINS\b|\bSTARTS WITH\b|\bENDS WITH\b|=~', query, re.I)),
        'release_or_revision_navigation': bool(re.search(r'specRelease|targetRelease|introducedInRelease|evolvesAcrossRelease|REVISED_TO|IS_REVISION_OF|replacedByFeature', query)),
        'unstructured_rationale_or_study_text': bool(properties & {'reasonForChange', 'summaryOfChange', 'impactDescription', 'scope', 'conclusions'}),
        'variable_length_path': bool(re.search(r'\[[^\]]*\*[^\]]*\]', query)),
        'case_or_numeric_transformation': bool(re.search(r'\bCASE\b|\b(round|ceil|sqrt|sum|avg)\s*\(', query, re.I)),
        'structured_normative_rule_evaluation': bool(properties & RULE_TERMS or relationships & RULE_TERMS),
    }
    return primary, flags, sorted(classes | domains), sorted(relationships), sorted(properties)


def review(root):
    items, inputs = [], []
    for wg in range(1, 6):
        for phase in range(1, 6):
            path = axis.tree_path('logs', wg=f'RAN{wg}', phase=phase, root=root) / 'cq_test_dataset.json'
            source = path.read_text(); data = json.loads(source)
            inputs.append({'path': str(path.relative_to(root)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
            for q in data['questions']:
                query = q['cypher']
                primary, flags, classes, relationships, properties = classify(query, phase)
                needle = json.dumps(q['id'], ensure_ascii=False)
                start = source.find('"id": ' + needle)
                items.append({'id': f'RAN{wg}/P{phase}/{q["id"]}', 'wg': f'RAN{wg}', 'phase': phase,
                              'path': str(path.relative_to(root)), 'line': source[:start].count('\n') + 1,
                              'question': q.get('question', q.get('description', '')),
                              'querySha256': hashlib.sha256(query.encode()).hexdigest(),
                              'primary': primary, 'flags': flags, 'classes': classes,
                              'relationships': relationships, 'properties': properties})
    schema_path = root / 'ontology/schema/tdoc-ontology.ttl'
    import rdflib
    from rdflib.namespace import OWL, RDF
    graph = rdflib.Graph().parse(schema_path)
    ns = 'https://w3id.org/spectra#'
    predicates = sorted({str(s).removeprefix(ns) for kind in (OWL.ObjectProperty, OWL.DatatypeProperty) for s in graph.subjects(RDF.type, kind) if str(s).startswith(ns)})
    return {'schema': 1, 'method': 'deterministic query-feature taxonomy; overlapping flags are not mutually exclusive; manual source comparison is separately recorded in ontology_competency_review.md',
            'inputs': inputs, 'coreSchema': {'path': str(schema_path.relative_to(root)), 'sha256': hashlib.sha256(schema_path.read_bytes()).hexdigest(), 'namedPropertyCount': len(predicates), 'presentRuleTerms': sorted(set(predicates) & RULE_TERMS)},
            'count': len(items), 'primaryCounts': dict(Counter(x['primary'] for x in items)),
            'phaseCounts': dict(Counter(x['phase'] for x in items)),
            'flagCounts': {flag: sum(x['flags'][flag] for x in items) for flag in items[0]['flags']},
            'items': items}


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--out', type=Path, required=True); args = parser.parse_args()
    report = review(PROJECT_ROOT)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('count', 'primaryCounts', 'phaseCounts', 'flagCounts', 'coreSchema')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
