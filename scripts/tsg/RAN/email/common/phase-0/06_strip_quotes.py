#!/usr/bin/env python3
"""
이메일 인용문/면책조항 제거 → 원문만 추출

패스 1: 인용문 제거 (영어·중국어·일본어·한국어·프랑스어·독일어·스페인어·이탈리아어 8개 언어 인용 헤더 지원)
패스 2: 면책조항(disclaimer) 제거

수집 원본(`source`)은 유지, 정제 결과를 `derived` 슬롯에 저장.

Usage:
    python3 scripts/tsg/RAN/email/common/phase-0/06_strip_quotes.py --wg RAN1 --dry-run
    python3 scripts/tsg/RAN/email/common/phase-0/06_strip_quotes.py --wg RAN1 --limit 100
    python3 scripts/tsg/RAN/email/common/phase-0/06_strip_quotes.py --wg RAN1
    python3 scripts/tsg/RAN/email/common/phase-0/06_strip_quotes.py --wg RAN1 --verify
"""

import json
import re
import sys
import argparse
from pathlib import Path
from datetime import datetime
from concurrent.futures import ProcessPoolExecutor
from common import WG_LIST_NAMES, positive_int, source_path, derived_path, log_path

_PROJECT = next(p for p in Path(__file__).resolve().parents
                if (p / "scripts/common/common/atomic_io.py").is_file())
sys.path.insert(0, str(_PROJECT / "scripts/common/common"))
from atomic_io import write_json_atomic  # noqa: E402

# ============================================================
# 패스 1: 인용문 경계 감지 패턴 (우선순위순)
# ============================================================

# 영문 From: + Sent/Date/To (5줄 갭 허용)
_EN_FROM = re.compile(
    r'^From:.*(?:\n.*){0,4}\n.*(?:Sent|Date|To):', re.MULTILINE
)

# On ... wrote:
_EN_ON_WROTE = re.compile(
    r'^On .{10,100} wrote:\s*$', re.MULTILINE
)

# --- Original Message ---
_EN_ORIG_MSG = re.compile(
    r'-{3,}\s*Original Message\s*-{3,}', re.IGNORECASE
)

# CJK 발신자/원본 표지는 낱말 하나만으로는 인용의 증거가 아니다. 새로 쓴 본문도
# 「The field named 发件人: ...」처럼 그 낱말을 쓸 수 있다. 그래서 표지가 (a) 행 시작
# (공백·인용 장식 뒤)에 있거나 (b) 400자 안에 같은 메일 헤더의 다른 항목(수신자·시각·
# 제목)이 이어지거나 (c) 같은 줄 앞에 그런 헤더 항목이 있을 때만 인용 시작으로 본다.
# (b)·(c) 는 「----邮件原文----发件人：…收件人：…」·「…收件人：…;发件人：…」처럼 헤더가
# 한 줄로 접혀 들어오는 실제 인용을 지키기 위한 조건이다.
# (b) 의 창은 빈 줄(공백·탭·NBSP 만 있는 줄 포함)을 넘지 않는다. 인용 헤더 항목은 표지와
# 같은 문단에 이어지므로, 새로 쓴 글의 다음 문단에 나온 「Subject:」 같은 낱말이 앞 문단의
# 표지 낱말을 인용 시작으로 확정하면 안 된다.
# (b) 의 뒤 항목이 영어 헤더 낱말(Sent·Date·To·Subject·Cc)이면 서로 다른 항목이 하나 더
# 이어져야 한다. 영어 낱말 하나는 「发件人: identifies the sender and the Subject: value」처럼
# 새로 쓴 영어 문장에도 흔히 나오지만, 표지와 같은 말의 헤더 낱말(收件人·宛先·받는 사람 등)은
# 하나만으로 받는다.
# 매칭 시작이 아니라 표지 자리(group 'mark')를 경계로 쓴다(find_quote_boundary).
_HDR_WINDOW = r'(?:(?!\n[ \t\xa0]*\n)[\s\S]){0,400}?'
_EN_FOLLOW = r'(?:Sent|Date|To|Subject|Cc)\s*:'
_CN_NATIVE = r'(?:发送时间|发送日期|收件人|抄\s*送|主\s*题|日\s*期|时\s*间)\s*[:：]?'
_JP_NATIVE = r'(?:送信日時|送信日|日時|宛先|件名)\s*[:：]?'
_KR_NATIVE = r'(?:보낸\s*날짜|받는\s*사람|제목|참조|날짜)\s*[:：]?'
_CN_FOLLOW = r'(?:' + _CN_NATIVE + r'|' + _EN_FOLLOW + r')'
_JP_FOLLOW = r'(?:' + _JP_NATIVE + r'|' + _EN_FOLLOW + r')'
_KR_FOLLOW = r'(?:' + _KR_NATIVE + r'|' + _EN_FOLLOW + r')'
_CN_PRECEDE = r'(?:收件人|抄\s*送|主\s*题|发送时间|发送日期)\s*[:：]'
_JP_PRECEDE = r'(?:宛先|件名|送信日時)\s*[:：]'
_KR_PRECEDE = r'(?:받는\s*사람|제목|보낸\s*날짜)\s*[:：]'
_LINE_LEAD = r'^[ \t\xa0>*|]*'


def _cjk_marker(mark, follow, native, delimited=False, precede=None):
    alts = [_LINE_LEAD + r'(?P<mark>' + mark + r')',
            r'(?P<mark2>' + mark + r')(?=' + _HDR_WINDOW + r'(?:' + native + r'|(?P<en1>' + _EN_FOLLOW + r')'
            + _HDR_WINDOW + r'(?!(?P=en1))' + follow + r'))']
    if precede:
        alts.append(precede + r'[^\n]{0,400}?(?P<mark5>' + mark + r')')
    if delimited:
        alts.append(r'-{2,}\s*(?P<mark3>' + mark + r')|(?P<mark4>' + mark + r')\s*-{2,}')
    return re.compile('|'.join('(?:' + a + ')' for a in alts), re.MULTILINE)


# 중국어: 发件人/原始邮件
_CN_FROM = _cjk_marker(r'发件人[:：]', _CN_FOLLOW, _CN_NATIVE, precede=_CN_PRECEDE)
_CN_ORIG = _cjk_marker(r'原始邮件', r'(?:发件人[:：]|' + _CN_FOLLOW + r')', r'(?:发件人[:：]|' + _CN_NATIVE + r')',
                       delimited=True)

# 프랑스어: De: + Envoyé/Objet
_FR_FROM = re.compile(
    r'^De\s*:.*(?:\n.*){0,4}\n.*(?:Envoyé|Objet)', re.MULTILINE
)

# 일본어: 送信者/差出人
_JP_FROM = _cjk_marker(r'(?:送信者|差出人)[:：]', _JP_FOLLOW, _JP_NATIVE, precede=_JP_PRECEDE)

# 독일어: Von: + Gesendet/Betreff
_DE_FROM = re.compile(
    r'^Von:.*(?:\n.*){0,4}\n.*(?:Gesendet|Betreff)', re.MULTILINE
)

# 한국어: 보낸 사람 + 원본 메일/메시지
_KR_FROM = _cjk_marker(r'보낸\s*사람[:：]', _KR_FOLLOW, _KR_NATIVE, precede=_KR_PRECEDE)
_KR_ORIG = _cjk_marker(r'원본\s*(?:메일|메시지)', r'(?:보낸\s*사람[:：]|' + _KR_FOLLOW + r')',
                       r'(?:보낸\s*사람[:：]|' + _KR_NATIVE + r')', delimited=True)

# 스페인어: De: + Asunto/Enviado
_ES_FROM = re.compile(
    r'^De\s*:.*(?:\n.*){0,4}\n.*(?:Enviado|Asunto)', re.MULTILINE
)

# 이탈리아어: Da: + Oggetto/Inviato
_IT_FROM = re.compile(
    r'^Da\s*:.*(?:\n.*){0,4}\n.*(?:Inviato|Oggetto)', re.MULTILINE
)

# > prefix (3줄 이상 연속)
_GT_PREFIX = re.compile(r'(?:^>.*(?:\n|\Z)){3,}', re.MULTILINE)

QUOTE_PATTERNS = [
    _EN_FROM,
    _EN_ON_WROTE,
    _EN_ORIG_MSG,
    _CN_FROM,
    _CN_ORIG,
    _FR_FROM,
    _JP_FROM,
    _DE_FROM,
    _KR_FROM,
    _KR_ORIG,
    _ES_FROM,
    _IT_FROM,
    _GT_PREFIX,
]

# ============================================================
# 패스 2: 면책조항 패턴
# ============================================================

# 면책조항 패턴은 한 문단 안에서만 일치시킨다. 시작 낱말(「This email」)과 필수 일치 낱말(「confidential」) 사이,
# 필수 일치 낱말 뒤 일치 범위 모두 빈 줄을 넘지 않게 한다(_PARA). 넘게 두면 「This email is to
# trigger ...」로 시작한 본문이 뒤 문단의 「intended」까지 통째로 지워지고, 일치 범위가 면책
# 문단 뒤의 문단들까지 지운다. 「intended」 는 기술 본문에도 흔하므로(「This email is
# intended to start the discussion ...」) 같은 문단에 면책 낱말(_DISC_WORD)이 있어야 한다.
_PARA = r'(?:(?!\n\s*\n).)'
_DISC_WORD = r'(?:confidential|privileged|unauthori[sz]ed|disclaim|recipient|addressee|prohibited|delete)'

DISCLAIMER_PATTERNS = [
    re.compile(r'This e-?mail(?=' + _PARA + r'*?' + _DISC_WORD + r')' + _PARA + r'*?(?:confidential|intended|privileged)'
               + _PARA + r'*(?:\n\s*\n|\Z)', re.IGNORECASE | re.DOTALL),
    re.compile(r'DISCLAIMER.*?(?:\n\s*\n|\Z)', re.IGNORECASE | re.DOTALL),
    re.compile(r'IMPORTANT\s*(?:NOTICE|WARNING).*?(?:\n\s*\n|\Z)', re.IGNORECASE | re.DOTALL),
    re.compile(r'本邮件' + _PARA + r'*?(?:保密|机密).*?(?:\n\s*\n|\Z)', re.DOTALL),
    re.compile(r'此邮件' + _PARA + r'*?(?:保密|机密).*?(?:\n\s*\n|\Z)', re.DOTALL),
    re.compile(r'Ce message' + _PARA + r'*?(?:confidentiel|destiné).*?(?:\n\s*\n|\Z)', re.IGNORECASE | re.DOTALL),
]

# CAUTION/WARNING 배너 (본문 시작 부분)
CAUTION_PATTERNS = [
    re.compile(r'^Caution: This email originated from.*?(?:\n\s*\n)', re.MULTILINE | re.DOTALL),
    re.compile(r'^\[?CAUTION\]?:?\s*.*?(?:\n\s*\n)', re.MULTILINE | re.DOTALL),
    re.compile(r'^\[?WARNING\]?:?\s*.*?(?:\n\s*\n)', re.MULTILINE | re.DOTALL),
    re.compile(r'^\[?EXTERNAL\]?\s*.*?(?:\n\s*\n)', re.MULTILINE | re.DOTALL),
]


def find_quote_boundary(body: str) -> int:
    """본문에서 첫 인용문 시작 위치를 반환. 없으면 len(body) 반환."""
    earliest = len(body)
    for pattern in QUOTE_PATTERNS:
        m = pattern.search(body)
        if not m:
            continue
        marks = [k for k in pattern.groupindex if k.startswith('mark') and m.start(k) >= 0]
        start = m.start(marks[0]) if marks else m.start()
        if start < earliest:
            earliest = start
    return earliest


def strip_disclaimers(text: str) -> str:
    """면책조항과 CAUTION 배너 제거."""
    for pat in DISCLAIMER_PATTERNS:
        text = pat.sub('', text)
    for pat in CAUTION_PATTERNS:
        text = pat.sub('', text)
    return text


def clean_whitespace(text: str) -> str:
    """연속 빈 줄 정리 (3줄 이상 → 2줄)."""
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def process_message(raw_path: str) -> dict:
    """메시지 1개 처리: 인용 제거 + 면책조항 제거 → 정제 결과 반환."""
    raw_path = Path(raw_path)
    try:
        data = json.loads(raw_path.read_text(encoding='utf-8'))
    except Exception as e:
        return {"error": str(e), "path": str(raw_path)}

    if not isinstance(data, dict):
        return {"error": "메시지는 JSON 객체여야 합니다", "path": str(raw_path)}
    body = data.get("body_plain", "")
    if body is None:
        body = ""
    if not isinstance(body, str):
        return {"error": "body_plain은 문자열이어야 합니다", "path": str(raw_path)}
    fetch_status = data.get("fetch_status", "")

    if not body or fetch_status not in ("ok", "recovered_from_quote"):
        # 본문 없거나 실패 메시지는 그대로 복사
        return {**data, "body_original": "", "quote_removed": False,
                "processed_at": datetime.now().isoformat()}

    # 패스 1: 인용문 경계 감지 → 원문 추출
    boundary = find_quote_boundary(body)

    # boundary < 10 over-strip 방지
    # RAN2 28건 등이 quote_removed=True 인데 body_original_len=0
    # 원인: "From: ..." 헤더가 메시지 최상단에 있으면 boundary=0~6, 본문 전체 절단됨
    # 대응: boundary가 너무 작으면 raw body 전체를 유지 (quote 마커가 실제 인용이 아닌 본문 일부)
    if boundary < 10 and boundary < len(body):
        # body 시작 10자 이내에 quote marker 발견 — 본문 일부일 가능성
        # 다음 빈 줄(empty line) 이후에서 quote marker 재탐색
        next_blank = body.find('\n\n', 10)
        if next_blank > 0:
            new_boundary = find_quote_boundary(body[next_blank:])
            if new_boundary == len(body[next_blank:]):
                # 본문 뒤에 quote marker 없음 → 전체 본문이 정상
                boundary = len(body)
            else:
                boundary = next_blank + new_boundary
        else:
            # body 단순. raw 전체 유지
            boundary = len(body)

    original = body[:boundary]

    # 패스 2: 면책조항 제거
    original = strip_disclaimers(original)

    # 공백 정리
    original = clean_whitespace(original)

    # 결과 조립
    result = {**data}
    result["body_original"] = original
    result["body_original_len"] = len(original)
    result["body_full_len"] = len(body)
    result["quote_removed"] = boundary < len(body)
    result["quote_boundary"] = boundary
    result["processed_at"] = datetime.now().isoformat()

    return result


def process_wg(wg_key, dry_run=False, limit=None, verify=False):
    """특정 WG의 전체 메시지 정제. 원본이 없거나 읽지 못한 메시지가 있으면 False."""
    if limit is not None and limit < 1:
        raise ValueError("limit은 1 이상이어야 합니다")
    raw_dir = source_path(wg_key) / "messages"
    out_dir = derived_path(wg_key) / "messages"
    log_dir = log_path(wg_key)

    if not raw_dir.exists():
        print(f"  ✗ [{wg_key}] raw 디렉토리 없음: {raw_dir}")
        return False

    raw_files = sorted(raw_dir.rglob("*.json"))
    if limit is not None:
        raw_files = raw_files[:limit]
    if not raw_files:
        print(f"  ✗ [{wg_key}] 원본 메시지 없음: {raw_dir}")
        return False

    print(f"\n{'='*60}")
    print(f"[{wg_key}] 이메일 정제 (인용 제거 + 면책조항 제거)")
    print(f"  원본: {raw_dir}")
    print(f"  출력: {out_dir}")
    print(f"  대상: {len(raw_files)}개")
    if dry_run:
        print("  *** DRY RUN - 파일 저장 안 함 ***")
    print(f"{'='*60}")

    if verify:
        return _verify_results(wg_key, raw_dir, out_dir)

    stats = {
        "total": 0,
        "quote_removed": 0,
        "no_quote": 0,
        "no_body": 0,
        "error": 0,
        "total_raw_chars": 0,
        "total_clean_chars": 0,
    }

    # 병렬 처리
    with ProcessPoolExecutor(max_workers=8) as executor:
        processed = executor.map(process_message, (str(f) for f in raw_files))
        for result, raw_path in zip(processed, raw_files):
            if "error" in result:
                status = "error"
            elif not result.get("body_original") and not result.get("quote_removed"):
                status = "no_body"
            else:
                status = "ok"
            stats["total"] += 1

            if status == "error":
                stats["error"] += 1
                continue

            if status == "no_body":
                stats["no_body"] += 1
            elif result.get("quote_removed"):
                stats["quote_removed"] += 1
            else:
                stats["no_quote"] += 1

            stats["total_raw_chars"] += result.get("body_full_len", 0)
            stats["total_clean_chars"] += result.get("body_original_len", 0)

            if not dry_run:
                # 원본 디렉토리 구조 유지
                rel_path = raw_path.relative_to(raw_dir)
                out_path = out_dir / rel_path
                out_path.parent.mkdir(parents=True, exist_ok=True)
                if out_path.resolve() == raw_path.resolve():
                    raise ValueError(f"정제 출력은 원본과 다른 경로여야 합니다: {out_path}")
                write_json_atomic(out_path, result)

            if stats["total"] % 5000 == 0:
                print(f"  진행: {stats['total']}/{len(raw_files)} | {stats}")

    # 결과 출력
    print(f"\n  ✓ [{wg_key}] 완료:")
    print(f"    총 처리: {stats['total']}")
    print(f"    인용 제거: {stats['quote_removed']} ({stats['quote_removed']*100/max(stats['total'],1):.1f}%)")
    print(f"    인용 없음: {stats['no_quote']} ({stats['no_quote']*100/max(stats['total'],1):.1f}%)")
    print(f"    본문 없음: {stats['no_body']}")
    print(f"    오류: {stats['error']}")

    if stats["total_raw_chars"] > 0:
        reduction = (1 - stats["total_clean_chars"] / stats["total_raw_chars"]) * 100
        raw_mb = stats["total_raw_chars"] / 1024 / 1024
        clean_mb = stats["total_clean_chars"] / 1024 / 1024
        print(f"    원본 텍스트: {raw_mb:.1f}MB → 정제 후: {clean_mb:.1f}MB ({reduction:.1f}% 감소)")

    # 로그 저장
    if not dry_run:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "06_strip_quotes.json"
        write_json_atomic(log_file, stats)
        print(f"    로그: {log_file}")
    return stats["error"] == 0


def _verify_results(wg_key, raw_dir, out_dir):
    """정제 결과 검증: 샘플 비교."""
    import random

    raw_files = list(raw_dir.rglob("*.json"))
    out_files = list(out_dir.rglob("*.json"))

    print(f"\n  검증: raw={len(raw_files)}, processed={len(out_files)}")

    if not out_files:
        print("  ✗ 정제 파일 없음")
        return False

    raw_relative = {f.relative_to(raw_dir) for f in raw_files}
    out_relative = {f.relative_to(out_dir) for f in out_files}
    if raw_relative != out_relative:
        print(f"  ✗ 정제 파일 범위 불일치: 누락={len(raw_relative - out_relative)}, 추가={len(out_relative - raw_relative)}")
        return False

    sample = random.Random(42).sample(sorted(out_files), min(50, len(out_files)))
    issues = []    # 정제 규칙을 어긴 것 — 종료 코드에 넣는다
    warnings = []  # 확인해 볼 만한 것 — 어림 판정이라 종료 코드에 넣지 않는다

    for f in sample:
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
            if not isinstance(data, dict):
                raise ValueError("정제 메시지는 JSON 객체여야 합니다")
            expected = process_message(str(raw_dir / f.relative_to(out_dir)))
            if "error" in expected:
                raise ValueError(expected["error"])
            fields = ("body_plain", "body_original", "body_original_len", "body_full_len",
                      "quote_removed", "quote_boundary", "archive_code", "msg_id", "fetch_status")
            if any(type(data.get(key)) is not type(expected.get(key))
                   or data.get(key) != expected.get(key) for key in fields):
                raise ValueError("현재 원본·정제 규칙과 출력 불일치")
        except (OSError, ValueError) as exc:
            issues.append(f"정제 파일 검증 실패: {f.name}: {exc}")
            continue
        original = data.get("body_original", "")
        full_body = data.get("body_plain") or ""
        quote_removed = data.get("quote_removed", False)

        # 검증 1: 원문이 원본보다 길면 안 됨
        if len(original) > len(full_body):
            issues.append(f"원문 > 원본: {f.name}")

        # 검증 2: 인용 제거 후 원문에 인용 헤더가 남아있으면 안 됨
        if quote_removed and re.search(r'^From:.*\n.*(?:Sent|Date):', original, re.MULTILINE):
            issues.append(f"인용 헤더 잔존: {f.name}")

        # 검증 3: 합의/결정 키워드가 원본에 있었으면 원문에도 있어야 함
        for kw in ['agreed', 'agreement', 'conclusion', 'endorsed']:
            if kw in full_body.lower()[:500] and kw not in original.lower():
                warnings.append(f"키워드 '{kw}' 누락 가능: {f.name}")
                break

    for w in warnings:
        print(f"  ⚠ {w}")
    if issues:
        print(f"  ✗ 이슈 {len(issues)}건:")
        for issue in issues:
            print(f"    - {issue}")
        return False
    print(f"  ✓ {len(sample)}개 표본에서 원문 길이 · 인용 헤더 잔존 이슈 없음")
    return True


def main():
    parser = argparse.ArgumentParser(description='이메일 인용문/면책조항 제거')
    parser.add_argument('--wg', default='RAN1',
                        help='대상 WG (예: RAN1, ALL)')
    parser.add_argument('--dry-run', action='store_true',
                        help='파일 저장 없이 통계만 출력')
    parser.add_argument('--limit', type=positive_int, default=None,
                        help='처리 개수 제한 (테스트용)')
    parser.add_argument('--verify', action='store_true',
                        help='정제 결과 검증 모드')
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]

    invalid = [w for w in targets if w not in WG_LIST_NAMES]
    if invalid:
        print(f"✗ 잘못된 WG 이름: {invalid}")
        return 2

    failed_wgs = [wg for wg in targets
                  if not process_wg(wg, dry_run=args.dry_run, limit=args.limit, verify=args.verify)]
    if failed_wgs:
        print(f"✗ 실패가 있는 WG: {failed_wgs}")
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
