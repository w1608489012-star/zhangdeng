"""Build the V0.15 navigation mapping from FeatureCatalog and V0.14 service contracts."""
from __future__ import annotations

from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "v2/design-research/v015/V015_BUSINESS_ENTRY_MAP.md"
V14 = ROOT / "v2/design-research/V014_BUSINESS_ENTRY_MAP.md"
CATALOG = ROOT / "v2/app/qml/pages/FeatureCatalog.js"

NAV = {
    "home": ("工作台", "本机工作台"),
    "navigation": ("全部工具", "目录与分类浏览"),
    "quick-commands": ("全局入口", "Ctrl+K 全局命令面板"),
    "quick-control": ("全部工具", "快捷控制"),
    "workspace-clipboard": ("工作空间", "空间列表与对象详情"),
    "workspace-clipboard-text": ("全部工具", "剪贴板文本"),
    "workspace-favorite-add": ("工作台 / 收藏", "添加常用入口弹窗"),
    "workspace-favorites": ("工作台 / 收藏", "收藏列表"),
    "workspace-launch-preview": ("工作空间", "启动计划确认弹窗"),
    "file-rename-preview": ("文件", "重命名预览弹窗（写入锁定）"),
    "file-task-details": ("文件", "任务详情抽屉"),
    "files": ("文件", "目录授权、搜索与结果"),
    "device-profile": ("全部工具 / 设备", "设备概览"),
    "device-trends": ("全部工具 / 设备", "趋势页签"),
    "diagnostics": ("全部工具 / 设备", "自检与报告"),
    "health-question-confirmation": ("全部工具 / 设备", "健康问题确认弹窗"),
    "health-records": ("全部工具 / 设备", "健康记录页签"),
    "running-windows": ("全部工具 / 应用与窗口", "运行窗口列表"),
    "running-windows-workspaces": ("工作空间", "空间内应用运行状态"),
    "skills-apps-tasks": ("全部工具 / 应用与窗口", "应用、技能与任务中心"),
    "skills-apps-tasks-apps": ("全部工具 / 应用与窗口", "应用登记页签"),
    "skills-apps-tasks-skills": ("资料与技能", "通用技能目录"),
    "skills-apps-tasks-tasks": ("全部工具 / 协调", "任务与权限记录"),
    "personal-knowledge": ("资料与技能", "闪记与资料库"),
    "personal-knowledge-index": ("资料与技能", "本地文本索引页签"),
    "personal-skill-editor": ("资料与技能", "个人技能编辑器"),
    "personal-skill-invocation-preview": ("资料与技能", "调用预览弹窗"),
    "personal-skills": ("资料与技能", "个人技能列表"),
    "automation-rule-editor": ("自动化", "规则编辑器"),
    "automation-rules": ("自动化", "规则页签"),
    "automation-rules-activity": ("自动化", "活动页签"),
    "automation-rules-runs": ("自动化", "运行历史页签"),
    "automation-workspace-plan": ("自动化", "工作空间待确认计划"),
    "workflow": ("自动化", "工作流页签"),
    "workflow-approval-preview": ("自动化", "审批预览弹窗"),
    "workflow-editor": ("自动化", "工作流编辑器"),
    "coordination": ("全部工具 / 协调", "任务协调"),
    "insights": ("全部工具 / 协调", "只读洞察"),
    "proactive-coordination": ("全部工具 / 协调", "主动协调"),
    "scenario-editor": ("全部工具 / 协调", "情境规则编辑器"),
    "scenarios": ("全部工具 / 协调", "情境建议目录"),
    "settings": ("设置（独立入口）", "外观与应用状态"),
    "settings-shortcut-editor": ("设置（独立入口）", "快捷键分类"),
}


def main() -> None:
    builder = runpy.run_path(str(ROOT / "v2/design-research/tools/build_v014.py"))
    items = [(group["title"], item) for group in builder["catalog_data"]() for item in group["items"]]
    legacy_rows: dict[str, str] = {}
    for line in V14.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [part.strip() for part in line.strip("|").split("|")]
        if len(cells) >= 5 and cells[1].startswith("`"):
            stable_id = cells[1].strip("`")
            legacy_rows[stable_id] = cells[-1]
    ids = [item["id"] for _, item in items]
    if len(ids) != 43 or len(set(ids)) != 43 or set(ids) != set(NAV) or len(legacy_rows) != 43:
        raise SystemExit("V0.15 catalog or inherited service map identity mismatch")
    lines = [
        "# V0.15 业务入口映射",
        "",
        "来源：当前 `FeatureCatalog.js` 稳定 ID 与 V0.14 已核对的 Bridge/V1 服务合同。此表重排发现路径，不改变任何真实功能状态、权限或后端服务。正式页面合计仍为26；弹窗、页签和对象详情按所属页面复用。",
        "",
        "导航根：工作台、工作空间、文件、自动化、资料与技能、全部工具；设置独立直达；Ctrl+K 是全局定位入口。若目录或服务不可用，沿用 V0.14 真实能力说明，不以静态原型表示已接通。",
        "",
        "| UI ID | 稳定 ID | 功能 | V0.15 可发现入口 / 表面 | 继承的服务与状态合同 |",
        "|---:|---|---|---|---|",
    ]
    for number, (group, item) in enumerate(items, 1):
        destination, surface = NAV[item["id"]]
        legacy = legacy_rows[item["id"]].replace("|", "\\|")
        lines.append(f"| {number} | `{item['id']}` | {item['label']} | {destination} → {surface} | {legacy} |")
    lines += [
        "",
        "## 导航合同",
        "",
        "- 每个稳定 ID 具有一个主入口和一个语义明确的目标表面；多个 ID 可以合法共享页面、页签或弹窗。",
        "- 搜索结果可进入真实页面或对象详情；搜索不会调用执行器、读取剪贴板、打开文件或消耗权限。",
        "- 收藏、快捷命令和返回只定位对象，不复制权限；对象删除、撤权、版本失效后清除旧返回上下文。",
        "- 空结果、读取失败、未授权、目标失效、部分完成和 UNKNOWN 是不同呈现状态。",
        "",
        "本文件是设计入口映射，不是新的功能能力清单；各模块是否可用仍由真实服务/Bridge 返回。",
        "",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"V0.15 entry map: {len(items)} IDs written")


if __name__ == "__main__":
    main()
