#!/usr/bin/env python3
"""
verifier_loop.py — SPECTRA 답변의 인용 본문을 모아 검토 프롬프트를 만드는 도구.

이 모듈은 답변의 chunkId 표기를 검색 기록과 연결하고 VERIFY_PROMPT_TEMPLATE를
채운다. 모델을 호출하거나 주장의 의미적 지지 여부를 판정하지 않으며, 응답 파서나
재생성 루프도 제공하지 않는다. 프롬프트의 판정 요청은 실행된 검증 결과가 아니다.

검색 기록을 재귀 순회해 식별자별 첫 비어 있지 않은 text 또는 text_preview 문자열을
선택한다. 본문이 없는 인용 식별자는 missing_chunk_ids로 보고한다.
build_verify_prompt의 bodies에는 선택한 값을 반환하지만 프롬프트에는 각 값의 앞
1,500자만 넣는다. 근거의 진위·완전성·주장과의 정합성은 별도로 검토해야 한다.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from common.payload_text import first_text_field


def _cited_chunk_ids(answer: str) -> set[str]:
    cited = set(re.findall(r'chunkId=([A-Za-z0-9._\-]+)', answer))
    return {c for c in cited if c.upper() not in ("N", "N/A", "NA", "NONE", "NULL", "TBD", "FFS")}


def extract_chunk_bodies(answer: str, retrieval_log: dict) -> dict[str, str]:
    """답변의 chunkId= 표기에 매칭되는 검색 기록 값을 식별자별로 모은다.

    정규식은 대괄호 인용 형식을 요구하지 않고 placeholder 표기를 일부 제외한다.
    재귀 순회 중 첫 비어 있지 않은 text 또는 text_preview 문자열을 선택한다.
    식별자가 로그에 없거나 본문이 없으면 결과에 포함하지 않는다.

    Returns: {chunkId: 선택한 본문 문자열}
    """
    cited = _cited_chunk_ids(answer)

    bodies: dict[str, str] = {}

    def walk(o):
        if isinstance(o, dict):
            cid = o.get("chunkId")
            if isinstance(cid, str) and cid in cited and cid not in bodies:
                for field in ("text", "text_preview"):
                    text = first_text_field(o, (field,))
                    if text.strip():
                        bodies[cid] = text
                        break
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(retrieval_log)
    return bodies


VERIFY_PROMPT_TEMPLATE = """You are a strict fact-verifier for a SPECTRA RAG answer.

The answer is built from retrieval chunks. For each [chunkId=XYZ] citation in the answer,
the surrounding sentence(s) must be **directly supported** by the chunk body (verbatim or
reasonable paraphrase). Speculation, training-knowledge injection, or chunk-mismatched
generalizations count as hallucination.

Your task: identify any claim in the answer that is NOT supported by its cited chunk body.

Definitions:
- "supported": claim text is directly in chunk body OR is a faithful paraphrase
- "partial": some of the claim is in the chunk; rest is inferred or extrapolated
- "unsupported": claim contradicts the chunk OR is not derivable from it

Respond as JSON array (or [] if no issues found):
[
  {{
    "claim": "<the specific claim text from the answer, 1-2 sentences>",
    "chunkId_cited": "<the chunkId in [chunkId=...]>",
    "verdict": "supported|partial|unsupported",
    "issue": "<short explanation only for partial/unsupported>"
  }}
]

ONLY include partial and unsupported claims in the array. supported claims are not listed.

==================== ANSWER ====================
{answer}

==================== CITED CHUNK BODIES ====================
{chunk_bodies}

==================== VERIFICATION (JSON) ====================
"""


def build_verify_prompt(answer: str, retrieval_log: dict) -> dict:
    """매칭된 인용 값을 이용해 검토 프롬프트를 만든다 (모델 호출·판정 없음).

    프롬프트에는 각 본문의 앞 1,500자만 넣고 bodies에는 선택한 값을 반환한다.
    missing_chunk_ids는 본문을 찾지 못한 인용을 뜻한다. prompt가 None이면
    검토할 본문이 없으며, note로 인용 부재와 본문 누락을 구분한다.

    Returns:
        {
          "prompt": <프롬프트 문자열 또는 None>,
          "cited_chunk_count": <매칭된 고유 식별자 수>,
          "bodies": {chunkId: 선택한 본문 값},
          "missing_chunk_ids": [본문이 없는 인용 식별자],
        }
    """
    bodies = extract_chunk_bodies(answer, retrieval_log)
    missing = sorted(_cited_chunk_ids(answer) - bodies.keys())
    if not bodies:
        return {"prompt": None, "cited_chunk_count": 0, "bodies": {},
                "missing_chunk_ids": missing,
                "note": "Cited chunk bodies unavailable" if missing else "No chunkId citations found"}
    body_text = "\n\n".join(
        f"[chunkId={cid}]\n{body[:1500]}"
        for cid, body in sorted(bodies.items())
    )
    if missing:
        body_text = "Missing source bodies: " + ", ".join(missing) + "\n\n" + body_text
    prompt = VERIFY_PROMPT_TEMPLATE.format(answer=answer, chunk_bodies=body_text)
    return {"prompt": prompt, "cited_chunk_count": len(bodies), "bodies": bodies,
            "missing_chunk_ids": missing}


# =============================================================================
# CLI entrypoint — 검토 프롬프트 파일 생성 (모델 호출·판정·응답 파싱 없음)
# =============================================================================

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2:
        print("Usage: verifier_loop.py <answer_md_path> <retrieval_log_path>")
        print("  → cited chunk body 추출 + verify 프롬프트 생성 (LLM 호출 없음).")
        print("  실제 semantic 검증은 Claude 세션이 build_verify_prompt 결과를 직접 판정.")
        sys.exit(1)

    answer_path = Path(args[0])
    log_path = Path(args[1])
    answer = answer_path.read_text(encoding="utf-8")
    retrieval_log = json.loads(log_path.read_text(encoding="utf-8"))

    built = build_verify_prompt(answer, retrieval_log)
    print(f"Answer: {answer_path.name}")
    print(f"Retrieval log: {log_path.name}")
    print(f"Cited chunks: {built['cited_chunk_count']}")
    if built["missing_chunk_ids"]:
        print("Cited chunk bodies unavailable: " + ", ".join(built["missing_chunk_ids"]))
    if not built["prompt"]:
        print(built["note"])
        sys.exit(2 if built["missing_chunk_ids"] else 0)

    out = PROJECT_ROOT / "logs/capability/answer/improvements/verify_prompt.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(built["prompt"], encoding="utf-8")
    print(f"Verify prompt saved: {out}")
    print("→ Claude 세션이 이 프롬프트를 직접 판정 → 응답 JSON 배열이 결과다.")
    sys.exit(2 if built["missing_chunk_ids"] else 0)
