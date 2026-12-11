#!/usr/bin/env python3
"""
RAN1 Phase-1: Company 정규화 파이프라인

Spec 기반: docs/tsg/RAN/formal/RAN1/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md Step 7 §9

5단계 파이프라인:
1. 괄호 내 쉼표 보호
2. 역할 분리
3. 고유 회사명 추출
4. 정규화 (KNOWN_ALIASES 사전 + 대소문자만 다른 이름 병합)
5. company_aliases.json 저장

입력: ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/*.xlsx · *.xlsm
출력: ontology/intermediate/tsg/RAN/formal/RAN1/phase-1/company_aliases.json
      ontology/intermediate/tsg/RAN/formal/RAN1/phase-1/company_aliases_significant.json
      ontology/intermediate/tsg/RAN/formal/RAN1/phase-1/company_raw.json (원본 회사명 빈도, 확인용)
"""

import pandas as pd
from pathlib import Path
from collections import Counter
import argparse
import re
from typing import List, Tuple, Dict

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / "RAN1" / "TDoc_List"
INTERMEDIATE_DIR = PROJECT_ROOT / "ontology" / "intermediate" / "tsg" / "RAN" / "formal"


# ============================================================
# Step 1: 괄호 내 쉼표 보호
# ============================================================

import sys

# TDoc_List 의 열 결속 규칙은 이 폴더의 `tdoc_list_binding.py` 한 자리에만 둔다.
# 같은 파일을 읽는 자리가 셋(01·02·03)인데 규칙을 세 벌 두면 한쪽만 고쳐진 채 갈라진다.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from common.atomic_io import publish_json_set as publish_catalogs  # noqa: E402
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
    for part in split_source_parts(source):
        # 역할만 있는 조각은 사라지고, 역할 괄호 안 회사가 여럿이면 여럿이 됩니다.
        companies.extend(unwrap_roles(part))

    return companies


def load_all_companies(input_dir: Path) -> Tuple[List[str], Counter]:
    """모든 파일에서 회사명 추출"""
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
        df = pd.read_excel(f, dtype=object)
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
# Step 4: 정규화 규칙 (수동 + 패턴 기반)
# ============================================================

# 알려진 정규화 매핑 (대표명: [변형들])
KNOWN_ALIASES = {
    # 대기업 - 대소문자/약어
    "Samsung": ["Samsung", "Samsung Electronics", "SEC", "BEIJING SAMSUNG TELECOM R&D",
                "Samsung R&D Institute UK", "Samsung R&D Institute China - Beijing",
                "Samsung R&D Institute India - Bangalore", "Samsung R&D UK",
                "Samsung Research America", "Samsung R&D Institute China"],
    "Huawei": ["Huawei", "HW", "Huawei Technologies", "Huawei Technologies Co.", "Huawei Technologies Co. Ltd",
               "HUAWEI", "Huawei (editor)", "Huawei (Editor)", "Huawei Device", "Huawei Device Co."],
    "ZTE": ["ZTE", "ZTE Corporation", "ZTE Wistron", "ZTE Corp", "ZTE Microelectronics",
            "ZTE microelectronics", "ZTE MicroElectronics"],
    "Nokia": ["Nokia", "Nokia Networks", "Nokia Bell Labs", "Nokia Shanghai Bell",
              "Alcatel-Lucent Shanghai Bell", "Alcatel-Lucent", "Nokia Corporation", "NOKIA",
              "Nokia USA", "Nokia Solutions and Networks"],
    "Ericsson": ["Ericsson", "Ericsson LM", "Ericsson GmbH", "Ericsson (China)", "Ericsson Inc",
                 "ERICSSON", "Ericsson Hungary Ltd", "Nanjing Ericsson Panda Com Ltd"],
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

    # 중국 기업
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

    # 통신사
    "AT&T": ["AT&T", "AT & T", "AT&T Inc", "AT&T, NTT DOCOMO, INC"],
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

    # 조직/기관
    "ETSI": ["ETSI", "ETSI MCC", "MCC", "ETSI (MCC)"],
    "3GPP": ["3GPP", "3GPP MCC"],
    "ITU": ["ITU", "ITU-R", "ITU-T"],
    "ETRI": ["ETRI", "Electronics and Telecommunications Research Institute"],
    "NIST": ["NIST", "National Institute of Standards and Technology"],
    "CEWiT": ["CEWiT", "CEWIT", "CeWiT", "CeWIT", "CeWit"],
    "CableLabs": ["CableLabs", "Cablelabs", "Cable Television Laboratories"],
    "BUPT": ["Beijing University of Posts and Telecommunications (BUPT)", "BUPT",
             "Beijing University of Posts and Telecommunications"],

    # 기타 주요 기업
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
    # 법인 접미사 (분리 오류)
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

    # 역할 (회사가 아님)
    "RAN1 Chair", "RAN1 chair", "RAN1 Chairman", "RAN1 chairman",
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

    # 공백 정규화
    name = re.sub(r'\s+', ' ', name)

    # 후행 공백/마침표 제거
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

    # 대소문자 무시 부정 목록 체크
    name_lower = name.lower()
    if any(inv.lower() == name_lower for inv in INVALID_COMPANIES_NORMALIZED):
        return False

    # 선언된 별칭은 아래 길이·역할어 거르기보다 먼저 통과시킨다(DECLARED_ALIASES_LOWER 참고).
    if name_lower in DECLARED_ALIASES_LOWER:
        return True

    # 너무 짧은 이름 (1-2글자)
    if len(name) <= 2:
        return False

    # 역할 낱말이 남은 값은 역할 문법이 벗기지 못한 표기다(submitter_roles.ROLE_WORD).
    if ROLE_WORD.search(name):
        return False

    return True


_canonical_cache: Dict[str, str] = {}


def find_canonical_name(name: str) -> str:
    """정규화된 대표 이름 찾기.

    Case-insensitive dedup: KNOWN_ALIASES에 없는 회사도
    처음 등장한 대소문자 형태를 canonical로 사용하여
    'Pengcheng Laboratory' vs 'Pengcheng laboratory' 같은 중복을 방지한다.
    """
    name = normalize_company_name(name)

    # 알려진 별칭에서 검색
    for canonical, aliases in KNOWN_ALIASES.items():
        if name in aliases:
            return canonical
        # 대소문자 무시 검색
        for alias in aliases:
            # name 은 이미 normalize_company_name 을 거쳤다. 별칭도 같은 정규화를 거쳐 비교해야
            # 끝 마침표·겹공백이 있는 선언 별칭('vivo Mobile Communication Co.' 등)이 대표명에 묶인다.
            if name.lower() == normalize_company_name(alias).lower():
                return canonical

    # KNOWN_ALIASES에 없는 회사: case-insensitive cache로 중복 방지
    name_lower = name.lower()
    if name_lower in _canonical_cache:
        return _canonical_cache[name_lower]
    _canonical_cache[name_lower] = name
    return name


# ============================================================
# Step 5: 결과 저장
# ============================================================

def build_company_aliases(companies: List[str], counts: Counter) -> Dict[str, Dict]:
    """
    회사 별칭 사전 생성

    Returns:
        {
            "canonical_name": {
                "aliases": ["alias1", "alias2"]
            }
        }
    """
    # 현재 입력에서 처음 등장한 표기를 대표명으로 사용한다.
    _canonical_cache.clear()
    # 정규화 적용
    canonical_mapping = {}  # original -> canonical

    for company in companies:
        if not is_valid_company(company):
            continue

        normalized = normalize_company_name(company)
        canonical = find_canonical_name(normalized)
        canonical_mapping[company] = canonical

    # 대표명별로 그룹화
    aliases_dict = {}

    for original, canonical in canonical_mapping.items():
        if canonical not in aliases_dict:
            aliases_dict[canonical] = {
                "aliases": set()
            }

        aliases_dict[canonical]["aliases"].add(original)

    # set -> list 변환 및 정렬
    for canonical in aliases_dict:
        aliases_dict[canonical]["aliases"] = sorted(aliases_dict[canonical]["aliases"])

    return aliases_dict


def merge_uri_colliding_canonicals(aliases_dict: Dict, counts: Counter) -> Dict:
    """선언된 별칭 관계를 유지한다. URI 인코딩은 다른 대표명을 합치는 근거가 아니다."""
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


def save_results(aliases_dict: Dict, output_path: Path, sig_output_path: Path,
                 raw_output_path: Path, unique_companies: List[str], counts: Counter, min_company_tdocs=10):
    """결과 저장: 전체 사전 + significant 사전 + 원본 목록"""

    min_company_tdocs = positive_company_count(min_company_tdocs)
    if not aliases_dict:
        raise ValueError("유효한 회사 0건: 기존 회사 카탈로그를 유지합니다.")

    # 1. 정규화 사전 저장
    # 정렬: aliases 수 기준
    sorted_aliases = dict(sorted(
        aliases_dict.items(),
        key=lambda x: len(x[1]["aliases"]),
        reverse=True
    ))

    # 2. 지정한 최소 기고 수를 충족하는 회사 사전 저장
    # 02_reference_classes.py 의 Company 인스턴스와 RAN2~5 의 교차-WG 기준이 이 파일을 읽는다.
    # 빈도는 대표명이 아니라 그 대표명으로 묶인 별칭들의 등장 수를 합해서 센다 —
    # 대표명만 세면 표기가 갈린 회사가 기준에서 떨어진다.
    significant = {}
    for canonical, data in sorted_aliases.items():
        total_count = sum(counts.get(alias, 0) for alias in data["aliases"])
        if total_count >= min_company_tdocs:
            significant[canonical] = data

    # 3. 원본 회사 목록 저장 (디버깅용)
    raw_data = {
        "total_unique": len(unique_companies),
        "by_frequency": [
            {"name": name, "count": count}
            for name, count in counts.most_common()
        ]
    }

    publish_catalogs([(output_path, sorted_aliases), (sig_output_path, significant),
                      (raw_output_path, raw_data)])
    print(f"\n정규화 사전 저장: {output_path}")
    print(f"  - 대표 회사 수: {len(sorted_aliases)}")
    print(f"Significant 사전 저장: {sig_output_path}")
    print(f"  - Significant 회사 수: {len(significant)} ({min_company_tdocs}건 이상)")
    print(f"원본 데이터 저장: {raw_output_path}")


def print_summary(aliases_dict: Dict):
    """결과 요약 출력"""
    print("\n" + "=" * 60)
    print("정규화 결과 요약")
    print("=" * 60)

    # 상위 30개 (aliases 수 기준)
    sorted_items = sorted(
        aliases_dict.items(),
        key=lambda x: len(x[1]["aliases"]),
        reverse=True
    )

    print("\n상위 30개 회사 (aliases 수 기준):")
    for i, (canonical, data) in enumerate(sorted_items[:30], 1):
        alias_count = len(data["aliases"])
        print(f"  {i:2}. {canonical:30} - {alias_count} aliases")

    # 통계
    total_aliases = sum(len(d["aliases"]) for d in aliases_dict.values())
    print("\n통계:")
    print(f"  - 정규화 전 고유 회사: {total_aliases:,}개")
    print(f"  - 정규화 후 대표 회사: {len(aliases_dict):,}개")
    if total_aliases > 0:
        print(f"  - 압축률: {(1 - len(aliases_dict)/total_aliases)*100:.1f}%")


def main(argv=None):
    parser = argparse.ArgumentParser(description="RAN1 회사 별칭과 Company 카탈로그 생성")
    parser.add_argument("--min-company-tdocs", type=positive_company_count, default=10,
                        help="Company에 포함할 최소 기고 수 (기본 10, 소량 검증은 1)")
    args = parser.parse_args(argv)
    print("=" * 60)
    print("Stage A: Company 정규화")
    print("=" * 60)

    # Step 1-3: 회사명 추출
    unique_companies, counts = load_all_companies(INPUT_DIR)

    # Step 4: 정규화 적용
    aliases_dict = build_company_aliases(unique_companies, counts)
    aliases_dict = merge_uri_colliding_canonicals(aliases_dict, counts)

    # Step 5: 결과 저장
    output_path = INTERMEDIATE_DIR / "RAN1/phase-1/company_aliases.json"
    sig_output_path = INTERMEDIATE_DIR / "RAN1/phase-1/company_aliases_significant.json"
    raw_output_path = INTERMEDIATE_DIR / "RAN1/phase-1/company_raw.json"
    save_results(aliases_dict, output_path, sig_output_path, raw_output_path,
                 unique_companies, counts, args.min_company_tdocs)

    # 요약 출력
    print_summary(aliases_dict)

    print("\n" + "=" * 60)
    print("Stage A 완료!")
    print("=" * 60)


if __name__ == "__main__":
    main()
