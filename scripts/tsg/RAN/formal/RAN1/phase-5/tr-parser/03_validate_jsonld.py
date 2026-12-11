#!/usr/bin/env python3
"""
Phase-5 Step-1: JSON-LD 검증
- JSON 문법
- 필수 속성 · @id 접두
- trStatus · impactType 이 Spec 의 열거값 안에 있는지
- impactOfTR · impactsSpec 이 가리키는 대상이 있는지

Spec 참조: docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7
"""

import copy
import json
import sys
from pathlib import Path
from datetime import datetime

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import require_core_rdf_targets, reference_identifier  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
_FORMAL_COMMON = PROJECT_ROOT / "scripts/tsg/RAN/formal/common"
sys.path.insert(0, str(_FORMAL_COMMON))
from tr_impact_evidence import EVIDENCE_FIELDS, evidence_instance  # noqa: E402
INSTANCE_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN1"
LOGS_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-5"
PHASE1_SPECS = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-1" / "RAN1" / "specs.jsonld"

# 필수 속성 정의 (Spec 기준)
REQUIRED_FIELDS = {
    "TechnicalReport": ["trNumber", "trVersion", "trTitle", "trStatus"],
    "TRImpact": ["trImpactId", "impactType", "impactOfTR", "evidenceStatus"],
    "Spec": ["specNumber"],
}

# 유효한 값 정의. trStatus 는 Spec 의 TRStatus 열거값이다. 파서는 버전을 읽지 못하면
# "Unknown" 을 내므로, 그 값은 경고로 드러나야 한다.
VALID_TR_STATUS = ["Draft", "Completed", "Living"]
VALID_IMPACT_TYPE = ["NewTS", "NewSection", "ExtendSection", "NoChange", "TopicalCandidate"]


def load_jsonld(filepath: Path) -> dict:
    """JSON-LD 파일 로드"""
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
        graph = data.get('@graph') if isinstance(data, dict) else None
        if not isinstance(graph, list) or any(not isinstance(item, dict) for item in graph):
            raise ValueError(f"{filepath.name}: @graph object list required")
        for item in graph:
            types = item.get('@type', [])
            if not (isinstance(types, str) or
                    isinstance(types, list) and all(isinstance(value, str) for value in types)):
                raise ValueError(f"{filepath.name}: @type strings required")
        require_core_rdf_targets(data)
        return data


def load_graph(filepath: Path) -> list:
    """검증된 @graph 목록을 반환하며 읽기·구조 오류를 호출자에게 전달한다."""
    return load_jsonld(filepath)['@graph']


def validate_required_fields(instance: dict, instance_type: str) -> list:
    """필수 속성 검증"""
    errors = []
    required = REQUIRED_FIELDS.get(instance_type, [])

    for field in required:
        if field not in instance or not instance[field]:
            errors.append(f"Missing required field: {field}")

    if instance_type == 'TRImpact':
        status = instance.get('evidenceStatus')
        if status not in {'pending', 'rejected', 'source_verified'}:
            errors.append(f"Invalid evidenceStatus: {status}")
        if instance.get('impactType') != 'NoChange':
            target = 'impactsSpec' if status == 'source_verified' else 'candidateImpactsSpec'
            if not instance.get(target):
                errors.append(f"Missing required field: {target}")

    return errors


def validate_tr_status(instance: dict) -> list:
    """trStatus 값 검증"""
    errors = []
    status = instance.get('trStatus', '')

    if status and status not in VALID_TR_STATUS:
        errors.append(f"Invalid trStatus: {status} (valid: {VALID_TR_STATUS})")

    return errors


def validate_impact_type(instance: dict) -> list:
    """impactType 값 검증"""
    errors = []
    impact_type = instance.get('impactType', '')

    if impact_type and impact_type not in VALID_IMPACT_TYPE:
        errors.append(f"Invalid impactType: {impact_type} (valid: {VALID_IMPACT_TYPE})")

    return errors


def validate_id_format(instance: dict) -> list:
    """ID 형식 검증"""
    errors = []
    instance_id = instance.get('@id', '')

    if not instance_id:
        errors.append("Missing @id")
        return errors

    # TechnicalReport ID 형식: tr:XX.XXX
    if instance.get('@type') == 'TechnicalReport':
        if not instance_id.startswith('tr:'):
            errors.append(f"Invalid TR ID format: {instance_id} (expected: tr:XX.XXX)")

    # TRImpact ID 형식: trimpact:XX.XXX-XX.XXX
    if instance.get('@type') == 'TRImpact':
        if not instance_id.startswith('trimpact:'):
            errors.append(f"Invalid TRImpact ID format: {instance_id}")

    return errors


def validate_references(impacts: list, trs: list, known_specs: set) -> tuple[list, list]:
    """참조 무결성 검증. (errors, warnings) 를 돌려준다.

    impactOfTR 이 없는 TR 을 가리키면 오류다. impactsSpec 이 Phase-1 Spec 에도 동적 Spec 에도
    없으면 적재기가 IMPACTS_SPEC 을 걸지 못하므로 경고로 남긴다.
    """
    errors = []
    warnings = []
    tr_ids = {tr['@id'] for tr in trs}

    for impact in impacts:
        tr_ref = impact.get('impactOfTR', '')
        if tr_ref and tr_ref not in tr_ids:
            errors.append(f"TRImpact {impact['@id']}: impactOfTR references non-existent TR: {tr_ref}")

        spec_ref = impact.get('impactsSpec', '') or impact.get('candidateImpactsSpec', '')
        spec_number = reference_identifier(spec_ref)
        if spec_number and spec_number not in known_specs:
            warnings.append(f"TRImpact {impact['@id']}: impactsSpec not in Phase-1 or dynamic Specs: {spec_ref}")

    return errors, warnings


def validate_file(filepath: Path) -> dict:
    """단일 파일 검증"""
    results = {
        "file": filepath.name,
        "syntax_valid": False,
        "instances": 0,
        "errors": [],
        "warnings": []
    }

    # Parse once and retain structured failures in the validation report.
    try:
        data = load_jsonld(filepath)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        results["errors"].append(f"JSON-LD input error: {exc}")
        return results
    results["syntax_valid"] = True
    graph = data['@graph']
    results["instances"] = len(graph)
    expected_type = {
        'technical_reports.jsonld': 'TechnicalReport',
        'tr_impacts.jsonld': 'TRImpact',
        'spec_section_dynamic.jsonld': 'Spec',
    }.get(filepath.name)
    seen_ids, seen_keys = set(), set()

    # 각 인스턴스 검증
    for instance in graph:
        instance_type = instance.get('@type', 'Unknown')
        instance_id = instance.get('@id', 'unknown')
        if not isinstance(instance_type, str):
            results['errors'].append(f"{instance_id}: Single instance @type required")
            continue
        if expected_type and instance_type != expected_type:
            results['errors'].append(f"{instance_id}: Expected {expected_type}, got {instance_type}")
        if not isinstance(instance_id, str) or instance_id in seen_ids:
            results['errors'].append(f"Invalid or duplicate @id: {instance_id}")
            continue
        seen_ids.add(instance_id)
        identity_field = {'TechnicalReport': 'trNumber', 'TRImpact': 'trImpactId', 'Spec': 'specNumber'}.get(expected_type)
        if identity_field:
            identity = instance.get(identity_field)
            if not isinstance(identity, str) or not identity.strip() or identity in seen_keys:
                results['errors'].append(f"{instance_id}: Invalid or duplicate {identity_field}: {identity}")
            else:
                seen_keys.add(identity)

        # 필수 속성 검증
        errors = validate_required_fields(instance, instance_type)
        for e in errors:
            results["errors"].append(f"{instance_id}: {e}")

        # ID 형식 검증
        errors = validate_id_format(instance)
        for e in errors:
            results["errors"].append(f"{instance_id}: {e}")

        # 값 검증
        if instance_type == 'TechnicalReport':
            errors = validate_tr_status(instance)
            for e in errors:
                results["warnings"].append(f"{instance_id}: {e}")

        if instance_type == 'TRImpact':
            # Re-evaluate the real receipt before accepting a declared state or
            # causal/candidate role. Compare without mutating the input graph.
            try:
                expected = evidence_instance(PROJECT_ROOT, "RAN1", copy.deepcopy(instance))
                fields = (*EVIDENCE_FIELDS, 'impactsSpec', 'impactsSection',
                          'candidateImpactsSpec', 'candidateImpactsSection')
                for field in fields:
                    if instance.get(field, '') != expected.get(field, ''):
                        results["errors"].append(f"{instance_id}: Evidence state/target mismatch: {field}")
            except (ValueError, OSError, KeyError) as exc:
                results["errors"].append(f"{instance_id}: Evidence verification failed: {exc}")
            errors = validate_impact_type(instance)
            for e in errors:
                results["errors"].append(f"{instance_id}: {e}")

    return results


def main():
    print("=" * 60)
    print("Phase-5 Step-1: JSON-LD Validation")
    print("=" * 60)

    # 로그 디렉토리 생성
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    # 검증할 파일 목록
    files_to_validate = [
        INSTANCE_DIR / "technical_reports.jsonld",
        INSTANCE_DIR / "tr_impacts.jsonld",
        INSTANCE_DIR / "spec_section_dynamic.jsonld"
    ]

    all_results = []
    total_errors = 0
    total_warnings = 0

    print("\n📋 Validating JSON-LD files...")
    print("-" * 60)

    for filepath in files_to_validate:
        if not filepath.exists():
            # 동적 Spec 파일은 생성기가 동적 Spec 을 만들었을 때만 생긴다.
            # 필수 파일이 없으면 아래 참조 검증이 열지 못해 오류로 센다.
            print(f"  ⚠️  {filepath.name}: File not found")
            continue

        result = validate_file(filepath)
        all_results.append(result)

        # 결과 출력
        status = "✅" if len(result["errors"]) == 0 else "❌"
        print(f"  {status} {result['file']}")
        print(f"     Instances: {result['instances']}")
        print(f"     Syntax: {'Valid' if result['syntax_valid'] else 'Invalid'}")
        print(f"     Errors: {len(result['errors'])}")
        print(f"     Warnings: {len(result['warnings'])}")

        if result["errors"]:
            print("     Errors detail:")
            for e in result["errors"][:5]:
                print(f"       - {e}")
            if len(result["errors"]) > 5:
                print(f"       ... and {len(result['errors']) - 5} more")

        total_errors += len(result["errors"])
        total_warnings += len(result["warnings"])

    # 크로스 파일 참조 검증
    print("\n📋 Validating cross-file references...")
    print("-" * 60)

    try:
        trs = load_graph(files_to_validate[0])
        if not trs:
            raise ValueError("선택한 TechnicalReport 입력이 없습니다")
        impacts = load_graph(files_to_validate[1])
        dynamic = load_graph(files_to_validate[2]) if files_to_validate[2].exists() else []

        phase1 = load_graph(PHASE1_SPECS)
        known_specs = {
            d.get('specNumber') or d.get('tdoc:specNumber', '')
            for d in phase1 + [d for d in dynamic if d.get('@type') == 'Spec']
        } - {''}

        ref_errors, ref_warnings = validate_references(impacts, trs, known_specs)
        if ref_errors:
            print(f"  ❌ Reference errors: {len(ref_errors)}")
            for e in ref_errors[:5]:
                print(f"     - {e}")
            total_errors += len(ref_errors)
        else:
            print("  ✅ All references valid")
        for w in ref_warnings[:5]:
            print(f"  ⚠️  {w}")
        total_warnings += len(ref_warnings)
    except Exception as e:
        # 참조 검증을 못 했으면 통과로 볼 수 없다.
        print(f"  ❌ Could not validate references: {e}")
        total_errors += 1

    # 최종 결과
    print("\n" + "=" * 60)
    print("📊 Validation Summary")
    print("=" * 60)
    print(f"  Files validated: {len(all_results)}")
    print(f"  Total instances: {sum(r['instances'] for r in all_results)}")
    print(f"  Total errors: {total_errors}")
    print(f"  Total warnings: {total_warnings}")

    if total_errors == 0:
        print("\n✅ All validations PASSED!")
        status = "PASS"
    else:
        print(f"\n❌ Validation FAILED with {total_errors} errors")
        status = "FAIL"

    # 검증 리포트 저장
    report = {
        "validatedAt": datetime.now().isoformat(),
        "status": status,
        "summary": {
            "filesValidated": len(all_results),
            "totalInstances": sum(r['instances'] for r in all_results),
            "totalErrors": total_errors,
            "totalWarnings": total_warnings
        },
        "fileResults": all_results
    }

    report_file = LOGS_DIR / "jsonld_validation_report.json"
    write_json_atomic(report_file, report)

    print(f"\n📝 Report saved to: {report_file}")

    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
