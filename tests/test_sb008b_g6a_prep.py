from __future__ import annotations

import json
import subprocess
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import windows_preflight
from tools import seed_g6a_test_data


PROJECT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("version", "expected"),
    [((3, 9, 9), False), ((3, 10, 0), True), ((3, 12, 7), True), ((4, 0, 0), True)],
)
def test_preflight_python_version_floor(version, expected):
    assert windows_preflight.python_version_supported(version) is expected


def test_directory_access_hint_is_read_only_and_redacted(tmp_path):
    secret = tmp_path / "Private User Path" / "SuperBrain"
    secret.parent.mkdir()
    before = set(tmp_path.rglob("*"))
    state = windows_preflight.directory_access_hint(secret)
    assert state["state"] == "not_created"
    assert secret not in set(tmp_path.rglob("*"))
    assert set(tmp_path.rglob("*")) == before


def test_preflight_redacts_appdata_and_never_opens_database(tmp_path):
    secret = tmp_path / "PRIVATE_PATH_DO_NOT_SHARE" / "SuperBrain"
    report = windows_preflight.build_report(
        PROJECT,
        system="Windows",
        windows_version="11",
        machine="AMD64",
        python_version=(3, 12, 0),
        is_admin=False,
        tk_probe=(True, "Tk 9.0 synthetic probe"),
        python_launcher_available=True,
        data_dir=secret,
    )
    rendered = json.dumps(report, ensure_ascii=False)
    assert report["result"] == "READY_FOR_MANUAL_CHECKS"
    assert all(report["checks"]["source_entry_files"].values())
    assert str(secret) not in rendered
    assert "PRIVATE_PATH_DO_NOT_SHARE" not in rendered
    assert report["checks"]["app_data"]["database_opened"] is False
    assert report["checks"]["app_data"]["directory_contents_enumerated"] is False
    assert report["checks"]["app_data"]["write_probe_performed"] is False
    assert report["checks"]["standard_user"]["account_membership_verified"] is False
    assert not secret.exists()


def test_preflight_does_not_report_linux_as_windows_ready(tmp_path):
    report = windows_preflight.build_report(
        PROJECT,
        system="Linux",
        python_version=(3, 12, 0),
        is_admin=False,
        tk_probe=(True, "synthetic"),
        data_dir=tmp_path / "not-created",
    )
    assert report["result"] == "BLOCKED_PLATFORM"


def test_preflight_blocks_missing_python_launcher_in_synthetic_windows_report(tmp_path):
    report = windows_preflight.build_report(
        PROJECT,
        system="Windows",
        python_version=(3, 12, 0),
        is_admin=False,
        tk_probe=(True, "synthetic"),
        python_launcher_available=False,
        data_dir=tmp_path / "not-created",
    )
    assert report["result"] == "BLOCKED_PYTHON_LAUNCHER"


def test_preflight_self_test_passes_without_project_or_user_data_writes():
    windows_preflight.self_test()


@pytest.mark.skipif(sys.platform != "linux", reason="requires a Linux host for Linux preflight behavior")
def test_actual_linux_preflight_exits_blocked_and_redacts_home(tmp_path):
    result = subprocess.run(
        [sys.executable, str(PROJECT / "tools" / "windows_preflight.py")],
        cwd=PROJECT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    report = json.loads(result.stdout)
    assert report["result"] == "BLOCKED_PLATFORM"
    assert str(Path.home()) not in result.stdout
    assert report["checks"]["app_data"]["database_opened"] is False
    assert not (tmp_path / "SuperBrain").exists()


def test_test_data_seed_refuses_current_non_windows_environment(monkeypatch):
    monkeypatch.setattr(seed_g6a_test_data.sys, "platform", "linux")
    with pytest.raises(RuntimeError, match="only for a Windows"):
        seed_g6a_test_data.seed()


def test_seed_path_guard_only_accepts_descendants_of_marked_root(tmp_path):
    root = tmp_path / "SuperBrain-G6A-test"
    child = root / "LocalAppData" / "SuperBrain"
    root.mkdir()
    child.mkdir(parents=True)
    assert seed_g6a_test_data._within(child, root)
    assert not seed_g6a_test_data._within(tmp_path / "outside", root)


def test_seed_creates_only_synthetic_compatible_data_inside_temp_sandbox(tmp_path, monkeypatch):
    test_root = tmp_path / "SuperBrain-G6A-synthetic"
    test_root.mkdir()
    (test_root / seed_g6a_test_data.MARKER_NAME).write_text(
        seed_g6a_test_data.MARKER_TEXT, encoding="utf-8",
    )
    local_app_data = test_root / "LocalAppData"
    monkeypatch.setattr(seed_g6a_test_data.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.setenv("SB_G6A_TEST_ROOT", str(test_root))

    result = seed_g6a_test_data.seed()
    app_data = local_app_data / "SuperBrain"
    assert result == {
        "main_schema": 12,
        "private_schema": 3,
        "template_schema": 1,
        "synthetic_note_created": True,
        "all_test_files_inside_temp_sandbox": True,
    }
    main = sqlite3.connect(app_data / "super-brain.sqlite3")
    try:
        assert main.execute("PRAGMA user_version").fetchone()[0] == 12
    finally:
        main.close()
    private = sqlite3.connect(app_data / "personal-knowledge.sqlite3")
    try:
        assert private.execute("PRAGMA user_version").fetchone()[0] == 3
        assert private.execute("SELECT COUNT(*) FROM flash_notes").fetchone()[0] == 1
        body = private.execute("SELECT body FROM flash_notes").fetchone()[0]
        assert body.startswith("SYNTHETIC G6A TEST NOTE")
    finally:
        private.close()
    template = json.loads((app_data / "personal-skill-templates.json").read_text(encoding="utf-8"))
    assert template == {"schema_version": 1, "cards": []}
    assert list(app_data.iterdir())


def test_build_script_requires_network_install_confirmation_and_explicit_windows_onedir():
    script = (PROJECT / "build_windows.ps1").read_text(encoding="utf-8")
    assert 'ALLOW PYINSTALLER BUILD INSTALL' in script
    assert "if ($env:OS -ne \"Windows_NT\")" in script
    assert "WindowsBuiltInRole]::Administrator" in script
    assert "--onedir" in script
    assert "-m pip install" in script
    assert "if ($OfflineBuild)" in script
    assert "dist\\SuperBrain" in script
    assert "拒绝覆盖" in script


def test_isolated_runner_uses_process_local_appdata_and_never_auto_cleans():
    script = (PROJECT / "tools" / "Run-G6A-IsolatedSmoke.ps1").read_text(encoding="utf-8")
    assert script.index('$env:OS -ne "Windows_NT"') < script.index("WindowsIdentity]::GetCurrent")
    assert "$env:LOCALAPPDATA = $localAppData" in script
    assert "RUN ISOLATED G6A" in script
    assert "Remove-Item Env:LOCALAPPDATA" in script
    assert "Cleanup-G6A-TestData.ps1" in script
    assert "Remove-Item -LiteralPath $testRoot" not in script


def test_cleanup_script_requires_temp_marker_confirmation_and_reparse_guard():
    script = (PROJECT / "tools" / "Cleanup-G6A-TestData.ps1").read_text(encoding="utf-8")
    assert script.index('$env:OS -ne "Windows_NT"') < script.index("Resolve-Path")
    assert "SupportsShouldProcess" in script
    assert "GetFullPath($env:TEMP)" in script
    assert ".superbrain-g6a-test-owned" in script
    assert "ReparsePoint" in script
    assert "测试根目录是重解析点" in script
    assert "Remove-Item -LiteralPath $resolved -Recurse -Force" in script


def test_log_collection_guide_avoids_private_data_and_raw_transcripts():
    guide = (PROJECT / "docs" / "SB-008B-G6A-LOG-COLLECTION.md").read_text(encoding="utf-8")
    assert "不要使用 `Start-Transcript`" in guide
    assert "真实文件路径" in guide
    assert "剪贴板正文" in guide
    assert "退出码" in guide
    assert "聚合计数" in guide
    assert "不要为收集证据扫描用户私人资料" in guide
    assert not (PROJECT / "tools" / "Get-G6A-DirectoryFingerprint.ps1").exists()
