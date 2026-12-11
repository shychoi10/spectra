#!/usr/bin/env python3
"""온톨로지 속성·관계의 활용도를 확인하는 Tier 2 후보 CQ를 생성한다.

문항과 기준값은 아래 TIER2 선언에서 관리한다.
--verify-only는 기존 후보 파일이 현재 생성 규칙과 일치하는지 검사한다.

Spec: docs/common/process/spectra_operations_rulebook.md §3.6; CLAUDE.md §5.6.
Ontology: 공통 CQ의 schema 활용도 회귀 기준.
Cycle: 공통 데이터 품질 CQ Tier 2 생성과 읽기 전용 대조.
배경: 검토된 기준값과 측정 근거를 보존하며 후보를 생성한다.
사용: --verify-only로 디스크 후보와 대조한다.
LLM 호출: 없음.
"""
from __future__ import annotations
import sys
from pathlib import Path

_CQ_FIX_STATE = Path.home() / ".local" / "state" / "spectra-cq-root-fix"

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common" / "common"))
import axis  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emitted_gates  # noqa: E402

# 실측 baseline (측정)
TIER2 = [
    # (wg, phase, cq_id, category, question, cypher)
    (
        "RAN4", 4, "CQ-RAN4-P4-DQ-T2-01", "schema_usage_affects_test_spec_total",
        "RAN4 KG의 AFFECTS_TEST_SPEC 관계 총 인스턴스가 baseline 7,137 대비 ±5% 이내인가? (RF→Test 영향 추적 schema 회귀 감지)",
        "MATCH ()-[r:AFFECTS_TEST_SPEC]->() WITH count(r) AS c WHERE c >= 6780 AND c <= 7493 RETURN c, 6780 AS lo, 7493 AS hi"
    ),
    (
        "RAN4", 4, "CQ-RAN4-P4-DQ-T2-02", "schema_usage_affects_test_spec_top_target",
        "RAN4 CR이 38.533 (RRM Test Spec)에 영향 미치는 관계 수가 baseline 1,501 대비 ±10% 이내인가? (top target 회귀 감지)",
        "MATCH (c:CR)-[r:AFFECTS_TEST_SPEC]->(s:Spec {specNumber: '38.533'}) WITH count(r) AS c WHERE c >= 1351 AND c <= 1651 RETURN c, 1351 AS lo, 1651 AS hi"
    ),
    (
        "RAN5", 4, "CQ-RAN5-P4-DQ-T2-01", "schema_usage_affects_test_spec_total",
        "RAN5 KG의 AFFECTS_TEST_SPEC 관계 총 인스턴스가 baseline 6,292 대비 ±5% 이내인가? (Conformance test schema 회귀 감지)",
        "MATCH ()-[r:AFFECTS_TEST_SPEC]->() WITH count(r) AS c WHERE c >= 5977 AND c <= 6606 RETURN c, 5977 AS lo, 6606 AS hi"
    ),
    (
        "RAN5", 4, "CQ-RAN5-P4-DQ-T2-02", "schema_usage_affects_test_spec_top_target",
        "RAN5 CR이 38.523-2 (Protocol Test Spec)에 영향 미치는 관계 수가 baseline 767 대비 ±10% 이내인가?",
        "MATCH (c:CR)-[r:AFFECTS_TEST_SPEC]->(s:Spec {specNumber: '38.523-2'}) WITH count(r) AS c WHERE c >= 690 AND c <= 843 RETURN c, 690 AS lo, 843 AS hi"
    ),
    (
        "RAN1", 2, "CQ-RAN1-P2-DQ-T2-01", "schema_usage_moderated_by_total",
        "RAN1 KG의 Summary→Company MODERATED_BY 관계 총 인스턴스가 baseline 3,435 대비 ±10% 이내인가? (Moderator 자산 회귀 감지)",
        "MATCH (s:Summary)-[r:MODERATED_BY]->() WITH count(r) AS c WHERE c >= 3091 AND c <= 3778 RETURN c, 3091 AS lo, 3778 AS hi"
    ),
    (
        "RAN1", 2, "CQ-RAN1-P2-DQ-T2-02", "schema_usage_moderated_by_top_company",
        "RAN1 top moderator Ericsson의 Summary moderate 횟수가 baseline 381 대비 ±15% 이내인가? (top moderator 분포 회귀 감지)",
        "MATCH (s:Summary)-[:MODERATED_BY]->(c:Company {companyName: 'Ericsson'}) WITH count(s) AS c WHERE c >= 324 AND c <= 438 RETURN c, 324 AS lo, 438 AS hi"
    ),
    (
        "RAN3", 2, "CQ-RAN3-P2-DQ-T2-01", "schema_usage_moderated_by_total",
        "RAN3 KG의 MODERATED_BY 관계 총 인스턴스가 baseline 254 대비 ±10% 이내인가?",
        "MATCH (s:Summary)-[r:MODERATED_BY]->() WITH count(r) AS c WHERE c >= 228 AND c <= 279 RETURN c, 228 AS lo, 279 AS hi"
    ),
    (
        "RAN2", 4, "CQ-RAN2-P4-DQ-T2-01", "schema_usage_affects_test_spec_total",
        "RAN2 KG의 AFFECTS_TEST_SPEC 관계 총 인스턴스가 baseline 111 대비 ±15% 이내인가? (소규모 자산이라 tolerance 더 큼)",
        "MATCH ()-[r:AFFECTS_TEST_SPEC]->() WITH count(r) AS c WHERE c >= 94 AND c <= 127 RETURN c, 94 AS lo, 127 AS hi"
    ),
    (
        "RAN1", 1, "CQ-RAN1-P1-DQ-T2-01", "schema_usage_cr_pack_total",
        "RAN1 KG의 BELONGS_TO_CR_PACK 관계 총 인스턴스가 baseline 1,948 대비 ±10% 이내인가? (CRPack 무결성 회귀 감지)",
        "MATCH ()-[r:BELONGS_TO_CR_PACK]->() WITH count(r) AS c WHERE c >= 1753 AND c <= 2142 RETURN c, 1753 AS lo, 2142 AS hi"
    ),
    (
        "RAN1", 1, "CQ-RAN1-P1-DQ-T2-02", "schema_usage_cr_pack_distribution",
        "RAN1 CRPack 분배 분포(avg=4.1, max=25, packs_with_cr=475)가 모두 baseline 대비 ±15% 이내인가? (분포 변동 + 평균 변동 동시 감지)",
        "MATCH (cr:CR)-[r:BELONGS_TO_CR_PACK]->(p:CRPack) WITH p, count(r) AS sz WITH avg(sz) AS avg_sz, max(sz) AS max_sz, count(p) AS packs WHERE avg_sz >= 3.49 AND avg_sz <= 4.72 AND max_sz >= 21 AND max_sz <= 28 AND packs >= 404 AND packs <= 546 RETURN avg_sz, max_sz, packs"
    ),
    (
        "RAN5", 3, "CQ-RAN5-P3-DQ-T2-02", "schema_usage_references_section_total",
        'RAN5 KG의 REFERENCES_SECTION 관계 총 인스턴스가 baseline 78,912 대비 ±5% 이내인가? (test↔core spec 섹션 참조 구조 회귀 감지, 가장 큰 미테스트 자산)',
        'MATCH ()-[r:REFERENCES_SECTION]->() WITH count(r) AS c WHERE c >= 74966 AND c <= 82857 RETURN c, 74966 AS lo, 82857 AS hi'
    ),
    (
        "RAN5", 3, "CQ-RAN5-P3-DQ-T2-03", "schema_usage_references_section_top_target",
        'RAN5 Section→Section 참조 중 38.533 (RRM Test) 타겟이 baseline 20,476 대비 ±10% 이내인가? (top target spec 회귀 감지)',
        "MATCH (src:Section)-[r:REFERENCES_SECTION]->(tgt:Section)-[:BELONGS_TO_SPEC]->(s:Spec {specNumber: '38.533'}) WITH count(r) AS c WHERE c >= 18428 AND c <= 22523 RETURN c, 18428 AS lo, 22523 AS hi"
    ),
]

DATE = "2026-04-25"

# 기준선을 옮긴 자리의 근거. 생성기가 리터럴을 덮어쓰므로 근거도 여기 살아야
# 재생성 뒤에 남는다(숫자와 근거를 다른 곳에 두면 한쪽만 낡는다).
NOTES = {
    "CQ-RAN3-P2-DQ-T2-01": (
        "재고정 211 → 254. 옛 기준선은 선언이 아니라 회차의 합집합을 쟀다. "
        "생산자는 회차마다 회사 이름을 다시 해소해 MERGE 하는데 이 관계에는 정리가 "
        "없어 옛 간선이 남았고, 실측에서 Summary 31 개가 차수 2 로 코드가 같은 자리에 "
        "적어 둔 Cardinality 0..1 을 어기고 있었다(238 + 62 = 300). 선언을 다시 도출하니 "
        "쌍 254 · 선언 밖 간선 46 · 누락 0 이었고, 도출 전 옛 간선을 떨어내도록 생산자를 "
        "고친 뒤 DB 는 254(차수 전부 1)로 도출과 대칭차 0 이다. "
        "같은 결함을 RAN1 은 _run 스탬프와 미사용 간선 쓸기로 이미 닫아 두었고 RAN3 만 "
        "뒤처져 있었다. 대역은 이 파일의 절단 관례대로 int(254*0.9)=228, int(254*1.1)=279."
    ),
    "CQ-RAN4-P4-DQ-T2-01": (
        "재고정 6,234 → 7,137. 원인은 입력 범위다. Phase-0 CR 추출기가 예전에는 CR 목록이 "
        "가리키는 TSG zip 만 풀었고(RAN4 2,040 · 목록 밖 394 는 풀지 않음), 지금은 TSG zip "
        "전부를 푼다(2,442, 추출 로그의 Success 402 · Skipped 2,040). 새로 풀린 zip 에서 "
        "CRPack 168 개 · CR 1,638 건이 생겼고, 옛 파싱본(6,252 쌍)과 지금 파싱본의 "
        "(CR, Spec) 쌍을 대조하면 늘어난 885 쌍이 전부 이 새 CR 에서 나오고 사라진 쌍은 0 이다. "
        "DB 수는 파싱본이 요구하는 쌍 집합과 같다. 설명률 885 / 903 = 98.0%, 잔차 +18 은 "
        "옛 기준선 6,234 와 옛 파싱본 6,252 사이의 차로 이번 변경 이전부터 있던 것이며 "
        "분해하지 못했다. 대역은 이 파일의 절단 관례대로 "
        "int(7137*0.95)=6780, int(7137*1.05)=7493."
    ),
    "CQ-RAN5-P4-DQ-T2-01": (
        "재고정 5,545 → 6,292. 원인은 RAN4 T2-01 과 같은 입력 범위 변경이다. CR 추출기가 "
        "CR 목록이 가리키는 TSG zip 1,522 만 풀다가(목록 밖 280 은 풀지 않음) 전부 1,802 를 "
        "풀게 되었다(Success 280 · Skipped 1,522). 새 CRPack 197 개의 CR 과 기존 Pack 에 "
        "새로 붙은 CR 14 건, 합 3,111 건이 늘어난 747 쌍 전부를 지고 사라진 쌍은 0 이다. "
        "설명률 747 / 747 = 100%. 대역은 이 파일의 절단 관례대로 "
        "int(6292*0.95)=5977, int(6292*1.05)=6606. "
        "그 앞의 재고정 5,004 → 5,545 근거: 옛 기준선은 Phase-4 재파싱분을 그래프에 다 싣지 않은 "
        "상태(확장 CR 23,192 · 전체 동기화 보류)를 쟀다. 전량을 싣자 Phase-1 Tdoc List 밖 "
        "CR 이 backfill 노드로 생겼고, 그 노드들이 525 간선을 진다(실측: 출발 CR 이 "
        ":Tdoc 이 아닌 것 525 · :Tdoc:CR 인 것 5,020). 설명률 525 / 541 = 97.0%, "
        "잔차 +16 은 :Tdoc:CR 쪽 증가인데 옛 파싱본이 남아 있지 않아 분해하지 못했다. "
        "당시 대역은 int(5545*0.95)=5267, int(5545*1.05)=5822 였다."
    ),
    "CQ-RAN5-P3-DQ-T2-02": (
        f'재고정 14,709 → 42,706. 이 수는 새 측정이 아니라 디스크가 이미 지니고 있던 release-aware 기준선이다. 생성기 리터럴만 씨 뿌린 시점에 멈춰 있었고, 내가 그 생성기를 다시 돌려 디스크의 새 기준선을 낡은 값으로 덮었다. 대역 [40570, 44841] 은 release-aware 재적재 당시의 Phase-3 baseline 갱신([31308,34603] → [40570,44841])과 drift 측정(42,706 통과)에서 되찾았고, 이 파일의 절단 관례로 int(42706*0.95)=40570 · int(42706*1.05)=44841 이 네 끝점 모두 그 기록과 일치해 기준선이 42,706 임을 못 박는다. 🔴 질문 산문은 재구성본이다 — 덮이기 전 문장은 어느 생산자에도 살아 있지 않았고(이 파일을 쓰는 생산자는 생성기 하나뿐) 되찾은 것은 수뿐이다. 판정을 정하는 것은 cypher 이므로 게이트는 온전하다.\n\n새 측정 세대의 채택 기록. 실제 측정 시각 2026-10-21T13:58:04.427801+00:00. 정식 참조 전용 적재와 별도 실제 사후 대조를 검토하여 기준값 78,912을 승인했다. 기존 허용 비율과 정수 절단을 유지한다. 선택 66개와 제외 117개의 세대를 고정했다. 과거 기준선과 현행 생성 세대 사이의 모든 역사적 원인은 소급 확정하지 않는다. 검토 범위와 한계: 선택 66개 native 전체 재생성과 201개 capture 절의 본문 및 셀, exact 비교 대상 253쌍의 분담 수동 검토와 432개 원문 인용 대조를 채택한다. 변경하지 않은 모든 참조의 의미나 corpus 전체 인용 재현율 및 대상 원문 정의의 전체 검토를 주장하지 않는다. 기존 기준선과 현재 생성 세대 사이의 모든 역사적 증가 원인은 불명확한 채 보존한다. 새 숫자는 실제 단일 트랜잭션 적용 이후 독립 native 읽기 전용 전체 참조 대조에서 측정했다. 근거: actual_apply_receipt={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_canonical_reference_native_actual/apply_native_receipt.json SHA256 15805eccb46a5f542bf7948d9c704aa0b530bbc3e25ed0956d20ab2a71156253 actual_post_apply_measurement={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_canonical_reference_native_actual/post_apply_verified_measurement.json SHA256 10cdef33720bd0c10c3787f89f439dd6e4d408d151b4802db3ce47e2041e25f0 native66_completion={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_citation_native_actual_reviewed/status.json SHA256 8cdbac637bd33697aaf068a323c758cad444b81d46add7dc03cba7bb0640a678 complete_semantic_review={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_fresh_manual_combined_root_validation_format_corrected/receipt.json SHA256 8d96448c7926ff7469b97b4ca8e887a52c372edbe5b051c4806d645c45d37021'
    ),
    "CQ-RAN5-P3-DQ-T2-03": (
        f'재고정 5,297 → 16,157. 위 T2-02 와 같은 자리·같은 사고에서 나왔다. 대역 [14541, 17772] 은 같은 갱신표와 당시 측정(16,157 통과)에서 되찾았고 int(16157*0.9)=14541 · int(16157*1.1)=17772 로 양 끝이 맞는다. 🔴 질문 산문은 재구성본이다(수는 되찾았고 문장은 아니다).\n\n새 측정 세대의 채택 기록. 실제 측정 시각 2026-10-21T13:58:04.427801+00:00. 정식 참조 전용 적재와 별도 실제 사후 대조를 검토하여 기준값 20,476을 승인했다. 기존 허용 비율과 정수 절단을 유지한다. 선택 66개와 제외 117개의 세대를 고정했다. 과거 기준선과 현행 생성 세대 사이의 모든 역사적 원인은 소급 확정하지 않는다. 검토 범위와 한계: 선택 66개 native 전체 재생성과 201개 capture 절의 본문 및 셀, exact 비교 대상 253쌍의 분담 수동 검토와 432개 원문 인용 대조를 채택한다. 변경하지 않은 모든 참조의 의미나 corpus 전체 인용 재현율 및 대상 원문 정의의 전체 검토를 주장하지 않는다. 기존 기준선과 현재 생성 세대 사이의 모든 역사적 증가 원인은 불명확한 채 보존한다. 새 숫자는 실제 단일 트랜잭션 적용 이후 독립 native 읽기 전용 전체 참조 대조에서 측정했다. 근거: actual_apply_receipt={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_canonical_reference_native_actual/apply_native_receipt.json SHA256 15805eccb46a5f542bf7948d9c704aa0b530bbc3e25ed0956d20ab2a71156253 actual_post_apply_measurement={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_canonical_reference_native_actual/post_apply_verified_measurement.json SHA256 10cdef33720bd0c10c3787f89f439dd6e4d408d151b4802db3ce47e2041e25f0 native66_completion={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_citation_native_actual_reviewed/status.json SHA256 8cdbac637bd33697aaf068a323c758cad444b81d46add7dc03cba7bb0640a678 complete_semantic_review={_CQ_FIX_STATE}/records/codex_resume/gate_resolution_20261021_1547/graph/ran5_fresh_manual_combined_root_validation_format_corrected/receipt.json SHA256 8d96448c7926ff7469b97b4ca8e887a52c372edbe5b051c4806d645c45d37021'
    ),
}


USAGE = """usage: generate_tier2.py [--verify-only] [--rebaseline]

  (기본)          디스크 gate 와 리터럴이 같을 때만 다시 쓴다
  --verify-only   쓰기 없이 대조만 (게이트 진입점)
  --rebaseline    cypher gate 가 바뀌거나 디스크의 CQ 가 빠지는 재생성을 명시적으로 승인
"""


def out_path_for(wg: str, phase: int) -> Path:
    return axis.tree_path("logs", wg=wg, phase=phase) / "cq_test_dataset.dq_tier2_candidates.json"


def build_questions() -> dict[tuple[str, int], list[dict]]:
    grouped: dict[tuple[str, int], list[dict]] = {}
    for wg, phase, cq_id, cat, q, cypher in TIER2:
        entry = {"id": cq_id, "category": cat, "question": q, "cypher": cypher}
        if cq_id in NOTES:
            entry["baseline_note"] = NOTES[cq_id]
        grouped.setdefault((wg, phase), []).append(entry)
    return grouped


def make_metadata(wg: str, phase: int) -> dict:
    return {
        "version": "DQ-T2-v1.0",
        "wg": wg,
        "phase": phase,
        "purpose": f"{wg} Phase-{phase} schema 활용도 회귀 감지 CQ 후보 (Tier 2)",
        "baseline_date": DATE,
        "tolerance": "±5~20% (자산 규모별 차등)",
        "note": "기존 cq_test_dataset.json 미수정. 사용자 머지 검토 후 반영.",
    }


def main(argv: list[str] | None = None) -> int:
    flags = emitted_gates.parse_flags(sys.argv[1:] if argv is None else argv, USAGE)
    if flags is None:
        return 2
    verify_only, rebaseline = flags
    # 실 DB 와 다시 재지는 않는다. 그 대조는 CQ 러너와 baseline drift 검사의 일이고,
    # 생성기가 실측을 따라 기준선을 옮기면 baseline 의 회귀 감지 능력 자체가 사라진다.
    return emitted_gates.run(build_questions(), out_path_for, make_metadata,
                             verify_only=verify_only, rebaseline=rebaseline,
                             label="tier2 candidates", literal_name="TIER2", note_place="NOTES")


if __name__ == "__main__":
    sys.exit(main())
