"""Explicit, bounded pruning of old sample rows in an isolated device store."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
import sqlite3
import stat
import time
from urllib.parse import quote


MAX_DELETE_BATCH = 2000
ALLOWED_RETENTION_DAYS = frozenset({30, 90, 180, 365})


@dataclass(frozen=True)
class CleanupPreview:
    token: str
    cutoff_utc: str
    retention_days: int
    sample_count: int
    has_more: bool


@dataclass
class _PendingCleanup:
    token: str
    cutoff_utc: str
    retention_days: int
    rows: tuple[tuple[int, str], ...]
    device: int
    inode: int
    expires_at: float


class DeviceHistoryCleanupService:
    """Delete only explicitly previewed, oldest sample rows; never touches other facts."""

    def __init__(self, database_path: Path, isolated_root: Path) -> None:
        root_input = Path(isolated_root).absolute()
        database_input = Path(database_path).absolute()
        self.isolated_root = root_input.resolve(strict=True)
        self.database_path = database_input.resolve(strict=True)
        if (root_input != self.isolated_root
                or database_input != self.database_path
                or not self.database_path.is_file()
                or not self.database_path.is_relative_to(self.isolated_root)):
            raise ValueError("device_cleanup_scope_invalid")
        self._verify_path_chain(self.database_path)
        self._pending: _PendingCleanup | None = None
        self._unknown: _PendingCleanup | None = None
        self.status = "尚未预览设备样本清理。"

    @property
    def unresolved(self) -> bool:
        return self._unknown is not None

    def preview(self, retention_days: int, *, now: datetime | None = None) -> dict:
        if self.unresolved:
            self.status = "上次清理结果仍需核验；不能开始新清理。"
            return {"token": "", "count": 0, "hasMore": False, "status": self.status}
        if isinstance(retention_days, bool) or retention_days not in ALLOWED_RETENTION_DAYS:
            self.status = "保留期限无效；没有读取或删除记录。"
            return {"token": "", "count": 0, "hasMore": False, "status": self.status}
        self._pending = None
        self._verify_database_identity()
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("cleanup_clock_must_be_timezone_aware")
        cutoff = (current.astimezone(timezone.utc) - timedelta(days=retention_days)).isoformat(timespec="seconds")
        connection = self._open_read_only()
        try:
            rows = connection.execute(
                """SELECT id, collected_at_utc FROM samples
                   WHERE collected_at_utc < ?
                   ORDER BY collected_at_utc, id LIMIT ?""",
                (cutoff, MAX_DELETE_BATCH + 1),
            ).fetchall()
        finally:
            connection.close()
        visible = tuple((int(row["id"]), str(row["collected_at_utc"])) for row in rows[:MAX_DELETE_BATCH])
        if not visible:
            self.status = f"没有早于 {cutoff} 的样本；其他设备事实未读取或更改。"
            return {
                "token": "", "cutoffUtc": cutoff, "retentionDays": retention_days,
                "count": 0, "hasMore": False, "status": self.status,
            }
        info = self.database_path.stat()
        token = secrets.token_urlsafe(24)
        self._pending = _PendingCleanup(
            token, cutoff, retention_days, visible, int(info.st_dev), int(info.st_ino),
            time.monotonic() + 300,
        )
        has_more = len(rows) > MAX_DELETE_BATCH
        self.status = (
            f"预览完成：拟删除早于 {cutoff} 的 {len(visible)} 条最早样本。"
            + ("更多旧样本需在本批完成后重新预览。" if has_more else "")
            + "设备档案、候选事件和健康记录不会删除。"
        )
        return {
            "token": token, "cutoffUtc": cutoff, "retentionDays": retention_days,
            "count": len(visible), "hasMore": has_more, "status": self.status,
        }

    def confirm(self, token: str, *, confirmed: bool) -> dict:
        pending = self._pending
        if not confirmed:
            self._pending = None
            self.status = "已取消样本清理；数据库没有改变。"
            return {"status": "cancelled", "message": self.status}
        if (pending is None or not token or token != pending.token
                or time.monotonic() >= pending.expires_at):
            self._pending = None
            self.status = "清理预览已过期或不匹配；没有删除记录，请重新预览。"
            return {"status": "expired", "message": self.status}

        self._pending = None  # Single-use before the first write attempt.
        connection = None
        commit_attempted = False
        try:
            self._verify_database_identity((pending.device, pending.inode))
            connection = sqlite3.connect(self.database_path, timeout=1.0, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout=1000")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TEMP TABLE cleanup_target_ids (id INTEGER PRIMARY KEY, collected_at_utc TEXT NOT NULL)"
            )
            connection.executemany(
                "INSERT INTO cleanup_target_ids (id, collected_at_utc) VALUES (?, ?)",
                pending.rows,
            )
            matching = int(connection.execute(
                """SELECT COUNT(*) FROM samples s JOIN cleanup_target_ids t ON t.id=s.id
                   WHERE s.collected_at_utc=t.collected_at_utc AND s.collected_at_utc < ?""",
                (pending.cutoff_utc,),
            ).fetchone()[0])
            if matching != len(pending.rows):
                connection.rollback()
                self.status = "预览范围已变化；本次未删除任何样本，请重新读取。"
                return {"status": "stale", "message": self.status}
            connection.execute(
                """DELETE FROM samples WHERE id IN (SELECT id FROM cleanup_target_ids)
                   AND collected_at_utc < ?""",
                (pending.cutoff_utc,),
            )
            deleted = int(connection.execute("SELECT changes()").fetchone()[0])
            remaining = int(connection.execute(
                """SELECT COUNT(*) FROM samples s JOIN cleanup_target_ids t ON t.id=s.id"""
            ).fetchone()[0])
            if deleted != len(pending.rows) or remaining:
                connection.rollback()
                self.status = "清理数量核验不符；事务已回滚，没有接受结果。"
                return {"status": "failed", "message": self.status}
            connection.execute("DROP TABLE cleanup_target_ids")
            commit_attempted = True
            connection.commit()
            self.status = f"已删除并核验 {deleted} 条预览内的旧样本；其他设备记录未更改。"
            return {"status": "verified", "deleted": deleted, "message": self.status}
        except Exception as exc:
            if connection is not None and not commit_attempted:
                try:
                    connection.rollback()
                except sqlite3.Error:
                    self._unknown = pending
                    self.status = "清理回滚无法核验；结果未知，请先进行只读核验并保持隔离资源。"
                    return {"status": "unknown", "message": self.status}
                self.status = f"样本清理失败（{type(exc).__name__}）；未提交清理事务。"
                return {"status": "failed", "message": self.status}
            self._unknown = pending
            self.status = "样本清理提交结果未知；请先进行只读核验，不要重复确认或关闭隔离资源。"
            return {"status": "unknown", "message": self.status}
        finally:
            if connection is not None:
                try:
                    connection.close()
                except sqlite3.Error:
                    pass

    def recheck(self) -> dict:
        pending = self._unknown
        if pending is None:
            return {"status": "none", "message": self.status}
        try:
            self._verify_database_identity((pending.device, pending.inode))
            connection = self._open_read_only()
            try:
                present: list[tuple[int, str] | None] = []
                for offset in range(0, len(pending.rows), 500):
                    chunk = pending.rows[offset:offset + 500]
                    marks = ",".join("?" for _ in chunk)
                    rows = connection.execute(
                        f"SELECT id, collected_at_utc FROM samples WHERE id IN ({marks})",
                        tuple(row[0] for row in chunk),
                    ).fetchall()
                    by_id = {int(row["id"]): str(row["collected_at_utc"]) for row in rows}
                    present.extend(
                        (sample_id, by_id[sample_id]) if sample_id in by_id else None
                        for sample_id, _time in chunk
                    )
            finally:
                connection.close()
        except Exception:
            self.status = "只读核验仍失败；清理状态保持未知并阻止关闭。"
            return {"status": "unknown", "message": self.status}
        expected = list(pending.rows)
        if all(item is None for item in present):
            self._unknown = None
            self.status = f"只读核验确认原预览中的 {len(expected)} 条样本均已删除；未重复操作。"
            return {"status": "committed", "message": self.status}
        if present == expected:
            self._unknown = None
            self.status = "只读核验确认原预览中的样本仍完整存在；本次清理未提交，可重新预览。"
            return {"status": "not_committed", "message": self.status}
        self.status = "只读核验发现部分样本变化；结果仍未知，继续阻止新清理和关闭。"
        return {"status": "unknown", "message": self.status}

    def can_close(self) -> bool:
        return not self.unresolved

    def _verify_database_identity(self, expected: tuple[int, int] | None = None) -> None:
        self._verify_path_chain(self.database_path)
        info = self.database_path.stat()
        if expected is not None and (int(info.st_dev), int(info.st_ino)) != expected:
            raise OSError("database identity changed")
        if not self.database_path.resolve(strict=True).is_relative_to(self.isolated_root):
            raise OSError("database escaped isolated root")

    def _verify_path_chain(self, path: Path) -> None:
        """Reject links/reparse points from the isolated root through the target."""
        if not path.is_relative_to(self.isolated_root):
            raise OSError("path escaped isolated root")
        current = self.isolated_root
        for component in (Path("."), *path.relative_to(self.isolated_root).parts):
            if component != Path("."):
                current = current / component
            try:
                info = current.lstat()
            except OSError:
                raise OSError("isolated cleanup path unavailable") from None
            if stat.S_ISLNK(info.st_mode) or bool(
                    getattr(info, "st_file_attributes", 0) & 0x400):
                raise OSError("isolated cleanup path is a reparse point")

    def _open_read_only(self):
        self._verify_database_identity()
        uri = "file:" + quote(self.database_path.as_posix(), safe="/:") + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        return connection
