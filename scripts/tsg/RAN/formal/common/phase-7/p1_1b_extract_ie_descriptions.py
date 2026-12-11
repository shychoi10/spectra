#!/usr/bin/env python3
"""p1_1b_extract_ie_descriptions.py — ASN.1 IE 설명 표의 검색 본문 추출·적재.

발견: 사용자 지적
- 38.331 docx에 'XXX field descriptions' 표 721건 있는데 우리 컬렉션 0건
- root cause: P1.1 추출기(extract_asn1_from_docx)가 SEQUENCE { ... } 본문만 매칭, description 표 무시

본 도구:
1. docx에서 ASN.1 SEQUENCE/CHOICE 정의 + 그 직후의 'XXX field descriptions' 표를 함께 추출
2. 각 IE 의 field description 본문만 chunk 하나로 만든다(chunkId `<spec>-asn1-<IE_NAME>-desc-001`).
   SEQUENCE 본문 chunk 는 만들지 않는다(P1.1 컬렉션의 몫).
3. --apply 시 ran{N}_{--collection-suffix}(기본 ts_ie_descriptions) 컬렉션을 이번 청크 목록에 맞춘다
   (apply_p1_to_wg.sync_collection): 컬렉션이 없으면 만들고, 바뀐·새 청크는 업서트, 글이 같은 청크는
   payload 만 갱신한다. 입력 목록 밖 점은 보존하므로 일부 spec 입력 누락이 기존 점 삭제로
   이어지지 않는다. 전체 입력 정리와 pruning은 복구 사본을 확인한 별도 작업이다.

Spec: TS 38.331·38.355(RAN2)/TS 38.523-1·-3(RAN5)의 'XXX field descriptions' 표 (docx 본문)
Ontology: IE 설명과 원문 참조의 구별 및 안정적인 chunkId를 보존한다.
Cycle: P1.1b — P1.1 ASN.1 추출기 누락분(field description 표) 보강
배경: IE 조건식의 OMML 피연산자도 검색 본문에 함께 담는다.
사용: 아래 사용법의 WG별 dry-run 또는 --apply.
LLM 호출: 임베딩만이고, 새로 만드는 임베딩은 로컬 전용이다(CLAUDE.md §1.2 — 외부
          임베딩 API 사용 금지). 어느 인코더로 임베딩할지는 이 파일이 고르지 않고
          컬렉션의 선언(scripts/common/common/embedding_registry.py)이 고른다.

사용법:
    python3 p1_1b_extract_ie_descriptions.py --wg RAN2 --apply
    python3 p1_1b_extract_ie_descriptions.py --wg RAN5 --apply  # 시험 spec 일부

## Changelog
- RAN2 입력을 고정 파일명(38331-j00.docx 등)에서 디렉토리 형태로 일반화 —
  find_docx가 staging의 최신 docx를 자동 선택(스테이징 재동기화 시 코드 수정 불필요).
- 분할 spec(38.523-1 등)에서 파일 하나만 읽어 나머지 파트의 표를 잃던 것을 고침 —
  find_docx_parts 가 cover 를 뺀 본문 파트 전부를 돌려주고 글을 이어 읽는다.
- description 본문의 끝을 글자 수(5000 · 8000)로 정하던 것을 고침 — 헤더 문단을 품은 Word
  표가 끝나는 자리에서 끊는다. 고정 길이 자르기는 긴 표의 꼬리 필드를 버렸고(종료 마커가 없으면
  표시도 없이), 종료 마커가 표 뒤의 다음 IE 소개문·다른 IE 의 표까지 끌어오는 일은 가렸다.
  헤더 이름이 하이픈 뒤에서 시작하는 매치(`uac-AccessCategory1-…` 의 뒷부분)는 받지 않는다.
"""

import argparse
import bisect
import io
import re
import sys
import zipfile
from pathlib import Path

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "scripts" / "common" / "common"))
import axis  # noqa: E402
from lxml import etree  # noqa: E402

sys.path.insert(0, str(axis.PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402

_W_P = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
_W_TBL = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tbl"

PROJECT_ROOT = axis.PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import count_tokens

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_p1_to_wg import QDRANT_TIMEOUT, local_encoder_for, sync_collection

#: WG → 이 도구가 훑을 TS. **경로는 선언하지 않는다** — WG 와 spec 이 있으면 축이
#: 조립한다. 경로를 적어 두면 같은 WG 가 두 번 적히고, 한쪽만 고쳐진다.
WG_SPECS: dict[str, tuple[str, ...]] = {
    "RAN2": ("38.331", "38.355"),
    "RAN5": ("38.523-1", "38.523-3"),
}


def spec_dir(wg: str, spec: str) -> Path:
    """그 WG 의 추출 완료 슬롯에 있는 spec 디렉토리."""
    return axis.tree_path("corpus", wg=wg, doc_type="TS", slot="derived") / spec


def extract_docx_text(docx_path: Path, *, include_math: bool = True, source_bytes: bytes | None = None) -> str:
    """docx 의 문단 글을 문서 순서대로 한 줄씩(표 칸 · 글상자 문단 포함).

    검색 본문은 공용 `docx_text.chunk_text` 로 수식을 포함해 읽는다. 원문 인용용
    `final_text`의 계약은 바꾸지 않는다. `include_math=False`는 과거 투영 대조용이다.
    태그를 공백으로 바꾸는 방식은 run 이
    갈라진 식별자(`TimeSinceCHO-` + `Reconfig-r17`)를 둘로 끊어 이름 앞부분을 잃고, 지운 글
    (`w:delText`)을 본문에 넣고, `&lt;` 같은 개체를 풀지 않았다.
    """
    with zipfile.ZipFile(docx_path if source_bytes is None else io.BytesIO(source_bytes)) as z:
        root = etree.fromstring(z.read("word/document.xml"), etree.XMLParser(huge_tree=True))
    reader = docx_text.chunk_text if include_math else docx_text.final_text
    text = "\n".join(reader(p) for p in root.iter(_W_P))
    return re.sub(r"[ \t]+", " ", text)


def extract_docx_text_with_tables(docx_path: Path, *, include_math: bool = True, source_bytes: bytes | None = None) -> tuple[str, list[tuple[int, int]]]:
    """`extract_docx_text` 와 같은 글과, 그 글 안에서 가장 바깥 표 하나하나가 차지하는 구간.

    글은 문단마다 같은 검색 본문 판독과 같은 공백 정리를 거쳐 줄바꿈으로 잇는다(공백 정리는
    줄바꿈을 건너지 않으므로 문단 단위로 해도 전체에 한 번 한 것과 같다). 구간은 [시작, 끝) 이다.
    """
    with zipfile.ZipFile(docx_path if source_bytes is None else io.BytesIO(source_bytes)) as z:
        root = etree.fromstring(z.read("word/document.xml"), etree.XMLParser(huge_tree=True))
    pieces: list[str] = []
    spans: dict[object, list[int]] = {}
    off = 0
    reader = docx_text.chunk_text if include_math else docx_text.final_text
    for p in root.iter(_W_P):
        t = re.sub(r"[ \t]+", " ", reader(p))
        if pieces:
            off += 1
        outer = None
        anc = p.getparent()
        while anc is not None:
            if anc.tag == _W_TBL:
                outer = anc
            anc = anc.getparent()
        if outer is not None:
            span = spans.setdefault(outer, [off, off])
            span[1] = off + len(t)
        pieces.append(t)
        off += len(t)
    return "\n".join(pieces), sorted((a, b) for a, b in spans.values())


def extract_ie_descriptions(text: str, spec: str,
                            table_spans: list[tuple[int, int]] | None = None) -> list[dict]:
    """
    text에서 'XXX field descriptions' 표를 추출.

    IE 이름 판정:
    - 대문자로 시작하는 2자 이상의 영문·숫자·하이픈 이름을 찾는다.
    - 예: 'LTM-Config-r18 field descriptions', 'CodebookConfig field descriptions'
    - 일반 영어 단어를 걸러내고, 설명 표의 독립 헤더와 원문 참조 문장을 구별한다.

    각 IE의 description 표를 1개 chunk로 묶음.

    본문의 끝은 헤더 문단을 품은 표가 끝나는 자리다(`table_spans` — 가장 바깥 표의 [시작, 끝)).
    헤더가 표 밖에 있거나 표 구간을 받지 못했으면 종료 마커까지, 종료 마커도 없으면 다음 헤더
    후보 또는 글 끝까지다. 어느 경우에도 글자 수로 자르지 않는다 — 임베딩 입력의 한도는
    `embed_local` 이 인코더 자신의 토크나이저로 자르고 그 건수를 센다.
    """
    ies = []

    # IE 이름 패턴 (정정 — 7% 누락 fix):
    # 강화된 패턴이 짧은 IE 이름(SIB1, MIB, BWP, NR, S-NSSAI 등)과 hyphen-prefix IE
    # (SL-BWP-Config, UE-CapabilityRAT-Request)를 놓침 → 73 IE 누락 (10% 손실).
    # 정정: audit_extraction_completeness.py 와 동일 permissive 패턴 + ENGLISH_BLACKLIST 필터
    # → 38.331 docx 693 unique IE name 회수 (이전 670 → +23, 짧은 IE + hyphen IE 모두 포함)
    header_pattern = re.compile(
        r"(?<![A-Za-z0-9\-])([A-Z][A-Za-z0-9\-]+)\s+field\s+descriptions?",
    )

    # 영어 일반 단어 (false positive 차단)
    ENGLISH_BLACKLIST = {
        "The", "This", "These", "Following", "Such", "When", "Where", "Each",
        "Some", "For", "In", "On", "Or", "And", "Not", "No", "Yes",
        "It", "Is", "Are", "Will", "Would", "Should", "Could", "May",
        "Might", "Can", "Cannot", "Field", "Fields", "Note", "Notes",
        "Example", "Examples", "See", "Both", "All",
        "Common", "Specific", "Any", "Other", "Same", "Different",
        "New", "Old", "Current", "Previous", "Next", "Last", "First",
        "Above", "Below",
    }

    # 종료 마커 패턴: 다음 IE 헤더, ASN.1 모듈 시작, "Conditional Presence", 또는 "-- ASN1START"
    end_markers = [
        r"--\s*ASN1START",
        r"--\s*ASN1STOP",
        r"[A-Z][A-Za-z0-9\-]*(?:-r\d+)?\s*::=\s*",  # ASN.1 정의 시작
        r"\n[A-Z][A-Za-z0-9\-]*\s+(?:information element|field descriptions|Conditional Presence)",
        r"Conditional Presence",  # 표 마지막 종종 등장
    ]
    end_pattern = re.compile("|".join(end_markers))

    span_starts = [a for a, _ in (table_spans or [])]

    def enclosing_table_end(pos: int) -> int | None:
        i = bisect.bisect_right(span_starts, pos) - 1
        if i >= 0 and table_spans[i][0] <= pos < table_spans[i][1]:
            return table_spans[i][1]
        return None

    seen = set()
    matches = list(header_pattern.finditer(text))
    for k, m in enumerate(matches):
        ie_name = m.group(1)
        # 영어 일반 단어 false positive 제외
        if ie_name in ENGLISH_BLACKLIST:
            continue
        # 너무 짧음 (1자) — 영어 한 글자 false positive
        if len(ie_name) < 2:
            continue
        # A definition table has an entire header paragraph, including shared IE
        # headers such as "EntryCondition, ExitCondition field descriptions".
        # An inline "see ... field description ... in TS ..." is a reference
        # excerpt; retaining its bytes must not turn it into an IE definition.
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        if line_end < 0:
            line_end = len(text)
        header = text[line_start:line_end].strip()
        identifier = r"[A-Z][A-Za-z0-9\-]+"
        standalone = re.fullmatch(
            rf"({identifier}(?:\s*(?:,|\band\b)\s*{identifier})*)\s+field\s+descriptions?",
            header,
        )
        reference = None if standalone else re.search(
            r"\bsee\b.*\bfield\s+descriptions?\b.*\b(?:in\s+)?TS\s+(\d+\.\d+(?:-\d+)*)\b",
            header, re.IGNORECASE,
        )
        if standalone is None and reference is None:
            continue
        if ie_name in seen:
            continue

        # description 표 본문: 헤더 시작부터 그 표의 끝까지
        start = m.start()
        end = enclosing_table_end(start)
        if end is None:
            end_match = end_pattern.search(text, m.end())
            if end_match:
                end = end_match.start()
            else:
                end = matches[k + 1].start() if k + 1 < len(matches) else len(text)

        body = text[start:end].strip()

        # 너무 짧은 (헤더만) 제외
        if len(body) < 50:
            continue

        seen.add(ie_name)
        ies.append({
            "ieName": ie_name,
            "body": body,
            "bodyLen": len(body),
            "sourceHeader": header,
            "descriptionFor": re.findall(identifier, standalone.group(1)) if standalone else [],
            "sourceUnitKind": "field_descriptions" if standalone else "reference_excerpt",
            "referenceTargetSpec": reference.group(1) if reference else None,
        })

    return ies


def make_chunks(ies: list[dict], spec: str) -> list[dict]:
    """ASN.1 IE description chunk 형식 변환."""
    chunks = []
    for ie in ies:
        is_reference = ie.get("sourceUnitKind") == "reference_excerpt"
        chunk = {
            "chunkId": f"{spec}-asn1-{ie['ieName']}-desc-001",
            "sectionId": f"{spec}-asn1-{ie['ieName']}-desc",
            "specNumber": spec,
            "sectionNumber": "asn1-desc",
            "sectionTitle": (f"Reference to {ie['ieName']} field description in TS {ie['referenceTargetSpec']}"
                             if is_reference else f"{ie['ieName']} field descriptions"),
            "level": 0,
            "parentSectionId": f"{spec}-asn1",
            "chunkIndex": 1,
            "totalChunks": 1,
            "text": ie["body"],
            "tokenCount": count_tokens(ie["body"]),
            "asn1": {
                "ieName": ie["ieName"],
                "ieKind": "SOURCE_REFERENCE" if is_reference else "FIELD_DESCRIPTIONS",
            },
            "sourceUnitKind": ie.get("sourceUnitKind", "field_descriptions"),
        }
        if ie.get("sourceHeader"):
            chunk["sourceHeader"] = ie["sourceHeader"]
        if ie.get("descriptionFor"):
            chunk["descriptionFor"] = ie["descriptionFor"]
        if is_reference:
            chunk["referenceTargetSpec"] = ie["referenceTargetSpec"]
        chunks.append(chunk)
    return chunks


def find_docx_parts(p: Path) -> list[Path]:
    """spec 디렉토리의 본문 docx 파트 전부(파일명 순). 파일을 직접 받으면 그 하나.

    추출 슬롯의 spec 디렉토리에는 한 버전만 있다. 공식 ZIP 이 여러 파트로 나뉜 spec
    (38.523-1 등)은 본문이 `_cover` 를 뺀 파트 전부에 흩어져 있으므로 하나만 고르면
    나머지 파트의 field description 표를 잃는다. cover 파일은 본문이 아니라서 뺀다.
    """
    if p.is_file():
        return [p]
    if p.is_dir():
        return sorted(f for f in p.glob("*.docx")
                      if not f.name.startswith("~") and "cover" not in f.name.lower())
    return []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wg", required=True, choices=list(WG_SPECS))
    parser.add_argument("--apply", action="store_true", help="실제 컬렉션에 적재")
    parser.add_argument("--collection-suffix", default="ts_ie_descriptions",
                        help="신규 컬렉션 suffix (기본: ts_ie_descriptions)")
    args = parser.parse_args()

    specs = WG_SPECS.get(args.wg, ())
    if not specs:
        print(f"  ⚠️ {args.wg}: 매핑 없음")
        return

    all_chunks = []
    for spec in specs:
        path = spec_dir(args.wg, spec)
        parts = find_docx_parts(path)
        if not parts:
            raise RuntimeError(f"{args.wg}/{spec}: expected description docx input missing")

        print(f"\n  📄 {spec}: {', '.join(d.name for d in parts)}")
        texts: list[str] = []
        table_spans: list[tuple[int, int]] = []
        base = 0
        for d in parts:
            t, spans = extract_docx_text_with_tables(d)
            table_spans.extend((a + base, b + base) for a, b in spans)
            texts.append(t)
            base += len(t) + 1
        text = "\n".join(texts)
        print(f"    docx body length: {len(text):,}")

        ies = extract_ie_descriptions(text, spec, table_spans)
        print(f"    추출된 IE description: {len(ies)}건")

        # token 분포
        if ies:
            tokens = [count_tokens(ie["body"]) for ie in ies]
            print(f"    token 분포: min={min(tokens)}, max={max(tokens)}, median={sorted(tokens)[len(tokens)//2]}")

        chunks = make_chunks(ies, spec)
        all_chunks.extend(chunks)

    print(f"\n  📊 총 {args.wg} description chunks: {len(all_chunks)}")

    if not args.apply:
        print("  (dry-run, --apply 추가 필요)")
        # 샘플 5개 출력
        for c in all_chunks[:5]:
            print(f"    {c['chunkId']:60s} tokens={c['tokenCount']:>4}, body[:100]={c['text'][:100]}")
        return

    if not all_chunks:
        print("  ⚠️ 적재할 chunks 없음")
        return

    # Qdrant 적재
    coll_name = axis.qdrant_collection(args.wg, args.collection_suffix)
    import os
    qdrant = QdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"), timeout=QDRANT_TIMEOUT)

    try:
        info = sync_collection(qdrant, coll_name, local_encoder_for(coll_name), all_chunks)
        print(f"  ✅ 적재 완료: {info['points']} description chunks → {coll_name}")
    finally:
        qdrant.close()


if __name__ == "__main__":
    main()
