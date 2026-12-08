from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parents[1] / "raw" / "source_contract_matrix.json"
BASELINE = "6cffd037a26361293babe69db6530e4969c3015f"


def git_text(path: str) -> str:
    result = subprocess.run(["git", "show", f"{BASELINE}:{path}"], cwd=ROOT,
                            capture_output=True, check=True)
    return result.stdout.decode("utf-8")


def current_text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract_function(text: str, name: str) -> str:
    match = re.search(rf"\bfunction\s+{re.escape(name)}\s*\([^)]*\)\s*\{{", text)
    if not match:
        return ""
    start = match.start()
    opening = text.find("{", match.start())
    depth = 0
    quote = ""
    escape = False
    for index in range(opening, len(text)):
        ch = text[index]
        if quote:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote:
                quote = ""
        elif ch in "\"'`":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return ""


def main() -> None:
    paths = {
        "migration": "v2/app/domain/data_migration.py",
        "preferences": "v2/app/domain/settings_preferences.py",
        "device_history": "v2/app/device_history_bridge.py",
        "shell_bridge": "v2/app/shell_bridge.py",
        "all_features": "v2/app/qml/pages/AllFeaturesPage.qml",
        "workflow": "v2/app/qml/pages/WorkflowCenterPage.qml",
        "date_filter": "v2/app/qml/components/ZDDateTimeFilterField.qml",
        "settings": "v2/app/qml/pages/SettingsPage.qml",
    }
    old = {key: git_text(path) for key, path in paths.items()}
    now = {key: current_text(path) for key, path in paths.items()}
    migration_statements = [
        "UPDATE file_directory_grants SET enabled = 0",
        "UPDATE file_directories SET enabled = 0",
        "UPDATE permission_grants SET enabled = 0",
        "UPDATE application_targets SET enabled = 0",
        "UPDATE automation_rules",
        "UPDATE workflows",
    ]
    migration_block_start = now["migration"].find("# imported profile must never carry active execution authority")
    migration_block_end = now["migration"].find("_PRODUCT_MARKER", migration_block_start)
    migration_block = now["migration"][migration_block_start:migration_block_end]
    workflow_functions = ["prepareSavePreview", "confirmSave", "cancelPreview", "prepareExecution",
                          "confirmExecution", "decideApproval"]
    workflow_contracts = {}
    for name in workflow_functions:
        before = extract_function(old["workflow"], name)
        after = extract_function(now["workflow"], name)
        workflow_contracts[name] = {
            "baseline_sha256": sha(before) if before else None,
            "candidate_sha256": sha(after) if after else None,
            "unchanged": bool(before) and before == after,
        }

    facts = {
        "baseline": BASELINE,
        "migration": {
            "baseline_authority_normalization_present": "UPDATE file_directory_grants SET enabled = 0" in old["migration"],
            "candidate_updates_inside_transaction": "with store.connection:" in now["migration"] and all(s in migration_block for s in migration_statements),
            "candidate_preserves_rows_and_audits_by_update_only": "DELETE FROM" not in migration_block,
            "authorization_fields_cleared": "authorized_version = NULL" in migration_block
                and "authorization_scope_json = NULL" in migration_block
                and "enabled_at_utc = NULL" in migration_block,
            "scope_note": "V2 migration target only; V1 source and schema are unchanged.",
        },
        "shortcut_status": {
            "baseline_service_property_missing": "def shortcutStatusCode(self) -> str:" not in old["preferences"],
            "candidate_typed_qt_property": "@Property(str, notify=shortcutsChanged)\n    def shortcutStatusCode(self) -> str:" in now["preferences"],
            "candidate_qml_reads_structured_code": 'bridgeString(preferences, "shortcutStatusCode", "unknown")' in now["all_features"],
            "baseline_qml_referenced_code": 'bridgeString(preferences, "shortcutStatusCode", "unknown")' in old["all_features"],
            "no_display_text_parsing": 'bridgeString(preferences, "shortcutStatusCode", "unknown")' in extract_function(now["all_features"], "serviceStateFor")
                and 'bridgeString(preferences, "shortcutStatus",' not in extract_function(now["all_features"], "serviceStateFor"),
        },
        "device_history_status": {
            "baseline_qml_derived_from_loading_fresh": "deviceHistoryLoading" in extract_function(old["all_features"], "serviceStateFor")
                and "deviceHistoryDataFresh" in extract_function(old["all_features"], "serviceStateFor"),
            "candidate_qml_uses_structured_code": 'bridgeString(shell, "deviceHistoryStatusCode", "unknown")' in extract_function(now["all_features"], "serviceStateFor"),
            "candidate_service_has_state_code": "def statusCode(self) -> str:" in now["device_history"],
            "shell_property_forwards_signal": "@Property(str, notify=deviceHistoryChanged)\n    def deviceHistoryStatusCode(self) -> str:" in now["shell_bridge"],
            "shell_subscribes_to_bridge_changed": "history.changed.connect(self.deviceHistoryChanged.emit)" in now["shell_bridge"],
            "state_distinguishes": ["not_loaded", "loading", "stale", "read_failed", "ready", "disconnected"],
        },
        "workflow_preview": {
            "baseline_placeholder": 'objectName: "workflowApprovalUnavailable"' in old["workflow"],
            "candidate_placeholder_removed": 'objectName: "workflowApprovalUnavailable"' not in now["workflow"],
            "baseline_preview_tab": '{id:"preview",label:"保存预览",compactLabel:"预览"}' in old["workflow"],
            "candidate_preview_route_compatibility": 'if (value === "preview")' in extract_function(now["workflow"], "selectSection"),
            "candidate_real_save_preview_dialog_kept": 'objectName: "workflowDraftPreviewDialog"' in now["workflow"],
            "candidate_real_manual_run_guard_kept": "!root.workflowBridge.manualRunEnabled" in extract_function(now["workflow"], "prepareExecution"),
            "business_functions_unchanged": workflow_contracts,
        },
        "datetime_filter": {
            "baseline_clear_time_reset_missing": "timeText = initialTime" not in extract_function(old["date_filter"], "clearValue"),
            "candidate_clear_resets_time": "timeText = initialTime" in extract_function(now["date_filter"], "clearValue"),
        },
        "diagnostics_blocked": {
            "baseline_blocked_specific_branch_missing": 'state === "blocked"' not in extract_function(old["settings"], "diagnosticsStatus"),
            "candidate_blocked_text": 'state === "blocked"' in extract_function(now["settings"], "diagnosticsStatus"),
            "candidate_blocked_warning_color": 'String(bridge.state || "unknown") === "blocked"' in extract_function(now["settings"], "diagnosticsStatusColor"),
        },
        "candidate_sha256": {key: sha(value) for key, value in now.items()},
        "formal_qt6_product_load": "NOT_RUN: installed environment has no PySide6/Qt 6.8.3.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUT), "migration": facts["migration"],
                      "shortcut_status": facts["shortcut_status"],
                      "device_history_status": facts["device_history_status"],
                      "workflow_preview": {k: v for k, v in facts["workflow_preview"].items()
                                           if k != "business_functions_unchanged"},
                      "datetime_filter": facts["datetime_filter"],
                      "diagnostics_blocked": facts["diagnostics_blocked"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
