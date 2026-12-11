#!/usr/bin/env python3
"""generate_answer.py — Phase D 검색 컨텍스트·근거 검증 및 명시적 근거 검토 실행.

Spec: scripts/capability/answer/answer_pipeline/system_prompt.md (§0 doctrine + Critical rules)
LLM 호출: 기본 검색·검증은 0건. --evidence-mode는 승인 JSON CLI의 근거 유지보수·복구를 실행한다.

H4 (Phase D pipeline 통합):
  1. retrieve — v2 base + catalog enum + chapter context + domain_synonyms expand
     (catalog enum은 Qdrant 필터 조회 — 이 경로의 semantic 임베딩 검색은 없음)
  2. system_prompt.md §0 doctrine + Critical rules 를 답변 합성 규칙서로 제공
  3. 답변 합성(synthesis) — **승인된 Claude/Codex 세션이 직접 수행** (이 스크립트의 모델 호출 0건)
  4. post-processing — validate_grounding + glossary_check (LLM 미사용)

설계 (정책):
  - 기본 경로는 retrieval log(컨텍스트) + 검증이다. 명시적 evidence-mode는 공통 운영 엔진에 위임한다.
  - 임베딩은 로컬 전용(CLAUDE.md §1.2). 모델 호출의 실행 주체·범위는 현행 CLAUDE.md §1.2와 사용자 승인을 따른다.
  - `--validate <answer.md>`: retrieval context를 새로 만든 뒤 작성된 답변을 검증.

Usage:
  python3 generate_answer.py --q Q1                         # retrieval context 생성
  python3 generate_answer.py --q Q1 --validate "answer.md"  # grounding 검증

## Changelog (파일명 기반 추적에서 git history + __version__ 변수 추적으로 전환)

- v3.3.0: 명시 WG 어휘 선택과 활성 어휘 그룹의 선언 IE 후보를 카탈로그 조회에 전달.
- v3.2.1: 후처리 임시 파일을 성공·예외 경로 모두 정리; 실행·검증 범위 설명 정정
- v3.2 (cycle-04 audience-separation 2026-05-26~29): system_prompt §0 doctrine 명문화 + audit_trail 분리
- v3.1 (cycle-03 entity-layer 2026-05-22~23): entity-level Neo4j verify + items_extracted aggregation
- v3.0 (cycle-01 D16 fix 2026-05-14): cross-WG retrieval seed + Q_CONFIG 4-WG layered
- v2 (cycle-01 base): retrieval log v2 + catalog enum
- v1 (cycle-01 이전): 단순 외부 chat-completion 합성 (제거됨)
- cycle-05 (2026-05-29): 파일명 v3 suffix 제거. archive된 v1 generate_answer.py 의
  validate_grounding 함수를 본 모듈로 흡수 (alias 만들지 않고 단일 정본).
"""

from __future__ import annotations

__version__ = "3.3.0"

import argparse
import json
import shlex
import sys
from pathlib import Path

# Path setup
PIPELINE_DIR = Path(__file__).parent
sys.path.insert(0, str(PIPELINE_DIR))

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from common.atomic_io import write_json_atomic  # noqa: E402


def _question_key(value: str) -> str:
    """질문 키를 한 파일명 구성요소로 유지한다. 질문 전문은 question_text로 받는다."""
    if (not isinstance(value, str) or not value.strip() or value in {".", ".."}
            or any(c in value for c in ("/", "\\")) or any(ord(c) < 32 for c in value)):
        raise ValueError("질문 식별자는 경로·제어 문자 없이 한 이름으로 지정하세요")
    return value


def build_v3_retrieval_log(q: str, out_path: Path, question_text: str = "", ran_number: int = 1) -> dict:
    """v3 retrieval log = v2 base + catalog enum + chapter context + domain_vocab snapshot + feature auto seeds.

    English-canonical 전제(system_prompt §0.4 item 0): 여기로 들어오는 q/question_text 는
    영문 canonical 형이어야 한다. 비영어 질문은 답변 세션이 검색 전에 영어로 번역(승인된 답변 세션 직접)해
    넣는 것이 PRIMARY — corpus·임베딩이 영문이라 raw 비영어 쿼리를 직접 임베딩하면 cross-lingual
    오정렬. retrieve.py 의 korean-activator 는 잔여 토큰 FLOOR(안전망)일 뿐.
    """
    q = _question_key(q)
    from qdrant_client import QdrantClient
    from retrieve import (search_with_catalog_enum, infer_chapter_topic,
                          build_vocab_snapshot, feature_to_retrieval_seeds, vocab_to_retrieval_seeds)

    if type(ran_number) is not int or ran_number not in range(1, 6):
        raise ValueError("ran_number must select RAN1 through RAN5")

    qc = QdrantClient(host="localhost", port=6333)

    try:
        # 질문에 실제 활성화된 어휘의 선언 IE 후보와 Feature catalog seed를 함께 조회한다.
        # 후보의 출처 그룹·활성 어휘를 남겨 관계 단언이나 정답 선택과 구별한다.
        # 실제 조회 컬렉션은 spec_registry의 정본 WG 매핑을 따른다.
        vocab_snapshot = build_vocab_snapshot(question_text or q, ran_number=ran_number)
        matched_feats = vocab_snapshot.get("matched_features", [])
        cfg = vocab_to_retrieval_seeds(vocab_snapshot)

        # Load v2 base (벤치마크 Q만 존재; 비등록 질문은 base 없음 → 빈 base)
        v2_path = PROJECT_ROOT / f"logs/capability/answer/improvements/{q.lower()}_retrieval_log.json"
        v2_log = json.loads(v2_path.read_text()) if v2_path.exists() else {}

        # Catalog enum
        catalog = search_with_catalog_enum(
            qc, ran_number=ran_number, question=question_text or q,
            ie_prefixes=cfg.get("ie_prefixes", []),
            section_prefixes=cfg.get("section_prefixes", []),
            capability_patterns=cfg.get("capability_patterns", []),
        )

        # Annotate v2 chunks with chapter context
        def walk(o):
            if isinstance(o, dict):
                if o.get("specNumber") and o.get("sectionNumber"):
                    o["_chapter_context"] = infer_chapter_topic(o["specNumber"], o["sectionNumber"])
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        walk(v2_log)

        # F-1.0 + F-1.6: Feature catalog auto-retrieval seeds (Claude self-curation Feature 매핑 → IE/section/cap prefixes)
        feature_auto_seeds = feature_to_retrieval_seeds(matched_feats) if matched_feats else {}

        v3_log = {
            "metadata": {
                "version": "v3.2",
                "q": q,
                "ran_number": ran_number,
                "v2_base": str(v2_path),
                "augmentations": ["catalog_enum", "chapter_context", "domain_vocab_snapshot",
                                  "feature_auto_seeds", "vocabulary_candidate_catalog"],
                "llm_calls": 0,
            },
            "v2_base": v2_log,
            "v3_catalog_enum": catalog,
            "_domain_vocab": vocab_snapshot,         # ← Rule 21/22 LLM context
            "_feature_auto_seeds": feature_auto_seeds,  # ← Rule 24 Feature catalog 자동 seed
            "_catalog_candidate_seeds": cfg,
        }

        # E-5(P7 op4): 질의 시점 숙의 컨텍스트 주입 — D→E 역방향 ANCHORS 조인(1-hop). 비침습·LLM 신규호출 0.
        # "분리 주입"(anchor_injection_spec §9.3): hard(_deliberation_context, chunk-tier, Qdrant real-hit)
        # ∥ easy(_deliberation_threads, thread-tier, Neo4j-only pointer) → crowd-out 0. 인프라/모듈 장애는
        # D-retrieve 결과에 영향 없음(§1 non-invasive) — degrade dict 병합 후 계속.
        try:
            from deliberation_context import build_deliberation_context
            v3_log.update(build_deliberation_context(v3_log, question_text=question_text))
        except Exception as _e:  # noqa: BLE001
            _unavail = {"status": "unavailable", "reason": str(_e)}
            v3_log["_deliberation_context"] = _unavail
            v3_log["_deliberation_threads"] = _unavail
            v3_log["_deliberation_meta"] = {"error": "injection_failed", "reason": str(_e)}

        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(out_path, v3_log)
        return v3_log
    finally:
        qc.close()


def validate_grounding(answer: str, retrieval_log_path: Path) -> dict:
    """Post-validate: every specific identifier in answer should be in retrieval log.

    Accepted retrieval formats:
    - List-format hits may use 'section' instead of 'sectionNumber'
    - Extract section numbers from chunkIds like '38.214-5.2.1.4.3-001'
    - Allow N/A as chunkId (Cypher rows with no chunkId)
    - Treat a parent section number as grounded if any deeper sub-section
      (e.g., 5.2.1.4 is grounded if 5.2.1.4.3 is retrieved)
    """
    import re as _re
    log_str = retrieval_log_path.read_text(encoding="utf-8")
    log = json.loads(log_str)

    retrieved_chunk_ids = set()
    retrieved_ie_names = set()
    retrieved_sections = set()
    retrieved_deliberation_ids = set()   # E-5(§7.2): E 숙의 청크 id(sha1(threadKey)[:16]#sha1(msg_id)[:12]#청크 순번, message_identity.chunk_key)

    def walk(o):
        if isinstance(o, dict):
            # 구조 메타데이터는 식별자로 바꾸지 않고 실제 문자열 필드만 대조한다.
            for key, bucket in (("chunkId", retrieved_chunk_ids),
                                ("deliberation_chunkId", retrieved_deliberation_ids),
                                ("ieName", retrieved_ie_names),
                                ("sectionNumber", retrieved_sections),
                                ("section", retrieved_sections)):
                value = o.get(key)
                if isinstance(value, str) and value.strip():
                    bucket.add(value)
            # Also extract section number from chunkId pattern <spec>-<section>-<idx>
            cid = o.get("chunkId")
            if isinstance(cid, str):
                m = _re.search(r'-(\d+\.\d+(?:\.\d+)+[a-z]?)-\d+$', cid)
                if m:
                    retrieved_sections.add(m.group(1))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(log)

    issues = {"hallucinated_tdocs": [], "hallucinated_meetings": [],
              "missing_chunk_ids": [], "missing_ie_names": [],
              "ungrounded_sections": [], "missing_deliberation_ids": []}

    # 1. Specific TDoc / RP / R1- / R2- numbers
    cited_tdocs = set(_re.findall(r'\b(RP-\d{5,7}|R[1-5]-\d{5,7}|S[1-6]-\d{6,7})\b', answer))
    for t in sorted(cited_tdocs):
        if not _re.search(r'(?<![\w-])' + _re.escape(t) + r'(?![\w-])', log_str):
            issues["hallucinated_tdocs"].append(t)

    # 2. RAN#XX / RAN1#XX meeting numbers
    cited_meetings = set(_re.findall(r'\bRAN\d?#\d+[a-z\-]*\b', answer))
    for m in sorted(cited_meetings):
        if not _re.search(r'(?<![\w-])' + _re.escape(m) + r'(?![\w-])', log_str):
            issues["hallucinated_meetings"].append(m)

    # 3. chunkIds — but skip N/A placeholders
    cited_chunks = set(_re.findall(r'chunkId=([A-Za-z0-9._\-]+)', answer))
    for c in sorted(cited_chunks):
        if c.upper() in ("N", "N/A", "NA", "NONE", "NULL", "TBD", "FFS"):
            continue
        if c not in retrieved_chunk_ids:
            issues["missing_chunk_ids"].append(c)

    # 3b. E-5(§7.2·§6.3): deliberation=<chunkId> — email chunkId 는 '#' 포함, D normative `chunkId=`
    #     와 물리 분리된 별도 스킴. 답변이 인용한 숙의 청크가 실제 주입분(retrieval log)에 있는지 검증.
    cited_delib = set(_re.findall(r'deliberation=([A-Za-z0-9._#\-]+)', answer))
    for dc in sorted(cited_delib):
        if dc not in retrieved_deliberation_ids:
            issues["missing_deliberation_ids"].append(dc)

    # 4. IE names
    cited_ies = set(_re.findall(r'IE=([A-Za-z0-9_\-]+)', answer))
    for ie in sorted(cited_ies):
        if ie not in retrieved_ie_names:
            issues["missing_ie_names"].append(ie)

    # 5. Section numbers — capture deepest match (greedy: 5.2.1.5.4.2 not just 5.2.1.5)
    sections_in_answer = set(_re.findall(r'§(\d+(?:\.\d+)+[a-z]?)', answer))
    for s in sorted(sections_in_answer):
        if s in retrieved_sections:
            continue
        is_parent = any(rs.startswith(s + ".") for rs in retrieved_sections)
        if is_parent:
            continue
        in_chunk_body = False

        def find_in_chunks(o):
            nonlocal in_chunk_body
            if in_chunk_body:
                return
            if isinstance(o, dict):
                for fld in ("text", "text_preview", "content"):
                    t = o.get(fld) or ""
                    if isinstance(t, str) and _re.search(
                            r'(?<![\w.])' + _re.escape(s) + r'(?!\w)', t):
                        in_chunk_body = True
                        return
                for v in o.values():
                    find_in_chunks(v)
            elif isinstance(o, list):
                for x in o:
                    find_in_chunks(x)
        find_in_chunks(log)
        if not in_chunk_body:
            issues["ungrounded_sections"].append(s)

    return issues


def post_validate(answer: str, v3_log: dict) -> dict:
    """LLM 호출 없이 답변 검증.
    - validate_grounding (chunkId / IE / TDoc / meeting / section)
    - glossary_check (invented label)
    반환 카운트는 회수 컨텍스트와의 식별자·절·라벨 대조 결과이며,
    인용의 의미 정확성이나 실제 환각 여부를 확정하지 않는다.
    """
    from glossary_check import detect_invented_labels

    # Save v3 log temporarily so validate_grounding can read v2 base + E-5 숙의 블록.
    # E-5(§7.2): D normative(v2_base) 뿐 아니라 주입된 숙의 청크(_deliberation_context)도 검증 로그에
    # 병합 → 답변의 `deliberation=<chunkId>` 인용이 실제 주입분에 있는지 round-trip 검증(CQ-5.4).
    # 블록이 unavailable/[] 이면 sibling 키 자체가 없거나 빈 리스트 → 무영향.
    # 검증 근거는 답변 세션이 읽는 v3 로그의 회수 블록 전부다. v2 base 만 넣으면 catalog enum 으로
    # 회수한 IE · 청크 · 절이 근거 없음으로 잡힌다. 질의 확장 seed(_feature_auto_seeds)와 어휘
    # 스냅샷(_domain_vocab)은 회수 결과가 아니라서 넣지 않는다.
    base = v3_log.get("v2_base", {})
    if isinstance(base, dict):
        merged = dict(base)
    elif isinstance(base, list):
        merged = {"v2_base": base}
    else:
        raise ValueError("v2_base must be a retrieval object or list")
    merged["v3_catalog_enum"] = v3_log.get("v3_catalog_enum", {})
    for _k in ("_deliberation_context", "_deliberation_threads", "_deliberation_direct"):
        _blk = v3_log.get(_k)
        if isinstance(_blk, list):
            merged[_k] = _blk

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        v2_tmp = Path(td) / "retrieval_log.json"
        v2_tmp.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
        grounding = validate_grounding(answer, v2_tmp)

    glossary = detect_invented_labels(answer, merged)

    return {
        "grounding": grounding,
        "glossary": glossary,
        "summary": {
            "real_hallucinations": (
                len(grounding.get("hallucinated_tdocs", []))
                + len(grounding.get("hallucinated_meetings", []))
                + len(grounding.get("missing_chunk_ids", []))
                + len(grounding.get("missing_ie_names", []))
                + len(grounding.get("missing_deliberation_ids", []))  # E-5(§7.2): 미주입 숙의 인용
            ),
            "section_ungrounded_v2": len(grounding.get("ungrounded_sections", [])),
            "deliberation_ungrounded": len(grounding.get("missing_deliberation_ids", [])),
            "glossary_invented_labels_total": glossary.get("total_issues", 0),
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--q", required=True,
                    help="질문 식별자 (출력 로그 파일명·v2 base 조회 키). 특정 질문 집합에 "
                         "고정되지 않는다 — seed 는 --question-text/feature catalog 에서 도출")
    ap.add_argument("--dry-run", action="store_true",
                    help="(deprecated no-op) 기본 경로는 검색 컨텍스트 생성; 승인 CLI 실행은 --evidence-mode로 지정")
    ap.add_argument("--validate", help="답변 markdown 경로 — retrieval context 재생성 후 검증 (LLM 미사용)")
    ap.add_argument("--question-text", default="",
                    help="자연어 질문 전문 (vocab snapshot 정확도 향상용)")
    ap.add_argument("--ran-number", type=int, choices=range(1, 6), default=1,
                    help="도메인 어휘 WG 선택(기본 RAN1); 실제 spec 조회는 정본 WG로 dispatch")
    ap.add_argument("--evidence-mode", choices=("maintain", "recover"),
                    help="명시적 근거 유지보수/조건 복구; 승인 JSON CLI를 실제 실행")
    ap.add_argument("--evidence-input", type=Path)
    ap.add_argument("--evidence-output", type=Path)
    ap.add_argument("--runner-config", type=Path)
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--agent-timeout", type=int, default=3600)
    args = ap.parse_args()

    if args.evidence_mode:
        if args.validate or args.dry_run or not args.evidence_input or not args.evidence_output:
            ap.error("evidence mode requires input/output and is separate from --validate/--dry-run")
        sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
        from run_evidence_workflow import main as run_evidence
        command = ["--mode", args.evidence_mode, "--input", str(args.evidence_input),
                   "--output", str(args.evidence_output), "--timeout", str(args.agent_timeout)]
        if args.runner_config:
            command += ["--runner-config", str(args.runner_config)]
        if args.max_calls is not None:
            command += ["--max-calls", str(args.max_calls)]
        return run_evidence(command)
    if any((args.evidence_input, args.evidence_output, args.runner_config, args.max_calls is not None)):
        ap.error("evidence workflow arguments require --evidence-mode")

    try:
        q = _question_key(args.q)
    except ValueError as exc:
        ap.error(str(exc))
    out_retrieve = PROJECT_ROOT / f"logs/capability/answer/improvements/{q.lower()}_retrieval_log_v3_dryrun.json"

    # 1. retrieval v3 생성 (LLM 호출 X)
    print(f"[1] Building v3 retrieval log for {q}...")
    v3_log = build_v3_retrieval_log(q, out_retrieve, question_text=args.question_text,
                                  ran_number=args.ran_number)
    n_ie = sum(e["count"] for e in v3_log["v3_catalog_enum"]["ie_enums"])
    n_sec = sum(e["count"] for e in v3_log["v3_catalog_enum"]["section_enums"])
    n_cap = sum(e["count"] for e in v3_log["v3_catalog_enum"]["capability_enums"])
    vocab = v3_log.get("_domain_vocab", {})
    n_act = len(vocab.get("activated_synonym_groups", []))
    n_exp = len(vocab.get("expanded_queries", []))
    n_gap = len(vocab.get("vocab_gaps", []))
    print(f"    catalog: {n_ie} IE / {n_sec} sections / {n_cap} cap chunks")
    print(f"    vocab: {n_act} activated groups / {n_exp} expanded queries / {n_gap} known gaps")
    print(f"    Saved: {out_retrieve}")

    # 2. validate 모드
    if args.validate:
        ans = Path(args.validate).read_text()
        result = post_validate(ans, v3_log)
        print(f"\n[2] Post-validation:")
        s = result["summary"]
        print(f"    References absent from retrieval context: {s['real_hallucinations']}")
        print(f"    Unmatched section references: {s['section_ungrounded_v2']}")
        print(f"    Glossary invented labels: {s['glossary_invented_labels_total']}")
        # detail
        g = result["grounding"]
        if g.get("hallucinated_tdocs"):
            print(f"    ❌ TDocs: {g['hallucinated_tdocs']}")
        if g.get("hallucinated_meetings"):
            print(f"    ❌ Meetings: {g['hallucinated_meetings']}")
        if g.get("missing_chunk_ids"):
            print(f"    ❌ chunkIds: {g['missing_chunk_ids']}")
        if g.get("missing_ie_names"):
            print(f"    ❌ IEs: {g['missing_ie_names']}")
        if g.get("missing_deliberation_ids"):
            print(f"    ❌ deliberation: {g['missing_deliberation_ids']}")
        return

    # 3. 답변 합성 — 승인된 Claude/Codex 세션이 직접 수행 (이 스크립트의 모델 호출 0건)
    print("\n[3] Retrieval context 생성 완료. 답변 합성은 승인된 Claude/Codex 세션이 직접 수행합니다.")
    print("    규칙서: scripts/capability/answer/answer_pipeline/system_prompt.md (§0 doctrine + Critical rules)")
    print(f"    컨텍스트: {out_retrieve}")
    validation_command = ["python3", "generate_answer.py", f"--q={q}",
                          "--ran-number", str(args.ran_number)]
    if args.question_text:
        validation_command.append(f"--question-text={args.question_text}")
    validation_command += ["--validate", "answer.md"]
    print(f"    합성 후 grounding 검증: {shlex.join(validation_command)}")


if __name__ == "__main__":
    raise SystemExit(main())
