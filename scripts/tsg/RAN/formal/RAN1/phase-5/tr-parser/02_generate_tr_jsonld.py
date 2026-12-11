#!/usr/bin/env python3
"""
Phase-5 Step-1: JSON-LD 인스턴스 생성
- TechnicalReport 인스턴스 생성
- TRImpact 인스턴스 생성
- 동적 Spec 인스턴스 생성 (Phase-1에 없는 경우). Section 은 만들지 않는다(create_dynamic_instances 참조)

Spec 참조: docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 생성한다.
LLM 호출: 없음.
"""

from __future__ import annotations

import json
import csv
import sys
import tempfile
from pathlib import Path
from datetime import datetime

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]

_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, evidence_instance, write_study_assertions_document  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import publish_text_set  # noqa: E402
PARSED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN1"
IMPACT_CSV = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN1" / "tr_impact_mapping.csv"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN1"

# Phase-1/3 인스턴스 경로 (동적 생성 확인용)
PHASE1_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-1" / "RAN1"
PHASE3_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-3" / "RAN1"

# specTitle 매핑 파일 (Phase-1/4/5 공통 사용)
SPEC_TITLES_FILE = PROJECT_ROOT / "ontology" / "input" / "spec_titles.json"

# JSON-LD Context
CONTEXT = {
    "@vocab": "https://w3id.org/spectra#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "trNumber": {"@type": "xsd:string"},
    "trVersion": {"@type": "xsd:string"},
    "trTitle": {"@type": "xsd:string"},
    "trStatus": {"@type": "xsd:string"},
    "scope": {"@type": "xsd:string"},
    "conclusions": {"@type": "xsd:string"},
    "studyItemRpNumber": {"@type": "xsd:string"},
    "workItemRpNumber": {"@type": "xsd:string"},
    "targetRelease": {"@type": "@id"},
    "trImpactId": {"@type": "xsd:string"},
    "impactType": {"@type": "xsd:string"},
    "affectedSection": {"@type": "xsd:string"},
    "impactDescription": {"@type": "xsd:string"},
    "hasTRImpact": {"@type": "@id"},
    "impactOfTR": {"@type": "@id"},
    "impactsSpec": {"@type": "@id"},
    "impactsSection": {"@type": "@id"},
    "specNumber": {"@type": "xsd:string"},
    "sectionNumber": {"@type": "xsd:string"},
    "referencesTR": {"@type": "@id"}
}


def load_tr_metadata() -> list:
    """파싱된 TR 메타데이터 로드"""
    metadata_file = PARSED_DIR / "tr_metadata.json"
    with open(metadata_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['technicalReports']


def _check_columns(row: dict, path) -> None:
    """헤더보다 열이 많은 CSV 행은 SystemExit를 발생시킨다.

    DictReader는 헤더에 대응하지 않는 추가 값을 None 키에 저장한다.
    이를 검사해 impactDescription 뒤의 추가 값이 누락된 채 처리되는 것을 막는다.
    """
    if None in row:
        raise SystemExit(f"{path}: CSV 헤더보다 열이 많은 행(따옴표 없는 쉼표를 확인하세요) — {row}")


def load_impact_mapping() -> list:
    """TR-TS 영향 관계 CSV 로드"""
    impacts = []
    with open(IMPACT_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            _check_columns(row, IMPACT_CSV)
            impacts.append(row)
    return impacts


def generate_tr_id(tr_number: str) -> str:
    """
    TechnicalReport ID 생성
    Spec Step 7 §4.3: tr:{trNumber} (예: tr:38.769)
    """
    return f"tr:{tr_number}"


def generate_tr_impact_id(tr_number: str, spec_number: str, section_number: str = None) -> str:
    """
    TRImpact ID 생성
    Spec Step 7 §7.2: trimpact:{trNumber}-{specNumber}[-S{sectionNumber}]
    접두어 trimpact: 는 Spec Step 7 §4.3 의 impact: 와 다르다.
    """
    base_id = f"trimpact:{tr_number}-{spec_number}"
    if section_number:
        base_id += f"-S{section_number}"
    return base_id


def generate_release_id(release: str) -> str:
    """Release ID 생성 (Phase-1 패턴 재사용)"""
    if not release:
        return None
    # Rel-18 -> release:Rel-18
    return f"release:{release}"


def generate_spec_id(spec_number: str) -> str:
    """Spec ID 생성 (Phase-1 패턴 재사용)"""
    return f"spec:{spec_number}"


def create_technical_report_instance(tr: dict, impact_ids: list) -> dict:
    """
    TechnicalReport JSON-LD 인스턴스 생성

    Spec §6.1 TechnicalReport 인스턴스 생성:
    - 필수: trNumber, trVersion, trTitle, trStatus
    - 선택: scope, conclusions, targetRelease
    """
    instance = {
        "@id": generate_tr_id(tr['trNumber']),
        "@type": "TechnicalReport",
        "trNumber": tr['trNumber'],
        "trVersion": tr['trVersion'],
        "trTitle": tr['trTitle'],
        "trStatus": tr['trStatus']
    }

    # 선택 속성
    if tr.get('scope'):
        instance['scope'] = tr['scope']

    if tr.get('conclusions'):
        instance['conclusions'] = tr['conclusions']

    if tr.get('targetRelease'):
        instance['targetRelease'] = generate_release_id(tr['targetRelease'])

    # Spec §3.1 #7~#8: RP 번호
    if tr.get('studyItemRpNumber'):
        instance['studyItemRpNumber'] = tr['studyItemRpNumber']
    if tr.get('workItemRpNumber'):
        instance['workItemRpNumber'] = tr['workItemRpNumber']

    # Claim ownership includes explicit pending NoChange assertions.
    if impact_ids:
        instance['hasTRImpact'] = impact_ids

    # referencesTR 관계 (TTL: referencesTR / referencedByTR)
    refs = tr.get('referencesTR', [])
    if refs:
        instance['referencesTR'] = [generate_tr_id(ref) for ref in refs]

    return instance


def create_tr_impact_instance(impact: dict) -> dict:
    """
    TRImpact JSON-LD 인스턴스 생성

    Spec §7.2 TRImpact 인스턴스 생성:
    - NoChange를 포함한 원래 주장과 근거 상태를 보존
    - 필수: trImpactId, impactType, impactOfTR; 인과/후보 대상은 근거 상태로 구분
    - 선택: impactsSection, affectedSection, impactDescription
    """
    assess_impacts(PROJECT_ROOT, "RAN1", [impact])
    tr_number = impact['trNumber']
    impact_type = impact['impactType']
    spec_number = impact.get('impactsSpec', '')
    section_number = impact.get('impactsSection', '')

    # impactsSpec 은 필수다. 비어 있으면 "spec:" 처럼 대상 없는 참조가 나가므로 멈춘다
    if not spec_number and impact_type != 'NoChange':
        raise SystemExit(f"impactsSpec 이 빈 {impact_type} 행: {impact}")

    # ID 생성
    impact_id = generate_tr_impact_id(tr_number, spec_number or "NoChange", section_number)

    instance = {
        "@id": impact_id,
        "@type": "TRImpact",
        "trImpactId": impact_id.replace("trimpact:", ""),
        "impactType": impact_type,
        "impactOfTR": generate_tr_id(tr_number),
        "impactsSpec": generate_spec_id(spec_number)
    }

    # A raw clause number identifies a retained claim, not a target edition.
    # A Section link requires a verification record for the specific target edition.
    if section_number:
        instance['affectedSection'] = section_number

    if impact.get('impactDescription'):
        instance['impactDescription'] = impact['impactDescription']

    if not spec_number:
        instance.pop("impactsSpec", None)
    return evidence_instance(PROJECT_ROOT, "RAN1", instance)


def check_existing_specs() -> set:
    """Phase-1에 존재하는 Spec 번호 집합 로드"""
    existing = set()

    specs_file = PHASE1_DIR / "specs.jsonld"
    with open(specs_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    graph = data.get('@graph') if isinstance(data, dict) else None
    if not isinstance(graph, list) or any(not isinstance(item, dict) for item in graph):
        raise ValueError(f"{specs_file}: @graph object list required")
    for item in graph:
        # Check both with and without prefix
        spec_num = item.get('specNumber') or item.get('tdoc:specNumber', '')
        if spec_num:
            existing.add(spec_num)

    return existing


def load_spec_titles() -> dict[str, str]:
    """specTitle 매핑 파일 로드 (specNumber → specTitle)

    파일 읽기·JSON 해석·specs 키 조회에 실패하면 SystemExit를 발생시킨다.
    """
    try:
        with open(SPEC_TITLES_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)['specs']
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"specTitle 매핑 파일을 읽지 못함: {SPEC_TITLES_FILE}: {e}") from e


def create_dynamic_instances(impacts: list, existing_specs: set) -> list:
    """
    동적 Spec 인스턴스 생성

    Spec §5.1: Phase-1에 없는 Spec 최소 인스턴스 생성. specTitle 매핑 파일에 제목이
    있으면 붙인다. Spec §5.2 의 동적 Section 은 만들지 않는다(아래 주석).
    """
    # specTitle 매핑 로드
    spec_titles = load_spec_titles()
    title_found = 0

    dynamic = []
    created_specs = set()

    for impact in impacts:
        if impact['impactType'] == 'NoChange':
            continue

        spec_number = impact.get('impactsSpec', '')

        # 동적 Spec 생성
        if spec_number and spec_number not in existing_specs and spec_number not in created_specs:
            spec_instance = {
                "@id": generate_spec_id(spec_number),
                "@type": "Spec",
                "specNumber": spec_number,
                "_dynamicCreated": True,
                "_createdBy": "Phase-5"
            }

            # specTitle 추가 (매핑에 있는 경우)
            if spec_number in spec_titles:
                spec_instance["specTitle"] = spec_titles[spec_number]
                title_found += 1

            dynamic.append(spec_instance)
            created_specs.add(spec_number)

        # Section은 판본 키를 포함한 variant ID로 참조한다. 해석하지 못한 impacted
        # Section에 판본 키 없는 노드를 새로 만들지 않는다. Section 연결은 판본과
        # 위치를 확인한 검토 기록으로 결정한다(create_tr_impact_instance 참조).

    if created_specs:
        print(f"   specTitle 매핑: {title_found}/{len(created_specs)}개 적용")

    return dynamic


def main():
    print("=" * 60)
    print("Phase-5 Step-1: JSON-LD Instance Generation")
    print("=" * 60)

    # 출력 디렉토리 생성
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # 데이터 로드
    print("\n📂 Loading data...")
    tr_metadata = load_tr_metadata()
    impacts = load_impact_mapping()
    print(f"   TR metadata: {len(tr_metadata)} TRs")
    print(f"   Impact mapping: {len(impacts)} relations")

    selected_trs = {tr["trNumber"] for tr in tr_metadata}
    if not selected_trs or len(selected_trs) != len(tr_metadata):
        raise ValueError("선택한 TR 메타데이터가 비었거나 trNumber가 중복됩니다")
    mapping_count = len(impacts)
    impacts = [impact for impact in impacts if impact["trNumber"] in selected_trs]
    print(f"   선택한 TR 영향 매핑: {len(impacts)} / {mapping_count}")

    # 기존 Spec 인스턴스 확인
    print("\n🔍 Checking existing instances...")
    existing_specs = check_existing_specs()
    print(f"   Existing Specs: {len(existing_specs)}")

    # TR별 Impact ID 매핑
    tr_impact_map = {}
    for impact in impacts:
        tr_num = impact['trNumber']
        impact_id = generate_tr_impact_id(tr_num,
            impact.get('impactsSpec') or 'NoChange', impact.get('impactsSection', ''))
        tr_impact_map.setdefault(tr_num, []).append(impact_id)

    # TechnicalReport 인스턴스 생성
    print("\n📝 Generating TechnicalReport instances...")
    tr_instances = []
    for tr in tr_metadata:
        impact_ids = tr_impact_map.get(tr['trNumber'], [])
        instance = create_technical_report_instance(tr, impact_ids)
        tr_instances.append(instance)

    # TRImpact 인스턴스 생성
    print("📝 Generating TRImpact instances...")
    impact_instances = []
    seen_ids = set()
    for impact in impacts:
        instance = create_tr_impact_instance(impact)
        if instance:
            # 적재기는 trImpactId로 MERGE하므로 ID가 중복되면 같은 노드에 여러 행을 반영한다.
            if instance['@id'] in seen_ids:
                raise SystemExit(f"trImpactId 가 겹치는 행: {instance['@id']} ({impact})")
            seen_ids.add(instance['@id'])
            impact_instances.append(instance)

    # 동적 Spec 인스턴스 생성
    print("📝 Generating dynamic Spec instances...")
    dynamic_instances = create_dynamic_instances(impacts, existing_specs)

    # 통계
    print("\n" + "=" * 60)
    print("📊 Generation Statistics")
    print("=" * 60)
    print(f"   TechnicalReport: {len(tr_instances)}")
    print(f"   TRImpact: {len(impact_instances)}")
    print(f"   Dynamic Spec: {len(dynamic_instances)}")
    print(f"   Total: {len(tr_instances) + len(impact_instances) + len(dynamic_instances)}")

    # JSON-LD 파일 저장
    print("\n💾 Saving JSON-LD files...")

    # technical_reports.jsonld
    tr_output = {
        "@context": CONTEXT,
        "@graph": tr_instances
    }
    tr_file = OUTPUT_DIR / "technical_reports.jsonld"
    serialized = json.dumps(canonical_document(tr_output, wg='RAN1'), ensure_ascii=False, indent=2)
    prepared = [(tr_file, serialized)]

    # tr_impacts.jsonld
    impact_output = {
        "@context": CONTEXT,
        "@graph": impact_instances
    }
    impact_file = OUTPUT_DIR / "tr_impacts.jsonld"
    serialized = json.dumps(canonical_document(impact_output, wg='RAN1'), ensure_ascii=False, indent=2)
    prepared.append((impact_file, serialized))

    # spec_section_dynamic.jsonld (동적 생성된 것만).
    # 동적 인스턴스가 없으면 이전 실행의 파일을 삭제한다. 이전 파일의 판본 키 없는
    # Section이 다시 적재되는 것을 막기 위해 publish_text_set에 삭제 대상을 전달한다.
    dynamic_file = OUTPUT_DIR / "spec_section_dynamic.jsonld"
    if dynamic_instances:
        dynamic_output = {
            "@context": CONTEXT,
            "@graph": dynamic_instances
        }
        serialized = json.dumps(canonical_document(dynamic_output, wg='RAN1'), ensure_ascii=False, indent=2)
        prepared.append((dynamic_file, serialized))
    else:
        prepared.append((dynamic_file, None))

    # 메타데이터 저장
    metadata = {
        "generatedAt": datetime.now().isoformat(),
        "statistics": {
            "technicalReports": len(tr_instances),
            "trImpacts": len(impact_instances),
            "dynamicInstances": len(dynamic_instances),
            "total": len(tr_instances) + len(impact_instances) + len(dynamic_instances),
            "sourceImpactRows": mapping_count,
            "selectedImpactRows": len(impacts)
        },
        "files": ["technical_reports.jsonld", "tr_impacts.jsonld"]
                 + (["spec_section_dynamic.jsonld"] if dynamic_instances else [])
    }
    metadata_file = OUTPUT_DIR / "generation_metadata.json"
    prepared.append((metadata_file, json.dumps(metadata, ensure_ascii=False, indent=2)))
    with tempfile.TemporaryDirectory(prefix='.tr-generation-', dir=OUTPUT_DIR) as staging:
        assertions = write_study_assertions_document(
            PROJECT_ROOT, "RAN1", output_path=Path(staging) / 'tr_source_assertions.jsonld')
        prepared.append((OUTPUT_DIR / assertions.name, assertions.read_text(encoding='utf-8')))
        publish_text_set(prepared)

    print("\n✅ JSON-LD generation complete!")
    print(f"   Output directory: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
