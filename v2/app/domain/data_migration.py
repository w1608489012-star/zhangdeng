"""Explicit, offline, staged migration into a new V2 product profile.

The migrator reads only fixed filenames from a directory the user explicitly
selects. It never discovers or opens the V1 database automatically. The source
is read-only; a verified source snapshot is retained in the new profile.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import configparser
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
import time
import uuid

from domain.persistent_app_workspace import (
    PersistentWorkspaceError, PRODUCT_PROFILE_LAYOUT, _check_windows_acl,
    _has_reparse_point, _reject_reparse_chain,
)


class MigrationError(RuntimeError):
    """A migration precondition or verification failed closed."""

    def __init__(self, message: str, *, reason_code: str = "migration_blocked"):
        super().__init__(message)
        self.reason_code = reason_code


MAX_MAIN_DB_BYTES = 1_000_000_000
MAX_PRIVATE_DB_BYTES = 512_000_000
MAX_JSON_BYTES = 1_048_576
_V2_JSON_LIMITS = {
    "preferences.json": MAX_JSON_BYTES,
    "shortcuts.json": 4_096,
    "favorites.json": 65_536,
    "app-data/personal-skills/personal-skill-templates.json": MAX_JSON_BYTES,
    "app-data/personal-skills/personal-skill-bindings.json": 262_144,
}
_MAIN_DB = "workspace.sqlite3"
_V1_MAIN_DB_CANDIDATES = ("super-brain.sqlite3", "workspace.sqlite3")
_PRIVATE_DB = "app-data/knowledge/personal-knowledge.sqlite3"
_PRIVATE_DB_CANDIDATES = (
    "personal-knowledge.sqlite3",
    "app-data/knowledge/personal-knowledge.sqlite3",
)
_V1_SKILL_TEMPLATES = "personal-skill-templates.json"
_V2_SKILL_TEMPLATES = "app-data/personal-skills/personal-skill-templates.json"
_CONFIG_BACKUP = "config.ini"
_PRODUCT_MARKER = PRODUCT_PROFILE_LAYOUT["product"][2]
_PRODUCT_MARKER_VERSION = PRODUCT_PROFILE_LAYOUT["product"][3]


def _path_identity(path: Path) -> tuple[int, int, int, int]:
    info = path.lstat()
    if (_has_reparse_point(path) or not stat.S_ISREG(info.st_mode)
            or int(getattr(info, "st_nlink", 1)) != 1):
        raise MigrationError("来源包含链接、非普通文件或多重硬链接；迁移已阻止。")
    return int(info.st_dev), int(info.st_ino), int(info.st_size), int(info.st_mtime_ns)


def _directory_identity(path: Path) -> tuple[int, int, int, int]:
    try:
        info = path.lstat()
    except OSError:
        raise MigrationError("已选择的来源目录身份无法核验。") from None
    if _has_reparse_point(path) or not stat.S_ISDIR(info.st_mode):
        raise MigrationError("来源目录不是可信的本机普通目录；迁移已阻止。")
    return int(info.st_dev), int(info.st_ino), int(info.st_mtime_ns), int(info.st_ctime_ns)


def _reject_migration_target_reparse_chain(path: Path) -> None:
    """Reject target reparse points, including dangling Junctions, before preview or commit."""
    for candidate in reversed((path, *path.parents)):
        try:
            if _has_reparse_point(candidate):
                raise MigrationError(
                    "掌灯资料区路径包含符号链接或 Windows 重解析点；迁移已阻止。"
                )
        except OSError:
            raise MigrationError("掌灯资料区路径无法安全核验；迁移已阻止。") from None


def _hash_file(path: Path, limit: int) -> str:
    _reject_reparse_chain(path)
    identity = _path_identity(path)
    if identity[2] > limit:
        raise MigrationError("来源文件超过迁移容量限制；未复制。")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _logical_sqlite_digest(connection: sqlite3.Connection, tables: set[str]) -> str:
    """Hash schema and ordered row values, independent of SQLite page headers."""
    digest = hashlib.sha256()

    def encode(value):
        if isinstance(value, bytes):
            return ["bytes", value.hex()]
        if value is None:
            return ["null", None]
        if isinstance(value, bool):
            return ["int", int(value)]
        if isinstance(value, int):
            return ["int", value]
        if isinstance(value, float):
            return ["float", value.hex()]
        return ["text", str(value)]

    schema = connection.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name,tbl_name"
    ).fetchall()
    for row in schema:
        payload = json.dumps([encode(value) for value in row], separators=(",", ":")).encode("utf-8")
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    for table in sorted(tables):
        escaped_table = table.replace('"', '""')
        columns = [str(row[1]) for row in connection.execute(
            f'PRAGMA table_info("{escaped_table}")'
        ).fetchall()]
        if not columns:
            continue
        order = ",".join('"' + name.replace('"', '""') + '"' for name in columns)
        cursor = connection.execute(f'SELECT * FROM "{escaped_table}" ORDER BY {order}')
        for row in cursor:
            payload = json.dumps([encode(value) for value in row], ensure_ascii=True,
                                 separators=(",", ":")).encode("utf-8")
            digest.update(len(payload).to_bytes(8, "big"))
            digest.update(payload)
    return digest.hexdigest()


def _strict_json(path: Path, limit: int) -> None:
    identity = _path_identity(path)
    if identity[2] > limit:
        raise MigrationError("已选择的 JSON 配置超过迁移容量限制。")
    raw = path.read_bytes()
    if len(raw) != identity[2] or len(raw) > limit:
        raise MigrationError("已选择的 JSON 配置在读取期间发生变化；请重新预览。")

    def reject_constant(_value):
        raise ValueError("nonstandard JSON number")

    def unique_object(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate JSON key")
            value[key] = item
        return value

    try:
        json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                   parse_constant=reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise MigrationError("已选择的 JSON 配置无法安全解析；原文件保持不变。") from None


def _sqlite_snapshot_facts(path: Path, limit: int) -> dict[str, object]:
    digest = _hash_file(path, limit)
    try:
        uri = path.resolve(strict=True).as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        snapshot = sqlite3.connect(":memory:")
        try:
            connection.backup(snapshot, pages=256, sleep=0.01)
            integrity = tuple(str(row[0]) for row in snapshot.execute("PRAGMA quick_check").fetchall())
            version = int(snapshot.execute("PRAGMA user_version").fetchone()[0])
            tables = {str(row[0]) for row in snapshot.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()}
            if integrity != ("ok",):
                raise MigrationError("来源 SQLite 完整性检查未通过；原库未修改。")
            logical_digest = _logical_sqlite_digest(snapshot, tables)
            return {"sha256": digest, "snapshot_sha256": logical_digest,
                    "version": version, "tables": tables,
                    "identity": _path_identity(path)}
        finally:
            snapshot.close()
            connection.close()
    except MigrationError:
        raise
    except Exception:
        raise MigrationError("来源 SQLite 无法只读核验；原库未修改。") from None


@dataclass(frozen=True)
class MigrationPreview:
    token: str
    artifact_names: tuple[str, ...]
    total_bytes: int
    schema_version: int
    source_digest: str
    notes: tuple[str, ...] = ()


class ProfileMigrationService:
    """One-shot migration to an absent V2 profile using fixed safe filenames."""

    def __init__(self, local_app_data_root: Path | str, repository_root: Path | str):
        self.local_app_data_root = Path(local_app_data_root)
        self.repository_root = Path(repository_root)
        self.destination_root = (self.local_app_data_root / PRODUCT_PROFILE_LAYOUT["product"][0]
                                 / PRODUCT_PROFILE_LAYOUT["product"][1])
        self._intents: dict[str, tuple[Path, tuple[int, int, int, int], dict[str, dict[str, object]]]] = {}

    def _validate_root(self, source_root: Path) -> Path:
        if (not source_root.is_absolute() or ".." in source_root.parts
                or str(source_root).startswith(("\\\\", "//"))):
            raise MigrationError("请选择本机绝对资料目录；网络或穿越路径不受支持。")
        _reject_reparse_chain(source_root)
        if not source_root.is_dir():
            raise MigrationError("所选来源不是可读取目录。")
        return source_root.resolve(strict=True)

    def preview(self, source_root: Path | str) -> MigrationPreview:
        source = self._validate_root(Path(source_root))
        _reject_migration_target_reparse_chain(self.destination_root)
        destination = self.destination_root.resolve(strict=False)
        if source == destination or destination in source.parents or source in destination.parents:
            raise MigrationError("来源与 V2 产品资料位置重叠；迁移已阻止。")
        if not self.local_app_data_root.is_absolute() or ".." in self.local_app_data_root.parts:
            raise MigrationError("本机产品数据位置无法核验；迁移已阻止。")
        if self.destination_root.exists() or self.destination_root.is_symlink():
            raise MigrationError(
                "V2 产品资料已存在；为避免覆盖或合并错误，当前迁移只接受新建档案。",
                reason_code="target_profile_exists",
            )
        if (self.destination_root.parent / ".profile-migration.lock").exists():
            raise MigrationError("另一个迁移操作仍在进行。")
        artifacts: dict[str, dict[str, object]] = {}
        main_name = self._one_existing(source, _V1_MAIN_DB_CANDIDATES, required=True,
                                       purpose="主业务数据库")
        main = source / main_name
        main_facts = _sqlite_snapshot_facts(main, MAX_MAIN_DB_BYTES)
        import sys
        source_path = str((self.repository_root / "src").resolve(strict=True))
        if source_path not in sys.path:
            sys.path.insert(0, source_path)
        from super_brain.storage import SCHEMA_VERSION
        if main_facts["version"] > int(SCHEMA_VERSION):
            raise MigrationError("V1 数据结构版本高于当前掌灯支持版本；来源保持不变。")
        required = {"workspaces", "skills", "tasks"}
        if not required.issubset(main_facts["tables"]):
            raise MigrationError("所选 SQLite 缺少受支持的 V1 本地业务表；未执行迁移。")
        if _PRODUCT_MARKER in main_facts["tables"]:
            raise MigrationError("来源已带有 V2 产品身份标记；不能把现有产品档案当作旧 V1 来源。")
        artifacts[main_name] = self._record(source, main_name, _MAIN_DB, "main_database",
                                            MAX_MAIN_DB_BYTES, main_facts)
        private_name = self._one_existing(source, _PRIVATE_DB_CANDIDATES, required=False,
                                          purpose="私人资料数据库")
        if private_name:
            private = source / private_name
            private_facts = _sqlite_snapshot_facts(private, MAX_PRIVATE_DB_BYTES)
            if not {"flash_notes", "indexed_text_files"}.issubset(private_facts["tables"]):
                raise MigrationError("私人资料库结构不受支持；未复制或修改来源。")
            artifacts[private_name] = self._record(source, private_name, _PRIVATE_DB, "private_database",
                                                   MAX_PRIVATE_DB_BYTES, private_facts)

        notes: list[str] = []
        v1_ui_preferences = "ui-preferences.json"
        direct_preferences = "preferences.json"
        if (source / v1_ui_preferences).exists() and (source / direct_preferences).exists():
            raise MigrationError("同时发现 V1 与 V2 外观偏好；目标冲突，迁移已停止。")
        for source_name, destination_name, kind, limit in (
            (v1_ui_preferences, "preferences.json", "v1_ui_preferences", 4_096),
            (direct_preferences, "preferences.json", "json", _V2_JSON_LIMITS["preferences.json"]),
            ("shortcuts.json", "shortcuts.json", "json", _V2_JSON_LIMITS["shortcuts.json"]),
            ("favorites.json", "favorites.json", "json", _V2_JSON_LIMITS["favorites.json"]),
            (_V1_SKILL_TEMPLATES, _V2_SKILL_TEMPLATES, "json", MAX_JSON_BYTES),
            ("app-data/personal-skills/personal-skill-bindings.json",
             "app-data/personal-skills/personal-skill-bindings.json", "json", 262_144),
        ):
            candidate = source / Path(*Path(source_name).parts)
            if candidate.exists() or candidate.is_symlink():
                if not candidate.is_file() or _has_reparse_point(candidate):
                    raise MigrationError("已选择配置资产不是普通文件；迁移已阻止。")
                for parent in candidate.parents:
                    if parent == source.parent:
                        break
                    if parent != source and _has_reparse_point(parent):
                        raise MigrationError("已选择配置路径包含重解析点；迁移已阻止。")
                if kind == "v1_ui_preferences":
                    self._decode_v1_preferences(candidate)
                else:
                    _strict_json(candidate, limit)
                artifacts[source_name] = self._record(source, source_name, destination_name, kind, limit)

        # V1's validated config.ini includes sampling and diagnosis preferences.
        # Preserve it exactly as a backup and map only a V2-supported interval.
        config = source / _CONFIG_BACKUP
        if config.exists() or config.is_symlink():
            if not config.is_file() or _has_reparse_point(config):
                raise MigrationError("V1 配置不是可信普通文件；迁移已阻止。")
            record = self._record(source, _CONFIG_BACKUP, None, "v1_config_backup", 65_536)
            interval = self._read_v1_sample_interval(config)
            record["sample_interval_seconds"] = interval
            artifacts[_CONFIG_BACKUP] = record
            if interval is None:
                notes.append("V1 采样间隔不在当前 V2 安全范围内；原始 config.ini 已备份，本次未应用该间隔。")
        token = uuid.uuid4().hex
        self._intents.clear()
        self._intents[token] = (source, _directory_identity(source), artifacts)
        total = sum(int(value["identity"][2]) for value in artifacts.values())
        return MigrationPreview(
            token, tuple(sorted(artifacts)), total,
            int(main_facts["version"]), str(main_facts["sha256"]), tuple(notes),
        )

    @staticmethod
    def _one_existing(source: Path, candidates: tuple[str, ...], *, required: bool,
                      purpose: str) -> str | None:
        found = [name for name in candidates if (source / Path(*Path(name).parts)).exists()
                 or (source / Path(*Path(name).parts)).is_symlink()]
        if len(found) > 1:
            raise MigrationError(f"同时发现多个{purpose}候选文件；为避免身份歧义，迁移已停止。")
        if not found and required:
            raise MigrationError(f"所选目录缺少受支持的{purpose}。")
        return found[0] if found else None

    @staticmethod
    def _record(source_root: Path, source_name: str, destination_name: str | None,
                kind: str, limit: int, facts: dict[str, object] | None = None) -> dict[str, object]:
        path = source_root / Path(*Path(source_name).parts)
        if facts is None:
            record: dict[str, object] = {
                "sha256": _hash_file(path, limit), "identity": _path_identity(path),
            }
        else:
            record = dict(facts)
        return {
            **record, "source": source_name, "destination": destination_name,
            "kind": kind, "limit": limit,
        }

    def _decode_v1_preferences(self, path: Path):
        import sys
        source_path = str((self.repository_root / "src").resolve(strict=True))
        if source_path not in sys.path:
            sys.path.insert(0, source_path)
        from super_brain.ui_preferences import decode_preferences

        identity = _path_identity(path)
        if identity[2] > 4_096:
            raise MigrationError("V1 外观偏好超过大小上限；原文件保持不变。")
        try:
            value = decode_preferences(path.read_bytes())
        except (OSError, ValueError):
            raise MigrationError("V1 外观偏好不符合其正式校验规则；来源保持不变。") from None
        return value

    def _read_v1_sample_interval(self, path: Path) -> int | None:
        import sys
        source_path = str((self.repository_root / "src").resolve(strict=True))
        if source_path not in sys.path:
            sys.path.insert(0, source_path)
        from super_brain.config import MonitorConfig

        identity = _path_identity(path)
        if identity[2] > 65_536:
            raise MigrationError("V1 config.ini 超过大小上限；未读取或复制。")
        parser = configparser.ConfigParser(interpolation=None)
        try:
            raw = path.read_bytes()
            if len(raw) != identity[2]:
                raise MigrationError("V1 config.ini 在读取期间发生变化；请重新预览。")
            parser.read_string(raw.decode("utf-8", errors="strict"))
            config = MonitorConfig(
                sample_interval_seconds=parser.getint("monitor", "sample_interval_seconds"),
                observation_window_seconds=parser.getint("diagnosis", "observation_window_seconds"),
                max_frequency_ghz=parser.getfloat("diagnosis", "max_frequency_ghz"),
                min_average_cpu_percent=parser.getfloat("diagnosis", "min_average_cpu_percent"),
            )
            config.validate()
        except MigrationError:
            raise
        except Exception:
            raise MigrationError("V1 config.ini 不符合原有配置校验规则；来源保持不变。") from None
        interval = config.sample_interval_seconds
        return interval if 5 <= interval <= 3600 else None

    def cancel(self, token: str) -> bool:
        return self._intents.pop(str(token), None) is not None

    def confirm(self, token: str, *, user_confirmed: bool) -> dict[str, object]:
        intent = self._intents.pop(str(token), None)
        if intent is None:
            return {"success": False, "state": "expired", "message": "迁移预览已过期；没有写入。"}
        if not user_confirmed:
            return {"success": False, "state": "cancelled", "message": "已取消；来源与目标均未改变。"}
        source, expected_source_identity, artifacts = intent
        lock_path = self.destination_root.parent / ".profile-migration.lock"
        lock_fd = None
        stage = None
        committed = False
        phase = "lock"
        failure_artifact: str | None = None
        failure_operation: str | None = None
        failure_source_exists: bool | None = None
        failure_parent_exists: bool | None = None
        failure_path_length: int | None = None
        private_normalization: dict[str, object] = {
            "consents": [], "indexed_text_files_removed": 0,
            "indexed_text_chunks_removed": 0, "orphan_cache_rows_removed": 0,
        }
        stage_owner = uuid.uuid4().hex
        try:
            _reject_migration_target_reparse_chain(self.destination_root)
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _reject_reparse_chain(lock_path.parent)
            _check_windows_acl(lock_path.parent)
            lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.write(lock_fd, b"active\n")
            os.fsync(lock_fd)
            if self.destination_root.exists() or self.destination_root.is_symlink():
                raise MigrationError("V2 产品资料在预览后发生变化；未覆盖目标。")
            if self._validate_root(source) != source or _directory_identity(source) != expected_source_identity:
                raise MigrationError("所选来源目录身份已变化；请重新预览。")
            phase = "stage_create"
            # Keep the owned stage component short: on Windows, the nested
            # rollback-copy layout must remain below legacy MAX_PATH limits.
            stage = Path(tempfile.mkdtemp(prefix=".p-", dir=self.destination_root.parent))
            (stage / ".migration-owner").write_text(stage_owner, encoding="ascii")
            _reject_reparse_chain(stage)
            phase = "source_precheck"
            for source_name, expected in artifacts.items():
                self._assert_source_unchanged(source, source_name, expected)
            # SQLite backup is transactionally consistent even if the selected
            # source has a WAL; all schema upgrades occur only in the stage copy.
            main_record = next(record for record in artifacts.values()
                               if record["kind"] == "main_database")
            main_source = source / Path(*Path(str(main_record["source"])).parts)
            phase = "copy_main"
            self._backup_sqlite(main_source, stage / _MAIN_DB)
            staged_main = _sqlite_snapshot_facts(stage / _MAIN_DB, MAX_MAIN_DB_BYTES)
            if staged_main["snapshot_sha256"] != main_record["snapshot_sha256"]:
                raise MigrationError("暂存主数据库与预览快照不一致；目标未提交。")
            backups = stage / "migration-backups"
            backups.mkdir()
            shutil.copyfile(stage / _MAIN_DB, backups / "source-workspace.sqlite3")
            if _sqlite_snapshot_facts(
                    backups / "source-workspace.sqlite3", MAX_MAIN_DB_BYTES
            )["snapshot_sha256"] != main_record["snapshot_sha256"]:
                raise MigrationError("主数据库回滚备份与来源快照不一致；目标未提交。")
            private_record = next((record for record in artifacts.values()
                                   if record["kind"] == "private_database"), None)
            if private_record is not None:
                phase = "copy_private_db"
                private_source = source / Path(*Path(str(private_record["source"])).parts)
                private_destination = stage / str(private_record["destination"])
                self._backup_sqlite(private_source, private_destination)
                phase = "verify_private_db"
                staged_private = _sqlite_snapshot_facts(stage / _PRIVATE_DB, MAX_PRIVATE_DB_BYTES)
                if staged_private["snapshot_sha256"] != private_record["snapshot_sha256"]:
                    raise MigrationError("暂存私人资料库与预览快照不一致；目标未提交。")
                phase = "backup_private_db"
                shutil.copyfile(
                    private_destination, backups / "source-personal-knowledge.sqlite3",
                )
                if _sqlite_snapshot_facts(
                        backups / "source-personal-knowledge.sqlite3", MAX_PRIVATE_DB_BYTES
                )["snapshot_sha256"] != private_record["snapshot_sha256"]:
                    raise MigrationError("私人资料库回滚备份与来源快照不一致；目标未提交。")
            phase = "copy_assets"
            for source_name, record in artifacts.items():
                failure_artifact = source_name
                kind = str(record["kind"])
                if kind in {"main_database", "private_database"}:
                    continue
                origin = source / Path(*Path(source_name).parts)
                backup = backups / "source-assets" / Path(*Path(source_name).parts)
                failure_operation = "create_backup_parent"
                backup.parent.mkdir(parents=True, exist_ok=True)
                failure_operation = "copy_source_asset_backup"
                failure_source_exists = origin.is_file()
                failure_parent_exists = backup.parent.is_dir()
                failure_path_length = max(len(str(origin)), len(str(backup)))
                shutil.copyfile(origin, backup)
                failure_operation = "verify_source_asset_backup"
                if _hash_file(backup, int(record["limit"])) != record["sha256"]:
                    raise MigrationError("迁移前置备份与预览身份不一致；目标未提交。")
                destination_name = record.get("destination")
                if destination_name is None:
                    continue
                destination = stage / Path(*Path(str(destination_name)).parts)
                failure_operation = "create_destination_parent"
                destination.parent.mkdir(parents=True, exist_ok=True)
                if kind == "v1_ui_preferences":
                    failure_operation = "convert_v1_preferences"
                    preference = self._decode_v1_preferences(origin)
                    migrated_preferences = {
                        "schema_version": 1, "theme": preference.theme,
                        "density": preference.density,
                    }
                    destination.write_text(json.dumps(
                        migrated_preferences, ensure_ascii=False, separators=(",", ":"),
                    ) + "\n", encoding="utf-8")
                else:
                    failure_operation = "copy_destination_asset"
                    shutil.copyfile(origin, destination)
                destination_limit = _V2_JSON_LIMITS[str(destination_name)]
                failure_operation = "validate_destination_asset"
                _strict_json(destination, destination_limit)
            config_record = artifacts.get(_CONFIG_BACKUP)
            if config_record and config_record.get("sample_interval_seconds") is not None:
                device_preferences = stage / "device-monitor-preferences.json"
                device_preferences.write_text(json.dumps(
                    {"schema_version": 1,
                     "sample_interval_seconds": int(config_record["sample_interval_seconds"])},
                    separators=(",", ":"),
                ), encoding="utf-8")
            private_stage = stage / _PRIVATE_DB
            if private_stage.exists():
                phase = "normalize_private_authorizations"
                private_normalization = self._normalize_private_authorizations(private_stage)
            phase = "migrate_schema"
            self._migrate_and_verify_main(
                stage / _MAIN_DB, str(main_record["sha256"]),
                int(main_record["version"]),
            )
            phase = "record_private_migration_audit"
            self._record_private_migration_audit(
                stage / _MAIN_DB, private_normalization,
            )
            phase = "validate_assets"
            self._validate_copied_assets(stage)
            phase = "final_verify"
            if _directory_identity(source) != expected_source_identity:
                raise MigrationError("迁移期间来源目录身份变化；目标未提交。")
            for source_name, expected in artifacts.items():
                self._assert_source_unchanged(source, source_name, expected)
            _reject_migration_target_reparse_chain(self.destination_root)
            if self.destination_root.exists():
                raise MigrationError("目标资料在迁移期间出现；未覆盖目标。")
            phase = "commit"
            os.rename(stage, self.destination_root)
            stage = None
            committed = True
            try:
                (self.destination_root / ".migration-owner").unlink()
            except OSError:
                return {"success": True, "state": "migrated_with_marker",
                        "artifact_count": len(artifacts),
                        "message": "迁移已提交并通过核验；仅剩内部标记清理待处理，禁止重复迁移。"}
            return {"success": True, "state": "migrated",
                    "artifact_count": len(artifacts),
                    "message": "迁移已提交；来源保持不变，目标数据库及备份已独立核验。"}
        except Exception as exc:
            if committed:
                return {"success": True, "state": "migrated_with_warning",
                        "message": "目标已提交并保留；请只读核验迁移状态，不要重试。"}
            message = str(exc) if isinstance(exc, MigrationError) else "迁移未完成；来源未修改，临时目标没有接管产品目录。"
            return {"success": False, "state": "failed", "message": message,
                    "failure_phase": phase, "failure_kind": type(exc).__name__,
                    "failure_artifact": failure_artifact,
                    "failure_operation": failure_operation,
                    "failure_source_exists": failure_source_exists,
                    "failure_parent_exists": failure_parent_exists,
                    "failure_path_length": failure_path_length,
                    "failure_winerror": getattr(exc, "winerror", None),
                    "failure_code": getattr(exc, "sqlite_errorname", "")}
        finally:
            if stage is not None and stage.exists():
                owner = stage / ".migration-owner"
                try:
                    if owner.is_file() and owner.read_text(encoding="ascii") == stage_owner:
                        shutil.rmtree(stage)
                except OSError:
                    pass
            if lock_fd is not None:
                os.close(lock_fd)
                try:
                    lock_path.unlink()
                except OSError:
                    pass

    @staticmethod
    def _assert_source_unchanged(source: Path, source_name: str,
                                 expected: dict[str, object]) -> None:
        origin = source / Path(*Path(source_name).parts)
        if (_path_identity(origin) != expected["identity"]
                or _hash_file(origin, int(expected["limit"])) != expected["sha256"]):
            raise MigrationError("来源身份或内容已变化；请重新预览后再迁移。")
        if expected["kind"] in {"main_database", "private_database"}:
            current = _sqlite_snapshot_facts(origin, int(expected["limit"]))
            if current["snapshot_sha256"] != expected["snapshot_sha256"]:
                raise MigrationError("SQLite 来源在预览后发生逻辑变化；请重新预览。")

    @staticmethod
    def _backup_sqlite(source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(source.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            dst = sqlite3.connect(destination)
            try:
                src.backup(dst, pages=256, sleep=0.01)
                dst.commit()
            finally:
                dst.close()
        finally:
            src.close()

    def _migrate_and_verify_main(self, path: Path, source_digest: str, source_schema_version: int) -> None:
        import sys
        source_path = str((self.repository_root / "src").resolve(strict=True))
        if source_path not in sys.path:
            sys.path.insert(0, source_path)
        from super_brain.storage import LocalStore, SCHEMA_VERSION
        from super_brain.workflow import WorkflowService, _event_tx
        from super_brain.automation_rules import _transition_run_tx

        store = LocalStore(path)
        workflow_service = WorkflowService(store)
        running_workflow_ids: list[str] = []
        try:
            if int(store.schema_version) != int(SCHEMA_VERSION):
                raise MigrationError("暂存库版本迁移未达到当前 V1 schema。")
            workspace = store.connection.execute(
                "SELECT workspace_id FROM workspaces ORDER BY created_at_utc, workspace_id LIMIT 1"
            ).fetchone()
            if workspace is None:
                raise MigrationError("迁移来源没有可恢复的工作空间身份；目标未提交。")
            marker_exists = store.connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_PRODUCT_MARKER,),
            ).fetchone()
            if marker_exists:
                raise MigrationError("暂存库含有意外产品身份标记；目标未提交。")
            with store.connection:
                # V1 business records and audit history are retained, but an
                # imported profile must never carry active execution authority
                # into the V2 product profile. Keep this normalization in the
                # same transaction as the target identity and migration ledger.
                self._revoke_migrated_file_authorizations_tx(store)
                for statement in (
                    "UPDATE permission_grants SET enabled = 0 WHERE enabled <> 0",
                    "UPDATE application_targets SET enabled = 0 WHERE enabled <> 0",
                    """UPDATE automation_rules
                       SET enabled = 0, authorized_version = NULL,
                           authorization_scope_json = NULL, enabled_at_utc = NULL
                       WHERE enabled <> 0 OR authorized_version IS NOT NULL
                          OR authorization_scope_json IS NOT NULL OR enabled_at_utc IS NOT NULL""",
                ):
                    store.connection.execute(statement)

                self._normalize_automation_state_tx(store, _transition_run_tx)
                self._normalize_pending_task_authority_tx(store)

                now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                workflow_rows = store.connection.execute(
                    """SELECT workflow_id,version,enabled,authorized_version FROM workflows
                       WHERE enabled <> 0 OR authorized_version IS NOT NULL
                       ORDER BY workflow_id"""
                ).fetchall()
                for workflow in workflow_rows:
                    store.connection.execute(
                        """INSERT INTO workflow_config_events
                           (workflow_id,workflow_version,event_name,occurred_at_utc,details_json)
                           VALUES (?,?,?,?,?)""",
                        (str(workflow["workflow_id"]), int(workflow["version"]),
                         "profile_migration_authorization_invalidated", now,
                         json.dumps({"origin": "profile_migration",
                                     "reason": "迁移不会继承工作流运行授权。",
                                     "previous_enabled": bool(workflow["enabled"]),
                                     "previous_authorized_version": workflow["authorized_version"]},
                                    ensure_ascii=False, sort_keys=True)),
                    )
                store.connection.execute(
                    """UPDATE workflows SET enabled=0,authorized_version=NULL
                       WHERE enabled<>0 OR authorized_version IS NOT NULL"""
                )

                active_workflows = store.connection.execute(
                    """SELECT * FROM workflow_runs
                       WHERE state IN ('queued','awaiting_approval')
                       ORDER BY created_at_utc,run_id"""
                ).fetchall()
                for run in active_workflows:
                    active_step = store.connection.execute(
                        """SELECT 1 FROM workflow_run_steps WHERE run_id=?
                           AND state IN ('claimed','running') LIMIT 1""",
                        (str(run["run_id"]),),
                    ).fetchone()
                    if active_step is not None:
                        # A contradictory queued/approval run with an active
                        # step may have crossed an external action boundary.
                        # Route it through the established UNKNOWN recovery.
                        store.connection.execute(
                            "UPDATE workflow_runs SET state='running',owner_worker_id=NULL "
                            "WHERE run_id=? AND state IN ('queued','awaiting_approval')",
                            (str(run["run_id"]),),
                        )
                        continue
                    workflow_service._stop_run_for_authorization_tx(
                        run, "profile_migration_authorization_not_transferred",
                        event_name="profile_migration_run_not_resumed",
                    )

                # A running workflow may have crossed an external action
                # boundary. Its V1 worker identity cannot be transferred to
                # the new profile; established recovery retains UNKNOWN.
                running = store.connection.execute(
                    """SELECT run_id FROM workflow_runs WHERE state='running'
                       ORDER BY created_at_utc,run_id"""
                ).fetchall()
                running_workflow_ids = [str(row["run_id"]) for row in running]
                if running_workflow_ids:
                    store.connection.executemany(
                        "UPDATE workflow_runs SET owner_worker_id=NULL WHERE run_id=? AND state='running'",
                        ((run_id,) for run_id in running_workflow_ids),
                    )
                    for run_id in running_workflow_ids:
                        store.connection.execute(
                            """UPDATE workflow_run_steps SET state='cancelled',ended_at_utc=?,
                                   failure_reason='profile_migration_pending_approval_not_transferred',
                                   verification_status='not_required'
                               WHERE run_id=? AND state='awaiting_approval'""", (now, run_id),
                        )
                        has_active_step = store.connection.execute(
                            """SELECT 1 FROM workflow_run_steps WHERE run_id=?
                               AND state IN ('claimed','running') LIMIT 1""", (run_id,),
                        ).fetchone()
                        if has_active_step is None:
                            store.connection.execute(
                                """UPDATE workflow_run_steps SET state='skipped',ended_at_utc=?,
                                       failure_reason='profile_migration_run_not_resumed'
                                   WHERE run_id=? AND state='pending'""", (now, run_id),
                            )

                # Invalidate unconsumed approvals even when attached to a
                # historical run. Consumed approvals remain immutable history.
                stale_approvals = store.connection.execute(
                    """SELECT DISTINCT a.run_id,r.state FROM workflow_approvals AS a
                       JOIN workflow_runs AS r ON r.run_id=a.run_id
                       WHERE a.status IN ('pending','approved') AND a.consumed_at_utc IS NULL
                       ORDER BY a.run_id"""
                ).fetchall()
                for approval_run in stale_approvals:
                    run_id = str(approval_run["run_id"])
                    cursor = store.connection.execute(
                        """UPDATE workflow_approvals SET status='cancelled',decided_at_utc=?,
                               decided_by='system',decision_reason='profile_migration_authorization_not_transferred'
                           WHERE run_id=? AND status IN ('pending','approved')
                             AND consumed_at_utc IS NULL""", (now, run_id),
                    )
                    if cursor.rowcount:
                        _event_tx(
                            store.connection, run_id, str(approval_run["state"]),
                            "profile_migration_approval_invalidated",
                            previous_state=str(approval_run["state"]),
                            details={"reason": "profile_migration_authorization_not_transferred",
                                     "unconsumed_approval_invalidated": True},
                        )
                store.connection.execute(
                    f"CREATE TABLE {_PRODUCT_MARKER}(schema_version INTEGER NOT NULL, workspace_id TEXT NOT NULL UNIQUE)"
                )
                store.connection.execute(
                    f"INSERT INTO {_PRODUCT_MARKER}(schema_version, workspace_id) VALUES (?, ?)",
                    (_PRODUCT_MARKER_VERSION, str(workspace["workspace_id"])),
                )
                store.connection.execute(
                    "CREATE TABLE v2_migration_ledger (source_sha256 TEXT PRIMARY KEY, "
                    "source_schema_version INTEGER NOT NULL, migrated_at_utc TEXT NOT NULL, "
                    "result_schema_version INTEGER NOT NULL)"
                )
                store.connection.execute(
                    "INSERT INTO v2_migration_ledger VALUES (?, ?, ?, ?)",
                    (source_digest, int(source_schema_version), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                     int(SCHEMA_VERSION)),
                )
            if running_workflow_ids:
                recovered = set(workflow_service.recover_abandoned())
                if not set(running_workflow_ids).issubset(recovered):
                    raise MigrationError("迁移中的未决工作流未能安全转为待核查状态；目标未提交。")
                for run_id in running_workflow_ids:
                    result = store.connection.execute(
                        "SELECT state,failure_reason FROM workflow_runs WHERE run_id=?", (run_id,),
                    ).fetchone()
                    if (result is None or result["state"] != "needs_review"
                            or result["failure_reason"] != "worker_owner_missing"):
                        raise MigrationError("迁移中的运行结果未保持未知待核查；目标未提交。")
            checks = tuple(str(row[0]) for row in store.connection.execute("PRAGMA quick_check").fetchall())
            if checks != ("ok",):
                raise MigrationError("暂存主数据库完整性检查失败；目标未提交。")
            store.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            store.close()

    @staticmethod
    def _revoke_migrated_file_authorizations_tx(store) -> None:
        """Disable imported directory grants and record truthful system changes."""
        connection = store.connection
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        active_grants = connection.execute(
            """SELECT directory_id,skill_id,permission FROM file_directory_grants
               WHERE enabled<>0 ORDER BY directory_id,skill_id,permission"""
        ).fetchall()
        for grant in active_grants:
            directory_id = int(grant["directory_id"])
            skill_id = str(grant["skill_id"])
            permission = str(grant["permission"])
            connection.execute(
                "UPDATE file_directory_grants SET enabled=0,updated_at_utc=? "
                "WHERE directory_id=? AND skill_id=? AND permission=? AND enabled<>0",
                (timestamp, directory_id, skill_id, permission),
            )
            store._insert_permission_audit(
                task_id=None, skill_id=skill_id, permission=permission, target_id=None,
                action="file_directory_grant_changed", decision="revoked",
                reason="系统迁移停用来源档案中的目录权限；并非用户发起的撤权操作。",
                occurred_at_utc=timestamp,
                details={"directory_id": directory_id, "previous_enabled": True,
                         "enabled": False, "origin": "profile_migration"},
            )

        active_directories = connection.execute(
            "SELECT id FROM file_directories WHERE enabled<>0 ORDER BY id"
        ).fetchall()
        for directory in active_directories:
            directory_id = int(directory["id"])
            connection.execute(
                "UPDATE file_directories SET enabled=0,updated_at_utc=? WHERE id=? AND enabled<>0",
                (timestamp, directory_id),
            )
            store._insert_permission_audit(
                task_id=None, skill_id="file.rename", permission="filesystem.directory",
                target_id=None, action="file_directory_state_changed", decision="revoked",
                reason="系统迁移停用来源档案中的目录授权；并非用户发起的撤权操作。",
                occurred_at_utc=timestamp,
                details={"directory_id": directory_id, "previous_enabled": True,
                         "enabled": False, "origin": "profile_migration"},
            )

    @staticmethod
    def _normalize_automation_state_tx(store, transition_run_tx) -> None:
        """Disable imported automation without guessing whether an action ran."""
        connection = store.connection
        settings = connection.execute(
            "SELECT enabled FROM automation_settings WHERE singleton_id=1"
        ).fetchone()
        if settings is None:
            raise MigrationError("迁移来源自动化总开关状态缺失；目标未提交。")
        was_enabled = bool(settings["enabled"])
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        connection.execute(
            "UPDATE automation_settings SET enabled=0,updated_at_utc=? WHERE singleton_id=1",
            (timestamp,),
        )
        if was_enabled:
            connection.execute(
                """INSERT INTO automation_rule_audit
                   (rule_id,rule_version,event_name,action_type,authorization_scope_json,
                    occurred_at_utc,details_json)
                   VALUES ('system',1,'profile_migration_automation_disabled',NULL,NULL,?,?)""",
                (timestamp, json.dumps({"origin": "profile_migration",
                                        "reason": "自动化运行许可不随档案迁移。",
                                        "user_confirmed": False}, ensure_ascii=False, sort_keys=True)),
            )
        runs = connection.execute(
            """SELECT run_id,state,action_started_at_utc,
                      COALESCE(action_type_v8,action_type) AS action_type FROM automation_runs
               WHERE state IN ('queued','claimed','running','awaiting_confirmation')
               ORDER BY triggered_at_utc,run_id"""
        ).fetchall()
        for run in runs:
            run_id = str(run["run_id"])
            previous = str(run["state"])
            action_started = run["action_started_at_utc"] is not None
            if ((previous == "queued" and not action_started)
                    or (previous == "claimed" and not action_started)):
                target = "skipped"
                reason = "profile_migration_not_started_not_resumed"
                event = "profile_migration_unstarted_run_skipped"
                details = {"origin": "profile_migration", "action_started": False,
                           "external_result": "not_started"}
            elif (previous == "awaiting_confirmation"
                  and str(run["action_type"]) == "workspace_confirmation"
                  and not action_started):
                # This state is only a workspace confirmation request. Preserve
                # its activity without marking it acknowledged by the user.
                target = "cancelled"
                reason = "profile_migration_confirmation_not_transferred"
                event = "profile_migration_confirmation_cancelled"
                details = {"origin": "profile_migration", "action_started": action_started,
                           "external_operation_started": False,
                           "external_result": "not_started", "activity_preserved": True}
            else:
                target = "unknown"
                reason = "profile_migration_result_requires_review"
                event = "profile_migration_result_unknown"
                details = {"origin": "profile_migration", "action_started": action_started,
                           "external_result": "unknown", "automatic_retry": False}
            transition_run_tx(
                connection, run_id, target, event, details,
                failure_reason=reason, ended_at_utc=timestamp,
            )

    @staticmethod
    def _normalize_pending_task_authority_tx(store) -> None:
        """Invalidate unstarted task approvals; retain attempted work as unknown."""
        connection = store.connection
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        rows = connection.execute(
            """SELECT task_id,skill_id,status,authorization_decision,started_at_utc,
                      execution_attempted_at_utc,result_json
                 FROM tasks WHERE status IN ('pending','awaiting_authorization','deferred','running')
                 ORDER BY created_at_utc,task_id"""
        ).fetchall()
        for task in rows:
            task_id = str(task["task_id"])
            previous = str(task["status"])
            plan = connection.execute(
                "SELECT state FROM file_operation_plans WHERE task_id=?", (task_id,),
            ).fetchone()
            workspace_run = connection.execute(
                "SELECT state FROM workspace_runs WHERE task_id=?", (task_id,),
            ).fetchone()
            file_item_started = connection.execute(
                """SELECT 1 FROM file_operation_items WHERE task_id=?
                   AND state IN ('running','succeeded','failed','unknown','safe_to_retry','needs_manual')
                   LIMIT 1""",
                (task_id,),
            ).fetchone() is not None
            workspace_item_started = connection.execute(
                """SELECT 1 FROM workspace_run_items AS i JOIN workspace_runs AS r ON r.run_id=i.run_id
                     WHERE r.task_id=? AND i.state IN ('running','completed','failed','unknown') LIMIT 1""", (task_id,),
            ).fetchone() is not None
            execution_started = (
                previous == "running" or task["started_at_utc"] is not None
                or task["execution_attempted_at_utc"] is not None
                or task["result_json"] is not None
                or (plan is not None and str(plan["state"]) in {"running", "needs_recovery_review",
                                                                  "needs_manual_intervention", "completed",
                                                                  "partial_failure", "failed"})
                or (workspace_run is not None and str(workspace_run["state"]) in {
                    "running", "completed", "partial_failure", "failed"})
                or file_item_started or workspace_item_started
            )
            if execution_started:
                reason = "迁移时任务已进入或可能进入执行区间；结果未知，需人工核查，不会自动重试。"
                result = {"outcome": "unknown_needs_review", "origin": "profile_migration",
                          "automatic_retry": False}
                connection.execute(
                    """UPDATE tasks SET status='failed',ended_at_utc=?,failure_reason=?,result_json=?
                         WHERE task_id=?""",
                    (timestamp, reason, json.dumps(result, ensure_ascii=False, sort_keys=True), task_id),
                )
                if plan is not None and str(plan["state"]) in {
                        "awaiting_authorization", "pending", "running"}:
                    connection.execute(
                        """UPDATE file_operation_plans SET state='needs_recovery_review',ended_at_utc=?,
                               summary_json=? WHERE task_id=?""",
                        (timestamp, json.dumps(result | {"detail": reason}, ensure_ascii=False, sort_keys=True),
                         task_id),
                    )
                    connection.execute(
                        """UPDATE file_operation_items SET state='unknown',result_json=?
                             WHERE task_id=? AND state='running'""",
                        (json.dumps({"reason": reason}, ensure_ascii=False), task_id),
                    )
                    connection.execute(
                        """UPDATE file_operation_items SET state='not_attempted',result_json=?
                             WHERE task_id=? AND state='pending'""",
                        (json.dumps({"reason": "该项在迁移前未开始；不会自动重试。"}, ensure_ascii=False),
                         task_id),
                    )
                if workspace_run is not None and str(workspace_run["state"]) in {
                        "awaiting_authorization", "pending", "running"}:
                    connection.execute(
                        """UPDATE workspace_runs SET state='failed',ended_at_utc=?,summary_json=?
                             WHERE task_id=?""",
                        (timestamp, json.dumps(result | {"detail": reason}, ensure_ascii=False, sort_keys=True),
                         task_id),
                    )
                    connection.execute(
                        """UPDATE workspace_run_items SET state='unknown',result_category='unknown',
                               result_detail=? WHERE run_id=(SELECT run_id FROM workspace_runs WHERE task_id=?)
                               AND state='running'""", (reason, task_id),
                    )
                    connection.execute(
                        """UPDATE workspace_run_items SET state='not_attempted',
                               result_category='profile_migration_not_started',result_detail=?
                             WHERE run_id=(SELECT run_id FROM workspace_runs WHERE task_id=?) AND state='ready'""",
                        ("该项目在迁移前未开始；不会自动重试。", task_id),
                    )
                event = "profile_migration_task_result_unknown"
                details = {"origin": "profile_migration", "previous_status": previous,
                           "previous_authorization_decision": str(task["authorization_decision"]),
                           "execution_attempted": task["execution_attempted_at_utc"] is not None,
                           "related_operation_started": True, "automatic_retry": False,
                           "outcome": "unknown_needs_review"}
            else:
                reason = "未完成任务的旧授权不会随档案迁移；任务未执行且不会自动恢复。"
                result = {"outcome": "not_started", "origin": "profile_migration",
                          "authorization_transferred": False}
                connection.execute(
                    """UPDATE tasks SET status='cancelled',authorization_decision='denied',
                           ended_at_utc=?,failure_reason=?,result_json=? WHERE task_id=?""",
                    (timestamp, reason, json.dumps(result, ensure_ascii=False, sort_keys=True), task_id),
                )
                if plan is not None and str(plan["state"]) in {"awaiting_authorization", "pending"}:
                    connection.execute(
                        """UPDATE file_operation_plans SET state='cancelled',ended_at_utc=?,summary_json=?
                             WHERE task_id=?""",
                        (timestamp, json.dumps(result | {"detail": reason}, ensure_ascii=False, sort_keys=True),
                         task_id),
                    )
                    connection.execute(
                        """UPDATE file_operation_items SET state='not_attempted',result_json=?
                             WHERE task_id=? AND state='pending'""",
                        (json.dumps({"reason": reason}, ensure_ascii=False), task_id),
                    )
                if workspace_run is not None and str(workspace_run["state"]) in {
                        "awaiting_authorization", "pending"}:
                    connection.execute(
                        """UPDATE workspace_runs SET state='cancelled',ended_at_utc=?,summary_json=?
                             WHERE task_id=?""",
                        (timestamp, json.dumps(result | {"detail": reason}, ensure_ascii=False, sort_keys=True),
                         task_id),
                    )
                    connection.execute(
                        """UPDATE workspace_run_items SET state='not_attempted',
                               result_category='profile_migration_not_started',result_detail=?
                             WHERE run_id=(SELECT run_id FROM workspace_runs WHERE task_id=?) AND state='ready'""",
                        ("该项目未执行；旧授权不会随档案迁移。", task_id),
                    )
                event = "profile_migration_unstarted_task_invalidated"
                details = {"origin": "profile_migration", "previous_status": previous,
                           "previous_authorization_decision": str(task["authorization_decision"]),
                           "execution_attempted": False, "authorization_transferred": False,
                           "user_cancelled": False}
            store._insert_task_event(task_id, previous,
                                    "failed" if execution_started else "cancelled",
                                    event, timestamp, details)

    @staticmethod
    def _normalize_private_authorizations(path: Path) -> dict[str, object]:
        """Clear only inherited private indexing consent and its body caches."""
        if not path.is_file() or path.is_symlink() or _has_reparse_point(path):
            raise MigrationError("暂存私人资料库不是普通文件；目标未发布。")
        connection = None
        try:
            connection = sqlite3.connect(path, timeout=2.0)
            connection.row_factory = sqlite3.Row
            if tuple(str(row[0]) for row in connection.execute("PRAGMA quick_check").fetchall()) != ("ok",):
                raise MigrationError("暂存私人资料库完整性检查失败；目标未发布。")
            table_rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            tables = {str(row["name"]) for row in table_rows}
            if not {"flash_notes", "indexed_text_files"}.issubset(tables):
                raise MigrationError("暂存私人资料库结构不受支持；目标未发布。")
            cache_tables = [name for name in ("indexed_text_chunks", "indexed_text_files") if name in tables]
            known = {"flash_notes", "directory_index_consents", "indexed_text_files", "indexed_text_chunks"}
            for table in tables - known:
                safe_table = table.replace('"', '""')
                references = connection.execute(f'PRAGMA foreign_key_list("{safe_table}")').fetchall()
                if any(str(row["table"]) in {"directory_index_consents", "indexed_text_files"}
                       for row in references):
                    raise MigrationError("暂存私人资料库含未支持的正文缓存关联；目标未发布。")
                normalized = table.casefold()
                if any(token in normalized for token in ("indexed_text", "search_cache", "search_snippet")):
                    raise MigrationError("暂存私人资料库含未支持的索引缓存表；目标未发布。")

            schema_before = tuple(tuple(row) for row in connection.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name,tbl_name"
            ).fetchall())
            user_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            notes_digest = _logical_sqlite_digest(connection, {"flash_notes"})
            consent_rows = []
            if "directory_index_consents" in tables:
                columns = {str(row["name"]) for row in connection.execute(
                    'PRAGMA table_info("directory_index_consents")'
                ).fetchall()}
                if "directory_id" not in columns:
                    raise MigrationError("暂存私人资料同意记录缺少目录身份；目标未发布。")
                state_expr = "state" if "state" in columns else "'' AS state"
                consent_rows = connection.execute(
                    f"SELECT directory_id,{state_expr} FROM directory_index_consents ORDER BY directory_id"
                ).fetchall()
            consent_facts: list[dict[str, object]] = []
            for row in consent_rows:
                directory_id = row["directory_id"]
                if type(directory_id) is not int or directory_id <= 0:
                    raise MigrationError("暂存私人资料同意记录的目录身份无效；目标未发布。")
                fact: dict[str, object] = {
                    "directory_id": directory_id, "previous_state": str(row["state"] or ""),
                    "indexed_text_files": 0, "indexed_text_chunks": 0,
                }
                for table in cache_tables:
                    columns = {str(value["name"]) for value in connection.execute(
                        f'PRAGMA table_info("{table}")'
                    ).fetchall()}
                    if "directory_id" in columns:
                        fact[table] = int(connection.execute(
                            f'SELECT COUNT(*) FROM "{table}" WHERE directory_id=?', (directory_id,),
                        ).fetchone()[0])
                consent_facts.append(fact)
            consent_ids = tuple(int(item["directory_id"]) for item in consent_facts)
            orphan_cache_rows = 0
            for table in cache_tables:
                columns = {str(row["name"]) for row in connection.execute(
                    f'PRAGMA table_info("{table}")'
                ).fetchall()}
                if "directory_id" in columns:
                    if consent_ids:
                        placeholders = ",".join("?" for _ in consent_ids)
                        orphan_cache_rows += int(connection.execute(
                            f'SELECT COUNT(*) FROM "{table}" WHERE directory_id NOT IN ({placeholders})',
                            consent_ids,
                        ).fetchone()[0])
                    else:
                        orphan_cache_rows += int(connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
                else:
                    orphan_cache_rows += int(connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])

            file_rows = int(connection.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0])
            chunk_rows = (int(connection.execute("SELECT COUNT(*) FROM indexed_text_chunks").fetchone()[0])
                          if "indexed_text_chunks" in tables else 0)
            secure_delete_row = connection.execute("PRAGMA secure_delete=ON").fetchone()
            if secure_delete_row is None or int(secure_delete_row[0]) != 1:
                raise MigrationError("暂存私人资料库无法启用安全删除；目标未发布。")
            connection.execute("BEGIN IMMEDIATE")
            for table in cache_tables:
                safe_table = table.replace('"', '""')
                connection.execute(f'DELETE FROM "{safe_table}"')
            if "directory_index_consents" in tables:
                connection.execute("DELETE FROM directory_index_consents")
            if _logical_sqlite_digest(connection, {"flash_notes"}) != notes_digest:
                raise MigrationError("撤销索引期间私人闪记发生非预期变化；目标未发布。")
            schema_after = tuple(tuple(row) for row in connection.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name,tbl_name"
            ).fetchall())
            if schema_after != schema_before or int(connection.execute("PRAGMA user_version").fetchone()[0]) != user_version:
                raise MigrationError("私人资料归一化意外改变数据库结构；目标未发布。")
            if tuple(str(row[0]) for row in connection.execute("PRAGMA quick_check").fetchall()) != ("ok",):
                raise MigrationError("私人资料归一化后完整性检查失败；目标未发布。")
            connection.commit()
            residual_consents = (int(connection.execute("SELECT COUNT(*) FROM directory_index_consents").fetchone()[0])
                                 if "directory_index_consents" in tables else 0)
            residual_files = int(connection.execute("SELECT COUNT(*) FROM indexed_text_files").fetchone()[0])
            residual_chunks = (int(connection.execute("SELECT COUNT(*) FROM indexed_text_chunks").fetchone()[0])
                               if "indexed_text_chunks" in tables else 0)
            if residual_consents or residual_files or residual_chunks:
                raise MigrationError("私人资料正文授权或缓存未完全撤销；目标未发布。")
            return {"consents": consent_facts,
                    "indexed_text_files_removed": file_rows,
                    "indexed_text_chunks_removed": chunk_rows,
                    "orphan_cache_rows_removed": orphan_cache_rows,
                    "flash_notes_digest": notes_digest,
                    "schema_unchanged": True,
                    "secure_delete_enabled": True,
                    "user_version": user_version}
        except MigrationError:
            if connection is not None and connection.in_transaction:
                connection.rollback()
            raise
        except Exception:
            if connection is not None and connection.in_transaction:
                connection.rollback()
            raise MigrationError("暂存私人资料授权归一化失败；来源未修改，目标未发布。") from None
        finally:
            if connection is not None:
                connection.close()

    def _record_private_migration_audit(self, path: Path, normalization: dict[str, object]) -> None:
        consents = normalization.get("consents", [])
        if not isinstance(consents, list):
            raise MigrationError("私人资料迁移撤权事实不完整；目标未发布。")
        orphan_cache_rows = int(normalization.get("orphan_cache_rows_removed", 0))
        if not consents and not orphan_cache_rows:
            return
        import sys
        repository_source = str((self.repository_root / "src").resolve(strict=True))
        if repository_source not in sys.path:
            sys.path.insert(0, repository_source)
        from super_brain.storage import LocalStore
        store = LocalStore(path)
        try:
            timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            with store.connection:
                for consent in consents:
                    if not isinstance(consent, dict):
                        raise MigrationError("私人资料撤权记录格式无效；目标未发布。")
                    store._insert_permission_audit(
                        task_id=None, skill_id="personal_knowledge.indexing",
                        permission="personal_knowledge.body_index", target_id=None,
                        action="profile_migration_private_index_consent_revoked",
                        decision="revoked",
                        reason="系统迁移清除继承的私人资料正文索引同意；并非用户发起的撤权操作。",
                        occurred_at_utc=timestamp,
                        details={"directory_id": int(consent["directory_id"]),
                                 "previous_state": str(consent.get("previous_state", "")),
                                 "origin": "profile_migration",
                                 "indexed_text_files_removed": int(consent.get("indexed_text_files", 0)),
                                 "indexed_text_chunks_removed": int(consent.get("indexed_text_chunks", 0))},
                    )
                if orphan_cache_rows:
                    store._insert_permission_audit(
                        task_id=None, skill_id="personal_knowledge.indexing",
                        permission="personal_knowledge.body_index", target_id=None,
                        action="profile_migration_private_index_cache_cleared",
                        decision="cleared",
                        reason="系统迁移清理没有有效同意记录对应的遗留正文索引；并非用户操作。",
                        occurred_at_utc=timestamp,
                        details={"origin": "profile_migration",
                                 "orphan_cache_rows_removed": orphan_cache_rows},
                    )
            if tuple(str(row[0]) for row in store.connection.execute("PRAGMA quick_check").fetchall()) != ("ok",):
                raise MigrationError("私人资料迁移审计写入后主数据库校验失败；目标未发布。")
            store.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except MigrationError:
            raise
        except Exception:
            raise MigrationError("私人资料迁移撤权审计未能写入；目标未发布。") from None
        finally:
            store.close()

    def _validate_copied_assets(self, stage: Path) -> None:
        from domain.favorites import FavoritesStore
        from domain.settings_preferences import PreferenceStore, ShortcutPreferenceStore
        for filename, store_type in (
            ("preferences.json", PreferenceStore),
            ("shortcuts.json", ShortcutPreferenceStore),
        ):
            candidate = stage / filename
            if candidate.exists():
                store = store_type(stage)
                result = store.load()
                if getattr(result, "status_code", getattr(store, "status_code", "")) not in {"loaded", "missing"}:
                    raise MigrationError("迁移配置未通过 V2 服务校验；原来源保持不变。")
        favorites = stage / "favorites.json"
        if favorites.exists() and FavoritesStore(stage).load().status_code not in {"loaded", "missing"}:
            raise MigrationError("常用入口配置未通过 V2 服务校验；原来源保持不变。")
        templates = stage / "app-data" / "personal-skills" / "personal-skill-templates.json"
        bindings = stage / "app-data" / "personal-skills" / "personal-skill-bindings.json"
        if templates.exists() or bindings.exists():
            import sys
            source_path = str((self.repository_root / "src").resolve(strict=True))
            if source_path not in sys.path:
                sys.path.insert(0, source_path)
            from super_brain.storage import LocalStore
            from super_brain.tasking import TaskService
            from super_brain.personal_skill_templates import PersonalSkillTemplateService
            store = LocalStore(stage / _MAIN_DB)
            try:
                tasks = TaskService(store, sample_interval_seconds=10)
                service = PersonalSkillTemplateService(store, tasks, templates.parent)
                service.list_cards()
            finally:
                store.close()
        private = stage / _PRIVATE_DB
        if private.exists():
            connection = sqlite3.connect(private)
            try:
                if tuple(str(row[0]) for row in connection.execute("PRAGMA quick_check").fetchall()) != ("ok",):
                    raise MigrationError("私人资料库暂存副本校验失败；未提交目标。")
            finally:
                connection.close()
        device_preferences = stage / "device-monitor-preferences.json"
        if device_preferences.exists():
            from domain.device_monitor_preferences import DeviceMonitorPreferenceStore
            if DeviceMonitorPreferenceStore(stage).load().status != "loaded":
                raise MigrationError("设备采样偏好未通过 V2 服务校验；目标未提交。")
