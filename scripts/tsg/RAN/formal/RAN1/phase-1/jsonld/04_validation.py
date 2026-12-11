#!/usr/bin/env python3
"""
Stage D: 온톨로지 검증 및 리포트 생성

Spec 기반: docs/tsg/RAN/formal/RAN1/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §11
검증 항목:
1. 행 수 일치: Tdoc + CR + LS 가 EXPECTED_COUNTS(Spec Appendix A P1-V01)와 같다
2. 클래스 분류: 예상 수치와 일치
3. 필수 속성: 모두 존재
4. 내부 참조: 모두 유효
5. Enum 값: 정의된 범위 내
"""

import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Any
from collections import defaultdict
from datetime import datetime

# 참조 칸에 따옴표로 든 문서 제목
QUOTED_TITLE_RE = re.compile("\u201c[^\u201d]*\u201d|\"[^\"]*\"")

# 경로 설정 — phase-1 README '문서와 스크립트의 위치'. ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/ 사용
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from common.atomic_io import write_text_atomic  # noqa: E402
from tdoc_reference_fields import described_liaison_target  # noqa: E402
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-1" / "RAN1"
REPORT_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-1"

# 예상 수치 (Spec Step 7 §11.2 + Appendix A P1-V01)는 validate_instance_count가 읽는
# phase-1 JSON-LD의 클래스별 계수다. Neo4j 누적치는 phase-2 이후 backfill을 포함한
# 별도 집계이므로 여기서 합산하지 않는다. 이 계수는 한 시점의 측정값이다.
# 게이트 51(tdoc_input_coverage)은 입력과 산출물의 식별자·해시를 대조한다.

EXPECTED_COUNTS = {
    "Meeting": 62,
    "Release": 13,
    "Company": 225,  # significant만
    "Contact": 1048,
    "WorkItem": 429,
    "AgendaItem": 6562,
    "Spec": 76,
    "WorkingGroup": 140,
    "Tdoc": 109902,
    "CR": 10820,
    "LS": 6427
}

# 실패한 검사 항목을 선언된 WARN 항목과 비교한다. 선언 밖의 WARN이 생기거나
# 선언된 WARN 항목이 PASS로 바뀌면 종료 코드 1을 반환해 기준 갱신을 요구한다.
KNOWN_WARN_AXES = set()


def verdict_exit_code(count_passed, props_passed, refs_passed, enum_passed) -> int:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
    from phase1_count_contract import load_warning_axes
    known_warn_axes = load_warning_axes(PROJECT_ROOT, "RAN1", KNOWN_WARN_AXES)
    axes = {"count": count_passed, "props": props_passed,
             "refs": refs_passed, "enum": enum_passed}
    failed = {k for k, v in axes.items() if not v}
    unexpected = sorted(failed - known_warn_axes)
    resolved = sorted(known_warn_axes - failed)
    if unexpected:
        print(f"  선언 밖 WARN: {unexpected}")
    if resolved:
        print(f"  선언된 WARN 항목이 PASS로 바뀌었습니다. KNOWN_WARN_AXES를 갱신하세요: {resolved}")
    return 1 if (unexpected or resolved) else 0

# Enum 정의 (Spec 6.8)
ENUMS = {
    "type": {
        "discussion", "other", "draftCR", "LS out", "CR", "LS in",
        "draft TR", "report", "agenda", "draft TS", "Work Plan",
        "pCR", "response", "WID new", "SID new", "WI summary"
    },
    "status": {
        "not treated", "available", "noted", "revised", "agreed",
        "withdrawn", "not pursued", "endorsed", "approved", "treated",
        "postponed", "reserved", "merged", "not concluded", "conditionally agreed"
    },
    "for": {
        "Decision", "Discussion", "Agreement", "Approval",
        "Endorsement", "Information", "Presentation", "Action"
    },
    "direction": {"in", "out"},
    "crCategory": {"F", "B", "A", "D", "C", "E"},
    "releaseName": {  # E06 — Spec Appendix A.3
        "Rel-8", "Rel-9", "Rel-10", "Rel-11", "Rel-12", "Rel-13",
        "Rel-14", "Rel-15", "Rel-16", "Rel-17", "Rel-18", "Rel-19", "Rel-20"
    }
}


def load_jsonld(filepath: Path) -> List[dict]:
    """JSON-LD 파일 로드

    파일이 있는데 `@graph` 가 없거나 목록이 아니면 멈춘다. 빈 목록으로 넘기면 그 클래스가 0건인 채로
    검증이 이어져, 계수를 판정하지 않는 클래스나 이미 선언한 WARN 축에서는 망가진 입력이 통과한다.
    """
    if not filepath.exists():
        return []
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    graph = data.get("@graph") if isinstance(data, dict) else None
    if not isinstance(graph, list):
        raise SystemExit(f"JSON-LD 의 @graph 목록을 읽지 못함: {filepath}")
    return graph


def validate_instance_count() -> Tuple[bool, Dict[str, Tuple[int, int]]]:
    """검증 1: 인스턴스 수 검증"""
    # 새 설치는 JSON-LD 생성 전에 원본 입력에서 계산해 저장한 기대수를 사용한다.
    # 환경 지정이 없는 기존 운영 검증은 위 Spec snapshot 기준을 유지한다.
    sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
    from phase1_count_contract import load_expected_counts, verify_jsonld_identities
    expected_counts = load_expected_counts(PROJECT_ROOT, "RAN1", EXPECTED_COUNTS)
    results = {}
    all_passed = True

    # Reference 클래스
    ref_files = {
        "Meeting": "meetings.jsonld",
        "Release": "releases.jsonld",
        "Company": "companies.jsonld",
        "Contact": "contacts.jsonld",
        "WorkItem": "work_items.jsonld",
        "AgendaItem": "agenda_items.jsonld",
        "Spec": "specs.jsonld",
        "WorkingGroup": "working_groups.jsonld"
    }

    for class_name, filename in ref_files.items():
        instances = load_jsonld(OUTPUT_DIR / filename)
        actual = len(instances)
        expected = expected_counts.get(class_name, 0)
        results[class_name] = (expected, actual)
        if actual != expected:
            all_passed = False

    # Tdoc/CR/LS
    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")
    type_counts = defaultdict(int)
    for item in tdocs:
        item_type = item.get("@type", "")
        if item_type == "tdoc:Tdoc":
            type_counts["Tdoc"] += 1
        elif item_type == "tdoc:CR":
            type_counts["CR"] += 1
        elif item_type == "tdoc:LS":
            type_counts["LS"] += 1

    for class_name in ["Tdoc", "CR", "LS"]:
        actual = type_counts[class_name]
        expected = expected_counts.get(class_name, 0)
        results[class_name] = (expected, actual)
        if actual != expected:
            all_passed = False

    verify_jsonld_identities(PROJECT_ROOT, "RAN1", OUTPUT_DIR)
    return all_passed, results


def validate_required_properties() -> Tuple[bool, Dict[str, List[str]]]:
    """검증 2: 필수 속성 검증"""
    errors = defaultdict(list)
    all_passed = True

    # Tdoc 필수 DP — Spec §9.1
    tdoc_required = ["tdocNumber", "title", "type", "status", "reservationDate"]
    cr_required = ["modifies"]  # Spec §9.2: CR 필수 OP (NaN=0건 확인 완료)
    ls_required = ["direction"]

    # Tdoc 필수 OP — Spec §9.2
    tdoc_required_op = ["hasContact", "belongsTo", "presentedAt"]

    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")

    for item in tdocs:
        item_type = item.get("@type", "")
        item_id = item.get("@id", "unknown")

        # 기본 Tdoc 속성
        for prop in tdoc_required:
            if not item.get(f"tdoc:{prop}"):
                errors[item_type].append(f"{item_id}: missing {prop}")
                all_passed = False

        # Tdoc 필수 OP 검증 — Spec §9.2
        # Note: JSON-LD에서 OP는 prefix 없이 저장 (hasContact, belongsTo, presentedAt)
        for prop in tdoc_required_op:
            if not item.get(prop):
                errors[item_type].append(f"{item_id}: missing OP {prop}")
                all_passed = False

        # CR 추가 검증 — Spec §9.2
        # Note: modifies도 OP이므로 prefix 없이 조회
        if item_type == "tdoc:CR":
            for prop in cr_required:
                if not item.get(prop):
                    errors[item_type].append(f"{item_id}: missing {prop}")
                    all_passed = False

        # LS 추가 검증
        if item_type == "tdoc:LS":
            for prop in ls_required:
                if not item.get(f"tdoc:{prop}"):
                    errors[item_type].append(f"{item_id}: missing {prop}")
                    all_passed = False

    # 오류 목록은 자르지 않는다. 자르면 보고서의 건수가 샘플 수로 바뀐다. 샘플링은 generate_report 가 한다.

    return all_passed, dict(errors)


def validate_internal_references() -> Tuple[bool, Dict[str, int], Dict[str, List[str]], Dict[str, int]]:
    """검증 3: 내부 참조 무결성 검증

    Note: submittedBy는 significant company(10건+)만 등록되므로
    low-frequency 회사 참조는 '유효하지 않음'으로 처리하지 않음
    """
    # 유효한 ID 수집
    valid_ids = set()

    # Reference 클래스
    ref_files = [
        "meetings.jsonld", "releases.jsonld", "companies.jsonld",
        "contacts.jsonld", "work_items.jsonld", "agenda_items.jsonld",
        "specs.jsonld", "working_groups.jsonld", "tdocs.jsonld"
    ]

    for filename in ref_files:
        for item in load_jsonld(OUTPUT_DIR / filename):
            valid_ids.add(item.get("@id", ""))

    # 참조 검증
    stats = defaultdict(int)
    errors = defaultdict(list)
    notes = defaultdict(int)  # 참고사항 (에러가 아닌 정보)
    all_passed = True

    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")

    # 검증할 참조 속성 — Spec §8 의 내부·외부 참조 전부.
    # 생성 코드(03_tdoc_instances.py)는 관계를 @context 별칭인 접두 없는 키(`submittedBy`)로
    # 쓴다. `tdoc:submittedBy` 로 찾으면 한 건도 읽히지 않아 0건 검사로 통과한다.
    ref_properties = [
        "submittedBy", "hasContact", "relatedTo", "belongsTo",
        "targetRelease", "presentedAt", "modifies", "sentTo", "ccTo",
        "isRevisionOf", "revisedTo", "replyTo", "replyIn",
        "originalLS", "originatedFrom"
    ]

    for item in tdocs:
        item_id = item.get("@id", "")

        for prop in ref_properties:
            value = item.get(prop)
            if value is None:
                continue

            refs = value if isinstance(value, list) else [value]

            for ref in refs:
                stats[prop] += 1
                if (prop in ("isRevisionOf", "revisedTo", "replyTo", "replyIn", "originalLS")
                        and described_liaison_target(ref) is not None):
                    errors[prop].append(f"{item_id} -> {ref} (LS 제목이 문서 ID에 포함됨)")
                    all_passed = False
                    continue
                # 따옴표 밖에 쉼표가 든 Tdoc 참조는 여러 문서를 이은 문자열 하나다. 아래
                # 외부 참조 허용(tdoc:R…) 조건을 적용하기 전에 복수 문서 ID의 결합 여부를 검사한다.
                # 따옴표 안의 쉼표는 제목의 일부라 세지 않는다.
                if (prop in ("isRevisionOf", "revisedTo", "replyTo", "replyIn", "originalLS")
                        and ref.startswith("tdoc:R")
                        and "," in QUOTED_TITLE_RE.sub("", ref)):
                    errors[prop].append(f"{item_id} → {ref} (복수 참조가 ID 문자열 하나에 포함됨)")
                    all_passed = False
                    continue
                if ref not in valid_ids:
                    # 외부 참조 허용: 다른 미팅/WG의 Tdoc (R1-, R2-, S2- 등)
                    if ref.startswith("tdoc:R") or ref.startswith("tdoc:S") or ref.startswith("tdoc:C"):
                        continue

                    # Spec §8.2: replyTo · originalLS 의 비-3GPP 문서 참조는 문자열로 저장됨 (정상)
                    if prop in ("originalLS", "replyTo"):
                        notes[f"{prop} (external non-3GPP doc)"] += 1
                        continue

                    # submittedBy: low-frequency 회사는 정규화에서 제외되었으므로 참고사항으로 처리
                    if prop == "submittedBy":
                        notes["submittedBy (low-frequency company)"] += 1
                        continue

                    errors[prop].append(f"{item_id} → {ref}")
                    all_passed = False

    # 0건 검사는 통과가 아니다. 키 이름이 생성 코드와 어긋나거나 tdocs.jsonld 가 비면
    # 위 순회의 검사 수가 0인 경우에도 all_passed가 True로 유지되므로 별도로 실패 처리한다.
    if not tdocs or sum(stats.values()) == 0:
        errors["(검사 0건)"].append(f"Tdoc {len(tdocs)}개에서 참조를 하나도 읽지 못했다")
        all_passed = False

    # 오류 목록은 자르지 않는다. 자르면 보고서의 건수가 샘플 수로 바뀐다. 샘플링은 generate_report 가 한다.

    return all_passed, dict(stats), dict(errors), dict(notes)


def validate_enum_values() -> Tuple[bool, Dict[str, Dict[str, int]]]:
    """검증 4: Enum 값 검증"""
    invalid_values = defaultdict(lambda: defaultdict(int))
    all_passed = True

    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")

    for item in tdocs:
        # type
        type_val = item.get("tdoc:type", "")
        if type_val and type_val not in ENUMS["type"]:
            invalid_values["type"][type_val] += 1
            all_passed = False

        # status
        status_val = item.get("tdoc:status", "")
        if status_val and status_val not in ENUMS["status"]:
            invalid_values["status"][status_val] += 1
            all_passed = False

        # for
        for_val = item.get("tdoc:for", "")
        if for_val and for_val not in ENUMS["for"]:
            invalid_values["for"][for_val] += 1
            all_passed = False

        # direction (LS only)
        direction_val = item.get("tdoc:direction", "")
        if direction_val and direction_val not in ENUMS["direction"]:
            invalid_values["direction"][direction_val] += 1
            all_passed = False

        # crCategory (CR only)
        cr_cat = item.get("tdoc:crCategory", "")
        if cr_cat and cr_cat not in ENUMS["crCategory"]:
            invalid_values["crCategory"][cr_cat] += 1
            all_passed = False

    # releaseName (Release 인스턴스) — Spec Appendix A.3 E06
    releases = load_jsonld(OUTPUT_DIR / "releases.jsonld")
    for item in releases:
        release_name = item.get("tdoc:releaseName", "")
        if release_name and release_name not in ENUMS["releaseName"]:
            invalid_values["releaseName"][release_name] += 1
            all_passed = False

    return all_passed, {k: dict(v) for k, v in invalid_values.items()}


def generate_report(results: Dict[str, Any]) -> str:
    """검증 리포트 생성"""
    report = []
    report.append("# Ontology 검증 리포트")
    report.append("")
    report.append(f"**검증일**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    report.append("**Spec 기반**: docs/tsg/RAN/formal/RAN1/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §11")
    report.append("")
    report.append("---")
    report.append("")

    # 1. 인스턴스 수 검증
    report.append("## 1. 인스턴스 수 검증")
    report.append("")
    report.append("| 클래스 | 예상 | 실제 | 상태 |")
    report.append("|--------|------|------|------|")

    count_results = results["instance_count"]
    for class_name, (expected, actual) in count_results.items():
        status = "✅" if expected == actual else f"⚠️ ({actual - expected:+d})"
        report.append(f"| {class_name} | {expected:,} | {actual:,} | {status} |")

    total_expected = sum(e for e, a in count_results.values())
    total_actual = sum(a for e, a in count_results.values())
    report.append(f"| **총계** | **{total_expected:,}** | **{total_actual:,}** | {'✅' if total_expected == total_actual else '⚠️'} |")
    report.append("")

    # 2. 필수 속성 검증
    report.append("## 2. 필수 속성 검증")
    report.append("")
    prop_errors = results["required_properties"]
    if prop_errors:
        report.append("⚠️ 누락된 필수 속성 발견:")
        for class_name, errors in prop_errors.items():
            report.append(f"- **{class_name}**: {len(errors):,}건")
            for err in errors[:3]:
                report.append(f"  - {err}")
            if len(errors) > 3:
                report.append(f"  - ... 외 {len(errors) - 3:,}건")
    else:
        report.append("✅ 모든 필수 속성 존재")
    report.append("")

    # 3. 내부 참조 검증
    report.append("## 3. 내부 참조 검증")
    report.append("")
    ref_stats = results["reference_stats"]
    ref_errors = results["reference_errors"]

    report.append("### 참조 통계")
    report.append("| 속성 | 참조 수 |")
    report.append("|------|---------|")
    for prop, count in sorted(ref_stats.items(), key=lambda x: -x[1]):
        report.append(f"| {prop} | {count:,} |")
    report.append("")

    if ref_errors:
        report.append("### 유효하지 않은 참조")
        for prop, errors in ref_errors.items():
            report.append(f"- **{prop}**: {len(errors)}건")
    else:
        report.append("✅ 모든 참조 유효")
    report.append("")

    # 참고사항 (에러가 아닌 정보)
    ref_notes = results.get("reference_notes", {})
    if ref_notes:
        report.append("### 참고사항")
        for note, count in ref_notes.items():
            report.append(f"- {note}: {count:,}건")
        report.append("  - *Low-frequency 회사는 정규화에서 제외되어 Company 인스턴스가 없음*")
        report.append("")

    # 4. Enum 검증
    report.append("## 4. Enum 값 검증")
    report.append("")
    enum_errors = results["enum_errors"]
    if enum_errors:
        report.append("⚠️ 정의되지 않은 Enum 값 발견:")
        for enum_name, values in enum_errors.items():
            report.append(f"- **{enum_name}**:")
            for val, count in sorted(values.items(), key=lambda x: -x[1])[:5]:
                report.append(f"  - `{val}`: {count}건")
    else:
        report.append("✅ 모든 Enum 값 유효")
    report.append("")

    # 5. 종합 결과
    report.append("## 5. 종합 결과")
    report.append("")

    all_passed = all([
        results["count_passed"],
        results["props_passed"],
        results["refs_passed"],
        results["enum_passed"]
    ])

    if all_passed:
        report.append("### ✅ 모든 검증 통과")
    else:
        report.append("### ⚠️ 일부 검증 실패")

    report.append("")
    report.append("| 검증 항목 | 결과 |")
    report.append("|----------|------|")
    report.append(f"| 인스턴스 수 | {'✅' if results['count_passed'] else '⚠️'} |")
    report.append(f"| 필수 속성 | {'✅' if results['props_passed'] else '⚠️'} |")
    report.append(f"| 내부 참조 | {'✅' if results['refs_passed'] else '⚠️'} |")
    report.append(f"| Enum 값 | {'✅' if results['enum_passed'] else '⚠️'} |")
    report.append("")

    # 6. 출력 파일 요약
    report.append("## 6. 출력 파일 요약")
    report.append("")
    report.append("| 파일 | 인스턴스 수 | 크기 |")
    report.append("|------|------------|------|")

    for filename in sorted(OUTPUT_DIR.glob("*.jsonld")):
        instances = load_jsonld(filename)
        size_mb = filename.stat().st_size / 1024 / 1024
        report.append(f"| {filename.name} | {len(instances):,} | {size_mb:.1f} MB |")

    report.append("")

    return "\n".join(report)


def main():
    """Stage D 메인 실행"""
    sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
    from phase1_count_contract import jsonld_checkpoint, verify_jsonld_checkpoint
    output_checkpoint = jsonld_checkpoint(PROJECT_ROOT, OUTPUT_DIR)
    print("=" * 60)
    print("Stage D: 온톨로지 검증")
    print("=" * 60)

    results = {}

    # 검증 1: 인스턴스 수
    print("\n[1/4] 인스턴스 수 검증...")
    count_passed, count_results = validate_instance_count()
    results["count_passed"] = count_passed
    results["instance_count"] = count_results
    print(f"  결과: {'✅ 통과' if count_passed else '⚠️ 일부 불일치'}")

    # 검증 2: 필수 속성
    print("\n[2/4] 필수 속성 검증...")
    props_passed, prop_errors = validate_required_properties()
    results["props_passed"] = props_passed
    results["required_properties"] = prop_errors
    print(f"  결과: {'✅ 통과' if props_passed else '⚠️ 누락 발견'}")

    # 검증 3: 내부 참조
    print("\n[3/4] 내부 참조 검증...")
    refs_passed, ref_stats, ref_errors, ref_notes = validate_internal_references()
    results["refs_passed"] = refs_passed
    results["reference_stats"] = ref_stats
    results["reference_errors"] = ref_errors
    results["reference_notes"] = ref_notes
    print(f"  결과: {'✅ 통과' if refs_passed else '⚠️ 유효하지 않은 참조 발견'}")

    # 검증 4: Enum 값
    print("\n[4/4] Enum 값 검증...")
    enum_passed, enum_errors = validate_enum_values()
    results["enum_passed"] = enum_passed
    results["enum_errors"] = enum_errors
    print(f"  결과: {'✅ 통과' if enum_passed else '⚠️ 유효하지 않은 값 발견'}")

    # 리포트 생성
    print("\n리포트 생성 중...")
    report = generate_report(results)

    # 원본 자료 및 검증 중 입력 신원까지 확인한 결과만 기존 보고서에 게시한다.
    from phase1_count_contract import verify_source_validation_results
    verify_source_validation_results(PROJECT_ROOT, "RAN1", results)
    exit_code = verdict_exit_code(count_passed, props_passed, refs_passed, enum_passed)
    verify_jsonld_checkpoint(PROJECT_ROOT, OUTPUT_DIR, output_checkpoint)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / "VALIDATION_REPORT.md"
    if report_path.is_symlink():
        raise ValueError(f"검증 보고서의 심볼릭 링크를 보존합니다: {report_path}")
    write_text_atomic(report_path, report)

    print(f"\n리포트 저장: {report_path}")

    # 요약
    print("\n" + "=" * 60)
    print("Stage D 완료")
    print("=" * 60)

    all_passed = all([count_passed, props_passed, refs_passed, enum_passed])
    print(f"\n최종 결과: {'✅ 모든 검증 통과' if all_passed else '⚠️ 일부 검증 실패'}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
