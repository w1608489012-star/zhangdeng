"""GUI-CLOSURE02 QML source contracts; no visible desktop or business writes."""

from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1] / "qml" / "pages"


def _source(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_workspace_distinguishes_saved_draft_plan_and_history_detail_actions():
    source = _source("WorkspaceCorePage.qml")
    assert 'text: workspaceCore.stale ? "版本冲突，草稿保留"' in source
    assert '"已保存版本 v" + workspaceCore.version' in source
    assert 'objectName: "workspacePlanActionFlow"' in source
    assert 'objectName: "workspaceHistoryClearSelection"' in source
    assert "workspaceHistory.clearSelection()" in source


def test_file_search_actions_are_responsive_and_keep_pagination_status_separate():
    source = _source("FilesPage.qml")
    assert 'objectName: "fileSearchActionGrid"' in source
    assert "columns: width >= 900 ? 4 : 2" in source
    assert 'objectName: "fileSearchPageLabel"' in source
    assert 'objectName: "fileSearchCancelButton"' in source
    assert 'objectName: "fileSearchPreviousPage"' in source
    assert 'objectName: "fileSearchNextPage"' in source


def test_file_rename_rules_and_safe_actions_reflow_without_changing_permissions():
    source = _source("FilesPage.qml")
    assert 'objectName: "fileRenameRuleGrid"' in source
    assert "columns: width >= 760 ? 2 : 1" in source
    assert 'objectName: "fileRenameActionFlow"' in source
    assert 'objectName: "fileRenameGenerateButton"' in source
    assert 'objectName: "fileRenameCancelButton"' in source
    assert "fileRenamePreview.generatePreview()" in source
    assert "fileRenamePreview.cancelPreview()" in source
    assert "不会确认执行、读取正文或修改文件" in source


def test_device_tabs_wrap_labels_and_keep_all_four_existing_panels():
    source = _source("DevicePage.qml")
    for tab_name in (
        "deviceMonitorTab", "deviceTrendsTab", "deviceHealthTab", "deviceSelfCheckTab"
    ):
        assert f'objectName: "{tab_name}"' in source
    assert source.count("maximumLineCount: 2") == 4
    assert source.count("wrapMode: Text.Wrap") >= 4
    assert "StackLayout" in source
    assert "shell.setDeviceHistoryPageActive" in source


def test_apps_separate_permission_actions_from_unknown_execution_results():
    source = _source("AppsPage.qml")
    assert "Flow {" in source[source.index('objectName: "appCatalogDetailsCard"'):source.index('objectName: "appLaunchPreviewCard"')]
    assert 'objectName: "appLaunchActionFlow"' in source
    assert 'objectName: "appExecutionActionFlow"' in source
    assert 'objectName: "appRegistrationState"' in source
    assert 'objectName: "appGrantState"' in source
    assert 'objectName: "appExecutionState"' in source
    assert 'root.executionBridge.status.startsWith("未知")' in source
    assert "不启动真实应用" in source


def test_window_workspace_rows_wrap_and_selection_is_bound_to_current_token():
    source = _source("WindowSwitchPage.qml")
    list_start = source.index('model: root.lab.workspaceRows')
    start = source.index('delegate: ZDButton', list_start)
    end = source.index('objectName: "syntheticWindowList"')
    block = source[start:end]
    assert "required property int index" in block
    assert 'objectName: "runtimeWorkspace_" + String(index)' in block
    assert "highlighted: modelData.token === root.lab.selectedWorkspaceToken" in block
    assert "highlighted: modelData.token === root.lab.selectedToken" not in block
    assert "contentItem: ColumnLayout" in block
    assert "wrapMode: Text.Wrap" in block
    assert 'objectName: "windowLabActionFlow"' in source
    assert 'objectName: "prepareWindowSwitchPreview"' in source
    assert "不会读取真实桌面" in source
    assert 'String((root.lab.preview || ({})).minimized_text || "")' in source
    assert 'String((root.lab.preview || ({})).notice || "当前没有可核验的切换预览。")' in source


def test_target_secondary_text_does_not_render_below_ten_logical_pixels():
    files = (
        "WorkspaceCorePage.qml", "FilesPage.qml", "DeviceLivePanel.qml",
        "DeviceTrendsPanel.qml", "DeviceHealthPanel.qml", "DeviceSelfCheckPanel.qml",
        "AppsPage.qml", "WindowSwitchPage.qml",
    )
    small = []
    for filename in files:
        for line_number, line in enumerate(_source(filename).splitlines(), start=1):
            match = re.search(r"font\.pixelSize:\s*(\d+)\b", line)
            if match and int(match.group(1)) < 10:
                small.append(f"{filename}:{line_number}:{match.group(1)}")
    assert not small, "secondary text remains below 10 logical pixels: " + ", ".join(small)
