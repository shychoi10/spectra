#!/usr/bin/env python3
"""
01_company_normalization.py — RAN2 Phase-1 Company 정규화 파이프라인

Spec: docs/tsg/RAN/formal/RAN2/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md §9
Ontology: Company 별칭과 submittedBy 참조의 회사 식별자.
Cycle: TDoc List Source 추출 → 정규화 → 회사 카탈로그 게시.
배경: 모든 입력의 Source 열을 확인한 뒤 유효한 별칭 사전을 생성한다.
사용: python3 01_company_normalization.py --min-company-tdocs 1
LLM 호출: 없음.
내장 회사 별칭으로 RAN2 결과를 생성하고, 존재하는 RAN1 별칭을 보조 자료로 사용한다.

5단계 파이프라인:
1. 괄호 내 쉼표 보호
2. 역할 분리
3. 고유 회사명 추출
4. 정규화 (RAN1 base + RAN2 신규)
5. RAN2/company_aliases.json 저장

입력: ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/*.xlsx · *.xlsm
출력: ontology/intermediate/tsg/RAN/formal/RAN2/phase-1/company_aliases.json
      ontology/intermediate/tsg/RAN/formal/RAN2/phase-1/company_aliases_significant.json
      ontology/intermediate/tsg/RAN/formal/RAN2/phase-1/company_raw.json (원본 회사명 빈도, 확인용)
"""

import argparse
import pandas as pd
from pathlib import Path
from collections import Counter
import json
import re
from typing import List, Tuple, Dict

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN2" / "TDoc_List"
INTERMEDIATE_DIR = PROJECT_ROOT / "ontology" / "intermediate" / "tsg" / "RAN" / "formal"

# RAN1 company aliases (base)
RAN1_ALIASES_PATH = INTERMEDIATE_DIR / "RAN1/phase-1/company_aliases_significant.json"

# Spec Step 7 §12.2 '컬럼명 정규화' (Step 1 §2.3): .xlsm 파일 컬럼명 정규화 맵
COLUMN_NAME_MAP = {
    "TDoc #": "TDoc",
    "Agenda item #": "Agenda item",
    "Spec #": "Spec",
    "CR #": "CR",
    "CR revision #": "CR revision",
}


# ============================================================
# Step 1: 공용 Source 분리 문법
# ============================================================

import sys
sys.path.insert(0, str(PROJECT_ROOT / 'scripts/common'))
from common.atomic_io import publish_json_set  # noqa: E402

# TDoc_List의 열 보정 규칙은 01·02·03 단계가 함께 사용하는 tdoc_list_binding.py에 둔다.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tdoc_list_binding import drop_surplus_body_column  # noqa: E402
from submitter_roles import ROLE_WORD, split_source_parts, unwrap_roles  # noqa: E402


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

    companies = []
    for company in split_source_parts(source):
        # 역할 분리: 역할만 있는 조각은 사라지고, 괄호 안 회사가 여럿이면 여럿이 된다.
        companies.extend(unwrap_roles(company))

    return companies


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Spec Step 7 §12.2 '컬럼명 정규화' (Step 1 §2.3): .xlsm 파일 컬럼명 정규화"""
    return df.rename(columns=COLUMN_NAME_MAP)


def load_all_companies(input_dir: Path) -> Tuple[List[str], Counter]:
    """모든 RAN2 파일에서 회사명 추출"""
    files = sorted(f for f in input_dir.iterdir()
                   if f.is_file() and f.suffix.lower() in ('.xlsx', '.xlsm'))
    if not files:
        raise SystemExit(
            f"입력 파일 0건: {input_dir}\n"
            "빈 목록으로 계속하면 빈 결과가 정상 결과처럼 저장되므로 여기서 멈춘다(종료 코드 1).\n"
            "입력 디렉토리가 옮겨졌는지, 확장자 필터가 실제 파일과 맞는지 먼저 확인할 것.")
    print(f"파일 수: {len(files)}")

    all_companies = []

    for f in files:
        try:
            df = pd.read_excel(f, dtype=object)
            df = normalize_column_names(df)
        except Exception as e:
            # 건너뛰면 그 회의의 회사명이 별칭 사전에서 소리 없이 빠진다.
            raise SystemExit(f"{f.name} 로드 실패: {e}") from e

        df = drop_surplus_body_column(df, f)
        if list(df.columns).count('Source') != 1:
            raise ValueError(f"Source 열은 정확히 하나여야 합니다: {f}")
        for source in df['Source'].dropna():
            companies = split_companies(source)
            all_companies.extend(companies)

    if not all_companies:
        raise ValueError(f"추출한 회사명 0건: {input_dir}")

    company_counts = Counter(all_companies)
    unique_companies = list(company_counts.keys())

    print(f"총 Source 레코드: {len(all_companies):,}건")
    print(f"고유 회사명: {len(unique_companies):,}개")

    return unique_companies, company_counts


# ============================================================
# Step 4: 정규화 규칙 (RAN1 base 재사용 + RAN2 신규)
# ============================================================

# RAN1의 KNOWN_ALIASES를 그대로 포함 (Spec §9.2: 동일한 3GPP 참여사)
KNOWN_ALIASES = {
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
    "Google": ["Google", "Google Inc", "Google LLC", "Google Korea LLC", "GOOGLE"],
    "Amazon": ["Amazon", "Amazon Web Services", "AWS", "Amazon.com"],
    "Microsoft": ["Microsoft", "Microsoft Corporation"],
    "Fujitsu": ["Fujitsu", "Fujitsu Limited", "FUJITSU"],
    "Mitsubishi": ["Mitsubishi Electric", "Mitsubishi Electric Corp", "MITSUBISHI ELECTRIC"],
    "Hitachi": ["Hitachi", "Hitachi Ltd."],
    "Toshiba": ["Toshiba", "Toshiba Corporation"],
    "Convida Wireless": ["Convida Wireless", "Convida wireless", "Convida Wireless LLC"],
    "Rohde & Schwarz": ["Rohde & Schwarz", "ROHDE & SCHWARZ", "R&S"],
    "National Instruments": ["National Instruments", "National instruments", "National Instruments Corp",
                            "NI", "National Instruments Corporation"],
    "Keysight": ["Keysight", "Keysight Technologies", "Keysight Technologies UK Ltd"],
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
    "RAN1 Chair", "RAN2 Chair", "RAN2 chair", "RAN2 Chairman",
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


# 무효 회사명 목록도 조회 이름과 같은 규칙으로 정규화한다.
# 그래야 끝 마침표가 제거된 입력도 목록의 해당 항목과 일치한다.
INVALID_COMPANIES_NORMALIZED = {normalize_company_name(inv) for inv in INVALID_COMPANIES}

# 선언된 별칭은 대표명이 정해져 있으므로 일반 길이·역할어 검사보다 먼저 허용한다.
# 짧은 별칭이나 역할 표기가 포함된 별칭을 제외하면 03 단계의 회사 참조와
# Company 노드의 식별자가 달라질 수 있다. 조회와 같은 정규화와 소문자 변환을 적용한다.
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
    """존재하는 RAN1 별칭을 보조 맵으로 읽는다. RAN2 단독 구축도 지원한다."""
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
        print("RAN1 보조 별칭 없음: 내장 KNOWN_ALIASES와 RAN2 입력으로 정규화합니다.")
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
    """Preserve distinct canonical names; declared aliases are grouped during normalization.

    URI components encode raw names reversibly. Punctuation differences alone do
    not establish that two companies share an identity.
    """
    return aliases_dict


def positive_company_count(value):
    """회사 카탈로그의 최소 기고 수는 양의 정수로 받는다."""
    try:
        count = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("최소 기고 수는 양의 정수여야 합니다.") from None
    if str(count) != str(value) or count < 1:
        raise argparse.ArgumentTypeError("최소 기고 수는 양의 정수여야 합니다.")
    return count


def save_results(aliases_dict: Dict, counts: Counter, min_company_tdocs=10):
    """전체 별칭과 지정한 최소 기고 수를 충족하는 회사 목록을 저장한다."""
    min_company_tdocs = positive_company_count(min_company_tdocs)

    (INTERMEDIATE_DIR / "RAN2" / "phase-1").mkdir(parents=True, exist_ok=True)

    # 1. 전체 사전
    sorted_aliases = dict(sorted(
        aliases_dict.items(),
        key=lambda x: len(x[1]["aliases"]),
        reverse=True
    ))

    output_path = INTERMEDIATE_DIR / "RAN2/phase-1/company_aliases.json"

    # 2. 최소 기고 수를 충족하는 회사 — 빈도 계산 시 aliases 합산
    significant = {}
    for canonical, data in sorted_aliases.items():
        total_count = sum(counts.get(alias, 0) for alias in data["aliases"])
        if total_count >= min_company_tdocs:
            significant[canonical] = data

    sig_output_path = INTERMEDIATE_DIR / "RAN2/phase-1/company_aliases_significant.json"

    # 3. 원본 회사 목록 (디버깅용)
    raw_output_path = INTERMEDIATE_DIR / "RAN2/phase-1/company_raw.json"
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
    parser = argparse.ArgumentParser(description="RAN2 회사 별칭과 Company 카탈로그 생성")
    parser.add_argument("--min-company-tdocs", type=positive_company_count, default=10,
                        help="Company에 포함할 최소 기고 수 (기본 10, 소량 검증은 1)")
    args = parser.parse_args(argv)
    print("=" * 60)
    print("RAN2 Phase-1: Company 정규화")
    print("=" * 60)

    # RAN1 base 로드
    print("\n[1/5] RAN1 base 로드...")
    ran1_reverse_map = load_ran1_aliases()

    # 회사명 추출
    print("\n[2/5] RAN2 회사명 추출...")
    unique_companies, counts = load_all_companies(INPUT_DIR)

    # 정규화 적용
    print("\n[3/5] 정규화 적용...")
    aliases_dict = build_company_aliases(unique_companies, counts, ran1_reverse_map)
    aliases_dict = merge_uri_colliding_canonicals(aliases_dict, counts)
    if not aliases_dict:
        raise ValueError(f"정규화한 회사 별칭 0건: {INPUT_DIR}")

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
    print(f"  - RAN2 신규 회사 (significant): {len(new_companies)}개")
    if new_companies:
        for c in sorted(new_companies)[:20]:
            print(f"    + {c}")

    print("\n" + "=" * 60)
    print("RAN2 Phase-1 Company 정규화 완료!")
    print("=" * 60)


if __name__ == "__main__":
    main()
