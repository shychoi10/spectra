#!/usr/bin/env python3
"""
phase3_sections.py — Phase-3 파서 출력에서 release를 제외한 절 키를 구성한다.

Spec: docs/tsg/RAN/domain-vocab/domain_mapping_spec.md §5 (related_sections 키 = `<spec>-<section>`)
배경: 파서의 sectionId 는 `<spec>-<release>-<section>` 이다. 도메인 사전의 키는 release 를 갖지 않으므로
      release 부분을 제거하고, 같은 키가 여러 release에 있으면 가장 최신 release의 제목·level을 쓴다.
사용: 01_extract_section_domains.py (절 도메인 매핑) · 04_merge_domain_synonyms.py (현재 입력에 없는 자동 절 참조 제거) ·
      05_validate_mapping.py (자동 절 참조 검증)
LLM 호출: 없음
"""

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402


def release_order(release: str) -> int:
    m = re.match(r'^Rel-(\d+)$', release or "")
    return int(m.group(1)) if m else -1


def load_sections(wg: str):
    """WG 의 `parsed_ts/{WG}/ts_*_Rel-*.json` 을 읽어 release 무관 Section 목록과 파일 수를 돌려준다."""
    input_dir = axis.tree_path("ontology_output", wg=wg.upper(), doc_type="parsed_ts")
    files = sorted(input_dir.glob("ts_*_Rel-*.json"))
    if not files:
        raise FileNotFoundError(f"Phase-3 파서 출력 없음: {input_dir}")
    docs = []
    for fp in files:
        with open(fp, 'r', encoding='utf-8') as f:
            docs.append(json.load(f))
    docs.sort(key=lambda d: release_order(d.get("release", "")))
    by_key = {}
    for d in docs:
        spec, release = d["spec_number"], d["release"]
        prefix = f"{spec}-{release}-"
        for sec in d.get("sections", []):
            sid = sec.get("sectionId", "")
            if not sid.startswith(prefix):
                raise ValueError(f"release 조각이 없는 sectionId: {sid} ({spec} {release})")
            key = f"{spec}-{sid[len(prefix):]}"
            by_key[key] = {
                "sectionId": key,
                "sectionNumber": sec.get("sectionNumber", ""),
                "sectionTitle": sec.get("sectionTitle", ""),
                "level": sec.get("level", 0),
            }
    return list(by_key.values()), len(files)


def all_section_keys(tsg: str = "RAN", wgs: list[str] | None = None) -> set:
    """TSG 의 모든 WG 에 걸친 release 무관 Section 키 합집합."""
    keys = set()
    for wg in (axis.wgs_of(tsg) if wgs is None else wgs):
        sections, _ = load_sections(wg)
        keys.update(s["sectionId"] for s in sections)
    return keys


def base_curated_sections(wg: str | None = None) -> set:
    """직접 관리하는 설정의 절 참조를 반환한다. 병합 단계에서는 이 참조를 보존한다."""
    if wg is not None:
        from curated_vocabulary import load_curated
        base = load_curated(wg)
        return {sec for info in base["synonyms"].values() for sec in info.get("related_sections", [])}
    path = PROJECT_ROOT / "ontology/config/domain_synonyms_base.json"
    with open(path, 'r', encoding='utf-8') as f:
        base = json.load(f)
    return {sec for info in base.get("synonyms", {}).values() for sec in info.get("related_sections", [])}


def dead_auto_sections(info: dict, base_sections: set, live_sections: set) -> list:
    """병합(04)이 자동 추가한 절 참조 중 현재 입력에 없는 참조를 반환한다.

    source 가 "original" 인 도메인만 본다. TR 이 새로 만들자고 한 절(phase-5-tr)과 병합 뒤에 손으로
    더한 그룹(source 없음)은 병합의 산출이 아니다. 직접 관리하는 설정의 절 참조도 보존한다.
    """
    if info.get("source") != "original":
        return []
    return [sec for sec in info.get("related_sections", [])
            if sec not in base_sections and sec not in live_sections]
