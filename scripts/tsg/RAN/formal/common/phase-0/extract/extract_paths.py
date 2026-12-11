"""phase-0 추출 · 재다운로드가 함께 쓰는 자리 규칙과 원본 판정."""
import zipfile
from pathlib import Path

WORKSPACE_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
CORPUS_FORMAL = WORKSPACE_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal"


def derived_dir_of(zip_path: Path) -> Path:
    """ZIP 파일이 풀리는 자리.

    수집 원본(`source`) 안의 ZIP 이면 같은 자리의 `derived` 슬롯으로 풀고, 이미
    `derived` 안에 있는 안쪽 ZIP 이면 그 옆 제 이름 폴더에 푼다. 슬롯은 WG 뒤에 오므로
    바꾸는 것은 세 번째 세그먼트 하나뿐이고 그 아래 자리는 그대로 둔다.
    """
    zip_path = Path(zip_path)
    if not zip_path.is_absolute():
        zip_path = WORKSPACE_ROOT / zip_path
    try:
        rel = zip_path.relative_to(CORPUS_FORMAL).parts  # (doctype, WG, slot, ..., 파일명)
    except ValueError:
        return zip_path.parent / zip_path.stem

    if len(rel) > 3 and rel[2] == "source":
        return CORPUS_FORMAL.joinpath(rel[0], rel[1], "derived", *rel[3:-1], zip_path.stem)
    return zip_path.parent / zip_path.stem


def zip_is_whole(path: Path) -> bool:
    """끝 표지와 중앙 디렉토리까지 읽히는 ZIP 인가.

    앞부분만 받은 파일은 끝 표지가 없어 여기서 걸린다. 항목 CRC 는 보지 않는다 —
    서버 원본부터 CRC 가 틀린 문서가 있어, CRC 를 보면 같은 원본을 끝없이 다시 받는다.
    """
    try:
        with zipfile.ZipFile(path) as z:
            z.infolist()
        return True
    except (zipfile.BadZipFile, OSError, EOFError):
        return False
