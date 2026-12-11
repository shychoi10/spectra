#!/usr/bin/env python3
"""
워크플로우 CQ Pre-flight 검증.

워크플로우 CQ 를 설계하는 단계에서 실행해:
1. 각 Step 의 Cypher(`workflow_cypher_queries.py`)를 RAN1 KG 에 미리 실행한다
2. 결과 건수를 판정한다 (0건 FAIL · 1~2건 WARN)
3. 0건 · 1~2건이면 도메인 동의어로 넓히는 방법을 제안한다
4. 정렬이 ASC 면 경고한다. 질문(워크플로우 JSON)에 "오래된 · 역사 · 처음" 같은 말이 있으면 예외다
5. 검증 리포트를 `logs/common/cq-workflow/cq_validation_report.md` 에 쓴다

질문과 Cypher의 (워크플로우, Step) 키가 다르면 DB에 연결하기 전에 중단한다.

사용법:
    python validate_workflow_cq.py [워크플로우_JSON_파일]

참조:
    docs/capability/answer/standards/query_standards.md - 쿼리 정렬 표준
"""

import argparse
import json
import os
import sys
import re
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple

# 프로젝트 설정
PROJECT_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "domain-vocab"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

from domain_utils import (
    expand_search_term,
    get_ts_terms,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflow_cypher_queries import WORKFLOW_CYPHER_QUERIES  # noqa: E402

from neo4j import GraphDatabase

# 자격증명은 공통 credentials 모듈을 통해 실행 환경과 루트 `.env`에서 읽는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

# 이 도구의 기본 검사 대상이다. 기본 연결 주소는 WG 레지스트리에서 얻는다.
WG = "RAN1"
from atomic_io import write_text_atomic

DEFAULT_WORKFLOW_FILE = PROJECT_ROOT / "logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json"
REPORT_OUTPUT = PROJECT_ROOT / "logs/common/cq-workflow/cq_validation_report.md"


class CQValidator:
    """CQ 사전 검증 클래스"""

    def __init__(self, driver):
        self.driver = driver
        self.validation_results = []

    def run_cypher(self, cypher: str) -> Tuple[list, Optional[str]]:
        """Cypher 쿼리 실행"""
        try:
            with self.driver.session() as session:
                result = session.run(cypher)
                return [dict(r) for r in result], None
        except Exception as e:
            return [], str(e) or type(e).__name__

    def extract_search_terms(self, cypher: str) -> list:
        """Cypher 쿼리에서 검색어 추출"""
        terms = []

        # CONTAINS 'term' 패턴
        contains_matches = re.findall(r"CONTAINS\s+'([^']+)'", cypher)
        terms.extend(contains_matches)

        # =~ '(?i).*term.*' 패턴. 괄호 묶음 '(a|b)' 는 아래에서 낱말로 쪼개므로 여기서 받지 않는다 —
        # 받으면 묶음 통째가 한 낱말로 동의어 사전에 들어가 이스케이프된 '\(a\|b\)' 가 제안에 섞인다.
        regex_matches = re.findall(r"=~\s+'\(\?i\)\.\*([^.()|]+)\.\*'", cypher)
        terms.extend(regex_matches)

        # =~ '(?i).*(term1|term2).*' 패턴에서 개별 용어 추출
        or_pattern_matches = re.findall(r"=~\s+'\(\?i\)\.\*\(([^)]+)\)\.\*'", cypher)
        for match in or_pattern_matches:
            terms.extend(match.split('|'))

        return list(dict.fromkeys(terms))

    def suggest_expansion(self, terms: list) -> dict:
        """검색어 확장 제안"""
        suggestions = {}
        for term in terms:
            ts_terms = get_ts_terms(term)
            if ts_terms:
                suggestions[term] = {
                    "original": term,
                    "expanded_terms": ts_terms,
                    "expanded_pattern": expand_search_term(term)
                }
        return suggestions

    def generate_fixed_cypher(self, cypher: str, suggestions: dict) -> str:
        """확장된 검색어로 수정된 Cypher 생성"""
        fixed = cypher
        notes = []

        for term, suggestion in suggestions.items():
            pattern = suggestion["expanded_pattern"]

            # =~ '(?i).*term.*' → =~ '(?i).*pattern.*'
            fixed = re.sub(
                rf"=~\s+'\(\?i\)\.\*{re.escape(term)}\.\*'",
                lambda match: "=~ " + json.dumps(f"(?i).*{pattern}.*", ensure_ascii=False),
                fixed
            )

            # CONTAINS 'term' 확장은 복잡하므로 주석으로 표시
            if f"CONTAINS '{term}'" in fixed:
                notes.append(f"// {term!r} 확장 권장: {suggestion['expanded_terms'][:3]}".replace('\n', ' '))

        return '\n'.join(notes + [fixed])

    def check_ordering_standard(self, cypher: str, question: str = "") -> dict:
        """
        정렬 순서 표준 검증

        최신 우선 원칙: 명시적 요청 없으면 항상 DESC
        참조: docs/capability/answer/standards/query_standards.md
        """
        result = {
            "has_asc": False,
            "is_exception": False,
            "warning": None
        }

        # ORDER BY ... ASC 패턴 감지
        asc_pattern = re.search(r'ORDER\s+BY\s+[^\n]+\s+ASC', cypher, re.IGNORECASE)
        if not asc_pattern:
            return result

        result["has_asc"] = True

        # 예외 허용 키워드 (질문에 있으면 ASC 허용)
        exception_keywords = [
            "오래된", "역사", "히스토리", "history",
            "처음", "초기", "시작", "발전 과정",
            "earliest", "oldest", "first"
        ]

        question_lower = question.lower()
        for keyword in exception_keywords:
            if keyword.lower() in question_lower:
                result["is_exception"] = True
                return result

        # 예외 아니면 경고
        result["warning"] = (
            "⚠️ ASC 정렬 발견 - 최신 우선 원칙 위반 가능성\n"
            "   → ORDER BY ... DESC 로 변경 권장\n"
            "   → 참조: docs/capability/answer/standards/query_standards.md"
        )
        return result

    def validate_single_cq(self, workflow_id: str, step: int, cypher: str, question: str = "") -> dict:
        """단일 CQ 검증"""
        result = {
            "workflow_id": workflow_id,
            "step": step,
            "status": "UNKNOWN",
            "result_count": 0,
            "error": None,
            "search_terms": [],
            "expansion_suggestions": {},
            "fixed_cypher": None,
            "ordering_warning": None,
            "message": ""
        }

        # 0. 정렬 순서 검증
        ordering_check = self.check_ordering_standard(cypher, question)
        if ordering_check["warning"]:
            result["ordering_warning"] = ordering_check["warning"]

        # 1. 쿼리 실행
        query_result, error = self.run_cypher(cypher)

        if error:
            result["status"] = "ERROR"
            result["error"] = error
            result["message"] = f"쿼리 실행 오류: {error[:100]}"
            return result

        result["result_count"] = len(query_result)

        # 2. 검색어 추출
        search_terms = self.extract_search_terms(cypher)
        result["search_terms"] = search_terms

        # 3. 결과 건수 판단
        if len(query_result) == 0:
            result["status"] = "FAIL"
            result["message"] = "결과 0건 - 쿼리 또는 질문 수정 필요"

            # 확장 제안
            suggestions = self.suggest_expansion(search_terms)
            result["expansion_suggestions"] = suggestions

            if suggestions:
                result["fixed_cypher"] = self.generate_fixed_cypher(cypher, suggestions)
                result["message"] += f"\n동의어 확장 권장: {list(suggestions.keys())}"

        elif len(query_result) < 3:
            result["status"] = "WARN"
            result["message"] = f"결과 {len(query_result)}건 - 충분한지 확인 필요"

            # 확장 제안 (경고 시에도)
            suggestions = self.suggest_expansion(search_terms)
            result["expansion_suggestions"] = suggestions

        else:
            result["status"] = "PASS"
            result["message"] = f"결과 {len(query_result)}건 - OK"

        return result

    def validate_workflow(self, cypher_queries: dict, questions: dict) -> list:
        """전체 워크플로우 검증. questions = {workflow_id: {step: 질문}} (정렬 예외 판정에 쓴다)"""
        results = []

        for workflow_id, steps in cypher_queries.items():
            print(f"\n검증 중: {workflow_id}")

            for step_num, cypher in steps.items():
                result = self.validate_single_cq(workflow_id, step_num, cypher,
                                                 questions[workflow_id][step_num])
                results.append(result)

                # 상태 아이콘
                icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "ERROR": "💥"}.get(result["status"], "?")
                print(f"  Step {step_num}: {icon} {result['message'][:50]}")

                # 정렬 경고 출력
                if result.get("ordering_warning"):
                    print(f"    {result['ordering_warning'].split(chr(10))[0]}")

        self.validation_results = results
        return results

    def generate_report(self) -> str:
        """검증 리포트 생성"""
        lines = [
            "# CQ Pre-flight Validation Report",
            f"\n생성일: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "\n---\n",
            "## 요약",
            ""
        ]

        # 통계
        total = len(self.validation_results)
        passed = sum(1 for r in self.validation_results if r["status"] == "PASS")
        warned = sum(1 for r in self.validation_results if r["status"] == "WARN")
        failed = sum(1 for r in self.validation_results if r["status"] == "FAIL")
        errors = sum(1 for r in self.validation_results if r["status"] == "ERROR")

        if total == 0:
            lines.append("검증한 Step 이 0건입니다.")
            return "\n".join(lines)

        lines.append("| 상태 | 건수 | 비율 |")
        lines.append("|:-----|:-----|:-----|")
        lines.append(f"| ✅ PASS | {passed} | {100*passed/total:.1f}% |")
        lines.append(f"| ⚠️ WARN | {warned} | {100*warned/total:.1f}% |")
        lines.append(f"| ❌ FAIL | {failed} | {100*failed/total:.1f}% |")
        lines.append(f"| 💥 ERROR | {errors} | {100*errors/total:.1f}% |")
        lines.append(f"| **총계** | **{total}** | **100%** |")

        # FAIL/WARN 상세. 건수는 PASS 여도 정렬 경고가 있으면 함께 싣는다 — 빼면 그 경고는 콘솔에만 남는다.
        issues = [r for r in self.validation_results
                  if r["status"] in ["FAIL", "WARN", "ERROR"] or r.get("ordering_warning")]

        if issues:
            lines.append("\n---\n")
            lines.append("## 수정 필요 항목")

            for r in issues:
                icon = {"FAIL": "❌", "WARN": "⚠️"}.get(r["status"], "↕️")
                lines.append(f"\n### {icon} {r['workflow_id']} - Step {r['step']}")
                lines.append(f"\n**상태**: {r['status']}")
                lines.append(f"\n**결과 건수**: {r['result_count']}")
                lines.append(f"\n**메시지**: {r['message']}")

                if r["search_terms"]:
                    lines.append(f"\n**검색어**: {', '.join(r['search_terms'])}")

                if r["expansion_suggestions"]:
                    lines.append("\n**확장 제안**:")
                    for term, suggestion in r["expansion_suggestions"].items():
                        lines.append(f"- `{term}` → `{', '.join(suggestion['expanded_terms'][:5])}`")

                if r["fixed_cypher"]:
                    lines.append("\n**수정된 쿼리 제안**:")
                    lines.append(f"```cypher\n{r['fixed_cypher'][:500]}\n```")

                # 정렬 경고
                if r.get("ordering_warning"):
                    lines.append(f"\n**정렬 경고**:\n{r['ordering_warning']}")

        # 전체 결과 테이블
        lines.append("\n---\n")
        lines.append("## 전체 결과")
        lines.append("\n| Workflow | Step | Status | Count | Search Terms |")
        lines.append("|:---------|:-----|:-------|:------|:-------------|")

        for r in self.validation_results:
            icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "ERROR": "💥"}.get(r["status"], "?")
            terms = ", ".join(r["search_terms"][:3]) if r["search_terms"] else "-"
            lines.append(f"| {r['workflow_id'][:20]} | {r['step']} | {icon} | {r['result_count']} | {terms} |")

        return "\n".join(lines)


def load_questions(workflow_file: Path) -> dict:
    """워크플로우 JSON 에서 {workflow_id: {step: 질문}} 을 만든다."""
    data = json.loads(workflow_file.read_text(encoding="utf-8"))
    workflows = data.get("workflows") if isinstance(data, dict) else None
    if not isinstance(workflows, list) or not workflows:
        raise ValueError("workflows는 비어 있지 않은 배열이어야 합니다")
    indexed = {}
    for workflow in workflows:
        if not isinstance(workflow, dict):
            raise ValueError("각 workflow는 객체여야 합니다")
        identity = workflow.get("workflow_id")
        if not isinstance(identity, str) or not identity.strip() or identity in indexed:
            raise ValueError("workflow_id는 고유한 문자열이어야 합니다")
        rows = workflow.get("questions")
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{identity}: questions는 비어 있지 않은 배열이어야 합니다")
        steps = {}
        for question in rows:
            if not isinstance(question, dict):
                raise ValueError(f"{identity}: 각 question은 객체여야 합니다")
            step, text = question.get("step"), question.get("question")
            if type(step) is not int or step < 1 or step in steps:
                raise ValueError(f"{identity}: step은 고유한 양의 정수여야 합니다")
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{identity}: question은 비어 있지 않은 문자열이어야 합니다")
            steps[step] = text
        indexed[identity] = steps
    return indexed


def key_mismatch(cypher_queries: dict, questions: dict) -> list:
    """(워크플로우, Step) 키가 한쪽에만 있는 것. 비어 있어야 검증을 시작한다."""
    cypher_keys = {(wf, step) for wf, steps in cypher_queries.items() for step in steps}
    question_keys = {(wf, step) for wf, steps in questions.items() for step in steps}
    return ([("Cypher 에만", k) for k in sorted(cypher_keys - question_keys)]
            + [("질문에만", k) for k in sorted(question_keys - cypher_keys)])


def main():
    parser = argparse.ArgumentParser(description="워크플로우 CQ 의 Cypher 를 RAN1 KG 에 미리 실행해 0건 · 정렬 위반을 찾는다.")
    parser.add_argument("workflow_file", nargs="?", type=Path, default=DEFAULT_WORKFLOW_FILE,
                        help="워크플로우 CQ 질문 JSON (기본: %(default)s)")
    args = parser.parse_args()

    print("=" * 60)
    print("CQ Pre-flight Validation")
    print("=" * 60)
    print(f"워크플로우: {args.workflow_file}")

    if not args.workflow_file.exists():
        print("오류: 워크플로우 JSON 이 없습니다.")
        sys.exit(2)
    try:
        questions = load_questions(args.workflow_file)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    cypher_queries = WORKFLOW_CYPHER_QUERIES

    mismatch = key_mismatch(cypher_queries, questions)
    if mismatch:
        print("오류: 질문과 Cypher 의 (워크플로우, Step) 키가 어긋납니다.")
        for side, (wf, step) in mismatch:
            print(f"  {side}: {wf} Step {step}")
        sys.exit(2)

    total_steps = sum(len(steps) for steps in cypher_queries.values())
    print(f"검증 대상: {len(cypher_queries)}개 워크플로우, {total_steps}개 Step")

    # Neo4j 연결
    driver = GraphDatabase.driver(os.getenv("NEO4J_URI", axis.bolt_uri(WG)), auth=credentials.neo4j_auth())
    try:
        driver.verify_connectivity()
        print("Neo4j 연결: OK")
        validator = CQValidator(driver)
        results = validator.validate_workflow(cypher_queries, questions)
    finally:
        driver.close()

    # 리포트 생성
    report = validator.generate_report()
    REPORT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(REPORT_OUTPUT, report)

    print(f"\n리포트 저장: {REPORT_OUTPUT}")

    # 요약
    passed = sum(1 for r in results if r["status"] == "PASS")
    warned = sum(1 for r in results if r["status"] == "WARN")
    failed = sum(1 for r in results if r["status"] in ["FAIL", "ERROR"])

    print("\n" + "=" * 60)
    print(f"검증 완료: {passed}/{total_steps} PASS")

    if failed > 0:
        print(f"⚠️  {failed}개 항목 수정 필요")
        sys.exit(1)
    else:
        print(f"검증 결과: PASS {passed}개 · WARN {warned}개")
        sys.exit(0)


if __name__ == "__main__":
    main()
