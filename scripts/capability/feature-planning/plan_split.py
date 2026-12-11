#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 산출물 — 섹션 분할 읽기 뷰.

기획서 정본을 유지하면서, 섹션별로 읽을 수 있도록 헤딩 경계에서 나눈 파일을
인접 폴더에 생성한다. 분할 파일은 정본에서 다시 만들며 별도로 편집하지 않는다.

조각은 본체를 UTF-8로 읽은 문자열의 부분열이고, 순서대로 이으면 그 문자열과 같다.
절 사이 빈 줄은 다음 조각의 앞에 두어 이전 조각이 빈 줄로 끝나지 않게 한다.
읽을 때 개행을 정규화하므로 디스크의 원시 바이트나 개행 형식이 같다는 보장은 아니다.
요약하거나 다시 쓰지는 않는다. 본체 변경 뒤 뷰를 다시 만들지 않았거나 조각을 손으로
고치면 텍스트가 어긋날 수 있으며, 게이트가 이를 대조한다
(`check_feature_reader_contract.py` 의 `parts.*`).

분할 깊이와 인덱스·분할 파일명 형식은 `layer_axis_map.yaml`의 `reader_split`에서
읽는다. 파일명의 key는 챕터·부록, 레이어 축, 절차 갈래의 선언된 id를 우선 사용한다.
대응하는 id가 없으면 문서의 절 번호 또는 해당 챕터·소절의 순번을 사용한다.
필수 분할 설정이 없으면 파일을 생성하지 않는다.

## Changelog
- 1.0.0: 신설. 헤딩 경계 분할 · 선언 기반 조각 이름 · 인덱스 렌더 · 바이트 항등 검증.
"""
from __future__ import annotations

__version__ = "1.0.0"

import hashlib
import fcntl
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common    # noqa: E402
import plan_doc  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

# 분할 파일은 정본과 같은 디렉토리에서 정본 파일의 확장자를 뺀 이름의 폴더에 저장한다.
PARTS_DIR_NAME = Path(plan_doc.PLAN_NAME).stem

# `reader_split`의 필수 설정 키. 값이 하나라도 비어 있으면 분할을 거절한다.
_REQUIRED_KEYS = ("split_level", "index_name", "part_pattern", "head_key")

# `### 2.6 ...` 처럼 제목 앞에 붙는 절 번호. 선언된 id 가 없을 때만 쓰는 대체 이름이다.
SECTION_NUM_RE = re.compile(r"^(\d+(?:\.\d+)+)(?=[\s.]|$)")

# 파일명에 그대로 둘 수 있는 글자. 선언 id 는 이미 이 범위 안이지만, 선언이 바뀌어도
# 파일명이 깨지지 않도록 한 번 걸러 낸다.
_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


# ---------------------------------------------------------------------------
# 선언
# ---------------------------------------------------------------------------

def config() -> dict:
    """reader_split을 읽고 필수 설정 누락 시 ValueError를 발생시킨다."""
    d = plan_doc.reader_split()
    missing = [k for k in _REQUIRED_KEYS if not d.get(k)]
    if missing:
        raise ValueError(
            f"{planning_common.AXIS_MAP_PATH} reader_split 선언 누락: {missing} — "
            f"분할 깊이와 이름 규칙을 코드가 대신 정하면 선언을 고쳐도 뷰는 옛 규칙으로 남는다")
    return d


def _declared_ids() -> dict:
    """선언된 챕터·부록 제목 → id."""
    sk = plan_doc.document_skeleton()
    out = {}
    for row in list(sk.get("chapters") or []) + list(sk.get("appendices") or []):
        title, ident = str(row.get("title") or "").strip(), str(row.get("id") or "").strip()
        if title and ident:
            out[title] = ident
    return out


def _lane_ids(case_dir: Path) -> dict:
    """절차 갈래 이름 → id. 갈래 id 는 산출물 본문에 실리지 않으므로 선언 원본에서 읽는다."""
    p = Path(case_dir) / plan_doc.SYNTHESIS_NAME
    if not p.is_file():
        return {}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for lane in (doc.get("procedure_lanes") or []):
        name, ident = str(lane.get("name") or "").strip(), str(lane.get("id") or "").strip()
        if name and ident:
            out[name] = ident
    return out


# ---------------------------------------------------------------------------
# 자르기
# ---------------------------------------------------------------------------

def _safe(key: str) -> str:
    return _SAFE_RE.sub("_", key).strip("_") or "part"


def _section_key(head: dict, axis_ids: set, lane_ids: dict, prefix: str, ordinal: int) -> str:
    """소절의 축 id, 절차 갈래 id, 절 번호, 순번을 차례로 확인해 파일명 key를 정한다."""
    title = head["title"]
    aid = plan_doc.axis_id_of_title(title)
    if aid in axis_ids:
        return aid
    body = title
    m = SECTION_NUM_RE.match(body)
    if m:
        body = body[m.end():].strip()
    if prefix and body.startswith(prefix):
        lane_name = body[len(prefix):].strip()
        if lane_name in lane_ids:
            return lane_ids[lane_name]
    if m:
        return m.group(1).replace(".", "_")
    return f"s{ordinal}"


def plan_parts(text: str, case_dir: Path | None = None) -> list:
    """본체 텍스트 → 조각 목록. 조각은 줄 경계에서만 잘린 문자열 부분열이다."""
    cfg = config()
    level = int(cfg["split_level"])
    doc = plan_doc.Doc(text)
    cuts = [h for h in doc.heads if h["level"] <= level]
    if not cuts:
        raise ValueError(f"헤딩({level} 단계 이하)이 없어 자를 자리가 없다")

    lines = text.splitlines(keepends=True)
    starts = [h["line"] for h in cuts]
    starts[0] = 0                      # 첫 헤딩 앞의 본문도 첫 분할 파일에 포함한다.
    for i in range(1, len(starts)):
        # 절 사이의 빈 줄도 보존하되 다음 조각의 선두에 둔다. 각 조각의 끝은
        # 마지막 내용 줄의 개행이 되고, 순서대로 이어 붙인 텍스트는 그대로다.
        while starts[i] > starts[i - 1] and not lines[starts[i] - 1].strip(" \t\r\n"):
            starts[i] -= 1
    ends = starts[1:] + [len(lines)]

    axis_ids = set(planning_common.axis_ids())
    titles = _declared_ids()
    lane_ids = _lane_ids(case_dir) if case_dir is not None else {}
    prefix = str((plan_doc.procedure_lanes().get("render") or {}).get("section_prefix") or "")

    parts, chapter_key, chapter_n, section_n = [], "", 0, 0
    for i, (h, s, e) in enumerate(zip(cuts, starts, ends)):
        if h["level"] <= 1:
            key = str(cfg["head_key"])
        elif h["level"] == 2:
            chapter_n += 1
            section_n = 0
            name = plan_doc.CHAPTER_NUM_RE.match(h["title"])
            name = (name.group(2) if name else h["title"]).strip()
            chapter_key = titles.get(name) or titles.get(h["title"].strip()) or f"ch{chapter_n}"
            key = chapter_key
        else:
            section_n += 1
            sec = _section_key(h, axis_ids, lane_ids, prefix, section_n)
            key = f"{chapter_key}_{sec}" if chapter_key else sec
        body = "".join(lines[s:e])
        parts.append({
            "index": i,
            "key": _safe(key),
            "name": str(cfg["part_pattern"]).format(index=i, key=_safe(key)),
            "title": h["title"],
            "level": h["level"],
            "first_line": s + 1,
            "last_line": e,
            "lines": e - s,
            "bytes": len(body.encode("utf-8")),
            "text": body,
        })

    names = [p["name"] for p in parts]
    if len(set(names)) != len(names):
        dup = sorted({n for n in names if names.count(n) > 1})
        raise ValueError(f"조각 파일명이 겹친다: {dup} — 이름 규칙이 조각을 구별하지 못한다")
    if "".join(p["text"] for p in parts) != text:
        raise ValueError("조각을 이어 붙인 결과가 본체와 다르다 — 분할이 바이트를 잃었다")
    return parts


# ---------------------------------------------------------------------------
# 인덱스
# ---------------------------------------------------------------------------

def _cell(s: str) -> str:
    return str(s).replace("|", r"\|")


def render_index(text: str, parts: list) -> str:
    """정본 위치와 분할 파일 목록을 담은 인덱스를 생성한다.

    해시는 전달받은 텍스트를 UTF-8로 인코딩한 값이다. build에서 읽은 텍스트의 개행은
    이미 정규화되어 있으므로 디스크의 원시 바이트 해시와는 다를 수 있다.
    """
    cfg = config()
    doc = plan_doc.Doc(text)
    h1 = next((h["title"] for h in doc.heads if h["level"] == 1), Path(plan_doc.PLAN_NAME).stem)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    out = [
        f"# {h1} (섹션 분할)",
        "",
        f"정본은 [`../{plan_doc.PLAN_NAME}`](../{plan_doc.PLAN_NAME}) 한 파일입니다. 이 폴더는 "
        f"그 파일을 헤딩 경계에서만 자른 읽기 뷰라서, 조각을 순서대로 이어 붙이면 정본과 "
        f"개행을 정규화해 읽은 텍스트와 같습니다. 요약도 재서술도 없습니다.",
        "",
        f"- 조각을 손으로 고치지 마세요. 이 폴더는 합성이 다시 돌 때마다 통째로 다시 만들어지고, "
        f"고친 자리는 그때 사라집니다. 본문을 바꿔야 하면 합성을 다시 돌립니다.",
        f"- 조각 {len(parts)}개 · 헤딩 {cfg['split_level']} 단계까지 자름 · "
        f"정본 {len(doc.lines)}줄 {len(text.encode('utf-8')) / 1024:.1f} KB",
        f"- 정본 sha256: `{digest}`",
        "",
        "| # | 조각 | 제목 | 줄 | 크기 |",
        "| ---: | --- | --- | ---: | ---: |",
    ]
    for p in parts:
        # 인덱스 표에서 챕터 제목은 굵게 표시하고 소절 제목은 일반 글씨로 표시한다.
        title = _cell(p["title"])
        title = f"**{title}**" if p["level"] <= 2 else title
        out.append(
            f"| {p['index']:02d} | [`{p['name']}`]({p['name']}) | {title} | "
            f"{p['first_line']}–{p['last_line']} | {p['bytes'] / 1024:.1f} KB |")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 쓰기 · 검증
# ---------------------------------------------------------------------------

def parts_dir(case_dir: Path) -> Path:
    return Path(case_dir) / PARTS_DIR_NAME


def build(case_dir: Path) -> tuple:
    """(조각 목록, 인덱스 본문). 본체를 UTF-8 텍스트로 읽으며 개행은 정규화된다."""
    plan_path = Path(case_dir) / plan_doc.PLAN_NAME
    text = plan_path.read_text(encoding="utf-8")
    parts = plan_parts(text, case_dir)
    return parts, render_index(text, parts)


def _output_name(value) -> str:
    name = str(value)
    if (not name or name in {".", ".."} or "/" in name or "\\" in name
            or any(ord(c) < 32 for c in name)):
        raise ValueError(f"분할 뷰 파일명은 단일 경로 성분이어야 합니다: {name!r}")
    return name


def _output_names(parts: list, cfg: dict) -> list[str]:
    names = [_output_name(cfg["index_name"])] + [_output_name(p["name"]) for p in parts]
    if len(set(names)) != len(names):
        raise ValueError("분할 뷰 인덱스와 조각 파일명이 충돌합니다")
    return names


def write_split(case_dir: Path) -> list:
    """완성한 분할 뷰로 교체하며 쓰기·이동 실패 시 기존 뷰를 보존한다.

    케이스 디렉토리 inode를 잠가 같은 케이스의 writer를 직렬화한다.
    기존 폴더 이동 뒤 게시에 실패하면 복원하고, 복원까지 실패하면
    임시 작업 폴더의 previous에 기존 뷰를 남긴다.
    """
    case_dir = Path(case_dir)
    fd = os.open(case_dir, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _write_split(case_dir)
    finally:
        os.close(fd)


def _write_split(case_dir: Path) -> list:
    parts, index = build(case_dir)
    d = parts_dir(case_dir)
    cfg = config()
    names = _output_names(parts, cfg)
    if d.is_symlink():
        raise ValueError(f"분할 뷰 디렉토리가 심볼릭 링크입니다: {d}")
    if d.exists():
        links = [p.name for p in d.iterdir() if p.is_symlink()]
        if links:
            raise ValueError(f"분할 뷰에 심볼릭 링크가 있어 지우지 않고 멈춥니다: {links}")
        subs = [p.name for p in d.iterdir() if p.is_dir()]
        if subs:
            raise ValueError(f"{d} 에 예상 밖 하위 디렉토리가 있다: {subs} — 지우지 않고 멈춘다")
        special = [p.name for p in d.iterdir() if not p.is_file()]
        if special:
            raise ValueError(f"분할 뷰에 일반 파일 이외의 항목이 있습니다: {special}")
    work = Path(tempfile.mkdtemp(prefix=f".{d.name}.split-", dir=case_dir))
    stage, backup = work / "view", work / "previous"
    committed = False
    try:
        stage.mkdir()
        write_text_atomic(stage / names[0], index)
        for p in parts:
            write_text_atomic(stage / p["name"], p["text"])
        if d.exists():
            d.rename(backup)
        try:
            stage.rename(d)
        except BaseException:
            if backup.exists():
                backup.rename(d)
            raise
        committed = True
        return [d / name for name in names]
    finally:
        if committed or not backup.exists():
            shutil.rmtree(work)


def verify(case_dir: Path) -> dict:
    """본체에서 다시 계산한 분할과 디스크의 분할을 맞춘다.

    돌려주는 키마다 (status, detail). 파일 목록(present) · 텍스트 항등(byte_identical) ·
    인덱스(index_current)를 따로 판정한다. 기존 키 byte_identical은 UTF-8로 읽고 개행을
    정규화한 문자열을 비교하며, 디스크의 원시 바이트나 개행 형식의 일치를 검사하지 않는다.
    """
    d = parts_dir(case_dir)
    rel = _rel(d)
    try:
        parts, index = build(case_dir)
        cfg = config()
        names = _output_names(parts, cfg)
    except (OSError, ValueError) as e:
        skip = ("SKIP", f"분할을 계산하지 못해 대조 대상 없음(SKIP): {e}")
        return {"present": ("FAIL", f"분할을 계산하지 못함: {e}"),
                "byte_identical": skip, "index_current": skip}

    index_name = names[0]
    links = [p.name for p in d.iterdir() if p.is_symlink()] if d.is_dir() and not d.is_symlink() else []
    if d.is_symlink() or links:
        skip = ("SKIP", "심볼릭 링크를 따라 원문 밖의 파일을 대조하지 않습니다")
        return {"present": ("FAIL", f"분할 뷰에 심볼릭 링크가 있습니다: {rel} {links}"),
                "byte_identical": skip, "index_current": skip}
    if not d.is_dir():
        skip = ("SKIP", f"분할 뷰 폴더 부재 — 대조 대상 없음(SKIP): {rel}")
        return {"present": ("FAIL", f"분할 뷰 폴더 부재: {rel} (조각 {len(parts)}개 필요)"),
                "byte_identical": skip, "index_current": skip}

    expect = set(names)
    actual = {p.name for p in d.iterdir() if p.is_file()}
    subs = sorted(p.name for p in d.iterdir() if p.is_dir())
    special = sorted(p.name for p in d.iterdir() if not p.is_file() and not p.is_dir())
    missing, extra = sorted(expect - actual), sorted(actual - expect)
    if missing or extra or subs or special:
        detail = f"{rel} — 조각 {len(parts)}개 기대"
        if missing:
            detail += f" · 부재 {len(missing)}건 {missing[:5]}"
        if extra:
            detail += f" · 목록 밖 {len(extra)}건 {extra[:5]}"
        if subs:
            detail += f" · 하위 디렉토리 {subs[:3]}"
        if special:
            detail += f" · 일반 파일 이외의 항목 {special[:3]}"
        detail += " — 뷰가 본체와 다른 구조다(본체가 바뀌었는데 뷰를 다시 내지 않았거나 손댔다)"
        skip = ("SKIP", "조각 목록이 어긋나 대조 대상 없음(SKIP)")
        return {"present": ("FAIL", detail), "byte_identical": skip, "index_current": skip}

    rows = {"present": ("PASS", f"{rel} — 조각 {len(parts)}개 + 인덱스 1건, 목록 일치")}

    try:
        got = [(d / p["name"]).read_text(encoding="utf-8") for p in parts]
        canon = (Path(case_dir) / plan_doc.PLAN_NAME).read_text(encoding="utf-8")
        on_disk = (d / index_name).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        failure = ("FAIL", f"분할 뷰 또는 정본을 UTF-8로 읽지 못했습니다: {exc}")
        rows.update(byte_identical=failure, index_current=failure)
        return rows
    bad = None
    for p, raw in zip(parts, got):
        if bad is None and raw != p["text"]:
            bad = p
    joined = "".join(got)
    if joined == canon and bad is None:
        rows["byte_identical"] = ("PASS",
                                  f"조각 {len(parts)}개의 각 경계와 개행을 정규화해 이어 붙인 텍스트가 "
                                  f"{plan_doc.PLAN_NAME} 와 동일")
    else:
        where = f" · 첫 어긋남 {bad['name']}" if bad else ""
        rows["byte_identical"] = (
            "FAIL",
            f"조각별 경계 또는 이어 붙인 텍스트가 정본 분할과 다름 "
            f"(joined={len(joined.encode('utf-8'))}, source={len(canon.encode('utf-8'))} UTF-8 bytes)"
            f"{where} — 뷰가 정본과 다른 것을 말하고 있다")

    if on_disk == index:
        rows["index_current"] = ("PASS", f"{index_name} 가 조각 {len(parts)}개 목록과 일치")
    else:
        rows["index_current"] = ("FAIL",
                                 f"{index_name} 가 본체에서 다시 만든 목록과 다름 — "
                                 f"길잡이가 조각을 잘못 가리킨다")
    return rows


def _rel(p: Path) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="feature-planning 산출물 섹션 분할 읽기 뷰")
    ap.add_argument("case_dir", help="케이스 디렉토리")
    ap.add_argument("--verify", action="store_true", help="쓰지 않고 대조만 한다")
    args = ap.parse_args()

    case_dir = Path(args.case_dir)
    if not case_dir.is_dir():
        print(f"[FAIL] 케이스 디렉토리 부재: {case_dir}")
        return 1
    if args.verify:
        rows = verify(case_dir)
        bad = 0
        for key in ("present", "byte_identical", "index_current"):
            status, detail = rows[key]
            bad += 1 if status == "FAIL" else 0
            print(f"[{status}] {key} — {detail}")
        return 1 if bad else 0
    written = write_split(case_dir)
    print(f"[OK] 분할 {len(written) - 1}조각 + 인덱스 1건 → {_rel(parts_dir(case_dir))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
