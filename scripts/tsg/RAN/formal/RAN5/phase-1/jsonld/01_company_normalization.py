#!/usr/bin/env python3
"""
RAN5 Phase-1: Company 정규화 파이프라인

Spec 기반: docs/tsg/RAN/formal/RAN5/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §9
내장 별칭으로 RAN5 결과를 만들고, 기존 RAN1 별칭이 있으면 보조 맵으로 사용한다.

5단계 파이프라인:
1. 괄호 내 쉼표 보호
2. 역할 분리
3. 고유 회사명 추출
4. 정규화 (내장 별칭 + 선택적 RAN1 보조 맵 + RAN5 신규)
5. RAN5/company_aliases.json 저장

입력: ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/*.xlsx · *.xlsm
출력: ontology/intermediate/tsg/RAN/formal/RAN5/phase-1/company_aliases.json
      ontology/intermediate/tsg/RAN/formal/RAN5/phase-1/company_aliases_significant.json
      ontology/intermediate/tsg/RAN/formal/RAN5/phase-1/company_raw.json (원본 회사명 빈도, 확인용)
"""

import pandas as pd
from pathlib import Path
from collections import Counter
import json
import re
import argparse
from typing import List, Tuple, Dict

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN5" / "TDoc_List"
INTERMEDIATE_DIR = PROJECT_ROOT / "ontology" / "intermediate" / "tsg" / "RAN" / "formal"

# RAN1 company aliases (base)
RAN1_ALIASES_PATH = INTERMEDIATE_DIR / "RAN1/phase-1/company_aliases_significant.json"

# .xlsm 파일 컬럼명 정규화 맵
COLUMN_NAME_MAP = {
    "TDoc #": "TDoc",
    "Agenda item #": "Agenda item",
    "Spec #": "Spec",
    "CR #": "CR",
    "CR revision #": "CR revision",
}

# 41-col 파일 전용 컬럼명 매핑
COLUMN_NAME_MAP_41 = {
    "Tdoc": "TDoc",
    "Doc-type": "Type",
    "Decision": "TDoc Status",
    "Doc-for": "For",
    "Replaces": "Is revision of",
    "Replaced-by": "Revised to",
    "CRnbr": "CR",
    "CRrev": "CR revision",
    "CRcat": "CR category",
    "CRpack": "TSG CR Pack",
    "WorkItem": "Related WIs",
    "ReplyTo": "Reply to",
    "ReplyIn": "Reply in",
    "ContactID": "Contact ID",
    "ReservationDate": "Reservation date",
    "Agenda": "Agenda item",
    "originalLS": "Original LS",
    "Version-Current": "Version",
}

# 3GU 포맷 파일 전용 컬럼명 매핑
COLUMN_NAME_MAP_3GU = {
    "Tdoc": "TDoc",
    "Rel": "Release",
    "Specification": "Spec",
    "LS_To": "To",
    "LS_Cc": "Cc",
}


# ============================================================
# Step 1: 괄호 내 쉼표 보호
# ============================================================

import sys
sys.path.insert(0, str(PROJECT_ROOT / 'scripts/common'))
from common.atomic_io import publish_json_set  # noqa: E402

# TDoc_List 의 열 결속 규칙은 이 폴더의 `tdoc_list_binding.py` 한 자리에만 둔다.
# 같은 파일을 읽는 자리가 셋(01·02·03)인데 규칙을 세 벌 두면 한쪽만 고쳐진 채 갈라진다.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tdoc_list_binding import drop_surplus_body_column  # noqa: E402
from submitter_roles import ROLE_WORD, unwrap_roles  # noqa: E402


def protect_parentheses(text: str) -> str:
    """괄호 안의 쉼표를 임시 문자로 대체"""
    result = []
    depth = 0
    for char in text:
        if char == '(':
            depth += 1
            result.append(char)
        elif char == ')':
            depth = max(0, depth - 1)
            result.append(char)
        elif char == ',' and depth > 0:
            result.append('\x00')
        else:
            result.append(char)
    return ''.join(result)


def restore_commas(text: str) -> str:
    """임시 문자를 쉼표로 복원"""
    return text.replace('\x00', ',')


# ============================================================
# Step 2: 역할 분리
# ============================================================

# 역할 표기(`Moderator (Samsung)` · `Huawei (Rapporteur)` · `Ericsson - moderator` ·
# `Moderators (ZTE, Apple)` 등)를 벗기는 문법은 03 단계와 함께 쓰도록 submitter_roles.py 에 둔다.
# split_companies 가 조각마다 unwrap_roles 를 부른다.


# ============================================================
# Step 3: 고유 회사명 추출
# ============================================================

def split_companies(source: str) -> List[str]:
    """Source를 개별 회사로 분리"""
    if pd.isna(source):
        return []

    source = str(source).strip()
    if not source:
        return []

    protected = protect_parentheses(source)
    parts = protected.split(',')

    companies = []
    for part in parts:
        company = restore_commas(part.strip())
        if company:
            # 역할 분리: 역할만 있는 조각은 사라지고, 괄호 안 회사가 여럿이면 여럿이 된다.
            companies.extend(unwrap_roles(company))

    return companies


def normalize_column_names(df: pd.DataFrame, filename: str) -> pd.DataFrame:
    """Spec Step 7 §2.1 · §2.2: 파일 스키마 유형별 컬럼명 정규화

    스키마 유형:
    - 3GU 파일 (파일명에 "3GU_format" 포함): COLUMN_NAME_MAP_3GU 적용
    - 41-col 파일: COLUMN_NAME_MAP_41 적용
    - 36-col 파일: 표준 컬럼 + UICC/ME/RAN/CN/Clauses Affected (추가 매핑 불필요)
    - 31-col 파일: 표준 컬럼 (기본 COLUMN_NAME_MAP만 적용)
    """
    # 3GU 포맷 파일 감지
    if "3GU_format" in filename:
        df = df.rename(columns=COLUMN_NAME_MAP_3GU)
        return df

    ncols = len(df.columns)

    if ncols >= 39:
        # 41-col 스키마 (약간의 여유 포함)
        df = df.rename(columns=COLUMN_NAME_MAP_41)
    else:
        # 31-col, 36-col: 기본 .xlsm 매핑만 적용
        df = df.rename(columns=COLUMN_NAME_MAP)

    return df


def load_all_companies(input_dir: Path) -> Tuple[List[str], Counter]:
    """모든 RAN5 파일에서 회사명 추출"""
    files = sorted(
        f for f in input_dir.iterdir()
        if f.suffix.lower() in ('.xlsx', '.xlsm') and '.bak' not in f.name
        and not f.name.endswith('.bak')
    )
    if not files:
        raise SystemExit(
            f"입력 파일 0건: {input_dir}\n"
            "빈 목록으로 계속하면 빈 결과가 정상 결과처럼 저장되므로 여기서 멈춘다(종료 코드 1).\n"
            "입력 디렉토리가 옮겨졌는지, 확장자 필터가 실제 파일과 맞는지 먼저 확인할 것.")
    print(f"파일 수: {len(files)}")

    all_companies = []

    for f in files:
        try:
            df = pd.read_excel(f, engine='openpyxl', dtype=object)
            df = normalize_column_names(df, f.name)
            # phase-1 README 「입력 데이터」: 비표준 파일 스킵 (<10컬럼)
            if len(df.columns) < 10:
                print(f"  스킵: {f.name} ({len(df.columns)}컬럼 < 10)")
                continue
        except Exception as e:
            # 건너뛰면 그 회의의 회사명이 별칭 사전에서 소리 없이 빠진다.
            raise SystemExit(f"{f.name} 로드 실패: {e}") from e

        df = drop_surplus_body_column(df, f)
        if 'Source' in df.columns:
            for source in df['Source'].dropna():
                companies = split_companies(source)
                all_companies.extend(companies)

    company_counts = Counter(all_companies)
    unique_companies = list(company_counts.keys())

    print(f"총 Source 레코드: {len(all_companies):,}건")
    print(f"고유 회사명: {len(unique_companies):,}개")

    return unique_companies, company_counts


# ============================================================
# Step 4: 정규화 규칙 (RAN1 base 재사용 + RAN5 신규)
# ============================================================

# RAN1의 KNOWN_ALIASES를 그대로 포함 (phase-1 step1_ontology.md Stage 1-2 별칭 정규화: 동일한 3GPP 참여사)
# RAN5는 Testing WG이므로 Rohde & Schwarz, Keysight 등 계측기 업체가 주요 참여사
KNOWN_ALIASES = {
    "Rohde & Schwarz": ["Rohde & Schwarz", "ROHDE & SCHWARZ", "R&S", "Rohde&Schwarz",
                         "Rohde & Schwarz GmbH & Co. KG", "Rohde & Schwarz GmbH",
                         "ROHDE&SCHWARZ"],
    "Keysight": ["Keysight", "Keysight Technologies", "Keysight Technologies UK Ltd",
                  "Keysight Technologies Inc", "KEYSIGHT", "Keysight Technologies, Inc."],
    "Samsung": ["Samsung", "Samsung Electronics", "SEC", "BEIJING SAMSUNG TELECOM R&D",
                "Samsung R&D Institute UK", "Samsung R&D Institute China - Beijing",
                "Samsung R&D Institute India - Bangalore", "Samsung R&D UK",
                "Samsung Research America", "Samsung R&D Institute China"],
    "Huawei": ["Huawei", "HW", "Huawei Technologies", "Huawei Technologies Co.", "Huawei Technologies Co. Ltd",
               "HUAWEI", "Huawei (editor)", "Huawei (Editor)", "Huawei Device", "Huawei Device Co.",
               "Huawei Technologies Co. Ltd."],
    "ZTE": ["ZTE", "ZTE Corporation", "ZTE Wistron", "ZTE Corp", "ZTE Microelectronics",
            "ZTE microelectronics", "ZTE MicroElectronics"],
    "Nokia": ["Nokia", "Nokia Networks", "Nokia Bell Labs", "Nokia Shanghai Bell",
              "Alcatel-Lucent Shanghai Bell", "Alcatel-Lucent", "Nokia Corporation", "NOKIA",
              "Nokia USA", "Nokia Solutions and Networks", "Alcatel-lucent Shanghai Bell",
              "Nokia Shanghai  Bell"],
    "Ericsson": ["Ericsson", "Ericsson LM", "Ericsson GmbH", "Ericsson (China)", "Ericsson Inc",
                 "ERICSSON", "Ericsson Hungary Ltd", "Nanjing Ericsson Panda Com Ltd",
                 "Ericsson Inc.", "ericsson"],
    "Qualcomm": ["Qualcomm Incorporated", "Qualcomm", "Qualcomm Inc.", "Qualcomm Technologies",
                 "Qualcomm Inc", "Qualcomm Austria RFFE GmbH", "QUALCOMM Incorporated",
                 "Qualcomm incorporated"],
    "Intel": ["Intel Corporation", "Intel", "Intel Corp", "Intel Corporation (UK) Ltd",
              "Intel Deutschland GmbH"],
    "Apple": ["Apple", "Apple Inc.", "Apple (UK) Limited", "Apple Inc", "Apple Switzerland AG",
              "Apple Computer Trading Co. Ltd", "APPLE"],
    "LG Electronics": ["LG Electronics", "LGE", "LG", "LG Innotek", "LG Electronics Inc",
                       "LG Display", "LG Uplus"],
    "NTT DOCOMO": ["NTT DOCOMO", "NTT DOCOMO, INC.", "NTT DOCOMO INC.", "DOCOMO",
                   "NTT DOCOMO, INC", "NTT DOCOMO INC", "NTT DOCOMO Inc", "NTT DOCOMO. INC",
                   "NTT DOCOMO. Inc", "NTT Docomo"],
    "vivo": ["vivo", "Vivo", "VIVO", "vivo Mobile Communication", "vivo Communication Technology",
             "vivo Mobile Communication Co."],
    "OPPO": ["OPPO", "Oppo", "OPPO Electronics", "OPPO Research Institute"],
    "MediaTek": ["MediaTek Inc.", "MediaTek", "Mediatek Inc.", "MTK", "MediaTek Inc",
                 "Mediatek Inc", "MediaTeK", "Mediatek", "MediaTek Korea Inc", "MediaTek Korea Inc.",
                 "MediaTek. Inc", "MediaTek. INC", "MediaTek (Chengdu) Inc", "MediaTek (Chengdu) Inc.",
                 "MediaTek Beijing Inc", "MediaTek Beijing Inc.", "MediaTek inc", "MediaTek inc.",
                 "Mediatek India Technology Pvt", "Mediatek India Technology Pvt.",
                 "nnMediaTek Inc", "nnMediaTek Inc."],
    "Sony": ["Sony", "Sony Corporation", "Sony Mobile Communications", "SONY", "Sony Group Corporation"],
    "Sharp": ["Sharp", "Sharp Corporation", "SHARP"],
    "Lenovo": ["Lenovo", "Lenovo Group", "Motorola Mobility", "Motorola", "Lenovo (Beijing) Ltd",
               "Motorola Mobility Germany GmbH", "MOTOROLA MOBILITY LLC", "Lenovo Group Limited"],
    "Xiaomi": ["Xiaomi", "Xiaomi Communications", "Xiaomi Inc", "XIAOMI", "Xiaomi Technology"],
    "InterDigital": ["InterDigital", "InterDigital, Inc.", "InterDigital Inc.", "InterDigital Inc",
                     "InterDigital, Inc", "InterDigital Communications", "INTERDIGITAL COMMUNICATIONS",
                     "Interdigital Asia LLC"],
    "CATT": ["CATT", "CATT/CATR", "CATR"],
    "CMCC": ["CMCC", "China Mobile", "China Mobile Communications", "China Mobile Com. Corporation"],
    "HiSilicon": ["HiSilicon", "HiSilicon Technologies", "Hisilicon", "HISILICON"],
    "Spreadtrum": ["Spreadtrum Communications", "Spreadtrum", "UNISOC", "Sanechips", "Sanechip", "SaneChip"],
    "NEC": ["NEC", "NEC Corporation", "NEC Corp"],
    "Panasonic": ["Panasonic", "Panasonic Corporation", "Panasonic Mobile Communications",
                  "PANASONIC", "Panasonic Holdings"],
    "Broadcom": ["Broadcom", "Broadcom Inc.", "Broadcom Limited", "BROADCOM LIMITED"],
    "Cisco": ["Cisco", "Cisco Systems", "CISCO"],
    "BlackBerry": ["BlackBerry", "Blackberry", "Research In Motion", "BLACKBERRY", "Blackberry QNX"],
    "ASUS": ["ASUSTEK", "ASUSTeK", "ASUSTek", "ASUS", "ASUSTEK COMPUTER (SHANGHAI)"],
    "China Telecom": ["China Telecom", "China Telecom Corporation Ltd", "China Telecom Corp"],
    "China Unicom": ["China Unicom", "China Unicom Ltd"],
    "China Broadnet": ["China Broadnet", "China broadnet"],
    "CAICT": ["CAICT", "CAICT.", "China Academy of Information and Communications Technology"],
    "Datang": ["Datang", "Datang Mobile", "Datang Wireless"],
    "TD Tech": ["TD Tech", "TD Tech Ltd", "Chengdu TD Tech", "Chengdu TD TECH"],
    "FiberHome": ["FiberHome", "Fiberhome", "FiberHome Technologies"],
    "Potevio": ["Potevio", "Potevio Comm"],
    "Coolpad": ["Coolpad", "Coolpad Group"],
    "TCL": ["TCL", "TCL Communication", "TCL Communication Ltd"],
    "Honor": ["HONOR", "Honor", "Honor Device"],
    "FUTUREWEI": ["FUTUREWEI", "Futurewei", "Futurewei Technologies"],
    "AT&T": ["AT&T", "AT & T", "AT&T Inc"],
    "Verizon": ["Verizon", "Verizon Wireless", "Verizon Communications"],
    "T-Mobile": ["T-Mobile", "T-Mobile US", "T-Mobile USA", "T-Mobile USA Inc"],
    "Orange": ["Orange", "France Telecom", "Orange S.A."],
    "Deutsche Telekom": ["Deutsche Telekom", "DT", "Deutsche Telekom AG"],
    "SK Telecom": ["SK Telecom", "SKT", "SK telecom"],
    "KT": ["KT", "KT Corporation", "Korea Telecom", "KT Corp", "KT corp"],
    "KDDI": ["KDDI", "KDDI Corporation"],
    "SoftBank": ["SoftBank", "Softbank", "SoftBank Corp"],
    "Vodafone": ["Vodafone", "VODAFONE", "Vodafone Group Plc", "VODAFONE Group Plc"],
    "Telefonica": ["Telefonica", "Telefónica", "Telefonica S.A."],
    "Telecom Italia": ["Telecom Italia", "TELECOM ITALIA", "TIM"],
    "Dish Network": ["Dish Network", "DISH Network", "Dish network", "Dish", "DISH"],
    "FirstNet": ["FirstNet", "Firstnet"],
    "Telus": ["Telus", "TELUS"],
    "Rakuten": ["Rakuten", "Rakuten Mobile", "Rakuten Mobile Inc"],
    "ETSI": ["ETSI", "ETSI MCC", "MCC", "ETSI (MCC)"],
    "3GPP": ["3GPP", "3GPP MCC"],
    "ITU": ["ITU", "ITU-R", "ITU-T"],
    "ETRI": ["ETRI", "Electronics and Telecommunications Research Institute"],
    "NIST": ["NIST", "National Institute of Standards and Technology"],
    "CEWiT": ["CEWiT", "CEWIT", "CeWiT", "CeWIT", "CeWit"],
    "CableLabs": ["CableLabs", "Cablelabs", "Cable Television Laboratories"],
    "BUPT": ["Beijing University of Posts and Telecommunications (BUPT)", "BUPT",
             "Beijing University of Posts and Telecommunications"],
    "National Instruments": ["National Instruments", "National instruments", "National Instruments Corp",
                            "NI", "National Instruments Corporation"],
    "Google": ["Google", "Google Inc", "Google LLC", "Google Korea LLC", "GOOGLE"],
    "Amazon": ["Amazon", "Amazon Web Services", "AWS", "Amazon.com"],
    "Microsoft": ["Microsoft", "Microsoft Corporation"],
    "Fujitsu": ["Fujitsu", "Fujitsu Limited", "FUJITSU"],
    "Mitsubishi": ["Mitsubishi Electric", "Mitsubishi Electric Corp", "MITSUBISHI ELECTRIC"],
    "Hitachi": ["Hitachi", "Hitachi Ltd."],
    "Toshiba": ["Toshiba", "Toshiba Corporation"],
    "Convida Wireless": ["Convida Wireless", "Convida wireless", "Convida Wireless LLC"],
    "Thales": ["THALES", "Thales", "Thales Group"],
    "ASTRI": ["ASTRI", "Astri", "Hong Kong Applied Science and Technology Research Institute"],
    "WILUS": ["WILUS", "WiLUS", "WILUS Inc", "Wilus Inc"],
    "AccelerComm": ["AccelerComm", "Accelercomm", "AccelerComm Ltd"],
    "NYU Wireless": ["NYU WIRELESS", "NYU Wireless", "New York University"],
}

# 문제가 있는 값 (분리 오류로 생긴 것)
INVALID_COMPANIES = {
    "INC.", "Inc.", "inc.", "Inc", "INC",
    "Ltd.", "Ltd", "LTD", "LTD.", "ltd",
    "Co.", "Co", "CO.", "co",
    "Corp.", "Corp", "Corporation", "CORP",
    "GmbH", "AG", "S.A.", "B.V.", "N.V.",
    "LLC", "L.L.C.", "llc",
    "Group", "Holdings", "Holding",
    "Pvt", "Pvt.", "Private",
    "Plc", "PLC", "plc",
    # Working Group (회사가 아님)
    "RAN1", "RAN2", "RAN3", "RAN4", "RAN5", "RAN",
    "SA", "SA1", "SA2", "SA3", "SA4", "SA5", "SA6",
    "CT", "CT1", "CT3", "CT4", "CT6",
    "TSG RAN", "TSG SA", "TSG CT",
    # 역할
    "RAN1 Chair", "RAN5 Chair", "RAN5 chair", "RAN5 Chairman",
    "Chair", "Chairman", "Vice Chair", "Vice Chairman",
    "Rapporteur", "rapporteur", "Moderator", "moderator",
    "WI rapporteur", "WI Rapporteur", "SI rapporteur", "SI Rapporteur",
    "SWI rapporteur", "SWI Rapporteur", "Editor", "editor",
    # 기타 무효 값
    "etc", "etc.", "and others", "TBD", "N/A", "NA", "Unknown",
}


def normalize_company_name(name: str) -> str:
    """회사명 정규화"""
    name = name.strip()
    name = re.sub(r'\s+', ' ', name)
    name = name.rstrip('. ')
    return name


# 부정 목록은 원문 표기로 적혀 있고 조회는 정규화된 이름으로 한다. 끝점을 떼는
# 정규화 탓에 점 없는 쌍둥이가 없는 항목은 조회 이름과 영영 만나지 못한다.
# 목록도 같은 정규화를 거쳐 둔다.
INVALID_COMPANIES_NORMALIZED = {normalize_company_name(inv) for inv in INVALID_COMPANIES}

# KNOWN_ALIASES 에 적힌 별칭은 대표명이 이미 정해진 이름이다. is_valid_company 의 길이·역할어
# 거르기는 쉼표 분리에서 생긴 잡음을 거르려는 것인데, 선언된 별칭(HW · LG · DT · NI ·
# 'Huawei (editor)' 등)까지 거르면 그 이름은 대표명에 묶이지 못한다. 그러면 03 단계가
# 원문 그대로 회사 id 를 만들고, 그 id 에는 Company 노드가 없다. 조회와 같은 정규화를 거쳐
# 소문자로 들고 있는다.
DECLARED_ALIASES_LOWER = {normalize_company_name(alias).lower()
                          for aliases in KNOWN_ALIASES.values() for alias in aliases}


def is_valid_company(name: str) -> bool:
    """유효한 회사명인지 확인"""
    name = normalize_company_name(name)

    if not name:
        return False

    if name in INVALID_COMPANIES_NORMALIZED:
        return False

    name_lower = name.lower()
    if any(inv.lower() == name_lower for inv in INVALID_COMPANIES_NORMALIZED):
        return False

    # 선언된 별칭은 아래 길이·역할어 거르기보다 먼저 통과시킨다(DECLARED_ALIASES_LOWER 참고).
    if name_lower in DECLARED_ALIASES_LOWER:
        return True

    if len(name) <= 2:
        return False

    # 역할 낱말이 남은 값은 역할 문법이 벗기지 못한 표기다(submitter_roles.ROLE_WORD).
    if ROLE_WORD.search(name):
        return False

    return True


# Case-insensitive dedup cache
_canonical_cache: Dict[str, str] = {}


def find_canonical_name(name: str, ran1_reverse_map: Dict[str, str]) -> str:
    """정규화된 대표 이름 찾기.

    우선순위: KNOWN_ALIASES > RAN1 base > case-insensitive cache
    """
    name = normalize_company_name(name)

    # 1. KNOWN_ALIASES에서 검색
    for canonical, aliases in KNOWN_ALIASES.items():
        if name in aliases:
            return canonical
        for alias in aliases:
            # name 은 이미 normalize_company_name 을 거쳤다. 별칭도 같은 정규화를 거쳐 비교해야
            # 끝 마침표·겹공백이 있는 선언 별칭('vivo Mobile Communication Co.' 등)이 대표명에 묶인다.
            if name.lower() == normalize_company_name(alias).lower():
                return canonical

    # 2. RAN1 base에서 검색
    name_lower = name.lower()
    if name_lower in ran1_reverse_map:
        return ran1_reverse_map[name_lower]

    # 3. Case-insensitive cache로 중복 방지
    if name_lower in _canonical_cache:
        return _canonical_cache[name_lower]
    _canonical_cache[name_lower] = name
    return name


def load_ran1_aliases() -> Dict[str, str]:
    """RAN1 company_aliases_significant.json에서 reverse map 생성"""
    reverse_map = {}
    if RAN1_ALIASES_PATH.exists():
        with open(RAN1_ALIASES_PATH, 'r', encoding='utf-8') as f:
            aliases = json.load(f)
        for canonical, data in aliases.items():
            for alias in data.get("aliases", []):
                reverse_map[alias.lower()] = canonical
            reverse_map[canonical.lower()] = canonical
        print(f"RAN1 base 로드: {len(aliases)}개 대표 회사, {len(reverse_map)}개 별칭")
    else:
        print(f"RAN1 보조 별칭 없음: 내장 별칭으로 진행합니다 ({RAN1_ALIASES_PATH})")
    return reverse_map


# ============================================================
# Step 5: 결과 저장
# ============================================================

def build_company_aliases(companies: List[str], counts: Counter,
                          ran1_reverse_map: Dict[str, str]) -> Dict[str, Dict]:
    """회사 별칭 사전 생성"""
    canonical_mapping = {}

    for company in companies:
        if not is_valid_company(company):
            continue
        normalized = normalize_company_name(company)
        canonical = find_canonical_name(normalized, ran1_reverse_map)
        canonical_mapping[company] = canonical

    # 대표명별로 그룹화
    aliases_dict = {}
    for original, canonical in canonical_mapping.items():
        if canonical not in aliases_dict:
            aliases_dict[canonical] = {"aliases": set()}
        aliases_dict[canonical]["aliases"].add(original)

    # set -> sorted list
    for canonical in aliases_dict:
        aliases_dict[canonical]["aliases"] = sorted(aliases_dict[canonical]["aliases"])

    return aliases_dict


def merge_uri_colliding_canonicals(aliases_dict: Dict, counts: Counter) -> Dict:
    """기존 호출을 유지하며 서로 다른 원문 대표명을 보존한다.

    참조 생성 코드와 사용 코드가 가역 인코딩을 함께 사용하므로 표면 기호가 다른 이름을
    같은 슬러그라는 이유로 합치지 않는다. 선언된 별칭 정규화는 앞 단계에서 적용한다.
    """
    return aliases_dict


def positive_company_count(value):
    """회사별 최소 기고 수는 1 이상의 정수로 받는다."""
    if isinstance(value, bool) or not re.fullmatch(r"[1-9][0-9]*", str(value)):
        raise argparse.ArgumentTypeError("최소 기고 수는 1 이상의 정수여야 합니다")
    return int(value)



def save_results(aliases_dict: Dict, counts: Counter, min_company_tdocs: int = 10):
    """전체 별칭과 선택한 최소 기고 수를 충족하는 회사 목록을 저장한다."""
    min_company_tdocs = positive_company_count(min_company_tdocs)
    (INTERMEDIATE_DIR / "RAN5" / "phase-1").mkdir(parents=True, exist_ok=True)

    # 1. 전체 사전
    sorted_aliases = dict(sorted(
        aliases_dict.items(),
        key=lambda x: len(x[1]["aliases"]),
        reverse=True
    ))

    output_path = INTERMEDIATE_DIR / "RAN5/phase-1/company_aliases.json"

    # 2. Significant — 빈도 계산 시 aliases 합산. 후속 노드와 간선은 같은 사전을 쓴다.
    significant = {}
    for canonical, data in sorted_aliases.items():
        total_count = sum(counts.get(alias, 0) for alias in data["aliases"])
        if total_count >= min_company_tdocs:
            significant[canonical] = data

    sig_output_path = INTERMEDIATE_DIR / "RAN5/phase-1/company_aliases_significant.json"

    # 3. 원본 회사 목록 (디버깅용)
    raw_output_path = INTERMEDIATE_DIR / "RAN5/phase-1/company_raw.json"
    raw_data = {
        "total_unique": len(counts),
        "by_frequency": [
            {"name": name, "count": count}
            for name, count in counts.most_common()
        ]
    }
    publish_json_set([(output_path, sorted_aliases), (sig_output_path, significant),
                      (raw_output_path, raw_data)])
    print(f"\n전체 사전 저장: {output_path}")
    print(f"  - 대표 회사 수: {len(sorted_aliases)}")
    print(f"Significant 사전 저장: {sig_output_path}")
    print(f"  - Significant 회사 수: {len(significant)} ({min_company_tdocs}건 이상)")
    print(f"원본 데이터 저장: {raw_output_path}")

    return significant


def print_summary(aliases_dict: Dict):
    """결과 요약 출력"""
    print("\n" + "=" * 60)
    print("정규화 결과 요약")
    print("=" * 60)

    sorted_items = sorted(
        aliases_dict.items(),
        key=lambda x: len(x[1]["aliases"]),
        reverse=True
    )

    print("\n상위 30개 회사 (aliases 수 기준):")
    for i, (canonical, data) in enumerate(sorted_items[:30], 1):
        alias_count = len(data["aliases"])
        print(f"  {i:2}. {canonical:30} - {alias_count} aliases")

    total_aliases = sum(len(d["aliases"]) for d in aliases_dict.values())
    print("\n통계:")
    print(f"  - 정규화 전 고유 회사: {total_aliases:,}개")
    print(f"  - 정규화 후 대표 회사: {len(aliases_dict):,}개")
    if total_aliases > 0:
        print(f"  - 압축률: {(1 - len(aliases_dict)/total_aliases)*100:.1f}%")


def main(argv=None):
    parser = argparse.ArgumentParser(description="RAN5 회사 별칭과 Company 적재 대상을 생성합니다")
    parser.add_argument("--min-company-tdocs", type=positive_company_count, default=10,
                        help="Company 노드 생성에 필요한 회사별 최소 기고 수 (기본: 10, 소량 검증: 1)")
    args = parser.parse_args(argv)
    print("=" * 60)
    print("RAN5 Phase-1: Company 정규화")
    print("=" * 60)

    # RAN1 base 로드
    print("\n[1/5] RAN1 base 로드...")
    ran1_reverse_map = load_ran1_aliases()

    # 회사명 추출
    print("\n[2/5] RAN5 회사명 추출...")
    unique_companies, counts = load_all_companies(INPUT_DIR)

    # 정규화 적용
    print("\n[3/5] 정규화 적용...")
    aliases_dict = build_company_aliases(unique_companies, counts, ran1_reverse_map)
    aliases_dict = merge_uri_colliding_canonicals(aliases_dict, counts)

    # 결과 저장
    print("\n[4/5] 결과 저장...")
    significant = save_results(aliases_dict, counts, args.min_company_tdocs)

    # 요약
    print_summary(aliases_dict)

    # RAN1 대비 신규 회사 분석
    print("\n[5/5] RAN1 대비 신규 회사 분석...")
    ran1_companies = set()
    if RAN1_ALIASES_PATH.exists():
        with open(RAN1_ALIASES_PATH, 'r', encoding='utf-8') as f:
            ran1_data = json.load(f)
        ran1_companies = set(ran1_data.keys())

    new_companies = set(significant.keys()) - ran1_companies
    shared_companies = set(significant.keys()) & ran1_companies
    print(f"  - RAN1 공유 회사: {len(shared_companies)}개")
    print(f"  - RAN5 신규 회사 (significant): {len(new_companies)}개")
    if new_companies:
        for c in sorted(new_companies)[:20]:
            print(f"    + {c}")

    print("\n" + "=" * 60)
    print("RAN5 Phase-1 Company 정규화 완료!")
    print("=" * 60)


if __name__ == "__main__":
    main()
