#!/usr/bin/env python3
"""
3GPP 도메인 용어 매핑 유틸리티

사용자 질문 용어를 TS 실제 용어로 확장하여 검색 정확도를 높입니다.
Multi-WG 지원: --wg 파라미터로 WG별 사전 선택 (기본: RAN1)

★ 토글 기능:
  - 환경변수: DOMAIN_EXPANSION_ENABLED=true/false (기본: true)
  - 프로그래밍: set_expansion_enabled(True/False)
  - CLI: --no-expand 옵션
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

# 프로젝트 루트
PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

# =============================================================================
# WG별 동의어 파일 경로 해석
# =============================================================================

# WG 키 정규화: "ran1" → "RAN1", "RAN1" → "RAN1"
_WG_NORMALIZE = {f"ran{i}": f"RAN{i}" for i in range(1, 6)}


def _normalize_wg(wg: Optional[str]) -> Optional[str]:
    """WG 키 정규화 (case-insensitive)"""
    if wg is None:
        return None
    return _WG_NORMALIZE.get(wg.lower(), wg)


def _get_synonyms_path(wg: Optional[str] = None) -> Path:
    """
    WG에 따른 동의어 파일 경로 반환

    - wg=None 또는 "RAN1" → ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json
    - wg="RAN{N}" → ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json
    - wg="merged" → ontology/config/domain_synonyms_merged.json
    """
    config_dir = PROJECT_ROOT / "ontology/config"
    wg = _normalize_wg(wg)

    if wg is None:
        wg = "RAN1"
    if wg == "merged":
        return config_dir / "domain_synonyms_merged.json"
    return axis.tree_path("ontology_config", wg=wg) / "domain_synonyms.json"


# =============================================================================
# 토글 설정 (ON/OFF 제어)
# =============================================================================

# 환경변수로 기본값 설정 (기본: True)
_expansion_enabled: bool = os.getenv("DOMAIN_EXPANSION_ENABLED", "true").lower() == "true"


def is_expansion_enabled() -> bool:
    """현재 확장 기능 활성화 상태 반환"""
    return _expansion_enabled


def set_expansion_enabled(enabled: bool) -> None:
    """확장 기능 활성화/비활성화 설정"""
    global _expansion_enabled
    _expansion_enabled = enabled


def get_expansion_status(wg: Optional[str] = None) -> dict:
    """확장 기능 상태 및 설정 정보 반환"""
    path = _get_synonyms_path(wg)
    return {
        "enabled": _expansion_enabled,
        "wg": _normalize_wg(wg) or "RAN1",
        "synonyms_file": str(path),
        "file_exists": path.exists(),
        "env_var": os.getenv("DOMAIN_EXPANSION_ENABLED", "true"),
        "domains_count": len(load_domain_synonyms(wg=wg)) if _expansion_enabled else 0
    }


# =============================================================================
# 캐시 및 데이터 로드
# =============================================================================

# WG별 캐시: {"RAN1": {...}, "RAN2": {...}, ...}
_synonyms_cache: dict[str, dict] = {}


def load_domain_synonyms(wg: Optional[str] = None) -> dict:
    """도메인 동의어 사전 로드 (WG별 캐싱)"""
    cache_key = _normalize_wg(wg) or "RAN1"

    if cache_key not in _synonyms_cache:
        synonyms_file = _get_synonyms_path(wg)
        if not synonyms_file.exists():
            print(f"⚠️ 동의어 파일 없음: {synonyms_file}")
            _synonyms_cache[cache_key] = {}
            return _synonyms_cache[cache_key]
        try:
            with open(synonyms_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                _synonyms_cache[cache_key] = data.get("synonyms", {})
        except json.JSONDecodeError as e:
            print(f"⚠️ JSON 파싱 오류: {e}")
            _synonyms_cache[cache_key] = {}

    return _synonyms_cache[cache_key]


# =============================================================================
# 키워드가 글에 나오는가 (도메인 추출 01 · 02 · 03 이 함께 쓴다)
# =============================================================================

_LOWER_ENDS = ("", "s", "es", "ed", "ing", "y", "ies")
_UPPER_ENDS = ("", "s")


def _token_edge(text: str, i: int) -> bool:
    """`text[i-1]` 과 `text[i]` 사이가 낱말 경계인가.

    영숫자가 아닌 글자 옆, 글자와 숫자 사이(`SIB|1`), 소문자 다음 대문자(`max|MIMO`), 대문자 줄 끝에서
    단어가 시작하는 자리(`DCI|Format`)를 경계로 본다. ASN.1 · RRC 이름은 낱말을 붙여 쓰므로 영숫자 경계만
    보면 `tci-PresentInDCI` · `beamSwitchTiming` 안의 키워드를 놓친다.
    """
    if i <= 0 or i >= len(text):
        return True
    a, b = text[i - 1], text[i]
    if not (a.isalnum() and b.isalnum()):
        return True
    if a.isdigit() != b.isdigit():
        return True
    if a.islower() and b.isupper():
        return True
    return a.isupper() and b.isupper() and i + 1 < len(text) and text[i + 1].islower()


def keyword_occurs(keyword: str, text: str) -> bool:
    """키워드가 `text` 에 낱말로 나오는가.

    * 앞뒤가 낱말 경계(`_token_edge`)여야 한다.
    * 소문자로 끝나는 키워드는 굴절 꼬리(`s` · `es` · `ed` · `ing` · `y` · `ies`)를 붙여도 맞는다. 사전에는
      `reduced capabilit` 처럼 꼬리를 떼어 둔 키워드가 있다. 대문자로 끝나는 약어는 복수 `s` 만 붙는다.
    * 공백 없는 키워드 가운데 대문자가 들어 있고 4자 이하이거나 숫자가 든 약어는 대소문자를 가린다
      (`SIC` 가 `physical` 에, `CA` 가 `case` 에 맞지 않게). 다만 소문자로 쓴 약어가 낱말 처음에서 `-` 와
      붙어 나오는 ASN.1 이름(`ca-ParametersNRDC` · `csi-ReportConfig`)은 맞는다. 나머지는 대소문자를 가리지 않는다.

    주의: 부분 문자열 비교(`keyword.lower() in text.lower()`)로 되돌리지 않는다. CR 본문에서 `CA` 는
    capability · can · case 에, `RI` 는 priority · description 에, `MPAC` 은 impact 에, `CHO` 는 choice 에,
    `test mode` 는 `test model` 에 맞아 도메인 색인이 크게 부푼다. 절 제목 추출(01)만 경계를 보고 CR 본문(02) ·
    TR 본문(03)은 부분 문자열로 보던 것을 이 함수 하나로 모았다. 규칙을 바꾸면 세 단계가 함께 바뀐다.
    주의: 대문자 줄 안에 붙은 약어(`AMPR` 의 MPR, `BWSSB` 의 SSB, `SgNB` 의 gNB)는 경계가 없어 맞지 않는다.
    글만으로는 `PSCell` 안의 `SCell` 같은 다른 개념과 가를 수 없어서다.
    """
    kw = (keyword or "").strip()
    if not kw or not text:
        return False
    sensitive = " " not in kw and any(c.isupper() for c in kw) and (
        len(kw) <= 4 or any(c.isdigit() for c in kw))
    ends = _LOWER_ENDS if kw[-1].islower() else _UPPER_ENDS
    for m in re.finditer(re.escape(kw), text, 0 if sensitive else re.IGNORECASE):
        s, e = m.start(), m.end()
        if _token_edge(text, s) and any(
                text.startswith(x, e) and _token_edge(text, e + len(x)) for x in ends):
            return True
    if sensitive:
        for m in re.finditer(re.escape(kw.lower()) + r"(?=-[A-Za-z])", text):
            if m.start() == 0 or not text[m.start() - 1].isalnum():
                return True
    return False


# =============================================================================
# 핵심 확장 함수들
# =============================================================================

def _exact_key(synonyms: dict, user_term: str) -> Optional[str]:
    """사전에서 user_term 과 같은 키를 찾는다. 대소문자만 다른 키도 같은 키로 본다.

    사전 키는 `CSI` · `codebook_typeI` 처럼 대문자를 섞어 쓰므로 소문자로 바꾼 이름만
    찾으면 그런 키는 정확히 물어도 못 찾고, 부분 일치로 넘어가 다른 키의 값을 돌려준다
    (`codebook_typeI` 가 `codebook_typeII` 로). 그대로의 이름, 소문자 이름, 대소문자를
    무시한 비교 차례로 찾는다. `LTM` 과 `ltm` 처럼 대소문자만 다른 키가 둘 다 있으면
    그대로의 이름이 먼저 맞는다.
    """
    if user_term in synonyms:
        return user_term
    low = user_term.lower()
    if low in synonyms:
        return low
    for key in synonyms:
        if key.lower() == low:
            return key
    return None

def get_ts_terms(user_term: str, wg: Optional[str] = None) -> list:
    """
    사용자 용어에 대응하는 TS 용어 목록 반환

    ★ 확장이 비활성화되면 빈 리스트 반환
    """
    if not _expansion_enabled:
        return []

    synonyms = load_domain_synonyms(wg=wg)

    # 정확히 일치(대소문자 무시)
    key = _exact_key(synonyms, user_term)
    if key is not None:
        return synonyms[key].get("ts_terms", [])

    # 부분 일치 검색
    for key, value in synonyms.items():
        if user_term.lower() in key.lower() or key.lower() in user_term.lower():
            return value.get("ts_terms", [])

    return []


def get_korean_terms(user_term: str, wg: Optional[str] = None) -> list[str]:
    """
    사용자 용어에 대응하는 한국어 동의어 목록 반환

    ★ 확장이 비활성화되면 빈 리스트 반환
    """
    if not _expansion_enabled:
        return []

    synonyms = load_domain_synonyms(wg=wg)

    # 정확히 일치(대소문자 무시)
    key = _exact_key(synonyms, user_term)
    if key is not None:
        return synonyms[key].get("korean", [])

    # 부분 일치 검색
    for key, value in synonyms.items():
        if user_term.lower() in key.lower() or key.lower() in user_term.lower():
            return value.get("korean", [])

    return []


def expand_search_term(user_term: str, include_original: bool = True,
                       wg: Optional[str] = None) -> str:
    """
    사용자 용어를 정규식 OR 패턴으로 확장

    Args:
        user_term: 사용자가 입력한 검색어
        include_original: 원본 용어 포함 여부
        wg: WG 키 (기본 RAN1)

    Returns:
        정규식 패턴 문자열 (예: "(beam|TCI|QCL|spatial)")

    ★ 매핑이 없거나 확장이 비활성화되면 원본 용어를 문자 그대로 찾는 패턴 반환
    """
    ts_terms = get_ts_terms(user_term, wg=wg)

    if not ts_terms:
        return re.escape(user_term)

    if include_original:
        all_terms = [user_term] + ts_terms
    else:
        all_terms = ts_terms

    # 특수문자 이스케이프
    escaped_terms = [re.escape(t) for t in all_terms]

    return f"({'|'.join(escaped_terms)})"


def _cypher_literal(text: str) -> str:
    """Cypher 단일 인용 문자열의 역슬래시·인용부호·제어문자를 인코딩한다."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + "'"


def expand_cypher_contains(user_term: str, field: str = "content",
                           wg: Optional[str] = None) -> str:
    """
    Cypher CONTAINS 조건을 OR로 확장

    ★ 확장이 비활성화되면 단일 CONTAINS만 반환
    """
    ts_terms = get_ts_terms(user_term, wg=wg)
    all_terms = [user_term] + ts_terms if ts_terms else [user_term]

    conditions = [f"{field} CONTAINS {_cypher_literal(term)}" for term in all_terms]
    return f"({' OR '.join(conditions)})"


def expand_cypher_regex(user_term: str, field: str = "sectionTitle",
                        wg: Optional[str] = None) -> str:
    """
    Cypher 정규식 조건을 확장

    ★ 확장이 비활성화되면 원본 용어만 사용
    """
    pattern = expand_search_term(user_term, wg=wg)
    return f"{field} =~ {_cypher_literal(f'(?i).*{pattern}.*')}"


def get_related_sections(user_term: str, wg: Optional[str] = None) -> list:
    """
    사용자 용어에 대응하는 관련 Section ID 목록 반환

    ★ 확장이 비활성화되면 빈 리스트 반환
    """
    if not _expansion_enabled:
        return []

    synonyms = load_domain_synonyms(wg=wg)

    key = _exact_key(synonyms, user_term)
    if key is not None:
        return synonyms[key].get("related_sections", [])

    return []


# =============================================================================
# CLI 인터페이스
# =============================================================================

def main():
    """CLI 테스트용"""
    import sys

    # 도움말
    if len(sys.argv) < 2 or sys.argv[1] in ["-h", "--help"]:
        print("사용법: python domain_utils.py [옵션] <검색어>")
        print()
        print("옵션:")
        print("  --wg WG        WG 선택 (기본: RAN1). 예: --wg RAN2")
        print("  --no-expand    확장 기능 비활성화 (A/B 테스트용)")
        print("  --status       현재 확장 기능 상태 확인")
        print()
        print("예:")
        print("  python domain_utils.py beam              # RAN1 확장 ON")
        print("  python domain_utils.py --wg RAN2 handover  # RAN2 사전 사용")
        print("  python domain_utils.py --no-expand beam  # 확장 OFF")
        print("  python domain_utils.py --status          # 상태 확인")
        print("  python domain_utils.py --wg RAN2 --status  # RAN2 상태 확인")
        print()
        print("환경변수:")
        print("  DOMAIN_EXPANSION_ENABLED=true/false")
        sys.exit(0)

    # argv 파싱
    args = sys.argv[1:]
    wg = None
    no_expand = False
    status_mode = False
    term = None

    i = 0
    while i < len(args):
        if args[i] == "--wg" and i + 1 < len(args):
            wg = args[i + 1]
            i += 2
        elif args[i] == "--no-expand":
            no_expand = True
            i += 1
        elif args[i] == "--status":
            status_mode = True
            i += 1
        else:
            term = args[i]
            i += 1

    if no_expand:
        set_expansion_enabled(False)
        print("⚠️  확장 기능 비활성화됨 (--no-expand)\n")

    # --status 옵션
    if status_mode:
        status = get_expansion_status(wg=wg)
        print("=== 도메인 확장 기능 상태 ===")
        print(f"  WG: {status['wg']}")
        print(f"  활성화: {'✅ ON' if status['enabled'] else '❌ OFF'}")
        print(f"  환경변수: DOMAIN_EXPANSION_ENABLED={status['env_var']}")
        print(f"  동의어 파일: {status['synonyms_file']}")
        print(f"  파일 존재: {'✅' if status['file_exists'] else '❌'}")
        print(f"  도메인 수: {status['domains_count']}")
        if not term:
            sys.exit(0)

    if not term:
        print("오류: 검색어를 입력하세요.")
        sys.exit(1)

    wg_label = _normalize_wg(wg) or "RAN1"
    print(f"=== 검색어: '{term}' (WG: {wg_label}) ===")
    print(f"확장 기능: {'✅ ON' if is_expansion_enabled() else '❌ OFF'}")
    print()

    ts_terms = get_ts_terms(term, wg=wg)
    print(f"TS 용어 ({len(ts_terms)}개):")
    if ts_terms:
        for t in ts_terms[:10]:
            print(f"  - {t}")
        if len(ts_terms) > 10:
            print(f"  ... 외 {len(ts_terms) - 10}개")
    else:
        print("  (없음)")

    korean = get_korean_terms(term, wg=wg)
    if korean:
        print(f"\n한국어 ({len(korean)}개):")
        for k in korean:
            print(f"  - {k}")

    print()
    print(f"확장 패턴: {expand_search_term(term, wg=wg)}")
    print()

    sections = get_related_sections(term, wg=wg)
    print(f"관련 Section ({len(sections)}개):")
    if sections:
        for s in sections[:5]:
            print(f"  - {s}")
        if len(sections) > 5:
            print(f"  ... 외 {len(sections) - 5}개")
    else:
        print("  (없음)")

    print()
    print("Cypher CONTAINS:")
    print(f"  {expand_cypher_contains(term, 'a.content', wg=wg)}")
    print()
    print("Cypher Regex:")
    print(f"  {expand_cypher_regex(term, 'sec.sectionTitle', wg=wg)}")


if __name__ == "__main__":
    main()
