"""Unapproved, isolated regression candidates for PFD-UAT-FIX01."""

from __future__ import annotations

import hashlib
import ctypes
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

import pytest


REPO = Path(__file__).resolve().parents[3]
APP_ROOT = REPO / "v2" / "app"
TOOLS_ROOT = REPO / "v2" / "tools"
SRC_ROOT = REPO / "src"
APP_TESTS_ROOT = APP_ROOT / "tests"
LOCK_CHILD = APP_ROOT / "evidence" / "knowledge_core02_children" / "pfd_startup_lock_child.py"
sys.path[:0] = [str(APP_ROOT), str(TOOLS_ROOT), str(SRC_ROOT), str(APP_TESTS_ROOT)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from domain import persistent_app_workspace as persistence
from domain import data_migration as migration_module
from domain.data_migration import MigrationError, ProfileMigrationService
import main as product_main
from main import _persistent_startup_rejection, _show_persistent_startup_rejection
from migrate_profile_gui import _Job, _migration_error_presentation
from test_final_batch01 import _make_v1_source


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _tree(root: Path) -> dict[str, tuple[int, str]]:
    return {
        path.relative_to(root).as_posix(): (path.stat().st_size, _sha256(path))
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _run_lock_child(local_app_data: Path, marker_token: str):
    return subprocess.run(
        [
            sys.executable, "-B", str(LOCK_CHILD), str(APP_ROOT), str(SRC_ROOT),
            str(local_app_data), marker_token,
        ],
        capture_output=True, text=True, encoding="utf-8", timeout=30,
        cwd=str(REPO), shell=False,
    )


def _short_owned_lock_root(tmp_path: Path) -> tuple[Path, Path, str]:
    """Create a marker-owned lock fixture directly under this Runner's private temp root."""
    temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
    base = tmp_path.parents[2]
    resolved_base = base.resolve(strict=True)
    if not resolved_base.is_relative_to(temp_root):
        pytest.fail("PFD lock fixture base escaped the Runner temporary root")
    current = resolved_base
    while True:
        info = current.lstat()
        if current.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            pytest.fail("PFD lock fixture base contains a reparse point")
        if current == temp_root:
            break
        if current.parent == current:
            pytest.fail("PFD lock fixture base did not reach the Runner temporary root")
        current = current.parent

    marker_token = secrets.token_hex(24)
    root = resolved_base / ("pfd-" + marker_token[:12])
    local_app_data = root / "LocalAppData"
    layout = persistence.PRODUCT_PROFILE_LAYOUT["product"]
    write_probe = local_app_data / layout[0] / layout[1] / (".write-check-" + "0" * 32)
    if len(str(write_probe)) > 240:
        pytest.fail(f"PFD owned temp path exceeds the 240-character safety budget: {len(str(write_probe))}")
    root.mkdir(exist_ok=False)
    with (root / ".pfd-startup-lock-owned").open("x", encoding="ascii") as marker:
        marker.write(marker_token)
    local_app_data.mkdir()
    return root, local_app_data, marker_token


@pytest.mark.skipif(os.name != "nt", reason="Windows byte-range lock contract")
def test_second_process_gets_confirmed_busy_and_first_process_data_stays_unchanged(tmp_path):
    _fixture_root, local_app_data, marker_token = _short_owned_lock_root(tmp_path)
    helper_args = [str(LOCK_CHILD), str(APP_ROOT), str(SRC_ROOT), str(local_app_data), marker_token]
    child_kwargs = dict(
        capture_output=True, text=True, encoding="utf-8", timeout=30,
        cwd=str(REPO), shell=False,
    )
    with pytest.raises(RuntimeError, match="blocked an unreviewed child process"):
        subprocess.run([sys.executable, "-X", "utf8", "-B", *helper_args], **child_kwargs)
    with pytest.raises(RuntimeError, match="blocked an unreviewed child process"):
        subprocess.run([sys.executable, "-B", *helper_args, "unexpected"], **child_kwargs)
    profile_root = persistence.resolve_persistent_data_root(
        local_app_data, profile="product",
    )
    first = persistence.PersistentDataLease(profile_root, profile="product")
    lock_path = profile_root / persistence.LOCK_NAME
    expected_after_close = {
        persistence.LOCK_NAME: (1, hashlib.sha256(b"0").hexdigest()),
    }
    try:
        refused = _run_lock_child(local_app_data, marker_token)
        assert refused.returncode == 23, refused.stdout + refused.stderr
        refusal = json.loads(refused.stdout.strip())
        assert refusal["result"] == "confirmed_busy"
        assert refusal["windows_error_code"] == 33
        assert refusal["source_errno"] == 13
        assert sorted(path.name for path in profile_root.iterdir()) == [persistence.LOCK_NAME]
    finally:
        first.close()
    assert _tree(profile_root) == expected_after_close

    reopened = _run_lock_child(local_app_data, marker_token)
    assert reopened.returncode == 0, reopened.stdout + reopened.stderr
    assert json.loads(reopened.stdout.strip())["result"] == "opened"
    assert _tree(profile_root) == expected_after_close


@pytest.mark.skipif(os.name != "nt", reason="Windows CRT error classification")
def test_access_denied_is_not_classified_as_another_instance(tmp_path, monkeypatch):
    import msvcrt

    _fixture_root, local_app_data, _marker_token = _short_owned_lock_root(tmp_path)
    profile_root = persistence.resolve_persistent_data_root(
        local_app_data, profile="product",
    )

    def deny_lock(*_args):
        raise PermissionError(13, "synthetic access denied")

    monkeypatch.setattr(msvcrt, "locking", deny_lock)
    monkeypatch.setattr(persistence, "_probe_windows_lock_failure", lambda _file: 5)
    with pytest.raises(persistence.PersistentWorkspaceAccessError) as refused:
        persistence.PersistentDataLease(profile_root, profile="product")
    assert refused.value.windows_error_code == 5
    assert refused.value.source_errno == 13


@pytest.mark.skipif(os.name != "nt", reason="Windows CRT error classification")
def test_unrecognized_lock_failure_is_unverified_not_busy_or_access(tmp_path, monkeypatch):
    import msvcrt

    _fixture_root, local_app_data, _marker_token = _short_owned_lock_root(tmp_path)
    profile_root = persistence.resolve_persistent_data_root(
        local_app_data, profile="product",
    )

    def fail_lock(*_args):
        raise PermissionError(13, "synthetic lock error requiring classification")

    monkeypatch.setattr(msvcrt, "locking", fail_lock)
    monkeypatch.setattr(persistence, "_probe_windows_lock_failure", lambda _file: 87)
    with pytest.raises(persistence.PersistentWorkspaceUnverifiedError) as refused:
        persistence.PersistentDataLease(profile_root, profile="product")
    assert refused.value.windows_error_code == 87
    assert refused.value.source_errno == 13


@pytest.mark.skipif(os.name != "nt", reason="Windows CRT error classification")
def test_lock_probe_exception_is_unverified_and_fail_closed(tmp_path, monkeypatch):
    import msvcrt

    _fixture_root, local_app_data, _marker_token = _short_owned_lock_root(tmp_path)
    profile_root = persistence.resolve_persistent_data_root(
        local_app_data, profile="product",
    )

    def fail_lock(*_args):
        raise PermissionError(13, "synthetic lock error requiring classification")

    def fail_probe(_file):
        raise OSError("synthetic diagnostic probe failure")

    monkeypatch.setattr(msvcrt, "locking", fail_lock)
    monkeypatch.setattr(persistence, "_probe_windows_lock_failure", fail_probe)
    with pytest.raises(persistence.PersistentWorkspaceUnverifiedError):
        persistence.PersistentDataLease(profile_root, profile="product")


def test_startup_copy_distinguishes_confirmed_busy_from_access_or_unknown():
    busy = persistence.PersistentWorkspaceBusyError("synthetic confirmed conflict")
    access = persistence.PersistentWorkspaceAccessError("synthetic access refusal")
    unverified = persistence.PersistentWorkspaceUnverifiedError("synthetic unverified lock")
    unexpected = RuntimeError("synthetic unrelated defect")

    busy_copy = _persistent_startup_rejection(busy)
    access_copy = _persistent_startup_rejection(access)
    unverified_copy = _persistent_startup_rejection(unverified)
    permission_copy = _persistent_startup_rejection(PermissionError(13, "denied"))

    assert busy_copy and "另一个掌灯会话" in busy_copy[1]
    assert access_copy and "另一个掌灯会话" not in access_copy[1]
    assert unverified_copy and unverified_copy[0] == "无法确认掌灯资料状态"
    assert unverified_copy[0] != access_copy[0]
    assert permission_copy and "权限" in permission_copy[1]
    assert _persistent_startup_rejection(unexpected) is None


def test_main_entry_shows_known_rejection_and_returns_nonzero(tmp_path, monkeypatch, capsys):
    class FakeApp:
        def __init__(self, _args):
            self.quit_called = False

        def setQuitOnLastWindowClosed(self, _value):
            pass

        def quit(self):
            self.quit_called = True

    class FakeStyle:
        @staticmethod
        def setStyle(_value):
            pass

    class FakeEngine:
        pass

    class FakeShell:
        def __init__(self, **_kwargs):
            pass

    app_instances = []

    def make_app(args):
        app = FakeApp(args)
        app_instances.append(app)
        return app

    monkeypatch.setattr(product_main, "QGuiApplication", make_app)
    monkeypatch.setattr(product_main, "QQuickStyle", FakeStyle)
    monkeypatch.setattr(product_main, "QQmlApplicationEngine", FakeEngine)
    monkeypatch.setattr(product_main, "ShellBridge", FakeShell)
    monkeypatch.setattr(product_main.sys, "argv", ["synthetic-main"])
    monkeypatch.setattr(product_main.sys, "platform", "synthetic-test-platform")
    monkeypatch.setattr(
        persistence, "resolve_persistent_data_root", lambda **_kwargs: tmp_path,
    )
    import domain.settings_preferences as settings_preferences
    monkeypatch.setattr(settings_preferences, "SettingsPreferenceService", lambda *_args, **_kwargs: object())
    expected = persistence.PersistentWorkspaceBusyError("synthetic lock conflict")
    monkeypatch.setattr(
        product_main, "create_persistent_app_workspace_bridge",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(expected),
    )

    assert product_main.main() == 2
    assert app_instances and app_instances[0].quit_called
    assert "另一个掌灯会话" in capsys.readouterr().err

    unexpected = RuntimeError("synthetic unexpected bootstrap fault")
    monkeypatch.setattr(
        product_main, "create_persistent_app_workspace_bridge",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(unexpected),
    )
    with pytest.raises(RuntimeError, match="synthetic unexpected bootstrap fault"):
        product_main.main()
    assert not app_instances[1].quit_called

    unverified = persistence.PersistentWorkspaceUnverifiedError(
        "synthetic lock state cannot be classified",
    )
    monkeypatch.setattr(
        product_main, "create_persistent_app_workspace_bridge",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(unverified),
    )
    assert product_main.main() == 2
    assert app_instances[2].quit_called
    assert "无法确认掌灯资料状态" in capsys.readouterr().err


def test_main_entry_does_not_label_access_error_as_busy(tmp_path, monkeypatch, capsys):
    class FakeApp:
        def __init__(self, _args):
            self.quit_called = False

        def setQuitOnLastWindowClosed(self, _value):
            pass

        def quit(self):
            self.quit_called = True

    class FakeStyle:
        @staticmethod
        def setStyle(_value):
            pass

    monkeypatch.setattr(product_main, "QGuiApplication", FakeApp)
    monkeypatch.setattr(product_main, "QQuickStyle", FakeStyle)
    monkeypatch.setattr(product_main, "QQmlApplicationEngine", lambda: object())
    monkeypatch.setattr(product_main, "ShellBridge", lambda **_kwargs: object())
    monkeypatch.setattr(product_main.sys, "argv", ["synthetic-main"])
    monkeypatch.setattr(product_main.sys, "platform", "synthetic-test-platform")
    monkeypatch.setattr(
        persistence, "resolve_persistent_data_root", lambda **_kwargs: tmp_path,
    )
    import domain.settings_preferences as settings_preferences
    monkeypatch.setattr(settings_preferences, "SettingsPreferenceService", lambda *_args, **_kwargs: object())
    denial = persistence.PersistentWorkspaceAccessError("synthetic permission refusal")
    monkeypatch.setattr(
        product_main, "create_persistent_app_workspace_bridge",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(denial),
    )

    assert product_main.main() == 2
    error_text = capsys.readouterr().err
    assert "无法访问掌灯资料" in error_text
    assert "另一个掌灯会话" not in error_text


class _QuitProbeApp:
    def __init__(self):
        self.quit_called = False

    def quit(self):
        self.quit_called = True


def _fake_message_box(monkeypatch, result=None, error=None):
    class FakeMessageBox:
        argtypes = None
        restype = None

        def __call__(self, *_args):
            if error is not None:
                raise error
            return result

    class FakeUser32:
        MessageBoxW = FakeMessageBox()

    monkeypatch.setattr(product_main.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda *_args, **_kwargs: FakeUser32())
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5)


def test_message_box_success_keeps_existing_safe_exit_contract(monkeypatch, capsys):
    _fake_message_box(monkeypatch, result=1)
    app = _QuitProbeApp()
    refusal = persistence.PersistentWorkspaceBusyError("synthetic busy refusal")

    assert _show_persistent_startup_rejection(app, refusal) is True
    assert app.quit_called
    assert "本机资料正由另一个掌灯会话使用" not in capsys.readouterr().err


def test_message_box_zero_returns_to_stderr_and_quits(monkeypatch, capsys):
    _fake_message_box(monkeypatch, result=0)
    app = _QuitProbeApp()
    refusal = persistence.PersistentWorkspaceBusyError("synthetic busy refusal")

    assert _show_persistent_startup_rejection(app, refusal) is True
    assert app.quit_called
    assert "掌灯资料正在使用" in capsys.readouterr().err


def test_message_box_exception_returns_to_stderr_and_quits(monkeypatch, capsys):
    _fake_message_box(monkeypatch, error=OSError("synthetic MessageBoxW failure"))
    app = _QuitProbeApp()
    refusal = persistence.PersistentWorkspaceBusyError("synthetic busy refusal")

    assert _show_persistent_startup_rejection(app, refusal) is True
    assert app.quit_called
    assert "掌灯资料正在使用" in capsys.readouterr().err


def test_existing_migration_target_gets_specific_safe_ui_reason_and_no_writes(tmp_path):
    source = tmp_path / "synthetic-v1-source"
    source.mkdir()
    (source / "source-sentinel.txt").write_text("source remains", encoding="utf-8")
    local_app_data = tmp_path / "LocalAppData"
    destination = local_app_data / "ZhangdengV2" / "profile"
    destination.mkdir(parents=True)
    (destination / "target-sentinel.txt").write_text("target remains", encoding="utf-8")
    source_before = _tree(source)
    destination_before = _tree(destination)

    service = ProfileMigrationService(local_app_data, REPO)
    outcomes = []
    job = _Job(lambda: service.preview(source))
    job.signals.finished.connect(outcomes.append)
    job.run()

    assert len(outcomes) == 1
    outcome = outcomes[0]
    assert outcome["ok"] is False
    assert outcome["reason_code"] == "target_profile_exists"
    assert "掌灯资料区已存在" in outcome["message"]
    assert "不会覆盖或合并" in outcome["message"]
    assert _tree(source) == source_before
    assert _tree(destination) == destination_before
    assert not (destination.parent / ".profile-migration.lock").exists()

    code, message = _migration_error_presentation(MigrationError("unrelated migration block"))
    assert code == "migration_blocked"
    assert "不会覆盖或合并" not in message


def test_unknown_exception_with_matching_reason_code_is_not_special_cased():
    class ForeignError(RuntimeError):
        reason_code = "target_profile_exists"

    code, message = _migration_error_presentation(ForeignError("synthetic foreign error"))
    assert code == "migration_blocked"
    assert "掌灯资料区已存在" not in message


def test_preview_rejects_missing_target_reparse_identity_without_writes(tmp_path, monkeypatch):
    source = tmp_path / "synthetic-v1-source"
    source.mkdir()
    (source / "source-sentinel.txt").write_text("source remains", encoding="utf-8")
    source_before = _tree(source)
    local_app_data = tmp_path / "LocalAppData"
    service = ProfileMigrationService(local_app_data, REPO)
    destination = service.destination_root
    assert not destination.exists()
    actual_check = migration_module._has_reparse_point

    def injected_dangling_reparse(path):
        if Path(path) == destination:
            return True
        return actual_check(path)

    monkeypatch.setattr(migration_module, "_has_reparse_point", injected_dangling_reparse)
    with pytest.raises(MigrationError, match="重解析点"):
        service.preview(source)

    assert _tree(source) == source_before
    assert not local_app_data.exists()


def test_confirm_rechecks_target_reparse_after_preview_before_any_write(tmp_path, monkeypatch):
    source, _workspace_id = _make_v1_source(tmp_path / "synthetic-v1-source")
    source_before = _tree(source)
    local_app_data = tmp_path / "LocalAppData"
    service = ProfileMigrationService(local_app_data, REPO)
    preview = service.preview(source)
    destination = service.destination_root
    assert not local_app_data.exists()
    actual_check = migration_module._has_reparse_point

    def injected_dangling_reparse(path):
        if Path(path) == destination:
            return True
        return actual_check(path)

    monkeypatch.setattr(migration_module, "_has_reparse_point", injected_dangling_reparse)
    outcome = service.confirm(preview.token, user_confirmed=True)

    assert outcome["success"] is False
    assert outcome["state"] == "failed"
    assert "重解析点" in outcome["message"]
    assert _tree(source) == source_before
    assert not local_app_data.exists()
