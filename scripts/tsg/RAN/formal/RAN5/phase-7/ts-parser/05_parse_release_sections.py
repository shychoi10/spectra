#!/usr/bin/env python3
"""05_parse_release_sections.py — RAN5 TS 절 본문의 release별 divergence 그룹핑 (VDB release-aware).

Spec: docs/tsg/RAN/formal/RAN5/phase-7/design-spec/tdoc_vectordb_specs(TS).md + docs/tsg/build/improvement-plans/release-aware-redesign-plan.md
Ontology: Qdrant ran5_ts_sections payload 확장 (specReleases/isLatest) — TTL 변경 없음.
배경: 현 ran5_ts_sections = latest-only. 과거 release에서 본문이 다른 절(또는 최신에서
  삭제된 절)은 semantic 검색 불가. 전수 per-release 재임베딩은 동일 본문 사본이 top-k를
  오염시키므로, (spec, 절번호)별 release 간 본문 hash 그룹핑으로 **divergent 그룹만**
  신규 임베딩 대상으로 산출한다(§3.6 step 0 선별 재임베딩).
사용:
  python3 scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/05_parse_release_sections.py
  → vectordb/parsed/ts/RAN5/release-aware/release_groups.json + 통계 stdout
LLM 호출: 0건 (docx 파싱 + hash 그룹핑만; 임베딩은 qdrant/02_load_release_points.py).

출력 스키마 (release_groups.json):
  {
    "wg": "RAN5",
    "specs": {spec: {"releases": [...], "newest": "Rel-19",
                     "inLatestLayer": bool}},
    "latest_groups":  [{spec, sectionNumber, releases:[...]}],          # payload 갱신용
    "embed_groups":   [{spec, sectionNumber, releases:[...], newestRel,  # 신규 임베딩용
                        chunks:[{chunkId, sectionId, ...payload 필드, text}]}],
    "stats": {...}
  }
"""
from __future__ import annotations

__version__ = "1.0.0"

import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic
WG = "RAN5"
RAW_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TS" / WG / "source"
OUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "ts" / WG / "release-aware"

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))
from ts_release_slots import body_parts, rel_key, release_dirs  # noqa: E402

# 같은 디렉토리의 Phase-7 파서 모듈 재사용 (파일명이 숫자로 시작 → importlib 로드)
_P7_PATH = Path(__file__).parent / "01_parse_ts_sections.py"
_spec = importlib.util.spec_from_file_location("p7_parser", _P7_PATH)
p7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p7)
from ts_source_context_publication import release_identity, SourceContextError


def section_ident(spec: str, sec_num: str, section_id: str | None) -> str:
    """청크가 속한 절의 식별 부분(절 번호 + 있으면 `-dupN`).

    분할 파트에서 같은 절 번호가 다시 나오면 Phase-7 파서는 sectionId 에만 `-dupN` 을
    달고 sectionNumber 는 원문 그대로 둔다(split_repeated_ids). 이 걸음은 절 번호로
    묶으므로 원래 절과 다시 나온 절의 청크가 한 목록에 함께 온다. 둘 다 chunkIndex 1 부터
    세기 때문에 접미사를 버리고 chunkId 를 만들면 서로 같은 id 가 되고, 적재에서 point id
    가 겹쳐 뒤엣것이 앞엣것을 덮는다. 그래서 접미사를 식별자에 그대로 싣는다.
    """
    base = f"{spec}-{sec_num}"
    if not section_id or section_id == base:
        return sec_num
    suffix = section_id[len(base):] if section_id.startswith(base) else ""
    if not re.fullmatch(r"-dup\d+", suffix):
        raise ValueError(f"절 식별자 형식이 예상과 다르다: sectionId={section_id!r}, 절 번호={sec_num!r}")
    return sec_num + suffix


def parse_release(spec: str, rel_dir: Path) -> list[dict]:
    """(spec, release) → Phase-7 동일 청크 리스트. 분할 파트는 문서 하나로 함께 파싱한다."""
    from ts_source_context_publication import qualify_producer_chunks
    source_files = body_parts(rel_dir)
    sections, _info = p7.parse_ts_document(spec, source_files)
    from ts_source_context_publication import producer_source_context
    context = producer_source_context("RAN5", spec, rel_dir.name, source_files, PROJECT_ROOT)
    chunks, _stats = p7.generate_chunks(sections, spec, source_context=context)
    return qualify_producer_chunks(chunks, WG, spec, rel_dir.name, source_files, PROJECT_ROOT)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print(f"release-aware VDB 절 그룹핑 — {WG}")
    print("=" * 70)

    specs_meta: dict[str, dict] = {}
    latest_groups: list[dict] = []
    embed_groups: list[dict] = []
    stats = defaultdict(int)

    # 최신판 층(01_parse_ts_sections.py 의 청크)은 TS_SPECS 의 spec 마다 같은 수집 원본의
    # 최신 release 본문을 같은 함수(`ts_release_slots.body_parts`)로 골라 만든다. 그래서 최신
    # release 를 품은 본문 묶음이 곧 이미 적재된 최신판 포인트이고, 나머지 묶음만 새로 임베딩한다.
    latest_layer = set(p7.TS_SPECS)
    spec_dirs = sorted(d for d in RAW_DIR.iterdir() if d.is_dir() and d.name != "metadata")
    for spec_dir in spec_dirs:
        spec = spec_dir.name
        # 본문 docx 가 풀리지 않은 release 는 파싱 대상이 아니므로 최신 판정에도 넣지 않는다
        # (Phase-3 `ts_release_slots.release_scope` 와 같은 기준).
        rel_dirs = release_dirs(spec_dir)
        if not rel_dirs:
            continue
        releases = [d.name for d in rel_dirs]
        newest = releases[-1]
        in_latest = spec in latest_layer
        specs_meta[spec] = {"releases": releases, "newest": newest, "inLatestLayer": in_latest}

        # release별 파싱 → (절번호 → {release: chunks})
        by_section: dict[str, dict[str, list[dict]]] = defaultdict(dict)
        for rel_dir in rel_dirs:
            rel = rel_dir.name
            try:
                chunks = parse_release(spec, rel_dir)
            except SourceContextError:
                raise
            except Exception as e:
                print(f"  [WARN] {spec} {rel} 파싱 실패: {e}")
                stats["parse_failures"] += 1
                continue
            if not chunks:
                print(f"[WARN] {spec} {rel}: no parsed release sections", file=sys.stderr)
                stats["parse_failures"] += 1
                continue
            per_sec: dict[str, list[dict]] = defaultdict(list)
            for c in chunks:
                per_sec[c["sectionNumber"]].append(c)
            for sec_num, sec_chunks in per_sec.items():
                by_section[sec_num][rel] = sec_chunks
            stats[f"chunks_{rel}"] += len(chunks)

        # 절별 release 그룹핑 (본문 hash)
        n_latest, n_embed_g, n_embed_c = 0, 0, 0
        for sec_num, rel_map in by_section.items():
            groups: dict[str, list[str]] = defaultdict(list)
            for rel, sec_chunks in rel_map.items():
                text_key = "\n\x00\n".join(
                    (c.get("text") or c.get("content", "")) for c in sec_chunks)
                h = hashlib.sha256(text_key.encode()).hexdigest()
                groups[h].append(rel)
            for h, rels in groups.items():
                rels = sorted(rels, key=rel_key)
                g_newest = rels[-1]
                is_latest_group = in_latest and newest in rels
                if is_latest_group:
                    latest_groups.append(
                        {"spec": spec, "sectionNumber": sec_num, "releases": rels})
                    n_latest += 1
                else:
                    # divergent 그룹 (기존 포인트 본문과 다른 release 본문) → 신규 임베딩
                    g_chunks = []
                    for c in rel_map[g_newest]:
                        nc = release_identity(c, spec, g_newest)
                        sec_ident = section_ident(spec, sec_num, nc.get("sectionId"))
                        nc["sectionId"] = f"{spec}-{sec_ident}"
                        nc["specNumber"] = spec
                        g_chunks.append(nc)
                    embed_groups.append(
                        {"spec": spec, "sectionNumber": sec_num, "releases": rels,
                         "newestRel": g_newest, "chunks": g_chunks})
                    n_embed_g += 1
                    n_embed_c += len(g_chunks)
        print(f"  {spec}: releases={len(releases)} sections={len(by_section)} "
              f"latest-그룹 {n_latest} / embed-그룹 {n_embed_g} (청크 {n_embed_c}) "
              f"최신판 층={in_latest}")
        stats["sections_total"] += len(by_section)
        stats["latest_groups"] += n_latest
        stats["embed_groups"] += n_embed_g
        stats["embed_chunks"] += n_embed_c

    # 수집 원본에서 release 본문의 절을 하나도 얻지 못했으면 빈 계획을 쓰지 않는다. 빈 계획이 정상
    # 산출처럼 기존 release_groups.json 을 덮어쓰므로 저장 전에 멈춘다.
    if stats.get("parse_failures", 0):
        print(f"🔴 선택한 release 파싱 실패 {stats['parse_failures']}건 — 기존 계획을 유지합니다")
        sys.exit(1)
    if not specs_meta or not stats.get("sections_total", 0):
        print(f"🔴 release 본문에서 얻은 절이 0개 — 계획을 쓰지 않습니다 (원본: {RAW_DIR})")
        sys.exit(1)

    # 임베딩 계획 안의 chunkId 로 point ID를 생성한다. 겹치면 적재에서 조용히 덮이므로
    # 계획을 쓰기 전에 막는다.
    id_counts = Counter(c["chunkId"] for g in embed_groups for c in g["chunks"])
    dup_ids = sorted(k for k, v in id_counts.items() if v > 1)
    if dup_ids:
        print(f"🔴 임베딩 계획에 겹치는 chunkId {len(dup_ids)}개 — 계획을 쓰지 않습니다: {dup_ids[:5]}")
        sys.exit(1)

    out = {
        "wg": WG,
        "specs": specs_meta,
        "latest_groups": latest_groups,
        "embed_groups": embed_groups,
        "stats": dict(stats),
    }
    out_path = OUT_DIR / "release_groups.json"
    write_json_atomic(out_path, out)
    print("\n" + "=" * 70)
    print(f"sections {stats['sections_total']} | latest-그룹 {stats['latest_groups']} | "
          f"embed-그룹 {stats['embed_groups']} (신규 임베딩 청크 {stats['embed_chunks']})")
    print(f"저장: {out_path}")


if __name__ == "__main__":
    main()
