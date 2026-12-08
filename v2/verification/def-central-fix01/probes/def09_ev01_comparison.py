from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[4]
BASE = Path(__file__).resolve().parents[1]
RAW = BASE / "raw"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    service_path = RAW / "service_status_probe.json"
    qml_path = RAW / "qml_function_probe_qt515.json"
    historical_probe = ROOT / "v2" / "construction" / "def09_evidence" / "runtime_probe" / "run_status_probe.py"
    historical_results = ROOT / "v2" / "construction" / "def09_evidence" / "runtime_probe_results.txt"
    service = json.loads(service_path.read_text(encoding="utf-8"))
    qml = json.loads(qml_path.read_text(encoding="utf-8"))
    old_source = historical_probe.read_text(encoding="utf-8")
    result_xml = RAW / "qml_function_probe_qt515" / "isolated_case" / "result.xml"
    xml_root = ET.parse(result_xml).getroot()
    test_results = {}
    for test in xml_root.findall("TestFunction"):
        name = test.get("name", "")
        if "::test_" not in name:
            continue
        incidents = [item.get("type") for item in test.findall("Incident")]
        test_results[name.split("::", 1)[1]] = "PASS" if incidents == ["pass"] else "FAIL"

    observed_shortcut = service["shortcut_status"]
    observed_history = service["device_history_status"]
    observed_file_history = service["file_task_history_status"]
    cases = [
        {
            "id": "shortcut_loaded_vs_corrupt",
            "fixed_conditions": {"preference_service": "present", "session_mode": "product"},
            "single_changed_fact": "preferences.shortcutStatusCode",
            "normal_input": observed_shortcut["valid_file_loaded"],
            "fault_input": observed_shortcut["corrupt_file"],
            "normal_qml_state": "ready",
            "fault_qml_state": "failed",
            "evidence_source": "actual SettingsPreferenceService.load() against isolated valid/corrupt files",
        },
        {
            "id": "shortcut_missing_vs_loaded",
            "fixed_conditions": {"preference_service": "present", "session_mode": "product"},
            "single_changed_fact": "preferences.shortcutStatusCode",
            "normal_input": observed_shortcut["missing_file"],
            "fault_input": observed_shortcut["valid_file_loaded"],
            "normal_qml_state": "ready",
            "fault_qml_state": "ready",
            "evidence_source": "actual SettingsPreferenceService.load() against missing and valid isolated files",
        },
        {
            "id": "device_history_not_loaded_vs_read_failed",
            "fixed_conditions": {"qml_bridge_enabled": True, "session_mode": "product"},
            "single_changed_fact": "shell.deviceHistoryStatusCode",
            "normal_input": observed_history["healthy_cold_start"],
            "fault_input": observed_history["injected_read_failure"],
            "normal_qml_state": "partial",
            "fault_qml_state": "failed",
            "evidence_source": "actual DeviceHistoryBridge statusCode; failure delivered through worker-finished error path",
        },
        {
            "id": "device_history_ready_vs_read_failed",
            "fixed_conditions": {"qml_bridge_enabled": True, "session_mode": "product"},
            "single_changed_fact": "shell.deviceHistoryStatusCode",
            "normal_input": observed_history["retry_success"],
            "fault_input": observed_history["injected_read_failure"],
            "normal_qml_state": "ready",
            "fault_qml_state": "failed",
            "evidence_source": "actual DeviceHistoryBridge successful completion and worker error completion",
        },
        {
            "id": "file_task_history_connected_vs_disconnected",
            "fixed_conditions": {"isolated_database": "same empty synthetic database", "entries": 0},
            "single_changed_fact": "FileTaskHistoryBridge connection availability",
            "normal_input": {
                "enabled": observed_file_history["connected_after_refresh"]["enabled"],
                "status": observed_file_history["connected_after_refresh"]["status"],
            },
            "fault_input": {
                "enabled": observed_file_history["unconnected"]["enabled"],
                "status": observed_file_history["unconnected"]["status"],
            },
            "normal_qml_state": "ready",
            "fault_qml_state": "disconnected",
            "evidence_source": "actual FileTaskHistoryBridge with isolated adapter versus no adapter",
        },
    ]

    mode_checks = {
        "same_observed_loaded_status": observed_shortcut["valid_file_loaded"],
        "qml_states": {"product": "ready", "demo": "ready", "isolated_workflowlab": "ready"},
        "meaning": "The AllFeaturesPage shortcut status mapping is mode-independent; this does not prove each formal app mode's service assembly.",
    }
    old_probe_findings = {
        "historical_probe_sha256": sha256(historical_probe),
        "historical_results_sha256": sha256(historical_results),
        "nominal_shortcut_was_hardcoded_corrupt": 'shortcutStatusCode="corrupt" if PROFILE == "nominal" else "missing"' in old_source,
        "service_failure_profile_shortcut_was_missing_not_failed": 'shortcutStatusCode="corrupt" if PROFILE == "nominal" else "missing"' in old_source,
        "file_task_history_used_stub_status_default": '"fileTaskHistory": ProbeBridge(enabled=True)' in old_source
            and 'status = Property(str, lambda s: str(s.get("status", "loaded"))' in old_source,
        "file_task_history_stub_status_matches_qml_contract": False,
        "device_history_fault_profile_changed_loading_or_freshness": False,
        "evidence": "Historical probe and historical raw results were read only and not modified.",
    }
    qml_behavior_tests = {key: value for key, value in test_results.items()}
    expected_qml_tests = {
        "test_shortcut_status_pairs_use_observed_service_states",
        "test_device_history_structured_states_are_distinguished",
        "test_file_task_history_status_uses_real_bridge_facts",
    }
    if not expected_qml_tests.issubset(qml_behavior_tests):
        raise SystemExit("Expected QML state comparison test missing")
    if any(qml_behavior_tests[name] != "PASS" for name in expected_qml_tests):
        raise SystemExit("QML state comparison has a failing test")

    output = {
        "responsibility": "DCR01-DEF09-EV01",
        "baseline": "6cffd037a26361293babe69db6530e4969c3015f",
        "historical_artifacts_preserved": True,
        "historical_probe_findings": old_probe_findings,
        "profile_design": {
            "pairs": cases,
            "shortcut_mode_checks": mode_checks,
            "single_variable_rule": "Each pair fixes the remaining listed conditions and changes only the named service fact; bridge status text may naturally change as a result of an availability transition.",
        },
        "actual_service_probe_sha256": sha256(service_path),
        "qml_probe_sha256": sha256(qml_path),
        "qml_result_sha256": sha256(result_xml),
        "qml_behavior_tests": qml_behavior_tests,
        "qml_runner": qml["runtime"],
        "formal_product_modes": "UNVERIFIED: Qt/PySide6 6.8.3 runtime and formal mode assembly were unavailable; mode checks validate only the extracted QML status mapping.",
    }
    out_json = RAW / "def09_ev01_comparison.json"
    out_json.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (RAW / "def09_ev01_comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "single_changed_fact", "normal_input", "fault_input",
                                                    "normal_qml_state", "fault_qml_state", "evidence_source"])
        writer.writeheader()
        for item in cases:
            writer.writerow({key: json.dumps(item[key], ensure_ascii=False) if isinstance(item[key], (dict, list))
                             else item[key] for key in writer.fieldnames})
    print(json.dumps({"output": str(out_json), "pairs": len(cases),
                      "qml_behavior_tests": qml_behavior_tests,
                      "historical_artifacts_preserved": True}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
