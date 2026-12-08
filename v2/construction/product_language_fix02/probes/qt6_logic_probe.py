from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import traceback

from PySide6.QtCore import QUrl, qVersion
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QJSEngine
import PySide6


REPO = Path(__file__).resolve().parents[4]
APP_ROOT = REPO / "v2" / "app"
QML_ROOT = APP_ROOT / "qml"
RESULT_PATH = Path(__file__).resolve().parents[1] / "evidence" / "qt6_logic_probe.json"
BASE_PRODUCT_COMMIT = "0a07a182fc42307aaef5266ac7e0058317af8c9c"


def qml_function(source: str, start_name: str, next_name: str) -> str:
    start = source.index(f"    function {start_name}(")
    end = source.index(f"    function {next_name}(", start + 1)
    return source[start:end]


def js_value(engine: QJSEngine, expression: str):
    value = engine.evaluate(expression)
    if value.isError():
        raise AssertionError(f"JavaScript failed: {value.toString()}")
    return value.toVariant()


def source_at_base(relative_path: str) -> str:
    payload = subprocess.check_output(
        ["git", "show", f"{BASE_PRODUCT_COMMIT}:{relative_path}"], cwd=REPO
    )
    return payload.decode("utf-8-sig")


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    del app
    results: dict[str, object] = {
        "python_executable": sys.executable,
        "python": sys.version,
        "pyside6": PySide6.__version__,
        "qt": qVersion(),
        "platform": os.environ.get("QT_QPA_PLATFORM", "default"),
        "checks": {},
    }
    checks: dict[str, object] = results["checks"]  # type: ignore[assignment]

    # Compile each affected page with the official Qt 6.8.3 QML engine.
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    qml_files = [
        "pages/FilesPage.qml",
        "pages/WorkflowCenterPage.qml",
        "pages/CoordinationPage.qml",
        "pages/AutomationPage.qml",
        "pages/WindowSwitchPage.qml",
        "pages/DeviceTrendsPanel.qml",
        "pages/DeviceSelfCheckPanel.qml",
        "pages/WorkspaceCorePage.qml",
        "App.qml",
    ]
    qml_status = {}
    for relative in qml_files:
        path = QML_ROOT / relative
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
        errors = [error.toString() for error in component.errors()]
        qml_status[relative] = {"status": component.status().name, "errors": errors}
        if component.status() != QQmlComponent.Status.Ready:
            raise AssertionError(f"Qt 6 QML component did not load: {relative}: {errors}")
    checks["qml_components"] = qml_status

    coordination_source = (QML_ROOT / "pages" / "CoordinationPage.qml").read_text(encoding="utf-8")
    coordination_copy = {
        "saved_status": 'scenarioStatus = "正在编辑已保存情境卡（第 " + scenarioVersion + " 版）；保存时会按版本核验。"',
        "saved_editor_label": 'text: root.scenarioId.length ? "编辑已保存情境卡 · 第 " + root.scenarioVersion + " 版" : "新情境卡草稿"',
        "obsolete_version_prefix_absent": "已保存版本 v\" + scenarioVersion" not in coordination_source
        and "编辑已保存情境卡 v\" + root.scenarioVersion" not in coordination_source,
    }
    assert coordination_copy["saved_status"] in coordination_source
    assert coordination_copy["saved_editor_label"] in coordination_source
    assert coordination_copy["obsolete_version_prefix_absent"]
    checks["coordination_version_copy"] = coordination_copy

    # Execute the actual QML helper functions, extracted without rewriting them.
    files_source = (QML_ROOT / "pages" / "FilesPage.qml").read_text(encoding="utf-8")
    file_helpers = (
        qml_function(files_source, "sizeFilterKilobytes", "sizeFilterBytes")
        + qml_function(files_source, "sizeFilterBytes", "syncMetadataFilters")
    )
    file_engine = QJSEngine()
    if file_engine.evaluate(file_helpers).isError():
        raise AssertionError("Could not evaluate actual FilesPage.qml filter helpers")
    filter_cases = {
        "empty_kilobytes": js_value(file_engine, "sizeFilterKilobytes('')"),
        "undefined_kilobytes": js_value(file_engine, "sizeFilterKilobytes(undefined)"),
        "null_kilobytes": js_value(file_engine, "sizeFilterKilobytes(null)"),
        "explicit_zero_kilobytes": js_value(file_engine, "sizeFilterKilobytes('0')"),
        "empty_bytes": js_value(file_engine, "sizeFilterBytes('')"),
        "explicit_zero_bytes": js_value(file_engine, "sizeFilterBytes('0')"),
        "one_and_half_kb_bytes": js_value(file_engine, "sizeFilterBytes('1.5')"),
        "whitespace_kilobytes": js_value(file_engine, "sizeFilterKilobytes('   ')"),
    }
    assert filter_cases == {
        "empty_kilobytes": "",
        "undefined_kilobytes": "",
        "null_kilobytes": "",
        "explicit_zero_kilobytes": "0",
        "empty_bytes": "",
        "explicit_zero_bytes": "0",
        "one_and_half_kb_bytes": "1500",
        "whitespace_kilobytes": "",
    }, filter_cases

    # Exercise the real search implementation against disposable files.
    sys.path.insert(0, str(REPO / "src"))
    sys.path.insert(0, str(APP_ROOT))
    from super_brain.file_operations import FileSearchOptions, directory_identity, search_directory
    from domain.file_search import FileSearchAdapter

    with tempfile.TemporaryDirectory(prefix="zd-language-size-") as temp_name:
        root = Path(temp_name)
        synthetic_sizes = {"00-empty.dat": 0, "10-small.dat": 800, "20-medium.dat": 1500, "30-large.dat": 2800}
        before = {}
        for name, size in synthetic_sizes.items():
            path = root / name
            path.write_bytes(bytes((index % 251 for index in range(size))))
            stat = path.stat()
            before[name] = (stat.st_size, stat.st_mtime_ns)
        root_id = directory_identity(root)

        def qml_bytes(value: str) -> int | None:
            raw = js_value(file_engine, f"sizeFilterBytes({json.dumps(value, ensure_ascii=False)})")
            return FileSearchAdapter._parse_optional_size(raw)

        search_cases = {
            "default_unbounded": ("", "", ["00-empty.dat", "10-small.dat", "20-medium.dat", "30-large.dat"]),
            "minimum_zero_only": ("0", "", ["00-empty.dat", "10-small.dat", "20-medium.dat", "30-large.dat"]),
            "minimum_1kb": ("1", "", ["20-medium.dat", "30-large.dat"]),
            "maximum_1_5kb": ("", "1.5", ["00-empty.dat", "10-small.dat", "20-medium.dat"]),
            "explicit_zero_range": ("0", "0", ["00-empty.dat"]),
            "clear_after_filter": ("", "", ["00-empty.dat", "10-small.dat", "20-medium.dat", "30-large.dat"]),
        }
        observed = {}
        for name, (minimum_input, maximum_input, expected_names) in search_cases.items():
            minimum = qml_bytes(minimum_input)
            maximum = qml_bytes(maximum_input)
            report = search_directory(
                1,
                root,
                FileSearchOptions(minimum_size=minimum, maximum_size=maximum, sort_by="name"),
                expected_identity=root_id,
                max_results=20,
                return_all=True,
            )
            actual_names = [hit.name for hit in report.hits]
            if report.errors or report.cancelled or actual_names != expected_names:
                raise AssertionError({"case": name, "expected": expected_names, "actual": actual_names, "errors": report.errors})
            observed[name] = {
                "qml_minimum_input_kb": minimum_input,
                "qml_maximum_input_kb": maximum_input,
                "actual_minimum_bytes": minimum,
                "actual_maximum_bytes": maximum,
                "actual_search_names": actual_names,
                "scanned_entries": report.scanned_entries,
                "errors": list(report.errors),
            }
        baseline_files_source = source_at_base("v2/app/qml/pages/FilesPage.qml")
        baseline_file_helpers = (
            qml_function(baseline_files_source, "sizeFilterKilobytes", "sizeFilterBytes")
            + qml_function(baseline_files_source, "sizeFilterBytes", "syncMetadataFilters")
        )
        baseline_file_engine = QJSEngine()
        if baseline_file_engine.evaluate(baseline_file_helpers).isError():
            raise AssertionError("Could not evaluate the approved-base file filter helper")
        baseline_empty_value = js_value(baseline_file_engine, "sizeFilterKilobytes('')")
        if baseline_empty_value != "0":
            raise AssertionError({"expected_baseline_red": "0", "actual": baseline_empty_value})
        baseline_range_value = FileSearchAdapter._parse_optional_size(baseline_empty_value)
        baseline_report = search_directory(
            1, root,
            FileSearchOptions(minimum_size=baseline_range_value, maximum_size=baseline_range_value, sort_by="name"),
            expected_identity=root_id, max_results=20, return_all=True,
        )
        baseline_names = [hit.name for hit in baseline_report.hits]
        if baseline_report.errors or baseline_names != ["00-empty.dat"]:
            raise AssertionError({"baseline_search_red": baseline_names, "errors": baseline_report.errors})
        invalid_rejected = False
        try:
            FileSearchAdapter._parse_optional_size("not-a-size")
        except ValueError:
            invalid_rejected = True
        assert invalid_rejected
        post = {}
        for name in synthetic_sizes:
            stat = (root / name).stat()
            post[name] = (stat.st_size, stat.st_mtime_ns)
        assert before == post, {"before": before, "after": post}
        checks["file_size_filter"] = {
            "approved_base_red": {
                "base_commit": BASE_PRODUCT_COMMIT,
                "empty_minimum_and_maximum_normalized_to": baseline_empty_value,
                "actual_isolated_search_names": baseline_names,
            },
            "qml_helpers": filter_cases,
            "real_isolated_search": observed,
            "invalid_value_rejected": invalid_rejected,
            "synthetic_file_metadata_unchanged": True,
            "database_or_task_service_used": False,
            "authorization_boundary": "core search only; no user directories or product profile accessed",
        }

    # Test structured warning behavior and the complete workflow safety prose.
    workflow_source = (QML_ROOT / "pages" / "WorkflowCenterPage.qml").read_text(encoding="utf-8")
    baseline_workflow_source = source_at_base("v2/app/qml/pages/WorkflowCenterPage.qml")
    workflow_functions = workflow_source[
        workflow_source.index("    function workflowStatusIsWarning("):
        workflow_source.index("    function enterDraftEditor(")
    ]
    workflow_engine = QJSEngine()
    if workflow_engine.evaluate(workflow_functions).isError():
        raise AssertionError("Could not evaluate actual workflow status helpers")
    root_bridge = {
        "enabled": True,
        "unresolved": False,
        "executionUnresolved": False,
        "hasEditConflict": False,
        "currentRunState": "completed",
        "listReadSucceeded": True,
        "listReadCount": 1,
        "items": [{"workflow_id": "synthetic"}],
        "searchQuery": "",
        "categoryFilter": "all",
        "selectedWorkflowId": "synthetic",
    }
    workflow_engine.globalObject().setProperty("root", workflow_engine.toScriptValue({"workflowBridge": root_bridge}))
    workflow_engine.evaluate("root.workflowStatusIsWarning = workflowStatusIsWarning")
    workflow_engine.evaluate("root.workflowListReadCount = workflowListReadCount")
    workflow_engine.evaluate("root.workflowListHasFilters = workflowListHasFilters")
    workflow_engine.evaluate("root.workflowListStateKind = workflowListStateKind")
    workflow_engine.evaluate("root.workflowCurrentStateIsWarning = workflowCurrentStateIsWarning")
    warning_cases = {}
    for state in ("completed", "failed", "unknown", "permission_denied", "future_state"):
        workflow_engine.evaluate(f"root.workflowBridge.currentRunState = {json.dumps(state)}")
        warning_cases[state] = bool(js_value(workflow_engine, "workflowCurrentStateIsWarning()"))
    assert warning_cases == {
        "completed": False,
        "failed": True,
        "unknown": True,
        "permission_denied": True,
        "future_state": True,
    }, warning_cases
    workflow_engine.evaluate("root.workflowBridge.currentRunState = 'completed'")
    workflow_engine.evaluate("root.workflowBridge.status = '失败 / 这是展示文字'")
    warning_text_a = bool(js_value(workflow_engine, "workflowCurrentStateIsWarning()"))
    workflow_engine.evaluate("root.workflowBridge.status = '一段不同的文案'")
    warning_text_b = bool(js_value(workflow_engine, "workflowCurrentStateIsWarning()"))
    assert warning_text_a == warning_text_b == False
    workflow_engine.evaluate("root.workflowBridge.listReadSucceeded = false")
    assert bool(js_value(workflow_engine, "workflowCurrentStateIsWarning()"))
    checks["workflow_structured_warning"] = {
        "states": warning_cases,
        "display_copy_changes_warning_level": False,
        "unverified_list_warns": True,
    }

    # Evaluate the actual workflow display helper and ensure it does not
    # rewrite arbitrary user-defined names or preview values.
    display_engine = QJSEngine()
    display_fn = workflow_source[
        workflow_source.index("    function displayWorkflowText("):
        workflow_source.index("    function prepareApprovalDecision(")
    ]
    display_engine.globalObject().setProperty("root", display_engine.toScriptValue({"productSession": True}))
    if display_engine.evaluate(display_fn).isError():
        raise AssertionError("Could not evaluate actual workflow display helper")
    safety_copy = "保存不会授予运行权限，也不会代替审批；实际运行仍需单独授权、逐次审批和明确确认。"
    display_engine.globalObject().setProperty("safetyInput", display_engine.toScriptValue(safety_copy))
    display_debug = js_value(display_engine, "({input: String(safetyInput), rootProduct: root.productSession, helper: typeof displayWorkflowText})")
    safety_output = js_value(display_engine, "displayWorkflowText(safetyInput)")
    if safety_output != safety_copy:
        raise AssertionError({"debug": display_debug, "safety_input": safety_copy, "safety_output": safety_output, "type": str(type(safety_output))})
    soft_delete_input = "工作流软删除已由事务标记及独立 SQLite 事实核实；V1 历史保留。"
    display_engine.globalObject().setProperty("deleteInput", display_engine.toScriptValue(soft_delete_input))
    soft_delete_output = js_value(display_engine, "displayWorkflowText(deleteInput)")
    assert soft_delete_output == "工作流已从当前列表移除；已核对版本和配置历史仍保留。", soft_delete_output
    custom_text = "用户标题 V2/SQLite；目录 C:\\资料\\V1"
    display_engine.globalObject().setProperty("customInput", display_engine.toScriptValue(custom_text))
    custom_output = js_value(display_engine, "displayWorkflowText(customInput)")
    assert custom_output == custom_text, {"input": custom_text, "output": custom_output}
    display_engine.globalObject().setProperty("connectedInput", display_engine.toScriptValue("隔离工作流配置已连接；新配置默认停用且未经授权。"))
    connected_output = js_value(display_engine, "displayWorkflowText(connectedInput)")
    assert connected_output == "本机工作流配置已连接；新配置默认停用且未经授权。", connected_output
    display_engine.globalObject().setProperty("versionDiffInput", display_engine.toScriptValue("版本 4 → 5"))
    version_diff_output = js_value(display_engine, "displayWorkflowText(versionDiffInput)")
    assert version_diff_output == "版本 4 → 5", version_diff_output
    baseline_workflow_engine = QJSEngine()
    baseline_preview_functions = (
        qml_function(baseline_workflow_source, "runStateLabel", "eventLabel")
        + qml_function(baseline_workflow_source, "workflowStatusIsWarning", "workflowListReadCount")
    )
    if baseline_workflow_engine.evaluate(baseline_preview_functions).isError():
        raise AssertionError("Could not evaluate the approved-base workflow display helpers")
    baseline_safety_output = js_value(
        baseline_workflow_engine,
        "runStateLabel(" + json.dumps(safety_copy, ensure_ascii=False) + ")",
    )
    baseline_warning_ready = bool(js_value(baseline_workflow_engine, "workflowStatusIsWarning('状态已核对')"))
    baseline_warning_failed_copy = bool(js_value(baseline_workflow_engine, "workflowStatusIsWarning('运行失败')"))
    if baseline_safety_output != "结果待核对" or baseline_warning_ready or not baseline_warning_failed_copy:
        raise AssertionError({"baseline_safety_output": baseline_safety_output,
                              "baseline_warning_ready": baseline_warning_ready,
                              "baseline_warning_failed_copy": baseline_warning_failed_copy})
    checks["workflow_approved_base_red"] = {
        "base_commit": BASE_PRODUCT_COMMIT,
        "safety_prose_through_run_state_label": baseline_safety_output,
        "same_display_slot_copy_change_changes_warning": {
            "neutral_copy": baseline_warning_ready,
            "failure_word_copy": baseline_warning_failed_copy,
        },
        "green_safety_prose_preserved": safety_output,
        "green_warning_classification_independent_of_copy": warning_text_a == warning_text_b,
    }
    checks["workflow_display"] = {
        "safety_copy_input": safety_copy,
        "safety_copy_output": safety_output,
        "safety_copy_preserved": safety_output == safety_copy,
        "soft_remove_status_output": soft_delete_output,
        "custom_name_and_path_unchanged": custom_output == custom_text,
        "known_service_status_mapped": connected_output,
        "user_free_version_diff_unchanged": version_diff_output,
    }

    # LocalTime.js keeps Unix epoch zero valid; missing/malformed values are guarded.
    time_engine = QJSEngine()
    local_time = (QML_ROOT / "components" / "LocalTime.js").read_text(encoding="utf-8").replace(".pragma library", "")
    if time_engine.evaluate(local_time).isError():
        raise AssertionError("Could not evaluate LocalTime.js")
    time_cases = {
        "undefined_epoch_seconds": js_value(time_engine, "fromEpochSeconds(undefined, true)"),
        "null_epoch_seconds": js_value(time_engine, "fromEpochSeconds(null, true)"),
        "blank_epoch_seconds": js_value(time_engine, "fromEpochSeconds('  ', true)"),
        "invalid_epoch_seconds": js_value(time_engine, "fromEpochSeconds('bad', true)"),
        "unix_epoch_zero": js_value(time_engine, "fromEpochSeconds(0, true)"),
        "valid_utc": js_value(time_engine, "fromIso('2026-12-31T16:00:00Z', true)"),
        "valid_offset": js_value(time_engine, "fromIso('2027-01-01T00:00:00+08:00', true)"),
        "invalid_calendar": js_value(time_engine, "fromIso('2026-02-30T12:00:00Z', true)"),
        "invalid_offset": js_value(time_engine, "fromIso('2026-01-01T12:00:00+14:01', true)"),
        "missing_zone": js_value(time_engine, "fromIso('2026-01-01T12:00:00', true)"),
    }
    assert all(time_cases[key] == "时间待核对" for key in (
        "undefined_epoch_seconds", "null_epoch_seconds", "blank_epoch_seconds", "invalid_epoch_seconds",
        "invalid_calendar", "invalid_offset", "missing_zone",
    )), time_cases
    assert time_cases["unix_epoch_zero"] != "时间待核对", time_cases
    assert time_cases["valid_utc"] == time_cases["valid_offset"], time_cases
    checks["local_time"] = {
        "cases": time_cases,
        "zero_contract": "numeric 0 remains a valid Unix epoch value in the generic formatter; field-specific zero-as-unset rules are not generalized",
        "timezone": "host local time zone; DST boundary separately tested by Node probe",
    }
    baseline_time_source = source_at_base("v2/app/qml/components/LocalTime.js").replace(".pragma library", "")
    baseline_time_engine = QJSEngine()
    if baseline_time_engine.evaluate(baseline_time_source).isError():
        raise AssertionError("Could not evaluate the approved-base LocalTime.js")
    baseline_time_cases = {
        "empty_epoch_seconds": js_value(baseline_time_engine, "fromEpochSeconds('', true)"),
        "null_epoch_seconds": js_value(baseline_time_engine, "fromEpochSeconds(null, true)"),
        "zero_epoch_seconds": js_value(baseline_time_engine, "fromEpochSeconds(0, true)"),
    }
    if len(set(baseline_time_cases.values())) != 1:
        raise AssertionError({"baseline_empty_time_red": baseline_time_cases})
    checks["local_time"]["approved_base_red"] = {
        "base_commit": BASE_PRODUCT_COMMIT,
        "empty_null_and_numeric_zero_were_conflated": baseline_time_cases,
    }

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise
