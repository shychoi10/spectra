#!/usr/bin/env python3
"""
RAN3 Phase-1: 온톨로지 검증 및 리포트 생성

Spec 기반: docs/tsg/RAN/formal/RAN3/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §11

검증 항목:
1. 행 수 일치: Tdoc + CR + LS가 현재 입력 계약에서 읽은 클래스별 기대수와 일치
2. 클래스 분류: Tdoc·CR·LS별 실제 수와 기대수를 대조
3. 필수 속성: 모두 존재
4. 내부 참조: 모두 유효
5. Enum 값: 정의된 범위 내

RAN3 Enum 차이점:
- type: -SID new, -WI summary
- status: +rejected, +endorsed (BL), +endorsed (IL), +replied to, +partially approved,
  +technically endorsed, +email approval
- releaseName: +Rel-5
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

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from common.atomic_io import write_text_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from tdoc_reference_fields import described_liaison_target  # noqa: E402
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-1" / "RAN3"
REPORT_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-1"

# 예상 수치 — RAN3 Phase-1 JSON-LD dedup 출력
# 값 출처: 현행 파서 실측 (participant-list graceful-skip 적용 후 완주, per-file source-decomposition 대조).
# 한 시점의 측정값이다. 게이트 51은 입력과 산출물의 식별자·해시를 대조한다.

EXPECTED_COUNTS = {  # phase-1 JSON-LD 산출물의 클래스별 계수다. Appendix A 의 P1-V0x 는 Neo4j 누적층이라 이 수의 근거가 아니다.
    "Tdoc": 31399,  # tdocs.jsonld @type=tdoc:Tdoc
    "CR": 24004,    # @type=tdoc:CR (CR + draftCR + pCR)
    "LS": 5163,     # @type=tdoc:LS (LS in + LS out)
}

# 실패한 검사 항목을 선언된 WARN 항목과 비교한다. 선언 밖의 WARN이 생기거나
# 선언된 WARN 항목이 PASS로 바뀌면 종료 코드 1을 반환해 기준 갱신을 요구한다.
KNOWN_WARN_AXES = {"refs", "enum"}  # props 는 Spec §9.2 에 맞춰 hasContact · belongsTo 를 선택으로 옮긴 뒤 PASS


def verdict_exit_code(count_passed, props_passed, refs_passed, enum_passed) -> int:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
    from phase1_count_contract import load_warning_axes
    known_warn_axes = load_warning_axes(PROJECT_ROOT, "RAN3", KNOWN_WARN_AXES)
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
EXPECTED_TOTAL = sum(EXPECTED_COUNTS.values())  # 보고서 합계 행의 기대값. 클래스별 기대값의 합으로 계산한다.

# Enum 정의 (Spec §8)
ENUMS = {
    # Spec §8.1: RAN3 type (14값 — RAN1 대비 -SID new, -WI summary)
    "type": {
        "discussion", "other", "draftCR", "LS out", "CR", "LS in",
        "draft TR", "report", "agenda", "draft TS", "Work Plan",
        "pCR", "response", "WID new",
    },
    # Spec §8.2: RAN3 status (22값)
    "status": {
        "not treated", "available", "noted", "revised", "agreed",
        "withdrawn", "not pursued", "endorsed", "approved",
        "postponed", "conditionally agreed", "not concluded",
        "merged", "reserved", "treated",
        "rejected",                             # RAN1 에 없는 값
        "endorsed (BL)",                        # Spec §8.2 RAN3 고유 — endorsed 와 별개 enum
        "endorsed (IL)",                        # Spec §8.2 RAN3 고유 — endorsed 와 별개 enum
        "replied to", "partially approved",     # Spec §8.2 — 원본 자료에서 다른 값의 표기 변형이 아닌 값
        "technically endorsed", "email approval",
    },
    # Spec §8.3: for (8값, RAN1 동일)
    "for": {
        "Decision", "Discussion", "Agreement", "Approval",
        "Endorsement", "Information", "Presentation", "Action"
    },
    # Spec §8.4
    "direction": {"in", "out"},
    # Spec §8.5: crCategory (6값, RAN1 동일)
    "crCategory": {"F", "B", "A", "D", "C", "E"},
    # Spec §8.6: releaseName (14값 — RAN1 대비 +Rel-5)
    "releaseName": {
        "Rel-5",   # RAN3 추가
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
    # 기존 운영의 snapshot 및 참조 클래스 보고 전용 정책은 유지한다.
    sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
    from phase1_count_contract import load_expected_counts, verify_jsonld_identities
    expected_counts = load_expected_counts(PROJECT_ROOT, "RAN3", EXPECTED_COUNTS)
    results = {}
    all_passed = True

    # 참조 클래스 — 기대값이 없어 실측만 기록하고 판정하지 않는다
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
        results[class_name] = (0, actual)  # expected=0 = 기대값 없음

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

    verify_jsonld_identities(PROJECT_ROOT, "RAN3", OUTPUT_DIR)
    return all_passed, results


def validate_required_properties() -> Tuple[bool, Dict[str, List[str]]]:
    """검증 2: 필수 속성 검증 — Spec §9"""
    errors = defaultdict(list)
    all_passed = True

    # Spec §9.1: Tdoc 필수 DP
    tdoc_required = ["tdocNumber", "title", "type", "status", "reservationDate"]
    ls_required = ["direction"]

    # Spec §9.2: Tdoc 필수 OP 는 presentedAt 하나다.
    # hasContact(0..*)·belongsTo(0..1)는 Spec에서 선택 속성으로 정의한다.
    tdoc_required_op = ["presentedAt"]
    # Note: modifies는 0..* (Spec §4.1: pCR은 Spec null 허용, CR 1건이
    # 복수 spec 병기 가능 — ontology tdoc:modifies 다중값)

    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")

    for item in tdocs:
        item_type = item.get("@type", "")
        item_id = item.get("@id", "unknown")

        # 기본 Tdoc 속성
        for prop in tdoc_required:
            if not item.get(f"tdoc:{prop}"):
                errors[item_type].append(f"{item_id}: missing {prop}")
                all_passed = False

        # Tdoc 필수 OP
        for prop in tdoc_required_op:
            if not item.get(prop):
                errors[item_type].append(f"{item_id}: missing OP {prop}")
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
    """검증 3: 내부 참조 무결성 검증"""
    valid_ids = set()

    ref_files = [
        "meetings.jsonld", "releases.jsonld", "companies.jsonld",
        "contacts.jsonld", "work_items.jsonld", "agenda_items.jsonld",
        "specs.jsonld", "working_groups.jsonld", "tdocs.jsonld"
    ]

    for filename in ref_files:
        for item in load_jsonld(OUTPUT_DIR / filename):
            valid_ids.add(item.get("@id", ""))

    stats = defaultdict(int)
    errors = defaultdict(list)
    notes = defaultdict(int)
    all_passed = True

    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")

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
                    errors[prop].append(f"{item_id} -> {ref} (복수 참조가 ID 문자열 하나에 포함됨)")
                    all_passed = False
                    continue
                if ref not in valid_ids:
                    # 외부 참조 허용: 다른 미팅/WG의 Tdoc (R3-, R1-, S2- 등)
                    if ref.startswith("tdoc:R") or ref.startswith("tdoc:S") or ref.startswith("tdoc:C"):
                        continue

                    # Spec §8.2: 외부 참조 (다른 표준기관 문서 — IEEE, 5GAA, IETF, OMA 등)
                    # originalLS, replyTo에서 비-3GPP 문서 참조는 문자열로 저장됨 (정상)
                    if prop in ("originalLS", "replyTo"):
                        notes[f"{prop} (external non-3GPP doc)"] += 1
                        continue

                    # submittedBy: low-frequency 회사 참고사항
                    if prop == "submittedBy":
                        notes["submittedBy (low-frequency company)"] += 1
                        continue

                    errors[prop].append(f"{item_id} -> {ref}")
                    all_passed = False

    # 0건 검사는 통과가 아니다. 키 이름이 생성 코드와 어긋나거나 tdocs.jsonld 가 비면
    # 위 순회의 검사 수가 0인 경우에도 all_passed가 True로 유지되므로 별도로 실패 처리한다.
    if not tdocs or sum(stats.values()) == 0:
        errors["(검사 0건)"].append(f"Tdoc {len(tdocs)}개에서 참조를 하나도 읽지 못했다")
        all_passed = False

    # 오류 목록은 자르지 않는다. 자르면 보고서의 건수가 샘플 수로 바뀐다. 샘플링은 generate_report 가 한다.

    return all_passed, dict(stats), dict(errors), dict(notes)


def validate_enum_values() -> Tuple[bool, Dict[str, Dict[str, int]]]:
    """검증 4: Enum 값 검증 — Spec §8"""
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

    # releaseName (Release 인스턴스) — Spec §8.6
    releases = load_jsonld(OUTPUT_DIR / "releases.jsonld")
    for item in releases:
        release_name = item.get("tdoc:releaseName", "")
        if release_name and release_name not in ENUMS["releaseName"]:
            invalid_values["releaseName"][release_name] += 1
            all_passed = False

    return all_passed, {k: dict(v) for k, v in invalid_values.items()}


def validate_multi_value_refs() -> Tuple[int, int, int]:
    """검증 5 (RAN3 추가): revisedTo/replyTo/replyIn 복수값 검증"""
    tdocs = load_jsonld(OUTPUT_DIR / "tdocs.jsonld")

    multi_revised = 0
    multi_reply_to = 0
    multi_reply_in = 0

    for item in tdocs:
        if isinstance(item.get("revisedTo"), list):
            multi_revised += 1
        if isinstance(item.get("replyTo"), list):
            multi_reply_to += 1
        if isinstance(item.get("replyIn"), list):
            multi_reply_in += 1

    return multi_revised, multi_reply_to, multi_reply_in


def generate_report(results: Dict[str, Any]) -> str:
    """검증 리포트 생성"""
    report = []
    report.append("# RAN3 Phase-1 Ontology 검증 리포트")
    report.append("")
    report.append(f"**검증일**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    report.append("**Spec 기반**: docs/tsg/RAN/formal/RAN3/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §11")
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
        if expected == 0:
            status = f"(실측: {actual:,})"
        elif expected == actual:
            status = "PASS"
        else:
            status = f"DIFF ({actual - expected:+d})"
        report.append(f"| {class_name} | {expected:,} | {actual:,} | {status} |")

    total_expected = sum(count_results[name][0] for name in ("Tdoc", "CR", "LS"))
    total_actual = sum(count_results[name][1] for name in ("Tdoc", "CR", "LS"))
    report.append(f"| **Tdoc+CR+LS 합계** | **{total_expected:,}** | **{total_actual:,}** | "
                  f"{'PASS' if total_expected == total_actual else f'DIFF ({total_actual - total_expected:+d})'} |")
    report.append("")

    # 2. 필수 속성 검증
    report.append("## 2. 필수 속성 검증")
    report.append("")
    prop_errors = results["required_properties"]
    if prop_errors:
        report.append("누락된 필수 속성 발견:")
        for class_name, errors in prop_errors.items():
            report.append(f"- **{class_name}**: {len(errors):,}건")
            for err in errors[:3]:
                report.append(f"  - {err}")
            if len(errors) > 3:
                report.append(f"  - ... 외 {len(errors) - 3:,}건")
    else:
        report.append("모든 필수 속성 존재 PASS")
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
        report.append("모든 참조 유효 PASS")
    report.append("")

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
        report.append("정의되지 않은 Enum 값 발견:")
        for enum_name, values in enum_errors.items():
            report.append(f"- **{enum_name}**:")
            for val, count in sorted(values.items(), key=lambda x: -x[1])[:5]:
                report.append(f"  - `{val}`: {count}건")
    else:
        report.append("모든 Enum 값 유효 PASS")
    report.append("")

    # 5. 복수값 검증 (RAN3 추가)
    report.append("## 5. 복수값 참조 검증 (RAN3 고유)")
    report.append("")
    multi_revised, multi_reply_to, multi_reply_in = results["multi_value_counts"]
    report.append("| 속성 | 복수값 인스턴스 수 |")
    report.append("|------|-------------------|")
    report.append(f"| revisedTo | {multi_revised} |")
    report.append(f"| replyTo | {multi_reply_to} |")
    report.append(f"| replyIn | {multi_reply_in} |")
    report.append("")

    # 6. 종합 결과
    report.append("## 6. 종합 결과")
    report.append("")

    all_passed = all([
        results["count_passed"],
        results["props_passed"],
        results["refs_passed"],
        results["enum_passed"]
    ])

    if all_passed:
        report.append("### 모든 검증 통과 PASS")
    else:
        report.append("### 일부 검증 실패")

    report.append("")
    report.append("| 검증 항목 | 결과 |")
    report.append("|----------|------|")
    report.append(f"| 인스턴스 수 | {'PASS' if results['count_passed'] else 'WARN'} |")
    report.append(f"| 필수 속성 | {'PASS' if results['props_passed'] else 'WARN'} |")
    report.append(f"| 내부 참조 | {'PASS' if results['refs_passed'] else 'WARN'} |")
    report.append(f"| Enum 값 | {'PASS' if results['enum_passed'] else 'WARN'} |")
    report.append("")

    # 7. 출력 파일 요약
    report.append("## 7. 출력 파일 요약")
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
    """RAN3 검증 메인 실행"""
    sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
    from phase1_count_contract import jsonld_checkpoint, verify_jsonld_checkpoint
    output_checkpoint = jsonld_checkpoint(PROJECT_ROOT, OUTPUT_DIR)
    print("=" * 60)
    print("RAN3 Phase-1: 온톨로지 검증")
    print("=" * 60)

    results = {}

    # 검증 1: 인스턴스 수
    print("\n[1/5] 인스턴스 수 검증...")
    count_passed, count_results = validate_instance_count()
    results["count_passed"] = count_passed
    results["instance_count"] = count_results
    print(f"  결과: {'PASS' if count_passed else 'WARN 일부 불일치'}")

    # 검증 2: 필수 속성
    print("\n[2/5] 필수 속성 검증...")
    props_passed, prop_errors = validate_required_properties()
    results["props_passed"] = props_passed
    results["required_properties"] = prop_errors
    print(f"  결과: {'PASS' if props_passed else 'WARN 누락 발견'}")

    # 검증 3: 내부 참조
    print("\n[3/5] 내부 참조 검증...")
    refs_passed, ref_stats, ref_errors, ref_notes = validate_internal_references()
    results["refs_passed"] = refs_passed
    results["reference_stats"] = ref_stats
    results["reference_errors"] = ref_errors
    results["reference_notes"] = ref_notes
    print(f"  결과: {'PASS' if refs_passed else 'WARN 유효하지 않은 참조 발견'}")

    # 검증 4: Enum 값
    print("\n[4/5] Enum 값 검증...")
    enum_passed, enum_errors = validate_enum_values()
    results["enum_passed"] = enum_passed
    results["enum_errors"] = enum_errors
    print(f"  결과: {'PASS' if enum_passed else 'WARN 유효하지 않은 값 발견'}")

    # 검증 5: 복수값 (RAN3 고유)
    print("\n[5/5] 복수값 참조 검증 (RAN3 고유)...")
    multi_revised, multi_reply_to, multi_reply_in = validate_multi_value_refs()
    results["multi_value_counts"] = (multi_revised, multi_reply_to, multi_reply_in)
    print(f"  revisedTo 복수값: {multi_revised}건")
    print(f"  replyTo 복수값: {multi_reply_to}건")
    print(f"  replyIn 복수값: {multi_reply_in}건")

    # 리포트 생성
    print("\n리포트 생성 중...")
    report = generate_report(results)
    # 원본 자료 계약·판정·입력 신원을 확인한 결과를 기존 보고서에 게시한다.
    from phase1_count_contract import verify_source_validation_results
    verify_source_validation_results(PROJECT_ROOT, "RAN3", results)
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
    print("RAN3 Phase-1 검증 완료")
    print("=" * 60)

    all_passed = all([count_passed, props_passed, refs_passed, enum_passed])
    print(f"\n최종 결과: {'모든 검증 통과 PASS' if all_passed else '일부 검증 실패 WARN'}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
