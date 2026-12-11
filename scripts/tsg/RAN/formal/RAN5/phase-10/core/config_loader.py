#!/usr/bin/env python3
"""
Phase-10 설정 관리 체계. Spec §2.1~§2.4 구현.

PipelineConfig: 설정 항목 읽기 (pipeline_config.json)
StateManager: 상태 정보 읽기/쓰기 (incremental_state.json)

설정 항목: 환경·운영 정책에 따라 달라지는 값 (범위 설정 + 환경 설정)
상태 정보: 파이프라인이 자동 기록·조회하는 실행 이력 (처리 이력)
"""

import json
import os
import sys
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# === 경로 상수 ===
PROJECT_ROOT = Path(__file__).resolve().parents[7]  # spectra/
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.update_runtime import read_state_document, save_state_checked  # noqa: E402
from tls_policy import require_tls_verification  # noqa: E402

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

#: 이 사본이 맡은 WG. 트리 경로도 FTP URL 도 이 이름 하나에서 축이 조립한다.
#: WG 이름을 자리마다 다시 적으면 `wg` 만 바꾼 설정이 남의 WG 경로를 조용히 쓴다.
WG = "RAN5"


def write_json_atomic(path: Path, data: Any) -> None:
    """직렬화와 쓰기가 끝난 파일로 교체하여 기존 기록을 보존한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent,
                prefix=f".{path.name}.", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

# .env 로드 (Phase-1/2/6과 동일 패턴)
load_dotenv(PROJECT_ROOT / ".env")
CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
# 기본값은 RAN5 (WG-first 구조). RAN5 Phase-10 전용 복제본
CONFIG_PATH = CONFIG_DIR / "pipeline_config.json"
STATE_PATH = axis.tree_path("logs", wg=WG, phase=10, root=PROJECT_ROOT) / "incremental_state.json"


def state_path_for_config(config_path: Path | None = None, *, wg: str = WG) -> Path:
    """Spec §2.2: 기본 설정은 운영 로그의 이력을, 사용자 설정은 인접 이력을 읽는다.

    기본 설정 파일을 명시해도 생략했을 때와 같은 상태를 사용한다.
    이 함수는 경로만 선택하며 파일을 만들거나 옮기지 않는다.
    """
    default_config = axis.tree_path("scripts", wg=wg, phase=10, root=PROJECT_ROOT) / "config" / "pipeline_config.json"
    if config_path is None or Path(config_path).resolve() == default_config.resolve():
        return axis.tree_path("logs", wg=wg, phase=10, root=PROJECT_ROOT) / "incremental_state.json"
    return Path(config_path).parent / "incremental_state.json"


# === 회의 식별자 정규화 (Spec §2.3 D-3) ===
# Phase-1 canonicalMeetingNumber 생성 규칙 재사용

def normalize_meeting_id(raw_id: str, wg: str = WG) -> str:
    """FTP 폴더명 → canonicalMeetingNumber 변환.

    규칙 정본: docs/tsg/build/standards/meeting_id_normalization.md §3.2. 그 절이 가르는
    두 형태 중 **정본형**(개최 형식 표시를 지운 쪽)을 만드는 것이 이 함수다. 표시를
    남기는 **보유형**은 phase-6 `parse_tdoc_lib.convert_meeting_id` 가 만들고, 둘은
    앉는 자리가 다르다 — `Meeting.canonicalMeetingNumber` ↔ `Meeting.meetingNumber`.
    두 형태를 글자 그대로 견주면 같은 회의가 서로 없는 회의로 보인다(§3.3).
    규칙이 갈라졌을 때 어디서 드러나는가는 같은 문서 §4.3.
    e-meeting 표시(`-e`/`_e`/`_Electronic`)와 RAN5 개최지 접미사는 지우고,
    bis 표시는 폴더가 적은 그대로 소문자로 남긴다.

        TSGR1_123        → RAN1#123
        TSGR1_105-e      → RAN1#105
        TSGR3_121-bis    → RAN3#121bis
        TSGR4_94_eBis    → RAN4#94bis
        TSGR5__107_Malta → RAN5#107

    번호로 시작하지 않는 폴더(`TSGR1_AH`, `TSGR5_WorkShop…`)와 취소된 회의는
    회의가 아니므로 빈 문자열을 돌려준다. 호출부는 이 값으로 걸러낸다.
    """
    name = raw_id
    prefix = f"TSGR{wg[-1]}_"
    if name.upper().startswith(prefix.upper()):
        name = name[len(prefix):]
    name = name.lstrip("_")  # RAN5 100번대는 밑줄이 둘이다

    match = re.match(r'(\d+)(.*)$', name)
    if not match:
        return ""
    number, rest = match.group(1), match.group(2)
    if re.search(r'cancel', rest, flags=re.IGNORECASE):
        return ""

    rest = re.sub(r'[-_]e(?=bis$)', '', rest, flags=re.IGNORECASE)  # _eBis
    rest = re.sub(r'[-_]?e$', '', rest, flags=re.IGNORECASE)        # -e / _e
    rest = re.sub(r'_[A-Za-z][A-Za-z\-]*$', '', rest)               # 개최지 접미사
    rest = rest.replace('-', '').replace('_', '').lower()
    return f"{wg}#{number}{rest}"


def meeting_id_to_ftp_folder(meeting_id: str, base_dir: Path | None = None) -> str:
    """canonicalMeetingNumber → FTP 폴더명 변환.

        RAN1#123 → TSGR1_123
        RAN3#121bis → TSGR3_121-bis (base_dir 아래 실재하는 이름)

    한 회의의 폴더명은 WG 마다 다르게 적혀 있어(하이픈 bis · RAN5 개최지 접미사)
    ID 만으로는 복원되지 않는다. base_dir 를 주면 그 아래 실재하는 이름 중
    같은 ID 로 정규화되는 것을 돌려주고, 못 찾으면 규범형을 돌려준다 (표준 §3.1).
    """
    match = re.match(r'^RAN(\d)#(.+)$', meeting_id)
    if not match:
        return meeting_id
    wg_num, suffix = match.group(1), match.group(2)
    canonical = f"TSGR{wg_num}_{suffix}"
    if base_dir is None or not base_dir.is_dir():
        return canonical

    number_match = re.match(r'\d+', suffix)
    number = number_match.group(0) if number_match else suffix
    candidates = [p for p in base_dir.glob(f"TSGR{wg_num}_*{number}*")
                  if p.is_dir()
                  and normalize_meeting_id(p.name, wg=f"RAN{wg_num}") == meeting_id]
    if not candidates:
        return canonical

    # 한 회의가 폴더 둘로 남아 있는 자리가 있다 — 취소된 대면 회의의 빈 껍데기와
    # 실제로 열린 e-meeting 이 같은 ID 로 정규화된다(예: TSGR1_101 · TSGR1_101-e).
    # 이름이 규범형과 같다는 것은 회의를 담고 있다는 뜻이 아니므로, 이름이 아니라
    # 담긴 문서 수로 고른다. 같으면 이름 순으로 정해 실행마다 흔들리지 않게 한다.
    def weight(p: Path) -> tuple[int, str]:
        return (sum(1 for f in p.rglob("*") if f.is_file()), p.name)

    return max(candidates, key=weight).name


def canonicalize_meeting_id(recorded_id: str, wg: str = WG) -> str:
    """이미 기록된 회의 식별자를 현행 문법으로 다시 좁힌다.

        RAN5#109-e   → RAN5#109
        RAN5#121-bis → RAN5#121bis
        RAN5#84b     → RAN5#84b   (이미 현행이면 그대로)

    처리 이력·설정에 적힌 ID 는 그것이 적히던 때의 문법을 담는다. 문법이 바뀌면
    대조가 어긋나고, 어긋남은 이미 처리한 회의가 신규로 되살아나는 방식으로만
    드러난다. 그래서 읽는 자리에서 한 번 좁혀 쓴다 — 기록 파일은 건드리지 않는다.
    문법을 normalize_meeting_id 한 곳에만 두기 위해 폴더명 형태로 되돌린 뒤
    그것을 통과시킨다. 좁혀지지 않는 값은 판단하지 않고 그대로 돌려준다.
    """
    owner = re.match(r'^(RAN\d)#', recorded_id)
    resolved = owner.group(1) if owner else wg
    folder_form = recorded_id.replace(f"{resolved}#", f"TSGR{resolved[-1]}_", 1)
    return normalize_meeting_id(folder_form, wg=resolved) or recorded_id


def parsed_meeting_dir_names(meeting_id: str, wg: str = WG,
                            parsed_base: Path | None = None) -> list[str]:
    """정본형 회의 ID → 파싱 산출 트리에 **실재하는** 디렉토리 이름들.

        RAN3#127bis → ["RAN3#127-bis"]
        RAN1#100    → ["RAN1#100", "RAN1#100-e"]   (두 회의가 한 정본형 자리를 나눠 쓸 때)

    파싱 산출 트리의 디렉토리 이름은 정본형이 아니다. 그 이름은 phase-6 이 TDoc
    List 파일명에서 읽은 형태 그대로이고(개최 형식 표시를 남긴다), Qdrant
    `payload.meetingId` 는 그 디렉토리 이름을 그대로 받아 적는다
    (`phase-6/qdrant/02_load_qdrant.load_chunks_from_directory`). 그래서 정본형
    한 값으로 그 자리를 부르면 bis·e 회의는 한 건도 걸리지 않는다.

    이름을 새로 짓지 않고 **찾는다** — base 아래 실재하는 이름을 규칙 한 벌
    (`canonicalize_meeting_id`) 로 접어 target 과 견준다. 새 문법을 만들지 않으므로
    규칙은 한 자리에 남고, 트리 이름이 나중에 정리되어도 이 함수는 그대로 맞는다.
    `meeting_id_to_ftp_folder` 가 FTP 폴더명에 대해 하는 일과 같은 꼴이다.

    맞는 이름이 여럿이면 **전부** 돌려준다. 하나만 골라 돌려주면 갈라진 트리의
    나머지 절반이 조용히 빠져, 좁힘이 결손을 만들고도 성공의 모습을 쓴다.
    맞는 이름이 없으면 빈 목록이다 — 호출부가 부재를 0 건으로 흡수하지 않도록
    부재는 값이 아니라 빈 목록으로 돌려준다.
    """
    base = parsed_base or axis.tree_path("vectordb_parsed", doc_type="tdocs", wg=wg)
    if not base.is_dir():
        return []
    target = canonicalize_meeting_id(meeting_id, wg=wg)
    return sorted(p.name for p in base.iterdir()
                  if p.is_dir() and canonicalize_meeting_id(p.name, wg=wg) == target)


def extract_meeting_number(meeting_id: str) -> int:
    """canonicalMeetingNumber에서 숫자 부분 추출.

    RAN5#123 → 123
    RAN2#131bis → 131
    """
    match = re.search(r'#(\d+)', meeting_id)
    if match:
        return int(match.group(1))
    raise ValueError(f"회의 번호 추출 실패: {meeting_id}")


# === PipelineConfig (Spec §2.1 설정 항목) ===

@dataclass
class PipelineConfig:
    """설정 항목 읽기. pipeline_config.json 기반."""

    # 범위 설정
    wg: str = WG
    meeting_start: int = 76
    meeting_end: int = 110

    # 환경 설정 — Neo4j
    neo4j_uri: str = axis.bolt_uri(WG)
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"

    # 환경 설정 — Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_tdoc_collection: str = "ran5_tdoc_chunks"

    # 환경 설정 — FTP
    ftp_base_url: str = axis.ftp_url(WG, trailing_slash=True)
    ftp_verify_ssl: bool = True
    ftp_timeout: int = 60

    # 임베딩 모델·차원·배치는 이 설정이 갖지 않는다. 컬렉션 → 인코더 선언은
    # scripts/common/common/embedding_registry.py 한 곳이고, Phase-10 V-4 와 Phase-11
    # 적재가 모두 그 선언에서 가져온다(아래 load_config 의 embedding 블록 거절 참고).

    source_manifest: Path | None = None

    # 경로
    source_dir: Path = field(default_factory=lambda: axis.tree_path(
        "corpus", wg=WG, doc_type="meetings", slot="source"))
    derived_dir: Path = field(default_factory=lambda: axis.tree_path(
        "corpus", wg=WG, doc_type="meetings", slot="derived"))
    logs_dir: Path = field(default_factory=lambda: axis.tree_path(
        "logs", wg=WG, phase="phase-10"))

    def __post_init__(self) -> None:
        require_tls_verification(self.ftp_verify_ssl)

    @classmethod
    def load(cls, config_path: Path | None = None) -> "PipelineConfig":
        """pipeline_config.json에서 설정 로드."""
        path = config_path or CONFIG_PATH
        if not path.exists():
            raise FileNotFoundError(f"설정 파일 없음: {path}")

        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        # WG별 DB·FTP·기본 경로가 이 진입점에 고정되어 있으므로 설정도 같은 WG를 사용한다.
        scope = data.get("scope", {})
        requested_wg = scope.get("wg", WG)
        if requested_wg != WG:
            raise ValueError(
                f"{WG} 진입점의 scope.wg는 {WG}이어야 합니다: {requested_wg!r}. "
                "해당 WG의 phase-10 진입점을 사용하십시오."
            )
        config = cls()

        # 범위 설정
        config.wg = requested_wg
        meeting_range = scope.get("meeting_range", {})
        config.meeting_start = meeting_range.get("start", config.meeting_start)
        config.meeting_end = meeting_range.get("end", config.meeting_end)

        # Neo4j
        neo4j = data.get("neo4j", {})
        config.neo4j_uri = neo4j.get("uri", config.neo4j_uri)
        config.neo4j_user = neo4j.get("user", config.neo4j_user)
        config.neo4j_database = neo4j.get("database", config.neo4j_database)
        pw_env = neo4j.get("password_env", "NEO4J_PASSWORD")
        config.neo4j_password = credentials.secret(pw_env)

        # Qdrant
        qdrant = data.get("qdrant", {})
        config.qdrant_host = qdrant.get("host", config.qdrant_host)
        config.qdrant_port = qdrant.get("port", config.qdrant_port)
        collections = qdrant.get("collections", {})
        config.qdrant_tdoc_collection = collections.get("tdoc_chunks", config.qdrant_tdoc_collection)

        # FTP
        ftp = data.get("ftp", {})
        config.ftp_base_url = ftp.get("base_url", config.ftp_base_url)
        config.ftp_verify_ssl = require_tls_verification(ftp.get("verify_ssl", config.ftp_verify_ssl))
        config.ftp_timeout = ftp.get("timeout", config.ftp_timeout)

        # Embedding
        emb = data.get("embedding", {})
        # 주의: 모델·차원·배치를 여기서 받으면 임베딩 공간의 정본이 두 벌이 된다. 실제
        # 인코더는 embedding_registry 가 컬렉션마다 정하고, 이 값은 상태 기록에만 흘러가
        # 쓰이지 않은 모델 이름을 적었다. 조용히 무시하면 바꾼 설정이 지켜지는 것처럼
        # 보이므로 소리내어 거절한다.
        for space_key in ("model", "dimension", "batch_size"):
            if space_key in emb:
                raise ValueError(
                    f"pipeline_config.json 의 embedding.{space_key} 는 더 이상 쓰이지 "
                    "않습니다 — 임베딩 공간은 scripts/common/common/embedding_registry.py 가 "
                    "컬렉션마다 정합니다. 이 키를 삭제하십시오."
                )
        # 옛 키 embedding.truncation_chars 는 글자 수로 재던 안전장치의 잔재다.
        # 한도는 토큰 단위(8192 tokens)이고 로더가 보내기 직전 토큰으로 자른다.
        # 조용히 무시하면 설정이 지켜지는 것처럼 보이므로 소리내어 거절한다.
        if "truncation_chars" in emb:
            raise ValueError(
                "pipeline_config.json 의 embedding.truncation_chars 는 더 이상 쓰이지 않습니다 — "
                "임베딩 한도는 글자가 아니라 토큰 단위입니다. 이 키를 삭제하십시오."
            )

        # 임베딩 호출은 Phase-6/8 로더가 자기 설정으로 한다. 여기서 엔드포인트와
        # 키 환경변수를 또 선언하면 읽는 쪽이 없는데도 호출 경로가 있는 것처럼 보인다.
        for dead_key in ("api_base_url", "api_key_env"):
            if dead_key in emb:
                raise ValueError(
                    f"pipeline_config.json 의 embedding.{dead_key} 는 더 이상 쓰이지 "
                    "않습니다 — 임베딩 엔드포인트는 Phase-6/8 로더가 직접 정합니다. "
                    "이 키를 삭제하십시오."
                )

        # Phase-10/11 은 LLM 을 부르지 않는다. 그런데도 llm 블록이 모델 이름과
        # OPENROUTER_API_KEY 를 선언하고 있으면, 읽는 쪽이 없는데도 '허용된 호출
        # 경로'로 읽힌다. 조용히 무시하면 설정이 지켜지는 것처럼 보이므로 거절한다.
        if "llm" in data:
            raise ValueError(
                "pipeline_config.json 의 llm 블록은 더 이상 쓰이지 않습니다 — "
                "Phase-10/11 파이프라인은 LLM 을 호출하지 않습니다. 이 블록을 삭제하십시오."
            )

        collection = data.get("collection", {})
        if not isinstance(collection, dict):
            raise ValueError("collection must be an object")
        if "source_manifest" in collection:
            selected = collection["source_manifest"]
            if not isinstance(selected, str) or not selected.strip():
                raise ValueError("collection.source_manifest must be a nonempty path")
            config.source_manifest = PROJECT_ROOT / selected

        # 경로
        paths = data.get("paths", {})
        if "source" in paths:
            config.source_dir = PROJECT_ROOT / paths["source"]
        if "derived" in paths:
            config.derived_dir = PROJECT_ROOT / paths["derived"]
        if "logs" in paths:
            config.logs_dir = PROJECT_ROOT / paths["logs"]

        return config

    def validate_meeting_id(self, meeting_id: str) -> tuple[bool, str]:
        """실행 파라미터 유효성 검사 (Spec §4.1 V-2).

        Returns: (valid, reason)
        """
        # 형식 검사 (canonicalMeetingNumber: {WG}# + 숫자 + 선택적 소문자 접미사)
        pattern = rf'{re.escape(self.wg)}#\d+[a-z]{{0,3}}'
        if not re.fullmatch(pattern, meeting_id):
            return False, f"잘못된 형식: {meeting_id}. 예: {self.wg}#123, {self.wg}#122b"

        # 범위 검사
        num = extract_meeting_number(meeting_id)
        if num < self.meeting_start:
            return False, f"범위 밖 (시작): {meeting_id}. 최소: {self.wg}#{self.meeting_start}"
        if num > self.meeting_end:
            return False, f"범위 밖 (끝): {meeting_id}. 최대: {self.wg}#{self.meeting_end}. 범위 갱신 필요"

        return True, ""


# === StateManager (Spec §2.2 상태 정보) ===

@dataclass
class MeetingState:
    """회의별 상세 처리 이력 (Spec §4.2)."""
    status: str  # "completed" | "failed" | "not_ready" | "in_progress"
    tasks_completed: list[int] = field(default_factory=list)  # [1, 2, 3, 4]
    task_results: dict[str, Any] = field(default_factory=dict)
    started_at: str | None = None
    completed_at: str | None = None
    failed_task: int | None = None
    failure_reason: str | None = None
    # 대기는 실패와 다른 자리에 적는다 — 상류가 아직 내놓지 않은 것이지
    # 이쪽이 깨진 것이 아니다.
    blocked_task: int | None = None
    block_reason: str | None = None


class StateManager:
    """상태 정보 읽기/쓰기. incremental_state.json 기반.

    상태 정보는 파이프라인이 자동 기록·조회하는 실행 이력이다.
    운영자가 직접 수정하지 않는다. (Spec §2.2)
    """

    def __init__(self, state_path: Path | None = None):
        self._path = state_path or STATE_PATH
        self._revision = None
        self._data = self._load()

    def _load(self) -> dict:
        if not self._path.exists():
            self._revision = None
            return {
                "processed_meetings": [],
                "meeting_details": {},
                "last_updated": "",
            }
        data, self._revision = read_state_document(self._path)
        # embedding_model_version 은 이 파이프라인이 더 이상 읽지도 쓰지도 않는 키다.
        # 로드할 때 버리면 다음 _save() 가 파일에서 뺀다. 로드 자체는 파일을 쓰지 않는다.
        data.pop("embedding_model_version", None)
        return data

    def _save(self) -> None:
        self._data["last_updated"] = datetime.now(timezone.utc).isoformat()
        self._revision = save_state_checked(
            self._path, self._data, self._revision, write_json_atomic,
        )

    # --- 처리 이력 조회 (Spec §2.2) ---

    def get_processed_meetings(self) -> list[str]:
        """처리 완료 회의 목록 (canonicalMeetingNumber).

        파일에 적힌 ID 는 적히던 때의 문법을 담으므로 읽는 자리에서 현행 문법으로
        좁혀 돌려준다. 좁힘을 사용 코드마다 반복시키면 언젠가 한 곳이 빠지고, 빠진
        곳은 이미 처리한 회의를 신규로 되살리는 방식으로만 드러난다.
        """
        # 재처리의 상세 상태는 이전 완료 목록보다 우선한다. 정본 ID의 최신 기록이
        # 있으면 같은 회의의 옛 별칭 기록 대신 사용한다.
        details = self._data.get("meeting_details", {})
        unfinished = set()
        for meeting_id, detail in details.items():
            canonical = canonicalize_meeting_id(meeting_id)
            current = details.get(canonical, detail)
            task1 = current.get("task_results", {}).get("task_1", {})
            selected = (task1.get("collection_scope") == "selected_files" or
                        task1.get("collection", {}).get("scope") == "selected_files")
            # 선택 파일의 완료 기록을 전체 회의 수집의 완료로 재사용하지 않는다.
            # 전체 수집을 다시 마치면 Task-1 결과가 교체되어 정상 완료로 읽힌다.
            if selected or current.get("status") in {"in_progress", "failed", "not_ready"}:
                unfinished.add(canonical)
        return [canonical for meeting_id in self._data.get("processed_meetings", [])
                if (canonical := canonicalize_meeting_id(meeting_id)) not in unfinished]


    def get_meeting_detail(self, meeting_id: str) -> MeetingState | None:
        """회의별 상세 처리 이력 조회."""
        details = self._data.get("meeting_details", {})
        if meeting_id not in details:
            return None
        d = details[meeting_id]
        return MeetingState(
            status=d.get("status", ""),
            tasks_completed=d.get("tasks_completed", []),
            task_results=d.get("task_results", {}),
            started_at=d.get("started_at"),
            completed_at=d.get("completed_at"),
            failed_task=d.get("failed_task"),
            failure_reason=d.get("failure_reason"),
            blocked_task=d.get("blocked_task"),
            block_reason=d.get("block_reason"),
        )

    # --- 처리 이력 기록 ---

    def start_meeting(self, meeting_id: str) -> None:
        """회의 처리를 시작하고 해당 회의의 이전 전체 완료 표시를 내린다."""
        canonical = canonicalize_meeting_id(meeting_id)
        self._data["processed_meetings"] = [
            recorded for recorded in self._data.get("processed_meetings", [])
            if canonicalize_meeting_id(recorded) != canonical
        ]
        details = self._data.setdefault("meeting_details", {})
        details[meeting_id] = {
            "status": "in_progress",
            "tasks_completed": [],
            "task_results": {},
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
            "failed_task": None,
            "failure_reason": None,
            "blocked_task": None,
            "block_reason": None,
        }
        self._save()

    def complete_task(self, meeting_id: str, task_num: int,
                      results: dict | None = None) -> None:
        """Task 완료 기록 (Spec §4.2)."""
        details = self._data.setdefault("meeting_details", {})
        if meeting_id not in details:
            self.start_meeting(meeting_id)

        detail = details[meeting_id]
        if task_num not in detail["tasks_completed"]:
            detail["tasks_completed"].append(task_num)
            detail["tasks_completed"].sort()

        if results:
            detail["task_results"][f"task_{task_num}"] = {
                **results,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }

        self._save()

    def reopen_meeting(self, meeting_id: str) -> None:
        """재실행이 쓰기 전에 기존 완료 표시를 내리고 Task 이력은 유지한다."""
        detail = self._data.get("meeting_details", {}).get(meeting_id)
        if detail is not None and detail.get("status") == "completed":
            detail["status"] = "in_progress"
            detail["completed_at"] = None
            self._save()

    def complete_meeting(self, meeting_id: str) -> None:
        """회의 전체 처리 완료 기록."""
        details = self._data.setdefault("meeting_details", {})
        if meeting_id in details:
            details[meeting_id]["status"] = "completed"
            details[meeting_id]["completed_at"] = datetime.now(timezone.utc).isoformat()

        # processed_meetings에 추가
        processed = self._data.setdefault("processed_meetings", [])
        if meeting_id not in processed:
            processed.append(meeting_id)

        self._save()

    def fail_task(self, meeting_id: str, task_num: int, reason: str) -> None:
        """Task 실패 기록 (Spec §4.3)."""
        details = self._data.setdefault("meeting_details", {})
        if meeting_id not in details:
            self.start_meeting(meeting_id)

        detail = details[meeting_id]
        detail["status"] = "failed"
        detail["failed_task"] = task_num
        detail["failure_reason"] = reason
        # 실패한 Task를 완료 목록에서 제거 (상태 정합성 보장)
        if task_num in detail["tasks_completed"]:
            detail["tasks_completed"].remove(task_num)
        self._save()

    def defer_task(self, meeting_id: str, task_num: int, reason: str) -> None:
        """상류 미발행으로 처리 대상이 아님을 기록한다.

        실패와 같은 칸에 적으면 기다리는 회의와 고장난 회의가 한 표지를 쓴다.
        부재를 0 이 아니라 사유를 단 표지로 남긴다.
        """
        details = self._data.setdefault("meeting_details", {})
        if meeting_id not in details:
            self.start_meeting(meeting_id)

        detail = details[meeting_id]
        detail["status"] = "not_ready"
        detail["blocked_task"] = task_num
        detail["block_reason"] = reason
        detail["failed_task"] = None
        detail["failure_reason"] = None
        self._save()

    def is_task_completed(self, meeting_id: str, task_num: int) -> bool:
        """선행 Task 완료 여부 확인 (Spec §4.1 V-3)."""
        detail = self.get_meeting_detail(meeting_id)
        if detail is None:
            return False
        return task_num in detail.tasks_completed


# === 편의 함수 ===

def load_config(config_path: Path | None = None) -> PipelineConfig:
    """PipelineConfig 로드 단축 함수."""
    return PipelineConfig.load(config_path)


def load_state(state_path: Path | None = None) -> StateManager:
    """StateManager 로드 단축 함수."""
    return StateManager(state_path)
