"""Start the SHELL01 Qt Quick application in a visible desktop session."""

from __future__ import annotations

import sys
from pathlib import Path
import argparse
import re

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
                         window_management_lab: bool = False) -> SessionMode:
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
      