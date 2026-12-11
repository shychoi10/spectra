#!/usr/bin/env python3
"""prepare_inputs.py — 새로 받은 원본 자료에서 bootstrap의 파일 입력을 준비한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 3
Ontology: 기존 Phase-1/2/5 입력 계약을 그대로 사용한다.
Cycle: 내부 설치의 원본 자료 수집 → 파싱 인계
배경: 기존 DB와 파싱 산출물 없이 각 PC에서 입력을 다시 만든다.
사용: python3 scripts/common/bootstrap/prepare_inputs.py --kind meetings --wg RAN1
      python3 scripts/common/bootstrap/prepare_inputs.py --kind tr --wg RAN1
      python3 scripts/common/bootstrap/prepare_inputs.py --kind titles --wg common
      python3 scripts/common/bootstrap/prepare_inputs.py --kind cr --wg RAN1 --accept-verified-first-seed
LLM 호출: 없음. cr만 3GPP Portal에 접근한다.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse, parse_qs
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = next(p for p in HERE.parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis  # noqa: E402
from atomic_io import copy_file_atomic, write_json_atomic  # noqa: E402

# 검증된 bootstrap WG 목록·수집 매핑이 RAN 계열에 한정되어 있다.
COVERED_TSGS = ("RAN",)
PHASE0 = axis.tree_path("scripts", tsg=COVERED_TSGS[0], wg="common", phase=0)
FORMAL = axis.tree_path("corpus", tsg=COVERED_TSGS[0]).relative_to(PROJECT_ROOT)
INPUT = axis.tree_path("ontology_input", tsg=COVERED_TSGS[0]).relative_to(PROJECT_ROOT)
EVIDENCE = Path("logs/common/bootstrap/inputs")
WGS = axis.wgs_in(COVERED_TSGS)
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
HEADER = re.compile(r"^3GPP\s+(TS|TR)\s+(\d{2}\.\d{3}(?:-\d+)*)\s*V(\d+\.\d+\.\d+)", re.I)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def record(root: Path, path: Path) -> dict:
    return {"path": path.relative_to(root).as_posix(), "sha256": digest(path),
            "size_bytes": path.stat().st_size}


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, value)


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"모듈을 읽지 못함: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def selected_meetings(root: Path, wg: str) -> list[str]:
    sys.path.insert(0, str(HERE))
    import stage_graph as sg
    scope_path = root / "logs/common/bootstrap/scope.json"
    if scope_path.exists():
        scope = json.loads(scope_path.read_text(encoding="utf-8"))
        if wg not in scope["wgs"]:
            raise ValueError(f"선택 범위 밖 WG: {wg}")
        names = scope["meetings"][wg]
    else:
        path = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="source", root=root) / "meeting_list.txt"
        names = sg.meeting_names(path.read_text(encoding="utf-8"), wg)
    if not names or any(Path(name).name != name or name in (".", "..") for name in names):
        raise ValueError(f"비었거나 안전하지 않은 회의 목록: {wg}")
    return list(dict.fromkeys(names))


@contextmanager
def identity_only_probes(module):
    """공통 신원 전용 probe의 캐시를 이번 입력 승격 범위에 격리한다.

    Phase-10은 common.phase1_identity로 실제 process_file의 신원만 검사한다.
    운영 parser의 회사 별칭 loader와 검증 조건은 바꾸지 않는다.
    """
    original_cache = module._P1_IDS_CACHE
    module._P1_IDS_CACHE = {}
    try:
        yield
    finally:
        module._P1_IDS_CACHE = original_cache


def prepare_meetings(root: Path, wg: str, *, module=None,
                     require_final_report: bool = True) -> dict:
    """Phase-10의 회의 선택·소속·기존 파일 교체·판본 규칙으로 구축 입력을 준비한다.
    DB 적재 Task는 호출하지 않는다.

    WG마다 CLI 프로세스가 분리되어 Phase-10의 core import 이름도 섞이지 않는다.
    선택 회의를 모두 dry-run으로 검사하고, 하나라도 실패하면 입력 파일을 변경하지 않는다.
    """
    if module is None:
        phase10 = axis.tree_path("scripts", wg=wg, phase=10)
        module = load_module(phase10 / "pipelines/meeting_pipeline.py", f"_bootstrap_meeting_{wg}")
    with identity_only_probes(module):
        return _prepare_meeting_files(root, wg, module,
                                      require_final_report=require_final_report)


def _prepare_meeting_files(root: Path, wg: str, module, *,
                           require_final_report: bool = True) -> dict:
    source = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="source", root=root)
    derived = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="derived", root=root)
    config = SimpleNamespace(wg=wg, source_dir=source, derived_dir=derived)
    workers, skipped = [], []
    aliases = {}
    urls = axis.tree_path("logs", wg=wg, phase=0, root=root) / "urls"
    if (urls / "listing_manifest.json").exists():
        # Phase-10에서 같은 회의로 식별한 실제 자료가 선택 범위에 있고,
        # 공식 전체 목록에서 대면 회의 폴더가 비어 있음이 확인된 경우 그 별칭을 제외한다.
        import download_meetings as downloads
        jobs = downloads.read_jobs(root, urls / "urls_aria2.txt", source)
        inventory = downloads.scope_contract(root, wg, source, jobs)["official_inventory"]
        aliases = inventory["placeholder_aliases"]
    for folder in selected_meetings(root, wg):
        meeting_id = module.normalize_meeting_id(folder, wg=wg)
        if not meeting_id:
            # 회의 식별자 정규화에서 제외한 취소·워크숍 회의를 결과에 기록한다.
            skipped.append({"folder": folder, "reason": "phase10_normalizer_excluded"})
            continue
        if folder in aliases:
            skipped.append({"folder": folder, "reason": "official_empty_canonical_alias",
                            **aliases[folder]})
            continue
        if not (derived / folder).is_dir():
            raise ValueError(f"회의의 derived 폴더가 없음: {wg}/{folder}")
        worker = module.MeetingPipeline(config, None, meeting_id, dry_run=True, ftp_folder=folder)
        ready = (worker._prepare_input_files() if require_final_report
                 else worker._prepare_input_files(require_final_report=False))
        if not ready:
            raise ValueError(f"회의 입력 승격 사전 검사 실패: {wg}/{folder}")
        workers.append(worker)
    if not workers:
        raise ValueError(f"승격할 회의가 없음: {wg}")
    meetings = []
    for worker in workers:
        candidates = [worker._find_tdoc_list()]
        if require_final_report:
            candidates.append(worker._find_final_report())
        inputs = [p for p in candidates if p is not None]
        worker._dry_run = False
        ready = (worker._prepare_input_files() if require_final_report
                 else worker._prepare_input_files(require_final_report=False))
        if not ready:
            raise ValueError(f"회의 입력 승격 실패: {wg}/{worker._ftp_folder}")
        meetings.append({"folder": worker._ftp_folder, "meeting_id": worker._meeting_id,
                         "selected_sources": [record(root, p) for p in inputs]})
    target = axis.tree_path("ontology_input", wg=wg, doc_type="meetings", root=root)
    children = ("TDoc_List", "Final_Report") if require_final_report else ("TDoc_List",)
    outputs = [record(root, p) for child in children
               for p in sorted((target / child).glob("*")) if p.is_file()]
    report = {"kind": "meeting-inputs", "wg": wg, "meetings": meetings,
              "excluded": skipped, "outputs": outputs}
    write_json(root / EVIDENCE / f"meetings-{wg}.json", report)
    return report


def check_docx(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None or "word/document.xml" not in archive.namelist():
            raise ValueError(f"DOCX 무결성 실패: {path}")


def converted_doc(root: Path, path: Path) -> Path:
    """source를 고치지 않고 매번 독립 프로파일로 변환한 결과를 derived에 둔다."""
    parsed = axis.tree_parse("corpus", path, root=root)
    if not parsed or parsed.get("slot") != "source" or parsed.get("doc_type") != "TR":
        raise ValueError(f"TR 원본 자료 경로가 아님: {path}")
    target = axis.tree_path("corpus", wg=parsed["wg"], doc_type="TR", slot="derived", root=root)
    target = target.joinpath(*parsed["rest"]).with_suffix(".docx")
    evidence = target.with_name(target.name + ".source.json")
    source_sha = digest(path)
    if target.exists() and evidence.exists():
        old = json.loads(evidence.read_text(encoding="utf-8"))
        if old.get("source_sha256") == source_sha and old.get("output_sha256") == digest(target):
            check_docx(target)
            return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".convert-") as temporary:
        staging = Path(temporary)
        output = staging / target.name
        if zipfile.is_zipfile(path):
            check_docx(path)
            shutil.copy2(path, output)
        else:
            proc = subprocess.run(["soffice", "--headless", f"-env:UserInstallation={(staging / 'profile').as_uri()}",
                                   "--convert-to", "docx", "--outdir", str(staging), str(path)],
                                  capture_output=True, text=True,
                                  timeout=int(os.environ.get("SPECTRA_DOC_CONVERT_TIMEOUT", "600")))
            if proc.returncode != 0 or not output.is_file():
                raise RuntimeError(f"TR DOC 변환 실패: {path}: {proc.stderr[:200]}")
        check_docx(output)
        os.replace(output, target)
    write_json(evidence, {"source": path.relative_to(root).as_posix(), "source_sha256": source_sha,
                          "output_sha256": digest(target)})
    return target


def tr_download_evidence(root: Path, wg: str, *, required: bool = False) -> tuple[dict, dict | None]:
    """다운로더의 판정을 raw 공식 HTML과 현재 ZIP/해제본으로 다시 검증한다."""
    path = root / EVIDENCE / f"tr-download-{wg}.json"
    if not path.exists():
        if required:
            raise ValueError(f"공식 TR 다운로드 검증 기록 없음: {wg}; update_tr.py를 먼저 실행하세요")
        return {}, None
    manifest = json.loads(path.read_text(encoding="utf-8"))
    mapping_path = root / "data/inventory/RAN/wg_spec_mapping.json"
    expected = set(json.loads(mapping_path.read_text(encoding="utf-8"))[wg]["TR"])
    rows = manifest.get("specs", [])
    if (manifest.get("schema") != 1 or manifest.get("kind") != "tr-download" or manifest.get("wg") != wg
            or manifest.get("status") != "complete" or manifest.get("dry_run")
            or manifest.get("mapping_sha256") != digest(mapping_path)
            or set(manifest.get("selected_specs", [])) != expected
            or len(rows) != len(expected) or {row.get("spec") for row in rows} != expected):
        raise ValueError("TR 다운로드 검증 기록의 완료·WG·매핑 전체 범위가 일치하지 않음")
    sys.path.insert(0, str(PHASE0))
    updater = load_module(PHASE0 / "update_tr.py", "_bootstrap_tr_availability")
    def listing(receipt: dict, url: str) -> dict:
        if not isinstance(receipt, dict) or not isinstance(receipt.get("raw_html"), str):
            raise ValueError("TR 공식 HTTP 검증 기록 경로 없음")
        raw = root / receipt["raw_html"]
        if (not raw.resolve().is_relative_to(root.resolve()) or raw.is_symlink()
                or any(parent.is_symlink() for parent in raw.parents if parent != root and parent.is_relative_to(root))
                or not raw.is_file() or receipt.get("http_status") != 200
                or receipt.get("url", "").rstrip("/") != url.rstrip("/")
                or receipt.get("response_url", "").rstrip("/") != url.rstrip("/")
                or digest(raw) != receipt.get("sha256") or raw.stat().st_size != receipt.get("size_bytes")):
            raise ValueError("TR 공식 HTTP 검증 기록·원문 해시·URL 불일치")
        return updater.parse_archive_listing(raw.read_text(encoding="utf-8"), url)
    for row in rows:
        spec = row["spec"]
        parent_url = updater._get_ftp_series(spec) + "/"
        entries = listing(row.get("parent_listing", {}), parent_url)
        selected = spec if spec in entries else (spec + "-1" if "-" not in spec and spec + "-1" in entries else None)
        if row.get("availability") == "absent_verified":
            if selected is not None or any(name.startswith(spec + "-") for name in entries):
                raise ValueError("TR archive 부재 판정과 실제 공식 목록이 다름")
            continue
        if row.get("availability") != "available" or selected != row.get("archive_directory") or selected is None:
            raise ValueError("TR 다운로드 실패 또는 공식 디렉터리 신원 불일치")
        files = listing(row.get("directory_listing", {}), entries[selected])
        doc_id = selected.replace(".", "").replace("-", "").lower()
        candidates = [name for name in files if name.lower().endswith(".zip")
                      and name.rsplit("-", 1)[0].replace(".", "").replace("-", "").lower() == doc_id]
        latest = updater._latest_zip(candidates)
        if (latest != row.get("latest_zip") or files.get(latest) != row.get("download_url")
                or row.get("operation") not in ("downloaded_verified", "unchanged_verified")):
            raise ValueError("TR 최신 공식 ZIP 또는 실제 다운로드 상태 불일치")
        updater.PROJECT_ROOT = root
        dest = axis.tree_path("corpus", wg=wg, doc_type="TR", slot="source", root=root) / spec
        proof = row.get("download_receipt", {})
        archive = dest / latest
        if (proof.get("http_status") != 200 or proof.get("url") != files[latest]
                or proof.get("response_url") != files[latest]
                or proof.get("sha256") != digest(archive) or proof.get("size_bytes") != archive.stat().st_size):
            raise ValueError("TR ZIP의 실제 다운로드 URL/상태/해시 검증 기록 불일치")
        if updater.source_outputs(dest, latest) != row.get("outputs"):
            raise ValueError("TR 다운로드 검증 기록과 현재 원문 ZIP/해제본이 다름")
    return {row["spec"]: row for row in rows}, record(root, path)


def prepare_tr(root: Path, wg: str, *, require_receipt: bool = False) -> dict:
    """update_tr가 받은 규격별 폴더의 최상위 원문으로 구축 입력을 준비한다.
    Release별 하위 폴더의 원문은 보존한다.

    WG 매핑에 있는 원문의 부재는 공식 조회 기록을 대조해 확인된 부재와 누락으로 구분한다.
    이전 실행 기록의 SHA와 일치하는 오래된 입력만 정리하며 원문과 미관리 입력은 보존한다.
    """
    source = axis.tree_path("corpus", wg=wg, doc_type="TR", slot="source", root=root)
    mapping_path = root / "data/inventory/RAN/wg_spec_mapping.json"
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))[wg]["TR"]
    availability, download_receipt = tr_download_evidence(root, wg, required=require_receipt)
    target = axis.tree_path("ontology_input", wg=wg, doc_type="TR", root=root)
    manifest = root / EVIDENCE / f"tr-{wg}.json"
    previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    owned = {row["path"]: row["sha256"] for row in previous.get("outputs", [])}
    planned, missing, unavailable = {}, [], []
    for spec in mapping:
        folder = source / spec
        originals = sorted(p for p in folder.glob("*") if p.is_file() and p.suffix.lower() in (".doc", ".docx"))
        if availability.get(spec, {}).get("availability") == "absent_verified":
            if originals:
                raise ValueError(f"현재 공식 archive 부재와 기존 flat 원문이 충돌함: {spec}; 원문을 보존하고 확인하세요")
            unavailable.append(availability[spec])
            continue
        if not originals:
            missing.append(spec)
            continue
        for original in originals:
            # 같이 배포된 DOCX가 있으면 DOC의 별도 변환본을 중복으로 놓지 않는다.
            if original.suffix.lower() == ".doc" and original.with_suffix(".docx").exists():
                continue
            docx = original if original.suffix.lower() == ".docx" else converted_doc(root, original)
            check_docx(docx)
            destination = target / spec / docx.name
            if destination in planned and digest(planned[destination][0]) != digest(docx):
                raise ValueError(f"서로 다른 TR 원문의 입력 파일명 충돌: {destination.name}")
            planned[destination] = (docx, original, spec)
    if not planned:
        raise ValueError(f"최신 flat TR 원문이 없음: {wg}; update_tr.py 결과를 확인하세요")
    stale = []
    for path in sorted(target.glob("*/*.docx")):
        if path in planned:
            continue
        if owned.get(path.relative_to(root).as_posix()) != digest(path):
            raise ValueError(f"출처를 관리하지 않는 기존 TR 문서가 남아 있음: {path}")
        stale.append(path)
    rows = []
    for destination, (docx, original, spec) in planned.items():
        key = destination.relative_to(root).as_posix()
        if destination.exists() and digest(destination) != digest(docx):
            if owned.get(key) != digest(destination):
                raise ValueError(f"관리하지 않는 기존 TR 입력이 다름: {destination}")
        rows.append({"spec": spec, "source": record(root, original), "document": record(root, docx),
                     "destination": key})
    target.mkdir(parents=True, exist_ok=True)
    for destination, (docx, _, _) in planned.items():
        if not destination.exists() or digest(destination) != digest(docx):
            destination.parent.mkdir(parents=True, exist_ok=True)
            copy_file_atomic(docx, destination)
    # 최신 최상위 원문 목록에서 빠진 이전 구축 입력만 정리한다. source 원문은 보존한다.
    for path in stale:
        path.unlink()
    report = {"kind": "tr-inputs", "wg": wg, "documents": rows, "missing_flat_specs": missing,
              "unavailable_specs": unavailable, "download_receipt": download_receipt,
              "outputs": [record(root, p) for p in sorted(planned)]}
    write_json(manifest, report)
    return report


def cover_metadata(path: Path, expected_type: str, expected_spec: str) -> dict | None:
    """배포 표지의 명시된 spec·판·release·제목만 읽는다. 파일명으로 제목을 만들지 않는다."""
    check_docx(path)
    with zipfile.ZipFile(path) as archive:
        xml = ET.fromstring(archive.read("word/document.xml"))
    texts = []
    for paragraph in xml.iter(f"{W_NS}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{W_NS}t")).strip()
        if text:
            texts.append(text)
        if len(texts) >= 40:
            break
    for index, text in enumerate(texts):
        match = HEADER.match(text)
        if not match:
            continue
        doc_type, spec, version = match.groups()
        if (doc_type.upper(), spec) != (expected_type, expected_spec):
            raise ValueError(f"표지 spec 신원 불일치: {path}: {doc_type} {spec}")
        end = next((i for i in range(index + 1, len(texts))
                    if re.fullmatch(r"\(Release\s+\d+\)", texts[i])), None)
        if end is None:
            return None
        release = int(re.search(r"\d+", texts[end]).group())
        if doc_type.upper() == "TS" and int(version.split(".")[0]) != release:
            raise ValueError(f"TS 표지 판/release 불일치: {path}")
        group = [i for i in range(index + 1, end)
                 if re.match(r"Technical Specification Group\b", texts[i], re.I)]
        if len(group) != 1:
            return None
        title_lines = texts[group[0] + 1:end]
        if not title_lines:
            return None
        return {"doc_type": doc_type.upper(), "spec": spec, "version": version,
                "release": f"Rel-{release}", "title": " ".join(title_lines), "title_lines": title_lines}
    return None


def prepare_titles(root: Path) -> dict:
    mapping = json.loads((root / "data/inventory/RAN/wg_spec_mapping.json").read_text(encoding="utf-8"))
    scope_path = root / "logs/common/bootstrap/scope.json"
    selected = json.loads(scope_path.read_text(encoding="utf-8"))["wgs"] if scope_path.exists() else list(mapping)
    entries, missing, rejected = {}, [], []
    for wg in selected:
        for doc_type in ("TS", "TR"):
            for spec in mapping.get(wg, {}).get(doc_type, []):
                candidates = []
                base = axis.tree_path("corpus", wg=wg, doc_type=doc_type, root=root)
                for slot in ("source", "derived"):
                    for path in sorted((base / slot / spec).rglob("*.docx")):
                        try:
                            item = cover_metadata(path, doc_type, spec)
                        except (ValueError, zipfile.BadZipFile, ET.ParseError, OSError) as error:
                            rejected.append({"path": path.relative_to(root).as_posix(), "reason": str(error)})
                            continue
                        if item:
                            candidates.append((tuple(int(n) for n in item["version"].split(".")), path, item))
                if not candidates:
                    missing.append({"wg": wg, "doc_type": doc_type, "spec": spec})
                    continue
                _, path, item = max(candidates, key=lambda row: (row[0], "source" in row[1].parts, row[1].as_posix()))
                item["document"] = record(root, path)
                item["wg"] = wg
                entries[spec] = item
    if not entries:
        raise ValueError("검증된 TS/TR 표지 제목이 없음; 원본 자료 다운로드·변환 결과를 확인하세요")
    target = root / "ontology/input/spec_titles.json"
    manifest = root / EVIDENCE / "titles.json"
    old = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    value = {"_metadata": {"description": "3GPP Spec Number to Title Mapping",
                            "source": "새 다운로드 원문의 표지; logs/common/bootstrap/inputs/titles.json"},
             "specs": {spec: entry["title"] for spec, entry in sorted(entries.items())}}
    if target.exists() and old.get("output", {}).get("sha256") != digest(target):
        raise ValueError(f"관리하지 않는 spec_titles 입력을 덮지 않음: {target}")
    write_json(target, value)
    report = {"kind": "spec-titles", "entries": entries, "missing": missing, "rejected": rejected,
              "output": record(root, target)}
    write_json(manifest, report)
    return report


def validate_cr_batch(crawler, wg: str, release: str, rows: list[dict], *, allow_empty: bool = False) -> dict:
    """수집기의 spec 전수·pager 완결 판정을 최초 수용 전에 다시 확인한다."""
    statuses = json.loads(json.dumps(crawler.LAST_SPEC_STATUS))
    expected = set(crawler.WG_SPECS[wg])
    if set(statuses) != expected or (not rows and not allow_empty):
        raise ValueError(f"CR spec 전수 검증 누락/빈 결과: {wg} {release}")
    for spec, item in statuses.items():
        count, total = item.get("rows"), item.get("pager_total")
        if (item.get("status") not in ("complete", "confirmed_empty")
                or type(total) is not int or total < 0 or type(count) is not int or count < 0):
            raise ValueError(f"CR 미확인 spec: {spec}: {item}")
        if count != total or (item["status"] == "confirmed_empty" and total != 0):
            raise ValueError(f"CR pager 총계 불일치: {spec}: {item}")
    actual = {}
    for row in rows:
        key = tuple(str(row.get(name, "")).strip() for name in ("spec_number", "cr_number", "revision"))
        if not all(key) or key[0] not in expected or key in actual:
            raise ValueError(f"CR 키/소속/중복 검증 실패: {key}")
        if row.get("target_release") != release:
            raise ValueError(f"CR release 불일치: {key}")
        actual[key] = row
    for spec, item in statuses.items():
        found = sum(key[0] == spec for key in actual)
        if found != item["rows"]:
            raise ValueError(f"CR spec 판정과 받은 행이 다름: {spec}")
    return {"statuses": statuses, "rows": sorted(actual.values(), key=lambda row: json.dumps(row, sort_keys=True))}


def prepare_cr(root: Path, wg: str, *, releases=None, release_codes=(), accept_first=False, crawler=None) -> dict:
    if crawler is None:
        crawler = load_module(PHASE0 / "crawl_by_spec.py", "_bootstrap_cr_crawler")
    crawler.set_release_codes(list(release_codes))
    names = releases or crawler.discover_releases(wg)
    report = {"kind": "cr-lists", "wg": wg, "releases": [],
              "release_discovery": getattr(crawler, "LAST_RELEASE_DISCOVERY", {}) or None}
    for release in names:
        target = crawler.release_csv_path(wg, release)
        initial = not target.exists()
        if initial and not accept_first:
            raise ValueError("최초 CR seed는 --accept-verified-first-seed로 두 번의 완전 수집 검증을 요청하세요")
        allow_empty = bool(report["release_discovery"] and report["release_discovery"].get("status") == "verified")
        def collect():
            rows = crawler.fetch_release(wg, release, allow_verified_empty=True) if allow_empty else crawler.fetch_release(wg, release)
            batch = validate_cr_batch(crawler, wg, release, rows, allow_empty=allow_empty)
            pages = json.loads(json.dumps(getattr(crawler, "LAST_RELEASE_PAGES", [])))
            return batch, pages
        first, first_pages = collect()
        evidence = root / EVIDENCE / f"cr-{wg}-{release}.json"
        review = {"wg": wg, "release": release, "portal_code": crawler.release_code(release),
                  "independent_passes": 1, "status": "first_pass_verified",
                  "spec_statuses": first["statuses"], "rows": len(first["rows"]),
                  "release_discovery": report["release_discovery"]}
        if not first["rows"]:
            write_json(evidence, review)
            review["positive_controls"] = [crawler.positive_control(wg, release)]
            review["empty_pass_pages"] = [{parse_qs(urlparse(row["url"]).query)["specnumber"][0]: row for row in first_pages}]
        write_json(evidence, review)
        if initial or not first["rows"]:
            second, second_pages = collect()
            review["independent_passes"] = 2
            if first != second:
                review.update(status="verification_rejected", reason="independent_passes_differ",
                              second_spec_statuses=second["statuses"], second_rows=len(second["rows"]))
                write_json(evidence, review)
                raise ValueError(f"독립한 두 완전 수집의 CR 내용/총계가 다름: {wg} {release}; 저장 보류")
            if not first["rows"]:
                review["empty_pass_pages"].append({parse_qs(urlparse(row["url"]).query)["specnumber"][0]: row for row in second_pages})
                review["positive_controls"].append(crawler.positive_control(wg, release))
        # 기존 CSV의 키 손실 거부와 atomic replacement는 원래 writer가 계속 맡는다.
        review["status"] = "verified_pending_write"
        write_json(evidence, review)
        if first["rows"]:
            crawler.write_release_csv(first["rows"], target, accept_first_seed=initial)
        else:
            crawler.write_verified_empty_csv(target, review)
        review.update(status="accepted", output=record(root, target))
        write_json(evidence, review)
        report["releases"].append(review)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", dest="command", required=True, choices=("meetings", "tr", "titles", "cr"))
    parser.add_argument("--wg", required=True, choices=WGS + ("TSG_RAN", "common"))
    parser.add_argument("--releases", nargs="+")
    parser.add_argument("--release-code", nargs="+", default=[])
    parser.add_argument("--accept-verified-first-seed", action="store_true")
    args = parser.parse_args()
    allowed = ("common",) if args.command == "titles" else WGS + (("TSG_RAN",) if args.command == "tr" else ())
    if args.wg not in allowed:
        parser.error(f"{args.command}의 지원 WG는 {', '.join(allowed)}")
    if args.command != "cr" and (args.releases or args.release_code or args.accept_verified_first_seed):
        parser.error("release/최초 seed 옵션은 cr에서만 사용한다")
    try:
        if args.command == "meetings":
            report = prepare_meetings(PROJECT_ROOT, args.wg)
        elif args.command == "tr":
            report = prepare_tr(PROJECT_ROOT, args.wg, require_receipt=True)
            if report["missing_flat_specs"]:
                raise ValueError("TR 최신 원문 누락/미발행 구분 필요: " + ", ".join(report["missing_flat_specs"]))
        elif args.command == "titles":
            report = prepare_titles(PROJECT_ROOT)
        else:
            report = prepare_cr(PROJECT_ROOT, args.wg, releases=args.releases, release_codes=args.release_code,
                                accept_first=args.accept_verified_first_seed)
    except (ValueError, RuntimeError, LookupError, OSError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        print(f"입력 준비 실패: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"kind": report["kind"], "wg": report.get("wg"),
                      "outputs": len(report.get("outputs", report.get("entries", report.get("releases", []))))},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
