"""Build auditable impact and capture indexes for FINAL-BATCH05 FULL-FIX01.

This utility only reads Git/source manifests and existing evidence, then writes
CSV/JSON documentation artifacts. It does not launch the application or tests.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
CONSTRUCTION = ROOT / "v2" / "construction"
EVIDENCE = CONSTRUCTION / "full_fix01_evidence"
MIGRATION_MD = CONSTRUCTION / "V016_IMPLEMENT02_PAGE_MIGRATION_MATRIX.md"
STABLE_CSV = CONSTRUCTION / "V016_IMPLEMENT02_STABLE_ID_MATRIX.csv"
SCOPES_JSON = ROOT / "v2" / "tools" / "test_scopes.json"
BASELINE_ARCHIVE = EVIDENCE / "baseline_full_review01"
ZIP_OUTPUT = Path(r"D:\codex\handoff\FINAL_BATCH05_LAYOUT_REDESIGN_FULL_FIX01.zip")
BASELINE = "d209f042cf39841207a7df66f5f2f360b5e6f1af"
CHANGED = [
    "v2/app/qml/components/SectionCard.qml",
    "v2/app/qml/pages/AppsPage.qml",
    "v2/app/qml/pages/AutomationPage.qml",
    "v2/app/qml/pages/ClipboardPage.qml",
    "v2/app/qml/pages/CoordinationPage.qml",
    "v2/app/qml/pages/DeviceHealthPanel.qml",
    "v2/app/qml/pages/DeviceTrendsPanel.qml",
    "v2/app/qml/pages/FavoritesPage.qml",
    "v2/app/qml/pages/PersonalKnowledgePage.qml",
    "v2/app/qml/pages/PersonalSkillsPage.qml",
    "v2/app/qml/pages/SkillsCatalogPage.qml",
    "v2/app/qml/pages/WindowSwitchPage.qml",
]
SELECTED_PROBES = [
    ("none-final", "PASS_EVIDENCE"),
    ("knowledge-final", "PASS_EVIDENCE"),
    ("skills-final", "PASS_EVIDENCE"),
    ("device-final4", "PASS_EVIDENCE"),
    ("apps-final2", "PASS_EVIDENCE"),
    ("p2-pages", "PASS_EVIDENCE"),
    ("apps", "RED_BEFORE_FR07_MIN_WIDTH_FIX"),
]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def qml_files(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[A-Za-z0-9_]+\.qml", text)))


def csv_write(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_page_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in MIGRATION_MD.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        cells = [cell.strip().replace("`", "") for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 7:
            rows.append({
                "page_no": cells[0],
                "responsibility": cells[1],
                "formal_surface": cells[2],
                "stable_ids": cells[3],
                "design01_prototype": cells[4],
                "current_layout_status": cells[5],
                "implementation_note": cells[6],
            })
    return rows


def section_card_callers() -> list[str]:
    callers: list[str] = []
    for path in sorted((ROOT / "v2" / "app" / "qml" / "pages").glob("*.qml")):
        if re.search(r"\bSectionCard\s*\{", path.read_text(encoding="utf-8")):
            callers.append(path.name)
    return callers


def impact_for_surface(surface: str, callers: set[str]) -> tuple[str, str, str]:
    files = qml_files(surface)
    direct = [name for name in files if f"v2/app/qml/pages/{name}" in CHANGED]
    sectioned = [name for name in files if name in callers]
    if direct:
        return "DIRECT_QML_SOURCE", ";".join(direct), ";".join(sectioned)
    if sectioned:
        return "SHARED_SECTIONCARD_CALLSITE", "", ";".join(sectioned)
    return "NO_DIRECT_SOURCE_CHANGE", "", ""


def build_capture_index() -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for folder, evidence_class in SELECTED_PROBES:
        path = EVIDENCE / folder / ("probe-apps.json" if folder.startswith("apps") else
                                    "probe-device.json" if folder.startswith("device") else
                                    "probe-knowledge.json" if folder.startswith("knowledge") else
                                    "probe-skills.json" if folder.startswith("skills") else
                                    "probe-none.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        for capture in data.get("captures", []):
            filename = capture.get("file")
            if not filename or not (EVIDENCE / folder / filename).is_file():
                continue
            size = capture.get("size_observed_logical") or [None, None]
            records.append({
                "evidence_class": evidence_class,
                "set": folder,
                "capture_id": capture.get("id", ""),
                "route": capture.get("route_observed", ""),
                "logical_width": size[0],
                "logical_height": size[1],
                "theme": capture.get("theme", ""),
                "density": capture.get("density", ""),
                "lab_mode": capture.get("lab_mode", ""),
                "window_active": capture.get("window_active", ""),
                "image_pixels": "x".join(str(value) for value in (capture.get("image_pixels") or [])),
                "image_dpr": capture.get("image_device_pixel_ratio", ""),
                "file": f"v2/construction/full_fix01_evidence/{folder}/{filename}",
                "sha256": sha256(EVIDENCE / folder / filename),
                "evidence_limit": capture.get("capture", ""),
            })
    return records


def object_names(text: str) -> set[str]:
    names: set[str] = set()
    for match in re.finditer(r"\bobjectName\s*:\s*(['\"])(.*?)\1", text):
        names.add(match.group(2))
    return names


def main() -> None:
    head = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    parent = git("rev-parse", "HEAD^")
    app_tree = git("rev-parse", "HEAD:v2/app")
    changed = git("diff", "--name-only", BASELINE, head).splitlines()
    if changed != CHANGED:
        raise SystemExit(f"unexpected_changed_file_list:{changed!r}")

    callers = set(section_card_callers())
    page_rows = load_page_rows()
    if len(page_rows) != 26:
        raise SystemExit(f"expected_26_page_rows_got_{len(page_rows)}")
    page_out: list[dict[str, object]] = []
    for row in page_rows:
        impact, direct, shared = impact_for_surface(row["formal_surface"], callers)
        page_out.append({
            **row,
            "full_fix01_impact": impact,
            "direct_changed_page_files": direct,
            "sectioncard_callsite_files": shared,
            "fresh_full_page_acceptance": "NOT_CLAIMED",
        })
    csv_write(CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_26_PAGE_IMPACT.csv", page_out,
              list(page_out[0].keys()))

    with STABLE_CSV.open("r", encoding="utf-8-sig", newline="") as stream:
        stable_rows = list(csv.DictReader(stream))
    if len(stable_rows) != 43:
        raise SystemExit(f"expected_43_stable_rows_got_{len(stable_rows)}")
    stable_out: list[dict[str, object]] = []
    for row in stable_rows:
        impact, direct, shared = impact_for_surface(row["formal_surface"], callers)
        stable_out.append({
            **row,
            "full_fix01_impact": impact,
            "direct_changed_page_files": direct,
            "sectioncard_callsite_files": shared,
            "fresh_route_or_entry_acceptance": "NOT_CLAIMED",
        })
    csv_write(CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_43_ENTRY_IMPACT.csv", stable_out,
              list(stable_out[0].keys()))

    scopes = json.loads(SCOPES_JSON.read_text(encoding="utf-8"))
    approved = {name: value for name, value in scopes["scopes"].items()
                if value.get("execution") == "approved"}
    static_only = {name: value for name, value in scopes["scopes"].items()
                   if value.get("execution") == "static_only"}
    pin_consumers: list[dict[str, object]] = []
    for name, value in approved.items():
        pinned = value.get("source_sha256", {})
        consumed = [file for file in CHANGED if file in pinned]
        if consumed:
            pin_consumers.append({"scope": name, "nodes": value.get("expected_node_count"),
                                  "files": consumed})
    pin_nodes = sum(int(item["nodes"]) for item in pin_consumers)
    scope_mismatches: list[dict[str, object]] = []
    for name, value in approved.items():
        mismatched: list[str] = []
        for file, expected in value.get("source_sha256", {}).items():
            if file.startswith("@v09/") or file == "v2/tools/test_runner.py":
                continue
            local = ROOT / file
            if local.is_file() and sha256(local) != expected:
                mismatched.append(file)
        if mismatched:
            scope_mismatches.append({"scope": name, "nodes": value.get("expected_node_count"),
                                     "files": mismatched})

    file_records = [{"path": file, "sha256": sha256(ROOT / file)} for file in CHANGED]
    object_name_delta: list[dict[str, object]] = []
    for file in CHANGED:
        baseline_text = subprocess.check_output(
            ["git", "show", f"{BASELINE}:{file}"], cwd=ROOT, text=True, encoding="utf-8")
        current_text = (ROOT / file).read_text(encoding="utf-8")
        before_names = object_names(baseline_text)
        after_names = object_names(current_text)
        object_name_delta.append({"file": file,
                                  "removed_literal_object_names": sorted(before_names - after_names),
                                  "added_literal_object_names": sorted(after_names - before_names)})

    git_diff = subprocess.check_output(
        ["git", "diff", "--unified=0", "--binary", BASELINE, head, "--", "v2/app/qml"], cwd=ROOT)
    (CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SOURCE.diff").write_bytes(git_diff)

    runtime_environments: list[dict[str, object]] = []
    for folder, _ in SELECTED_PROBES:
        probe_name = ("probe-apps.json" if folder.startswith("apps") else
                      "probe-device.json" if folder.startswith("device") else
                      "probe-knowledge.json" if folder.startswith("knowledge") else
                      "probe-skills.json" if folder.startswith("skills") else "probe-none.json")
        probe = json.loads((EVIDENCE / folder / probe_name).read_text(encoding="utf-8"))
        environment = next((item.get("environment") for item in reversed(probe.get("captures", []))
                            if item.get("environment")), None)
        if environment and environment not in runtime_environments:
            runtime_environments.append(environment)
    protected_paths = [
        "v2/app/main.py", "v2/app/evidence/knowledge_core02_test_safety.py",
        "v2/tools/approved_nodes.json", "v2/tools/test_runner.py",
        "src/super_brain",
    ]
    protected_changes: dict[str, list[str]] = {}
    for path in protected_paths:
        changed_paths = git("diff", "--name-only", BASELINE, head, "--", path).splitlines()
        protected_changes[path] = changed_paths

    manifest = {
        "task": "FINAL-BATCH05-LAYOUT-REDESIGN-FULL-FIX01",
        "candidate": {"branch": git("branch", "--show-current"), "commit": head,
                      "tree": tree, "parent": parent, "app_tree": app_tree,
                      "base": BASELINE},
        "changed_product_files": file_records,
        "changed_file_count": len(file_records),
        "diff_check": git("diff", "--check", BASELINE, head) == "",
        "protected_area_diff_paths": protected_changes,
        "literal_object_name_delta": object_name_delta,
        "runtime_environment": runtime_environments,
        "formal_test_and_pin_policy": "No formal test source, test_scopes.json, approved_nodes.json, runner, safety plugin, Python backend, SQL, V1 or main.py changed; EE01 not run.",
        "test_scope_inventory": {
            "approved_ranges": len(approved),
            "approved_nodes": sum(int(item.get("expected_node_count", 0)) for item in approved.values()),
            "static_only_ranges_locked": len(static_only),
            "pin_consumer_ranges": len(pin_consumers),
            "pin_consumer_nodes_not_run": pin_nodes,
            "pin_consumers": pin_consumers,
            "currently_mismatched_local_pin_ranges_excluding_runner_canonical_and_v09": len(scope_mismatches),
            "currently_mismatched_local_pin_nodes_excluding_runner_canonical_and_v09": sum(int(item["nodes"]) for item in scope_mismatches),
            "mismatched_pin_ranges": scope_mismatches,
            "external_v09_pins": "11 external source pins remain unverified; not accessed or recalibrated.",
        },
        "sectioncard_callers": sorted(callers),
        "sectioncard_caller_count": len(callers),
        "evidence_counts": {
            "all_preserved_raw_files": sum(1 for path in EVIDENCE.rglob("*") if path.is_file()),
            "all_preserved_pngs": sum(1 for path in EVIDENCE.rglob("*") if path.is_file() and path.suffix.lower() == ".png"),
            "all_preserved_json": sum(1 for path in EVIDENCE.rglob("*") if path.is_file() and path.suffix.lower() == ".json"),
            "indexed_current_or_red_screenshots": len(build_capture_index()),
            "indexed_final_screenshots": sum(1 for row in build_capture_index() if row["evidence_class"] == "PASS_EVIDENCE"),
        },
    }
    (CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SOURCE_AND_TEST_IMPACT.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_CAPTURE_INDEX.csv").parent.mkdir(parents=True, exist_ok=True)
    captures = build_capture_index()
    csv_write(CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_CAPTURE_INDEX.csv", captures,
              list(captures[0].keys()))
    (CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SECTIONCARD_CALLERS.json").write_text(
        json.dumps({"count": len(callers), "files": sorted(callers)}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")

    baseline_manifest_path = BASELINE_ARCHIVE / "SHA256SUMS.txt"
    baseline_checks: list[dict[str, object]] = []
    for line in baseline_manifest_path.read_text(encoding="utf-8").splitlines():
        expected, relative = line.split(None, 1)
        relative = relative.strip()
        candidate = BASELINE_ARCHIVE / relative
        actual = sha256(candidate) if candidate.is_file() else None
        baseline_checks.append({"file": relative, "expected_sha256": expected,
                                "actual_sha256": actual,
                                "result": "MATCH" if actual == expected else "MISSING_OR_MISMATCH"})
    baseline_integrity = {
        "archive": "copied from D:/codex/handoff/final-batch05-layout-redesign-full-review01",
        "manifest_entries": len(baseline_checks),
        "matched": sum(1 for item in baseline_checks if item["result"] == "MATCH"),
        "failed": sum(1 for item in baseline_checks if item["result"] != "MATCH"),
        "entries": baseline_checks,
    }
    (BASELINE_ARCHIVE / "integrity_verification.json").write_text(
        json.dumps(baseline_integrity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if baseline_integrity["failed"]:
        raise SystemExit("baseline_archive_integrity_failed")

    manifest_path = CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SOURCE_AND_TEST_IMPACT.json"
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    preserved_files = [path for path in EVIDENCE.rglob("*") if path.is_file()]
    manifest_data["evidence_counts"].update({
        "all_preserved_raw_files": len(preserved_files),
        "all_preserved_pngs": sum(1 for path in preserved_files if path.suffix.lower() == ".png"),
        "all_preserved_json": sum(1 for path in preserved_files if path.suffix.lower() == ".json"),
    })
    manifest_path.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")

    package_files = [
        CONSTRUCTION / "FINAL_BATCH05_LAYOUT_REDESIGN_FULL_FIX01_REPORT.md",
        CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_26_PAGE_IMPACT.csv",
        CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_43_ENTRY_IMPACT.csv",
        CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_CAPTURE_INDEX.csv",
        CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SOURCE_AND_TEST_IMPACT.json",
        CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SECTIONCARD_CALLERS.json",
        CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SOURCE.diff",
        CONSTRUCTION / "tools" / "capture_full_fix01_windows.py",
        CONSTRUCTION / "tools" / "build_full_fix01_deliverables.py",
    ]
    package_files.extend(path for path in EVIDENCE.rglob("*") if path.is_file())
    package_files = sorted(set(package_files))
    checksum_file = CONSTRUCTION / "FINAL_BATCH05_FULL_FIX01_SHA256SUMS.txt"
    checksum_lines = [f"{sha256(path)}  {path.relative_to(ROOT).as_posix()}" for path in package_files]
    checksum_file.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    expected_previous_zip_sha = "f03fbc61f7d170d4b4da425fe1e087f943e24732a2ded1acd6ffeb0579f9c20e"
    if ZIP_OUTPUT.exists() and sha256(ZIP_OUTPUT) != expected_previous_zip_sha:
        raise SystemExit(f"zip_exists_with_unexpected_identity_preserved:{ZIP_OUTPUT}")
    zip_tmp = ZIP_OUTPUT.with_name("FINAL_BATCH05_LAYOUT_REDESIGN_FULL_FIX01.rebuild.tmp.zip")
    if zip_tmp.exists():
        raise SystemExit(f"temporary_zip_exists_preserved:{zip_tmp}")
    with zipfile.ZipFile(zip_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in package_files + [checksum_file]:
            archive.write(path, f"FINAL_BATCH05_LAYOUT_REDESIGN_FULL_FIX01/{path.relative_to(ROOT).as_posix()}")
    os.replace(zip_tmp, ZIP_OUTPUT)

    print(json.dumps({
        "commit": head, "tree": tree, "parent": parent, "app_tree": app_tree,
        "changed_files": len(file_records), "pages": len(page_out), "stable_ids": len(stable_out),
        "pin_consumer_ranges": len(pin_consumers), "pin_consumer_nodes": pin_nodes,
        "mismatch_ranges": len(scope_mismatches),
        "mismatch_nodes": sum(int(item["nodes"]) for item in scope_mismatches),
        "capture_rows": len(captures), "sectioncard_callers": len(callers),
        "baseline_sha256_manifest_entries": len(baseline_checks),
        "baseline_sha256_failures": baseline_integrity["failed"],
        "packaged_files": len(package_files) + 1,
        "zip_path": str(ZIP_OUTPUT),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
