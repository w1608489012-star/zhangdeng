from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "logical_green_candidate01.json": {
        "profile gate rejects unresolved state",
        "profile gate permits clear profile",
        "profile gate covers planning, ticket, execution and claim",
        "profile block survives actual interpreter restart",
        "writer probe negative self-test",
        "short transaction allows concurrent revocation writer",
        "transaction guard released before filesystem body",
        "grant revocation commits during blocked I/O and stops next step",
        "real revoke commits before notifying and cancels active plan",
        "failed revoke emits no cancellation notification",
        "recovery snapshot detects ledger changes",
        "all eight recovery classifications are covered",
        "review evidence is one-shot and requires explicit user confirmation",
        "maintain-block appends reviewer audit without resolving plan",
        "reviewer accepts only observed no-effect facts and settles transactionally",
        "full integrity check positive",
        "integrity check rejects additional diagnostics",
        "real synthetic sidecar initializes with WAL and full integrity check",
        "negative WAL log_frames fails closed",
        "negative WAL checkpointed_frames fails closed",
        "latched idle bridge permits app exit and reports lock",
        "deadline recorded once without retry",
        "monotonic deadline accepts pre-deadline and rejects expired work",
        "unconfirmed temp cleanup cannot become failed_no_effect",
    },
    "latch_green_candidate01.json": {
        "simulated native close failure latches without retry or false release",
        "process latch survives executor reconstruction",
    },
    "native_green_candidate01.json": {
        "native root identity and volume free-space probe",
        "native single-component relative root identity verification",
        "native synthetic root, ancestor and source-file replacement are rejected",
        "destination-space threshold and query failure fail closed",
        "native synthetic same-volume move preserves identity and bytes",
    },
}


def require(name: str, condition: bool, details: object) -> dict[str, object]:
    return {"check": name, "result": "PASS" if condition else "FAIL", "details": details}


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    results: list[dict[str, object]] = []
    parsed: dict[str, dict[str, dict[str, object]]] = {}
    for filename, required_checks in EXPECTED.items():
        path = ROOT / filename
        try:
            payload = load_json(path)
            entries = payload["results"]
            names = [entry["check"] for entry in entries]
            unique = len(names) == len(set(names))
            by_name = {entry["check"]: entry for entry in entries}
            parsed[filename] = by_name
            complete = required_checks.issubset(by_name)
            allowed_status = {"PASS", "ENV-BLOCKED"}
            clean = all(entry.get("result") in allowed_status for entry in entries)
            if filename == "native_green_candidate01.json":
                blocked_names = {name for name, entry in by_name.items()
                                 if entry.get("result") == "ENV-BLOCKED"}
                clean = clean and blocked_names == {
                    "native synthetic same-volume move preserves identity and bytes"
                }
                clean = clean and all(
                    entry.get("result") == "PASS"
                    for name, entry in by_name.items()
                    if name != "native synthetic same-volume move preserves identity and bytes"
                )
            else:
                clean = clean and all(entry.get("result") == "PASS" for entry in entries)
            results.append(require(f"{filename}: complete, unique and no FAIL/ERROR",
                                   unique and complete and clean and bool(entries),
                                   {"rows": len(entries), "unique": unique, "complete": complete,
                                    "status_counts": {status: sum(e.get("result") == status for e in entries)
                                                      for status in sorted(allowed_status)}}))
        except Exception as exc:
            parsed[filename] = {}
            results.append(require(f"{filename}: parse and shape", False,
                                   {"exception": type(exc).__name__, "message": str(exc)}))

    native = parsed.get("native_green_candidate01.json", {})
    blocked = native.get("native synthetic same-volume move preserves identity and bytes", {})
    try:
        details = json.loads(str(blocked["details"]))
    except Exception:
        details = {}
    results.append(require("same-volume API limitation is an explicit bounded ENV-BLOCKED",
                           blocked.get("result") == "ENV-BLOCKED"
                           and details.get("ntstatus") == 0xC0000008
                           and details.get("winerror") == 6
                           and details.get("source_still_exists") is True
                           and details.get("target_exists") is False
                           and details.get("handle_diagnostics", {}).get("target_handle_matches_root_field") is True,
                           details))

    for json_name in EXPECTED:
        log_path = ROOT / json_name.replace(".json", ".log")
        try:
            log_payload = load_json(log_path)
            same = log_payload == load_json(ROOT / json_name)
        except Exception as exc:
            same = False
            detail = {"exception": type(exc).__name__, "message": str(exc)}
        else:
            detail = {"json_log_match": same}
        results.append(require(f"{json_name}: raw log matches machine record", same, detail))

    red_path = Path(r"D:\codex\handoff\final-batch05-file-organization-execution-central-audit01\evidence\ca01_google_independent_audit_proofs.json")
    try:
        red = load_json(red_path)
        raw_red = (red["proof1_profile_not_blocked_by_prior_unknown"]["new_plan_executed_past_unresolved_unknown"]
                   and red["proof2_instance_latch_bypass_same_process"]["bypass_proven"]
                   and red["proof3_sqlite_tx_held_across_file_io_blocks_revoke"]["revoke_blocked_for_io_duration"])
    except Exception as exc:
        raw_red = False
        red_detail = {"path": str(red_path), "exception": type(exc).__name__, "message": str(exc)}
    else:
        red_detail = {"path": str(red_path), "proofs": ["profile bypass", "instance latch bypass",
                                                        "revoke blocked by I/O"], "all_proven": raw_red}
    results.append(require("preserved independent original RED proof", raw_red, red_detail))

    source_red_path = ROOT / "logical_green_v7.log"
    try:
        source_red = source_red_path.read_text(encoding="utf-8")
        target_only_position = source_red.find("recovery outcome target_only:")
        target_only_excerpt = (source_red[target_only_position:target_only_position + 800]
                               if target_only_position >= 0 else "")
        target_only_red = ('"expected": "observed_target_only"' in target_only_excerpt
                           and '"actual": "ambiguous"' in target_only_excerpt)
    except Exception:
        target_only_red = False
    results.append(require("target-only classifier RED retained", target_only_red,
                           {"path": str(source_red_path), "actual_mismatch_preserved": target_only_red}))

    failed = [entry for entry in results if entry["result"] != "PASS"]
    output = {"gate": "central_fix01_evidence_gate", "checks": results,
              "pass_count": len(results) - len(failed), "fail_count": len(failed)}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
