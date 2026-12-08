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
        "本地产品会话",
        "当前使用掌灯 V2 专属本地数据。工作空间、应用登记、文件授权、设备历史、私人资料、技能、自动化和工作流共用受控会话；私人资料仍使用独立数据库。"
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
        "固定目标工作空间启动实验",
        "本次使用全新临时 SQLite 和固定测试目标。只有保存工作空间、生成逐项预检并明确确认后，V1 才会消费一次授权并创建一个无害本地测试进程；进程只短时运行后自然退出。任务、计划、事件和权限审计只存在于本次临时数据库，关闭前需核对进程与结果。不会运行其他应用、打开目录、访问个人文件或连接正式数据库。",
        "固定合成目标 · V1 授权启动 · 关闭前核验",
    ),
    "isolated_workspace_user_app_lab": (
        "临时本机应用实验",
        "当前使用临时 SQLite 与本次明确选择的本机 .exe。目标登记、权限和工作空间仅保留到本次隔离会话；重新启动后须重新登记并核验。未连接正式用户数据库，不扫描目录。",
        "临时数据库 · 明确选择 · 不恢复旧确认",
    ),
    "isolated_persistent_app_workspace": (
        "本机应用工作空间持久化实验",
        "当前使用 V2 专属本地数据库保存应用登记、授权事实、工作空间与历史。每次启动都会重新核对文件身份和权限；旧确认不会恢复，也不会自动启动应用。仅在用户明确选择并再次确认后，V1 才可启动目标。",
        "V2 专属本地数据 · 每次重新核验 · 不自动启动",
    ),
    "isolated_filelab": (
        "临时文件搜索实验",
        "当前使用专属临时数据库与合成目录；初始化会登记合成目录及各自授权状态。显式搜索才会扫描文件名和元数据，"
        "并写入临时任务与搜索审计；只有单独标明可预览的合成目录，才允许显式生成 V1 重命名预览，"
        "其任务、计划和取消审计写入同一临时数据库。不会读取正文、确认执行或修改文件。"
        "正常退出后清理；崩溃时不保证清理，也不能作为持久审计。正式用户目录与正式数据库未接入。",
        "合成目录 · 搜索与预览写临时记录",
    ),
    "isolated_applab": (
        "应用与权限隔离实验",
        "当前使用专属临时数据库与不可运行的合成应用样例；显式登记、重新授权、停用或启用会写入临时授权记录。"
        "不会扫描真实应用、连接正式数据库、启动程序或访问其他文件；正常退出后清理，崩溃时不保证清理。",
        "合成应用 · 权限记录写临时库 · 不启动",
    ),
    "isolated_app_execution_lab": (
        "应用模拟执行实验",
        "当前使用隔离临时数据库与不可运行的合成应用文件。明确确认后，V1 会消费一次性授权并记录固定测试替身的模拟结果；"
        "不会调用真实启动器、创建进程、激活窗口、扫描系统应用或接入正式数据。正常退出后临时记录清理；异常退出不保证清理。",
        "合成应用 · 固定替身 · 不启动程序",
    ),
    "isolated_windowlab": (
        "运行窗口隔离实验",
        "当前使用隔离临时数据库、合成工作空间和固定窗口替身；仅显式刷新合成窗口列表。确认后由 V1 一次性授权链记录任务，再由固定替身返回模拟结果。不会枚举真实桌面、恢复或激活真实窗口、启动进程或接入正式数据；正常退出后临时记录清理。",
        "合成窗口 · 固定替身 · 不操作真实桌面",
    ),
    "isolated_devicelab": (
        "设备监测实验",
        "当前使用临时隔离数据库；默认不采集。只有显式开始监测或刷新档案后，才读取 V1 本机只读指标与设备事实，"
        "并写入本次临时数据库。正常退出后清理；不访问个人文件、不联网、不执行诊断、程序启动或文件操作。",
        "本机只读采样 · 写入临时数据",
    ),
    "isolated_knowledgelab": (
        "私人闪记隔离实验",
        "当前使用与主业务数据库分离的临时私人资料库；只有进入闪记页或显式操作时才读取与写入。"
        "内容仅保留在本次隔离私库和当前页面内存；正常退出后清理，异常退出不保证清理。"
        "请勿录入真实私人信息；不读取剪贴板、不扫描文件、不联网、不写任务或授权记录。",
        "本次临时私人库 · 不接入个人资料",
    ),
    "isolated_skilllab": (
        "个人技能卡隔离实验",
        "当前使用临时隔离数据库、专属技能卡 JSON 和固定合成目标。启动此实验会登记不可运行的合成应用与合成目录，并在临时库预置对应 V1 权限记录；这些记录仅供身份与状态核验。技能卡只能生成新的工作空间配置；不会启动应用、打开目录、执行工作流或读取正式个人配置。正常退出后清理，异常退出不保证清理。",
        "合成技能卡 · 只生成工作空间配置",
    ),
    "isolated_automationlab": (
        "自动化规则隔离实验",
        "当前使用临时隔离数据库，仅保存受限的规则配置；自动化总开关及每条规则均保持关闭。"
        "不会调度、触发规则、创建运行记录、发送通知、启动应用或执行工作流；正常退出后清理。"
        "正式规则数据库未接入。",
        "临时规则配置 · 禁用 · 不执行",
    ),
    "isolated_automation_manual_run_lab": (
        "自动化手动执行实验",
        "当前使用临时隔离数据库。仅可由用户逐次手动触发已授权的本地记录或隔离历史摘要，经 V1 资源准入和执行链处理。不会自动调度、启动应用、操作文件或执行工作流；不会访问正式规则或正式数据库。",
        "用户确认 · V1 本地手动执行 · 不自动调度",
    ),
    "isolated_automation_once_schedule_lab": (
        "一次性定时规则隔离实验",
        "当前使用临时隔离数据库。仅允许一条本机一次性日程；必须分别明确授权自动化总开关和该规则。授权规则前会显示完整说明：到点后将自动执行获准的本地记录或隔离历史摘要，无需再次点击。只在本程序运行期间监听；不补执行停机期间错过的日程。不会联网、启动应用、操作文件或连接正式规则数据库。",
        "临时 SQLite · 一条本机日程 · 授权后到点自动执行本地动作",
    ),
    "isolated_workflowlab": (
        "工作流配置隔离实验",
        "当前使用临时隔离数据库；仅保存由 V1 校验的只读步骤配置。新建配置始终停用且未经授权，不会审批、调度或运行工作流，也不会创建任务或启动应用。正常退出后临时记录清理；正式工作流数据库未接入。",
        "临时工作流配置 · 禁用 · 不执行",
    ),
    "isolated_workflow_manual_run_lab": (
        "工作流手动运行实验",
        "当前使用临时隔离数据库。只有经过明确授权和二次手动确认，V1 才处理设备状态、诊断摘要和执行摘要三类本地步骤；不会启用调度、自动触发、应用启动、文件操作或工作空间启动。正常退出后清理临时记录。",
        "隔离工作流 · 用户授权 · 手动运行 · 仅本地步骤",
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
