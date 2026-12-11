#!/usr/bin/env python3
"""02_parse_release_chunks.py — RAN5 TR 절 본문의 release별 divergence 그룹핑 (TR release-aware).

Spec: docs/tsg/RAN/formal/RAN5/phase-9/design-spec/tdoc_vectordb_specs(TR).md + docs/tsg/build/improvement-plans/tr-release-aware-plan.md §3 Stage 2
Ontology: Qdrant ran5_tr_sections payload 확장 (specReleases/isLatest/releaseAware) — TTL 변경 없음.
Cycle: tr-release-aware (TS release-aware 패턴의 선별 TR 확장)
배경: TR 150개 archive 전수 실측 결과 multi-release(living) TR은 14개뿐(RAN5 2:
  38.903 test tolerances / 38.905 test point derivation — 둘 다 Rel-15~19 5개 final).
  대상 TR은 수집 원본(`source`)에 Rel-* 하위 디렉토리 존재 여부로 자동 식별(하드코드 금지).
  (TR, 절번호)별 release 본문 SHA-256 그룹핑으로 divergent 그룹만 신규 임베딩
  대상으로 산출하고, ontology/input docx를 의사-release("__input__")로 포함해
  기존 VDB 포인트와의 본문 일치를 hash로 판별한다(stem 휴리스틱 단독 금지).
  RAN5 파서는 (sections, info) 튜플 반환 + generate_chunks(sections, tr, tr_meta)
  시그니처(타 WG와 다름) — Phase-9 main 흐름을 그대로 따른다.
사용:
  python3 scripts/tsg/RAN/formal/RAN5/phase-9/tr-parser/02_parse_release_chunks.py
  → vectordb/parsed/tr/RAN5/release-aware/release_groups.json + 통계 stdout
LLM 호출: 0건 (docx 파싱 + hash 그룹핑만; 임베딩은 qdrant/02_load_release_points.py).
"""
from __future__ import annotations

__version__ = "1.0.0"

import hashlib
import importlib.util
import json
import re
from collections import defaultdict
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))
from ts_release_slots import release_docx  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_pick  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic
WG = "RAN5"
RAW_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TR" / WG / "source"
OUT_DIR = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / WG / "release-aware"

# 같은 디렉토리의 Phase-9 파서 모듈 재사용 (파일명이 숫자로 시작 → importlib 로드)
_P9_PATH = Path(__file__).parent / "01_parse_tr_sections.py"
_spec = importlib.util.spec_from_file_location("p9_parser", _P9_PATH)
p9 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p9)

INPUT_REL = "__input__"


def rel_key(rel: str) -> int:
    m = re.match(r"Rel-(\d+)", rel)
    return int(m.group(1)) if m else -1


def find_main_docx(rel_dir: Path, tr: str) -> Path | None:
    """release 디렉토리에서 TR 본문 docx (첨부 zip 해제물 제외)."""
    doc_id = tr.replace(".", "").replace("-", "")
    # 배포본은 source, 우리 변환물은 derived 에 있다 — 한 release 를 읽는 일은
    # 슬롯 두 곳을 보는 일이다(ts_release_slots).
    cands = [d for d in release_docx(rel_dir)
             if d.stem.replace("-", "").replace(".", "").startswith(doc_id)]
    # 표지(`… Cover page.docx`)도 이름이 TR 번호로 시작해 후보가 된다. 본문 후보가 남으면
    # 표지를 빼고 고른다(docx_pick).
    cands = docx_pick.prefer_body(cands)
    return cands[-1] if cands else None


def parse_docx(tr: str, docx_path: Path, tr_meta: dict) -> list[dict]:
    """단일 docx → Phase-9 동일 청크 리스트 (RAN5 main 흐름과 동일 순서)."""
    sections, _info = p9.parse_tr_for_vectordb(tr, docx_path)
    chunks, _stats = p9.generate_chunks(sections, tr, tr_meta)
    return chunks


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print(f"TR release-aware 절 그룹핑 — {WG}")
    print("=" * 70)

    all_meta = p9.load_tr_meta_from_neo4j()

    trs_meta: dict[str, dict] = {}
    latest_groups: list[dict] = []
    embed_groups: list[dict] = []
    stats = defaultdict(int)

    living = sorted(d.name for d in RAW_DIR.iterdir()
                    if d.is_dir() and d.name != "metadata" and list(d.glob("Rel-*")))
    print(f"living TR (Rel-* 디렉토리 보유): {living}")

    for tr in living:
        rel_dirs = sorted((RAW_DIR / tr).glob("Rel-*"), key=lambda p: rel_key(p.name))
        releases = [d.name for d in rel_dirs]
        newest = releases[-1]
        tr_meta = all_meta.get(tr, {})

        # 기존 VDB 포인트의 출처(ontology/input docx)를 의사-release로 파싱
        input_ok = False
        by_section: dict[str, dict[str, list[dict]]] = defaultdict(dict)
        input_name = p9.TR_FILES.get(tr)
        input_path = p9.resolve_docx(p9.INPUT_DIR / tr, input_name) if input_name else None
        if input_path and input_path.exists():
            try:
                input_chunks = parse_docx(tr, input_path, tr_meta)
                if not input_chunks:
                    raise ValueError("ontology/input 본문 청크가 비어 있습니다")
                per_sec_i: dict[str, list[dict]] = defaultdict(list)
                for c in input_chunks:
                    per_sec_i[c["sectionNumber"]].append(c)
                for sec_num, sec_chunks in per_sec_i.items():
                    by_section[sec_num][INPUT_REL] = sec_chunks
                input_ok = True
            except Exception as e:
                print(f"  [WARN] {tr} input 파싱 실패: {e}")
                stats["parse_failures"] += 1
        else:
            print(f"  [WARN] {tr}: ontology/input 미발견")
            stats["parse_failures"] += 1
        trs_meta[tr] = {"releases": releases, "newest": newest, "input_parsed": input_ok}

        for rel_dir in rel_dirs:
            rel = rel_dir.name
            docx = find_main_docx(rel_dir, tr)
            if docx is None:
                print(f"  [WARN] {tr} {rel}: 본문 docx 미발견")
                stats["parse_failures"] += 1
                continue
            try:
                chunks = parse_docx(tr, docx, tr_meta)
            except Exception as e:
                print(f"  [WARN] {tr} {rel} 파싱 실패: {e}")
                stats["parse_failures"] += 1
                continue
            if not chunks:
                print(f"[WARN] {tr} {rel}: no parsed release sections", file=sys.stderr)
                stats["parse_failures"] += 1
                continue
            per_sec: dict[str, list[dict]] = defaultdict(list)
            for c in chunks:
                per_sec[c["sectionNumber"]].append(c)
            for sec_num, sec_chunks in per_sec.items():
                by_section[sec_num][rel] = sec_chunks
            stats[f"chunks_{rel}"] += len(chunks)
            stats["release_sections_total"] += len(per_sec)

        # 절별 release 그룹핑 (본문 hash)
        n_latest, n_embed_g, n_embed_c = 0, 0, 0
        for sec_num, rel_map in by_section.items():
            groups: dict[str, list[str]] = defaultdict(list)
            for rel, sec_chunks in rel_map.items():
                text_key = "\n\x00\n".join(c.get("text", "") for c in sec_chunks)
                h = hashlib.sha256(text_key.encode()).hexdigest()
                groups[h].append(rel)
            for h, rels in groups.items():
                has_input = INPUT_REL in rels
                real = sorted((r for r in rels if r != INPUT_REL), key=rel_key)
                if not real:
                    # input 본문이 어느 release-final과도 불일치(중간 버전 산출 절) —
                    # 기존 포인트는 TR 기본 specReleases 유지, 임베딩 없음
                    stats["input_only_groups"] += 1
                    continue
                g_newest = real[-1]
                if has_input:
                    latest_groups.append(
                        {"tr": tr, "sectionNumber": sec_num, "releases": real})
                    n_latest += 1
                else:
                    g_chunks = []
                    for c in rel_map[g_newest]:
                        nc = dict(c)
                        idx = nc.get("chunkIndex", 1)
                        nc["chunkId"] = f"{tr}-{g_newest}-{sec_num}-{int(idx):03d}"
                        g_chunks.append(nc)
                    embed_groups.append(
                        {"tr": tr, "sectionNumber": sec_num, "releases": real,
                         "newestRel": g_newest, "chunks": g_chunks})
                    n_embed_g += 1
                    n_embed_c += len(g_chunks)
        print(f"  {tr}: releases={len(releases)} sections={len(by_section)} "
              f"latest-그룹 {n_latest} / embed-그룹 {n_embed_g} (청크 {n_embed_c}) "
              f"input_parsed={input_ok}")
        stats["sections_total"] += len(by_section)
        stats["latest_groups"] += n_latest
        stats["embed_groups"] += n_embed_g
        stats["embed_chunks"] += n_embed_c

    # 수집 원본에서 release 본문의 절을 하나도 얻지 못했으면 빈 계획을 쓰지 않는다. 빈 계획이 정상
    # 산출처럼 기존 release_groups.json 을 덮어쓰므로 저장 전에 멈춘다.
    if not living or not stats.get("release_sections_total", 0) or stats.get("parse_failures", 0):
        print(f"🔴 release 본문에서 얻은 절이 0개 — 계획을 쓰지 않습니다 (원본: {RAW_DIR})")
        sys.exit(1)

    out = {
        "wg": WG,
        "trs": trs_meta,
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
