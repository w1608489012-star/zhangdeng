"""Start the SHELL01 Qt Quick application in a visible desktop session."""

from __future__ import annotations

import sys
from pathlib import Path
import argparse
import logging
import re

# Support direct execution from the repository root without requiring callers
# to configure PYTHONPATH. Keep this before importing any bridge that imports
# the frozen V1 package under src/.
_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_V1_SOURCE_ROOT = _REPOSITORY_ROOT / "src"
if _V1_SOURCE_ROOT.is_dir() and str(_V1_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_V1_SOURCE_ROOT))

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtQml import QQmlApplicationEngine

from shell_bridge import SessionMode, ShellBridge
from command_nav_bridge import CommandNavigationBridge
from plan_preview_bridge import PlanPreviewBridge
from workspace_history_bridge import WorkspaceHistoryBridge
from workspace_core_bridge import (
    WorkspaceCoreBridge, create_isolated_bridge,
    create_persistent_app_workspace_bridge,
)
from file_search_bridge import FileSearchBridge
from file_rename_preview_bridge import FileRenamePreviewBridge
from file_task_history_bridge import FileTaskHistoryBridge
from deferred_device_shutdown import DeferredDeviceShutdown
from application_catalog_bridge import ApplicationCatalogBridge
from application_launch_preview_bridge import ApplicationLaunchPreviewBridge
from application_execution_lab_bridge import ApplicationExecutionLabBridge
from personal_knowledge_bridge import PersonalKnowledgeBridge
from clipboard_read_bridge import ClipboardReadBridge
from skill_catalog_bridge import SkillCatalogBridge
from session_lifecycle import SessionLifecycleCoordinator


_DEVELOPMENT_MODE_FIELDS = (
    "dev_isolated_db", "dev_plan_lab", "dev_workspace_execution_lab",
    "dev_workspace_user_app_lab", "dev_app_workspace_persistent",
    "dev_window_management", "dev_file_lab", "dev_device_lab", "dev_app_lab",
    "dev_app_execution_lab", "dev_window_lab", "dev_knowledge_lab",
    "dev_skill_lab", "dev_personal_skill_lab", "dev_automation_lab",
    "dev_automation_manual_run", "dev_automation_once_schedule",
    "dev_automation_schedule", "dev_automation_workflow_link",
    "dev_workflow_lab", "dev_workflow_manual_run",
)


def apply_startup_profile(options, parser=None) -> bool:
    """Select a real persistent profile by default; demos and labs stay explicit."""
    requested_development = any(bool(getattr(options, name, False)) for name in _DEVELOPMENT_MODE_FIELDS)
    if options.demo_shell and requested_development:
        if parser is not None:
            parser.error("--demo-shell cannot be combined with a development or lab option")
        raise ValueError("--demo-shell cannot be combined with a development or lab option")
    product_mode = not options.demo_shell and not requested_development
    options.product_mode = product_mode
    if not product_mode:
        return False

    # This is the normal product composition profile, not a dev flag exposed to
    # the user. Each service is present in one persistent LocalStore session;
    # risky actions still require their existing per-action authorization.
    for name in _DEVELOPMENT_MODE_FIELDS:
        setattr(options, name, False)
    for name in (
        "dev_isolated_db", "dev_workspace_user_app_lab", "dev_app_workspace_persistent",
        "dev_device_lab", "dev_knowledge_lab", "dev_personal_skill_lab",
        "dev_automation_lab", "dev_automation_manual_run", "dev_automation_schedule",
        "dev_automation_workflow_link", "dev_workflow_lab", "dev_workflow_manual_run",
        "dev_window_management",
    ):
        setattr(options, name, True)
    return True


def resolve_session_mode(*, isolated_db: bool, plan_lab: bool, file_lab: bool = False,
                         device_lab: bool = False, app_lab: bool = False,
                         app_execution_lab: bool = False, window_lab: bool = False,
                         knowledge_lab: bool = False, skill_lab: bool = False,
                         automation_lab: bool = False, workflow_lab: bool = False,
                         workflow_manual_run_lab: bool = False,
                         automation_manual_run_lab: bool = False,
                         automation_once_schedule_lab: bool = False,
                         automation_schedule_lab: bool = False,
                          automation_workflow_link_lab: bool = False,
                         workspace_execution_lab: bool = False,
                         workspace_user_app_lab: bool = False,
                         persistent_app_workspace_lab: bool = False,
                         personal_skill_lab: bool = False,
                         window_management_lab: bool = False,
                         product_mode: bool = False) -> SessionMode:
    """Describe the actual services selected by the application entry flags."""
    if (plan_lab or file_lab or device_lab or app_lab or window_lab or knowledge_lab or skill_lab or automation_lab or workflow_lab or workflow_manual_run_lab or automation_manual_run_lab or automation_once_schedule_lab or automation_schedule_lab or automation_workflow_link_lab or workspace_execution_lab or workspace_user_app_lab or persistent_app_workspace_lab or window_management_lab) and not isolated_db:
        raise ValueError("lab modes require the isolated workspace database")
    if app_execution_lab and not app_lab:
        raise ValueError("app-execution-lab requires --dev-app-lab")
    if workflow_manual_run_lab and not workflow_lab:
        raise ValueError("workflow-manual-run-lab requires --dev-workflow-lab")
    if automation_manual_run_lab and not automation_lab:
        raise ValueError("automation-manual-run-lab requires --dev-automation-lab")
    if automation_once_schedule_lab and not (automation_lab and automation_manual_run_lab):
        raise ValueError("automation-once-schedule requires --dev-automation-lab and --dev-automation-manual-run")
    if automation_schedule_lab and not (automation_lab and automation_manual_run_lab
            and workspace_user_app_lab and persistent_app_workspace_lab):
        raise ValueError("automation-schedule requires the persistent V2 session, automation-lab and automation-manual-run")
    if automation_workflow_link_lab and not (
            isolated_db and automation_lab and automation_manual_run_lab and automation_schedule_lab
            and workflow_lab and workflow_manual_run_lab and workspace_user_app_lab
            and persistent_app_workspace_lab):
        raise ValueError("automation-workflow-link requires the complete isolated persistent automation/workflow session")
    if automation_schedule_lab and automation_once_schedule_lab:
        raise ValueError("automation-schedule and automation-once-schedule are mutually exclusive")
    if persistent_app_workspace_lab and not workspace_user_app_lab:
        raise ValueError("persistent-app-workspace requires --dev-workspace-user-app-lab")
    if window_management_lab and not (workspace_user_app_lab and persistent_app_workspace_lab):
        raise ValueError("window-management requires the REALUSE04 persistent user-app workspace session")
    if personal_skill_lab and not (workspace_user_app_lab and persistent_app_workspace_lab):
        raise ValueError("personal-skill-lab requires the REALUSE04 persistent user-app workspace session")
    persistent_device_session = bool(
        device_lab and workspace_user_app_lab and persistent_app_workspace_lab
    )
    persistent_automation_session = bool(
        automation_lab and workspace_user_app_lab and persistent_app_workspace_lab
    )
    persistent_workflow_session = bool(
        workflow_lab and workspace_user_app_lab and persistent_app_workspace_lab
    )
    if automation_once_schedule_lab and persistent_automation_session:
        raise ValueError("automation-once-schedule is a standalone mode; use --dev-automation-schedule in the persistent session")
    workspace_labs = (bool(plan_lab), bool(file_lab), bool(device_lab and not persistent_device_session), bool(app_lab), bool(window_lab),
                      bool(skill_lab), bool(automation_lab and not persistent_automation_session),
                      bool(workflow_lab and not persistent_workflow_session),
                      bool(workspace_execution_lab), bool(workspace_user_app_lab))
    persistent_knowledge_session = bool(
        knowledge_lab and workspace_user_app_lab and persistent_app_workspace_lab
    )
    if sum(workspace_labs) > 1 or (knowledge_lab and sum(workspace_labs) and not persistent_knowledge_session):
        raise ValueError("workspace-execution-lab and all other experimental modes are mutually exclusive")
    if product_mode:
        return "product"
    if app_execution_lab:
        return "isolated_app_execution_lab"
    if app_lab:
        return "isolated_applab"
    if window_lab:
        return "isolated_windowlab"
    if skill_lab:
        return "isolated_skilllab"
    if automation_lab:
        if automation_once_schedule_lab:
            return "isolated_automation_once_schedule_lab"
        if persistent_automation_session:
            return "isolated_persistent_app_workspace"
        if automation_manual_run_lab:
            return "isolated_automation_manual_run_lab"
        return "isolated_automationlab"
    if workflow_lab:
        if persistent_workflow_session:
            return "isolated_persistent_app_workspace"
        if workflow_manual_run_lab:
            return "isolated_workflow_manual_run_lab"
        return "isolated_workflowlab"
    if workspace_user_app_lab:
        if persistent_app_workspace_lab:
            return "isolated_persistent_app_workspace"
        return "isolated_workspace_user_app_lab"
    if knowledge_lab:
        return "isolated_knowledgelab"
    if workspace_execution_lab:
        return "isolated_workspace_execution_lab"
    if device_lab:
        return "isolated_devicelab"
    if file_lab:
        return "isolated_filelab"
    if plan_lab:
        return "isolated_planlab"
    if isolated_db:
        return "isolated_workspace"
    return "demo"


def parse_window_size(value: str) -> tuple[int, int]:
    """Parse an optional logical Qt window size for controlled visible checks."""
    match = re.fullmatch(r"\s*(\d+)\s*[xX×]\s*(\d+)\s*", value)
    if not match:
        raise argparse.ArgumentTypeError("窗口尺寸格式应为 WIDTHxHEIGHT")
    width, height = (int(part) for part in match.groups())
    if width < 640 or height < 480:
        raise argparse.ArgumentTypeError("窗口尺寸不能小于 640x480")
    return width, height


def install_workflow_navigation_guard(shell, workflow_bridge) -> None:
    """Guard every shell-owned route while the workflow editor has unsafe state."""
    def allow_navigation() -> bool:
        if shell.currentPage != "workflow-center":
            return True
        if (workflow_bridge.unresolved or workflow_bridge.hasPending
                or workflow_bridge.hasExecutionPending or workflow_bridge.dirty):
            workflow_bridge.noteNavigationBlocked()
            return False
        return True

    shell.add_navigation_guard(allow_navigation)


def install_scenario_navigation_guard(shell, scenario_bridge):
    """Apply the actual scenario-draft state to every ShellBridge route."""
    def allow_navigation() -> bool:
        return not (shell.currentPage == "coordination" and scenario_bridge.dirty)

    return shell.add_navigation_guard(allow_navigation)


def _persistent_startup_rejection(exc):
    """Return safe user-facing copy only for known persistent-profile failures."""
    from domain.persistent_app_workspace import (
        PersistentWorkspaceAccessError, PersistentWorkspaceBusyError,
        PersistentWorkspaceError, PersistentWorkspaceUnverifiedError,
    )

    if isinstance(exc, PersistentWorkspaceBusyError):
        return (
            "掌灯资料正在使用",
            "本机资料正由另一个掌灯会话使用。请切回正在运行的掌灯；"
            "本次启动已安全拒绝，原会话和资料不会被修改。",
        )
    if isinstance(exc, PersistentWorkspaceAccessError):
        return (
            "无法访问掌灯资料",
            "当前 Windows 账户无法访问掌灯资料。请使用原账户检查权限；"
            "若仍无法打开，请保留资料并联系支持。",
        )
    if isinstance(exc, PersistentWorkspaceUnverifiedError):
        return (
            "无法确认掌灯资料状态",
            "目前无法确认资料是否可以安全打开，本次启动已停止。"
            "请确认其他掌灯窗口已正常退出；若仍出现，请保留资料并联系支持。",
        )
    if isinstance(exc, PersistentWorkspaceError):
        if str(exc) == "本地资料迁移正在进行；产品数据库保持关闭。":
            return ("掌灯资料正在迁移", "请等待迁移向导完成并正常退出后，再打开掌灯。")
        return (
            "无法安全打开掌灯资料",
            "资料未能通过安全检查，本次启动已停止。请保留现有资料并联系支持。",
        )
    if isinstance(exc, PermissionError):
        return (
            "无法访问掌灯资料",
            "当前账户没有足够权限读取或核验本机资料；启动已阻断，资料未自动修复。",
        )
    return None


def _record_frozen_startup_diagnostic(exc) -> bool:
    """Keep a bounded local traceback for a windowed release's startup refusal."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    try:
        import traceback
        import uuid
        from datetime import datetime, timezone
        from domain.deployment_lifecycle import _local_root, _ensure_dir, _ordinary
        from domain.persistent_app_workspace import _check_windows_acl

        directory = _local_root() / "ZhangdengV26-Diagnostics"
        _ensure_dir(directory)
        _check_windows_acl(directory)
        path = directory / (uuid.uuid4().hex + ".txt")
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with path.open("x", encoding="utf-8") as stream:
            _ordinary(path, directory=False)
            stream.write(datetime.now(timezone.utc).isoformat() + "\n")
            stream.write(detail[:32768])
        return True
    except Exception:
        logging.exception("无法保存启动诊断记录；安全拒绝保持有效。")
        return False


def _deployment_startup_rejection(exc) -> tuple[str, str]:
    """Translate known deployment refusals without exposing raw diagnostics."""
    reason = str(exc)
    if reason == "安装或卸载正在进行，请稍后启动掌灯。":
        return ("掌灯正在安装或卸载", "请等待安装或卸载完成后，再打开掌灯。")
    if reason == "安装或卸载正在进行，或生命周期锁不可用。":
        return (
            "暂时无法打开掌灯",
            "请确认安装或卸载已完成。若仍无法打开，请保留日志并联系支持。",
        )
    if reason in {
        "受管版本缺少可核验的程序映像。", "受管版本的程序位置无效。",
        "受管程序入口位置无效。", "受管版本尚未完成发布或身份不匹配。",
        "受管版本清单校验失败。", "受管版本清单格式无效。",
        "受管程序映像校验失败。",
    }:
        return (
            "无法确认掌灯程序",
            "程序文件或安装状态未通过检查，本次启动已停止。"
            "请保留用户资料，并使用经过核验的安装包或联系支持。",
        )
    return (
        "无法安全打开掌灯",
        "本次启动未通过安全检查，现有资料不会自动修复。请保留日志并联系支持。",
    )


def _display_startup_message(title: str, message: str) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            show = user32.MessageBoxW
            show.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
            show.restype = ctypes.c_int
            if show(None, message, title, 0x10):
                return
            logging.error("MessageBoxW failed (GetLastError=%s).", ctypes.get_last_error())
        except Exception:
            logging.exception("无法显示启动提示。")
    print(f"{title}：{message}", file=sys.stderr, flush=True)


def _show_persistent_startup_rejection(app, exc) -> bool:
    """Show a bounded Windows message for known safety refusals, then exit."""
    presentation = _persistent_startup_rejection(exc)
    if presentation is None:
        return False

    from domain.persistent_app_workspace import PersistentWorkspaceBusyError
    title, message = presentation
    if isinstance(exc, PersistentWorkspaceBusyError):
        logging.warning(
            "持久资料会话锁已确认被占用；本次启动已拒绝。"
            " Win32 error=%s, errno=%s; detail=%s",
            getattr(exc, "windows_error_code", None),
            getattr(exc, "source_errno", None),
            exc,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    else:
        logging.exception("持久资料启动安全核验失败；本次启动已拒绝。")

    if _record_frozen_startup_diagnostic(exc):
        message += "\n诊断记录已保存在本机应用数据中的 ZhangdengV26-Diagnostics 文件夹。"

    _display_startup_message(title, message)
    app.quit()
    return True


def build_command_navigation(workspace_core, workspace_coordinator=None):
    """Build the same reviewed navigation-only catalog in product and lab sessions."""
    from super_brain.quick_commands import BuiltinCommandProvider, QuickCommandService
    from domain.command_navigation import CommandNavigation
    from domain.ui_feature_commands import StableUiFeatureCommandProvider

    providers = (
        BuiltinCommandProvider(workspace_core.tasks),
        StableUiFeatureCommandProvider(),
    )
    return CommandNavigation(
        QuickCommandService(workspace_core.tasks, providers=providers),
        workspace_core.editor.repository,
        workspace_core.editor,
        workspace_coordinator=workspace_coordinator,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="掌灯 V2 Qt Quick shell", add_help=False)
    parser.add_argument(
        "--batch01-import-probe", action="store_true", help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--dev-isolated-db",
        action="store_true",
        help="open the workspace page against a fresh temporary V1 LocalStore database",
    )
    parser.add_argument(
        "--dev-plan-lab",
        action="store_true",
        help="add synthetic ready/blocked plan targets; requires --dev-isolated-db",
    )
    parser.add_argument(
        "--dev-workspace-execution-lab", action="store_true",
        help="enable one hash-pinned fixed workspace launch target; requires --dev-isolated-db and excludes every other lab",
    )
    parser.add_argument(
        "--dev-workspace-user-app-lab", action="store_true",
        help="enable one explicitly selected local .exe in an isolated workspace; requires --dev-isolated-db and excludes every other lab",
    )
    parser.add_argument(
        "--dev-app-workspace-persistent", action="store_true",
        help="retain app registration and workspace data in the dedicated V2 LocalAppData store; requires isolated-db and workspace-user-app-lab",
    )
    parser.add_argument(
        "--dev-window-management", action="store_true",
        help="enable explicitly refreshed registered-app window management; requires isolated-db, workspace-user-app-lab and app-workspace-persistent",
    )
    parser.add_argument(
        "--dev-file-lab",
        action="store_true",
        help="enable synthetic isolated file search; requires --dev-isolated-db and excludes --dev-plan-lab",
    )
    parser.add_argument(
        "--dev-device-lab",
        action="store_true",
        help="enable explicit local read-only device monitoring in a temporary database; requires --dev-isolated-db and excludes other labs",
    )
    parser.add_argument(
        "--dev-window-size",
        type=parse_window_size,
        metavar="WIDTHxHEIGHT",
        help="set the Qt logical window size for a visible isolated check (for example 900x650)",
    )
    parser.add_argument(
        "--demo-shell", action="store_true",
        help="open the synthetic in-memory demo shell instead of the persistent local product profile",
    )
    parser.add_argument("--dev-app-lab", action="store_true", help="enable synthetic isolated application registry and permission management; requires --dev-isolated-db and excludes other labs")
    parser.add_argument("--dev-app-execution-lab", action="store_true", help="enable fixed test-substitute execution; requires --dev-isolated-db and --dev-app-lab")
    parser.add_argument("--dev-window-lab", action="store_true", help="enable fixed synthetic windows and simulated switching; requires --dev-isolated-db and excludes other labs")
    parser.add_argument("--dev-knowledge-lab", action="store_true", help="enable private notes and text indexing; standalone isolated mode, or alongside the REALUSE04 persistent user-app workspace session")
    parser.add_argument("--dev-skill-lab", action="store_true", help="enable isolated workspace-type skill cards; requires --dev-isolated-db and excludes every other lab")
    parser.add_argument("--dev-personal-skill-lab", action="store_true", help="enable V2 persistent personal skills in the REALUSE04 workspace session; requires --dev-isolated-db, --dev-workspace-user-app-lab and --dev-app-workspace-persistent")
    parser.add_argument("--dev-automation-lab", action="store_true", help="enable isolated disabled-rule configuration; requires --dev-isolated-db and excludes every other lab")
    parser.add_argument("--dev-automation-manual-run", action="store_true", help="enable explicitly confirmed V1 manual runs of approved local actions; requires --dev-isolated-db and --dev-automation-lab")
    parser.add_argument("--dev-automation-once-schedule", action="store_true", help="enable one authorized local one-time schedule while this isolated application session is running; requires isolated-db, automation-lab and automation-manual-run")
    parser.add_argument("--dev-automation-schedule", action="store_true", help="enable explicitly authorized local once/daily/weekly rules in the REALUSE04 persistent V2 session; requires isolated-db, workspace-user-app-lab, app-workspace-persistent, automation-lab and automation-manual-run")
    parser.add_argument("--dev-automation-workflow-link", action="store_true", help="enable explicit automation-to-workflow linkage only with the isolated persistent automation and workflow execution permits")
    parser.add_argument("--dev-workflow-lab", action="store_true", help="enable isolated disabled workflow configuration; requires --dev-isolated-db and excludes every other lab")
    parser.add_argument("--dev-workflow-manual-run", action="store_true", help="enable explicitly confirmed V1 manual runs; standalone local steps, or cross-module steps only with the persistent user-app workspace session")
    options, qt_args = parser.parse_known_args(sys.argv[1:])
    if options.batch01_import_probe:
        print("V2 bootstrap imports available")
        return 0
    product_mode = apply_startup_profile(options, parser)
    if options.dev_plan_lab and not options.dev_isolated_db:
        parser.error("--dev-plan-lab requires --dev-isolated-db")
    if options.dev_workspace_execution_lab and not options.dev_isolated_db:
        parser.error("--dev-workspace-execution-lab requires --dev-isolated-db")
    if options.dev_workspace_user_app_lab and not options.dev_isolated_db:
        parser.error("--dev-workspace-user-app-lab requires --dev-isolated-db")
    if options.dev_app_workspace_persistent and (
            not options.dev_isolated_db or not options.dev_workspace_user_app_lab):
        parser.error("--dev-app-workspace-persistent requires --dev-isolated-db and --dev-workspace-user-app-lab")
    if options.dev_personal_skill_lab and not (
            options.dev_isolated_db and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent):
        parser.error("--dev-personal-skill-lab requires --dev-isolated-db, --dev-workspace-user-app-lab and --dev-app-workspace-persistent")
    if options.dev_window_management and not (
            options.dev_isolated_db and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent):
        parser.error("--dev-window-management requires --dev-isolated-db, --dev-workspace-user-app-lab and --dev-app-workspace-persistent")
    if options.dev_file_lab and not options.dev_isolated_db:
        parser.error("--dev-file-lab requires --dev-isolated-db")
    if options.dev_device_lab and not options.dev_isolated_db:
        parser.error("--dev-device-lab requires --dev-isolated-db")
    if options.dev_device_lab and options.dev_workspace_user_app_lab and not options.dev_app_workspace_persistent:
        parser.error("--dev-device-lab may join the user-app workspace only with --dev-app-workspace-persistent")
    if options.dev_app_lab and not options.dev_isolated_db:
        parser.error("--dev-app-lab requires --dev-isolated-db")
    if options.dev_app_execution_lab and not options.dev_app_lab:
        parser.error("--dev-app-execution-lab requires --dev-app-lab")
    if options.dev_window_lab and not options.dev_isolated_db:
        parser.error("--dev-window-lab requires --dev-isolated-db")
    if options.dev_knowledge_lab and not options.dev_isolated_db:
        parser.error("--dev-knowledge-lab requires --dev-isolated-db")
    if options.dev_skill_lab and not options.dev_isolated_db:
        parser.error("--dev-skill-lab requires --dev-isolated-db")
    if options.dev_automation_lab and not options.dev_isolated_db:
        parser.error("--dev-automation-lab requires --dev-isolated-db")
    if options.dev_automation_manual_run and (not options.dev_isolated_db or not options.dev_automation_lab):
        parser.error("--dev-automation-manual-run requires --dev-isolated-db and --dev-automation-lab")
    if options.dev_automation_once_schedule and (not options.dev_isolated_db or not options.dev_automation_lab or not options.dev_automation_manual_run):
        parser.error("--dev-automation-once-schedule requires --dev-isolated-db, --dev-automation-lab and --dev-automation-manual-run")
    if options.dev_automation_schedule and not (
            options.dev_isolated_db and options.dev_automation_lab and options.dev_automation_manual_run
            and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent):
        parser.error("--dev-automation-schedule requires the isolated persistent workspace session, automation-lab and automation-manual-run")
    if options.dev_automation_workflow_link and not (
            options.dev_isolated_db and options.dev_automation_lab and options.dev_automation_manual_run
            and options.dev_automation_schedule and options.dev_workflow_lab
            and options.dev_workflow_manual_run and options.dev_workspace_user_app_lab
            and options.dev_app_workspace_persistent):
        parser.error("--dev-automation-workflow-link requires isolated-db, automation-lab, automation-manual-run, automation-schedule, workflow-lab, workflow-manual-run, workspace-user-app-lab and app-workspace-persistent")
    if options.dev_automation_schedule and options.dev_automation_once_schedule:
        parser.error("--dev-automation-schedule and --dev-automation-once-schedule are mutually exclusive")
    if options.dev_automation_once_schedule and options.dev_app_workspace_persistent:
        parser.error("--dev-automation-once-schedule is standalone; use --dev-automation-schedule in the persistent session")
    if options.dev_workflow_lab and not options.dev_isolated_db:
        parser.error("--dev-workflow-lab requires --dev-isolated-db")
    if options.dev_workflow_manual_run and not options.dev_workflow_lab:
        parser.error("--dev-workflow-manual-run requires --dev-workflow-lab")
    if options.dev_workflow_lab and options.dev_workspace_user_app_lab and not options.dev_app_workspace_persistent:
        parser.error("--dev-workflow-lab may join the user-app workspace session only with --dev-app-workspace-persistent")
    persistent_knowledge_session = bool(
        options.dev_knowledge_lab and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent
    )
    persistent_device_session = bool(
        options.dev_device_lab and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent
    )
    persistent_automation_session = bool(
        options.dev_automation_lab and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent
    )
    persistent_workflow_session = bool(
        options.dev_workflow_lab and options.dev_workspace_user_app_lab and options.dev_app_workspace_persistent
    )
    exclusive_labs = (bool(options.dev_file_lab), bool(options.dev_plan_lab),
                      bool(options.dev_device_lab and not persistent_device_session),
                      bool(options.dev_app_lab), bool(options.dev_window_lab), bool(options.dev_skill_lab),
                      bool(options.dev_automation_lab and not persistent_automation_session),
                      bool(options.dev_workflow_lab and not persistent_workflow_session),
                      bool(options.dev_workspace_execution_lab), bool(options.dev_workspace_user_app_lab))
    if sum(exclusive_labs) > 1 or (options.dev_knowledge_lab and sum(exclusive_labs) and not persistent_knowledge_session):
        parser.error("--dev-workspace-execution-lab and every other experiment mode are mutually exclusive")
    session_mode = resolve_session_mode(
        isolated_db=options.dev_isolated_db,
        plan_lab=options.dev_plan_lab,
        file_lab=options.dev_file_lab,
        device_lab=options.dev_device_lab,
        app_lab=options.dev_app_lab,
        app_execution_lab=options.dev_app_execution_lab,
        window_lab=options.dev_window_lab,
        knowledge_lab=options.dev_knowledge_lab,
        skill_lab=options.dev_skill_lab,
        automation_lab=options.dev_automation_lab,
        automation_manual_run_lab=options.dev_automation_manual_run,
        automation_once_schedule_lab=options.dev_automation_once_schedule,
        automation_schedule_lab=options.dev_automation_schedule,
        automation_workflow_link_lab=options.dev_automation_workflow_link,
        workflow_lab=options.dev_workflow_lab,
        workflow_manual_run_lab=options.dev_workflow_manual_run,
        workspace_execution_lab=options.dev_workspace_execution_lab,
        workspace_user_app_lab=options.dev_workspace_user_app_lab,
        persistent_app_workspace_lab=options.dev_app_workspace_persistent,
        personal_skill_lab=options.dev_personal_skill_lab,
        window_management_lab=options.dev_window_management,
        product_mode=product_mode,
    )
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication([sys.argv[0], *qt_args])
    app.setQuitOnLastWindowClosed(False)
    if product_mode:
        from domain.deployment_lifecycle import DeploymentRejected, acquire_product_lease

        try:
            acquire_product_lease()
        except DeploymentRejected as exc:
            logging.warning("产品部署保护拒绝启动：%s", exc, exc_info=True)
            title, message = _deployment_startup_rejection(exc)
            if _record_frozen_startup_diagnostic(exc):
                message += "\n诊断记录已保存在本机应用数据中的 ZhangdengV26-Diagnostics 文件夹。"
            if sys.platform == "win32":
                try:
                    import ctypes
                    from ctypes import wintypes

                    show = ctypes.WinDLL("user32", use_last_error=True).MessageBoxW
                    show.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
                    show.restype = ctypes.c_int
                    if not show(None, message, title, 0x10):
                        print(message, file=sys.stderr, flush=True)
                except Exception:
                    logging.exception("部署保护提示显示失败")
                    print(message, file=sys.stderr, flush=True)
            else:
                print(message, file=sys.stderr, flush=True)
            return 2
    from domain.settings_preferences import PreferenceStore
    from domain.settings_preferences import SettingsPreferenceService
    try:
        if product_mode:
            from domain.persistent_app_workspace import resolve_persistent_data_root

            product_data_root = resolve_persistent_data_root(profile="product")
            preferences = SettingsPreferenceService(PreferenceStore(root_dir=product_data_root))
        else:
            preferences = SettingsPreferenceService()
    except Exception as exc:
        if _show_persistent_startup_rejection(app, exc):
            return 2
        raise
    engine = QQmlApplicationEngine()
    bridge = ShellBridge(session_mode=session_mode)
    try:
        workspace_core = (
            create_persistent_app_workspace_bridge(
                Path(__file__).resolve().parents[2],
                profile="product" if product_mode else "lab",
            ) if options.dev_app_workspace_persistent else
            create_isolated_bridge(
                Path(__file__).resolve().parents[2],
                include_plan_fixture=options.dev_plan_lab,
                include_file_fixture=options.dev_file_lab,
                include_window_fixture=options.dev_window_lab,
                include_execution_fixture=options.dev_workspace_execution_lab,
                include_user_application_fixture=options.dev_workspace_user_app_lab,
            )
            if options.dev_isolated_db
            else WorkspaceCoreBridge()
        )
    except Exception as exc:
        if _show_persistent_startup_rejection(app, exc):
            return 2
        raise
    directory_registry = None
    if options.dev_app_workspace_persistent:
        try:
            from domain.persistent_file_directories import PersistentFileDirectoryRegistry
            directory_registry = PersistentFileDirectoryRegistry(
                workspace_core.tasks, workspace_core.tasks.store,
                isolated_root=workspace_core.isolated_root,
                database_path=workspace_core.isolated_database_path,
            )
            workspace_core.register_resource_closer(directory_registry.close)
        except Exception as exc:
            workspace_core.close()
            if _show_persistent_startup_rejection(app, exc):
                return 2
            raise
    knowledge_adapter = None
    if options.dev_knowledge_lab:
        try:
            if persistent_knowledge_session:
                from domain.personal_knowledge_lab import create_persistent_knowledge_adapter
                knowledge_adapter = create_persistent_knowledge_adapter(workspace_core, directory_registry)
            else:
                from domain.personal_knowledge_lab import create_isolated_knowledge_adapter
                knowledge_adapter = create_isolated_knowledge_adapter(workspace_core)
        except BaseException:
            workspace_core.close()
            raise
    personal_knowledge = PersonalKnowledgeBridge(knowledge_adapter)
    clipboard_reader = ClipboardReadBridge(tasks=workspace_core.tasks)
    skill_catalog = SkillCatalogBridge(
        workspace_core.tasks.router.registry if workspace_core.tasks is not None else None,
        tasks=workspace_core.tasks, shell=bridge,
    )
    bridge.add_navigation_guard(
        lambda: not (
            bridge.currentPage == "personal-knowledge"
            and (personal_knowledge.dirty or personal_knowledge.busy or personal_knowledge.unresolved)
        )
    )
    skill_adapter = None
    if options.dev_skill_lab:
        try:
            from domain.personal_skill_lab import PersonalSkillLabAdapter
            skill_adapter = PersonalSkillLabAdapter.create_isolated(workspace_core)
            workspace_core.register_resource_closer(skill_adapter.close)
        except BaseException:
            workspace_core.close()
            raise
    personal_skills = None
    from personal_skill_bridge import PersonalSkillBridge
    personal_skills = PersonalSkillBridge(skill_adapter)
    bridge.add_navigation_guard(
        lambda: not (bridge.currentPage == "personal-skills" and (
            personal_skills.unresolved
            or (workspace_execution.adapter is not None
                and workspace_execution.adapter.navigation_blocked)
        ))
    )
    automation_adapter = None
    if options.dev_automation_lab:
        try:
            if options.dev_automation_once_schedule:
                from domain.automation_once_schedule_lab import AutomationOnceScheduleLabAdapter
                automation_adapter = AutomationOnceScheduleLabAdapter(
                    workspace_core.tasks, workspace_core.tasks.store,
                    database_path=workspace_core.isolated_database_path,
                )
            elif persistent_automation_session:
                from domain.automation_persistent_lab import PersistentAutomationRuleLabAdapter
                automation_adapter = PersistentAutomationRuleLabAdapter(
                    workspace_core.tasks, workspace_core.tasks.store,
                    database_path=workspace_core.isolated_database_path,
                    manual_run_enabled=options.dev_automation_manual_run,
                    schedule_execution_enabled=options.dev_automation_schedule,
                    workflow_link_enabled=options.dev_automation_workflow_link,
                    device_event_enabled=options.dev_device_lab,
                )
            else:
                from domain.automation_rule_lab import AutomationRuleLabAdapter
                automation_adapter = AutomationRuleLabAdapter(
                    workspace_core.tasks, workspace_core.tasks.store,
                    manual_run_enabled=options.dev_automation_manual_run,
                )
            workspace_core.register_resource_closer(automation_adapter.close)
        except Exception:
            workspace_core.close()
            raise
    from automation_rule_bridge import AutomationRuleBridge
    automation_rules = AutomationRuleBridge(automation_adapter)
    bridge.add_navigation_guard(
        lambda: not (bridge.currentPage == "automation" and automation_rules.protected)
    )
    workflow_adapter = None
    if options.dev_workflow_lab:
        try:
            from domain.workflow_center_lab import WorkflowCenterLabAdapter
            workflow_adapter = WorkflowCenterLabAdapter.create_isolated(
                workspace_core, manual_run_enabled=options.dev_workflow_manual_run,
                cross_module_enabled=bool(persistent_workflow_session and options.dev_workflow_manual_run),
                automation_source_enabled=options.dev_automation_workflow_link,
                persistent_configuration_enabled=persistent_workflow_session,
            )
            workspace_core.register_resource_closer(workflow_adapter.close)
        except Exception:
            workspace_core.close()
            raise
    from workflow_center_bridge import WorkflowCenterBridge
    workflow_center = WorkflowCenterBridge(workflow_adapter)
    if (options.dev_automation_workflow_link and automation_adapter is not None
            and workflow_adapter is not None):
        if not automation_adapter.bind_workflow_center_service(workflow_adapter._service):
            workspace_core.close()
            raise RuntimeError("自动化与工作流未能绑定到同一隔离数据库服务")
        if not automation_rules.bind_workflow_center(workflow_center):
            workspace_core.close()
            raise RuntimeError("自动化与工作流执行 Bridge 未能绑定到同一隔离会话")
    install_workflow_navigation_guard(bridge, workflow_center)
    app_adapter = None
    if options.dev_app_lab:
        from domain.application_catalog import ApplicationCatalogAdapter
        try:
            app_adapter = ApplicationCatalogAdapter(
                workspace_core.tasks, isolated_root=workspace_core.isolated_root,
            )
            workspace_core.register_resource_closer(app_adapter.close)
        except Exception:
            workspace_core.close()
            raise
    app_catalog = ApplicationCatalogBridge(app_adapter)
    app_launch_adapter = None
    app_execution_adapter = None
    if options.dev_app_lab and not options.dev_app_execution_lab:
        from domain.application_launch_preview import ApplicationLaunchPreviewAdapter

        # The ordinary app lab retains its existing approve-then-cancel drill.
        app_launch_adapter = ApplicationLaunchPreviewAdapter(
            workspace_core.tasks, app_adapter, execution_consumers=(),
        )
        workspace_core.register_resource_closer(app_launch_adapter.close)
    if options.dev_app_execution_lab:
        from domain.application_execution_lab import ApplicationExecutionLabAdapter

        # This dedicated mode owns the only app task flow and uses no launcher/worker/queue.
        app_execution_adapter = ApplicationExecutionLabAdapter(
            workspace_core.tasks, app_adapter, enabled=True, execution_consumers=(),
        )
        workspace_core.register_resource_closer(app_execution_adapter.close)
    app_launch_preview = ApplicationLaunchPreviewBridge(app_launch_adapter)
    app_execution_lab = ApplicationExecutionLabBridge(app_execution_adapter)
    window_adapter = None
    window_switch_lab = None
    if options.dev_window_lab:
        from domain.window_switch_lab import WindowSwitchLabAdapter
        from window_switch_bridge import WindowSwitchLabBridge

        window_adapter = WindowSwitchLabAdapter(
            workspace_core.tasks, isolated_root=workspace_core.isolated_root,
            fixture=workspace_core._window_fixture,
        )
        workspace_core.register_resource_closer(window_adapter.close)
        window_switch_lab = WindowSwitchLabBridge(window_adapter, bridge)
    elif not options.dev_window_management:
        from window_switch_bridge import WindowSwitchLabBridge
        window_switch_lab = WindowSwitchLabBridge(None, bridge)
    from device_monitor_bridge import DeviceMonitorBridge
    from device_history_bridge import DeviceHistoryBridge

    device_preferences = None
    sample_interval_seconds = 10
    preference_status = "volatile"
    if options.dev_device_lab and persistent_device_session:
        from domain.device_monitor_preferences import DeviceMonitorPreferenceStore

        device_preferences = DeviceMonitorPreferenceStore(workspace_core.isolated_root)
        preference = device_preferences.load()
        sample_interval_seconds = preference.interval_seconds
        preference_status = preference.status
    device_monitor = DeviceMonitorBridge(
        enabled=options.dev_device_lab,
        database_path=workspace_core.isolated_database_path if options.dev_device_lab else None,
        isolated_root=workspace_core.isolated_root if options.dev_device_lab else None,
        sample_interval_seconds=sample_interval_seconds,
        preference_store=device_preferences,
        persistent_session=persistent_device_session,
        preference_status=preference_status,
    )
    bridge.attach_device_monitor(device_monitor)
    if (automation_adapter is not None and getattr(automation_adapter, "device_event_enabled", False)
            and not automation_rules.bind_device_monitor(device_monitor)):
        workspace_core.close()
        raise RuntimeError("自动化设备事件未能绑定到当前隔离采样服务")
    device_history = DeviceHistoryBridge(
        enabled=options.dev_device_lab,
        database_path=workspace_core.isolated_database_path if options.dev_device_lab else None,
        sample_interval_seconds=sample_interval_seconds,
        persistent_session=persistent_device_session,
    )
    bridge.attach_device_history(device_history)
    if options.dev_device_lab:
        from device_core04_bridge import DeviceCore04Bridge
        from domain.device_core04 import DeviceCore04Adapter

        device_core04 = DeviceCore04Bridge(DeviceCore04Adapter(
            isolated_root=workspace_core.isolated_root,
            database_path=workspace_core.isolated_database_path,
            sample_interval_seconds=sample_interval_seconds,
        ))
    else:
        from device_core04_bridge import DeviceCore04Bridge
        device_core04 = DeviceCore04Bridge(None)
    scenario_insight_adapter = None
    if options.dev_app_workspace_persistent:
        try:
            from domain.scenario_insight_lab import ScenarioInsightLabAdapter

            scenario_insight_adapter = ScenarioInsightLabAdapter(
                workspace_core,
                data_dir=workspace_core.isolated_root / "scenario-insight",
                persistent_session=True,
                workflow_service=getattr(workflow_adapter, "_service", None),
                automation_service=getattr(automation_adapter, "_service", None),
                sample_interval_seconds=sample_interval_seconds,
            )
            workspace_core.register_resource_closer(scenario_insight_adapter.close)
        except BaseException:
            workspace_core.close()
            raise
    from scenario_insight_bridge import ScenarioInsightBridge
    scenario_insight = ScenarioInsightBridge(scenario_insight_adapter)
    scenario_insight.bind_event_sources(automation_rules, workflow_center, device_monitor)
    install_scenario_navigation_guard(bridge, scenario_insight)
    plan_adapter = None
    history_adapter = None
    if options.dev_isolated_db and (options.dev_plan_lab or options.dev_workspace_execution_lab or options.dev_workspace_user_app_lab):
        from domain.plan_preview import PlanPreviewAdapter
        from domain.workspace_history import WorkspaceHistoryAdapter

        plan_adapter = PlanPreviewAdapter(
            workspace_core.editor.repository.workspace_service,
            workspace_core.editor.repository,
            workspace_core.editor,
        )
        history_adapter = WorkspaceHistoryAdapter(workspace_core.tasks.store)
    workspace_history = WorkspaceHistoryBridge(history_adapter)
    plan_preview = PlanPreviewBridge(plan_adapter)
    workspace_coordinator = None
    if plan_adapter is not None:
        from domain.workspace_coordination import WorkspaceCoordinator

        workspace_coordinator = WorkspaceCoordinator(
            workspace_core.editor,
            plan_adapter,
            workspace_history,
            plan_view_changed=plan_preview.notify_changed,
            workspace_status_changed=workspace_core.changed.emit,
        )
        workspace_core.set_coordinator(workspace_coordinator)
        plan_preview.set_coordinator(workspace_coordinator)

    user_application_adapter = None
    # Application registration is a supported product capability as well as
    # an explicitly isolated lab capability. Keep the product path independent
    # of the dev switch and never bind the product adapter to a lab fixture.
    user_application_enabled = bool(product_mode or options.dev_workspace_user_app_lab)
    if user_application_enabled:
        from domain.user_application_workspace_lab import UserSelectedApplicationAdapter
        try:
            user_application_adapter = UserSelectedApplicationAdapter(
                workspace_core.tasks, workspace_core.editor,
                None if product_mode else workspace_core._user_application_fixture,
                isolated_root=workspace_core.isolated_root,
                database_path=workspace_core.isolated_database_path,
                plan_adapter=plan_adapter,
            )
            if product_mode or options.dev_app_workspace_persistent:
                user_application_adapter.restore_registered_targets()
            workspace_core._user_application_adapter = user_application_adapter
            workspace_core.register_resource_closer(user_application_adapter.close)
        except Exception:
            workspace_core.close()
            raise
    from user_application_workspace_bridge import UserApplicationWorkspaceBridge
    user_application_bridge = UserApplicationWorkspaceBridge(user_application_adapter)
    from application_direct_launch_bridge import ApplicationDirectLaunchBridge
    application_direct_launch_adapter = None
    if user_application_adapter is not None:
        from domain.application_direct_launch import ApplicationDirectLaunchAdapter
        application_direct_launch_adapter = ApplicationDirectLaunchAdapter(
            workspace_core.tasks, user_application_adapter,
        )
        workspace_core.register_resource_closer(application_direct_launch_adapter.close)
    application_direct_launch = ApplicationDirectLaunchBridge(application_direct_launch_adapter)

    if options.dev_window_management:
        from domain.registered_application_windows import RegisteredApplicationWindowBackend
        from domain.window_switch_lab import WindowSwitchLabAdapter
        from window_switch_bridge import WindowSwitchLabBridge

        window_adapter = WindowSwitchLabAdapter(
            workspace_core.tasks, isolated_root=workspace_core.isolated_root, fixture=None,
            live_backend=RegisteredApplicationWindowBackend(user_application_adapter),
            application_adapter=user_application_adapter, workspace_core=workspace_core,
        )
        workspace_core.register_resource_closer(window_adapter.close)
        window_switch_lab = WindowSwitchLabBridge(window_adapter, bridge)

    workspace_execution_adapter = None
    if options.dev_workspace_execution_lab or options.dev_workspace_user_app_lab:
        from domain.workspace_execution_lab import WorkspaceExecutionLabAdapter
        workspace_execution_adapter = WorkspaceExecutionLabAdapter(
            workspace_core, plan_adapter, workspace_history,
            fixture_override=(workspace_core._user_application_fixture
                              if options.dev_workspace_user_app_lab else None),
            persistent_restore=options.dev_app_workspace_persistent,
        )
        workspace_core.set_execution_adapter(workspace_execution_adapter)
        if user_application_adapter is not None:
            workspace_core._user_application_adapter = user_application_adapter
    from workspace_execution_bridge import WorkspaceExecutionBridge
    workspace_execution = WorkspaceExecutionBridge(workspace_execution_adapter, plan_preview)
    if options.dev_workflow_lab and workflow_adapter is not None and workspace_execution_adapter is not None:
        workflow_center.bind_workspace_execution(workspace_execution_adapter)
    if options.dev_personal_skill_lab:
        from domain.personal_skill_lab import PersonalSkillLabAdapter
        skill_adapter = PersonalSkillLabAdapter.create_persistent(
            workspace_core, workspace_execution_adapter, workspace_coordinator,
        )
        workspace_core.register_resource_closer(skill_adapter.close)
        personal_skills.set_adapter(skill_adapter)
        personal_skills.bind_workspace_execution(workspace_execution)

    navigator = None
    if options.dev_isolated_db or product_mode:
        navigator = build_command_navigation(workspace_core, workspace_coordinator)
    command_nav = CommandNavigationBridge(navigator, workspace_core, bridge)
    bridge.add_navigation_guard(
        lambda: not (bridge.currentPage == "workspace"
                     and workspace_execution.adapter is not None
                     and workspace_execution.adapter.navigation_blocked)
    )
    bridge.add_navigation_guard(
        lambda: not application_direct_launch.navigationBlocked
    )
    workspace_core.install_navigation_guard(bridge)
    file_search_adapter = None
    file_rename_adapter = None
    file_task_history_adapter = None
    if options.dev_file_lab or options.dev_app_workspace_persistent:
        from domain.file_search import FileSearchAdapter
        from domain.file_task_history import FileTaskHistoryAdapter

        file_search_adapter = FileSearchAdapter(
            workspace_core.tasks,
            workspace_core.tasks.store,
            isolated_root=workspace_core.isolated_root,
            database_path=workspace_core.isolated_database_path,
            directory_registry=directory_registry,
            read_only_rename_preview=product_mode,
        )
        workspace_core.set_file_search_adapter(file_search_adapter)
        workspace_core.register_resource_closer(file_search_adapter.close)
        if options.dev_file_lab or product_mode:
            from domain.file_rename_preview import FileRenameRulePreferenceStore
            if product_mode:
                from domain.readonly_file_rename_preview import ReadOnlyAuthorizedRenamePreviewAdapter
                file_rename_adapter = ReadOnlyAuthorizedRenamePreviewAdapter(
                    workspace_core.tasks, file_search_adapter, directory_registry,
                    protected_roots=(workspace_core.isolated_root, preferences.store.root_dir),
                    rule_preference_store=FileRenameRulePreferenceStore(preferences.store.root_dir),
                )
            else:
                from domain.file_rename_preview import FileRenamePreviewAdapter
                file_rename_adapter = FileRenamePreviewAdapter(
                    workspace_core.tasks, workspace_core.tasks.store, file_search_adapter,
                    isolated_root=workspace_core.isolated_root,
                )
            workspace_core.register_resource_closer(file_rename_adapter.close)
        file_task_history_adapter = FileTaskHistoryAdapter(
            workspace_core.tasks.store, file_search_adapter,
            isolated_root=workspace_core.isolated_root,
        )
        workspace_core.register_resource_closer(file_task_history_adapter.close)
    file_search = FileSearchBridge(file_search_adapter, bridge)
    file_rename_preview = FileRenamePreviewBridge(file_rename_adapter, file_search, bridge)
    file_task_history = FileTaskHistoryBridge(file_task_history_adapter, file_search)
    from file_organization_product_bridge import create_file_organization_service
    from file_organization_product_bridge import FileOrganizationProductBridge
    file_organization = None
    file_organization_store = None
    try:
        file_organization, file_organization_store = (
            create_file_organization_service(
                profile_root=workspace_core.isolated_root,
                profile_id="product" if product_mode else "lab",
                search_adapter=file_search_adapter,
                directory_registry=directory_registry,
            )
            if product_mode or options.dev_app_workspace_persistent
            else (None, None)
        )
        if file_organization is None:
            file_organization = FileOrganizationProductBridge()
    except BaseException as startup_error:
        try:
            workspace_core.close()
        except BaseException as cleanup_error:
            startup_error.add_note(
                f"文件整理服务初始化失败后的工作空间资源清理也失败：{cleanup_error!r}"
            )
            raise startup_error from cleanup_error
        raise
    try:
        if file_organization_store is not None:
            # Register ownership before binding so any later startup failure can
            # release the sidecar through the workspace's established closer.
            workspace_core.register_resource_closer(file_organization_store.checkpoint_and_close)
        if (file_organization_store is not None
                and file_search_adapter is not None
                and file_search.adapter is file_search_adapter
                and bool(file_organization.serviceAvailable)):
            file_organization.bindSearchBridge(file_search)
    except BaseException as startup_error:
        cleanup_errors = []
        if file_organization is not None:
            try:
                file_organization.unbindSearchBridge()
            except BaseException as cleanup_error:
                cleanup_errors.append(cleanup_error)
            if file_organization_store is not None:
                try:
                    if not file_organization.closeSidecar():
                        raise RuntimeError("文件整理 sidecar 拒绝关闭。")
                except BaseException as cleanup_error:
                    cleanup_errors.append(cleanup_error)
        try:
            workspace_core.close()
        except BaseException as cleanup_error:
            cleanup_errors.append(cleanup_error)
        if cleanup_errors:
            startup_error.add_note(
                "启动失败后的资源清理存在错误："
                + "; ".join(repr(error) for error in cleanup_errors)
            )
            raise startup_error from cleanup_errors[0]
        raise
    from domain.favorites import FavoritesBridge, FavoritesStore
    favorites_store = FavoritesBridge(
        FavoritesStore(preferences.store.root_dir), workspace_core, personal_skills,
        application_adapter=user_application_adapter,
        directory_registry=directory_registry,
        file_search_adapter=file_search_adapter,
        legacy_store=(workspace_core.tasks.store if product_mode else None),
    )
    from domain.workspace_associations import WorkspaceAssociationBridge
    workspace_associations = WorkspaceAssociationBridge(
        workspace_core, favorites_store, clipboard_reader, navigator,
    )
    workspace_core.set_workspace_associations(workspace_associations)
    engine.rootContext().setContextProperty("preferences", preferences)
    engine.rootContext().setContextProperty("shell", bridge)
    engine.rootContext().setContextProperty("workspaceCore", workspace_core)
    engine.rootContext().setContextProperty("commandNav", command_nav)
    engine.rootContext().setContextProperty("planPreview", plan_preview)
    engine.rootContext().setContextProperty("workspaceExecution", workspace_execution)
    engine.rootContext().setContextProperty("workspaceUserApplication", user_application_bridge)
    engine.rootContext().setContextProperty("applicationDirectLaunch", application_direct_launch)
    engine.rootContext().setContextProperty("workspaceHistory", workspace_history)
    engine.rootContext().setContextProperty("fileSearch", file_search)
    engine.rootContext().setContextProperty("fileRenamePreview", file_rename_preview)
    engine.rootContext().setContextProperty("fileTaskHistory", file_task_history)
    engine.rootContext().setContextProperty("fileOrganization", file_organization)
    engine.rootContext().setContextProperty("deviceCore04", device_core04)
    engine.rootContext().setContextProperty("deviceMonitor", device_monitor)
    engine.rootContext().setContextProperty("appCatalog", app_catalog)
    engine.rootContext().setContextProperty("appLaunchPreview", app_launch_preview)
    engine.rootContext().setContextProperty("appExecution", app_execution_lab)
    engine.rootContext().setContextProperty("windowSwitchLab", window_switch_lab)
    engine.rootContext().setContextProperty("personalKnowledge", personal_knowledge)
    engine.rootContext().setContextProperty("clipboardReader", clipboard_reader)
    engine.rootContext().setContextProperty("skillCatalog", skill_catalog)
    engine.rootContext().setContextProperty("personalSkills", personal_skills)
    engine.rootContext().setContextProperty("favoritesStore", favorites_store)
    engine.rootContext().setContextProperty("workspaceAssociations", workspace_associations)
    engine.rootContext().setContextProperty("automationRules", automation_rules)
    engine.rootContext().setContextProperty("workflowCenter", workflow_center)
    engine.rootContext().setContextProperty("scenarioInsight", scenario_insight)
    qml_path = Path(__file__).resolve().parent / "qml" / "App.qml"
    lifecycle = SessionLifecycleCoordinator()
    for name, check in (
        ("workspace-core", workspace_core.prepareClose),
        ("file-search", file_search.prepareClose),
        ("clipboard", clipboard_reader.prepareClose),
        ("skill-catalog", skill_catalog.prepareClose),
        ("workspace-execution", workspace_execution.prepareClose),
        ("application-launch", app_launch_preview.prepareClose),
        ("application-execution", app_execution_lab.prepareClose),
        ("application-direct-launch", application_direct_launch.prepareClose),
        ("window-switch", window_switch_lab.prepareClose),
        ("device-monitor", device_monitor.prepareClose),
        ("personal-knowledge", personal_knowledge.prepareClose),
        ("personal-skills", personal_skills.prepareClose),
        ("workflow", workflow_center.prepareClose),
        ("scenario-insight", scenario_insight.prepareClose),
        ("file-organization", file_organization.prepareClose),
        # This is the last gate because an allowed result stops the timer.
        ("automation", automation_rules.prepareClose),
    ):
        lifecycle.add_check(name, check)

    def close_clipboard() -> bool:
        if not clipboard_reader.close():
            raise RuntimeError("剪贴板本地操作尚未完成；业务数据库仍保持打开。")
        return True

    def close_personal_knowledge() -> bool:
        if not personal_knowledge.close():
            raise RuntimeError("私人资料仍有未解决状态或工作线程；隔离资源尚未关闭。")
        return True

    def close_workspace_resource_owner() -> bool:
        if workspace_core.close() is False:
            raise RuntimeError("工作空间资源所有者拒绝关闭；隔离数据库仍保留。")
        return True

    lifecycle.add_closer("clipboard", close_clipboard)
    lifecycle.add_closer("application-direct-launch", application_direct_launch.close)
    lifecycle.add_closer("application-catalog", app_catalog.invalidateOnShutdown)
    lifecycle.add_closer("application-launch", app_launch_preview.invalidateOnShutdown)
    lifecycle.add_closer("application-execution", app_execution_lab.invalidateOnShutdown)
    def close_device_monitor() -> bool:
        device_monitor.shutdown()
        return True

    lifecycle.add_closer("device-monitor", close_device_monitor)
    lifecycle.add_closer("scenario-insight", scenario_insight.shutdown)
    lifecycle.add_closer("plan-preview", plan_preview.shutdown)
    lifecycle.add_closer("file-rename-preview", file_rename_preview.shutdown)
    lifecycle.add_closer("file-search", file_search.shutdown)
    lifecycle.add_closer("file-task-history", file_task_history.shutdown)
    lifecycle.add_closer("file-organization", file_organization.closeSidecar)
    lifecycle.add_closer("personal-knowledge", close_personal_knowledge)
    # The isolated resource owner also retains these idempotent closers for
    # initialization failures. Stop consumers before closing their shared store.
    if automation_adapter is not None:
        lifecycle.add_closer("automation-rules", automation_adapter.close)
    if workflow_adapter is not None:
        lifecycle.add_closer("workflow-center", workflow_adapter.close)
    if window_adapter is not None:
        lifecycle.add_closer("window-switch", window_adapter.close)
    lifecycle.add_closer("workspace-resource-owner", close_workspace_resource_owner)

    def close_resources() -> bool:
        result = lifecycle.close()
        if not result.success:
            print(
                f"V2 关闭协调停在 {result.component or result.state}；相关数据和资源仍保持打开。",
                file=sys.stderr,
            )
            return False
        return True

    shutdown = DeferredDeviceShutdown(
        app,
        history_bridge=device_history,
        device_core04_bridge=device_core04,
        close_resources=close_resources,
        pause_sampling=device_monitor.pauseMonitoring,
        begin_resource_shutdown=personal_knowledge.beginShutdown,
        resources_ready=lambda: personal_knowledge.shutdownReady,
        preflight=lambda: lifecycle.prepare_close().success,
        parent=app,
    )

    def restore_window_after_shutdown_failure(message: str) -> None:
        roots = engine.rootObjects()
        if not roots:
            return
        root = roots[0]
        restore = getattr(root, "restoreAfterShutdownFailure", None)
        if callable(restore):
            restore(str(message))
            return
        root.setProperty("shutdownStatus", str(message))
        root.show()

    shutdown.cleanupFailed.connect(restore_window_after_shutdown_failure)
    shutdown.waitingTooLong.connect(
        lambda: print("V2 仍在等待只读任务退出；隔离数据库及临时目录保持打开。", file=sys.stderr)
    )
    app.lastWindowClosed.connect(shutdown.request_shutdown)
    qml_diagnostics = []
    engine.warnings.connect(lambda warnings: qml_diagnostics.extend(
        error.toString() for error in warnings
    ))
    try:
        engine.load(QUrl.fromLocalFile(str(qml_path)))
        if not engine.rootObjects():
            detail = f"QML load failed: {qml_path}\n" + "\n".join(qml_diagnostics)
            logging.error("%s", detail)
            recorded = _record_frozen_startup_diagnostic(RuntimeError(detail))
            message = "掌灯界面未能加载，本次启动已停止。请使用经过核验的安装包或联系支持。"
            if recorded:
                message += "\n诊断记录已保存在本机应用数据中的 ZhangdengV26-Diagnostics 文件夹。"
            _display_startup_message("无法打开掌灯界面", message)
            return 2
        if options.dev_window_size is not None:
            root = engine.rootObjects()[0]
            resize = getattr(root, "resize", None)
            if resize is None:
                print("QML root does not expose a resizable window", file=sys.stderr)
                return 3
            resize(*options.dev_window_size)
        return app.exec()
    finally:
        if not shutdown.complete:
            device_monitor.pauseMonitoring()
            if not shutdown.wait_bounded_and_close(250):
                print(
                    "V2 关闭等待超过有限收尾窗口；未关闭工作线程依赖的临时数据库或目录。",
                    file=sys.stderr,
                )


if __name__ == "__main__":
    raise SystemExit(main())

