#!/usr/bin/env python3
"""
Phase-11 설정 확장. Spec §2.1 구현.

Phase-10 PipelineConfig를 합성하고, Phase-11 전용 설정(TS/CR/TR 경로)을 추가한다.
"""

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]  # spectra/

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from tls_policy import require_tls_verification  # noqa: E402

# Phase-10 config_loader 재사용 (importlib으로 namespace 충돌 방지)
_p10_loader_path = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-10" / "core" / "config_loader.py"
_spec = importlib.util.spec_from_file_location("p10_config_loader_ran5", _p10_loader_path)
_p10_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_p10_mod)

PipelineConfig = _p10_mod.PipelineConfig
load_config = _p10_mod.load_config
canonicalize_meeting_id = _p10_mod.canonicalize_meeting_id

CONFIG_PATH = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-10" / "config" / "pipeline_config.json"


@dataclass
class Phase11Config:
    """Phase-11 전용 설정. Phase-10 PipelineConfig를 합성한다."""

    # Phase-10 공용 설정
    base: PipelineConfig = field(default_factory=PipelineConfig)
    ts_pinned_archives: dict = field(default_factory=dict)

    # TS 설정 — 대상 TS 목록은 load() 가 입력 디렉토리 탐색 뒤 pipeline_config.json 의
    # phase11.ts.scope_specs 로 정한다.
    ts_scope_specs: list[str] = field(default_factory=list)
    ts_docx_input_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TS" / "RAN5"
    )

    # CR 설정
    cr_csv_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / "RAN5" / "source"
    )
    cr_docx_input_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / "RAN5" / "derived"
    )

    # TR 설정
    tr_docx_input_dir: Path = field(
        default_factory=lambda: PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN5"
    )
    tr_impact_csv: Path = field(
        default_factory=lambda: PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN5" / "tr_impact_mapping.csv"
    )

    # FTP/Portal 설정 (Spec §2.4)
    ftp_root_url: str = "https://www.3gpp.org/ftp/Specs/archive/38_series"
    # TSG plenary 의 FTP 디렉토리는 이름에서 짓지 않는다 — 축 레지스트리가
    # 배정한 것을 쓴다. 사본마다 리터럴을 두면 상류가 폴더명을 바꿀 때
    # 다섯 벌 중 일부만 갱신되고, 그 어긋남은 CR 수집이 통째로 비는
    # 방식으로만 드러난다.
    cr_tsg_ftp_url: str = axis.ftp_url(axis.plenary_of("RAN"), trailing_slash=True)
    ftp_timeout: int = 60
    ftp_verify_ssl: bool = True

    # CR-0 이 부르는 Portal 크롤러. 모든 WG 가 spec 별 검색을 쓰고, 대상 spec 은 WG-Spec 매핑이 정한다.
    # WG 별 workitem 크롤러는 일부 CR 만 받아 기존 CSV 를 덮고, RAN1 크롤러는 Portal 개편 전 표 구조를
    # 읽는다. 크롤러는 fetch_release(wg, release) 와 write_release_csv(crs, path) 를 제공해야 한다.
    # phase11.cr.crawler_script 로 바꿀 수 있다.
    cr_crawler_script: Path = field(
        default_factory=lambda: PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0" / "crawl_by_spec.py"
    )
    cr_releases: list[str] = field(default_factory=list)  # 비어있으면 전체 Release

    # WG별 Qdrant 컬렉션명. 등록된 임베딩 선언을 검사한 뒤 하위 적재기에 전달한다.
    ts_collection: str = "ran5_ts_sections"
    cr_collection: str = "ran5_cr_chunks"
    tr_collection: str = "ran5_tr_sections"

    # 상태 파일 경로 (기본값 RAN5. 다른 WG는 load() 시 override)
    state_file: Path = field(
        default_factory=lambda: axis.tree_path("logs", wg="RAN5", phase=11, root=PROJECT_ROOT) / "phase11_state.json"
    )

    # Phase-10 사용자 설정과 CR 선행 조회가 같은 이력을 사용한다.
    _phase10_state_file: Path | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        require_tls_verification(self.base.ftp_verify_ssl)
        require_tls_verification(self.ftp_verify_ssl)

    @classmethod
    def load(cls, config_path: Path | None = None) -> "Phase11Config":
        """pipeline_config.json에서 Phase-10 + Phase-11 설정 로드."""
        path = config_path or CONFIG_PATH
        base = load_config(path)

        config = cls(base=base)
        config._phase10_state_file = _p10_mod.state_path_for_config(path, wg=base.wg)

        # Phase-11 전용 섹션 로드
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        p11 = data.get("phase11", {})

        # === WG 기반 기본값 재설정 (phase11 section 로드 전) ===
        # 경로·컬렉션·상태 기본값은 설정 WG에서 정합니다.
        wg = base.wg
        wg_lower = wg.lower()
        config.ts_docx_input_dir = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TS" / wg
        config.cr_csv_dir = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / wg / "source"
        config.cr_docx_input_dir = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / wg / "derived"
        config.tr_docx_input_dir = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / wg
        config.tr_impact_csv = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / wg / "tr_impact_mapping.csv"
        config.ts_collection = f"{wg_lower}_ts_sections"
        config.cr_collection = f"{wg_lower}_cr_chunks"
        config.tr_collection = f"{wg_lower}_tr_sections"
        config.state_file = axis.tree_path("logs", wg=wg, phase=11, root=PROJECT_ROOT) / "phase11_state.json"
        # === qdrant.collections 로드 (실제 컬렉션명이 명시된 경우만) ===
        qdrant_cols = data.get("qdrant", {}).get("collections", {})
        def _valid_col(name: str) -> bool:
            # 설명 문자열(Phase-X ...)이 아니라 실제 컬렉션명인지 체크
            return bool(name) and " " not in name and not name.startswith("Phase-")
        for cfg_key, attr in [
            ("ts_sections", "ts_collection"),
            ("cr_chunks", "cr_collection"),
            ("tr_sections", "tr_collection"),
        ]:
            val = qdrant_cols.get(cfg_key, "")
            if _valid_col(val):
                setattr(config, attr, val)

        # TS
        ts = p11.get("ts", {})
        if "scope_specs" in ts:
            config.ts_scope_specs = ts["scope_specs"]
        if "docx_input_dir" in ts:
            config.ts_docx_input_dir = PROJECT_ROOT / ts["docx_input_dir"]
        if "ftp_root_url" in ts:
            config.ftp_root_url = ts["ftp_root_url"]
        if "scope_specs" not in ts and config.ts_docx_input_dir.exists():
            config.ts_scope_specs = sorted(d.name for d in config.ts_docx_input_dir.iterdir()
                                           if d.is_dir() and not d.name.startswith("."))
        if (not isinstance(config.ts_scope_specs, list)
                or any(not isinstance(spec, str) or not spec.strip()
                       for spec in config.ts_scope_specs)
                or len(set(config.ts_scope_specs)) != len(config.ts_scope_specs)):
            raise ValueError("phase11.ts.scope_specs must be a list of unique, nonblank strings")

        if "pinned_archives" in ts:
            if not ts["pinned_archives"]:
                raise ValueError("pinned_archives must contain at least one explicit archive")
            from collection_sources import validate_archive_pins
            config.ts_pinned_archives = validate_archive_pins(
                ts["pinned_archives"], specs=config.ts_scope_specs)
            if config.ts_pinned_archives and set(config.ts_pinned_archives) != set(config.ts_scope_specs):
                raise ValueError("pinned_archives must cover every TS in scope_specs")

        # CR
        cr = p11.get("cr", {})
        if "csv_dir" in cr:
            config.cr_csv_dir = PROJECT_ROOT / cr["csv_dir"]
        if "docx_input_dir" in cr:
            config.cr_docx_input_dir = PROJECT_ROOT / cr["docx_input_dir"]
        if "crawler_script" in cr:
            config.cr_crawler_script = PROJECT_ROOT / cr["crawler_script"]
        if "releases" in cr:
            config.cr_releases = cr["releases"]

        # TR
        tr = p11.get("tr", {})
        if "docx_input_dir" in tr:
            config.tr_docx_input_dir = PROJECT_ROOT / tr["docx_input_dir"]
        if "tr_impact_csv" in tr:
            config.tr_impact_csv = PROJECT_ROOT / tr["tr_impact_csv"]

        # FTP 설정
        ftp = p11.get("ftp", {})
        if "root_url" in ftp:
            config.ftp_root_url = ftp["root_url"]
        if "timeout" in ftp:
            config.ftp_timeout = ftp["timeout"]
        config.ftp_verify_ssl = require_tls_verification(ftp.get("verify_ssl", config.ftp_verify_ssl))
        if "tsg_ftp_url" in cr:
            config.cr_tsg_ftp_url = cr["tsg_ftp_url"]

        # 상태 파일
        if "state_file" in p11:
            config.state_file = PROJECT_ROOT / p11["state_file"]

        return config

    # --- 편의 속성: Phase-10 base 위임 ---

    @property
    def neo4j_uri(self) -> str:
        return self.base.neo4j_uri

    @property
    def neo4j_user(self) -> str:
        return self.base.neo4j_user

    @property
    def neo4j_password(self) -> str:
        return self.base.neo4j_password

    @property
    def neo4j_database(self) -> str:
        return self.base.neo4j_database

    @property
    def qdrant_host(self) -> str:
        return self.base.qdrant_host

    @property
    def qdrant_port(self) -> int:
        return self.base.qdrant_port

    def validate_spec_number(self, spec_number: str) -> tuple[bool, str]:
        """TS specNumber 유효성 검사. Spec §4.1 V-2."""
        if spec_number not in self.ts_scope_specs:
            return False, (
                f"범위 밖: {spec_number}. "
                f"허용: {', '.join(self.ts_scope_specs)}"
            )
        return True, ""

    def get_ts_docx_dir(self, spec_number: str) -> Path:
        """TS DOCX 디렉토리 경로."""
        return self.ts_docx_input_dir / spec_number

    def get_tr_docx_dir(self, tr_number: str) -> Path:
        """TR DOCX 디렉토리 경로."""
        return self.tr_docx_input_dir / tr_number

    @property
    def wg_name(self) -> str:
        """설정한 WG 이름. 경로 구성에 사용합니다."""
        return self.base.wg

    @property
    def phase10_state_path(self) -> Path:
        """Spec §2.4 D-CR-1: Phase-10 실행과 같은 상태 파일을 조회한다."""
        return (self._phase10_state_file or
                _p10_mod.state_path_for_config(wg=self.base.wg))

    def phase_script(self, phase: int, subdir: str, filename: str) -> Path:
        """Phase-3~9 스크립트 경로를 WG-first 구조로 반환.

        예: phase_script(3, "ts-parser", "parse_ts_docx.py")
          RAN4 → scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/parse_ts_docx.py
          RAN2 → scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/parse_ts_docx.py
        """
        return PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / self.base.wg / f"phase-{phase}" / subdir / filename

    def parsed_dir(self, kind: str) -> Path:
        """Phase-3·5·7·9 파싱 결과 디렉토리 (WG-aware).

        kind: "ts" | "tr" | "ts_vdb" | "tr_vdb"
        """
        wg = self.wg_name
        if kind == "ts":
            return PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / wg
        if kind == "tr":
            return PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / wg
        if kind == "ts_vdb":
            return PROJECT_ROOT / "vectordb" / "parsed" / "ts" / wg
        if kind == "tr_vdb":
            return PROJECT_ROOT / "vectordb" / "parsed" / "tr" / wg
        raise ValueError(f"unknown parsed_dir kind: {kind}")


def load_phase11_config(config_path: Path | None = None) -> Phase11Config:
    """Phase11Config 로드 단축 함수."""
    return Phase11Config.load(config_path)
