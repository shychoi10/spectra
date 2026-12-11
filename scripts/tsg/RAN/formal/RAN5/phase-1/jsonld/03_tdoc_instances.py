#!/usr/bin/env python3
"""
RAN5 Phase-1: Tdoc/CR/LS 인스턴스 생성

Spec 기반: docs/tsg/RAN/formal/RAN5/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §6.9~6.11

클래스별 판단 로직 (Spec Step 7 §7.3):
- CR: Type이 'CR', 'draftCR', 'pCR'
- LS: Type이 'LS out', 'LS in'
- Tdoc: 그 외 모든 Type

RAN5 핵심 차이점:
- TDoc 번호 패턴: R5-NNNNNN (6자리, RAN4는 7자리)
- 3가지 스키마 타입: 31컬럼(표준), 41컬럼(.xlsm), 3GU 포맷
- 41컬럼 Available은 Boolean → uploadedDate null (DateTime 변환 불가)
- For 정규화: "discussion" → "Discussion" (Spec Step 3 §5.3)
- bis 미팅 없음
- 3GU 포맷 파일: 회차가 이름에 없어 내보낸 날짜로 회의를 정한다 (meeting_id.py · Spec Step 7 §2.3)
- revisedTo, replyTo, replyIn, originalLS: 쉼표 구분 복수값 지원
- CR revision 타입 변환: float → String (소수점 제거)

입력: ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/*.xlsx · *.xlsm (.bak 제외)
출력: ontology/output/tsg/RAN/formal/instances/phase-1/RAN5/tdocs.jsonld
## Changelog
- modifies(Spec) 정규화 도입: float 절단 복원 + spec 번호 패턴 필터 +
  칼럼 밀림 행 salvage(Spec=Rel-N이면 Version 칼럼에서 spec 복구)
- 비-TDoc 파일 방어: 참가자목록 시그니처 감지 시 manifest 기록+skip(무조건 FATAL 회피),
  중복-미팅 0-instance는 dedup 흡수면 정상(추출실패만 FATAL), 'TDoc' 헤더 케이싱 변형 정규화
"""

import ast
import json
import re
import shutil
import tempfile
from urllib.parse import unquote
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import pandas as pd
from datetime import datetime, time as dt_time
import warnings

import sys

# 회의 식별자 규칙은 이 폴더의 `meeting_id.py` 한 자리에만 둔다. 사용 코드가 둘(02·03)인데
# 규칙을 두 벌 두면, 한쪽만 고쳐진 채 적재기가 조용히 아무것도 잇지 않는다.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tdoc_list_binding import (  # noqa: E402
    assert_column_binding,
    drop_surplus_body_column,
)
from meeting_id import extract_meeting_from_filename  # noqa: E402
from date_swap import unswap_day_month  # noqa: E402
from submitter_roles import unwrap_roles  # noqa: E402
# Contact 범위 맞춤은 다섯 WG 가 같은 규칙이라 formal/common 한 자리에 둔다.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
from contact_scope import REPORT_NAME as CONTACT_SCOPE_REPORT, scope_contacts  # noqa: E402
from tdoc_reference_fields import described_liaison_target  # noqa: E402
from tdoc_source_supplements import supplement_instances, reference_graphs  # noqa: E402

warnings.filterwarnings('ignore')

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document, identifier_component  # noqa: E402
from common.atomic_io import publish_text_set  # noqa: E402
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN5" / "TDoc_List"
INTERMEDIATE_DIR = PROJECT_ROOT / "ontology" / "intermediate" / "tsg" / "RAN" / "formal"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-1" / "RAN5"

# 비-TDoc-List 파일(참가자 명단/중복 미팅) skip 기록. silent skip 금지 원칙을
# FATAL 중단이 아니라 '기록+경고'로 보존한다 (3GPP 미팅 폴더엔 TDoc List 외 파일 존재).
SKIPPED_NON_TDOC_FILES = []

# 일과 월이 뒤바뀐 날짜 열을 바로잡은 기록(date_swap.py). 고친 값이 어디서 왔는지 남긴다.
DATE_SWAP_NOTES = []

# 같은 회의의 TDoc List 가 입력에 둘 놓이는 일은 정상이다 — 회의 전 판본과 회의 후
# 최종본(EOM)이 따로 들어온다. 지금까지 tdocNumber dedup 은 **행을 통째로** 하나만
# 남겼고, 어느 행이 남는지는 파일명 정렬 순서가 정했다.
#
# 실측은 그 형태 자체가 틀렸다고 말한다. 두 판본은 한쪽이 더 완전한 것이 아니라
# **열마다 서로 다른 쪽이 채워져 있다**. RAN3#129bis 에서 포털 내보내기만
# `Agenda item sort order` 832 · `Revised to` 152 · `Clauses Affected` 181 ·
# `UICC/ME/RAN/CN` 각 184 를 들고, 회의 말미 작업본(EOM)만 `Release` 1 · `Version` 4
# 를 든다. 빈 자리는 한 그룹 안에서도 양방향이다 — RAN3#125bis 의
# `Secretary Remarks` 는 양쪽 각 5, RAN3#129bis 의 `Version` 은 1 대 4 다. 행을
# 통째로 고르면 어느 쪽을 골라도 그만큼이 사라진다.
#
# 그래서 고르지 않고 **열마다 합친다**. 규칙은 셋이고 전부 실측에 닿아 있다.
#   ① 빈 칸은 값 있는 쪽에 진다 — 어느 열의 값도 없어지지 않는다.
#   ② `TDoc Status` 의 `available` 은 다른 상태값에 진다. 어긋난 76건이 전부
#      `available` → 결정값 방향이었고, 회의록 대조에서 결정값 쪽이 75/75 로 맞았다.
#      `available` 은 포털이 올려 둔 초기 상태이지 회의의 결정이 아니다.
#   ③ 둘 다 실질값인데 다르면 먼저 온 값을 남기고 그 어긋남을 전부 적어 둔다. 이
#      자리에서는 여전히 파일 순서가 승자를 정한다 — 그 사실을 로그가 드러낸다.
#
# 회의가 서로 다른데 tdocNumber 가 겹치는 것은 판본 문제가 아니라 별개의 결함이므로
# 합치지 않고 따로 적는다.
_MERGE_ROW: Dict[str, dict] = {}
_MERGE_MEETING: Dict[str, str] = {}
_MERGE_INSTANCE: Dict[str, dict] = {}
_MERGE_CLASS: Dict[str, str] = {}
# 합친 행의 `Uploaded` 값을 댄 벌의 스키마. create_tdoc_instance 는 이 칸 하나를
# 스키마로 갈라 읽는다(41컬럼 벌에서는 날짜로 읽지 않는다). 합친 행은 스키마가 다른
# 벌들의 값을 섞으므로, 먼저 온 벌의 스키마로 다시 지으면 그 칸을 대지 않은 벌의
# 규칙으로 읽게 된다 — 그 칸을 댄 벌의 스키마를 따라간다.
_MERGE_SCHEMA: Dict[str, str] = {}
_MERGE_FILLED: Dict[str, int] = {}
_MERGE_PROMOTED: List[str] = []
_FIELD_CONFLICTS: List[str] = []
# 일과 월만 다른 날짜 값과 날짜 글 가운데 글을 남긴 기록(`_swap_text_side`).
_DATE_TEXT_KEPT: List[str] = []
# 한 번호를 나눠 가진 서로 다른 문서라 합치지 않은 기록(`_identity_collision`).
_IDENTITY_COLLISIONS: List[str] = []
_CROSS_MEETING_DUPS: List[str] = []
_UNREBUILT: List[str] = []
_CLASS_SHIFT: Dict[str, int] = {}

_DATE_FORMATS = (
    "%m/%d/%Y %I:%M:%S %p", "%d/%m/%Y %I:%M:%S %p",
    "%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S",
    "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d",
)


def _missing(value) -> bool:
    """빈 칸인가. pandas 의 `NaT` 는 `datetime` 의 인스턴스라 형만 보면 값으로 읽힌다 —
    결측은 자기 자신과도 같지 않다는 성질로 가른다."""
    if value is None:
        return True
    try:
        return bool(value != value)
    except Exception:
        return False


def _instants(value) -> set:
    """이 값이 가리킬 수 있는 순간들. 한 문자열이 두 형식으로 읽히면 둘 다 담는다."""
    if _missing(value):
        return set()
    if isinstance(value, datetime):
        return {value.replace(microsecond=0)}
    text = str(value).strip()
    found = set()
    for fmt in _DATE_FORMATS:
        try:
            found.add(datetime.strptime(text, fmt).replace(microsecond=0))
        except ValueError:
            pass
    return found


def _fold(value) -> str:
    """견주기 직전에 접는다 — 같은 값의 다른 표기가 어긋남으로 보이지 않도록.

    두 워크북은 같은 칸을 다른 형으로 들고 있다. 숫자 열에 빈 칸이 하나라도 있으면
    pandas 가 그 열을 float 로 읽어 `70644` 가 `70644.0` 이 되고, 날짜는 한쪽이
    `13/05/2025 16:28:04`, 다른 쪽이 `5/13/2025 4:28:04 PM` 으로 같은 순간을 적는다.
    접지 않고 견주면 RAN4#115 한 회의에서만 3,620 행이 어긋남으로 보이는데, 그 안에
    실제로 다른 값은 없다.
    """
    if _missing(value):
        return ""
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat()
    text = str(value).strip()
    if text.lower() in ("", "nan", "nat", "none"):
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    return str(int(number)) if number == int(number) else repr(number)


def _same(left, right) -> bool:
    """접은 뒤 같거나, 어떤 날짜 해석 아래에서 같은 순간을 가리키면 같다고 본다."""
    if _fold(left) == _fold(right):
        return True
    left_instants, right_instants = _instants(left), _instants(right)
    return bool(left_instants and right_instants
                and (left_instants & right_instants))


#: 같은 문서의 두 판본인지 가르는 열. 셋이 모두 다르면 다른 문서다(`_identity_collision`).
_IDENTITY_COLUMNS = ("Title", "Source", "Contact ID")


def _identity_collision(stored: dict, incoming: dict) -> bool:
    """두 행이 한 번호를 나눠 가진 서로 다른 문서인가.

    주의: 포털이 한 번호를 두 회사에 거의 같은 순간 내준 일이 있다. RAN2#98 `R2-1705368` 부터 `R2-1705374` 까지
    일곱 번호는 한 시트에 화웨이 행과 퀄컴 행을 하나씩 두며, 제목 · 제출처 · 연락처 번호가 모두 다르다. 이 둘을 열
    단위로 합치면 빈 칸 채움이 한 문서의 빈 초록에 다른 문서의 초록을 넣어 두 문서가 섞인 인스턴스가 생긴다. 같은
    문서의 두 판본은 이 세 열 가운데 둘까지만 달랐고(제목의 표기와 제출처의 회사 표기가 함께 바뀐 RAN3#121
    `R3-234791` 등), 셋이 모두 다른 행은 이 일곱 번호뿐이었다. 그래서 세 열이 모두 값이 있고 모두 다를 때만 합치지
    않고 먼저 온 행을 그대로 둔 채 기록한다. 버린 행의 문서는 KG 에 들어가지 않는다.
    """
    for column in _IDENTITY_COLUMNS:
        left, right = _fold(stored.get(column)), _fold(incoming.get(column))
        if not left or not right or left == right:
            return False
    return True


def _swap_text_side(current, incoming):
    """한쪽은 엑셀 날짜 값이고 다른 쪽은 글로 적힌 날짜인데, 글의 정해진 읽기가 날짜 값의 일과 월을 바꾼 순간이면
    그 글 쪽 값을 돌려준다. 아니면 None.

    주의: 같은 회의의 두 판본(또는 한 워크북의 두 시트)이 한 TDoc 의 날짜를 한쪽은 엑셀 날짜 값으로, 다른 쪽은 글로
    들고 있는데 둘이 일과 월만 다른 일이 있다. RAN3#129 `TDoc_List_Meeting_RAN3#129_EOMv5.xlsx` 는 `TDoc_List`
    시트의 날짜 값이 `R3-255001` 의 예약일 7월 5일을 5월 7일로 들고, `Final_All TDocs` 시트의 글(`7/5/2025 8:31:43 PM`)은
    바르다.
    글은 두 꼴(`_DATE_TEXT`)의 지역 설정으로 읽기가 하나로 정해지지만, 날짜 값은 그 글을 다른 지역 설정으로 읽어
    저장한 흔적일 수 있다. 짝이 있는 경우를 모두 대조했을 때 맞은 쪽은 언제나 글이었다. `_same` 은 글을 두 형식으로
    읽어 이 둘을 같은 값으로 보므로 이 검사를 그보다 먼저 한다. 일과 월이 같은 날은 바뀌어도 같으므로 해당하지 않는다.
    """
    for cell, text in ((current, incoming), (incoming, current)):
        if not isinstance(cell, datetime) or _missing(cell) or not isinstance(text, str):
            continue
        read = safe_datetime(text)
        if not read:
            continue
        try:
            read_moment = datetime.fromisoformat(read)
        except ValueError:
            continue
        moment = cell.replace(microsecond=0)
        if moment.day <= 12 and moment.day != moment.month \
                and read_moment == moment.replace(day=moment.month, month=moment.day):
            return text
    return None

def _merge_duplicate(tdoc_number: str, filepath: Path, meeting_id: str, row,
                     company_map: dict, schema_type: str) -> None:
    """이미 담긴 같은 TDoc 의 행에 이 행을 열 단위로 합친다."""
    stored = _MERGE_ROW.get(tdoc_number)
    if stored is None:
        return
    if _identity_collision(stored, dict(row)):
        _IDENTITY_COLLISIONS.append(
            f"{filepath.name}\t{tdoc_number}"
            f"\t남김={json.dumps(_fold(stored.get('Title')), ensure_ascii=False)}"
            f"\t버림={json.dumps(_fold(row.get('Title')), ensure_ascii=False)}")
        return
    changed = False
    for column, incoming in dict(row).items():
        if _fold(incoming) == "":
            continue
        current = stored.get(column)
        if _fold(current) == "":
            stored[column] = incoming
            key = str(column)
            _MERGE_FILLED[key] = _MERGE_FILLED.get(key, 0) + 1
            if key == 'Uploaded':
                _MERGE_SCHEMA[tdoc_number] = schema_type
            changed = True
        elif _swap_text_side(current, incoming) is not None:
            if _swap_text_side(current, incoming) is incoming:
                stored[column] = incoming
                changed = True
                kept, dropped = incoming, current
            else:
                kept, dropped = current, incoming
            _DATE_TEXT_KEPT.append(
                f"{filepath.name}\t{tdoc_number}\t{column}"
                f"\t남김={json.dumps(_fold(kept), ensure_ascii=False)}"
                f"\t버림={json.dumps(_fold(dropped), ensure_ascii=False)}")
        elif _same(current, incoming):
            continue
        elif (str(column) == 'TDoc Status'
              and _fold(current).lower() == 'available'
              and _fold(incoming).lower() != 'available'):
            _MERGE_PROMOTED.append(
                f"{filepath.name}\t{tdoc_number}\tavailable→{_fold(incoming)}")
            stored[column] = incoming
            changed = True
        else:
            _FIELD_CONFLICTS.append(
                f"{filepath.name}\t{tdoc_number}\t{column}"
                f"\t남김={json.dumps(_fold(current), ensure_ascii=False)}"
                f"\t버림={json.dumps(_fold(incoming), ensure_ascii=False)}")
    if changed:
        _rebuild_instance(tdoc_number, meeting_id, company_map)


def _rebuild_instance(tdoc_number: str, meeting_id: str, company_map: dict) -> None:
    """합쳐진 행으로 인스턴스를 다시 짓고 제자리에 덮는다.

    같은 dict 객체를 고쳐 쓰므로 이미 `all_instances` 에 담긴 것도 함께 바뀐다 —
    합친 결과를 따로 모아 두면 두 벌이 생기고, 그 중 한 벌만 저장될 자리가 열린다.
    """
    row = _MERGE_ROW[tdoc_number]
    schema_type = _MERGE_SCHEMA[tdoc_number]
    doc_class = classify_tdoc_type(safe_string(row.get('Type', '')))
    if doc_class == "CR":
        rebuilt = create_cr_instance(row, meeting_id, company_map, schema_type)
    elif doc_class == "LS":
        rebuilt = create_ls_instance(row, meeting_id, company_map, schema_type)
    else:
        rebuilt = create_tdoc_instance(row, meeting_id, company_map, schema_type)
    target = _MERGE_INSTANCE.get(tdoc_number)
    if not rebuilt or target is None:
        _UNREBUILT.append(f"{tdoc_number}\t{meeting_id}")
        return
    prior_class = _MERGE_CLASS.get(tdoc_number)
    if prior_class and prior_class != doc_class:
        _CLASS_SHIFT[prior_class] = _CLASS_SHIFT.get(prior_class, 0) - 1
        _CLASS_SHIFT[doc_class] = _CLASS_SHIFT.get(doc_class, 0) + 1
        _MERGE_CLASS[tdoc_number] = doc_class
    target.clear()
    target.update(rebuilt)


# Spec Step 7 §2.1: 41컬럼 파일 컬럼명 정규화 맵
COLUMN_NAME_MAP_41 = {
    "Tdoc": "TDoc", "Doc-type": "Type", "Decision": "TDoc Status",
    "Doc-for": "For", "Replaces": "Is revision of", "Replaced-by": "Revised to",
    "CRnbr": "CR", "CRrev": "CR revision", "CRcat": "CR category",
    "CRpack": "TSG CR Pack", "WorkItem": "Related WIs",
    "ReplyTo": "Reply to", "ReplyIn": "Reply in",
    "ContactID": "Contact ID", "ReservationDate": "Reservation date",
    "Agenda": "Agenda item", "originalLS": "Original LS", "Version-Current": "Version",
}

# Spec Step 7 §2.2: 3GU 포맷 컬럼명 정규화 맵
COLUMN_NAME_MAP_3GU = {
    "Tdoc": "TDoc", "Rel": "Release", "Specification": "Spec",
    "LS_To": "To", "LS_Cc": "Cc",
}

# JSON-LD 컨텍스트
# Relations are declared "@type": "@id" so JSON-LD readers treat them as IRI references.
# The loader (neo4j/01_load_kg.py) does not use n10s; it reads @graph with Cypher (phase-1 step2_database.md).
CONTEXT = {
    "@context": {
        "tdoc": "https://w3id.org/spectra#",
        "dc": "http://purl.org/dc/elements/1.1/",
        "foaf": "http://xmlns.com/foaf/0.1/",
        "xsd": "http://www.w3.org/2001/XMLSchema#",
        "submittedBy": {"@id": "tdoc:submittedBy", "@type": "@id"},
        "hasContact": {"@id": "tdoc:hasContact", "@type": "@id"},
        "relatedTo": {"@id": "tdoc:relatedTo", "@type": "@id"},
        "belongsTo": {"@id": "tdoc:belongsTo", "@type": "@id"},
        "targetRelease": {"@id": "tdoc:targetRelease", "@type": "@id"},
        "presentedAt": {"@id": "tdoc:presentedAt", "@type": "@id"},
        "isRevisionOf": {"@id": "tdoc:isRevisionOf", "@type": "@id"},
        "revisedTo": {"@id": "tdoc:revisedTo", "@type": "@id"},
        "replyTo": {"@id": "tdoc:replyTo", "@type": "@id"},
        "replyIn": {"@id": "tdoc:replyIn", "@type": "@id"},
        "modifies": {"@id": "tdoc:modifies", "@type": "@id"},
        "sentTo": {"@id": "tdoc:sentTo", "@type": "@id"},
        "ccTo": {"@id": "tdoc:ccTo", "@type": "@id"},
        "originalLS": {"@id": "tdoc:originalLS", "@type": "@id"},
        "originatedFrom": {"@id": "tdoc:originatedFrom", "@type": "@id"},
    }
}

# Spec Step 7 §7.3: 클래스 분류
CR_TYPES = {'CR', 'draftCR', 'pCR'}
LS_TYPES = {'LS out', 'LS in'}

# Working Group 패턴 (Source 컬럼에서 WG와 Company 분리)
WG_PATTERNS = [
    r'^RAN\d?$',
    r'^SA\d?$',
    r'^CT\d?$',
    r'^TSG[ _]?RAN$',
    r'^TSG[ _]?SA$',
    r'^TSG[ _]?CT$',
]

# 역할 패턴
ROLE_PATTERNS = [
    r'.*[Cc]hair.*',
    r'.*[Cc]hairman.*',
]


def load_company_aliases() -> Dict[str, str]:
    """Company 별칭 → 정규화 맵 로드 (RAN5 전용)

    빈 맵으로 넘어가면 submittedBy 가 정규화되지 않은 원문 이름으로 나가므로, 파일이 없으면 멈춘다.
    """
    aliases_path = INTERMEDIATE_DIR / "RAN5/phase-1/company_aliases_significant.json"
    if not aliases_path.exists():
        raise SystemExit(f"{aliases_path} 없음 - 01_company_normalization.py 를 먼저 실행한다")
    with open(aliases_path, 'r', encoding='utf-8') as f:
        aliases = json.load(f)

    reverse_map = {}
    for canonical, data in aliases.items():
        for alias in data.get("aliases", []):
            reverse_map[alias.lower()] = canonical
        reverse_map[canonical.lower()] = canonical

    return reverse_map


def detect_schema_type(df: pd.DataFrame, filename: str) -> str:
    """파일의 스키마 타입 감지 (31컬럼 표준, 41컬럼, 3GU)"""
    cols = set(df.columns)
    num_cols = len(df.columns)

    # 3GU 포맷 감지: 파일명 또는 고유 컬럼
    if '3gu_format' in filename.lower() or 'mmexport' in filename.lower():
        return "3GU"
    if "Specification" in cols or "LS_To" in cols:
        return "3GU"

    # 41컬럼 감지: Tdoc, Doc-type 등 고유 컬럼
    if "Tdoc" in cols and "Doc-type" in cols:
        return "41col"
    if num_cols >= 38:
        return "41col"

    return "standard"


def normalize_columns(df: pd.DataFrame, schema_type: str) -> pd.DataFrame:
    """스키마 타입에 따른 컬럼명 정규화"""
    if schema_type == "41col":
        df = df.rename(columns=COLUMN_NAME_MAP_41)
    elif schema_type == "3GU":
        df = df.rename(columns=COLUMN_NAME_MAP_3GU)
    return df


def normalize_for_value(value) -> Optional[str]:
    """Spec Step 3 §5.3: For 값 정규화 — 'discussion' → 'Discussion', '-' → None, 'information' → 'Information'"""
    if pd.isna(value):
        return None
    s = str(value).strip()
    if not s or s == '-':
        return None
    if s == "discussion":
        return "Discussion"
    if s == "information":
        return "Information"
    return s


def normalize_status_value(value) -> Optional[str]:
    """Status 값 정규화 — 표기는 `fold_status_notation`('Withdrawn' → 'withdrawn'), '-' → None, 'agreedxx??' → 'agreed'"""
    if pd.isna(value):
        return None
    s = str(value).strip()
    if not s or s == '-':
        return None
    s = fold_status_notation(s)
    # 오염 데이터 정리
    if s.startswith("agreed"):
        return "agreed"
    return s


def normalize_cr_category(value) -> Optional[str]:
    """CR category 정규화 — '-' → None"""
    if pd.isna(value):
        return None
    s = str(value).strip()
    if not s or s == '-':
        return None
    return s


def extract_wg_from_tdoc_prefix(tdoc_number: str) -> Optional[str]:
    """Tdoc 번호 prefix에서 Working Group 이름 추출.

    Spec Step 5 §5.1: LS in의 Original LS에서 발신 WG 추출
    """
    TDOC_PREFIX_TO_WG = {
        'R1': 'RAN1', 'R2': 'RAN2', 'R3': 'RAN3', 'R4': 'RAN4', 'R5': 'RAN5',
        'S1': 'SA1', 'S2': 'SA2', 'S3': 'SA3', 'S4': 'SA4', 'S5': 'SA5', 'S6': 'SA6',
        'C1': 'CT1', 'C3': 'CT3', 'C4': 'CT4', 'C6': 'CT6',
        'SP': 'SA', 'CP': 'CT', 'RP': 'RAN',
    }
    if not tdoc_number or not isinstance(tdoc_number, str):
        return None

    match = re.match(r'^([A-Za-z]{1,2}\d?)-', tdoc_number.strip())
    if match:
        prefix = match.group(1).upper()
        return TDOC_PREFIX_TO_WG.get(prefix)
    return None


def classify_tdoc_type(type_value: str) -> str:
    """Type 값으로 클래스 분류 — Spec Step 7 §7.3"""
    if pd.isna(type_value):
        return "Tdoc"
    type_value = str(type_value).strip()
    if type_value in CR_TYPES:
        return "CR"
    elif type_value in LS_TYPES:
        return "LS"
    else:
        return "Tdoc"


def is_working_group(name: str) -> bool:
    """Working Group 패턴인지 확인"""
    name = name.strip()
    for pattern in WG_PATTERNS:
        if re.match(pattern, name, re.IGNORECASE):
            return True
    return False


def is_role(name: str) -> bool:
    """역할 패턴인지 확인"""
    name = name.strip()
    for pattern in ROLE_PATTERNS:
        if re.match(pattern, name, re.IGNORECASE):
            return True
    return False


def _load_invalid_company_names() -> set:
    """01 단계가 회사가 아니라고 정한 이름(INVALID_COMPANIES)을 같은 정규화로 읽는다.

    'NTT DOCOMO, INC.' 처럼 법인 접미사 앞에 쉼표가 있으면 쉼표 분리가 'INC.' 를 따로 떼어 낸다.
    01 은 그 조각을 INVALID_COMPANIES 로 버리므로 별칭 사전에 오르지 않고 Company 노드도 없다.
    03 이 같은 조각을 회사로 내면 노드 없는 id 가 생긴다. 목록을 여기 다시 적으면 두 벌이 갈리므로
    01 의 소스에서 리터럴을 읽는다(실행하지 않는다). 못 읽으면 조용히 넘어가지 않고 멈춘다.
    """
    source = (Path(__file__).resolve().parent / "01_company_normalization.py").read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "INVALID_COMPANIES" for t in node.targets)):
            return {_invalid_key(name) for name in ast.literal_eval(node.value)}
    raise RuntimeError("01 단계의 INVALID_COMPANIES 를 읽지 못했다. 무효 이름 거르기가 헛돈다")


def _invalid_key(name: str) -> str:
    """01 의 normalize_company_name(공백 정규화 · 끝 마침표/공백 제거)과 같은 정규화 + 소문자."""
    return re.sub(r'\s+', ' ', name.strip()).rstrip('. ').lower()


INVALID_COMPANY_NAMES = _load_invalid_company_names()


def parse_submitters(source: str, company_map: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """Source 컬럼에서 회사와 Working Group을 분리 추출

    Returns: (companies, working_groups)
    """
    if pd.isna(source) or not str(source).strip():
        return [], []

    source = str(source)

    # 괄호 안의 쉼표 보호
    protected = re.sub(r'\(([^)]*),([^)]*)\)', lambda m: m.group(0).replace(',', '\x00'), source)
    parts = [p.strip().replace('\x00', ',') for p in protected.split(',')]
    # 역할 표기는 쪼갠 조각마다 벗긴다(submitter_roles.py, 01 단계와 같은 문법). 괄호 안 회사가
    # 여럿인 'Moderators (ZTE, Apple)' 은 회사 여럿이 되고, 역할만 있는 조각은 사라진다.
    parts = [piece for part in parts if part for piece in unwrap_roles(part)]

    companies = []
    working_groups = []

    for part in parts:
        if not part:
            continue

        if is_working_group(part):
            wg_name = part.upper()
            if wg_name not in working_groups:
                working_groups.append(wg_name)
        elif is_role(part):
            continue
        # 01 이 INVALID_COMPANIES 로 버리는 이름은 별칭 사전에 오를 수 없어 Company 노드가 없다.
        # 사전에 있는 이름은 건드리지 않는다.
        elif part.lower() not in company_map and _invalid_key(part) in INVALID_COMPANY_NAMES:
            continue
        else:
            normalized = company_map.get(part.lower(), part)
            if normalized and normalized not in companies:
                companies.append(normalized)

    return companies, working_groups


def parse_work_items(value: str) -> List[str]:
    """Related WIs 컬럼 파싱"""
    if pd.isna(value) or not str(value).strip():
        return []
    return [item.strip() for item in str(value).split(',') if item.strip()]


def parse_working_groups(value: str) -> List[str]:
    """To/Cc 컬럼 파싱"""
    if pd.isna(value) or not str(value).strip():
        return []
    return [item.strip() for item in str(value).split(',') if item.strip()]


def safe_string(value) -> Optional[str]:
    """안전하게 문자열로 변환"""
    if pd.isna(value):
        return None
    s = str(value).strip()
    return s if s else None


# TDoc Status 철자 오류 중 원본 자료에서 확인한 것만 적는다. 표기 규칙으로는 닿지 않는 값이라 하나씩 둔다.
_STATUS_TYPOS = {"endorseed": "endorsed"}


def fold_status_notation(s: str) -> str:
    """TDoc Status 의 표기 변형을 Spec §8.2 enum 표기로 맞춘다.

    공백을 한 칸으로 줄이고, 괄호 꼬리(공백 뒤 `(` 로 시작하는 부분, 예: ` (BL)`) 앞의 머리만 소문자로 바꾼다.
    괄호 꼬리는 원문 그대로 둔다 — `endorsed (BL)` 은 `endorsed` 와 별개 enum 이고 괄호 안은 약어다.
    철자는 `_STATUS_TYPOS` 에 있는 것만 고친다. 그 밖의 값은 그대로 두므로 enum 밖이면 검증기가 WARN 으로 보고한다.
    """
    s = " ".join(s.split())
    head, sep, tail = s.partition(" (")
    head = head.lower()
    return _STATUS_TYPOS.get(head, head) + sep + tail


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

    단일 spec은 1건, 복수 spec 병기는 분리해 각 토큰을 normalize_spec_number로
    정규화한 뒤 순서 보존·중복 제거 리스트로 반환한다. 구분자는 콤마/세미콜론
    또는 spec 토큰 뒤의 점-공백('38.423. 38.420')이며, 후자는 spec 내부 점
    ('38.423')과 달리 뒤에 공백이 와 안전히 구분된다. ontology tdoc:modifies
    다중값을 따른다.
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


# 글로 적힌 날짜 칸의 두 꼴. 주의: 목록 파일은 회의마다 내보낸 곳의 지역 설정을 따라 날짜를 글로 적는다.
# 12시간 꼴(`9/28/2025 11:21:22 PM`)은 월이 먼저이고, 24시간 빗금 꼴(`19/07/2024 09:44:47`)은 일이 먼저다.
# 다섯 WG 적재값 전부에서 12시간 꼴의 앞 칸, 24시간 꼴의 둘째 칸이 12 를 넘는 값이 없고, 한 회의 안에서 두 꼴이
# 섞이지 않는다. 글을 그대로 두면 ISO 값과 섞여 날짜 비교 · 정렬이 틀린다.
_DATE_TEXT = (
    (re.compile(r"\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}:\d{2} [AP]M"), "%m/%d/%Y %I:%M:%S %p"),
    (re.compile(r"\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2}:\d{2}"), "%d/%m/%Y %H:%M:%S"),
)
_TIME_ONLY = re.compile(r"\d{1,2}:\d{2}:\d{2}")


def safe_datetime(value) -> Optional[str]:
    """날짜/시간 값을 ISO 형식으로 변환

    날짜 없이 시각만 든 칸(엑셀 값 0 이 `datetime.time` 으로 읽힌 것, 글로는 `00:00:00`)은 날짜가 없으므로
    None 이다."""
    if pd.isna(value):
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dt_time):
        return None
    s = str(value).strip()
    if _TIME_ONLY.fullmatch(s):
        return None
    for pattern, fmt in _DATE_TEXT:
        if pattern.fullmatch(s):
            return datetime.strptime(s, fmt).isoformat()
    return s or None


def safe_bool(value) -> Optional[bool]:
    """Boolean 값 변환"""
    if pd.isna(value):
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ['yes', 'true', '1', 'y']:
        return True
    elif s in ['no', 'false', '0', 'n']:
        return False
    return None


def safe_cr_revision(value) -> Optional[str]:
    """Spec Step 7 §7.2: CR revision 타입 변환 — 숫자 칸만 정수 문자열로.

    글자 칸은 원문 그대로 둔다. 숫자로 보이는 문자열까지 접으면 '01' 같은 앞자리 0
    표기가 문서에 없는 모양으로 바뀐다. bool 은 숫자로 접지 않는다.
    """
    if pd.isna(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        f = float(value)
        return str(int(f)) if f == int(f) else str(value).strip()
    s = str(value).strip()
    return s or None


TDOC_REF_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]{1,3})-+\s*(\d+[A-Za-z]?)(?![A-Za-z0-9])")


def parse_multi_tdoc_refs(value) -> List[str]:
    """`Revised to` · `Reply to` · `Reply in` 칸을 개별 TDoc 번호로 나눈다.

    한 칸에 여러 문서가 온다(Spec Step 6 §3 cardinality 0..*). 구분 부호는 쉼표만이
    아니다 — "R5-175165, R5-175166" · "S4-170924 = R5-174550" 처럼
    다른 그룹의 번호를 함께 적는다. 칸에서 TDoc 번호를 빼고 남은 것이 구분 부호뿐이면
    (영숫자는 낱말 `and` 만) 번호마다 참조 하나로 둔다.
    "R1- 2003054" 처럼 하이픈 뒤에 빈칸이 끼거나 하이픈이 겹친 번호는 `R1-2003054` 로 붙인다.
    문서 제목 같은 글이 섞이면 그 글을 참조 하나로 둔다 — 제목 속 번호는 답변 대상이
    아니라 그 문서가 앞서 답한 문서일 수 있어서 번호만 뽑으면 거짓 간선이 된다.
    칸이 따옴표 · 괄호 밖의 쉼표나 쌍반점으로 나뉘고 그 가운데 번호만 있는 조각이
    있으면("RP-181520, ITU-R 5D_TD_571Rev1") 조각마다 따로 읽는다. 번호만 있는 조각은
    번호로, 글이 섞인 조각은 원문 그대로 둔다. 칸 전체를 하나로 두면 번호 조각의 간선이
    사라진다. 번호만 있는 조각이 없으면(쉼표가 든 제목) 칸 전체를 하나로 둔다.
    """
    s = safe_string(value)
    if not s:
        return []
    if primary := described_liaison_target(s):
        return [primary]
    ids = tdoc_ref_ids(s)
    if ids is not None:
        return ids
    parts = split_top_level_ref_parts(s)
    part_ids = [tdoc_ref_ids(part) for part in parts]
    if all(found is None for found in part_ids):
        return [s]
    refs: List[str] = []
    for part, found in zip(parts, part_ids):
        refs.extend([part] if found is None else found)
    return list(dict.fromkeys(refs))


def tdoc_ref_ids(text: str) -> Optional[List[str]]:
    """글에서 TDoc 번호를 빼고 남은 것이 구분 부호뿐이면(영숫자는 낱말 `and` 만) 번호 목록, 아니면 None."""
    tokens = TDOC_REF_TOKEN_RE.findall(text)
    rest = TDOC_REF_TOKEN_RE.sub(" ", text)
    if tokens and not re.search(r"[^\W_]", re.sub(r"\band\b", " ", rest)):
        return list(dict.fromkeys(f"{prefix}-{number}" for prefix, number in tokens))
    return None


REF_QUOTE_CLOSE = {"\u201c": "\u201d", '"': '"'}


def split_top_level_ref_parts(text: str) -> List[str]:
    """따옴표 · 괄호 밖의 쉼표와 쌍반점에서 칸을 나눈다. 닫히지 않은 따옴표 뒤는 나누지 않는다."""
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    closing = None
    for ch in text:
        if closing:
            if ch == closing:
                closing = None
        elif ch in REF_QUOTE_CLOSE:
            closing = REF_QUOTE_CLOSE[ch]
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif ch in ",;" and depth == 0:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))
    return [part.strip() for part in parts if part.strip()]


def tdoc_ref_value(refs: List[str]):
    """참조가 하나면 문자열, 둘 이상이면 배열."""
    ids = [f"tdoc:{r}" for r in refs]
    return ids[0] if len(ids) == 1 else ids


def create_tdoc_instance(row: pd.Series, meeting_id: str, company_map: Dict[str, str],
                         schema_type: str) -> dict:
    """Tdoc 인스턴스 생성 (기본 클래스) — Spec Step 7 §6.9"""
    tdoc_number = safe_string(row.get('TDoc', ''))
    if not tdoc_number:
        return None

    instance = {
        "@id": f"tdoc:{tdoc_number}",
        "@type": "tdoc:Tdoc",
        "tdoc:tdocNumber": tdoc_number,
        "tdoc:title": safe_string(row.get('Title', '')),
        "tdoc:type": safe_string(row.get('Type', '')),
        "tdoc:status": normalize_status_value(row.get('TDoc Status', '')),
    }

    # 선택적 속성
    if abstract := safe_string(row.get('Abstract', '')):
        instance["tdoc:abstract"] = abstract

    # Spec Step 3 §5.3: For 정규화 ("discussion" → "Discussion")
    if for_value := normalize_for_value(row.get('For', '')):
        instance["tdoc:for"] = for_value

    if reservation_date := safe_datetime(row.get('Reservation date', '')):
        instance["tdoc:reservationDate"] = reservation_date

    # 41컬럼 Available은 Boolean → uploadedDate null (DateTime 변환 불가)
    if schema_type != "41col":
        if uploaded_date := safe_datetime(row.get('Uploaded', '')):
            instance["tdoc:uploadedDate"] = uploaded_date

    if remarks := safe_string(row.get('Secretary Remarks', '')):
        instance["tdoc:secretaryRemarks"] = remarks

    # 관계: submittedBy (Company)
    companies, _ = parse_submitters(row.get('Source', ''), company_map)
    if companies:
        instance["submittedBy"] = [f"tdoc:company/{identifier_component(c)}" for c in companies]

    # 관계: hasContact (Contact)
    if contact_id := safe_string(row.get('Contact ID', '')):
        instance["hasContact"] = f"tdoc:contact/{identifier_component(contact_id)}"

    # 관계: relatedTo (WorkItem)
    work_items = parse_work_items(row.get('Related WIs', ''))
    if work_items:
        instance["relatedTo"] = [f"tdoc:workitem/{identifier_component(wi)}" for wi in work_items]

    # 관계: belongsTo (AgendaItem) — 복합키 (meeting + agenda)
    # 구조 결함 수정: Phase-2와 동일한 "{meeting}-{agenda}" 형식.
    if agenda := safe_string(row.get('Agenda item', '')):
        meeting_part = meeting_id.replace("RAN5#", "") if meeting_id else ""
        if meeting_part.endswith("-e") or meeting_part.endswith("_e"):
            meeting_part = meeting_part[:-2]  # -e/_e 제거
        agenda_slug = identifier_component(agenda)
        instance["belongsTo"] = f"tdoc:agenda/{meeting_part}-{agenda_slug}"

    # 관계: targetRelease (Release) — Spec Step 7 §6.2 오염 필터
    if release := safe_string(row.get('Release', '')):
        if release.startswith("Rel-"):
            instance["targetRelease"] = f"tdoc:release/{release.replace('-', '_')}"

    # 관계: presentedAt (Meeting)
    instance["presentedAt"] = f"tdoc:meeting/{meeting_id.replace('#', '_')}"

    # 관계: isRevisionOf (Tdoc → Tdoc) — 단일값
    if is_revision_of := safe_string(row.get('Is revision of', '')):
        instance["isRevisionOf"] = f"tdoc:{is_revision_of}"

    # 관계: revisedTo (Tdoc → Tdoc) — 복수값 (Spec Step 6 §3 0..*)
    if revised_to_refs := parse_multi_tdoc_refs(row.get('Revised to', '')):
        instance["revisedTo"] = tdoc_ref_value(revised_to_refs)

    # 관계: replyTo (Tdoc → Tdoc) — 복수값 (Spec Step 6 §3 0..*)
    if reply_to_refs := parse_multi_tdoc_refs(row.get('Reply to', '')):
        instance["replyTo"] = tdoc_ref_value(reply_to_refs)

    # 관계: replyIn (Tdoc → Tdoc) — 복수값 (Spec Step 6 §3 0..*)
    if reply_in_refs := parse_multi_tdoc_refs(row.get('Reply in', '')):
        instance["replyIn"] = tdoc_ref_value(reply_in_refs)

    return instance


def create_cr_instance(row: pd.Series, meeting_id: str, company_map: Dict[str, str],
                       schema_type: str) -> dict:
    """CR 인스턴스 생성 — Spec Step 7 §6.10"""
    instance = create_tdoc_instance(row, meeting_id, company_map, schema_type)
    if not instance:
        return None

    instance["@type"] = "tdoc:CR"

    # CR 전용 속성
    # CR 번호는 원문 글자 그대로 둔다 — 읽기에서 숫자 추론을 끄므로 되돌릴 float 가
    # 없고, 앞자리 0('0083')은 문서가 쓴 신원이다. 숫자 칸은 int 로 도착해 그대로 '83'.
    if cr_number := safe_string(row.get('CR', '')):
        instance["tdoc:crNumber"] = cr_number

    if cr_category := normalize_cr_category(row.get('CR category', '')):
        instance["tdoc:crCategory"] = cr_category

    # Spec Step 7 §7.2: CR revision 타입 변환
    if cr_revision := safe_cr_revision(row.get('CR revision', '')):
        instance["tdoc:crRevision"] = cr_revision

    if clauses := safe_string(row.get('Clauses Affected', '')):
        instance["tdoc:clausesAffected"] = clauses

    if tsg_pack := safe_string(row.get('TSG CR Pack', '')):
        instance["tdoc:tsgCRPack"] = tsg_pack

    # Boolean 속성 (영향 범위) — 최신 미팅만 존재
    if (uicc := safe_bool(row.get('UICC', ''))) is not None:
        instance["tdoc:affectsUICC"] = uicc

    if (me := safe_bool(row.get('ME', ''))) is not None:
        instance["tdoc:affectsME"] = me

    if (ran := safe_bool(row.get('RAN', ''))) is not None:
        instance["tdoc:affectsRAN"] = ran

    if (cn := safe_bool(row.get('CN', ''))) is not None:
        instance["tdoc:affectsCN"] = cn

    # 관계: modifies (Spec) — Spec Step 6 §4.1: 0..* (ontology tdoc:modifies 다중값,
    # pCR은 Spec null 허용). 단일 spec은 문자열, 복수 병기는 분리해 리스트로 emit
    spec_raw = row.get('Spec', '')
    specs = normalize_spec_list(spec_raw)
    if not specs and is_shifted_release_value(spec_raw):
        # 칼럼 밀림 행: Version 칼럼에 spec 번호
        specs = normalize_spec_list(row.get('Version'))
    if specs:
        spec_ids = [f"tdoc:spec/{sp.replace('.', '_')}" for sp in specs]
        instance["modifies"] = spec_ids if len(spec_ids) > 1 else spec_ids[0]

    return instance


def create_ls_instance(row: pd.Series, meeting_id: str, company_map: Dict[str, str],
                       schema_type: str) -> dict:
    """LS 인스턴스 생성 — Spec Step 7 §6.11"""
    instance = create_tdoc_instance(row, meeting_id, company_map, schema_type)
    if not instance:
        return None

    instance["@type"] = "tdoc:LS"

    # direction 추출
    type_value = safe_string(row.get('Type', ''))
    if type_value == 'LS out':
        instance["tdoc:direction"] = "out"
    elif type_value == 'LS in':
        instance["tdoc:direction"] = "in"

    # 관계: sentTo (WorkingGroup)
    to_wgs = parse_working_groups(row.get('To', ''))
    if to_wgs:
        instance["sentTo"] = [f"tdoc:wg/{identifier_component(wg)}" for wg in to_wgs]

    # 관계: ccTo (WorkingGroup)
    cc_wgs = parse_working_groups(row.get('Cc', ''))
    if cc_wgs:
        instance["ccTo"] = [f"tdoc:wg/{identifier_component(wg)}" for wg in cc_wgs]

    # 관계: originalLS, originatedFrom (LS in 전용)
    if instance.get("tdoc:direction") == "in":
        if original_ls := safe_string(row.get('Original LS', '')):
            # originalLS 도 revisedTo · replyTo · replyIn 과 같은 규칙으로 칸 안의 여러 문서를 나눈다.
            # 한 칸에 문서가 둘 이상이면 쉼표로 이은 한 IRI 가 되어 어느 Tdoc 과도 맞지 않는다.
            # originatedFrom 은 지금까지처럼 칸 전체의 앞머리에서 읽는다.
            instance["originalLS"] = tdoc_ref_value(parse_multi_tdoc_refs(original_ls))
            wg = extract_wg_from_tdoc_prefix(original_ls)
            if wg:
                instance["originatedFrom"] = f"tdoc:wg/{wg}"

    return instance


def _count_dropped_tdocs(filepath: Path):
    """파일을 통째로 버리기 전에 그 안의 TDoc 수를 센다.

    버리는 쪽이 자기가 버린 것의 크기를 모르면 그 부재는 빈 결과로 흡수된다.
    시트 선택 규칙과 무관하게 모든 시트를 훑어 상한을 남긴다.
    센 값이 없다는 것과 셀 수 없었다는 것은 다른 사실이므로 후자는 None 으로 구분한다.
    """
    try:
        import openpyxl
        workbook = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
    except Exception:
        return None
    found = set()
    try:
        for name in workbook.sheetnames:
            rows = workbook[name].iter_rows(values_only=True)
            try:
                header = [str(c).strip() if c is not None else "" for c in next(rows)]
            except StopIteration:
                continue
            col = next((i for i, h in enumerate(header)
                        if h.rstrip("#").strip().lower() == "tdoc"), None)
            if col is None:
                continue
            found.update(str(r[col]).strip() for r in rows
                         if col < len(r) and r[col] is not None and str(r[col]).strip())
    except Exception:
        return None
    finally:
        workbook.close()
    return len(found)


def process_file(filepath: Path, company_map: Dict[str, str],
                 seen_tdocs: set) -> Tuple[List[dict], Dict[str, int], int]:
    """단일 파일 처리.

    Args:
        seen_tdocs: tdocNumber dedup용 set (mutated in-place)

    Returns:
        (instances, stats, dup_count)
    """
    meeting_id = extract_meeting_from_filename(filepath.name)
    if not meeting_id:
        # 이름에서 회의를 못 읽으면 이 파일은 통째로 빠진다. 그 자리를 참가자-명단 skip 과
        # 같은 매니페스트에 사유와 크기까지 적어 남긴다 — 부재는 0 이 아니라 표지로.
        dropped = _count_dropped_tdocs(filepath)
        detail = f"tdocs={dropped}" if dropped is not None else "tdocs=?(파일을 열 수 없음)"
        SKIPPED_NON_TDOC_FILES.append(
            f"{filepath.name}\tsheet=-\tunnamed-meeting\t{detail}")
        print(f"  ⚠ SKIP(unnamed-meeting): {filepath.name} — 파일명에서 회의 식별 실패. "
              f"버린 TDoc {detail} (기록됨).")
        return [], {}, 0

    try:
        df = pd.read_excel(filepath, engine='openpyxl', dtype=object)

        # 스키마 타입 감지 및 컬럼명 정규화
        schema_type = detect_schema_type(df, filepath.name)
        df = normalize_columns(df, schema_type)

        # 'TDoc' 키 케이싱/공백/trailing-# 변형 보정 (예: 'Tdoc', 'TDOC ', 'TDoc #').
        if 'TDoc' not in df.columns:
            for col in df.columns:
                if str(col).strip().rstrip('#').strip().lower() == 'tdoc':
                    df = df.rename(columns={col: 'TDoc'})
                    break

        # 'TDoc' 컬럼 부재 처리. 참가자 명단(delegate list)이면 TDoc 0건이 정상 —
        # FATAL 중단 대신 기록+경고 후 skip. 시그니처도 없는 진짜 이상 파일만 FATAL(silent skip 금지).
        if 'TDoc' not in df.columns:
            participant_cols = {'Family Name', 'Given Name', 'Role', 'Employer Organization', 'Mobile Phone'}
            matched = participant_cols & set(df.columns)
            if len(matched) >= 2:
                SKIPPED_NON_TDOC_FILES.append(
                    f"{filepath.name}\tparticipant-list\tcols={sorted(matched)}"
                )
                print(f"  ⚠ SKIP(participant-list): {filepath.name} — TDoc 칼럼 부재 + "
                      f"참가자 시그니처 {sorted(matched)} (0 TDoc, 기록됨).")
                return [], {"Tdoc": 0, "CR": 0, "LS": 0}, 0
            raise ValueError(
                f"FATAL: {filepath.name} 'TDoc' column 부재 (참가자 시그니처도 없음). "
                f"cols: {list(df.columns)[:8]}"
            )

        # phase-1 README 「입력 데이터」: 비표준 파일 스킵 (<10컬럼)
        if len(df.columns) < 10:
            # 이 파일의 TDoc 은 모두 빠지므로 다른 skip 과 같은 매니페스트에 남긴다.
            dropped = int(df['TDoc'].notna().sum())
            SKIPPED_NON_TDOC_FILES.append(
                f"{filepath.name}\tsheet=-\tfew-columns\tcols={len(df.columns)}\ttdocs={dropped}")
            print(f"  ⚠ SKIP(few-columns): {filepath.name} ({len(df.columns)}컬럼 < 10, "
                  f"버린 TDoc {dropped}, 기록됨)")
            return [], {}, 0

        # phase-1 README 「RAN5 데이터의 특징」: 이름↔값 결속. 선언된 잉여 본문 열을 먼저 빼고 묻는다.
        df = drop_surplus_body_column(df, filepath)
        assert_column_binding(df, filepath)
        # 같은 회의의 판본을 합치기 전에 고친다. 합친 뒤에는 어느 판본이 먼저 읽혔는가에 따라 틀린 값이 남는다.
        df = unswap_day_month(df, filepath.name, DATE_SWAP_NOTES)
    except ValueError:
        raise
    except Exception as e:
        # 건너뛰면 그 회의의 TDoc 이 소리 없이 빠진다.
        raise SystemExit(f"{filepath.name} 로드 실패: {e}") from e

    instances = []
    stats = {"Tdoc": 0, "CR": 0, "LS": 0}
    dup_count = 0

    for _, row in df.iterrows():
        tdoc_number = safe_string(row.get('TDoc', ''))
        if not tdoc_number:
            continue

        # phase-1 README 「입력 데이터」: tdocNumber 기준 dedup (중복 파일 처리)
        if tdoc_number in seen_tdocs:
            dup_count += 1
            if _MERGE_MEETING.get(tdoc_number) == meeting_id:
                _merge_duplicate(tdoc_number, filepath, meeting_id, row, company_map,
                                 schema_type)
            else:
                _CROSS_MEETING_DUPS.append(
                    f"{filepath.name}\t{tdoc_number}\t{meeting_id}"
                    f"\t먼저={_MERGE_MEETING.get(tdoc_number, '?')}")
            continue
        seen_tdocs.add(tdoc_number)
        _MERGE_ROW[tdoc_number] = dict(row)
        _MERGE_SCHEMA[tdoc_number] = schema_type
        _MERGE_MEETING[tdoc_number] = meeting_id

        type_value = safe_string(row.get('Type', ''))
        doc_class = classify_tdoc_type(type_value)

        if doc_class == "CR":
            instance = create_cr_instance(row, meeting_id, company_map, schema_type)
        elif doc_class == "LS":
            instance = create_ls_instance(row, meeting_id, company_map, schema_type)
        else:
            instance = create_tdoc_instance(row, meeting_id, company_map, schema_type)

        if instance:
            instances.append(instance)
            stats[doc_class] += 1
            if tdoc_number:
                _MERGE_INSTANCE[tdoc_number] = instance
                _MERGE_CLASS[tdoc_number] = doc_class

    # 0 instances 진단: dedup으로 설명되면 중복 미팅 파일(정상), 아니면 진짜 추출 실패 → FATAL.
    if not instances and len(df) > 0:
        if dup_count > 0:
            SKIPPED_NON_TDOC_FILES.append(
                f"{filepath.name}\tduplicate-meeting\tmerged={dup_count}/{len(df)}rows"
            )
            print(f"  ⚠ SKIP(duplicate-meeting): {filepath.name} — 전 {len(df)} row가 "
                  f"이미 적재된 TDoc 에 합쳐짐(merged={dup_count}). 0 신규 (정상, 기록됨).")
            return [], {"Tdoc": 0, "CR": 0, "LS": 0}, dup_count
        raise ValueError(
            f"FATAL: {filepath.name} 0 instances + dedup 0 + {len(df)} row 존재 — "
            f"중복으로 설명 안 됨 (추출 실패 의심)."
        )

    return instances, stats, dup_count


def reference_class_prefixes(source: str) -> set:
    """참조 id 앞에 붙는 클래스 이름을 코드 자신에서 읽는다.

    이 앞자리는 생성 코드가 리터럴로 적는 것이지 데이터에서 오지 않는다. 부재 판정은
    데이터에서 온 부분에만 걸어야 하니 앞자리를 떼어야 하는데, 그 목록을 손으로
    적어 두면 클래스가 하나 늘 때 목록이 조용히 뒤처진다. 그래서 코드 자신을 읽고,
    하나도 읽지 못하면 조용히 넘어가지 않고 멈춘다.
    """
    prefixes = set(re.findall(r'f"tdoc:([a-z_]+)/', source))
    if not prefixes:
        raise RuntimeError("참조 클래스 앞자리를 하나도 읽지 못했다 — 부재 판정이 헛돈다")
    return prefixes


def drop_placeholder_references(instances: List[dict]) -> int:
    """부재 표기가 신원이 되는 것을 막는다.

    `-`·`?`·`_` 같은 값은 '없음'을 적은 것이지 문서·회사·워크아이템의 이름이 아니다.
    그런데 참조 id 는 표면 값을 그대로 슬러그로 만들어 붙이므로 `tdoc:workitem/-`
    같은 실체가 생기고, '워크아이템 없음'이 전부 한 노드로 모여 거짓 군집이 된다.

    부재 낱말 목록은 적지 않는다 — 목록은 뒤처진다. 어떤 클래스의 신원이든 영숫자를
    적어도 하나 갖는다는 성질만 쓴다. 참조인지 여부도 키 목록이 아니라 값의 모양
    (`tdoc:` 로 시작하는 문자열)으로 가르므로 참조 속성이 하나 늘어도 따라온다.
    판정은 데이터에서 온 부분에만 건다 — `tdoc:C1-162300.` 처럼 부호가 덧붙은 값은
    부재가 아니라 잘못 읽힌 참조이므로 여기서 손대지 않는다.
    뺀 자리는 표준출력에 남긴다 — 조용히 빼면 이 결함의 반대편이 된다.
    """
    prefixes = reference_class_prefixes(Path(__file__).read_text(encoding="utf-8"))

    def is_placeholder(value) -> bool:
        if not isinstance(value, str) or not value.startswith("tdoc:"):
            return False
        local = value.split(":", 1)[1]
        head, separator, rest = local.partition("/")
        if separator and head in prefixes:
            local = rest
        return not any(ch.isalnum() for ch in unquote(local))

    dropped: Dict[str, int] = {}

    def note(key: str, value: str) -> None:
        label = f"{key}={value}"
        dropped[label] = dropped.get(label, 0) + 1

    for instance in instances:
        for key in [k for k in instance if not k.startswith("@")]:
            value = instance[key]
            if isinstance(value, list):
                kept = [v for v in value if not is_placeholder(v)]
                if len(kept) == len(value):
                    continue
                for v in value:
                    if is_placeholder(v):
                        note(key, v)
                if kept:
                    instance[key] = kept
                else:
                    del instance[key]
            elif is_placeholder(value):
                note(key, value)
                del instance[key]

    total = sum(dropped.values())
    if dropped:
        print(f"  [부재 표기] 참조가 될 수 없는 값 {total}건을 뺐다:")
        for label, count in sorted(dropped.items(), key=lambda kv: -kv[1]):
            print(f"    {count:6d}  {label}")
    return total


def main():
    """RAN5 Tdoc/CR/LS 인스턴스 생성"""
    # 중복 병합 상태와 진단은 현재 실행의 입력 사이에서만 유지합니다.
    for state in (SKIPPED_NON_TDOC_FILES, DATE_SWAP_NOTES,
                  _MERGE_ROW, _MERGE_MEETING, _MERGE_INSTANCE, _MERGE_CLASS,
                  _MERGE_SCHEMA, _MERGE_FILLED, _MERGE_PROMOTED, _FIELD_CONFLICTS,
                  _DATE_TEXT_KEPT, _IDENTITY_COLLISIONS, _CROSS_MEETING_DUPS,
                  _UNREBUILT, _CLASS_SHIFT):
        state.clear()
    print("=" * 60)
    print("RAN5 Phase-1: Tdoc/CR/LS 인스턴스 생성")
    print("=" * 60)

    # Company 정규화 맵 로드
    print("\n[1/4] Company 정규화 맵 로딩...")
    company_map = load_company_aliases()
    print(f"  정규화 맵 로드: {len(company_map)}개 별칭")

    # 입력 파일 목록 (.xlsx + .xlsm, .bak 제외)
    files = sorted(
        f for f in INPUT_DIR.iterdir()
        if f.suffix.lower() in ('.xlsx', '.xlsm') and '.bak' not in f.name
    )
    if not files:
        raise SystemExit(
            f"입력 파일 0건: {INPUT_DIR}\n"
            "빈 목록으로 계속하면 빈 결과가 정상 결과처럼 저장되므로 여기서 멈춘다(종료 코드 1).\n"
            "입력 디렉토리가 옮겨졌는지, 확장자 필터가 실제 파일과 맞는지 먼저 확인할 것.")
    print(f"\n[2/4] 입력 파일: {len(files)}개")

    # 파일별 처리 (tdocNumber dedup)
    print("\n[3/4] 인스턴스 생성 중...")
    all_instances = []
    total_stats = {"Tdoc": 0, "CR": 0, "LS": 0}
    seen_tdocs = set()  # phase-1 README 「입력 데이터」: tdocNumber dedup
    total_dups = 0

    for i, filepath in enumerate(files, 1):
        instances, stats, dup_count = process_file(filepath, company_map, seen_tdocs)
        all_instances.extend(instances)
        total_dups += dup_count

        for k, v in stats.items():
            total_stats[k] += v

        if i % 10 == 0 or i == len(files):
            print(f"  {i}/{len(files)} 파일 처리 완료... (누적: {len(all_instances):,})")

    if not all_instances:
        raise SystemExit("생성된 Tdoc 0건; 기존 Tdoc/Contact 산출물을 보존합니다")

    # 저장
    print("\n[4/4] JSON-LD 저장...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for _cls, _delta in _CLASS_SHIFT.items():
        total_stats[_cls] = total_stats.get(_cls, 0) + _delta

    if _MERGE_FILLED or _MERGE_PROMOTED or _FIELD_CONFLICTS or _DATE_TEXT_KEPT or _IDENTITY_COLLISIONS or _CROSS_MEETING_DUPS:
        filled_total = sum(_MERGE_FILLED.values())
        print(f"\n  ⚠ 같은 회의의 중복 입력을 열 단위로 합침 — 빈 칸 채움 "
              f"{filled_total:,}건({len(_MERGE_FILLED)}열) · available→결정 "
              f"{len(_MERGE_PROMOTED)}건 · 먼저 온 값 유지 {len(_FIELD_CONFLICTS)}건 · "
              f"일과 월만 다른 날짜는 글 쪽 {len(_DATE_TEXT_KEPT)}건 · "
              f"다른 문서라 합치지 않음 {len(_IDENTITY_COLLISIONS)}건 · "
              f"회의가 다른 중복 {len(_CROSS_MEETING_DUPS)}건 (기록됨)")
        ranked = sorted(_MERGE_FILLED.items(), key=lambda kv: -kv[1])
        for column, count in ranked[:5]:
            print(f"      채움 {column}: {count:,}")
    else:
        ranked = []
        print("\n  같은 회의로 두 번 이상 들어온 입력 없음 — 합칠 것이 없었다.")
    report = ["# 같은 회의로 두 번 이상 들어온 입력을 열 단위로 합친 기록.",
              "# 아래 여섯 절이 모두 비어 있으면 합칠 것이 없었다는 뜻이고,",
              "# 검사를 건너뛰었다는 뜻이 아니다.",
              "", "# 빈 칸 채움 (열\t건수)"]
    report += [f"{c}\t{n}" for c, n in ranked]
    report += ["", "# TDoc Status available→결정 (파일\tTDoc\t변경)"] + _MERGE_PROMOTED
    report += ["", "# 둘 다 실질값인데 달라 먼저 온 값을 남김 "
                   "(파일\tTDoc\t열\t남김\t버림, 남김 · 버림은 JSON 문자열)"] + _FIELD_CONFLICTS
    report += ["", "# 날짜 값과 날짜 글이 일과 월만 달라 글 쪽을 남김 "
                   "(파일\tTDoc\t열\t남김\t버림, 남김 · 버림은 JSON 문자열)"] + _DATE_TEXT_KEPT
    report += ["", "# 제목 · 제출처 · 연락처 번호가 모두 달라 합치지 않고 먼저 온 행을 남김 "
                   "(파일\tTDoc\t남김 제목\t버림 제목, JSON 문자열)"] + _IDENTITY_COLLISIONS
    report += ["", "# 회의가 다른데 tdocNumber 가 겹침 "
                   "(파일\tTDoc\t이 회의\t먼저 온 회의)"] + _CROSS_MEETING_DUPS
    if _UNREBUILT:
        report += ["", "# 합쳤으나 인스턴스를 다시 짓지 못함 (TDoc\t회의)"] + _UNREBUILT
    prepared = {"duplicate_input_merge.txt": "\n".join(report) + "\n"}

    if DATE_SWAP_NOTES:
        print(f"\n  ⚠ 일과 월이 뒤바뀐 날짜 열 {len(DATE_SWAP_NOTES)}개를 바로잡음:")
        for line in DATE_SWAP_NOTES:
            print(f"      {line}")
        prepared["swapped_date_columns.txt"] = "\n".join(DATE_SWAP_NOTES) + "\n"
    else:
        prepared["swapped_date_columns.txt"] = None

    if SKIPPED_NON_TDOC_FILES:
        print(f"\n  ⚠ skip 한 입력 파일 {len(SKIPPED_NON_TDOC_FILES)}건(사유별 기록):")
        for line in SKIPPED_NON_TDOC_FILES:
            print(f"      {line}")
        prepared["skipped_non_tdoc_files.txt"] = "\n".join(SKIPPED_NON_TDOC_FILES) + "\n"
    else:
        # 지난 실행의 기록이 남으면 이번에 건너뛴 것처럼 읽힌다.
        prepared["skipped_non_tdoc_files.txt"] = None

    supplements = supplement_instances(PROJECT_ROOT, 'RAN5', all_instances,
        reference_graphs(OUTPUT_DIR), {extract_meeting_from_filename(p.name) for p in files} - {None})
    all_instances.extend(supplements)
    total_stats['CR'] += len(supplements)
    print(f"  원문 표지·보고서로 확인한 선택회의 CR 보완: {len(supplements)}개")
    from tdoc_source_identity_corrections import overlay_identity_corrections
    corrections = overlay_identity_corrections(PROJECT_ROOT, 'RAN5', all_instances,
        reference_graphs(OUTPUT_DIR), {extract_meeting_from_filename(p.name) for p in files} - {None})
    print(f"  원문 표지·보고서 신원 정렬: {len(corrections)}개 필드")
    from tdoc_source_classification import apply_source_classifications
    source_references = reference_graphs(OUTPUT_DIR)
    apply_source_classifications(PROJECT_ROOT, 'RAN5', all_instances, source_references,
        {m['tdoc:meetingNumber'] for m in source_references['meetings']})

    # 부재 표기는 신원이 아니다 — 짝을 찾아 버리면 거짓 군집이 되므로 내보내기 전에 뺀다
    from tdoc_revision_evidence import EVIDENCE_FILE, qualify_revisions, write_evidence
    revision_records = qualify_revisions(PROJECT_ROOT, 'RAN5', all_instances)
    drop_placeholder_references(all_instances)

    output = canonical_document({
        **CONTEXT,
        "@graph": all_instances
    }, wg='RAN5')
    # 직렬화 오류를 확인한 뒤 Contact와 revision 증거를 별도 폴더에서 준비합니다.
    json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False)
    with tempfile.TemporaryDirectory(prefix='.tdoc-prepare-', dir=OUTPUT_DIR) as tmp:
        staged = Path(tmp)
        for name in ("contacts.jsonld", EVIDENCE_FILE):
            path = OUTPUT_DIR / name
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f"Tdoc 출력은 일반 파일이어야 합니다: {path}")
            if path.exists():
                shutil.copy2(path, staged / name)
        scope_contacts(output["@graph"], staged / "contacts.jsonld", staged / CONTACT_SCOPE_REPORT)
        write_evidence(PROJECT_ROOT, 'RAN5', revision_records, staged)
        for path in staged.iterdir():
            prepared[path.name] = path.read_text(encoding='utf-8')
        prepared["tdocs.jsonld"] = json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False)
        publish_text_set((OUTPUT_DIR / name, text) for name, text in prepared.items())

    output_path = OUTPUT_DIR / "tdocs.jsonld"

    # 요약
    print("\n" + "=" * 60)
    print("RAN5 Phase-1 Tdoc/CR/LS 인스턴스 생성 완료")
    print("=" * 60)

    total = sum(total_stats.values())
    print("\n생성 결과:")
    print(f"  Tdoc (일반): {total_stats['Tdoc']:>8,}개")
    print(f"  CR:          {total_stats['CR']:>8,}개")
    print(f"  LS:          {total_stats['LS']:>8,}개")
    print(f"  {'─' * 22}")
    print(f"  총계:        {total:>8,}개")
    print(f"\n  tdocNumber 중복 제거: {total_dups:,}건")
    print(f"\n출력 파일: {output_path}")
    print(f"파일 크기: {output_path.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
