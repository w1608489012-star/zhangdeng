from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess


BASELINE = "3513ca33d6d90553ab151317a101dbf4a56f1697"
REPO = Path(__file__).resolve().parents[4]
OUTPUT = Path(__file__).resolve().parents[1] / "evidence" / "DEF13_RED_BASELINE.json"


def show(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{BASELINE}:{path}"],
        cwd=REPO, check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout


def section(text: str, start: str, end: str | None = None) -> str:
    left = text.find(start)
    if left < 0:
        return ""
    right = text.find(end, left + len(start)) if end else -1
    return text[left:right if right >= 0 else None]


def main() -> None:
    home = show("v2/app/qml/pages/HomePage.qml")
    settings = show("v2/app/qml/pages/SettingsPage.qml")
    all_features = show("v2/app/qml/pages/AllFeaturesPage.qml")
    pocket = section(home, 'objectName: "homePocketTools"', 'Item { Layout.row: 2; Layout.column: 2')
    run_card = section(home, 'objectName: "homeRunSummary"', 'objectName: "homeFavoritesCard"')
    recent_card = section(home, 'objectName: "homeRecentTasksCard"', 'objectName: "homeCoordinationSummaryCard"')
    skill_branch = section(all_features, 'if (name === "skills-catalog")', 'if (name === "task-history")')
    settings_rows = {}
    for title in ("常用入口", "历史与审计", "诊断与日志"):
        pos = settings.find(f'title: "{title}"')
        settings_rows[title] = settings[pos:settings.find("SettingsRow {", pos + 15) if pos >= 0 else pos]
    payload = {
        "baseline_commit": BASELINE,
        "red_observations": {
            "pocket_tools_route": "all" if 'root.navigate("all")' in pocket else "not_found",
            "run_summary_uses_task_summary": "root.taskSummaryText" in run_card,
            "recent_summary_uses_same_task_summary": "root.taskSummaryText" in recent_card,
            "same_summary_bound_twice": home.count("root.taskSummaryText") >= 2,
            "home_initial_history_refresh_hook": bool(re.search(r"refreshForWorkspace|workspaceHistory\.refresh", home)),
            "settings_status_rows": {
                key: {
                    "contains_not_connected_status": 'statusText: "尚未接入"' in value,
                    "excerpt": " ".join(value.split())[:400],
                }
                for key, value in settings_rows.items()
            },
            "skill_catalog_connected_checked": "bridgeConnectionState" in skill_branch and '"connected"' in skill_branch,
            "skill_catalog_demo_session_guard": 'sessionMode' in skill_branch or '"demo"' in skill_branch,
        },
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
