from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import shutil
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "v2" / "app"
OUT = Path(__file__).resolve().parents[1] / "raw"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_function(path: Path, name: str) -> str:
    source = path.read_text(encoding="utf-8")
    match = re.search(rf"\bfunction\s+{re.escape(name)}\s*\([^)]*\)\s*\{{", source)
    if not match:
        raise RuntimeError(f"function {name} not found in {path}")
    start = match.start()
    open_brace = source.find("{", match.start())
    depth = 0
    quote = ""
    escaped = False
    for index in range(open_brace, len(source)):
        char = source[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in "\"'`":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    raise RuntimeError(f"unbalanced function {name} in {path}")


def main() -> None:
    clear = extract_function(APP / "qml" / "components" / "ZDDateTimeFilterField.qml", "clearValue")
    pad = extract_function(APP / "qml" / "components" / "ZDDateTimeFilterField.qml", "pad")
    date_text = extract_function(APP / "qml" / "components" / "ZDDateTimeFilterField.qml", "dateText")
    parsed_time = extract_function(APP / "qml" / "components" / "ZDDateTimeFilterField.qml", "parsedTime")
    commit = extract_function(APP / "qml" / "components" / "ZDDateTimeFilterField.qml", "commitCurrent")
    choose_date = extract_function(APP / "qml" / "components" / "ZDDateTimeFilterField.qml", "chooseDate")
    select = extract_function(APP / "qml" / "pages" / "WorkflowCenterPage.qml", "selectSection")
    status = extract_function(APP / "qml" / "pages" / "SettingsPage.qml", "diagnosticsStatus")
    status_color = extract_function(APP / "qml" / "pages" / "SettingsPage.qml", "diagnosticsStatusColor")
    status_color = status_color.replace("Theme.Palette.", "paletteProbe.")
    all_features = APP / "qml" / "pages" / "AllFeaturesPage.qml"
    bridge_boolean = extract_function(all_features, "bridgeBooleanFact")
    bridge_connection = extract_function(all_features, "bridgeConnectionState")
    bridge_string = extract_function(all_features, "bridgeString")
    service_state = extract_function(all_features, "serviceStateFor")
    service_facts = json.loads((OUT / "service_status_probe.json").read_text(encoding="utf-8"))
    shortcut_loaded = json.dumps(service_facts["shortcut_status"]["valid_file_loaded"], ensure_ascii=False)
    shortcut_missing = json.dumps(service_facts["shortcut_status"]["missing_file"], ensure_ascii=False)
    shortcut_failed = json.dumps(service_facts["shortcut_status"]["corrupt_file"], ensure_ascii=False)
    shortcut_saved = json.dumps(service_facts["shortcut_status"]["after_valid_save"], ensure_ascii=False)
    shortcut_partial = json.dumps(service_facts["shortcut_status"]["directory_unavailable"], ensure_ascii=False)
    shortcut_save_failed = json.dumps(service_facts["shortcut_status"]["save_failure_code"], ensure_ascii=False)
    history_ready = json.dumps(service_facts["device_history_status"]["retry_success"], ensure_ascii=False)
    history_not_loaded = json.dumps(service_facts["device_history_status"]["healthy_cold_start"], ensure_ascii=False)
    history_stale = json.dumps(service_facts["device_history_status"]["refresh_with_previous_snapshot"], ensure_ascii=False)
    history_failed = json.dumps(service_facts["device_history_status"]["injected_read_failure"], ensure_ascii=False)
    history_disconnected = json.dumps(service_facts["device_history_status"]["closed"], ensure_ascii=False)
    task_history_connected = json.dumps(service_facts["file_task_history_status"]["connected_after_refresh"]["status"], ensure_ascii=False)
    task_history_disconnected = json.dumps(service_facts["file_task_history_status"]["unconnected"]["status"], ensure_ascii=False)
    qml = f'''import QtQuick 2.15
import QtTest 1.2

TestCase {{
    id: root
    name: "DefCentralFix01ExtractedProductionFunctions"
    property int acceptedCount: 0
    property string acceptedValue: ""
    property string selectedSection: "workflows"
    property var deviceCore04: null
    property var preferences: null
    property var shell: null
    property var fileTaskHistory: null
    property var paletteProbe: ({{ textSubtle: "subtle", warningStatus: "warning", infoText: "info" }})
    Item {{
        id: dateField
        property string value: ""
        property string initialTime: "23:59:59"
        property bool dateSelected: false
        property date selectedDate: new Date()
        property date visibleMonth: new Date(selectedDate.getFullYear(), selectedDate.getMonth(), 1)
        property string timeText: initialTime
        property string validationMessage: ""
        property string lastAcceptedValue: ""
        property int acceptedCount: 0
        property string acceptedValue: ""
        signal valueAccepted(string value)
        onValueAccepted: function(v) {{ acceptedCount += 1; acceptedValue = v }}
        QtObject {{
            id: calendarPopup
            property int closeCount: 0
            function close() {{ closeCount += 1 }}
        }}
{pad}
{date_text}
{parsed_time}
{clear}
{commit}
{choose_date}
    }}

{select}
{status}
{status_color}
{bridge_boolean}
{bridge_connection}
{bridge_string}
{service_state}

    function test_date_clear_restores_default_time_and_emits_once() {{
        dateField.dateSelected = true
        dateField.value = ""
        dateField.timeText = "99:99"
        dateField.lastAcceptedValue = ""
        dateField.validationMessage = "bad time"
        dateField.acceptedCount = 0
        dateField.acceptedValue = "sentinel"
        dateField.clearValue()
        compare(dateField.dateSelected, false)
        compare(dateField.timeText, dateField.initialTime)
        compare(dateField.lastAcceptedValue, "")
        compare(dateField.validationMessage, "")
        compare(dateField.acceptedCount, 1)
        compare(dateField.acceptedValue, "")

        // Re-select through the production chooseDate/commitCurrent bodies.
        dateField.acceptedCount = 1
        const selected = new Date(2026, 11, 9)
        dateField.chooseDate(selected)
        const expectedLocalValue = new Date(2026, 11, 9, 23, 59, 59).toISOString()
        compare(dateField.dateSelected, true)
        compare(dateField.dateText(dateField.selectedDate), "2026-12-09")
        compare(dateField.timeText, dateField.initialTime)
        compare(dateField.acceptedCount, 2)
        compare(dateField.acceptedValue, expectedLocalValue)
        compare(dateField.lastAcceptedValue, expectedLocalValue)
        compare(calendarPopup.closeCount, 1)
    }}

    function test_workflow_legacy_preview_route_and_invalid_route() {{
        selectedSection = "workflows"
        verify(selectSection("preview"))
        compare(selectedSection, "workflows")
        verify(selectSection("editor"))
        compare(selectedSection, "editor")
        verify(!selectSection("unmapped"))
        compare(selectedSection, "editor")
    }}

    function test_blocked_diagnostics_remain_visible_warning() {{
        deviceCore04 = ({{ enabled: true, state: "blocked" }})
        verify(diagnosticsStatus().indexOf("阻断") >= 0)
        compare(diagnosticsStatusColor(), paletteProbe.warningStatus)
        deviceCore04.state = "unknown"
        verify(diagnosticsStatus().indexOf("待核验") >= 0)
        compare(diagnosticsStatusColor(), paletteProbe.warningStatus)
        deviceCore04.state = "failed"
        verify(diagnosticsStatus().indexOf("失败") >= 0)
        compare(diagnosticsStatusColor(), paletteProbe.warningStatus)
    }}

    function test_shortcut_status_pairs_use_observed_service_states() {{
        shell = ({{ sessionMode: "product" }})
        preferences = ({{ shortcutStatusCode: {shortcut_loaded} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "ready")
        preferences = ({{ shortcutStatusCode: {shortcut_missing} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "ready")
        shell.sessionMode = "demo"
        preferences = ({{ shortcutStatusCode: {shortcut_loaded} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "ready")
        shell.sessionMode = "isolated_workflowlab"
        compare(serviceStateFor({{ capability: "shortcuts" }}), "ready")
        shell.sessionMode = "product"
        preferences = ({{ shortcutStatusCode: {shortcut_saved} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "ready")
        preferences = ({{ shortcutStatusCode: {shortcut_partial} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "partial")
        preferences = ({{ shortcutStatusCode: {shortcut_save_failed} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "failed")
        preferences = ({{ shortcutStatusCode: {shortcut_failed} }})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "failed")
        preferences = ({{}})
        compare(serviceStateFor({{ capability: "shortcuts" }}), "unknown")
    }}

    function test_device_history_structured_states_are_distinguished() {{
        shell = ({{ deviceHistoryEnabled: true, deviceHistoryStatusCode: {history_not_loaded} }})
        compare(serviceStateFor({{ capability: "device-history" }}), "partial")
        shell.deviceHistoryStatusCode = {history_ready}
        compare(serviceStateFor({{ capability: "device-history" }}), "ready")
        shell.deviceHistoryStatusCode = {history_stale}
        compare(serviceStateFor({{ capability: "device-history" }}), "partial")
        shell.deviceHistoryStatusCode = {history_failed}
        compare(serviceStateFor({{ capability: "device-history" }}), "failed")
        shell.deviceHistoryEnabled = false
        shell.deviceHistoryStatusCode = {history_disconnected}
        compare(serviceStateFor({{ capability: "device-history" }}), "disconnected")
        shell.deviceHistoryEnabled = true
        shell.deviceHistoryStatusCode = "unknown"
        compare(serviceStateFor({{ capability: "device-history" }}), "unknown")
    }}

    function test_file_task_history_status_uses_real_bridge_facts() {{
        fileTaskHistory = ({{ enabled: true, status: {task_history_connected} }})
        compare(serviceStateFor({{ capability: "file-history" }}), "ready")
        fileTaskHistory = ({{ enabled: false, status: {task_history_disconnected} }})
        compare(serviceStateFor({{ capability: "file-history" }}), "disconnected")
    }}
}}
'''
    OUT.mkdir(parents=True, exist_ok=True)
    probe_dir = OUT / "qml_function_probe_qt515"
    test_dir = probe_dir / "isolated_case"
    test_dir.mkdir(parents=True, exist_ok=True)
    qml_path = test_dir / "tst_def_central_fix01.qml"
    qml_path.write_text(qml, encoding="utf-8")
    result_path = test_dir / "result.xml"
    runner = shutil.which("qmltestrunner") or r"C:\Users\16084\anaconda3\Library\bin\qmltestrunner.exe"
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    process = subprocess.run([runner, "-input", str(test_dir), "-o", f"{result_path},xml", "-v2"],
                             cwd=ROOT, env=env, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30)
    xml_facts = {"present": result_path.exists(), "tests": [], "failures": [], "errors": []}
    if result_path.exists() and result_path.stat().st_size:
        root = ET.parse(result_path).getroot()
        for test in root.findall("TestFunction"):
            incidents = [{"type": item.get("type"), "file": item.get("file"), "line": item.get("line"),
                          "description": "".join(item.itertext()).strip()} for item in test.findall("Incident")]
            xml_facts["tests"].append({"name": test.get("name"), "incidents": incidents})
            for incident in incidents:
                if incident["type"] in {"fail", "fatal"}:
                    xml_facts["failures"].append({"test": test.get("name"), **incident})
                if incident["type"] == "error":
                    xml_facts["errors"].append({"test": test.get("name"), **incident})
    log = {
        "runtime": "Anaconda Qt 5.15.2 qmltestrunner; compatibility probe only, not product Qt 6.8.3",
        "runner": runner,
        "exit_code": process.returncode,
        "stdout": process.stdout,
        "stderr": process.stderr,
        "xml_result": xml_facts,
        "extracted_source_sha256": {
            "ZDDateTimeFilterField.qml": sha256(APP / "qml" / "components" / "ZDDateTimeFilterField.qml"),
            "WorkflowCenterPage.qml": sha256(APP / "qml" / "pages" / "WorkflowCenterPage.qml"),
            "SettingsPage.qml": sha256(APP / "qml" / "pages" / "SettingsPage.qml"),
            "AllFeaturesPage.qml": sha256(APP / "qml" / "pages" / "AllFeaturesPage.qml"),
        },
        "probe_qml_sha256": sha256(qml_path),
        "functions": ["pad", "dateText", "parsedTime", "clearValue", "commitCurrent", "chooseDate", "selectSection", "diagnosticsStatus", "diagnosticsStatusColor",
                       "bridgeBooleanFact", "bridgeConnectionState", "bridgeString", "serviceStateFor"],
        "service_facts_used": service_facts,
        "limitations": [
            "Extracted function bodies were evaluated in an isolated Qt 5.15.2 TestCase; the production Theme.Palette singleton reference was dependency-injected as paletteProbe, with its decision logic unchanged.",
            "This does not load the complete product pages, Qt 6.8.3 bindings, formal service assembly, or Windows native GUI.",
        ],
    }
    (OUT / "qml_function_probe_qt515.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(json.dumps(log, ensure_ascii=False, indent=2))
    if process.returncode != 0:
        raise SystemExit(process.returncode)


if __name__ == "__main__":
    main()
