"""V2 view of reviewed V1 skill declarations and their persisted state."""

from __future__ import annotations

import secrets

from PySide6.QtCore import QObject, Property, Signal, Slot

from super_brain.skills import BUILTIN_SKILLS


class SkillCatalogBridge(QObject):
    """Expose only fixed manifests; state changes require an explicit token."""

    changed = Signal()

    _ROUTES = {
        "app.launch": ("apps", "目标应用每次仍需身份、授权和运行前确认。"),
        "file.search": ("files", "仅能搜索用户登记并授权的目录。"),
        "file.rename": ("files", "FILE-CORE03 仍锁定；真实重命名不可用。"),
        "workspace.launch": ("workspace", "启动仍需工作空间级预览与本次明确确认。"),
        "filesystem.open_directory": ("files", "目录打开仍需来源身份和权限复核。"),
        "clipboard.transform_text": ("clipboard", "剪贴板只在用户逐次点击后读取。"),
        "automation.rules": ("automation", "规则运行资格由自动化模块独立核验。"),
        "workflow.engine": ("workflow-center", "工作流审批及执行资格由工作流模块独立核验。"),
        "desktop.window.switch": ("running-windows", "真实窗口切换仍需目标身份和逐次确认。"),
    }

    def __init__(self, registry=None, parent=None, *, tasks=None, shell=None):
        super().__init__(parent)
        self._tasks = tasks
        self._registry = registry if registry is not None else getattr(tasks, "skills", None)
        self._shell = shell
        self._pending: dict[str, tuple[object, bool, bool]] = {}
        self._status = "随应用提供的技能声明；启停不会授予操作权限。"

    def bind_invocation(self, *, tasks, shell) -> None:
        """Bind the existing V1 task/permission owner and guarded V2 shell route."""
        if tasks is None or shell is None:
            raise ValueError("技能调用入口需要现有 TaskService 与 ShellBridge")
        registry = getattr(tasks, "skills", None)
        if registry is None or (self._registry is not None and self._registry is not registry):
            raise ValueError("技能注册表与任务服务身份不一致")
        self._tasks = tasks
        self._registry = registry
        self._shell = shell
        self.changed.emit()

    @Property(bool, notify=changed)
    def connected(self) -> bool:
        return self._registry is not None

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, object]]:
        if self._registry is None:
            return [{
                "skill_id": item.skill_id, "name": item.name,
                "version": item.version, "purpose": item.purpose,
                "permissions": list(item.permissions),
                "source": "随应用审核的内置声明",
                "enabled_status": "未知：当前 V2 页面未连接技能注册表",
                "execution_eligibility": "不可从本目录启动；执行资格未核验",
                "enabled": False, "route": "", "route_status": "注册状态未接入",
            } for item in BUILTIN_SKILLS]
        try:
            rows = []
            for registered in self._registry.list():
                manifest = registered.manifest
                route, boundary = self._ROUTES.get(
                    manifest.skill_id, ("", "当前没有审核页面入口。"),
                )
                rows.append({
                    "skill_id": manifest.skill_id,
                    "name": manifest.name,
                    "version": manifest.version,
                    "purpose": manifest.purpose,
                    "permissions": list(manifest.permissions),
                    "source": "V1 审核内置技能注册表",
                    "enabled_status": "已启用（仅注册状态）" if registered.enabled else "已停用",
                    "execution_eligibility": boundary,
                    "enabled": bool(registered.enabled),
                    "route": route,
                    "route_status": "可定位到对应功能页；不在目录中执行" if route else "暂未接入页面入口",
                    "invocation_available": bool(route and manifest.skill_id != "file.rename"),
                })
            self._status = (
                "状态来自 V1 SkillRegistry。启用只表示技能已登记可用；"
                "不会授予权限或自动执行。"
            )
            return rows
        except Exception:
            self._status = "技能注册状态读取失败；没有变更任何技能。"
            return []

    @Slot(str, result="QVariant")
    def invokeSkill(self, skill_id: str) -> dict[str, object]:
        """Enter the existing module service flow after V1 registration checks.

        This deliberately routes to the module page instead of performing an
        operation. That page collects the concrete target and calls its V1
        PermissionService-backed operation, which owns the actual task/audit.
        """
        if self._tasks is None or self._registry is None or self._shell is None:
            result = {"ok": False, "state": "unavailable", "message": "统一技能调用入口未连接；没有执行操作。"}
            self._status = result["message"]
            self.changed.emit()
            return result
        skill_id = str(skill_id or "")
        route, boundary = self._ROUTES.get(skill_id, ("", "没有已审核的功能入口。"))
        if not route:
            result = {"ok": False, "state": "unavailable", "message": boundary}
            self._status = result["message"]
            self.changed.emit()
            return result
        if skill_id == "file.rename":
            result = {
                "ok": False, "state": "locked", "route": route,
                "message": "FILE-CORE03 仍锁定；统一入口拒绝重命名调用。",
            }
            self._status = result["message"]
            self.changed.emit()
            return result
        try:
            registered = self._tasks.router.resolve(skill_id)
            manifest = registered.manifest
            permissions = tuple(manifest.permissions)
            if (not permissions or manifest.requires_network
                    or any(item == "network" or item.startswith("network.") for item in permissions)
                    or getattr(self._tasks, "permissions", None) is None):
                raise ValueError("权限声明或 PermissionService 不可用")
        except Exception:
            result = {
                "ok": False, "state": "denied", "route": route,
                "message": "技能已停用、注册状态未知或本地权限服务不可用；没有导航或调用。",
            }
            self._status = result["message"]
            self.changed.emit()
            return result
        if not self._shell.navigate(route):
            result = {
                "ok": False, "state": "navigation_blocked", "route": route,
                "message": "当前页面的未保存或未决状态阻止了技能路由；没有执行操作。",
            }
            self._status = result["message"]
            self.changed.emit()
            return result
        permission_text = "、".join(permissions)
        result = {
            "ok": True, "state": "awaiting_target_and_permission_check",
            "route": route,
            "message": (
                f"已打开“{manifest.name}”的现有功能入口。尚未授权或执行；"
                f"选择具体目标后，业务服务须通过 V1 PermissionService 重新核验“{permission_text}”，"
                "并在需要时再次确认。"
            ),
            "skill_id": skill_id,
        }
        self._status = result["message"]
        self.changed.emit()
        return result

    @Slot(str, result="QVariantList")
    def taskHistory(self, skill_id: str) -> list[dict[str, object]]:
        """Read a bounded, redacted view of real V1 tasks and audit events."""
        if self._tasks is None or self._registry is None:
            self._status = "任务审计读取不可用；没有展示合成历史。"
            self.changed.emit()
            return []
        try:
            manifest = self._registry.get(str(skill_id)).manifest
            store = self._tasks.store
            connection = store.connection
            task_rows = connection.execute(
                """SELECT task_id, skill_id, status, created_at_utc
                   FROM tasks WHERE skill_id = ?
                   ORDER BY created_at_utc DESC, task_id DESC LIMIT ?""",
                (manifest.skill_id, 21),
            ).fetchall()
            history = []
            for task in task_rows[:20]:
                task_id = str(task["task_id"])
                events = connection.execute(
                    """SELECT event_name, occurred_at_utc FROM task_events
                       WHERE task_id = ? ORDER BY occurred_at_utc DESC, id DESC LIMIT ?""",
                    (task_id, 12),
                ).fetchall()
                audits = connection.execute(
                    """SELECT permission, action, decision, occurred_at_utc
                       FROM permission_audit WHERE task_id = ?
                       ORDER BY occurred_at_utc DESC, id DESC LIMIT ?""",
                    (task_id, 12),
                ).fetchall()
                history.append({
                    "task_id": task_id,
                    "skill_id": manifest.skill_id,
                    "status": str(task["status"]),
                    "created_at_utc": str(task["created_at_utc"]),
                    "events": [{
                        "name": str(row["event_name"]),
                        "at_utc": str(row["occurred_at_utc"]),
                    } for row in reversed(events)],
                    "permission_audit": [{
                        "permission": str(row["permission"]),
                        "action": str(row["action"]),
                        "decision": str(row["decision"]),
                        "at_utc": str(row["occurred_at_utc"]),
                    } for row in reversed(audits)],
                })
            self._status = "任务与权限记录来自 V1 SQLite；路径、正文和结果载荷已省略。"
            if len(task_rows) > 20:
                history.append({"skill_id": manifest.skill_id, "truncated": True})
            return history
        except Exception:
            self._status = "V1 任务或审计读取失败；没有将未知状态显示为空成功记录。"
            return []

    @Slot(str, bool, result="QVariant")
    def prepareStateChange(self, skill_id: str, enabled: bool) -> dict[str, object]:
        if self._registry is None:
            return {"success": False, "message": "当前会话未连接技能注册表。"}
        try:
            current = self._registry.get(str(skill_id))
            if bool(current.enabled) == bool(enabled):
                return {"success": False, "message": "技能状态已是所选状态；没有写入。"}
            token = secrets.token_urlsafe(24)
            self._pending.clear()
            self._pending[token] = (current, bool(current.enabled), bool(enabled))
            action = "启用" if enabled else "停用"
            return {
                "success": True, "token": token, "name": current.manifest.name,
                "version": current.manifest.version, "enabled": bool(enabled),
                "message": f"确认{action}“{current.manifest.name}”。技能状态变化不授予执行权限。",
            }
        except Exception:
            return {"success": False, "message": "技能身份无法核验；没有变更。"}

    @Slot(str, result=bool)
    def confirmStateChange(self, token: str) -> bool:
        operation = self._pending.pop(str(token), None)
        if self._registry is None or operation is None:
            self._status = "技能状态确认已过期；没有写入。"
            self.changed.emit()
            return False
        captured, expected, desired = operation
        try:
            current = self._registry.get(captured.manifest.skill_id)
            if (current.manifest is not captured.manifest or current.enabled != expected
                    or current.manifest.version != captured.manifest.version):
                raise ValueError("skill state changed")
            self._registry.set_enabled(current.manifest.skill_id, desired)
        except Exception:
            self._status = "技能身份或状态已变化；确认失效，没有写入。"
            self.changed.emit()
            return False
        self._status = "技能登记状态已更新；权限仍需对应业务模块独立核验。"
        self.changed.emit()
        return True

    @Slot(str)
    def cancelStateChange(self, token: str) -> None:
        self._pending.pop(str(token), None)

    @Slot(result=bool)
    def prepareClose(self) -> bool:
        # A registration confirmation is session-local and must never survive
        # closing the window as a reusable authorization token.
        self._pending.clear()
        return True
