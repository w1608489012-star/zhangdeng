"""Read-only view of V1 built-in skill declarations, without a LocalStore."""

from __future__ import annotations

from PySide6.QtCore import QObject, Property, Signal

from super_brain.skills import BUILTIN_SKILLS


class SkillCatalogBridge(QObject):
    """Expose shipped declarations while making runtime state explicitly unknown."""

    changed = Signal()

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, object]]:
        return [
            {
                "skill_id": item.skill_id,
                "name": item.name,
                "version": item.version,
                "purpose": item.purpose,
                "permissions": list(item.permissions),
                "source": "随应用审核的内置声明",
                "enabled_status": "未知：当前 V2 页面未连接技能注册表",
                "execution_eligibility": "不可从本目录启动；执行资格未核验",
            }
            for item in BUILTIN_SKILLS
        ]

