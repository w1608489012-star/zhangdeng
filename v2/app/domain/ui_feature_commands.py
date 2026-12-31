"""Expose the reviewed 43-entry QML feature catalog to V1 quick search.

This reads only the bundled static FeatureCatalog.js resource. It never
evaluates JavaScript, loads user files, or creates business commands.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
import re

from super_brain.quick_commands import QuickCommand


FEATURE_CATALOG = Path(__file__).resolve().parents[1] / "qml" / "pages" / "FeatureCatalog.js"
EXPECTED_UI_IDS = frozenset({
    "home", "navigation", "quick-commands", "quick-control",
    "workspace-clipboard", "workspace-clipboard-text", "workspace-favorite-add",
    "workspace-favorites", "workspace-launch-preview", "file-rename-preview",
    "file-task-details", "files", "device-profile", "device-trends", "diagnostics",
    "health-question-confirmation", "health-records", "running-windows",
    "running-windows-workspaces", "skills-apps-tasks", "skills-apps-tasks-apps",
    "skills-apps-tasks-skills", "skills-apps-tasks-tasks", "personal-knowledge",
    "personal-knowledge-index", "personal-skill-editor",
    "personal-skill-invocation-preview", "personal-skills", "automation-rule-editor",
    "automation-rules", "automation-rules-activity", "automation-rules-runs",
    "automation-workspace-plan", "workflow", "workflow-approval-preview",
    "workflow-editor", "coordination", "insights", "proactive-coordination",
    "scenario-editor", "scenarios", "settings", "settings-shortcut-editor",
})
ALLOWED_ROUTES = frozenset({
    "home", "all", "commands", "quick-control", "workspace", "clipboard",
    "favorites", "files", "device", "running-windows", "apps", "skills-catalog",
    "personal-knowledge", "personal-skills", "automation", "workflow-center",
    "coordination", "settings",
})
ALLOWED_SECTIONS = {
    "favorites": frozenset({"add", "list"}),
    "automation": frozenset({"editor", "rules", "activity", "runs", "plan"}),
    "workflow-center": frozenset({"workflows", "preview", "editor"}),
    "coordination": frozenset({"tasks", "task-history", "insights", "proactive", "scenario-editor", "scenarios"}),
}
FIELD_PATTERN = re.compile(
    r'([A-Za-z][A-Za-z0-9_]*):\s*("(?:\\.|[^"\\])*"|true|false|null|-?\d+)'
)
GROUP_PATTERN = re.compile(
    r'\{\s*key:\s*"([^"]+)"\s*,\s*title:\s*"([^"]+)"'
    r'\s*,\s*subtitle:\s*"(?:\\.|[^"\\])*"\s*,\s*items:\s*\[',
    re.MULTILINE,
)
ITEM_PATTERN = re.compile(r"\{([^{}]*)\}", re.DOTALL)
ALLOWED_AVAILABILITY = frozenset({
    "full", "conditional", "authorization", "review_pending", "unverified", "not_wired",
})
ALLOWED_COMMAND_PURPOSES = frozenset({"navigation", "detail"})


@lru_cache(maxsize=1)
def _parse_feature_catalog() -> tuple[dict[str, object], ...]:
    try:
        source = FEATURE_CATALOG.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise RuntimeError("稳定功能目录无法安全读取") from None

    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for group_match in GROUP_PATTERN.finditer(source):
        group_title = group_match.group(2)
        end = source.find("]", group_match.end())
        if end < 0:
            raise RuntimeError("稳定功能目录结构不完整")
        for item_match in ITEM_PATTERN.finditer(source, group_match.end(), end):
            item: dict[str, object] = {}
            for key, literal in FIELD_PATTERN.findall(item_match.group(1)):
                if literal.startswith('"'):
                    item[key] = json.loads(literal)
                elif literal == "true":
                    item[key] = True
                elif literal == "false":
                    item[key] = False
                elif literal == "null":
                    item[key] = None
                else:
                    item[key] = int(literal)
            identifier = item.get("id")
            label = item.get("label")
            route = item.get("route")
            section = item.get("section", "")
            settings_category = item.get("settingsCategory", "")
            detail = item.get("detail")
            if (not isinstance(identifier, str) or identifier in seen
                    or not isinstance(label, str) or not label or len(label) > 96
                    or not isinstance(route, str) or route not in ALLOWED_ROUTES
                    or not isinstance(section, str) or len(section) > 48
                    or not isinstance(settings_category, str) or len(settings_category) > 48
                    or not isinstance(detail, str) or len(detail) > 800
                    or item.get("availability") not in ALLOWED_AVAILABILITY
                    or item.get("commandPurpose") not in ALLOWED_COMMAND_PURPOSES):
                raise RuntimeError("稳定功能目录包含重复或不受审核的入口")
            allowed_sections = ALLOWED_SECTIONS.get(route, frozenset())
            if section and section not in allowed_sections:
                raise RuntimeError("稳定功能目录分类入口不在审核范围内")
            if settings_category and (route != "settings" or settings_category != "shortcuts"):
                raise RuntimeError("设置分类入口不在审核范围内")
            item["group_title"] = group_title
            seen.add(identifier)
            rows.append(item)

    if seen != EXPECTED_UI_IDS or len(rows) != 43:
        raise RuntimeError("稳定功能目录与已审核的 43 项 UI 身份不一致")
    return tuple(rows)


def ui_feature_by_id(identifier: str) -> dict[str, object] | None:
    return next((row for row in _parse_feature_catalog() if row["id"] == identifier), None)


class StableUiFeatureCommandProvider:
    """Return route-only commands for the 43 stable UI identities."""

    def commands(self):
        for item in _parse_feature_catalog():
            identifier = str(item["id"])
            detail = str(item["detail"])
            purpose = (
                detail if item["commandPurpose"] == "detail"
                else "打开对应的掌灯页面；本次只导航，不发起业务操作。"
            )
            yield QuickCommand(
                command_id=f"ui.feature.{identifier}",
                name=str(item["label"]),
                purpose=purpose,
                module=str(item["group_title"]),
                aliases=(str(item.get("kind", "")), identifier),
                action="ui_feature",
                target_type="ui_feature",
                target_id=identifier,
                enabled=True,
            )
