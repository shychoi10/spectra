"""CR TSG 문서 다운로드·재시도·압축 무결성 검사를 공통으로 수행한다.

Spec: scripts/tsg/RAN/formal/common/README.md (WG별 진입점과 공통 구현).
Ontology: ontology/schema/tdoc-ontology.ttl; CR 파싱에 사용할 원본을 준비한다.
Cycle: 목록 확인, 다운로드, 완료·ZIP 무결성 확인, 임시 입력 정리.
배경: WG별 빈 목록 처리 정책을 유지하며 다운로드 실행을 한 곳에서 관리한다.
사용: 각 WG phase-0/change-requests/03_download_with_aria2c.py에서 호출한다.
LLM 호출: 없음.

WG 진입점은 원본 경로와 빈 목록 처리 정책을 명시한다. 공유 파일 분리와
설치·목록 점검 함수는 콜백으로 전달해 운영 환경과 격리 시험에서 대체한다.
"""
import hashlib
import os
import re
import subprocess
import tempfile
import zipfile
import zlib
from pathlib import Path
from datetime import datetime
import sys

_ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(_ROOT / "scripts" / "common" / "common"))
import zip_names  # noqa: E402 — 항목 이름이 중앙 목록과 지역 머리에서 다른 zip 도 내용을 읽는다
import archive_head  # noqa: E402 — `.zip` 이름 파일의 실제 형식을 머리 바이트로 가른다


_RELEASE_DIR = re.compile(r"^Rel-(\d+)$")


def discover_releases(source_base: Path):
    """source_base 아래 Rel-N(N>=15) 폴더 이름을 번호 차례로 돌려준다.

    CR 목록의 릴리스 범위는 Rel-15 이상 전부이고 상한을 두지 않는다. 폴더는 crawl_by_spec.py --wg WG 실행이 만든다.
    """
    if not source_base.is_dir():
        return []
    found = []
    for p in source_base.iterdir():
        m = _RELEASE_DIR.match(p.name)
        if m and p.is_dir() and int(m.group(1)) >= 15:
            found.append((int(m.group(1)), p.name))
    return [name for _, name in sorted(found)]


def check_aria2c():
    """aria2c 설치 여부 확인"""
    try:
        result = subprocess.run(['which', 'aria2c'],
                              capture_output=True, text=True, check=True)
        aria2c_path = result.stdout.strip()
        print(f"✓ aria2c found: {aria2c_path}")
        return True
    except subprocess.CalledProcessError:
        print("✗ aria2c not found!")
        print("\nPlease install aria2c first:")
        print("  sudo apt install -y aria2")
        return False


def count_files_to_download(input_file):
    """다운로드할 파일 수 카운트"""
    if not Path(input_file).exists():
        return 0

    with open(input_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    return sum(1 for line in lines if line.startswith('http'))


def archive_damage(path: Path) -> str | None:
    """받은 `path` 가 온전하지 않으면 그 사유, 아니면 None.

    형식은 확장자가 아니라 머리 바이트로 가른다(`archive_head.sniff`). 이름이 `.zip` 인 파일이
    0바이트이거나, 서버가 파일 대신 돌려준 웹 응답(HTML·XML)이거나, ZIP · 7z · RAR 어느 서명도
    아니고 zipfile 도 읽지 못하면 받은 것으로 치지 않는다 — 그 사유를 돌려주어 다시 받을 목록에
    오르게 한다(`archive_head.download_failure`). `.zip` 이름의 7z 는 `7z t` 로, RAR 는 7z 에 해제
    코덱이 없어 libarchive 로(`archive_head.rar_readable`) 끝까지 읽어 본다.
    이름이 `.zip` 이 아닌 파일은 ZIP 형식일 때만 검사하고 나머지 형식은 담긴 검사값이 없어 None 이다.

    파이썬 zipfile 이 읽지 못한다고 깨진 것은 아니다. 항목 이름이 중앙 목록과 지역 머리에서 다른
    zip 은 표준 `testzip()` 이 멈추지만 내용은 온전하다 — 그래서 `zip_names.testzip` 으로 읽는다.
    Deflate64(압축 방식 9)는 zipfile 이 풀지 못하고, 온전한 zip 한 벌 뒤에 더 길던 다른 판의
    꼬리(중앙 목록과 끝 기록)가 남은 zip 은 zipfile 이 꼬리의 중앙 목록을 읽어 CRC 불일치로 읽는다.
    그래서 zipfile 이 거부한 파일은 7z 로 한 번 더 시험해(`7z t`) 종료코드 0 이면 온전한 것으로 본다.
    두 판이 이어 붙은 파일과 잘린 파일은 7z 도 거부한다. 7z 를 부르지 못하거나 시간 안에 끝나지
    않으면 zipfile 의 판정을 따른다.
    """
    try:
        kind = archive_head.sniff(path)
    except OSError as e:
        return f"{type(e).__name__}: {e}"
    if archive_head.expects_archive(path):
        failure = archive_head.download_failure(kind, path)
        if failure is not None:
            return failure
        if kind == "rar":
            # 읽을 도구가 없으면(None) 판정하지 않는다 — 도구 부재를 손상으로 읽지 않는다.
            return "RAR 를 끝까지 읽지 못함" if archive_head.rar_readable(path) is False else None
        if kind == "7z":
            try:
                cp = subprocess.run(["7z", "t", "-p-", "--", str(path)],
                                    capture_output=True, timeout=600)
            except (subprocess.TimeoutExpired, OSError):
                return None
            return None if cp.returncode == 0 else "7z 시험 실패"
    elif kind != "zip":
        return None
    try:
        with zipfile.ZipFile(path) as z:
            bad = zip_names.testzip(z)
        if bad is None:
            return None
        why = f"CRC 불일치 {bad}"
    except (OSError, zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError,
            RuntimeError, ValueError) as e:
        why = f"{type(e).__name__}: {e}"
    try:
        cp = subprocess.run(["7z", "t", "-p-", "--", str(path)], capture_output=True, timeout=600)
    except (subprocess.TimeoutExpired, OSError):
        return why
    return None if cp.returncode == 0 else why


def intact(path: Path) -> bool:
    """`archive_damage` 가 사유를 내지 않으면 참."""
    return archive_damage(path) is None


def pending_entries(input_file: Path) -> tuple[list[str], int, int]:
    """입력 파일의 항목 가운데 이번에 받을 것(입력 형식 그대로의 줄 묶음), 건너뛴 수, 지운 수.

    목적지에 온전한 파일이 있고 `.aria2` 제어 파일이 없으면 뺀다. 받다 만 자리(제어 파일이 남음)와
    온전하지 않은 파일은 지우고 받을 목록에 넣는다. 이어 받기는 남은 바이트를 원격의 앞부분으로
    여겨, 원격이 같은 이름으로 다시 올라온 파일이면 옛 판 앞부분과 새 판 나머지를 이어 붙인다 —
    그래서 이어 받지 않고 처음부터 받는다.
    """
    blocks: list[list[str]] = []
    with open(input_file, "r", encoding="utf-8") as fh:
        for raw in fh:
            if not raw.strip():
                continue
            if raw.startswith("http"):
                blocks.append([raw])
            elif blocks:
                blocks[-1].append(raw)
    pending: list[str] = []
    skipped = removed = 0
    for block in blocks:
        opts = dict(line.strip().split("=", 1) for line in block[1:] if "=" in line)
        if "dir" not in opts or "out" not in opts:
            pending.extend(block)
            continue
        target = Path(opts["dir"]) / opts["out"]
        control = target.with_name(target.name + ".aria2")
        if target.is_file() and not control.exists() and intact(target):
            skipped += 1
            continue
        for p in (target, control):
            if p.is_file():
                p.unlink()
                removed += 1
        pending.extend(block)
    return pending, skipped, removed


def pending_targets(pending: list[str]) -> list[Path]:
    """받을 목록 줄 묶음에 적힌 목적지."""
    out: list[Path] = []
    cur_dir = None
    for line in pending:
        line = line.strip()
        if line.startswith("http"):
            cur_dir = None
        elif line.startswith("dir="):
            cur_dir = line[4:]
        elif line.startswith("out=") and cur_dir:
            out.append(Path(cur_dir) / line[4:])
    return out


def pending_sources(pending: list[str]) -> dict[Path, str]:
    """받을 목록 줄 묶음의 {목적지: URL}."""
    out: dict[Path, str] = {}
    url = cur_dir = None
    for line in pending:
        line = line.strip()
        if line.startswith("http"):
            url, cur_dir = line, None
        elif line.startswith("dir="):
            cur_dir = line[4:]
        elif line.startswith("out=") and cur_dir and url:
            out[Path(cur_dir) / line[4:]] = url
    return out


def fetch_fresh(url: str, dest: Path) -> bool:
    """`url` 을 연결 하나로 처음부터 받아 `dest` 에 쓴다. 종료코드 0 이고 파일이 생겼을 때만 성공이다."""
    cmd = [
        "aria2c",
        "--continue=false",
        "--allow-overwrite=true",
        "--auto-file-renaming=false",
        "--max-connection-per-server=1",
        "--split=1",
        "--max-tries=5",
        "--retry-wait=3",
        "--timeout=60",
        "--connect-timeout=30",
        "--console-log-level=warn",
        "--summary-interval=0",
        f"--dir={dest.parent}",
        f"--out={dest.name}",
        url,
    ]
    try:
        cp = subprocess.run(cmd, capture_output=True, timeout=1800)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return cp.returncode == 0 and dest.is_file()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def settle_damaged(damaged: list[tuple[Path, str]], sources: dict[Path, str],
                   fetch=fetch_fresh) -> tuple[list[Path], list[tuple[Path, str]], list[tuple[Path, str]]]:
    """깨진 것으로 읽힌 받은 파일을 처음부터 한 번 더 받아 성질을 가른다.

    돌려주는 것: (다시 받아 온전해진 자리, 원격 판이 깨진 자리와 사유, 지운 자리와 사유).
    다시 받은 판이 온전하면 그 판으로 바꾼다. 다시 받은 판도 깨져 있고 바이트가 첫 판과 같으면
    원격에 올라 있는 판 자체가 깨진 것이다 — 지우고 실패로 끝내면 다음 실행이 같은 바이트를 또
    받아 또 지운다. 그런 파일은 남기고 경고만 낸다. 두 판의 바이트가 다르면 받는 길이 흔들린
    것이므로 지우고 실패로 둔다. 남긴 파일은 다음 실행의 `pending_entries` 가 다시 받을 목록에
    넣으므로, 실행마다 두 번 받고 같은 결론으로 남는다.
    """
    repaired: list[Path] = []
    upstream: list[tuple[Path, str]] = []
    failed: list[tuple[Path, str]] = []
    for target, why in damaged:
        # 같은 파일 시스템에 받아야 os.replace 로 바꿀 수 있다.
        with tempfile.TemporaryDirectory(prefix=".refetch-", dir=target.parent) as tmp:
            fresh = Path(tmp) / target.name
            got = target in sources and fetch(sources[target], fresh)
            if got and archive_damage(fresh) is None:
                os.replace(fresh, target)
                repaired.append(target)
                continue
            if got and file_sha256(fresh) == file_sha256(target):
                upstream.append((target, why))
                continue
        target.unlink()
        failed.append((target, why))
    return repaired, upstream, failed


def download_with_aria2c(input_file, log_file, desc, *, prepare_targets,
                         allow_empty: bool = False):
    """aria2c로 파일 다운로드"""
    print(f"\n{'='*80}")
    print(f"{desc}")
    print(f"{'='*80}")

    if not Path(input_file).exists():
        print(f"✗ Input file not found: {input_file}")
        print("  Run 02_generate_download_list.py first")
        return False

    file_count = count_files_to_download(input_file)

    if file_count == 0:
        if allow_empty:
            print("✓ No files to download (already up to date)")
            return True
        print("✗ 다운로드 목록에 주소가 없습니다. 02_generate_download_list.py 결과를 확인하세요.")
        return False

    print(f"Files to download: {file_count}")
    print(f"Input file: {input_file}")
    print(f"Log file: {log_file}")
    print(f"\n{'='*80}")
    print("Starting download...")
    print(f"{'='*80}\n")

    pending, skipped, removed = pending_entries(Path(input_file))
    print(f"이미 온전히 받은 것: {skipped} · 처음부터 다시 받으려고 지운 자리: {removed}")
    if not pending:
        print("✓ 받을 것이 없다")
        return True
    # aria2 는 --log 에 덧붙인다. 고정 이름 로그가 실행마다 INFO 기록을 쌓지 않도록 받기 직전에
    # 지난 실행의 로그를 지운다 — 남는 것은 이번 실행의 기록이다.
    Path(log_file).unlink(missing_ok=True)
    pending_file = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tmp:
            pending_file = Path(tmp.name)
            tmp.writelines(pending)
        freed = prepare_targets(pending_file)
    except OSError as exc:
        if pending_file is not None:
            pending_file.unlink(missing_ok=True)
        print(f"✗ 다운로드 준비 실패: {exc}")
        return False
    except BaseException:
        if pending_file is not None:
            pending_file.unlink(missing_ok=True)
        raise
    if freed:
        print(f"받기 전 공유 끊음: {freed}자리")

    # aria2c 명령 구성
    cmd = [
        "aria2c",
        f"--input-file={pending_file}",
        "--max-connection-per-server=16",
        "--split=5",
        "--max-concurrent-downloads=20",
        "--min-split-size=1M",
        # 이어 받지 않는다. 받다 만 자리는 pending_entries 가 지웠다.
        "--continue=false",
        "--auto-file-renaming=false",
        "--allow-overwrite=true",
        "--max-tries=5",
        "--retry-wait=3",
        "--timeout=60",
        "--connect-timeout=30",
        "--console-log-level=notice",
        "--summary-interval=60",
        f"--log={log_file}",
        "--log-level=info"
    ]

    try:
        subprocess.run(cmd, check=True)
        targets = pending_targets(pending)
        missing = [target for target in targets if not target.is_file()]
        if missing:
            for target in missing:
                print(f"✗ 다운로드 완료 후 파일이 없습니다: {target}")
            return False
        # 받은 ZIP 형식 파일은 CRC 까지 읽는다. 깨진 것은 처음부터 한 번 더 받아
        # 받는 길의 탈인지 원격 판의 탈인지 가른다(settle_damaged).
        damaged = []
        for target in targets:
            why = archive_damage(target)
            if why is not None:
                damaged.append((target, why))
        repaired, upstream, failed = settle_damaged(damaged, pending_sources(pending))
        for target in repaired:
            print(f"다시 받아 온전해짐: {target}")
        for target, why in upstream:
            print(f"⚠ 원격 판이 깨져 있어 그대로 둠(다시 받은 판과 바이트가 같음): {target} ({why})")
        for target, why in failed:
            print(f"✗ 받은 파일이 온전하지 않아 지움: {target} ({why})")
        if failed:
            raise subprocess.CalledProcessError(1, cmd)
        print(f"\n{'='*80}")
        print(f"✓ {desc} completed successfully!")
        print(f"{'='*80}")
        return True

    except OSError as e:
        print(f"✗ 다운로드 실행 또는 파일 검사 실패: {e}")
        return False

    except subprocess.CalledProcessError as e:
        print(f"\n{'='*80}")
        print(f"✗ Download failed with exit code {e.returncode}")
        print(f"{'='*80}")
        print(f"\nCheck log file for details: {log_file}")
        return False

    except KeyboardInterrupt:
        print("\n\n⚠ Download interrupted by user")
        print("You can resume by running this script again")
        print("다시 실행하면 받다 만 자리는 지우고 처음부터 받는다")
        return False

    finally:
        pending_file.unlink(missing_ok=True)


def run(wg: str, source_base: Path, logs_dir: Path, *, check_aria2c,
        discover_releases, download_with_aria2c):
    print("="*80)
    print(f"{wg} Change Request TSG TDoc Downloader with aria2c")
    print("="*80)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80)

    # aria2c 확인
    if not check_aria2c():
        return 1

    # 입력 파일 경로
    tsg_input = logs_dir / "aria2c_input_tsg.txt"
    tsg_log = logs_dir / "aria2c_download_tsg.log"

    # 출력 디렉토리 생성
    for release in discover_releases():
        (source_base / release / "TSG").mkdir(parents=True, exist_ok=True)

    # TSG TDoc 다운로드
    success_tsg = download_with_aria2c(
        tsg_input,
        tsg_log,
        "TSG TDoc Download"
    )

    # 결과 요약
    print(f"\n{'='*80}")
    print("Download Summary")
    print(f"{'='*80}")
    print(f"TSG TDocs: {'✓ Success' if success_tsg else '✗ Failed'}")
    print(f"{'='*80}")

    if success_tsg:
        print("\n✓ All downloads completed successfully!")
        print("\nNext step - Verify downloads:")
        print(f"  python3 scripts/tsg/RAN/formal/{wg}/phase-0/change-requests/04_verify_downloads.py")
        return 0
    else:
        print("\n⚠ Download failed. Check log for details:")
        print(f"  {tsg_log}")
        return 1
