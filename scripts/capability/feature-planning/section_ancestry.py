#!/usr/bin/env python3
"""Step 1 TS lexical 회수: 같은 원문의 정식 부모 절에 속한 직접 자식.

본문에 feature 이름이 없는 규범 절은 이름 검색의 dropped 처분을 바꾸지 않는다.
이 모듈은 원문 약어 정의·생산 파서·현재 KG/VDB를 따로 대조한 새 lexical 회수 기록을
만든다. 의미검색 점수·census·온톨로지는 보존하며 축 verdict의 원 판정 규칙을 사용한다.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common/common"))
from source_http import describe_request_failure, source_headers  # noqa: E402


FIELDS = ("chunkId", "sectionId", "specNumber", "sectionNumber", "sectionTitle",
          "level", "parentSectionId", "chunkIndex", "totalChunks", "text", "tokenCount")
METHOD = "section_ancestry_enum"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class UnboundSource(ValueError):
    """원문·판본·계층 또는 현재 Qdrant 포인트의 신원을 확정하지 못했다."""


def need(condition, message):
    if not condition:
        raise UnboundSource(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(text):
    return " ".join(str(text).split()).casefold()


def local(root, path):
    path = Path(path)
    need(not path.is_absolute() and ".." not in path.parts, "원문 경로 이탈")
    result = root / path
    inside = [result, *[p for p in result.parents if p != root and root in p.parents]]
    need(result.is_file() and not any(p.is_symlink() for p in inside),
         "원문·산출물 부재 또는 symlink")
    need(result.resolve().is_relative_to(root.resolve()), "저장소 밖 원문")
    return result


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


def paragraphs(source):
    with zipfile.ZipFile(source) as z:
        need(z.testzip() is None, "DOCX CRC 오류")
        document = ET.fromstring(z.read("word/document.xml"))
    return ["".join(e.text or "" if e.tag == W + "t" else "\t"
                    for e in p.iter() if e.tag in (W + "t", W + "tab"))
            for p in document.iter(W + "p")]


def identity_titles(step0, lines):
    """전체명 exact 또는 원문의 약어 정의쌍만 부모 이름 후보로 삼는다."""
    vocabulary = step0.get("probe_vocabulary") or {}
    terms = {norm(t) for t in [step0.get("feature_keyword", ""),
                             *vocabulary.get("descriptive", []),
                             *vocabulary.get("anchor", [])] if str(t).strip()}
    direct = {norm(step0.get("feature_keyword", ""))}
    abbreviations = {norm(t) for t in vocabulary.get("abbreviation", []) if str(t).strip()}
    expansions = {}
    for line in lines:
        pair = line.strip().split("\t")
        if len(pair) == 2 and norm(pair[0]) in abbreviations and norm(pair[1]) in terms:
            expansions[norm(pair[1])] = {"abbreviation": pair[0], "definition": line}
    return {t: expansions.get(t, {"feature_keyword": step0.get("feature_keyword")})
            for t in terms if t in expansions or t in direct}


def remote_archive(archive, url):
    """공식 URL의 ZIP 전체를 읽어 로컬 ZIP의 크기와 SHA-256을 대조한다."""
    digest, size = hashlib.sha256(), 0
    started = datetime.now(timezone.utc).isoformat()
    request = Request(url, headers=source_headers())
    try:
        with urlopen(request, timeout=45) as response:
            need(response.status == 200 and response.url == url, "공식 원격 ZIP 전체 응답 미확정")
            while block := response.read(1024 * 1024):
                size += len(block)
                need(size <= archive.stat().st_size, "공식 ZIP 크기 불일치")
                digest.update(block)
    except URLError as exc:
        raise UnboundSource(f"공식 원격 ZIP 접근 실패: {describe_request_failure(exc)}") from None
    need(size == archive.stat().st_size and digest.hexdigest() == sha(archive),
         "공식 원격 ZIP 원바이트 불일치")
    return {"archive_sha256": digest.hexdigest(), "archive_bytes": size,
            "retrieved_utc": started, "http_status": 200}


def origin(root, source, spec, release, version, wg, corpus):
    """공식 입력 기록 또는 공식 목록·다운로드 기록으로 출처와 ZIP member를 대조한다."""
    sources = [source] if isinstance(source, Path) else list(source)
    need(bool(sources), "원문 파일 집합 부재")
    source = sources[0]
    candidates = []
    for archive in sorted(source.parent.glob("*.zip")):
        with zipfile.ZipFile(archive) as z:
            names = [[n for n in z.namelist() if Path(n).name == part.name] for part in sources]
            if (all(len(row) == 1 for row in names)
                    and all(z.read(row[0]) == part.read_bytes() for row, part in zip(names, sources))
                    and z.testzip() is None):
                candidates.append(archive)
    need(len(candidates) == 1, "전체 DOCX와 정확히 같은 공식 ZIP member를 확정할 수 없음")
    archive = local(root, candidates[0].relative_to(root))
    for manifest in sorted((root / "scripts/common/bootstrap/config").glob("*.json")):
        value = json.loads(manifest.read_bytes())
        for row in value.get("inputs", []):
            if (row.get("wg"), row.get("spec"), row.get("release"), row.get("version")) != (wg, spec, release, version):
                continue
            url = urlparse(row.get("url", ""))
            need(url.scheme == "https" and url.netloc == "www.3gpp.org"
                 and url.path.startswith("/ftp/Specs/archive/")
                 and Path(url.path).name == archive.name
                 and row.get("docx_member") in {part.name for part in sources}
                 and row.get("sha256") == sha(archive)
                 and type(row.get("bytes")) is int and row["bytes"] == archive.stat().st_size,
                 "정식 입력 manifest와 실제 원문 불일치")
            return {"kind": "pinned_input_archive", "path": str(manifest.relative_to(root)),
                    "sha256": sha(manifest), "url": row["url"],
                    "archive": str(archive.relative_to(root)), "archive_sha256": sha(archive)}
    metadata = local(root, (corpus / "metadata/release_download_metadata.csv").relative_to(root))
    with metadata.open(newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if (r.get("spec"), r.get("release")) == (spec, release)]
    need(len(rows) == 1 and rows[0].get("version") == version
         and rows[0].get("filename") == archive.name and rows[0].get("status") in {"Downloaded", "Exists"},
         "다운로드 metadata와 원문 판본 불일치")
    listing_name = f"logs/common/bootstrap/inputs/spec-archive-TS-{wg}.json"
    if not (root / listing_name).exists():
        # 기존 수집 CSV는 판본 선택 근거다. 원격 원바이트를 지금 다시 읽어
        # 대조한 경우에만 공식 출처 확인 기록으로 인정한다.
        url = f"https://www.3gpp.org/ftp/Specs/archive/{spec[:2]}_series/{spec}/{archive.name}"
        return {"kind": "official_archive_current_byte_recheck", "path": str(metadata.relative_to(root)),
                "sha256": sha(metadata), "url": url, "archive": str(archive.relative_to(root)),
                **remote_archive(archive, url),
                "verified_members": [part.name for part in sources]}
    listing = local(root, listing_name)
    value = json.loads(listing.read_bytes())
    need(value.get("status") == "complete" and value.get("wg") == wg and value.get("doc_type") == "TS",
         "공식 archive 수집 미완료")
    rows = [r for r in value.get("specs", []) if r.get("spec") == spec]
    need(len(rows) == 1 and rows[0].get("availability") == "available", "공식 spec 목록 신원 미확정")
    row = rows[0]
    url = row.get("download_urls", {}).get(archive.name, "")
    parsed = urlparse(url)
    need(parsed.scheme == "https" and parsed.netloc == "www.3gpp.org"
         and parsed.path.startswith("/ftp/Specs/archive/") and Path(parsed.path).name == archive.name,
         "공식 목록에 원문 ZIP이 없음")
    evidence = {str(metadata.relative_to(root)): sha(metadata)}
    for key in ("parent_listing", "directory_listing"):
        receipt = row.get(key) or {}
        raw = local(root, receipt.get("raw_html", ""))
        need(receipt.get("http_status") == 200 and sha(raw) == receipt.get("sha256")
             and raw.stat().st_size == receipt.get("size_bytes"), "공식 목록 원바이트 미결속")
        evidence[str(raw.relative_to(root))] = sha(raw)
    return {"kind": "official_listing_and_current_archive", "path": str(listing.relative_to(root)),
            "sha256": sha(listing), "metadata_sha256": sha(metadata), "url": url,
            "archive": str(archive.relative_to(root)), **remote_archive(archive, url),
            "evidence_files": evidence}


def replay(root, wg, spec, release, source):
    """기존 생산 파서의 읽기 함수만 사용한다. 청크 생성·모델·파일 쓰기는 없다."""
    scripts = root / f"scripts/tsg/RAN/formal/{wg}"
    p3 = module(scripts / "phase-3/ts-parser/parse_ts_docx.py", "_ancestry_p3_" + wg)
    p7 = module(scripts / "phase-7/ts-parser/01_parse_ts_sections.py", "_ancestry_p7_" + wg)
    sources = [source] if isinstance(source, Path) else list(source)
    started = time.perf_counter()
    print(f"[section_ancestry] {wg} {spec} {release}: P3 원문 {len(sources)}파트 재파싱", file=sys.stderr, flush=True)
    with redirect_stdout(io.StringIO()):
        structure = p3.parse_spec_release(spec, release, sources[0].parent)
    print(f"[section_ancestry] {wg} {spec}: P3 {len(structure.sections)}절 / {time.perf_counter() - started:.1f}s; P7 재파싱", file=sys.stderr, flush=True)
    with redirect_stdout(io.StringIO()):
        sections, _ = p7.parse_ts_document(spec, sources)
    print(f"[section_ancestry] {wg} {spec}: P7 {len(sections)}절 / 누적 {time.perf_counter() - started:.1f}s", file=sys.stderr, flush=True)
    return ({s.section_id: {"sectionId": s.section_id, "sectionNumber": s.section_number,
                           "sectionTitle": s.section_title, "level": s.level,
                           "parentSectionId": s.parent_section_id,
                           "childSectionIds": s.child_section_ids} for s in structure.sections},
            {s.section_number: {"title": s.section_title, "parent": s.parent_section_id,
                                "level": s.level,
                                "text": p7.assemble_section_text(s),
                                "excluded": "void" if s.is_void else
                                    "container" if p7.is_container_section(s) else None}
             for s in sections})


def _overlapping_starts(text, body, start, stop):
    """지정 구간의 모든 중첩 일치를 선형 시간으로 찾는다(KMP)."""
    prefix = [0] * len(body)
    matched = 0
    for index in range(1, len(body)):
        while matched and body[index] != body[matched]:
            matched = prefix[matched - 1]
        if body[index] == body[matched]:
            matched += 1
        prefix[index] = matched
    matched = 0
    for index in range(start, min(stop, len(text))):
        while matched and text[index] != body[matched]:
            matched = prefix[matched - 1]
        if text[index] == body[matched]:
            matched += 1
        if matched == len(body):
            yield index + 1 - len(body)
            matched = prefix[matched - 1]


def check_chunks(chunks, source_text):
    need(bool(chunks), "선택 절에 실제 P7 본문 없음")
    n = len(chunks)
    need(all(type(c.get(k)) is int for c in chunks for k in ("chunkIndex", "totalChunks", "level", "tokenCount")),
         "P7 정수 필드 타입 불일치")
    need(all(c["tokenCount"] >= 0 for c in chunks), "P7 tokenCount 음수")
    need({c["chunkIndex"] for c in chunks} == set(range(1, n + 1))
         and all(c["totalChunks"] == n for c in chunks), "P7 분할 청크 누락·중복")
    whole = re.sub(r"\s", "", source_text)
    ends = [0]
    for c in sorted(chunks, key=lambda c: c["chunkIndex"]):
        body = re.sub(r"\s", "", c.get("text", ""))
        need(bool(body), "빈 본문")
        # 같은 문장이 반복되면 첫 일치만으로는 실제 중첩 경계를 정할 수 없다.
        # 앞 청크까지 연속으로 덮은 끝점 중 하나와 이어지는 모든 위치를 유지한다.
        following = []
        stop = ends[-1] + len(body)
        previous = 0
        for start in _overlapping_starts(whole, body, max(0, ends[0] - len(body)), stop):
            while previous < len(ends) and ends[previous] < start:
                previous += 1
            if previous < len(ends) and ends[previous] <= start + len(body):
                following.append(start + len(body))
        need(bool(following), "P7 본문이 원문 절의 연속 span이 아니거나 중간 누락")
        ends = following
    need(len(whole) in ends, "P7 청크가 원문 절 끝을 포함하지 않음")


def source_bundle(root, corpus, spec, p7):
    """생산 파서의 본문 선택과 일치하는 한 판본의 전체 분할 원문을 읽는다."""
    names = p7.get("sourceFiles")
    need(p7.get("specNumber") == spec and isinstance(names, list) and names
         and all(isinstance(n, str) for n in names) and len(set(names)) == len(names),
         "P7 복수 원문 중복 또는 spec 불일치")
    sources = [local(root, name) for name in names]
    release = p7.get("release")
    directory = corpus / spec / str(release)
    need(all(p.parent == directory for p in sources), "동일 원문·release 경로 미확정")
    shared = Path(__file__).resolve().parents[2] / "tsg/RAN/formal/common/phase-0"
    sys.path.insert(0, str(shared))
    from ts_release_slots import body_parts
    need(body_parts(directory) == sources, "생산 파서의 전체 본문 파트와 P7 원문 불일치")
    covers = sorted(directory.glob("*_cover.docx"))
    need(len(covers) == 1 or (not covers and len(sources) == 1),
         "원문 cover 선택 미확정")
    cover = local(root, (covers[0] if covers else sources[0]).relative_to(root))
    tracked = list(dict.fromkeys([cover, *sources]))
    before = {str(p.relative_to(root)): sha(p) for p in tracked}
    lines = paragraphs(cover)
    identities = [re.fullmatch(r"3GPP\s+TS\s+(\d{2}\.\d{3}(?:-\d+)*)\s*V(\d+\.\d+\.\d+).*", s.strip()) for s in lines[:30]]
    identities = [m.groups() for m in identities if m]
    releases = [m.group(1) for s in lines[:30] if (m := re.fullmatch(r"\(Release\s+(\d+)\)", s.strip()))]
    need(len(identities) == 1 and identities[0][0] == spec and len(releases) == 1
         and release == "Rel-" + releases[0], "원문 cover spec/release/version 미확정")
    for part in sources:
        if part != cover:
            lines.extend(paragraphs(part))
    return sources, tracked, lines, release, identities[0][1], before


def direct_children(parent, index):
    identifiers = parent["childSectionIds"]
    need(len(set(identifiers)) == len(identifiers)
         and set(identifiers) == {s["sectionId"] for s in index.values()
                                  if s.get("parentSectionId") == parent["sectionId"]},
         "P3 부모/자식 목록 불일치")
    need(all(identifier in index for identifier in identifiers), "P3 자식 절 부재")
    children = [index[identifier] for identifier in identifiers]
    prefix = parent["sectionNumber"].split(".")
    need(all(c["sectionNumber"].split(".")[:-1] == prefix for c in children),
         "직접 자식 아닌 번호 prefix")
    return children


def anchored_parents(index, p7, anchors, step0, definitions):
    """used 본문과 feature 이름을 포함한 원문 조상 절의 연결을 대조한다."""
    terms = {norm(step0.get("feature_keyword", ""))}
    terms.update(definitions)
    terms.update(norm(d["abbreviation"]) for d in definitions.values() if d.get("abbreviation"))
    terms.discard("")
    patterns = [re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])") for term in terms]
    def identity(text):
        return any(pattern.search(norm(text)) for pattern in patterns)
    by_chunk = {}
    for chunk in p7.get("chunks", []):
        by_chunk.setdefault(chunk.get("chunkId"), []).append(chunk)
    selected, proofs = {}, []
    for anchor in anchors:
        chunks = by_chunk.get(anchor.get("chunkId"), [])
        need(anchor.get("disposition") == "used" and len(chunks) == 1
             and isinstance(anchor.get("body"), str) and anchor["body"] == chunks[0].get("text"),
             "구조 anchor의 used 처분·P7 원문 불일치")
        if not identity(anchor["body"]):
            continue
        section_id = f"{p7['specNumber']}-{p7['release']}-{chunks[0]['sectionNumber']}"
        need(section_id in index, "구조 anchor의 P3 절 부재")
        parent_id = index[section_id].get("parentSectionId")
        if not parent_id:
            continue
        path, seen = [], {section_id}
        while parent_id:
            need(parent_id in index and parent_id not in seen, "P3 조상 누락 또는 순환")
            seen.add(parent_id)
            node = index[parent_id]
            path.append(node)
            if identity(node["sectionTitle"]):
                selected[path[0]["sectionId"]] = path[0]
                proofs.append({"chunkId": anchor["chunkId"],
                               "body_sha256": hashlib.sha256(anchor["body"].encode()).hexdigest(),
                               "path": [section_id, *[p["sectionId"] for p in path]],
                               "identity_ancestor": node["sectionId"]})
                break
            parent_id = node.get("parentSectionId")
    return list(selected.values()), proofs


def validate(root, wg, spec, collection, step0, *, graph, scroll, replay_source=replay,
             anchors=()):
    """검증된 직접 자식만 lexical probe로 반환. 어긋나면 used를 한 건도 반환하지 않는다."""
    sys.path.insert(0, str(root / "scripts/common/common"))
    import axis
    corpus = axis.tree_path("corpus", wg=wg, doc_type="TS", slot="source", root=root)
    p7path = local(root, (axis.tree_path("vectordb_parsed", wg=wg, doc_type="ts", root=root) / spec / "chunks.json").relative_to(root))
    p7raw = p7path.read_bytes()
    p7 = json.loads(p7raw)
    sources, tracked, lines, release, version, before = source_bundle(root, corpus, spec, p7)
    p3path = local(root, (axis.tree_path("ontology_output", wg=wg, doc_type="parsed_ts", root=root) / f"ts_{spec}_{release}.json").relative_to(root))
    p3raw = p3path.read_bytes()
    p3 = json.loads(p3raw)
    need((p3.get("spec_number"), p3.get("release"), p3.get("specVersion")) == (spec, release, version)
         and isinstance(p3.get("parts"), list) and len(p3["parts"]) == len(sources)
         and set(p3["parts"]) == {source.name for source in sources}, "P3/P7 공통 원문 판본 불일치")
    before[str(p3path.relative_to(root))] = hashlib.sha256(p3raw).hexdigest()
    before[str(p7path.relative_to(root))] = hashlib.sha256(p7raw).hexdigest()
    definitions = identity_titles(step0, lines)
    sections = p3.get("sections", [])
    index = {s["sectionId"]: s for s in sections}
    need(len(index) == len(sections), "P3 절 신원 중복")
    anchor_proofs = []
    excluded_anchors = []
    if anchors:
        current_ids = {chunk.get("chunkId") for chunk in p7.get("chunks", [])}
        excluded_anchors = [{"chunkId": anchor.get("chunkId"), "reason": "not_in_current_source"}
                            for anchor in anchors if anchor.get("chunkId") not in current_ids]
        current_anchors = [anchor for anchor in anchors if anchor.get("chunkId") in current_ids]
        candidates, anchor_proofs = anchored_parents(index, p7, current_anchors, step0, definitions)
        exact = [s for s in sections if norm(s.get("sectionTitle", "")) in definitions and s.get("childSectionIds")]
        need(len(exact) <= 1, "feature 전체명에 대응하는 부모 절이 유일하지 않음")
        candidates = list({s["sectionId"]: s for s in [*exact, *candidates]}.values())
    else:
        candidates = [s for s in sections if norm(s.get("sectionTitle", "")) in definitions and s.get("childSectionIds")]
        need(len(candidates) <= 1, "feature 전체명에 대응하는 부모 절이 유일하지 않음")
    if not candidates:
        return None
    groups = {parent["sectionId"]: (parent, direct_children(parent, index)) for parent in candidates}
    for proof in anchor_proofs:
        for identifier in proof["path"][1:]:
            parent = index[identifier]
            groups.setdefault(identifier, (parent, direct_children(parent, index)))
    children_by_id = {child["sectionId"]: child for parent in candidates
                      for child in groups[parent["sectionId"]][1]}
    children = list(children_by_id.values())
    source_origin = origin(root, tracked, spec, release, version, wg, corpus)
    origin_paths = [root / source_origin['path'], root / source_origin['archive']]
    before.update({str(p.relative_to(root)): sha(p) for p in origin_paths})
    before.update(source_origin.get("evidence_files", {}))
    actual3, actual7 = replay_source(root, wg, spec, release, sources)
    observed_sections = {s["sectionId"]: s for parent, kids in groups.values() for s in [parent, *kids]}
    for s in observed_sections.values():
        actual = actual3.get(s["sectionId"], {})
        need(all(type(s.get(k)) is type(v) and s.get(k) == v for k, v in actual.items())
             and bool(actual), "원문 재해석과 P3 제목·계층 불일치")
    selected, excluded = [], []
    for child in children:
        parent = index[child["parentSectionId"]]
        number = child["sectionNumber"]
        chunks = [c for c in p7.get("chunks", []) if c.get("sectionNumber") == number]
        actual = actual7.get(number, {})
        need(actual.get("title") == child["sectionTitle"] and actual.get("parent") == f"{spec}-{parent['sectionNumber']}", "원문/P7 자식 제목·부모 불일치")
        # 실제 원 producer의 void/container 판정만 제외한다. 본문 절 누락은 실패다.
        if not chunks:
            need(actual.get("excluded") in {"void", "container"}, "실제 본문 자식의 P7 청크 전량 누락")
            excluded.append({"sectionNumber": number, "reason": actual["excluded"]})
            continue
        need(not actual.get("excluded"), "원 producer 제외 절에 P7 청크 존재")
        need(all(c.get("sectionTitle") == child["sectionTitle"] and c.get("parentSectionId") == actual["parent"]
                 and c.get("specNumber") == spec and c.get("sectionId") == f"{spec}-{number}"
                 and type(c.get("level")) is type(actual.get("level"))
                 and c.get("level") == actual.get("level") for c in chunks), "P7 자식 신원 불일치")
        check_chunks(chunks, actual.get("text", ""))
        selected.extend(chunks)
    need(bool(selected), "부모 아래 회수할 실제 본문 없음")
    expected = {c["chunkId"]: c for c in selected}
    need(len(expected) == len(selected), "P7 chunkId 중복")
    graph_before = {identifier: graph(parent, kids, spec, release, version)
                    for identifier, (parent, kids) in groups.items()}
    numbers, identifiers = [c["sectionNumber"] for c in children], sorted(expected)
    points = scroll(collection, spec, numbers, identifiers)
    need(len(points) == len(expected), "현재 Qdrant 선택집합 누락 또는 복수점")
    seen = set()
    for point in points:
        p = point["payload"]
        cid = p.get("chunkId")
        need(cid in expected and cid not in seen, "다른 collection/edition 또는 chunkId 복수점")
        seen.add(cid)
        need(all(type(p.get(k)) is type(expected[cid].get(k)) and p.get(k) == expected[cid].get(k) for k in FIELDS), "현재 Qdrant 점과 원 P7 11필드 불일치")
    need(scroll(collection, spec, numbers, identifiers) == points
         and {identifier: graph(parent, kids, spec, release, version)
              for identifier, (parent, kids) in groups.items()} == graph_before, "검증 중 DB 변경")
    need(all(sha(root / p) == value for p, value in before.items()), "검증 중 원문/파싱 산출물 변경")
    hits = [{"chunkId": c["chunkId"], "score": None, "spec": spec,
             "sectionNumber": c["sectionNumber"], "disposition": "used", "_body": c["text"],
             "reason": f"동일 원문 {release} V{version}: {c['parentSectionId']}의 실제 직접 자식; 본문·판본·P3/P7/KG/Qdrant exact 대조 (의미검색 점수 아님)"} for c in selected]
    return {"kind": "lexical", "query": " | ".join(parent["sectionTitle"] for parent in candidates), "collection": collection,
            "collection_kind": "sections", "spec": spec, "top": len(selected), "method": METHOD,
            "probe_method": METHOD, "lane": "anchor_identifier", "lexical_class": "anchor_identifier", "round": 1,
            "hits": hits, "structural_provenance": {"files": before, "origin": source_origin,
                "derivation": "original_read_only_parsers_and_complete_section_spans",
                "parents": candidates, "children": children, "queried_section_count": len(children),
                "queried_chunk_count": len(expected), "query_scope": "current_source_p7_chunk_ids",
                "excluded_children": excluded,
                "definition": ({"used_anchor_paths": anchor_proofs, "excluded_anchors": excluded_anchors} if anchors else
                               definitions[norm(candidates[0]["sectionTitle"])]),
                "spec": spec, "release": release, "version": version, "graph": graph_before,
                "points": [{"pointId": p["id"], "chunkId": p["payload"]["chunkId"],
                            "body_sha256": hashlib.sha256(p["payload"]["text"].encode()).hexdigest()} for p in points]}}


def live_graph(wg, parent, children, spec, release, version):
    from neo4j import GraphDatabase, READ_ACCESS
    import planning_common as common
    driver = GraphDatabase.driver(common.bolt_uri(wg), auth=common.NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            dbid = session.run("CALL db.info() YIELD id RETURN id").single()["id"]
            count = session.run("MATCH (p:Section {sectionId:$parent}) RETURN count(p) AS n",
                                parent=parent["sectionId"]).single()["n"]
            need(type(count) is int and count == 1, "현재 KG feature 부모 노드가 유일하지 않음")
            rows = session.run("""MATCH (p:Section {sectionId:$parent})-[f:HAS_SUB_SECTION]->(c:Section)
                OPTIONAL MATCH (c)-[b:PARENT_SECTION]->(back:Section)
                OPTIONAL MATCH (other:Section)-[incoming:HAS_SUB_SECTION]->(c)
                OPTIONAL MATCH (c)-[belongs:BELONGS_TO_SPEC]->(s:Spec)
                OPTIONAL MATCH (p)-[parent_belongs:BELONGS_TO_SPEC]->(ps:Spec)
                RETURN p.sectionTitle AS title,c.sectionId AS child,c.sectionTitle AS child_title,
                  s.specNumber AS spec,s.specRelease AS release,s.specVersion AS version,
                  ps.specNumber AS parent_spec,ps.specRelease AS parent_release,ps.specVersion AS parent_version,
                  count(DISTINCT f) AS forward,count(DISTINCT b) AS backward,count(DISTINCT s) AS specs,
                  collect(DISTINCT back.sectionId) AS parents,count(DISTINCT back) AS parent_nodes,
                  count(DISTINCT incoming) AS incoming,count(DISTINCT other) AS incoming_parents,
                  count(DISTINCT belongs) AS spec_edges,count(DISTINCT parent_belongs) AS parent_spec_edges
                ORDER BY child""", parent=parent["sectionId"])
            got = [dict(row) for row in rows]
            expected = sorted([{"title": parent["sectionTitle"], "child": c["sectionId"], "child_title": c["sectionTitle"],
                                "spec": spec, "release": release, "version": version,
                                "parent_spec": spec, "parent_release": release, "parent_version": version,
                                "forward": 1, "backward": 1, "specs": 1,
                                "parents": [parent["sectionId"]], "parent_nodes": 1,
                                "incoming": 1, "incoming_parents": 1,
                                "spec_edges": 1, "parent_spec_edges": 1} for c in children], key=lambda c: c["child"])
            need(got == expected, "현재 KG 부모·직접 자식·역방향·동일 Spec 판본 불일치")
            return {"database_id": dbid, "parent_node_count": count, "rows": got}
    finally:
        driver.close()


def live_scroll(client, collection, spec, numbers, chunk_ids):
    from qdrant_client.models import Filter
    condition = Filter(**{"must": [{"key": "specNumber", "match": {"value": spec}},
                                     {"key": "sectionNumber", "match": {"any": numbers}},
                                     {"key": "chunkId", "match": {"any": chunk_ids}}]})
    out, offset, seen_offsets = [], None, set()
    while True:
        points, offset = client.scroll(collection_name=collection, scroll_filter=condition,
                                       limit=128, offset=offset, with_payload=True, with_vectors=False)
        out.extend({"id": p.id, "payload": p.payload} for p in points)
        if offset is None:
            return sorted(out, key=lambda p: str(p["id"]))
        key = json.dumps(offset, sort_keys=True)
        need(key not in seen_offsets, "현재 Qdrant scroll offset 반복")
        seen_offsets.add(key)
