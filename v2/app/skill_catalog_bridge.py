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

    def __init__(self, registry=None, parent=None):
        super().__init__(parent)
        self._registry = registry
        self._pending: dict[str, tuple[object, bool, bool]] = {}
        self._status = "随应用提供的技能声明；启停不会授予操作权限。"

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
                })
            self._status = (
                "状态来自 V1 SkillRegistry。启用只表示技能已登记可用；"
                "不会授予权限或自动执行。"
            )
            return rows
        except Exception:
            self._status = "技能注册状态读取失败；没有变更任何技能。"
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
