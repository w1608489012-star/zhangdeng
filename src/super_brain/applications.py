"""Exact-path application registration and repeatable executable validation."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .storage import LocalStore


class ApplicationValidationError(ValueError):
    pass


@dataclass(frozen=True)
class ApplicationSnapshot:
    target_id: int
    display_name: str
    executable_path: str
    canonical_path: str
    file_identity: Mapping[str, int]


class ApplicationRegistry:
    """Stores explicit executable allowlist entries without scanning the PC."""

    def __init__(self, store: LocalStore) -> None:
        self.store = store

    def register(self, executable_path: str | Path, display_name: str | None = None) -> int:
        path, canonical, identity = inspect_executable(executable_path)
        name = (display_name or path.stem).strip()
        if not name:
            raise ApplicationValidationError("应用名称不能为空")
        return self.store.register_application(
            name, str(path), canonical, identity,
        )

    def validate_target(self, target_id: int, *, require_enabled: bool = True) -> ApplicationSnapshot:
        target = self.store.get_application_target(target_id)
        if target is None:
            raise ApplicationValidationError("已登记的应用不存在")
        if require_enabled and not bool(target["enabled"]):
            raise ApplicationValidationError("该应用的本地授权已停用")
        path, canonical, identity = inspect_executable(str(target["executable_path"]))
        if canonical != str(target["canonical_path"]):
            raise ApplicationValidationError("应用实际路径已变化；请重新登记并确认授权")
        try:
            registered_identity = json.loads(str(target["file_identity_json"]))
        except (TypeError, json.JSONDecodeError) as exc:
            raise ApplicationValidationError("应用授权指纹记录无效；请重新登记") from exc
        if registered_identity != dict(identity):
            raise ApplicationValidationError("应用文件自登记后发生变化；请重新登记并确认授权")
        return ApplicationSnapshot(
            target_id=int(target["id"]),
            display_name=str(target["display_name"]),
            executable_path=str(path),
            canonical_path=canonical,
            file_identity=MappingProxyType(identity),
        )

    @staticmethod
    def validate_launch_snapshot(
        executable_path: str,
        canonical_path: str,
        file_identity: Mapping[str, int],
    ) -> None:
        path, current_canonical, current_identity = inspect_executable(executable_path)
        if str(path) != executable_path or current_canonical != canonical_path:
            raise ApplicationValidationError("启动前应用实际路径发生变化")
        if dict(current_identity) != dict(file_identity):
            raise ApplicationValidationError("启动前应用文件发生变化；已阻止过期授权执行")


def inspect_executable(value: str | Path) -> tuple[Path, str, dict[str, int]]:
    """Return resolved .exe path, normalized path, and local file identity fields."""
    try:
        source = Path(value)
        if not source.is_absolute():
            raise ApplicationValidationError("请登记完整的应用可执行文件路径")
        resolved = source.resolve(strict=True)
        if not resolved.is_file() or resolved.suffix.casefold() != ".exe":
            raise ApplicationValidationError("只支持存在的 Windows .exe 文件")
        stat = resolved.stat()
    except ApplicationValidationError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise ApplicationValidationError(f"无法读取应用文件：{exc}") from exc
    canonical = os.path.normcase(str(resolved))
    identity = {
        "device": int(stat.st_dev),
        "file_index": int(stat.st_ino),
        "size": int(stat.st_size),
        "modified_ns": int(stat.st_mtime_ns),
    }
    return resolved, canonical, identity
