"""Pure in-memory, deterministic demonstration model. Never touches user files."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent.parent / "common" / "fixture.json"

# V06: shared laboratory-only filename guard. Deliberately conservative:
# conflicts are checked across ALL synthetic filenames because this demo's
# search model does not yet bind a target directory. This is not a Windows
# path canonicalizer and must not be copied into the real file executor.
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"{stem}{number}" for stem in ("COM", "LPT") for number in range(1, 10)
}
_FORBIDDEN = set('<>:"/\\|?*')


def _utf16_units(value: str) -> int:
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2


def _safe_component(value: str) -> bool:
    return (isinstance(value, str) and bool(value) and _utf16_units(value) <= 200
            and not value.endswith((" ", "."))
            and not any(ord(char) < 32 or char in _FORBIDDEN for char in value)
            and value.split(".", 1)[0].upper() not in _RESERVED)


def _valid_preview(prefix: str, sources: tuple[str, ...], occupied: tuple[str, ...]) -> bool:
    if (not isinstance(prefix, str) or not prefix.strip()
            or _utf16_units(prefix) > 40
            or any(ord(char) < 32 or char in _FORBIDDEN for char in prefix)):
        return False
    source_keys, target_keys = set(), set()
    occupied_keys = {name.upper() for name in occupied}
    for source in sources:
        target = prefix + source
        if not _safe_component(source) or not _safe_component(target):
            return False
        sk, tk = source.upper(), target.upper()
        if sk == tk or sk in source_keys or tk in target_keys or tk in occupied_keys:
            return False
        source_keys.add(sk)
        target_keys.add(tk)
    return True

@dataclass
class DemoState:
    saved_name: str
    draft_name: str
    version: int = 1
    query: str = ""
    results: tuple[str, ...] = ()
    plan: tuple[tuple[str, str], ...] = ()
    confirmed: bool = False
    theme: str = "light"
    density: str = "standard"
    status: str = "准备就绪：全部操作仅为内存模拟。"
    result: str = ""
    _preview_binding: tuple | None = None
    _preview_data: dict | None = None
    _preview_prefix: str = ""

    @classmethod
    def from_fixture(cls, data: dict):
        original = data["workspace"]["name"]
        return cls(original, original, theme=data["settings"]["theme"], density=data["settings"]["density"])

    @property
    def dirty(self):
        return self.draft_name != self.saved_name

    @property
    def previewed(self):
        return bool(self.plan)

    def edit(self, value: str):
        self.draft_name = value
        self.status = "存在未保存草稿。" if self.dirty else "草稿与已保存版本一致。"

    def save(self):
        value = self.draft_name.strip()
        if not value:
            self.status = "名称不能为空，未保存。"
            return False
        # A whitespace-only edit must not create a fictitious new version.
        if value != self.saved_name:
            self.version += 1
        self.saved_name = value
        self.draft_name = value
        self.status = f"已保存版本 v{self.version}（仅内存）。"
        return True

    def preview_workspace(self):
        note = "；注意：未保存修改不在本次预览内" if self.dirty else ""
        self.result = f"预览已保存版本 v{self.version}：{self.saved_name}｜目标：浏览器、文档目录{note}。不执行。"
        return self.result

    def search(self, data: dict, query: str):
        self.query = query
        self.results = tuple(f["name"] for f in data["files"] if query.strip() and query.strip() in f["name"])
        self.plan = ()
        self.confirmed = False
        self._preview_binding = None
        self._preview_data = None
        self.status = (f"找到 {len(self.results)} 个合成结果。" if self.results else "无匹配；不会生成重命名计划。")
        self.result = "、".join(self.results) if self.results else "无匹配"
        return self.results

    def preview_rename(self, prefix: str, data: dict | None = None):
        self.plan = ()
        self.confirmed = False
        self._preview_binding = None
        self._preview_data = None
        if not self.results:
            self.status = "未选择任何结果，无法预览。"
            return ()
        active_data = data if data is not None else fixture()
        occupied = tuple(f["name"] for f in active_data["files"])
        if not _valid_preview(prefix, self.results, occupied):
            self.status = "重命名预览已拒绝：名称不安全或目标冲突；未写入文件。"
            self.result = ""
            return ()
        self.plan = tuple((name, prefix + name) for name in self.results)
        # V07: bind this preview to the exact in-memory source set and directory
        # snapshot. A later mutation must invalidate it before confirmation.
        self._preview_binding = (tuple(self.results), self.plan, occupied)
        self._preview_data = active_data
        self._preview_prefix = prefix
        self.status = f"仅预览 {len(self.plan)} 条重命名计划；未写入文件。"
        self.result = "\n".join(a + " → " + b for a, b in self.plan)
        return self.plan

    def confirm_rename(self):
        if not self.plan:
            self.status = "没有有效预览，禁止模拟确认。"
            return False
        if self.confirmed:
            self.status = "该模拟计划已经确认过，拒绝重复提交。"
            return False
        occupied = tuple(f["name"] for f in self._preview_data["files"]) if self._preview_data is not None else ()
        binding = (tuple(self.results), tuple(self.plan), occupied)
        if (self._preview_binding != binding or
                not _valid_preview(self._preview_prefix, self.results, occupied)):
            self.plan = ()
            self._preview_binding = None
            self._preview_data = None
            self.result = ""
            self.status = "预览已失效：文件列表或计划发生变化，请重新预览。"
            return False
        self.confirmed = True
        self.status = "已记录一次模拟确认；未执行任何真实文件操作。"
        return True

    def cancel_demo(self, data: dict):
        c = data["cancel_case"]
        self.result = self.status = f"停止后续项目（演示）：{c['succeeded']} 成功、{c['unknown']} 未知、{c['not_attempted']} 未执行。未知项禁止自动重试。"
        return self.status

    def set_theme(self, value: str):
        if value in ("light", "dark"):
            self.theme = value
            self.status = "主题演示设置已调整（仅内存）。"

    def set_density(self, value: str):
        if value in ("standard", "compact"):
            self.density = value
            self.status = "密度演示设置已调整（仅内存）。"

    def reset_settings(self, data: dict):
        self.theme = data["settings"]["theme"]
        self.density = data["settings"]["density"]
        self.status = "界面偏好已恢复演示默认（仅内存），未触及业务数据。"

    def snapshot(self):
        return {"saved": self.saved_name, "draft": self.draft_name, "dirty": self.dirty,
                "version": self.version, "query": self.query, "results": list(self.results),
                "plan": [list(p) for p in self.plan], "confirmed": self.confirmed,
                "theme": self.theme, "density": self.density,
                "status": self.status, "result": self.result}


def fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))
