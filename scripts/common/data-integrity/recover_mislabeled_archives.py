#!/usr/bin/env python3
"""ZIP 확장자로 저장된 다른 압축 형식을 조사하고 복구한다.

Spec: scripts/common/data-integrity/README.md의 아카이브 조사·복구 도구 계약.
원본 `source` 바이트는 유지하고 압축 해제 결과만 `derived`에 생성한다.
LLM 호출은 없다.

`data/corpus/**/source/**/*.zip`을 조사한다. Python의 ZIP 읽기 경로에서 정상적으로
처리되는 파일은 유지하고, 그 밖의 파일은 `7z l` 목록 조회와 `7z t` 내용 검사를
구분한다. 목록 조회 성공만으로 복구 가능하다고 판정하지 않는다. 내용 검사가
성공한 파일만 복구 대상이며, 코덱 미지원·목록 조회 실패·일반 실행 오류는 서로
다른 상태로 기록한다. 빈 목록도 읽기 실패와 구분한다.

기본은 조사만 수행한다. `--apply`는 검증된 대상의 압축을 `derived`로 해제한다.
잘린 다운로드·0바이트·문서나 HTML로 저장된 오류 응답은 별도 원본 확인과
재다운로드 판단이 필요하다. 선택 범위와 미검증·복구 실패는 종료 상태에 반영한다.

`--scope-file`은 선택한 WG·회의와 해당 WG의 TS·TR·CR·메일 범위로 조사를 제한한다.

사용:
    python3 scripts/common/data-integrity/recover_mislabeled_archives.py
    python3 scripts/common/data-integrity/recover_mislabeled_archives.py --apply
    python3 scripts/common/data-integrity/recover_mislabeled_archives.py --apply --scope-file logs/common/bootstrap/scope.json
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic, write_text_atomic  # noqa: E402
#: axis.TREE_LAYOUT이 정의한 corpus 탐색 루트를 사용한다.
CORPUS = axis.tree_root("corpus", root=PROJECT_ROOT)

# 7z 목록의 날짜로 시작하는 행을 항목으로 세고 헤더·요약 행은 제외한다.
ENTRY_LINE = re.compile(rb"^[0-9]{4}-[0-9]{2}-[0-9]{2}", re.M)


def _run7z(args: list[str], timeout: int = 120):
    try:
        return subprocess.run(["7z", *args], capture_output=True, timeout=timeout)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return None


def archive_state(path: Path) -> tuple[str, int]:
    """7z 목록 조회와 내용 검사로 (상태, 항목 수)를 반환한다.

    목록 조회만 성공한 RAR도 지원하지 않는 압축 방식이면 추출할 수 없다.
    `7z t`로 디스크에 쓰지 않고 내용을 검사한 뒤 복구 가능 여부를 구분한다.

        회수가능   : 압축을 실제로 풀 수 있다
        코덱미지원 : 형식은 읽히는데 이 환경의 도구가 그 압축 방식을 모른다
        빈목록     : 아카이브로는 읽히는데 안에 항목이 하나도 없다
        열리지않음 : 현 환경의 7z 목록 조회가 실패한다
        미검증     : 도구 실행 실패 또는 일반 테스트 오류로 원인을 결정하지 못했다

    목록 조회가 성공했지만 항목이 없는 경우와 목록 조회 자체가 실패한 경우를
    구분한다. 후자는 아카이브의 실제 항목 수를 확인한 결과가 아니다.
    """
    cp = _run7z(["l", "-p-", "--", str(path)])
    if cp is None:
        return "미검증", 0
    if cp.returncode != 0:
        return "열리지않음", 0
    n = len(ENTRY_LINE.findall(cp.stdout))
    if n == 0:
        return "빈목록", 0
    t = _run7z(["t", "-p-", "--", str(path)], timeout=300)
    if t is not None and t.returncode == 0:
        return "회수가능", n
    if t is not None and b'unsupported method' in (t.stdout + t.stderr).lower():
        return "코덱미지원", n
    return "미검증", n


def downstream_reads(path: Path) -> tuple[bool, bool]:
    """ZipFile 목록 조회 결과를 (열기 성공 여부, 항목 존재 여부)로 반환한다.

    `is_zipfile()`의 형식 표지 검사와 실제 `ZipFile` 목록 조회는 결과가 다를 수
    있다. 후속 파이프라인과 같은 목록 조회를 사용해 조사 대상에서 제외할지
    결정한다. 항목이 없는 ZIP도 별도 상태로 분류할 수 있도록 두 값을 반환한다.
    내용의 CRC나 각 문서의 판독 가능 여부는 이 함수에서 검사하지 않는다.
    """
    try:
        with zipfile.ZipFile(path) as zf:
            return True, bool(zf.namelist())
    except Exception:
        return False, False


def derived_dir_for(src: Path) -> Path:
    """`.../{WG}/source/{tail}/X.zip` -> `.../{WG}/derived/{tail}/X`.

    슬롯은 WG 뒤에 온다. 경로에서 `source` 자리를 찾아 `derived` 로 바꾸고,
    아카이브 이름(확장자 제외)을 폴더로 삼는다 — 추출기와 같은 규칙이다.
    """
    parts = list(src.parts)
    i = len(parts) - 1 - parts[::-1].index("source")
    return Path(*parts[:i], "derived", *parts[i + 1:-1], src.stem)


def slot_filled(dest: Path) -> bool:
    """derived 슬롯에 내용이 있는가."""
    return dest.is_dir() and any(dest.iterdir())


@functools.lru_cache(maxsize=None)
def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def filled_twin(rec: dict, recoverable: list[dict]) -> str | None:
    """바이트가 같은 다른 회수 대상 가운데 derived 슬롯에 내용이 있는 것의 경로.

    같은 기고가 두 source 자리에 같은 바이트로 들어오는 일이 있다. CR 쪽
    `Rel-*/wg_docs/` 의 회의 문서 ZIP 은 회의 `Docs/` 의 원본과 같은 파일이고,
    CR 추출기는 `Rel-*/TSG/` 만 풀므로 `wg_docs/` 에는 derived 슬롯이 생기지 않는다.
    다른 경로의 source 크기·SHA가 같고 그 derived 디렉터리에 내용이 있으면
    그 source 경로를 반환한다. 폴더 이름으로 동일 문서를 판정하지 않는다.

    이 함수는 다른 슬롯의 내용 존재와 source 바이트 일치만 확인한다.
    derived 문서의 완전성이나 각 사용 코드의 실제 접근 여부는 별도 검사 대상이다.
    """
    me = PROJECT_ROOT / rec["path"]
    for other in recoverable:
        if other["path"] == rec["path"] or other.get("bytes") != rec.get("bytes"):
            continue
        src = PROJECT_ROOT / other["path"]
        if slot_filled(derived_dir_for(src)) and _digest(src) == _digest(me):
            return other["path"]
    return None


SURVEY_BUCKETS = ("recoverable", "undecodable", "dead", "empty", "unverified")
"""survey()의 분류 필드 이름.

검사 게이트와 합성 응답도 이 선언을 참조한다. 필드를 추가할 때 별도로 복제한
목록이 뒤처져 누락이나 KeyError가 발생하지 않도록 한다.
"""


def _checked_path(path: Path) -> Path:
    """프로젝트 안의 실제 경로만 허용한다. 없는 derived 자리는 허용한다."""
    path = path if path.is_absolute() else PROJECT_ROOT / path
    if ".." in path.parts:
        raise ValueError(f"상위 경로 이동은 범위에 쓸 수 없다: {path}")
    try:
        relative = path.relative_to(PROJECT_ROOT)
    except ValueError:
        raise ValueError(f"프로젝트 밖 경로다: {path}") from None
    current = PROJECT_ROOT
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"범위 경로의 심볼릭 링크는 허용하지 않는다: {current}")
    if not path.resolve().is_relative_to(PROJECT_ROOT.resolve()):
        raise ValueError(f"프로젝트 밖으로 이어지는 경로다: {path}")
    return path


def scoped_archives(scope_file: Path) -> list[Path]:
    """범위와 회의 씨앗을 확인한 뒤 선택 source .zip 경로를 전부 검증한다.

    회의는 선택 폴더만 걷는다. TS·TR·CR·메일은 prepare_scope 와 같이 선택 WG
    전체다. 조사·회수를 시작하기 전에 모든 경로를 확인하므로 뒤쪽의 잘못된
    경로를 만나 앞쪽 아카이브만 먼저 회수하는 일이 없다.
    """
    # 독립 무옵션 조사는 bootstrap 의 PyYAML 의존을 새로 요구하지 않는다.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bootstrap"))
    from stage_graph import meeting_names

    scope_file = _checked_path(scope_file)
    scope = json.loads(scope_file.read_text(encoding="utf-8"))
    if not isinstance(scope, dict):
        raise ValueError("범위 파일은 JSON 객체여야 한다")
    wgs, meetings = scope.get("wgs"), scope.get("meetings")
    allowed = axis.wgs_in(("RAN",), include_plenary=True)
    if (not isinstance(wgs, list) or not wgs
            or any(not isinstance(wg, str) or wg not in allowed for wg in wgs)
            or len(set(wgs)) != len(wgs)):
        raise ValueError("범위의 wgs 는 중복 없는 RAN WG 목록이어야 한다")
    meeting_wgs = {wg for wg in wgs if wg != "TSG_RAN"}
    if not isinstance(meetings, dict) or set(meetings) != meeting_wgs:
        raise ValueError("회의 목록의 WG 와 선택 WG 가 일치하지 않는다")
    written = scope.get("written")
    if not isinstance(written, dict):
        raise ValueError("범위의 written 씨앗 해시 목록이 없다")
    roots = []
    for wg in wgs:
        if wg in meeting_wgs:
            names = meetings[wg]
            prefix = f"TSGR{wg.removeprefix('RAN')}_"
            if (not isinstance(names, list) or not names
                    or any(not isinstance(name, str)
                           or re.fullmatch(re.escape(prefix) + r"_?[0-9]+[A-Za-z0-9_-]*", name) is None
                           for name in names)
                    or len(set(names)) != len(names)):
                raise ValueError(f"{wg}: 회의 폴더 이름이 유효하지 않다")
            source = axis.tree_path("corpus", wg=wg, doc_type="meetings",
                                    slot="source", root=PROJECT_ROOT)
            seed = _checked_path(source / "meeting_list.txt")
            content = seed.read_bytes()
            if meeting_names(content.decode("utf-8"), wg) != names:
                raise ValueError(f"{wg}: 범위의 회의 목록과 실제 씨앗이 다르다")
            # prepare_scope 는 이미 의미가 같은 씨앗을 유지할 때 새 written 행을
            # 만들지 않는다. 기록이 있으면 정규화 전 원바이트 해시도 확인한다.
            expected = written.get(seed.relative_to(PROJECT_ROOT).as_posix())
            if expected is not None and expected != hashlib.sha256(content).hexdigest():
                raise ValueError(f"{wg}: 회의 씨앗 해시가 다르다")
            roots.extend(source / name for name in names)
        roots.extend(axis.tree_path("corpus", wg=wg, doc_type=kind,
                                    slot="source", root=PROJECT_ROOT)
                     for kind in ("TS", "TR", "change-requests"))
        roots.append(axis.tree_path("corpus", wg=wg, track="email",
                                    slot="source", root=PROJECT_ROOT))

    def walk_error(error):
        raise error

    archives = []
    for source in roots:
        source = _checked_path(source)
        if not source.exists():
            continue  # 공식 빈 별칭 등 source 폴더가 생기지 않는 회의도 있다.
        if not source.is_dir():
            raise ValueError(f"source 자리가 디렉터리가 아니다: {source}")
        for directory, dirs, files in os.walk(source, followlinks=False, onerror=walk_error):
            for name in sorted(dirs + files):
                path = _checked_path(Path(directory) / name)
                if name in files and name.endswith(".zip"):
                    if not path.is_file():
                        raise ValueError(f"아카이브가 일반 파일이 아니다: {path}")
                    _checked_path(derived_dir_for(path))
                    archives.append(path)
    return sorted(archives)


def survey(limit: int | None = None, *, scope_file: Path | None = None) -> dict:
    """선택 범위 또는 코퍼스의 ZIP을 읽기·복구 상태별로 분류한다.

    ZipFile 목록 조회가 성공하고 항목이 있는 파일은 제외한다.
    그 밖의 파일은 0바이트·7z 내용 검사 결과를 기준으로 분류한다.
    """
    recoverable, undecodable, dead, empty, unverified, scanned = [], [], [], [], [], 0
    sources = scoped_archives(scope_file) if scope_file is not None else CORPUS.rglob("*.zip")
    for src in sources:
        if "source" not in src.parts:
            continue
        scanned += 1
        opened, has_members = downstream_reads(src)
        if opened and has_members:
            continue                          # 하류가 이미 읽어 낸다
        size = src.stat().st_size
        rec = {"path": str(src.relative_to(PROJECT_ROOT)), "bytes": size}
        if size == 0:
            dead.append({**rec, "why": "0바이트"})
            continue
        state, n = archive_state(src)
        rec["entries"] = n
        if state == "회수가능":
            recoverable.append(rec)
        elif state == "코덱미지원":
            undecodable.append({**rec, "why": "코덱 미지원(형식은 읽히나 풀리지 않음)"})
        elif state == "빈목록":
            empty.append({**rec, "why": "아카이브는 열리나 항목이 0"})
        elif state == "미검증":
            unverified.append({**rec, "why": "도구 실행 실패 또는 테스트 오류 — 원인 추가 확인 필요"})
        else:
            dead.append({**rec, "why": "현 환경의 7z 목록 조회 실패"})
        if limit and len(recoverable) >= limit:
            break
    buckets = {"recoverable": recoverable, "undecodable": undecodable,
               "dead": dead, "empty": empty, "unverified": unverified}
    assert set(buckets) == set(SURVEY_BUCKETS), "칸 선언과 조립이 어긋났다"
    return {"scanned": scanned, **buckets}


def recover(rec: dict, apply: bool, recoverable: list[dict] = ()) -> str:
    """한 아카이브를 derived 슬롯으로 푼다. 이미 내용이 있거나 같은 바이트의 사본이
    풀려 있으면(`filled_twin`) 건드리지 않는다."""
    src = PROJECT_ROOT / rec["path"]
    dest = derived_dir_for(src)
    if slot_filled(dest):
        return "이미있음"
    if filled_twin(rec, list(recoverable)):
        return "사본이풀려있음"
    if not apply:
        return "회수예정"
    created = not dest.exists()
    dest.mkdir(parents=True, exist_ok=True)

    def clean_partial():
        if created:
            shutil.rmtree(dest)
        else:
            # 이미 내용이 있는 슬롯은 위에서 건너뛰므로, 이 항목들은 이번 회수 산출이다.
            for path in dest.iterdir():
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink()

    try:
        try:
            cp = subprocess.run(["7z", "x", "-p-", "-y", f"-o{dest}", "--", str(src)],
                                capture_output=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired):
            cp = None
        complete = cp is not None and cp.returncode == 0 and any(dest.iterdir())
    except BaseException:
        clean_partial()
        raise
    if not complete:
        clean_partial()
        return "실패"
    return "회수"


def main() -> int:
    ap = argparse.ArgumentParser(description="확장자가 거짓인 source 아카이브 회수")
    ap.add_argument("--apply", action="store_true", help="실제로 회수한다 (기본: 조사만)")
    ap.add_argument("--ledger", help="결과를 TSV 원장으로 남길 경로")
    ap.add_argument("--json", help="조사 결과를 JSON 으로 남길 경로")
    ap.add_argument("--scope-file", type=Path,
                    help="구축 범위 JSON: 선택 WG 와 회의 폴더만 조사·회수한다")
    args = ap.parse_args()

    if not CORPUS.exists():
        print(f"[FAIL] 코퍼스 경로 없음: {CORPUS}")
        return 1

    try:
        s = survey(scope_file=args.scope_file)
    except (ValueError, OSError) as exc:
        print(f"[FAIL] 범위 조사 거절: {exc}", file=sys.stderr)
        return 1
    if s["scanned"] == 0:
        print(f"[FAIL] source 슬롯 .zip 을 하나도 훑지 못했다 ({CORPUS}).")
        print("       '이상 0' 이 아니라 '검사 대상 0' 이다.")
        return 1

    print(f"훑은 source .zip: {s['scanned']:,}")
    print(f"  회수 가능(7z 가 푼다) : {len(s['recoverable'])}")
    print(f"  코덱 미지원           : {len(s['undecodable'])}")
    print(f"  빈 목록(항목 0)       : {len(s['empty'])}")
    print(f"  0바이트/목록 열람 실패 : {len(s['dead'])}")
    print(f"  원인 미검증           : {len(s['unverified'])}")

    rows = []
    for rec in s["recoverable"]:
        st = recover(rec, args.apply, s["recoverable"])
        rows.append((st, rec["path"], rec["bytes"], rec.get("entries", "")))
    for rec in s["undecodable"] + s["empty"] + s["dead"] + s['unverified']:
        rows.append((rec["why"], rec["path"], rec["bytes"], rec.get("entries", "")))

    counts: dict[str, int] = {}
    for st, *_ in rows:
        counts[st] = counts.get(st, 0) + 1
    print("\n판정:")
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"    {k:<24} {v:>5}")

    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(Path(args.json), s)
    if args.ledger:
        p = Path(args.ledger)
        p.parent.mkdir(parents=True, exist_ok=True)
        text = "판정\t경로\t바이트\t항목수\n" + "".join(
            "\t".join(str(x) for x in r) + "\n" for r in sorted(rows))
        write_text_atomic(p, text)
        print(f"\n원장: {p}")
    return 1 if s['unverified'] or counts.get("실패", 0) else 0


if __name__ == "__main__":
    sys.exit(main())
