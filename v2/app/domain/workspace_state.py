"""Synthetic, in-memory workspace state for the SHELL01 shell."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


FIXTURE_PATH = Path(__file__).resolve().parents[1] / "data" / "shell_fixture.json"
ROUTES = (
    "home", "device", "workspace", "files", "apps", "running-windows",
    "settings", "all", "personal-knowledge", "personal-skills",
    "automation", "workflow-center", "coordination", "quick-control",
    "skills-catalog", "clipboard", "favorites",
)


def load_fixture(path: Path = FIXTURE_PATH) -> dict:
    """Load only the checked-in synthetic fixture, always as UTF-8."""
    with path.open("r", encoding="utf-8") as stream:
        data = json.load(stream)
    if data.get("fixture_version") != "SHELL01-1":
        raise ValueError("Unexpected SHELL01 fixture version")
    return data


@dataclass(frozen=True)
class WorkspaceSnapshot:
    name: str
    description: str
    targets: tuple[str, ...]


class WorkspaceState:
    """Draft/save/preview semantics adapted from the V09 verified model."""

    def __init__(self, saved: WorkspaceSnapshot):
        if len(saved.targets) != 2:
            raise ValueError("SHELL01 requires exactly two synthetic targets")
        self.saved = saved
        self.draft_name = saved.name
        self.draft_description = saved.description
        self.draft_targets = list(saved.targets)
        self.revision = 1
        self.status = "准备就绪：仅合成数据与内存状态。"
        self.preview: WorkspaceSnapshot | None = None
        self.preview_revision: int | None = None
        self.preview_has_dirty_warning = False

    @classmethod
    def from_fixture(cls, data: dict) -> "WorkspaceState":
        workspace = data["workspaces"][0]
        return cls(WorkspaceSnapshot(
            workspace["name"], workspace["description"], tuple(workspace["targets"])
        ))

    @property
    def dirty(self) -> bool:
        return self.current_draft() != self.saved

    def current_draft(self) -> WorkspaceSnapshot:
        return WorkspaceSnapshot(
            self.draft_name, self.draft_description, tuple(self.draft_targets)
        )

    def edit_name(self, value: str) -> None:
        self.draft_name = value
        self._draft_status()

    def edit_description(self, value: str) -> None:
        self.draft_description = value
        self._draft_status()

    def edit_target(self, index: int, value: str) -> None:
        if index not in (0, 1):
            raise IndexError("Only two synthetic targets are editable")
        self.draft_targets[index] = value
        self._draft_status()

    def move_target(self, index: int, offset: int) -> None:
        destination = index + offset
        if index not in (0, 1) or destination not in (0, 1):
            return
        self.draft_targets[index], self.draft_targets[destination] = (
            self.draft_targets[destination], self.draft_targets[index]
        )
        self._draft_status()

    def _draft_status(self) -> None:
        self.status = "存在未保存草稿。" if self.dirty else "草稿与已保存版本一致。"

    def save(self) -> bool:
        current = self.current_draft()
        candidate = WorkspaceSnapshot(
            current.name.strip(), current.description, current.targets
        )
        if not candidate.name.strip():
            self.status = "工作空间名称不能为空，未保存。"
            return False
        if any(not value.strip() for value in (candidate.description, *candidate.targets)):
            self.status = "说明和两个合成目标均不能为空，未保存。"
            return False
        if candidate != self.saved:
            self.revision += 1
            self.saved = candidate
            self.status = f"已保存版本 v{self.revision}（仅内存）。"
        else:
            self.status = f"内容无变化，仍为已保存版本 v{self.revision}。"
        self.draft_name = self.saved.name
        self.draft_description = self.saved.description
        self.draft_targets = list(self.saved.targets)
        return True

    def preview_saved(self) -> WorkspaceSnapshot:
        # Snapshot the committed state, never the draft.
        self.preview = self.saved
        self.preview_revision = self.revision
        self.preview_has_dirty_warning = self.dirty
        note = "当前草稿未包含在预览中。" if self.dirty else "当前没有未保存草稿。"
        self.status = f"预览已保存版本 v{self.revision}：{self.saved.name}。{note}不会执行目标。"
        return self.preview
