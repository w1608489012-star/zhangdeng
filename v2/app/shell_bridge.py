"""Qt-facing adapter for the SHELL01 in-memory domain state."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import QObject, Property, Signal, Slot

from domain.workspace_state import ROUTES, WorkspaceState, load_fixture

SessionMode = Literal["demo", "product", "isolated_workspace", "isolated_planlab", "isolated_workspace_execution_lab", "isolated_workspace_user_app_lab", "isolated_persistent_app_workspace", "isolated_filelab", "isolated_devicelab", "isolated_applab", "isolated_app_execution_lab", "isolated_windowlab", "isolated_knowledgelab", "isolated_skilllab", "isolated_automationlab", "isolated_automation_manual_run_lab", "isolated_automation_once_schedule_lab", "isolated_workflowlab", "isolated_workflow_manual_run_lab"]

_SESSION_MODE_COPY: dict[SessionMode, tuple[str, str, str]] = {
    "demo": (
        "演示数据",
        "当前展示合成示例，仅保存在内存；不连接正式用户数据库、不读取个人文件，也不授权或执行。",
        "内存中的合成示例",
    ),
    "product": (
        "本地模式",
        "本地数据用于保存工作空间、应用登记、文件授权、设备历史、技能、自动化和工作流记录；私人资料保存在独立私人资料库。"
        "不会自动启动应用、运行工作流、派发定时规则或开始设备监测；剪贴板只在你明确操作时读取。各项实际操作仍须经过对应授权和确认。",
        "本地持久化 · 按需操作 · 不自动执行",
    ),
    "isolated_workspace": (
        "临时测试数据",
        "当前使用临时测试数据库。保存会写入本次会话的临时工作空间数据；正常退出后清理，"
        "崩溃时不保证清理，也不能作为持久审计。"
        "未连接正式用户数据库，不访问个人文件，不授权或执行。",
        "临时数据库 · 保存有写入",
    ),
    "isolated_planlab": (
        "启动前计划实验",
        "当前使用临时测试数据库。保存配置会写入临时工作空间数据；显式生成或取消计划会写入任务、计划和审计记录；"
        "正常退出后清理；崩溃时不保证清理，也不能作为持久审计。"
        "未连接正式用户数据库，不访问个人文件，不授权、不执行。",
        "预览写入临时记录 · 不执行",
    ),
    "isolated_workspace_execution_lab": (
        "临时测试模式 · 固定目标启动",
        "本次使用临时数据和固定测试目标。只有保存工作空间、逐项核对并明确确认后，才会使用本次单次许可创建一个无害的本机测试进程；进程会短时运行后自然退出。任务和相关记录仅保存在本次临时数据中，关闭前需核对进程与结果。不会运行其他应用、打开目录或访问个人文件，也不会连接本地正式数据。",
        "固定测试目标 · 需逐项确认 · 关闭前核对",
    ),
    "isolated_workspace_user_app_lab": (
        "临时测试模式 · 本机应用",
        "当前使用临时数据与本次明确选择的本机 .exe。目标登记、许可和工作空间仅保留到本次测试会话；重新启动后须重新登记并核对。不会连接本地正式数据，也不会扫描目录。",
        "临时数据 · 明确选择 · 不恢复旧确认",
    ),
    "isolated_persistent_app_workspace": (
        "临时测试模式 · 本机应用工作空间",
        "当前使用隔离测试数据保存应用登记、许可、工作空间与历史。每次启动都会重新核对文件身份和权限；旧确认不会恢复，也不会自动启动应用。只有你明确选择并再次确认后，才会启动目标。",
        "隔离测试数据 · 每次重新核对 · 不自动启动",
    ),
    "isolated_filelab": (
        "临时测试模式 · 文件搜索",
        "当前使用临时数据与示例目录；启动时登记示例目录及各自许可状态。只有你明确搜索时才会扫描文件名和基本信息，并记录本次搜索。"
        "仅对单独标明可预览的示例目录生成重命名建议；不会读取文件正文、执行重命名或修改文件。"
        "正常退出后清理临时记录；意外关闭时不保证清理，也不能作为长期记录。本地正式目录与数据未接入。",
        "示例目录 · 搜索与预览只留本次记录",
    ),
    "isolated_applab": (
        "临时测试模式 · 应用与权限",
        "当前使用临时数据与不可运行的示例应用；明确登记、许可变更或启停会留下本次记录。"
        "不会扫描真实应用、连接正式数据库、启动程序或访问其他文件；正常退出后清理，崩溃时不保证清理。",
        "示例应用 · 临时许可记录 · 不启动",
    ),
    "isolated_app_execution_lab": (
        "临时测试模式 · 应用启动模拟",
        "当前使用临时数据与不可运行的示例应用文件。明确确认后，会记录固定模拟结果；不会调用真实启动器、创建进程、激活窗口或扫描系统应用。正常退出后清理临时记录；意外关闭时不保证清理。",
        "示例应用 · 模拟结果 · 不启动程序",
    ),
    "isolated_windowlab": (
        "临时测试模式 · 运行窗口",
        "当前使用临时数据、示例工作空间和固定窗口模拟项；仅在你明确刷新时显示示例窗口。确认后会记录模拟任务并显示模拟结果。不会枚举真实桌面、恢复或激活真实窗口、启动进程或连接本地正式数据；正常退出后清理临时记录。",
        "示例窗口 · 模拟结果 · 不操作真实桌面",
    ),
    "isolated_devicelab": (
        "临时测试模式 · 设备监测",
        "当前使用临时数据，默认不采集。只有你明确开始监测或刷新档案后，才读取本机只读指标，并写入本次临时数据。正常退出后清理；不访问个人文件、不联网、不执行诊断、程序启动或文件操作。",
        "本机只读采样 · 临时保存",
    ),
    "isolated_knowledgelab": (
        "临时测试模式 · 私人闪记",
        "当前使用独立的临时私人资料；只有进入闪记页或明确操作时才读取与写入。"
        "内容仅保留在本次测试会话；正常退出后清理，意外关闭时不保证清理。"
        "请勿录入真实私人信息；不读取剪贴板、不扫描文件、不联网、不写任务或许可记录。",
        "临时私人资料 · 不连接正式个人资料",
    ),
    "isolated_skilllab": (
        "临时测试模式 · 个人技能卡",
        "当前使用临时数据、专用技能卡 JSON 和固定示例目标。此模式登记不可运行的示例应用与示例目录，并记录用于身份和状态核对的临时许可。技能卡只能生成新的工作空间配置；不会启动应用、打开目录、执行工作流或读取本地私人资料。正常退出后清理；意外关闭时不保证清理。",
        "示例技能卡 · 只生成工作空间配置",
    ),
    "isolated_automationlab": (
        "临时测试模式 · 自动化规则",
        "当前使用临时数据，仅保存受限的规则配置；自动化总开关及每条规则均保持关闭。"
        "不会调度、触发规则、创建运行记录、发送通知、启动应用或执行工作流；正常退出后清理。"
        "正式规则数据库未接入。",
        "临时规则配置 · 禁用 · 不执行",
    ),
    "isolated_automation_manual_run_lab": (
        "临时测试模式 · 自动化手动运行",
        "当前使用临时数据。仅在你逐次手动触发并具备许可后，才处理本地记录或隔离历史摘要。不会自动安排任务、启动应用、操作文件或运行工作流；不会访问本地正式规则或数据。",
        "每次由你确认 · 不自动安排",
    ),
    "isolated_automation_once_schedule_lab": (
        "临时测试模式 · 一次性定时规则",
        "当前使用临时数据，仅允许一条本机一次性日程。必须分别明确允许自动化总开关和该规则。允许规则前会显示完整说明：到点后将自动处理获准的本地记录或隔离历史摘要，无需再次点击。只在程序运行期间等待日程；不会补做停机期间错过的事项。不会联网、启动应用、操作文件或连接本地正式规则数据。",
        "临时数据 · 一条本机日程 · 需分别确认许可",
    ),
    "isolated_workflowlab": (
        "临时测试模式 · 工作流配置",
        "当前使用临时数据；仅保存经过本地检查的步骤配置。新建配置始终停用且未经授权，不会审批、安排或运行工作流，也不会创建运行任务或启动应用。正常退出后清理临时记录；本地正式工作流数据未接入。",
        "临时工作流配置 · 禁用 · 不执行",
    ),
    "isolated_workflow_manual_run_lab": (
        "临时测试模式 · 工作流手动运行",
        "当前使用临时数据。只有经过明确许可和再次手动确认后，才处理设备状态、诊断摘要和执行摘要这三类本地步骤；不会启用自动安排、自动触发、应用启动、文件操作或工作空间启动。正常退出后清理临时记录。",
        "临时工作流 · 明确许可 · 手动运行 · 仅本地步骤",
    ),
}


class ShellBridge(QObject):
    changed = Signal()
    currentPageChanged = Signal()
    navigationBlocked = Signal(str, str)
    deviceHistoryChanged = Signal()

    def __init__(self, session_mode: SessionMode = "demo"):
        super().__init__()
        if session_mode not in _SESSION_MODE_COPY:
            raise ValueError(f"unsupported V2 session mode: {session_mode}")
        self._session_mode: SessionMode = session_mode
        self.fixture = load_fixture()
        self.workspace = WorkspaceState.from_fixture(self.fixture)
        if session_mode == "product":
            self.workspace.status = "掌灯已启动；各项服务状态请在相应页面核对。"
        elif session_mode == "demo":
            self.workspace.status = "演示模式：仅展示示例数据，不会保存或执行。"
        else:
            self.workspace.status = "临时测试模式：仅使用隔离数据，不读取正式资料。"
        self._current_page = "home"
        self._navigation_guard = None
        self._navigation_guards: dict[int, object] = {}
        self._navigation_guard_revision = 0
        self._prepared_navigation: tuple[str, str, int] | None = None
        self._device_monitor = None
        self._device_history = None

    @Property(str, notify=changed)
    def sessionMode(self) -> str:
        return self._session_mode

    @Property(str, notify=changed)
    def modeLabel(self) -> str:
        return _SESSION_MODE_COPY[self._session_mode][0]

    @Property(str, notify=changed)
    def modeNotice(self) -> str:
        return _SESSION_MODE_COPY[self._session_mode][1]

    @Property(str, notify=changed)
    def sidebarModeNotice(self) -> str:
        return _SESSION_MODE_COPY[self._session_mode][2]

    @Property(str, notify=currentPageChanged)
    def currentPage(self) -> str:
        return self._current_page

    @Property(str, notify=changed)
    def status(self) -> str:
        return self.workspace.status

    @Property(str, notify=changed)
    def workspaceName(self) -> str:
        return self.workspace.draft_name

    @Property(str, notify=changed)
    def workspaceDescription(self) -> str:
        return self.workspace.draft_description

    @Property("QVariantList", notify=changed)
    def workspaceTargets(self) -> list[str]:
        return list(self.workspace.draft_targets)

    @Property(str, notify=changed)
    def savedName(self) -> str:
        return self.workspace.saved.name

    @Property(str, notify=changed)
    def savedDescription(self) -> str:
        return self.workspace.saved.description

    @Property("QVariantList", notify=changed)
    def savedTargets(self) -> list[str]:
        return list(self.workspace.saved.targets)

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return self.workspace.dirty

    @Property(int, notify=changed)
    def revision(self) -> int:
        return self.workspace.revision

    @Property(bool, notify=changed)
    def hasPreview(self) -> bool:
        return self.workspace.preview is not None

    @Property(bool, notify=changed)
    def previewHasDirtyWarning(self) -> bool:
        return self.workspace.preview_has_dirty_warning

    @Property(int, notify=changed)
    def previewRevision(self) -> int:
        return self.workspace.preview_revision or 0

    @Property(str, notify=changed)
    def previewName(self) -> str:
        return self.workspace.preview.name if self.workspace.preview else ""

    @Property(str, notify=changed)
    def previewDescription(self) -> str:
        return self.workspace.preview.description if self.workspace.preview else ""

    @Property("QVariantList", notify=changed)
    def previewTargets(self) -> list[str]:
        return list(self.workspace.preview.targets) if self.workspace.preview else []

    @Property(str, notify=changed)
    def homeDeviceStatus(self) -> str:
        return self.fixture["home"]["device_status"]

    @Property(bool, notify=changed)
    def deviceEnabled(self) -> bool:
        return bool(self._device_monitor and self._device_monitor.enabled)

    @Property(str, notify=changed)
    def deviceModeNotice(self) -> str:
        if self._device_monitor is not None:
            return self._device_monitor.modeNotice
        return ("默认演示模式不会自动读取设备数据。" if self._session_mode == "demo"
                else "当前实验未启用设备采样。")

    @Property(str, notify=changed)
    def deviceState(self) -> str:
        return self._device_monitor.state if self._device_monitor is not None else "idle"

    @Property(str, notify=changed)
    def deviceStateText(self) -> str:
        return {
            "idle": "尚未开始",
            "waiting": "等待首个样本",
            "monitoring": "正在监测",
            "paused": "已暂停",
            "failed": "采样失败",
            "closed": "已关闭",
        }.get(self.deviceState, "状态未知")

    @Property(str, notify=changed)
    def deviceStatusSummary(self) -> str:
        if self._device_monitor is not None:
            return self._device_monitor.statusSummary
        return ("当前会话未连接设备数据；演示模式不会自动采样。"
                if self._session_mode == "demo" else "当前实验没有启用设备采样。")

    @Property(bool, notify=changed)
    def deviceMonitoring(self) -> bool:
        return bool(self._device_monitor and self._device_monitor.monitoring)

    @Property(int, notify=changed)
    def deviceIntervalSeconds(self) -> int:
        return self._device_monitor.intervalSeconds if self._device_monitor is not None else 10

    @Property(int, notify=changed)
    def deviceSampleCount(self) -> int:
        return self._device_monitor.sampleCount if self._device_monitor is not None else 0

    @Property(float, notify=changed)
    def deviceSampleDurationMs(self) -> float:
        return self._device_monitor.lastSampleDurationMs if self._device_monitor is not None else 0.0

    @Property(str, notify=changed)
    def deviceLastSampleTime(self) -> str:
        return self._device_monitor.lastSampleTime if self._device_monitor is not None else "尚无采样"

    @Property(str, notify=changed)
    def deviceCpuText(self) -> str:
        return self._device_monitor.cpuText if self._device_monitor is not None else "等待采样"

    @Property(str, notify=changed)
    def deviceFrequencyText(self) -> str:
        return self._device_monitor.frequencyText if self._device_monitor is not None else "等待采样"

    @Property(str, notify=changed)
    def deviceMemoryText(self) -> str:
        return self._device_monitor.memoryText if self._device_monitor is not None else "等待采样"

    @Property(str, notify=changed)
    def deviceMemoryTotalText(self) -> str:
        return self._device_monitor.memoryTotalText if self._device_monitor is not None else "等待采样"

    @Property(str, notify=changed)
    def devicePowerText(self) -> str:
        return self._device_monitor.powerText if self._device_monitor is not None else "等待采样"

    @Property(str, notify=changed)
    def deviceUnavailableSummary(self) -> str:
        return self._device_monitor.unavailableSummary if self._device_monitor is not None else "尚无采样。"

    @Property(str, notify=changed)
    def deviceProfileStatus(self) -> str:
        return self._device_monitor.profileStatus if self._device_monitor is not None else "尚未刷新设备档案。"

    @Property("QVariantList", notify=changed)
    def deviceProfileFacts(self) -> list[dict[str, str]]:
        return self._device_monitor.profileFacts if self._device_monitor is not None else []

    @Property(bool, notify=deviceHistoryChanged)
    def deviceHistoryEnabled(self) -> bool:
        return bool(self._device_history and self._device_history.enabled)

    @Property(bool, notify=deviceHistoryChanged)
    def deviceHistoryLoading(self) -> bool:
        return bool(self._device_history and self._device_history.loading)

    @Property(str, notify=deviceHistoryChanged)
    def deviceHistoryStatus(self) -> str:
        return self._device_history.status if self._device_history is not None else "当前会话未启用设备历史。"

    @Property(str, notify=deviceHistoryChanged)
    def deviceHistoryStatusCode(self) -> str:
        return self._device_history.statusCode if self._device_history is not None else "disconnected"

    @Property(str, notify=deviceHistoryChanged)
    def deviceHistorySourceLabel(self) -> str:
        return self._device_history.sourceLabel if self._device_history is not None else "当前模式未启用设备历史"

    @Property("QVariantMap", notify=deviceHistoryChanged)
    def deviceTrendSummary(self) -> dict:
        return self._device_history.trendSummary if self._device_history is not None else {}

    @Property("QVariantList", notify=deviceHistoryChanged)
    def deviceHealthCases(self) -> list[dict]:
        return self._device_history.healthCases if self._device_history is not None else []

    @Property(bool, notify=deviceHistoryChanged)
    def deviceHistorySummaryLimited(self) -> bool:
        return bool(self._device_history and self._device_history.healthCasesLimited)

    @Property(bool, notify=deviceHistoryChanged)
    def deviceHistoryDataFresh(self) -> bool:
        return bool(self._device_history and self._device_history.dataFresh)

    @Property("QVariantMap", notify=deviceHistoryChanged)
    def deviceHealthDetail(self) -> dict:
        return self._device_history.selectedHealthDetail if self._device_history is not None else {}

    @Property(str, notify=deviceHistoryChanged)
    def deviceHealthSelectedToken(self) -> str:
        return self._device_history.selectedHealthToken if self._device_history is not None else ""

    @Property(str, notify=changed)
    def deviceHealthOperationStatus(self) -> str:
        return (
            self._device_monitor.healthOperationStatus
            if self._device_monitor is not None else
            "当前会话未启用人工设备观察记录。"
        )

    def attach_device_history(self, history) -> None:
        if self._device_history is not None and self._device_history is not history:
            try:
                self._device_history.changed.disconnect(self.deviceHistoryChanged.emit)
            except (RuntimeError, TypeError):
                pass
        self._device_history = history
        if history is not None:
            history.changed.connect(self.deviceHistoryChanged.emit)
        self.changed.emit()

    @Slot()
    def refreshDeviceHistory(self) -> None:
        if self._device_history is not None:
            self._device_history.refresh()

    @Slot(bool)
    def setDeviceHistoryPageActive(self, active: bool) -> None:
        if self._device_history is not None:
            self._device_history.setHistoryPageActive(active)

    @Slot(str)
    def selectDeviceHealthCase(self, token: str) -> None:
        if self._device_history is not None:
            self._device_history.selectHealthCase(token)

    @Slot()
    def clearDeviceHealthDetail(self) -> None:
        if self._device_history is not None:
            self._device_history.clearHealthDetail()

    @Slot(str, str)
    def setDeviceHealthNoteDraft(self, case_token: str, text: str) -> None:
        if self._device_history is not None:
            self._device_history.setHealthNoteDraft(case_token, text)

    @Slot(str, result=str)
    def deviceHealthNoteDraft(self, case_token: str) -> str:
        if self._device_history is None:
            return ""
        return self._device_history.healthNoteDraft(case_token)

    @Slot(str, str, str, str, result=bool)
    def saveDeviceObservation(
        self, title: str, category: str, details: str, observation_note: str
    ) -> bool:
        if self._device_monitor is None:
            return False
        success = self._device_monitor.createManualObservation(
            title, category, details, observation_note
        )
        case_id = self._device_monitor.take_last_created_case_id()
        if case_id is not None and self._device_history is not None:
            self._device_history.refresh_after_save(case_id)
        self.changed.emit()
        return success

    @Slot(str, str, str, result=bool)
    def addDeviceHealthNote(self, case_token: str, note_kind: str, content: str) -> bool:
        case_id = (
            self._device_history.case_id_for_token(case_token)
            if self._device_history is not None else None
        )
        if case_id is None or self._device_monitor is None:
            if self._device_monitor is not None:
                self._device_monitor.report_health_operation_status(
                    "所选记录已过期或未读入详情；没有添加笔记，请重新选择后重试。"
                )
            self.changed.emit()
            return False
        success = self._device_monitor.append_health_note_internal(case_id, note_kind, content)
        if success and self._device_history is not None:
            self._device_history.clearHealthNoteDraftForCase(case_id)
            self._device_history.refresh_after_save(case_id)
        self.changed.emit()
        return success

    @Slot(str, str, result=bool)
    def confirmDeviceHealthQuestion(self, case_token: str, note_token: str) -> bool:
        identity = (
            self._device_history.note_id_for_token(case_token, note_token)
            if self._device_history is not None else None
        )
        if identity is None or self._device_monitor is None:
            if self._device_monitor is not None:
                self._device_monitor.report_health_operation_status(
                    "问题或记录选择已过期；没有写入。请重新读取详情。"
                )
            self.changed.emit()
            return False
        note_id, case_id = identity
        success = self._device_monitor.confirm_health_question_internal(case_id, note_id)
        if success and self._device_history is not None:
            self._device_history.refresh_after_save(case_id)
        self.changed.emit()
        return success

    @Slot(str, result=bool)
    def resolveDeviceHealthCase(self, case_token: str) -> bool:
        case_id = (
            self._device_history.case_id_for_token(case_token)
            if self._device_history is not None else None
        )
        if case_id is None or self._device_monitor is None:
            if self._device_monitor is not None:
                self._device_monitor.report_health_operation_status(
                    "所选记录已过期；没有修改状态。请重新读取详情。"
                )
            self.changed.emit()
            return False
        success = self._device_monitor.resolve_health_case_internal(case_id)
        if success and self._device_history is not None:
            self._device_history.refresh_after_save(case_id)
        self.changed.emit()
        return success

    def attach_device_monitor(self, monitor) -> None:
        if self._device_monitor is not None and self._device_monitor is not monitor:
            try:
                self._device_monitor.changed.disconnect(self.changed.emit)
            except (RuntimeError, TypeError):
                pass
        self._device_monitor = monitor
        if monitor is not None:
            monitor.changed.connect(self.changed.emit)
        self.changed.emit()

    @Slot()
    def startDeviceMonitoring(self) -> None:
        if self._device_monitor is not None:
            self._device_monitor.startMonitoring()

    @Slot()
    def pauseDeviceMonitoring(self) -> None:
        if self._device_monitor is not None:
            self._device_monitor.pauseMonitoring()

    @Slot()
    def refreshDeviceProfile(self) -> None:
        if self._device_monitor is not None:
            self._device_monitor.refreshProfile()

    @Property(str, notify=changed)
    def homeRunStatus(self) -> str:
        return self.fixture["home"]["run_status"]

    @Property(str, notify=changed)
    def homeRecentStatus(self) -> str:
        return self.fixture["home"]["recent_status"]

    @Slot(str, result=bool)
    def navigate(self, route: str) -> bool:
        if route not in ROUTES:
            return False
        if route != self._current_page and not self._allow_navigation(route):
            self.navigationBlocked.emit(self._current_page, route)
            return False
        self._current_page = route
        self._prepared_navigation = None
        self.currentPageChanged.emit()
        self.changed.emit()
        return True

    def _allow_navigation(self, route: str) -> bool:
        guards = ([self._navigation_guard] if self._navigation_guard is not None else [])
        guards.extend(self._navigation_guards.values())
        for guard in tuple(guards):
            try:
                if not bool(guard()):
                    return False
            except Exception:
                # Navigation safety checks fail closed.
                return False
        return True

    @Slot(str, result=bool)
    def prepare_navigation(self, route: str) -> bool:
        """Run the page-leave guard before a bridge performs its own state change."""
        if route not in ROUTES:
            return False
        if route == self._current_page:
            self._prepared_navigation = (self._current_page, route, self._navigation_guard_revision)
            return True
        if not self._allow_navigation(route):
            self._prepared_navigation = None
            self.navigationBlocked.emit(self._current_page, route)
            return False
        self._prepared_navigation = (self._current_page, route, self._navigation_guard_revision)
        return True

    @Slot(str, result=bool)
    def prepare_retarget_navigation(self, route: str) -> bool:
        """Run page guards before changing the selected object on the same route."""
        if route not in ROUTES or route != self._current_page:
            return False
        if not self._allow_navigation(route):
            self._prepared_navigation = None
            self.navigationBlocked.emit(self._current_page, route)
            return False
        self._prepared_navigation = (self._current_page, route, self._navigation_guard_revision)
        return True

    @Slot(str, result=bool)
    def navigate_prepared(self, route: str) -> bool:
        """Commit one immediately prechecked navigation without re-running guards."""
        prepared = self._prepared_navigation
        self._prepared_navigation = None
        if (route not in ROUTES or prepared is None
                or prepared != (self._current_page, route, self._navigation_guard_revision)):
            return False
        self._current_page = route
        self.currentPageChanged.emit()
        self.changed.emit()
        return True

    def set_navigation_guard(self, guard) -> None:
        """Install a narrow owner-side check before leaving a stateful page."""
        self._navigation_guard = guard
        self._navigation_guard_revision += 1
        self._prepared_navigation = None

    def add_navigation_guard(self, guard):
        """Compose a removable owner guard without allowing duplicate registration."""
        if guard is None:
            return lambda: None
        key = id(guard)
        existing = self._navigation_guards.get(key)
        if existing is guard:
            return lambda: None
        self._navigation_guards[key] = guard
        self._navigation_guard_revision += 1
        self._prepared_navigation = None
        removed = False

        def remove() -> None:
            nonlocal removed
            if removed:
                return
            removed = True
            if self._navigation_guards.get(key) is guard:
                del self._navigation_guards[key]
                self._navigation_guard_revision += 1
                self._prepared_navigation = None

        return remove

    @Slot(str)
    def editName(self, value: str) -> None:
        self.workspace.edit_name(value)
        self.changed.emit()

    @Slot(str)
    def editDescription(self, value: str) -> None:
        self.workspace.edit_description(value)
        self.changed.emit()

    @Slot(int, str)
    def editTarget(self, index: int, value: str) -> None:
        self.workspace.edit_target(index, value)
        self.changed.emit()

    @Slot(int, int)
    def moveTarget(self, index: int, offset: int) -> None:
        self.workspace.move_target(index, offset)
        self.changed.emit()

    @Slot()
    def saveWorkspace(self) -> None:
        self.workspace.save()
        self.changed.emit()

    @Slot()
    def previewWorkspace(self) -> None:
        self.workspace.preview_saved()
        self.changed.emit()
