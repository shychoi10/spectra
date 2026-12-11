#!/usr/bin/env python3
"""phase11_state.py — TS·CR·TR 갱신 상태를 원자적으로 저장한다.

Spec: docs/common/process/internal_update_guide.md §5.
Ontology: 상태 JSON만 관리하며 그래프에 적재하지 않는다.
Cycle: Phase-11 Task별 완료·실패·재개 이력 관리.
배경: 저장 전 SHA로 동시 변경을 확인하고 저장 실패 후 디스크 상태를 다시 읽는다.
사용: WG core/state_ext.py가 상태 경로와 원자적 저장 함수를 전달한다.
LLM 호출: 없음.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from common.update_runtime import read_state_document, save_state_checked


def write_json_atomic(path: Path, data, *, indent: int = 2) -> None:
    """직렬화·교체 실패 시 기존 JSON을 보존하고 임시 파일을 정리한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=indent)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@dataclass
class TaskResult:
    """개별 Task 실행 결과."""
    status: str  # "SUCCESS" | "FAILED" | "SKIPPED"
    metrics: dict[str, Any] = field(default_factory=dict)
    started_at: str | None = None
    completed_at: str | None = None
    failure_reason: str | None = None


class Phase11StateManager:
    """Phase-11 상태 정보 읽기/쓰기. phase11_state.json 기반.

    상태 구조:
    {
      "ts_pipeline": { "<specNumber>": { ... } },
      "cr_pipeline": { "<meetingId>": { ... } },
      "tr_pipeline": { "<trNumber>": { ... } },
      "last_updated": ""
    }
    """

    def __init__(self, state_path: Path):
        self._path = state_path
        self._revision = None
        self._data = self._load()

    def _write_json(self, path: Path, data, *, indent: int = 2) -> None:
        """저장 구현을 분리하여 WG 진입점에서 writer를 지정할 수 있게 한다."""
        write_json_atomic(path, data, indent=indent)

    def _load(self) -> dict:
        if not self._path.exists():
            self._revision = None
            return {
                "ts_pipeline": {},
                "cr_pipeline": {},
                "tr_pipeline": {},
                "last_updated": "",
            }
        data, self._revision = read_state_document(self._path)
        if not isinstance(data, dict):
            raise ValueError("Phase-11 state must be a JSON object")
        for key in ("ts_pipeline", "cr_pipeline", "tr_pipeline"):
            pipeline = data.get(key, {})
            if not isinstance(pipeline, dict):
                raise ValueError(f"{key} must be an object")
            for target, entry in pipeline.items():
                if not isinstance(entry, dict):
                    raise ValueError(f"{key}.{target} must be an object")
                completed = entry.get("tasks_completed", [])
                if (not isinstance(completed, list)
                        or any(type(task) is not int or task < 0 for task in completed)):
                    raise ValueError(f"{key}.{target}.tasks_completed must contain nonnegative integers")
        # embedding_model_version 은 이 파이프라인이 더 이상 읽지도 쓰지도 않는 키다.
        # 로드할 때 버리면 다음 _save() 가 파일에서 뺀다. 로드 자체는 파일을 쓰지 않는다.
        data.pop("embedding_model_version", None)
        return data

    def _save(self) -> None:
        try:
            self._data["last_updated"] = datetime.now(timezone.utc).isoformat()
            self._revision = save_state_checked(
                self._path, self._data, self._revision, self._write_json,
            )
        except BaseException:
            # 교체 뒤 중단도 포함하여 실제 게시된 파일을 같은 객체의 상태로 읽는다.
            self._data = self._load()
            raise

    # === TS Pipeline 상태 ===

    def get_ts_entry(self, spec_number: str) -> dict | None:
        """TS 처리 이력 조회."""
        return self._data.get("ts_pipeline", {}).get(spec_number)

    def is_ts_task_completed(self, spec_number: str, task_num: int) -> bool:
        """지정한 TS의 선행 Task가 완료되었는지 반환한다."""
        entry = self.get_ts_entry(spec_number)
        if entry is None:
            return False
        return task_num in entry.get("tasks_completed", [])

    def start_ts(self, spec_number: str) -> None:
        """TS 처리 시작 기록."""
        pipeline = self._data.setdefault("ts_pipeline", {})
        pipeline[spec_number] = {
            "status": "in_progress",
            "tasks_completed": [],
            "task_results": {},
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
        }
        self._save()

    def complete_ts_task(self, spec_number: str, task_num: int,
                         results: dict | None = None) -> None:
        """TS Task 완료 기록."""
        pipeline = self._data.setdefault("ts_pipeline", {})
        if spec_number not in pipeline:
            self.start_ts(spec_number)
        entry = pipeline[spec_number]
        if task_num not in entry["tasks_completed"]:
            entry["tasks_completed"].append(task_num)
            entry["tasks_completed"].sort()
        if results:
            entry["task_results"][f"task_{task_num}"] = {
                **results,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
        self._save()

    def complete_ts(self, spec_number: str, version: str = "") -> None:
        """TS 전체 처리 완료 기록."""
        pipeline = self._data.setdefault("ts_pipeline", {})
        if spec_number in pipeline:
            pipeline[spec_number]["status"] = "completed"
            pipeline[spec_number]["completed_at"] = datetime.now(timezone.utc).isoformat()
            pipeline[spec_number].pop("failed_task", None)
            pipeline[spec_number].pop("failure_reason", None)
            if version:
                pipeline[spec_number]["version"] = version
        self._save()

    def reopen_ts(self, spec_number: str) -> None:
        """이번 실행이 그 TS 의 KG 를 바꿨으므로 지난 실행이 남긴 전체 완료 표시를 내린다.

        tasks_completed 는 단독 실행의 선행 확인(V-3)이 읽는 이력이라 그대로 둔다. 이번 실행이
        끝까지 가면 complete_ts 가, 어느 단계에서 멈추면 fail_ts_task 가 상태를 다시 적는다.
        도중에 예외로 끊기면 in_progress 로 남는다.
        """
        entry = self._data.get("ts_pipeline", {}).get(spec_number)
        if entry is None:
            return
        entry["status"] = "in_progress"
        entry["completed_at"] = None
        entry.pop("failed_task", None)
        entry.pop("failure_reason", None)
        self._save()

    def fail_ts_task(self, spec_number: str, task_num: int, reason: str) -> None:
        """TS Task 실패 기록."""
        pipeline = self._data.setdefault("ts_pipeline", {})
        if spec_number not in pipeline:
            self.start_ts(spec_number)
        entry = pipeline[spec_number]
        entry["status"] = "failed"
        entry["failed_task"] = task_num
        entry["failure_reason"] = reason
        if task_num in entry["tasks_completed"]:
            entry["tasks_completed"].remove(task_num)
        self._save()

    def has_any_ts_completed(self) -> bool:
        """하나라도 TS-1 완료된 TS가 있는지. V-4 CR/TR 선행 조건 검사용."""
        for entry in self._data.get("ts_pipeline", {}).values():
            if 1 in entry.get("tasks_completed", []):
                return True
        return False

    # === CR Pipeline 상태 ===

    def get_cr_entry(self, meeting_id: str) -> dict | None:
        """CR 처리 이력 조회."""
        return self._data.get("cr_pipeline", {}).get(meeting_id)

    def is_cr_task_completed(self, meeting_id: str, task_num: int) -> bool:
        """지정한 회의의 CR 선행 Task가 수집 이후에 완료되었는지 확인한다.

        CR-1·CR-2 는 회의를 가리지 않고 디스크의 CR 전체를 한 번에 반영하고 그 결과를 "ALL" 키에
        적는다. 그래서 회의의 task 1·2 는 그 회의를 수집(task 0)한 뒤에 끝난 기록이 회의 키나
        "ALL" 키에 있을 때만 끝났다고 읽는다. 수집보다 먼저 끝난 일괄 처리는 그 회의의 CR 을 담지
        않았고, 시각 없이 남은 완료 표시는 언제 끝났는지 알 수 없다. 회의 키가 없으면 Phase-11 밖에서
        수집된 회의이므로 "ALL" 키의 이력을 읽는다.
        """
        entry = self.get_cr_entry(meeting_id)
        if entry is None:
            entry = self.get_cr_entry("ALL")
            return entry is not None and task_num in entry.get("tasks_completed", [])
        if task_num == 0:
            return 0 in entry.get("tasks_completed", [])
        collected_at = self._cr_done_at(entry, 0)
        if collected_at is None:
            return False
        for holder in (entry, self.get_cr_entry("ALL")):
            done_at = self._cr_done_at(holder, task_num)
            if done_at is not None and done_at >= collected_at:
                return True
        return False

    @staticmethod
    def _cr_done_at(entry: dict | None, task_num: int) -> datetime | None:
        """entry 에 task 완료가 기록된 시각. 완료 표시나 읽을 수 있는 시각이 없으면 None."""
        if not entry or task_num not in entry.get("tasks_completed", []):
            return None
        stamp = (entry.get("task_results", {}).get(f"task_{task_num}") or {}).get("completed_at")
        try:
            done_at = datetime.fromisoformat(stamp)
        except (TypeError, ValueError):
            return None
        return done_at if done_at.tzinfo else done_at.replace(tzinfo=timezone.utc)

    def start_cr(self, meeting_id: str) -> None:
        """CR 처리 시작 기록."""
        pipeline = self._data.setdefault("cr_pipeline", {})
        pipeline[meeting_id] = {
            "status": "in_progress",
            "tasks_completed": [],
            "task_results": {},
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
        }
        self._save()

    def complete_cr_task(self, meeting_id: str, task_num: int,
                         results: dict | None = None) -> None:
        """CR Task 완료 기록."""
        pipeline = self._data.setdefault("cr_pipeline", {})
        if meeting_id not in pipeline:
            self.start_cr(meeting_id)
        entry = pipeline[meeting_id]
        if task_num not in entry["tasks_completed"]:
            entry["tasks_completed"].append(task_num)
            entry["tasks_completed"].sort()
        if results:
            entry["task_results"][f"task_{task_num}"] = {
                **results,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
        self._save()

    def complete_cr(self, meeting_id: str) -> None:
        """CR 전체 처리 완료 기록."""
        pipeline = self._data.setdefault("cr_pipeline", {})
        if meeting_id in pipeline:
            pipeline[meeting_id]["status"] = "completed"
            pipeline[meeting_id]["completed_at"] = datetime.now(timezone.utc).isoformat()
            pipeline[meeting_id].pop("failed_task", None)
            pipeline[meeting_id].pop("failure_reason", None)
        self._save()

    def reopen_cr(self, meeting_id: str) -> None:
        """이번 실행이 그 회의의 CR 을 다시 수집하므로 지난 실행이 남긴 전체 완료 표시를 내린다.

        tasks_completed 는 단독 실행의 선행 확인(V-3)이 읽는 이력이라 그대로 둔다. 이번 실행이
        끝까지 가면 complete_cr 가, 어느 단계에서 멈추면 fail_cr_task 가 상태를 다시 적는다.
        도중에 예외로 끊기면 in_progress 로 남는다.
        """
        entry = self._data.get("cr_pipeline", {}).get(meeting_id)
        if entry is None:
            return
        entry["status"] = "in_progress"
        entry["completed_at"] = None
        entry.pop("failed_task", None)
        entry.pop("failure_reason", None)
        self._save()

    def invalidate_cr_build_tasks(self) -> None:
        """WG 전체 CR 재구축 전에 KG·VDB 완료 이력을 내리고 수집 이력은 유지한다."""
        entries = self._data.get("cr_pipeline", {})
        if not entries:
            return
        for entry in entries.values():
            entry["tasks_completed"] = [
                task for task in entry.get("tasks_completed", []) if task not in (1, 2)
            ]
            for task in (1, 2):
                entry.get("task_results", {}).pop(f"task_{task}", None)
            entry["completed_at"] = None
            if entry.get("status") == "completed" or entry.get("failed_task") in (1, 2):
                entry["status"] = "in_progress"
                entry.pop("failed_task", None)
                entry.pop("failure_reason", None)
        self._save()

    def fail_cr_task(self, meeting_id: str, task_num: int, reason: str) -> None:
        """CR Task 실패 기록."""
        pipeline = self._data.setdefault("cr_pipeline", {})
        if meeting_id not in pipeline:
            self.start_cr(meeting_id)
        entry = pipeline[meeting_id]
        entry["status"] = "failed"
        entry["failed_task"] = task_num
        entry["failure_reason"] = reason
        if task_num in entry["tasks_completed"]:
            entry["tasks_completed"].remove(task_num)
        self._save()


    # === TR Pipeline 상태 ===

    def get_tr_entry(self, tr_number: str) -> dict | None:
        """TR 처리 이력 조회."""
        return self._data.get("tr_pipeline", {}).get(tr_number)

    def is_tr_task_completed(self, tr_number: str, task_num: int) -> bool:
        """TR 선행 Task 완료 여부."""
        entry = self.get_tr_entry(tr_number)
        if entry is None:
            return False
        return task_num in entry.get("tasks_completed", [])

    def start_tr(self, tr_number: str) -> None:
        """TR 처리 시작 기록."""
        pipeline = self._data.setdefault("tr_pipeline", {})
        pipeline[tr_number] = {
            "status": "in_progress",
            "tasks_completed": [],
            "task_results": {},
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
        }
        self._save()

    def complete_tr_task(self, tr_number: str, task_num: int,
                         results: dict | None = None) -> None:
        """TR Task 완료 기록."""
        pipeline = self._data.setdefault("tr_pipeline", {})
        if tr_number not in pipeline:
            self.start_tr(tr_number)
        entry = pipeline[tr_number]
        if task_num not in entry["tasks_completed"]:
            entry["tasks_completed"].append(task_num)
            entry["tasks_completed"].sort()
        if results:
            entry["task_results"][f"task_{task_num}"] = {
                **results,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
        self._save()

    def complete_tr(self, tr_number: str, version: str = "") -> None:
        """TR 전체 처리 완료 기록."""
        pipeline = self._data.setdefault("tr_pipeline", {})
        if tr_number in pipeline:
            pipeline[tr_number]["status"] = "completed"
            pipeline[tr_number]["completed_at"] = datetime.now(timezone.utc).isoformat()
            pipeline[tr_number].pop("failed_task", None)
            pipeline[tr_number].pop("failure_reason", None)
            if version:
                pipeline[tr_number]["version"] = version
        self._save()

    def reopen_tr(self, tr_number: str) -> None:
        """이번 실행이 그 TR 의 KG 를 바꿨으므로 지난 실행이 남긴 전체 완료 표시를 내린다.

        tasks_completed 는 단독 실행의 선행 확인(V-3)이 읽는 이력이라 그대로 둔다. 이번 실행이
        끝까지 가면 complete_tr 가, 어느 단계에서 멈추면 fail_tr_task 가 상태를 다시 적는다.
        도중에 예외로 끊기면 in_progress 로 남는다.
        """
        entry = self._data.get("tr_pipeline", {}).get(tr_number)
        if entry is None:
            return
        entry["status"] = "in_progress"
        entry["completed_at"] = None
        entry.pop("failed_task", None)
        entry.pop("failure_reason", None)
        self._save()

    def fail_tr_task(self, tr_number: str, task_num: int, reason: str) -> None:
        """TR Task 실패 기록."""
        pipeline = self._data.setdefault("tr_pipeline", {})
        if tr_number not in pipeline:
            self.start_tr(tr_number)
        entry = pipeline[tr_number]
        entry["status"] = "failed"
        entry["failed_task"] = task_num
        entry["failure_reason"] = reason
        if task_num in entry["tasks_completed"]:
            entry["tasks_completed"].remove(task_num)
        self._save()

    # === 변경 감지에 사용할 마지막 처리 판본 ===

    def get_ts_version(self, spec_number: str) -> str:
        """TS의 마지막 처리 버전을 조회한다. 처리 이력이 없으면 빈 문자열을 반환한다."""
        entry = self.get_ts_entry(spec_number)
        return entry.get("version", "") if entry else ""

    def get_tr_version(self, tr_number: str) -> str:
        """TR의 마지막 처리 버전을 조회한다. 처리 이력이 없으면 빈 문자열을 반환한다."""
        entry = self.get_tr_entry(tr_number)
        return entry.get("version", "") if entry else ""

    def update_ts_version(self, spec_number: str, version: str) -> None:
        """TS 버전 업데이트. 변경 감지용."""
        pipeline = self._data.setdefault("ts_pipeline", {})
        if spec_number not in pipeline:
            self.start_ts(spec_number)
        pipeline[spec_number]["version"] = version
        self._save()

    def update_tr_version(self, tr_number: str, version: str) -> None:
        """TR 버전 업데이트. 변경 감지용."""
        pipeline = self._data.setdefault("tr_pipeline", {})
        if tr_number not in pipeline:
            self.start_tr(tr_number)
        pipeline[tr_number]["version"] = version
        self._save()

    def get_all_ts_versions(self) -> dict[str, str]:
        """모든 TS의 {specNumber: version} 맵. --auto 일괄 스캔용."""
        return {
            k: v.get("version", "")
            for k, v in self._data.get("ts_pipeline", {}).items()
        }

    def get_all_tr_versions(self) -> dict[str, str]:
        """모든 TR의 {trNumber: version} 맵. --auto 일괄 스캔용."""
        return {
            k: v.get("version", "")
            for k, v in self._data.get("tr_pipeline", {}).items()
        }

    def get_all_cr_completed_meetings(self) -> list[str]:
        """CR 파이프라인 완료 회의 목록. --auto에서 Phase-10 비교용."""
        return [
            k for k, v in self._data.get("cr_pipeline", {}).items()
            if v.get("status") == "completed"
        ]
