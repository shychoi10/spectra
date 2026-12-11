#!/usr/bin/env python3
"""
워크스페이스 배치·명명 규약 자동 감사 (코드 강제 — 선언만으로는 재발 방지 불가)
==============================================================================

규약 SoT: docs/directory-structure.md §6 + docs/cleanup-guide.md §6b.
weekly_audit cron에서 실행. 검사 항목:

  1. 루트 화이트리스트 — 표준 메타 5종 + 허용 디렉토리 외 항목 금지
  2. data/ 최상위 — data_raw·data_processed만 (data_extracted 폐지)
  3. data_raw 카테고리 루트 — 카탈로그 truth 외 잡파일(.bak/.tmp/.log 등) 금지
  4. data 트리 임시파일 — *.part/*.aria2/nohup.out 금지 (.tmp은 원본 첨부명에
     존재하므로 data_raw/emails·data_processed 제외)
  5. .md 배치 — docs/ 밖 .md 금지 (루트 COLLECTION_RULES/README 제외)
  6. docs 명명 — kebab-case, ALL-CAPS 금지(README.md·3GPP WG 식별자 예외),
     버전 접미사 금지
  7. src/scripts — 카테고리 화이트리스트, snake_case, 산출물(.log/.bak 등) 금지,
     버전 접미사 금지, 단계 번호 체계(NN[b]_동사구[_tsg].py — 번호는 디렉토리 내
     유일·동일 번호는 TSG 변형만, 복수형 _rans/_sas/_cts 금지)
  8. logs 구조·명명 — 최상위 화이트리스트. 시점 산출물(카테고리 직하·audit·cron)은
     {작업}_{범위}_{YYYYMMDD_HHMMSS} 타임스탬프+확장자 필수, WG 단위 디렉토리의
     현행 상태 파일(덮어쓰기 매니페스트)은 고정명+확장자 (예외: changes_summary.txt,
     타임스탬프 디렉토리 내부)

Exit code: 0=PASS, 1=FAIL
Output: logs/audit/workspace_conventions_{timestamp}.json
"""
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / 'scripts/common/common'))
from atomic_io import write_json_atomic  # noqa: E402

BASE = Path(__file__).resolve().parents[3]

ROOT_FILES = {'COLLECTION_RULES.md', 'README.md', 'pyproject.toml', 'uv.lock', '.gitignore'}
ROOT_DIRS = {'data', 'docs', 'src', 'logs',
             'ontology_study', 'patent',          # 별도 프로젝트 (규약 미적용)
             '.venv', '.claude', '.git'}          # 도구 설정
SCRIPT_CATEGORIES = {'audit', 'change-requests', 'cron', 'emails',
                     'extract', 'meetings', 'specs', 'survey'}
LOG_TOPDIRS = SCRIPT_CATEGORIES | {'audit', 'cron'}
CR_ROOT_FILES_RE = re.compile(r'^portal_data_all_(ct|ran)\.json$')
SPEC_ROOT_FILES = {'spec_master_list.csv', 'spec_release_index.csv'}

# 우리가 붙이는 서술형 토큰의 버전·상태 접미사 (3GPP 원본 파일명엔 미적용)
VERSION_SUFFIX_RE = re.compile(r'[_-](v\d+|final|old|new|backup|copy)(?=\.|$)', re.I)
TIMESTAMP_RE = re.compile(r'_\d{8}_\d{6}\.(log|json|jsonl|txt|csv)(\.gz)?$')
WG_DIR_RE = re.compile(r'^(RAN[1-5]|CT[1346]|TSG_(RAN|CT))$')
DOCS_NAME_RE = re.compile(r'^[a-z0-9][a-z0-9.-]*\.md$')
WG_DOC_RE = re.compile(r'^(RAN[1-5]|CT[1346]|TSG_(RAN|CT))\.md$')
SNAKE_RE = re.compile(r'^[a-z0-9][a-z0-9._]*\.(py|sh)$')
STEP_RE = re.compile(r'^(\d{2}[a-z]?)_(.+)\.py$')
TSG_VARIANT_RE = re.compile(r'_(ran|ct)$')
PLURAL_TSG_RE = re.compile(r'_(rans|cts)\.(py|sh)$')


def check_root(failures):
    for p in BASE.iterdir():
        if p.is_dir():
            if p.name not in ROOT_DIRS:
                failures.append(f"루트 비허용 디렉토리: {p.name}/")
        elif p.name not in ROOT_FILES:
            failures.append(f"루트 비허용 파일: {p.name}")


def check_data(failures):
    top = {p.name for p in (BASE / 'data').iterdir() if p.is_dir()}
    for extra in top - {'data_raw', 'data_processed'}:
        failures.append(f"data/ 비허용 최상위: {extra}/ (data_extracted는 폐지됨)")

    for cat in ['emails', 'meetings', 'change-requests', 'specs']:
        root = BASE / 'data/data_raw' / cat
        if not root.exists():
            failures.append(f"data_raw 카테고리 부재: {cat}")
            continue
        for p in root.iterdir():
            if p.is_dir():
                if p.name not in {'tsg_ran', 'tsg_ct', 'plenary'}:
                    failures.append(f"{cat}/ 비허용 디렉토리: {p.name}/")
            else:
                ok = (cat == 'change-requests' and CR_ROOT_FILES_RE.match(p.name)) or \
                     (cat == 'specs' and p.name in SPEC_ROOT_FILES)
                if not ok:
                    failures.append(f"{cat}/ 루트 잡파일 (truth 외 금지): {p.name}")

    # 임시파일 (.tmp은 첨부 원본명에 실존하므로 part/aria2/nohup만)
    for pat in ('*.part', '*.aria2', 'nohup.out'):
        hits = [str(p.relative_to(BASE)) for p in (BASE / 'data').rglob(pat)]
        if hits:
            failures.append(f"data 트리 임시파일 {pat}: {len(hits)}개 (예: {hits[:3]})")


def check_md_placement(failures):
    for d in ('src', 'logs'):
        for p in (BASE / d).rglob('*.md'):
            failures.append(f".md는 docs/만: {p.relative_to(BASE)}")


def check_docs_naming(failures):
    for p in (BASE / 'docs').rglob('*.md'):
        name = p.name
        # WG 카탈로그·자동생성 _summary·표준 인덱스명 README.md는 예외
        if WG_DOC_RE.match(name) or name.startswith('_') or name == 'README.md':
            continue
        if not DOCS_NAME_RE.match(name):
            failures.append(f"docs 명명 위반 (kebab-case 아님): {p.relative_to(BASE)}")
        if VERSION_SUFFIX_RE.search(name):
            failures.append(f"docs 버전 접미사 금지: {p.relative_to(BASE)}")


def check_src(failures):
    scripts = BASE / 'src/scripts'
    for p in scripts.iterdir():
        if p.is_dir() and p.name != '__pycache__' and p.name not in SCRIPT_CATEGORIES:
            failures.append(f"src/scripts 비허용 카테고리: {p.name}/")
        if p.is_file():
            failures.append(f"src/scripts 직하 파일 금지: {p.name}")
    steps = {}  # (디렉토리, 번호) → {tsg 접미사 제거한 동사구}
    for p in scripts.rglob('*'):
        if not p.is_file() or '__pycache__' in p.parts:
            continue
        if p.suffix in ('.log', '.bak', '.tmp', '.part') or p.name == 'nohup.out':
            failures.append(f"src 내 산출물/임시 금지: {p.relative_to(BASE)}")
        elif p.suffix in ('.py', '.sh'):
            if not SNAKE_RE.match(p.name):
                failures.append(f"src 명명 위반 (snake_case 아님): {p.relative_to(BASE)}")
            if VERSION_SUFFIX_RE.search(p.stem):
                failures.append(f"src 버전 접미사 금지: {p.relative_to(BASE)}")
            if PLURAL_TSG_RE.search(p.name):
                failures.append(f"src TSG 복수형 접미사 금지 (_ran/_ct 단수로): {p.relative_to(BASE)}")
            m = STEP_RE.match(p.name)
            if m:
                stem = TSG_VARIANT_RE.sub('', m.group(2))
                steps.setdefault((p.parent, m.group(1)), set()).add(stem)
    # 같은 단계 번호에 서로 다른 동사구 = 번호 충돌 (TSG 변형만 허용)
    for (d, num), stems in steps.items():
        if len(stems) > 1:
            failures.append(
                f"src 단계 번호 충돌: {d.relative_to(BASE)}/{num}_* 에 동사구 {len(stems)}종 {sorted(stems)}")


def check_logs(failures):
    logs = BASE / 'logs'
    for p in logs.iterdir():
        if p.is_dir() and p.name not in LOG_TOPDIRS:
            failures.append(f"logs 비허용 최상위 디렉토리: {p.name}/")
        if p.is_file():
            failures.append(f"logs 직하 파일 금지: {p.name}")
    ts_dir_re = re.compile(r'\d{8}_\d{6}Z?')
    for p in logs.rglob('*'):
        if not p.is_file():
            continue
        rel = p.relative_to(logs)
        # 타임스탬프 디렉토리(run 묶음) 내부와 append 전용 누적 파일은 예외
        if any(ts_dir_re.search(part) for part in rel.parts[:-1]):
            continue
        if p.name in ('changes_summary.txt',):
            continue
        # WG 단위 디렉토리 내부 = 현행 상태 파일 (덮어쓰기 매니페스트) — 확장자만 필수
        if any(WG_DIR_RE.match(part) for part in rel.parts[:-1]):
            if not p.suffix:
                failures.append(f"logs 확장자 없는 파일: {rel}")
            continue
        # 시점 산출물 영역 (카테고리 직하·audit·cron) — 타임스탬프+확장자 필수
        if not TIMESTAMP_RE.search(p.name):
            failures.append(f"logs 명명 위반 (타임스탬프/확장자): {rel}")


def main():
    print("=" * 80)
    print("워크스페이스 배치·명명 규약 감사")
    print(f"Time: {datetime.now()}")
    print("=" * 80)

    failures = []
    for check in (check_root, check_data, check_md_placement,
                  check_docs_naming, check_src, check_logs):
        try:
            check(failures)
        except OSError as exc:
            failures.append(f"검사 경로 읽기 실패 ({check.__name__}): {exc}")

    verdict = 'FAIL' if failures else 'PASS'
    out = BASE / f'logs/audit/workspace_conventions_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out, {'verified_at': datetime.now().isoformat(), 'verdict': verdict,
                            'failures': failures})

    if failures:
        print(f"\n✗ FAIL ({len(failures)}건):")
        for msg in failures[:50]:
            print(f"  - {msg}")
        if len(failures) > 50:
            print(f"  ... 외 {len(failures) - 50}건 (리포트 참조)")
    else:
        print("\n✓ PASS — 루트·data·docs·src·logs 배치/명명 전 항목 규약 준수")
    print(f"리포트: {out}")
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
