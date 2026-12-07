from __future__ import annotations
import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[3]
BASE_COMMIT = "47734cd5ca8cd8ec450af5ed5d402712563eaab7"
REL = "v2/app/main.py"
NAMES = {"_DEVELOPMENT_MODE_FIELDS", "apply_startup_profile", "resolve_session_mode", "parse_window_size"}


def get_source(revision: str) -> str:
    result = subprocess.run(["git", "show", f"{revision}:{REL}"], cwd=REPO, check=True, capture_output=True, text=True, encoding="utf-8")
    return result.stdout


def load_contract_functions(source: str, filename: str):
    tree = ast.parse(source, filename=filename)
    selected = []
    for node in tree.body:
        name = getattr(node, "name", None)
        assigned = {
            target.id for target in getattr(node, "targets", []) if isinstance(target, ast.Name)
        }
        if name in NAMES or "_DEVELOPMENT_MODE_FIELDS" in assigned:
            selected.append(node)
    module = ast.Module(body=selected, type_ignores=[])
    namespace = {"argparse": argparse, "re": re, "SessionMode": str}
    exec(compile(module, filename, "exec"), namespace)
    return namespace


RESOLVE_FIELDS = {
    "isolated_db": "dev_isolated_db",
    "plan_lab": "dev_plan_lab",
    "file_lab": "dev_file_lab",
    "device_lab": "dev_device_lab",
    "app_lab": "dev_app_lab",
    "app_execution_lab": "dev_app_execution_lab",
    "window_lab": "dev_window_lab",
    "knowledge_lab": "dev_knowledge_lab",
    "skill_lab": "dev_skill_lab",
    "automation_lab": "dev_automation_lab",
    "workflow_lab": "dev_workflow_lab",
    "workflow_manual_run_lab": "dev_workflow_manual_run",
    "automation_manual_run_lab": "dev_automation_manual_run",
    "automation_once_schedule_lab": "dev_automation_once_schedule",
    "automation_schedule_lab": "dev_automation_schedule",
    "automation_workflow_link_lab": "dev_automation_workflow_link",
    "workspace_execution_lab": "dev_workspace_execution_lab",
    "workspace_user_app_lab": "dev_workspace_user_app_lab",
    "persistent_app_workspace_lab": "dev_app_workspace_persistent",
    "personal_skill_lab": "dev_personal_skill_lab",
    "window_management_lab": "dev_window_management",
}


def run_case(ns, name: str, *, demo=False, size=None, flags=None):
    values = {field: False for field in ns["_DEVELOPMENT_MODE_FIELDS"]}
    values.update({"demo_shell": demo, "dev_window_size": size})
    if flags:
        values.update(flags)
    options = SimpleNamespace(**values)
    try:
        product_mode = ns["apply_startup_profile"](options)
        mode = ns["resolve_session_mode"](
            **{arg: getattr(options, attr) for arg, attr in RESOLVE_FIELDS.items()},
            product_mode=product_mode,
        )
        return {"case": name, "product_mode": product_mode, "session_mode": mode, "window_size": options.dev_window_size,
                "dev_isolated_db": options.dev_isolated_db, "dev_file_lab": options.dev_file_lab}
    except Exception as exc:
        return {"case": name, "exception": type(exc).__name__, "message": str(exc),
                "window_size": options.dev_window_size}


def main():
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "compare"
    if mode == "baseline":
        candidates = [("baseline", get_source(BASE_COMMIT), BASE_COMMIT)]
    elif mode == "candidate":
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, check=True, capture_output=True, text=True).stdout.strip()
        candidates = [("candidate", Path(REPO, REL).read_text(encoding="utf-8"), head)]
    else:
        candidates = [
            ("baseline", get_source(BASE_COMMIT), BASE_COMMIT),
            ("candidate", Path(REPO, REL).read_text(encoding="utf-8"), "working-tree"),
        ]
    expected = {
        "default": {"product_mode": True, "session_mode": "product", "window_size": None},
        "window_size_only": {"product_mode": True, "session_mode": "product", "window_size": (1366, 768)},
        "isolated_db_only_with_size": {"product_mode": False, "session_mode": "isolated_workspace", "window_size": (900, 650)},
        "explicit_isolated_file_lab": {"product_mode": False, "session_mode": "isolated_filelab", "window_size": (900, 650)},
        "explicit_demo_with_size": {"product_mode": False, "session_mode": "demo", "window_size": (900, 650)},
        "demo_and_real_lab_conflict": {"exception": "ValueError", "window_size": (900, 650)},
    }
    runs = []
    for label, source, revision in candidates:
        ns = load_contract_functions(source, f"{revision}:{REL}")
        observations = [
            run_case(ns, "default"),
            run_case(ns, "window_size_only", size=(1366, 768)),
            run_case(ns, "isolated_db_only_with_size", size=(900, 650), flags={"dev_isolated_db": True}),
            run_case(ns, "explicit_isolated_file_lab", size=(900, 650), flags={"dev_isolated_db": True, "dev_file_lab": True}),
            run_case(ns, "explicit_demo_with_size", demo=True, size=(900, 650)),
            run_case(ns, "demo_and_real_lab_conflict", demo=True, size=(900, 650), flags={"dev_isolated_db": True}),
        ]
        for item in observations:
            want = expected[item["case"]]
            item["contract_pass"] = all(item.get(k) == v for k, v in want.items())
        size_checks = []
        for raw, expected_value in (("1366x768", (1366, 768)), ("900x650", (900, 650))):
            parsed = ns["parse_window_size"](raw)
            size_checks.append({"input": raw, "parsed": parsed, "expected": expected_value, "pass": parsed == expected_value})
        try:
            ns["parse_window_size"]("639x480")
            size_checks.append({"input": "639x480", "expected_rejection": True, "pass": False})
        except argparse.ArgumentTypeError as exc:
            size_checks.append({"input": "639x480", "expected_rejection": True, "exception": type(exc).__name__, "pass": True})
        runs.append({"source": label, "revision": revision, "observations": observations, "window_size_parser": size_checks,
                     "all_contract_pass": all(row["contract_pass"] for row in observations) and all(row["pass"] for row in size_checks)})
    print(json.dumps({"probe": "DEF11 synthetic startup-profile contract probe", "mode": mode, "formal_app_started": False,
                      "database_opened": False, "qt_imported": False, "expected_contract": expected, "runs": runs},
                     ensure_ascii=False, indent=2, default=list))
    if mode == "candidate" and not runs[0]["all_contract_pass"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

