"""Startup sequencing guarded by the single-instance lock."""

from __future__ import annotations

from pathlib import Path

from .coordination import CoordinationService
from .single_instance import SingleInstanceGuard
from .storage import LocalStore


def open_monitor_store(database_path: Path, instance_guard: SingleInstanceGuard) -> LocalStore:
    """Open storage and recover abandoned session state only while owning the app lock."""
    if not instance_guard.acquired:
        raise RuntimeError("必须先获得单实例运行锁，才能打开或恢复监测数据库")
    store = LocalStore(database_path)
    try:
        store.mark_interrupted_events(instance_guard)
        store.recover_abandoned_tasks(instance_guard)
        CoordinationService(store).recover_abandoned_maintenance()
    except Exception:
        store.close()
        raise
    return store
