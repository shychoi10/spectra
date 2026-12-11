#!/usr/bin/env python3
"""check_compose_bind_paths.py — Compose의 호스트 bind 경로가 존재하는지 검사한다.

배경
----
bind 경로가 잘못되어도 빈 디렉토리가 생성되면 컨테이너 기동만으로는 문제를
알기 어렵다. 디렉토리 구조를 바꿀 때 상대 경로의 해석 위치도 달라질 수 있으므로,
컨테이너를 실행하기 전에 선언된 호스트 경로가 존재하는지 검사한다.

불변식
------
검사 대상인 bind 경로는 호스트에 이미 존재해야 한다. 경로 오류를 해결할 때는
실제 데이터를 가리키도록 수정한다. 빈 디렉토리를 만드는 것만으로 입력 자료의
위치가 올바르다고 판단할 수는 없다.

검출 대상 (전부 glob 발견 — 대상 목록 하드코딩 없음)
--------------------------------------------------
- `docker-compose*.yml` · `docker-compose*.yaml` · `compose.yml` · `compose.yaml` 전수 (`COMPOSE_PATTERNS`)
- 각 service 의 `volumes:` 중 명시적 `type: bind` 또는 source 가 `.`/`/`/`~` 로 시작하는 항목
- named volume (`neo4j-data:/data`) 은 Docker 관리 자원이라 검사 대상 아님
- `${VAR}`로 시작하는 source는 변수 치환을 수행하지 않으므로 검사에서 제외

상대경로는 compose 파일의 디렉토리 기준으로 해석 (docker compose 규약과 동일).
검사한 bind 가 0건이면 경로 실재를 판정하지 않고 SKIP·exit 0으로 끝낸다.
named volume 만 있는 선언도 이 경우에 해당하며, 성공 표시는 하지 않는다.

사용:
    python3 check_compose_bind_paths.py            # 위반 시 exit 1
    python3 check_compose_bind_paths.py --verbose  # 정상 bind 도 전부 출력

Spec: docs/common/standards/ — data-integrity 정책 참조.
Cycle: Compose 탐색, bind 경로 해석, 호스트 경로 존재 여부 보고.
LLM 호출: 0건. 로컬 YAML과 호스트 경로를 검사한다.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]

COMPOSE_PATTERNS = (
    "docker-compose*.yml",
    "docker-compose*.yaml",
    "compose.yml",
    "compose.yaml",
)

# 탐색 제외 — 운영 자산(대형·gitignored)·외부 의존. compose 파일을 관리하는 경로가 아니다.
EXCLUDED_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".serena",
                 "data", "qdrant_data", "vectordb", "release_package"}


def find_compose_files() -> list[Path]:
    """현재 프로젝트의 compose만 검사한다. 중첩 Git 프로젝트는 자체 호스트가 있다."""
    if not PROJECT_ROOT.is_dir():
        raise RuntimeError(f"프로젝트 디렉토리 없음: {PROJECT_ROOT}")
    def walk_error(error: OSError) -> None:
        raise error
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(PROJECT_ROOT, onerror=walk_error):
        if Path(dirpath) != PROJECT_ROOT and ".git" in (*dirnames, *filenames):
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]
        for f in filenames:
            if any(fnmatch.fnmatch(f, pat) for pat in COMPOSE_PATTERNS):
                found.append(Path(dirpath) / f)
    return sorted(found)


def bind_sources(compose: Path) -> list[tuple[str, str]]:
    """compose 안의 bind mount 를 (service, source) 로 반환.

    docker compose 의 두 표기 모두 처리:
      - short syntax: "src:dst[:opts]"
      - long syntax:  {type: bind, source: ..., target: ...}
    short syntax의 named volume은 제외. 명시적 bind는 상대 경로도 검사한다.
    """
    try:
        doc = yaml.safe_load(compose.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise RuntimeError(f"{compose} 파싱 실패: {exc}") from exc
    if doc is None:
        return []
    if not isinstance(doc, dict):
        raise RuntimeError(f"{compose}: 최상위 선언은 mapping이어야 한다")

    binds: list[tuple[str, str]] = []
    services = doc.get("services", {})
    if not isinstance(services, dict):
        raise RuntimeError(f"{compose}: services는 mapping이어야 한다")
    for svc_name, svc in services.items():
        if not isinstance(svc, dict):
            raise RuntimeError(f"{compose} [{svc_name}]: service는 mapping이어야 한다")
        volumes = svc.get("volumes", [])
        if not isinstance(volumes, list):
            raise RuntimeError(f"{compose} [{svc_name}]: volumes는 list이어야 한다")
        for vol in volumes:
            explicit_bind = False
            if isinstance(vol, str):
                src = vol.split(":", 1)[0]
            elif isinstance(vol, dict):
                if vol.get("type") not in (None, "bind"):
                    continue
                explicit_bind = vol.get("type") == "bind"
                src = vol.get("source", "")
                if not isinstance(src, str) or (explicit_bind and not src):
                    raise RuntimeError(f"{compose} [{svc_name}]: bind source는 비어 있지 않은 문자열이어야 한다")
            else:
                raise RuntimeError(f"{compose} [{svc_name}]: volume은 문자열 또는 mapping이어야 한다")
            if src.startswith("${"):
                continue
            if explicit_bind or src.startswith((".", "/", "~")):
                binds.append((str(svc_name), src))
    return binds


def main() -> int:
    parser = argparse.ArgumentParser(description="compose bind source 실재 검증")
    parser.add_argument("--verbose", action="store_true", help="정상 bind 도 출력")
    args = parser.parse_args()
    try:
        return _run(args)
    except (OSError, UnicodeError, RuntimeError, ValueError) as error:
        print(f"🔴 compose bind 입력 오류: {error}")
        return 1


def _run(args: argparse.Namespace) -> int:

    compose_files = find_compose_files()
    issues: list[str] = []
    checked = 0

    print("=" * 80)
    print("compose bind source 실재 검증")
    print("=" * 80)

    for compose in compose_files:
        rel_compose = compose.relative_to(PROJECT_ROOT)
        for svc, src in bind_sources(compose):
            checked += 1
            resolved = Path(src).expanduser()
            if not resolved.is_absolute():
                resolved = (compose.parent / resolved).resolve()
            if not resolved.exists():
                issues.append(
                    f"{rel_compose} [{svc}] bind source 부재: {src}\n"
                    f"      → 해석 결과: {resolved}"
                )
            elif args.verbose:
                print(f"  ✅ {rel_compose} [{svc}] {src} → {resolved}")

    print(f"\ncompose 파일 {len(compose_files)}개 / bind {checked}건 검사")
    if issues:
        print(f"\n🔴 {len(issues)}건 위반")
        for issue in issues:
            print(f"  - {issue}")
        print("\n조치: bind 를 실데이터 경로로 고칠 것. 빈 디렉토리를 만들어")
        print("      통과시키면 Docker auto-create 와 동일하게 결함을 은폐한다.")
    elif not checked:
        print("\nSKIP: 판정할 bind source 0건 — 경로 실재는 판정하지 않았다")
    else:
        print("\n✅ 모든 bind source 실재")

    print("=" * 80)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
