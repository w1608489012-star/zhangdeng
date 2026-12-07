from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "v2/app"))
from domain.ui_feature_commands import StableUiFeatureCommandProvider, _parse_feature_catalog  # noqa: E402
BASELINE = "4ee3dee9a9524366d18ae215c35046e531b4134a"
CATALOG = "v2/app/qml/pages/FeatureCatalog.js"
TARGETS = (
    "v2/app/qml/pages/FeatureCatalog.js",
    "v2/app/qml/pages/AllFeaturesPage.qml",
    "v2/app/domain/ui_feature_commands.py",
    "v2/app/domain/favorites.py",
)
GROUP = re.compile(
    r'\{\s*key:\s*"([^"]+)"\s*,\s*title:\s*"([^"]+)"'
    r'\s*,\s*subtitle:\s*"(?:\\.|[^"\\])*"\s*,\s*items:\s*\[',
    re.MULTILINE,
)
ITEM = re.compile(r"\{([^{}]*)\}", re.DOTALL)
FIELD = re.compile(r'([A-Za-z][A-Za-z0-9_]*):\s*("(?:\\.|[^"\\])*"|true|false|null|-?\d+)')

SERVICE_FACTS = {
    "session": "shell.sessionMode",
    "commands": "commandNav.enabled + catalogNotice",
    "workspace": "workspaceCore.enabled + managementUnresolved + stale",
    "clipboard": "clipboardReader.enabled（读取仍需用户点击）",
    "favorites": "favoritesStore.statusCode",
    "plan": "planPreview.enabled + lifecycle",
    "file-rename-preview": "fileRenamePreview.enabled + lifecycle；本目录仍强制锁定",
    "file-history": "fileTaskHistory.enabled + status（仅识别精确状态文本；未知文本 fail-closed）",
    "file-search": "fileSearch.enabled + lifecycle + selectedSearchAuthorized",
    "device": "shell.deviceEnabled + deviceState",
    "device-history": "shell.deviceHistoryEnabled + Loading + DataFresh",
    "device-report": "deviceCore04.enabled + state",
    "windows": "windowSwitchLab.enabled；原生状态仍待验收",
    "apps": "appCatalog / workspaceUserApplication / applicationDirectLaunch / appLaunchPreview / appExecution.enabled + 未决事实",
    "app-registration": "workspaceUserApplication.enabled + unresolved",
    "skills-catalog": "skillCatalog.connected",
    "task-history": "scenarioInsight.enabled + lastError",
    "knowledge": "personalKnowledge.enabled + state + unresolved",
    "knowledge-index": "personalKnowledge.enabled + indexStatus.state/bodyAuthorized + indexEnabled + unresolved",
    "skills": "personalSkills.enabled + state + unresolved",
    "automation": "automationRules.enabled + unresolved",
    "workflow": "workflowCenter.enabled + unresolved + executionUnresolved",
    "coordination": "scenarioInsight.enabled + lastError",
    "preferences": "preferences.statusCode",
    "shortcuts": "preferences.shortcutStatusCode",
}


def git_bytes(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def parse_catalog(source: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for group in GROUP.finditer(source):
        end = source.find("]", group.end())
        if end < 0:
            raise RuntimeError("catalog group array is incomplete")
        for match in ITEM.finditer(source, group.end(), end):
            row: dict[str, object] = {}
            for key, literal in FIELD.findall(match.group(1)):
                if literal.startswith('"'):
                    row[key] = json.loads(literal)
                elif literal == "true":
                    row[key] = True
                elif literal == "false":
                    row[key] = False
                elif literal == "null":
                    row[key] = None
                else:
                    row[key] = int(literal)
            row["group_key"] = group.group(1)
            row["group_title"] = group.group(2)
            rows.append(row)
    return rows


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


current_text = (ROOT / CATALOG).read_text(encoding="utf-8")
old_text = git_bytes("show", f"{BASELINE}:{CATALOG}").decode("utf-8")
qml_text = (ROOT / "v2/app/qml/pages/AllFeaturesPage.qml").read_text(encoding="utf-8")
service_function = qml_text.split("function serviceStateFor(feature)", 1)[1].split(
    "function featureState(feature)", 1,
)[0]
old_rows = parse_catalog(old_text)
new_rows = parse_catalog(current_text)
parsed_rows = _parse_feature_catalog()
commands = tuple(StableUiFeatureCommandProvider().commands())
if len(parsed_rows) != 43 or len(commands) != 43:
    raise SystemExit("production catalog parser or route command provider did not return 43 entries")
if len({command.command_id for command in commands}) != 43:
    raise SystemExit("duplicate command IDs")
old_by_id = {str(row["id"]): row for row in old_rows}
new_by_id = {str(row["id"]): row for row in new_rows}
if len(old_rows) != 43 or len(new_rows) != 43 or set(old_by_id) != set(new_by_id):
    raise SystemExit("stable UI ID contract changed")

unchanged_identity_fields = ("label", "kind", "route", "section", "settingsCategory")
identity_differences = []
matrix = []
for identifier, row in new_by_id.items():
    old = old_by_id[identifier]
    if "partial" in row:
        raise SystemExit(f"legacy hardcoded partial field remains for {identifier}")
    for field in unchanged_identity_fields:
        if old.get(field, "") != row.get(field, ""):
            identity_differences.append((identifier, field, old.get(field), row.get(field)))
    if not isinstance(old.get("partial"), bool):
        raise SystemExit(f"missing historical partial contract for {identifier}")
    expected_purpose = "detail" if old["partial"] else "navigation"
    if row.get("commandPurpose") != expected_purpose:
        raise SystemExit(f"command purpose changed for {identifier}")
    capability = str(row.get("capability", ""))
    availability = str(row.get("availability", ""))
    if capability not in SERVICE_FACTS:
        raise SystemExit(f"no service mapping documented for {identifier}: {capability}")
    if f'name === "{capability}"' not in service_function:
        raise SystemExit(f"no live QML service-state branch for {identifier}: {capability}")
    rule = (
        "navigation-only; no business operation"
        if availability == "not_wired" else
        "locked pending security review"
        if availability == "review_pending" else
        "service fact first; errors/disconnect/authorization/unknown override baseline"
    )
    matrix.append({
        "stable_id": identifier,
        "group": row["group_title"],
        "feature": row["label"],
        "kind": row["kind"],
        "route": row["route"],
        "section": row.get("section", ""),
        "historical_partial": old["partial"],
        "historical_capability": old.get("capability", ""),
        "availability_baseline": availability,
        "command_purpose": row["commandPurpose"],
        "capability": capability,
        "service_fact": SERVICE_FACTS[capability],
        "status_rule": rule,
        "detail": row["detail"],
    })
if identity_differences:
    raise SystemExit(f"stable route/label identity drift: {identity_differences}")

matrix.sort(key=lambda row: str(row["stable_id"]))
write_csv(Path(__file__).with_name("status_mapping_43.csv"), matrix, list(matrix[0]))

runtime_file = Path(__file__).with_name("runtime_probe_results.txt")
runtime_rows: dict[str, dict[str, str]] = {}
profile = ""
if runtime_file.exists():
    for line in runtime_file.read_text(encoding="utf-8").splitlines():
        profile_match = re.match(r"=== profile=([^ ]+) ", line)
        if profile_match:
            profile = profile_match.group(1)
            continue
        matrix_match = re.match(r"PROBE MATRIX (\S+) ([^|]+) \| ([^|]+) \| (.*)$", line)
        if matrix_match and profile:
            identifier = matrix_match.group(1)
            runtime_rows.setdefault(identifier, {})[profile] = (
                matrix_match.group(2).strip() + " | " + matrix_match.group(3).strip()
            )
if runtime_file.exists():
    profiles = ("nominal", "service_failures", "mixed_connectivity")
    if len(runtime_rows) != 43 or any(
            sum(profile_name in row for row in runtime_rows.values()) != 43
            for profile_name in profiles):
        raise SystemExit("runtime state matrix is incomplete")
    runtime_matrix = [{"stable_id": identifier, **{
        profile_name: runtime_rows[identifier][profile_name] for profile_name in profiles
    }} for identifier in sorted(runtime_rows)]
    write_csv(Path(__file__).with_name("runtime_status_43x3.csv"), runtime_matrix,
              ["stable_id", *profiles])

scopes = json.loads((ROOT / "v2/tools/test_scopes.json").read_text(encoding="utf-8"))
pins = []
for scope_name, scope in scopes["scopes"].items():
    for path, expected in scope.get("source_sha256", {}).items():
        if path not in TARGETS:
            continue
        base = git_bytes("show", f"{BASELINE}:{path}")
        current = (ROOT / path).read_bytes()
        base_hash = sha(base)
        current_hash = sha(current)
        pins.append({
            "scope": scope_name,
            "execution": scope.get("execution", ""),
            "path": path,
            "pinned_sha256": expected,
            "baseline_sha256": base_hash,
            "candidate_sha256": current_hash,
            "baseline_already_mismatched": base_hash != expected,
            "candidate_mismatch": current_hash != expected,
        })
write_csv(Path(__file__).with_name("pin_impact.csv"), pins, list(pins[0]) if pins else ["scope"])

print(f"baseline={BASELINE}")
print(f"historical_rows={len(old_rows)} historical_partial_true={sum(bool(r['partial']) for r in old_rows)} historical_partial_false={sum(not bool(r['partial']) for r in old_rows)}")
print(f"candidate_rows={len(new_rows)} stable_identity_fields=PASS")
print(f"production_parser_rows={len(parsed_rows)} route_commands={len(commands)} command_ids_unique=PASS")
capability_changes = [
    (identifier, str(old_by_id[identifier].get("capability", "")),
     str(new_by_id[identifier].get("capability", "")))
    for identifier in sorted(new_by_id)
    if old_by_id[identifier].get("capability", "") != new_by_id[identifier].get("capability", "")
]
print(f"capability_mapping_changes={len(capability_changes)}")
for identifier, before, after in capability_changes:
    print(f"CAPABILITY {identifier}: {before or '(none)'} -> {after}")
print("availability_counts=" + json.dumps({k: sum(r["availability"] == k for r in new_rows) for k in sorted({str(r["availability"]) for r in new_rows})}, ensure_ascii=False, sort_keys=True))
print("command_purpose_counts=" + json.dumps({k: sum(r["commandPurpose"] == k for r in new_rows) for k in ("navigation", "detail")}, ensure_ascii=False))
print(f"pin_references={len(pins)} unique_files={len({p['path'] for p in pins})} baseline_already_mismatched={sum(bool(p['baseline_already_mismatched']) for p in pins)} candidate_mismatches={sum(bool(p['candidate_mismatch']) for p in pins)}")
for path in TARGETS:
    base_hash = sha(git_bytes("show", f"{BASELINE}:{path}"))
    current_hash = sha((ROOT / path).read_bytes())
    print(f"SOURCE {path} baseline={base_hash} candidate={current_hash}")
print(f"runner_canonical={scopes['runner_sha256_canonical']}")
print(f"approved_nodes_manifest={scopes['approved_nodes_sha256']}")
