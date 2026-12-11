#!/usr/bin/env python3
"""
02_reference_classes.py — RAN2 Phase-1 Reference 클래스 인스턴스 생성

Spec: docs/tsg/RAN/formal/RAN2/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md §6.1~6.8
Ontology: Meeting·Release·Company·Contact·WorkItem·AgendaItem·Spec·WorkingGroup.
Cycle: 원본 자료 로드 → 참조 문서 준비 → 여덟 JSON-LD 게시.
배경: 모든 참조 문서를 준비하고 게시 중 오류가 나면 이전 묶음을 복원한다.
사용: python3 02_reference_classes.py
LLM 호출: 없음.

생성 클래스 (8개):
1. Meeting - 파일명에서 추출 (TSGR2_{N} 패턴, bis 정규화)
2. Release - Release 컬럼 (Rel- 접두사 필터)
3. Company - RAN2/company_aliases_significant.json
4. Contact - Contact, Contact ID 컬럼
5. WorkItem - Related WIs 컬럼
6. AgendaItem - Agenda item, Agenda item description 컬럼
7. Spec - Spec 컬럼
8. WorkingGroup - To, Cc 컬럼

입력: ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/*.xlsx · *.xlsm
출력: ontology/output/tsg/RAN/formal/instances/phase-1/RAN2/*.jsonld
## Changelog
- Spec 칼럼 정규화 도입: Excel 숫자 셀 float 절단 복원(38.300→38.3 방지),
  spec 번호 패턴 필터(release 문자열·TDoc 번호 등 칼럼 밀림 잔재 차단),
  칼럼 밀림 행 salvage(Spec=Rel-N이면 Version 칼럼에서 spec 복구)
"""

import json
import re
from urllib.parse import unquote
from pathlib import Path
from typing import Dict, List, Set, Tuple, Any
import pandas as pd
import warnings

import sys

# 회의 식별자 규칙은 이 폴더의 `meeting_id.py` 한 자리에만 둔다. 사용 코드가 둘(02·03)인데
# 규칙을 두 벌 두면, 한쪽만 고쳐진 채 적재기가 조용히 아무것도 잇지 않는다.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tdoc_list_binding import (  # noqa: E402
    assert_column_binding,
    drop_surplus_body_column,
)
from meeting_id import (  # noqa: E402
    extract_meeting_from_filename as _meeting_id_from_filename,
    canonical_meeting_id as _canonical_meeting_id,
)

warnings.filterwarnings('ignore')

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document, identifier_component  # noqa: E402
from common.atomic_io import publish_json_set, write_json_atomic  # noqa: E402
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN2" / "TDoc_List"
INTERMEDIATE_DIR = PROJECT_ROOT / "ontology" / "intermediate" / "tsg" / "RAN" / "formal"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-1" / "RAN2"

# specTitle 매핑 파일 (Phase-1/4/5 공통 사용)
SPEC_TITLES_FILE = PROJECT_ROOT / "ontology" / "input" / "spec_titles.json"

# Spec Step 7 §12.2 '컬럼명 정규화' (Step 1 §2.3): .xlsm 파일 컬럼명 정규화 맵
COLUMN_NAME_MAP = {
    "TDoc #": "TDoc",
    "Agenda item #": "Agenda item",
    "Spec #": "Spec",
    "CR #": "CR",
    "CR revision #": "CR revision",
}

# JSON-LD 컨텍스트
CONTEXT = {
    "@context": {
        "tdoc": "https://w3id.org/spectra#",
        "dc": "http://purl.org/dc/elements/1.1/",
        "foaf": "http://xmlns.com/foaf/0.1/",
        "xsd": "http://www.w3.org/2001/XMLSchema#"
    }
}


def load_excel_file(filepath: Path) -> pd.DataFrame:
    """Excel 파일 로드 + 컬럼명 정규화"""
    try:
        df = pd.read_excel(filepath, engine='openpyxl', dtype=object)
        # Spec Step 7 §12.2 '컬럼명 정규화' (Step 1 §2.3): .xlsm 파일 컬럼명 정규화
        df = df.rename(columns=COLUMN_NAME_MAP)
        # 이름↔값 결속(phase-1 README 'RAN2 데이터의 특징'). 선언된 잉여 본문 열을 먼저 빼고 묻는다.
        df = drop_surplus_body_column(df, filepath)
        assert_column_binding(df, filepath)
        return df
    except ValueError:
        raise
    except Exception as e:
        # 건너뛰면 그 회의의 참조 인스턴스가 소리 없이 빠진다.
        raise SystemExit(f"{filepath.name} 로드 실패: {e}") from e


def extract_meeting_from_filename(filename: str) -> Tuple[str, str]:
    """파일명 → (회의 식별자, WG). 규칙 자체는 `meeting_id.py` 한 자리에 있다.

    `03_tdoc_instances.py` 가 Tdoc 의 `presentedAt` 을 지을 때 부르는 것과 **같은
    함수**다. 둘이 다른 답을 내면 적재기의 `MATCH (m:Meeting {id: t._presentedAt})`
    가 예외 없이 아무것도 잇지 못하므로, 이 자리에 규칙을 다시 적지 않는다.
    """
    meeting_id = _meeting_id_from_filename(filename)
    return (meeting_id, "RAN2") if meeting_id else (None, None)

def parse_work_items(value: str) -> List[str]:
    """Related WIs 컬럼 파싱 — Spec §6.5"""
    if pd.isna(value) or not str(value).strip():
        return []
    items = [item.strip() for item in str(value).split(',')]
    return [item for item in items if item and item not in ['', 'nan', 'NaN']]


def parse_working_groups(value: str) -> List[str]:
    """To/Cc 컬럼 파싱 — Spec §6.8"""
    if pd.isna(value) or not str(value).strip():
        return []
    items = [item.strip() for item in str(value).split(',')]
    return [item for item in items if item and item not in ['', 'nan', 'NaN']]


def generate_meetings(files: List[Path]) -> Dict[str, dict]:
    """Meeting 인스턴스 생성

    Spec §6.1: 파일명에서 추출
    속성: meetingNumber, workingGroup, canonicalMeetingNumber, meetingNumberInt
    중복 파일 처리: 동일 meeting_id 발견 시 skip (Spec Step 1 §2.3 'TDoc List 중복 파일')
    """
    meetings = {}

    for filepath in files:
        meeting_id, wg = extract_meeting_from_filename(filepath.name)
        if meeting_id and meeting_id not in meetings:
            # Spec §6.1: canonicalMeetingNumber — 계산은 규칙 자리(`meeting_id.py`)가 한다.
            # 여기서 다시 적으면 보유형과 정본형의 규칙이 두 벌로 갈린다.
            canonical = _canonical_meeting_id(meeting_id)

            # Spec §6.1: meetingNumberInt — 숫자 부분 추출 (정렬용)
            num_match = re.search(r'#(\d+)', meeting_id)
            meeting_num_int = int(num_match.group(1)) if num_match else 0

            meetings[meeting_id] = {
                "@id": f"tdoc:meeting/{meeting_id.replace('#', '_')}",
                "@type": "tdoc:Meeting",
                "tdoc:meetingNumber": meeting_id,
                "tdoc:canonicalMeetingNumber": canonical,
                "tdoc:meetingNumberInt": meeting_num_int,
                "tdoc:workingGroup": wg
            }

    return meetings


def generate_releases(all_data: List[pd.DataFrame]) -> Dict[str, dict]:
    """Release 인스턴스 생성

    Spec Step 7 §6.2 + §7.4: Release 컬럼 고유값, Rel- 접두사 필터
    """
    releases = {}

    for df in all_data:
        if 'Release' not in df.columns:
            continue

        for release in df['Release'].dropna().unique():
            release = str(release).strip()
            # Spec §7.4: Release 오염 필터 — "Rel-" 접두사 없는 값 무시
            if not release.startswith("Rel-"):
                continue
            if release not in releases:
                releases[release] = {
                    "@id": f"tdoc:release/{release.replace('-', '_')}",
                    "@type": "tdoc:Release",
                    "tdoc:releaseName": release
                }

    return releases


def generate_companies(aliases_path: Path) -> Dict[str, dict]:
    """Company 인스턴스 생성 — Spec §6.3"""
    companies = {}

    with open(aliases_path, 'r', encoding='utf-8') as f:
        aliases = json.load(f)

    if not isinstance(aliases, dict) or not aliases:
        raise ValueError(f"Company 카탈로그는 비어 있지 않은 객체여야 합니다: {aliases_path}")
    for canonical, data in aliases.items():
        if (not isinstance(canonical, str) or not canonical.strip()
                or not isinstance(data, dict)
                or not isinstance(data.get('aliases', []), list)
                or any(not isinstance(alias, str) or not alias.strip()
                       for alias in data.get('aliases', []))):
            raise ValueError(f"잘못된 Company 카탈로그 항목: {canonical!r}")
        company_id = identifier_component(canonical)
        companies[canonical] = {
            "@id": f"tdoc:company/{company_id}",
            "@type": ["tdoc:Company", "foaf:Organization"],
            "tdoc:companyName": canonical,
            "tdoc:aliases": data.get("aliases", [])
        }

    return companies


def generate_contacts(all_data: List[pd.DataFrame]) -> Dict[str, dict]:
    """Contact 인스턴스 생성 — Spec §6.4"""
    contacts = {}

    for df in all_data:
        if 'Contact' not in df.columns or 'Contact ID' not in df.columns:
            continue

        for _, row in df.iterrows():
            contact_name = row.get('Contact', '')
            contact_id = row.get('Contact ID', '')

            if pd.isna(contact_name) or not str(contact_name).strip():
                continue

            contact_name = str(contact_name).strip()
            contact_id = str(contact_id).strip() if not pd.isna(contact_id) else ""

            # 신원은 contactId 값이다(Spec §6.4, contactId 는 필수 1). 03 의 hasContact 도
            # Contact ID 로만 잇는다. ID 가 빈 행에서 이름으로 신원을 지으면 contactId 가
            # 빈 노드가 생기고, 어느 Tdoc 도 그 노드를 가리킬 수 없어 관계 0 으로 남는다.
            if not contact_id:
                continue
            key = contact_id

            if key and key not in contacts:
                contacts[key] = {
                    "@id": f"tdoc:contact/{identifier_component(key)}",
                    "@type": ["tdoc:Contact", "foaf:Person"],
                    "tdoc:contactName": contact_name,
                    "tdoc:contactId": contact_id
                }

    return contacts


def generate_work_items(all_data: List[pd.DataFrame]) -> Dict[str, dict]:
    """WorkItem 인스턴스 생성 — Spec §6.5"""
    work_items = {}

    for df in all_data:
        if 'Related WIs' not in df.columns:
            continue

        for value in df['Related WIs'].dropna():
            items = parse_work_items(value)
            for item in items:
                if item not in work_items:
                    work_items[item] = {
                        "@id": f"tdoc:workitem/{identifier_component(item)}",
                        "@type": "tdoc:WorkItem",
                        "tdoc:workItemCode": item
                    }

    return work_items


def _agenda_meeting_part(meeting_id: str) -> str:
    """AgendaItem 복합키용 meeting 부분 추출 (RAN2 전용).

    Phase-2 RAN2 규칙(`meeting_id.replace("RAN2#", "")`)과 통일.
     정규화: `-e`/`_e` 접미사 제거 → Phase-2 Resolution meeting_part와 통일.
    예: RAN2#100 -> "100", RAN2#103bis -> "103bis", RAN2#113bis-e -> "113bis".
    """
    if not meeting_id:
        return ""
    part = meeting_id.replace("RAN2#", "")
    if part.endswith("-e") or part.endswith("_e"):
        part = part[:-2]
    return part


def generate_agenda_items(
    file_data_pairs: List[Tuple[Path, pd.DataFrame]]
) -> Dict[str, dict]:
    """AgendaItem 인스턴스 생성 — Spec §6.6 (복합키 (agendaNumber + meetingNumber)).

     구조 결함 수정: 동일 agendaNumber가 미팅마다 다른 의미를 가지므로,
    미팅별로 AgendaItem 인스턴스를 분리. Phase-2 복합키 구조와 통일.
    @id 형식: "tdoc:agenda/{meeting_part}-{agenda_number}"
    """
    agenda_items: Dict[str, dict] = {}

    for filepath, df in file_data_pairs:
        if df is None or df.empty:
            continue
        if 'Agenda item' not in df.columns:
            continue

        meeting_id, _ = extract_meeting_from_filename(filepath.name)
        if not meeting_id:
            continue
        meeting_part = _agenda_meeting_part(meeting_id)

        for _, row in df.iterrows():
            agenda_num = row.get('Agenda item', '')
            agenda_desc = row.get('Agenda item description', '')

            if pd.isna(agenda_num) or not str(agenda_num).strip():
                continue

            agenda_num = str(agenda_num).strip()
            agenda_desc = (
                str(agenda_desc).strip() if not pd.isna(agenda_desc) else ""
            )

            composite_key = (meeting_part, agenda_num)
            if composite_key not in agenda_items:
                agenda_id = (
                    f"tdoc:agenda/{meeting_part}"
                    f"-{identifier_component(agenda_num)}"
                )
                agenda_items[composite_key] = {
                    "@id": agenda_id,
                    "@type": "tdoc:AgendaItem",
                    "tdoc:agendaNumber": agenda_num,
                    "tdoc:meetingNumber": meeting_part,
                    "tdoc:agendaDescription": agenda_desc,
                }
            elif (
                not agenda_items[composite_key].get("tdoc:agendaDescription")
                and agenda_desc
            ):
                agenda_items[composite_key]["tdoc:agendaDescription"] = agenda_desc

    return agenda_items


def load_spec_titles() -> Dict[str, str]:
    """specTitle 매핑 파일 로드 (specNumber → specTitle)

    빈 사전으로 넘어가면 Spec 노드가 모두 제목 없이 나가므로, 파일이 없거나 깨졌으면 멈춘다.
    """
    try:
        with open(SPEC_TITLES_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)['specs']
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"specTitle 매핑 파일을 읽지 못함: {SPEC_TITLES_FILE}: {e}") from e


# 정규 spec 번호 패턴 (이중 접미사 TR 포함: 37.717-11-21 등)
SPEC_NUM_RE = re.compile(r"^\d{2}\.\d{3}(-\d{1,2}){0,2}$")
RELEASE_TOKEN_RE = re.compile(r"^Rel-\d{1,2}$", re.IGNORECASE)


def normalize_spec_number(value):
    """Tdoc List 'Spec' 칼럼 값을 정규 spec 번호로 변환(불일치 시 None).

    Excel 숫자 셀은 pandas가 float로 읽어 trailing zero가 소실되므로
    (예: 38.300 → 38.3) 숫자형은 소수점 3자리로 복원한다. 'TS/TR' 접두사와
    'NN NNN' 공백 표기는 교정하고, spec 번호 패턴에 맞지 않는 값
    (release 문자열·TDoc 번호 등 칼럼 밀림 잔재)은 버린다.
    """
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (int, float)):
        s = f"{float(value):.3f}"
    else:
        s = str(value).strip()
        s = re.sub(r"^(?:TS|TR)\s+", "", s, flags=re.IGNORECASE)
        s = re.sub(r"^(\d{2})\s+(\d{3})", r"\1.\2", s)
    return s if SPEC_NUM_RE.match(s) else None

def normalize_spec_list(value):
    """Tdoc List 'Spec' 칼럼 값을 정규 spec 번호 리스트로 변환(불일치 토큰 제외).

    03_tdoc_instances.normalize_spec_list 와 같은 규칙이다. 03 은 CR 행의 복수 Spec 칸을
    이 규칙으로 나눠 tdoc:modifies 를 여러 개 내고, 적재기는 대상 Spec 노드를 MATCH 로만
    찾는다. 그래서 Spec 노드를 만드는 이 모듈도 같은 규칙으로 나눠야 나뉜 번호마다 노드가
    생긴다. 한쪽만 바꾸면 간선이 조용히 빠진다.
    """
    if value is None or pd.isna(value):
        return []
    if isinstance(value, (int, float)):
        one = normalize_spec_number(value)
        return [one] if one else []
    parts = re.split(r"\s*[,;]\s*|(?<=\d)\.\s+", str(value).strip())
    out = []
    for part in parts:
        norm = normalize_spec_number(part)
        if norm and norm not in out:
            out.append(norm)
    return out


def is_shifted_release_value(value) -> bool:
    """Spec 칼럼에 release 토큰이 들어온 칼럼 밀림 행 여부."""
    return isinstance(value, str) and bool(RELEASE_TOKEN_RE.match(value.strip()))


def generate_specs(all_data: List[pd.DataFrame]) -> Dict[str, dict]:
    """Spec 인스턴스 생성 — Spec §6.7"""
    specs = {}
    spec_titles = load_spec_titles()
    title_found = 0
    title_missing = 0
    skipped_invalid = 0

    for df in all_data:
        if 'Spec' not in df.columns:
            continue

        # Version 컬럼 확인 (Spec §6.7: specVersion, 0..1)
        has_version = 'Version' in df.columns

        for _, row in df.iterrows():
            spec_val = row.get('Spec')
            if pd.isna(spec_val):
                continue
            shifted = False
            # 복수 Spec 칸('38.331, 38.321')은 나뉜 번호마다 노드를 만든다(normalize_spec_list 참고)
            spec_nums = normalize_spec_list(spec_val)
            if not spec_nums and is_shifted_release_value(spec_val) and has_version:
                # 칼럼 밀림 행: Spec 칼럼에 release, Version 칼럼에 spec 번호
                spec_nums = normalize_spec_list(row.get('Version'))
                shifted = bool(spec_nums)
            if not spec_nums:
                skipped_invalid += 1
                continue
            # Version 칸은 한 Spec 의 판이다. 복수 Spec 행은 어느 번호의 판인지 알 수 없어 쓰지 않는다.
            take_version = has_version and not shifted and len(spec_nums) == 1

            for spec_num in spec_nums:
                if spec_num not in specs:
                    spec_instance = {
                        "@id": f"tdoc:spec/{spec_num.replace('.', '_')}",
                        "@type": "tdoc:Spec",
                        "tdoc:specNumber": spec_num
                    }
                    if spec_num in spec_titles:
                        spec_instance["tdoc:specTitle"] = spec_titles[spec_num]
                        title_found += 1
                    else:
                        title_missing += 1

                    # specVersion — 첫 번째 non-null 값 사용 (밀림 행은 Version 칼럼이 spec 번호라 제외)
                    if take_version:
                        ver = row.get('Version')
                        if pd.notna(ver):
                            spec_instance["tdoc:specVersion"] = str(ver).strip()

                    specs[spec_num] = spec_instance
                elif take_version and "tdoc:specVersion" not in specs[spec_num]:
                    # 아직 Version 없으면 채움
                    ver = row.get('Version')
                    if pd.notna(ver):
                        specs[spec_num]["tdoc:specVersion"] = str(ver).strip()

    print(f"    specTitle 매핑: {title_found}개 성공, {title_missing}개 누락")
    if skipped_invalid:
        print(f"    Spec 칼럼 비정상 값 제외: {skipped_invalid}건")
    return specs


def generate_working_groups(all_data: List[pd.DataFrame]) -> Dict[str, dict]:
    """WorkingGroup 인스턴스 생성 — Spec §6.8"""
    working_groups = {}

    for df in all_data:
        for col in ['To', 'Cc']:
            if col in df.columns:
                for value in df[col].dropna():
                    wgs = parse_working_groups(value)
                    for wg in wgs:
                        if wg not in working_groups:
                            working_groups[wg] = {
                                "@id": f"tdoc:wg/{identifier_component(wg)}",
                                "@type": "tdoc:WorkingGroup",
                                "tdoc:wgName": wg
                            }

    return working_groups


def identity_class_prefixes(source: str) -> Set[str]:
    """@id 앞에 붙는 클래스 이름을 코드 자신에서 읽는다.

    이 앞자리는 생성 코드가 리터럴로 적는 것이지 데이터에서 오지 않는다. 부재 판정은
    데이터에서 온 부분에만 걸어야 하니 앞자리를 떼어야 하는데, 그 목록을 손으로
    적어 두면 클래스가 하나 늘 때 목록이 조용히 뒤처진다. 그래서 코드 자신을 읽고,
    하나도 읽지 못하면 조용히 넘어가지 않고 멈춘다.
    """
    prefixes = set(re.findall(r'f"tdoc:([a-z_]+)/', source))
    if not prefixes:
        raise RuntimeError("@id 클래스 앞자리를 하나도 읽지 못했다 — 부재 판정이 헛돈다")
    return prefixes


def drop_placeholder_nodes(data: Dict[str, dict], class_name: str) -> Dict[str, dict]:
    """부재 표기로 만들어진 노드는 내보내지 않는다.

    `-`·`?` 같은 값은 '없음'을 적은 것이지 이름이 아니다. 그런데 @id 는 표면 표기를
    슬러그로 만들어 붙이므로 `tdoc:workitem/-`·`tdoc:wg/_` 같은 실체가 생기고,
    '없음'끼리 한 노드에 모여 거짓 군집이 된다.

    부재 낱말 목록은 적지 않는다 — 목록은 뒤처진다. 어떤 클래스의 신원이든 영숫자를
    적어도 하나 갖는다는 성질만 쓴다. 뺀 자리는 표준출력에 남긴다 — 조용히 빼면
    이 결함의 반대편이 된다.
    """
    prefixes = identity_class_prefixes(Path(__file__).read_text(encoding="utf-8"))

    kept: Dict[str, dict] = {}
    dropped: List[str] = []
    for key, item in data.items():
        local = item["@id"].split(":", 1)[1]
        head, separator, rest = local.partition("/")
        if separator and head in prefixes:
            local = rest
        if any(ch.isalnum() for ch in unquote(local)):
            kept[key] = item
        else:
            dropped.append(item["@id"])
    if dropped:
        print(f"    [부재 표기] {class_name} {len(dropped)}개를 뺐다: {sorted(set(dropped))}")
    return kept


def merge_by_identity(data: Dict[str, dict], class_name: str) -> List[dict]:
    """Merge repeated declarations of the same encoded identity deterministically.

    Raw names use reversible components, so punctuation variants retain distinct
    IDs. Repeated declarations union list values and choose the lexical first
    scalar value while reporting conflicting declarations.
    """
    grouped: Dict[str, List[dict]] = {}
    for item in data.values():
        grouped.setdefault(item["@id"], []).append(item)

    merged: List[dict] = []
    for node_id, items in grouped.items():
        if len(items) == 1:
            merged.append(items[0])
            continue

        node = dict(items[0])
        folded = []
        for key in dict.fromkeys(k for item in items for k in item):
            values = [item[key] for item in items if key in item]
            if any(isinstance(v, list) for v in values):
                union: List[Any] = []
                for value in values:
                    for element in (value if isinstance(value, list) else [value]):
                        if element not in union:
                            union.append(element)
                node[key] = union
            else:
                by_text = {str(v): v for v in values}
                node[key] = by_text[sorted(by_text)[0]]
                if len(by_text) > 1:
                    folded.append(f"{key}={sorted(by_text)}")
        merged.append(node)
        print(f"    [합침] {class_name} {node_id} <- 표기 {len(items)}개"
              + (f" · {' · '.join(folded)}" if folded else ""))

    return merged


def prepare_jsonld(data: Dict[str, dict], class_name: str):
    """신원·부재 표기·컨텍스트를 검사하여 게시할 문서를 준비한다."""
    data = drop_placeholder_nodes(data, class_name)
    graph = merge_by_identity(data, class_name)
    output = {
        **CONTEXT,
        "@graph": graph
    }
    return canonical_document(output, wg='RAN2')


def save_jsonld(data: Dict[str, dict], output_path: Path, class_name: str):
    """단일 클래스 호출도 완성된 JSON-LD만 교체한다."""
    output = prepare_jsonld(data, class_name)
    write_json_atomic(output_path, output)
    print(f"  {class_name}: {len(output['@graph'])}개 -> {output_path.name}")


def main():
    """RAN2 Reference 클래스 인스턴스 생성"""
    print("=" * 60)
    print("RAN2 Phase-1: Reference 클래스 인스턴스 생성")
    print("=" * 60)

    aliases_path = INTERMEDIATE_DIR / "RAN2/phase-1/company_aliases_significant.json"
    if not aliases_path.exists():
        # 건너뛰면 지난번 companies.jsonld 가 그대로 남아 이번에 만든 다른 클래스와 어긋난다.
        raise SystemExit(f"{aliases_path} 없음 - 01_company_normalization.py 를 먼저 실행한다")

    # 입력 파일 목록 (.xlsx + .xlsm)
    files = sorted(f for f in INPUT_DIR.iterdir()
                   if f.is_file() and f.suffix.lower() in ('.xlsx', '.xlsm'))
    if not files:
        raise SystemExit(
            f"입력 파일 0건: {INPUT_DIR}\n"
            "빈 목록으로 계속하면 빈 결과가 정상 결과처럼 저장되므로 여기서 멈춘다(종료 코드 1).\n"
            "입력 디렉토리가 옮겨졌는지, 확장자 필터가 실제 파일과 맞는지 먼저 확인할 것.")
    print(f"\n입력 파일: {len(files)}개")

    # 모든 Excel 파일 로드
    print("\n[1/9] 데이터 로딩 중...")
    all_data = []
    file_data_pairs: List[Tuple[Path, pd.DataFrame]] = []
    for filepath in files:
        df = load_excel_file(filepath)
        if not df.empty:
            all_data.append(df)
            file_data_pairs.append((filepath, df))
    print(f"  로드 완료: {len(all_data)}개 파일")
    if not all_data:
        raise SystemExit("유효한 TDoc List 행 0건; 기존 참조 산출물을 보존합니다")

    # 1. Meeting
    print("\n[2/9] Meeting 인스턴스 생성...")
    meetings = generate_meetings(files)

    # 2. Release (with Rel- defense filter)
    print("\n[3/9] Release 인스턴스 생성...")
    releases = generate_releases(all_data)

    # 3. Company
    print("\n[4/9] Company 인스턴스 생성...")
    companies = generate_companies(aliases_path)

    # 4. Contact
    print("\n[5/9] Contact 인스턴스 생성...")
    contacts = generate_contacts(all_data)

    # 5. WorkItem
    print("\n[6/9] WorkItem 인스턴스 생성...")
    work_items = generate_work_items(all_data)

    # 6. AgendaItem — 복합키 (meetingNumber + agendaNumber)
    print("\n[7/9] AgendaItem 인스턴스 생성...")
    agenda_items = generate_agenda_items(file_data_pairs)

    # 7. Spec
    print("\n[8/9] Spec 인스턴스 생성...")
    specs = generate_specs(all_data)

    # 8. WorkingGroup
    print("\n[9/9] WorkingGroup 인스턴스 생성...")
    working_groups = generate_working_groups(all_data)

    references = [
        ('meetings', 'Meeting', meetings), ('releases', 'Release', releases),
        ('companies', 'Company', companies), ('contacts', 'Contact', contacts),
        ('work_items', 'WorkItem', work_items), ('agenda_items', 'AgendaItem', agenda_items),
        ('specs', 'Spec', specs), ('working_groups', 'WorkingGroup', working_groups),
    ]
    prepared = [(OUTPUT_DIR / (name + '.jsonld'), prepare_jsonld(data, label))
                for name, label, data in references]
    publish_json_set(prepared)
    for (path, document), (_, label, _) in zip(prepared, references):
        print(f"  {label}: {len(document['@graph'])}개 -> {path.name}")

    # 요약
    print("\n" + "=" * 60)
    print("RAN2 Phase-1 Reference 클래스 생성 완료")
    print("=" * 60)
    print("\n생성 결과:")
    print(f"  Meeting:      {len(meetings):>6}개")
    print(f"  Release:      {len(releases):>6}개")
    print(f"  Company:      {len(companies):>6}개")
    print(f"  Contact:      {len(contacts):>6}개")
    print(f"  WorkItem:     {len(work_items):>6}개")
    print(f"  AgendaItem:   {len(agenda_items):>6}개")
    print(f"  Spec:         {len(specs):>6}개")
    print(f"  WorkingGroup: {len(working_groups):>6}개")
    print(f"  {'─' * 20}")
    total = sum([len(meetings), len(releases), len(companies), len(contacts),
                 len(work_items), len(agenda_items), len(specs), len(working_groups)])
    print(f"  총계:         {total:>6}개")
    print(f"\n출력 디렉토리: {OUTPUT_DIR}")



if __name__ == "__main__":
    main()
