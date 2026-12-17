"""On-demand diagnostic center. All database inspection/export work runs off Tk."""

from __future__ import annotations

import threading
import tkinter as tk
from concurrent.futures import Future
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .diagnostics import (
    Check,
    DiagnosticCancelled,
    DiagnosticPackageWriter,
    DiagnosticSnapshot,
    DiagnosticsService,
    export_diagnostic_package,
    export_preview,
)
from .skills import BUILTIN_SKILLS
from .storage import SCHEMA_VERSION

_SEVERITY_LABELS = {
    "normal": "正常", "attention": "需要注意", "unknown": "未知或无法检查", "error": "发现明确错误",
}
_CHECK_LABELS = {
    "configuration": "本地配置",
    "database": "数据库只读访问",
    "schema": "本地数据格式",
    "database_objects": "本地数据完整性",
    "task_aggregates": "工作流、自动化与任务队列汇总",
    "module_dependencies": "功能运行条件",
    "module_platform": "当前平台兼容性",
    "skills": "内置技能登记状态",
    "manual_review": "需要人工复核的记录",
    "device_snapshot": "已有设备监测摘要",
}
_MODULE_LABELS = {
    "device_monitoring": "设备监测",
    "file_tools": "文件工具",
    "application_launch": "授权应用启动",
    "workspaces": "工作空间",
    "automation": "自动化",
    "workflows": "持久化工作流",
    "task_coordination": "任务协调",
    "window_center": "窗口中心",
    "quick_commands": "快速命令中心",
    "clipboard_tools": "剪贴板工具",
    "skills_tasks": "技能与任务记录",
    "self_diagnostics": "本地自检与脱敏诊断",
    "scenarios": "情境建议与场景卡",
}
_SKILL_LABELS = {manifest.skill_id: manifest.name for manifest in BUILTIN_SKILLS}
_DEPENDENCY_LABELS = {
    "stdlib_windows_api": "Windows 系统支持",
    "stdlib_filesystem_tk": "本地文件访问支持",
    "stdlib_process_tk": "本地应用启动支持",
    "stdlib_local_services_tk": "本机功能支持",
    "stdlib_sqlite_tk": "本地数据存储支持",
    "stdlib_win32_tk": "Windows 窗口操作支持",
    "stdlib_existing_services_tk": "本机功能支持",
    "stdlib_win32_clipboard_tk": "Windows 剪贴板支持",
}


class DiagnosticCenterWindow:
    def __init__(
        self,
        parent: tk.Misc,
        service: DiagnosticsService,
        executor,
        *,
        package_writer: DiagnosticPackageWriter | None = None,
    ) -> None:
        self.window = tk.Toplevel(parent)
        self.window.title("本地自检与脱敏诊断")
        self.window.geometry("820x640")
        self.window.minsize(680, 480)
        self.service = service
        self.executor = executor
        self.package_writer = package_writer or DiagnosticPackageWriter()
        self.snapshot: DiagnosticSnapshot | None = None
        self.future: Future | None = None
        self.cancel_event = threading.Event()
        self.closed = False
        self._poll_id: str | None = None
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        body = ttk.Frame(self.window, padding=14, style="SB.TFrame")
        body.pack(fill="both", expand=True)
        ttk.Label(
            body, text="本地自检与脱敏诊断", style="SB.PageTitle.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            body,
            text="按需只读检查本地配置和数据库。不会修复、改写记录、访问私人文件正文或联网。",
            wraplength=760, style="SB.Subtitle.TLabel",
        ).pack(anchor="w", pady=(5, 10))
        output_frame = ttk.Frame(body, style="SB.CardInner.TFrame")
        output_frame.pack(fill="both", expand=True)
        self.output = tk.Text(output_frame, wrap="word", height=22, state="disabled")
        output_scrollbar = ttk.Scrollbar(output_frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=output_scrollbar.set)
        self.output.pack(side="left", fill="both", expand=True)
        output_scrollbar.pack(side="right", fill="y")
        self.output_scrollbar = output_scrollbar
        row = ttk.Frame(body, style="SB.TFrame")
        row.pack(fill="x", pady=(10, 0))
        self.run_button = ttk.Button(
            row, text="开始本地自检", command=self.start_check, style="SB.Primary.TButton",
        )
        self.run_button.pack(side="left")
        self.cancel_button = ttk.Button(row, text="取消检查", command=self.cancel_check, state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))
        self.export_button = ttk.Button(row, text="生成脱敏诊断包…", command=self.export_package, state="disabled")
        self.export_button.pack(side="left", padx=(8, 0))
        ttk.Button(row, text="关闭", command=self.close).pack(side="right")
        self._set_text(
            "尚未执行自检。\n\n"
            "诊断包仅在你查看导出计划、明确确认并选择本地保存位置后生成。\n"
            "程序不会覆盖已有文件，也不会自动上传或发送诊断包。"
        )

    def start_check(self) -> None:
        if self.closed or (self.future is not None and not self.future.done()):
            return
        self.snapshot = None
        self.cancel_event = threading.Event()
        try:
            self.future = self.executor.submit(self.service.run, self.cancel_event)
        except RuntimeError:
            self._set_text("暂时无法开始检查，请稍后重试。")
            return
        self.run_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.export_button.configure(state="disabled")
        self._set_text("正在检查本机状态…\n检查期间仍可使用其他功能。")
        self._schedule_poll()

    def cancel_check(self) -> None:
        if self.future is not None and not self.future.done():
            self.cancel_event.set()
            self.cancel_button.configure(state="disabled")
            self._set_text("已请求取消检查；正在结束当前只读查询…")

    def export_package(self) -> None:
        if self.closed or self.snapshot is None or (self.future is not None and not self.future.done()):
            return
        preview = export_preview()
        prompt = (
            "诊断包预览\n\n"
            "将创建以下文件：\n"
            + "\n".join(f"  • {name}" for name in preview["files"])
            + "\n\n包含字段类别：\n"
            + str(preview["included_categories"])
            + "\n\n明确排除：\n"
            + str(preview["excluded_categories"])
            + f"\n\n压缩包大小上限：{preview['max_package_bytes']} 字节。\n"
            "确认后才会选择本地保存位置。"
        )
        if not messagebox.askyesno("脱敏诊断包预览", prompt, parent=self.window):
            return
        destination = filedialog.asksaveasfilename(
            parent=self.window,
            title="保存本地脱敏诊断包",
            defaultextension=".zip",
            filetypes=(("ZIP 诊断包", "*.zip"),),
        )
        if not destination:
            self._set_status_line("已取消导出；未创建文件。")
            return
        try:
            self.future = self.executor.submit(
                export_diagnostic_package,
                self.snapshot,
                confirmed=True,
                destination=Path(destination),
                writer=self.package_writer,
            )
        except RuntimeError:
            self._set_status_line("导出未启动：后台任务服务当前不可用。")
            return
        self.run_button.configure(state="disabled")
        self.export_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        self._set_status_line("正在本地生成诊断包…")
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if not self.closed and self._poll_id is None:
            self._poll_id = self.window.after(100, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        if self.closed or self.future is None or not self.future.done():
            if not self.closed and self.future is not None and not self.future.done():
                self._schedule_poll()
            return
        future = self.future
        self.future = None
        self.run_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")
        try:
            result = future.result()
        except DiagnosticCancelled:
            self._set_text("检查已取消。未生成诊断包，也未修改数据库或配置。")
            return
        except FileExistsError:
            self._set_status_line("所选文件已存在；为避免覆盖，导出已拒绝。")
            self.export_button.configure(state="normal" if self.snapshot else "disabled")
            return
        except (OSError, ValueError, RuntimeError):
            self._set_status_line("操作失败，临时诊断文件已清理（若已创建）。可检查保存位置后重试。")
            self.export_button.configure(state="normal" if self.snapshot else "disabled")
            return
        if isinstance(result, DiagnosticSnapshot):
            self.snapshot = result
            self.export_button.configure(state="normal")
            self._render_snapshot(result)
            return
        if isinstance(result, int):
            self._set_status_line(f"脱敏诊断包已保存到你选择的位置（{result} 字节）。未上传或发送。")
            self.export_button.configure(state="normal" if self.snapshot else "disabled")

    def _render_snapshot(self, snapshot: DiagnosticSnapshot) -> None:
        lines = [f"总体结果：{_SEVERITY_LABELS.get(snapshot.overall_severity, '未知或无法检查')}"]
        for item in snapshot.checks:
            label = _CHECK_LABELS.get(item.check_id, item.check_id)
            lines.append(f"• {label}：{_SEVERITY_LABELS.get(item.severity, '未知或无法检查')}（{item.code}）")
        lines.extend(("", "内置技能登记状态："))
        for item in snapshot.skills:
            registered = "已登记" if item.registered is True else "未登记" if item.registered is False else "未知"
            enabled = "启用" if item.enabled is True else "停用" if item.enabled is False else "未知"
            lines.append(f"• {_SKILL_LABELS.get(item.skill_id, '内置技能')}：{registered}；{enabled}")
        lines.extend(("", "模块兼容性概览："))
        for item in snapshot.modules:
            present = "存在" if item.present is True else "缺失" if item.present is False else "未知"
            dependencies = "可导入" if item.dependencies_available is True else "缺失" if item.dependencies_available is False else "未知"
            platform_label = {"supported": "当前平台支持", "unsupported": "当前平台不支持", "unknown": "平台未知"}.get(item.platform_support, "平台未知")
            permission = {
                "configured": "已配置", "not_configured": "未配置", "per_operation": "逐次确认",
                "not_applicable": "不适用", "unknown": "未知",
            }.get(item.permission_configured, "未知")
            execution = {
                "available": "可用", "blocked": "当前不可执行", "target_recheck_required": "需按目标复核",
                "runtime_check_required": "需运行时检查", "unknown": "未知",
            }.get(item.can_execute, "未知")
            lines.append(
                f"• {_MODULE_LABELS.get(item.module_id, item.module_id)}：模块{present}；"
                f"依赖{dependencies}（{_DEPENDENCY_LABELS.get(item.dependency_profile, '依赖未知')}）；"
                f"{platform_label}；权限{permission}；执行状态{execution}"
            )
        lines.extend(("", "数据库与状态汇总（仅数量，不含私人内容）："))
        lines.append(f"• 本地数据格式：{snapshot.schema_version if snapshot.schema_version is not None else '无法读取'} / 预期 {SCHEMA_VERSION}")
        table_count = (
            f"{snapshot.table_count}/{snapshot.table_total}"
            if snapshot.table_count is not None else "未知"
        )
        index_count = (
            f"{snapshot.index_count}/{snapshot.index_total}"
            if snapshot.index_count is not None else "未知"
        )
        lines.append(f"• 必要结构：表 {table_count}；索引 {index_count}")
        if snapshot.missing_tables:
            lines.append("• 缺少必要表：" + "、".join(snapshot.missing_tables))
        if snapshot.missing_indexes:
            lines.append("• 缺少必要索引：" + "、".join(snapshot.missing_indexes))
        if snapshot.missing_columns:
            lines.append("• 缺少必要字段：" + "、".join(snapshot.missing_columns))
        for key, label in (
            ("tasks", "任务"), ("automation_runs", "自动化运行"),
            ("workflow_runs", "工作流运行"), ("queue", "协调队列"),
            ("automation_rules", "自动化规则"), ("workflows", "工作流定义"),
            ("workspace_config", "工作空间"),
        ):
            counts = snapshot.aggregates.get(key)
            if isinstance(counts, dict):
                summary = "、".join(f"{name} {count}" for name, count in counts.items() if count)
                lines.append(f"• {label}：{summary or '无记录'}")
            else:
                lines.append(f"• {label}：未知或无法检查")
        coordination_enabled = snapshot.aggregates.get("coordination_enabled")
        lines.append(
            "• 任务协调器：" + ("启用" if coordination_enabled == 1 else "停用" if coordination_enabled == 0 else "未知")
        )
        lines.append(f"• 需要人工复核：{snapshot.aggregates.get('manual_review') if snapshot.aggregates.get('manual_review') is not None else '未知'}")
        lines.append(f"• 结果未知的操作：{snapshot.aggregates.get('unknown_outcomes') if snapshot.aggregates.get('unknown_outcomes') is not None else '未知'}")
        lines.extend((
            "",
            "设备监测摘要只复用已有采样与规则状态；检查失败或样本缺失不等于硬件故障。",
            "Windows 专用功能只有在 Windows 实机上才能确认真实接口行为。此处的平台状态不是实机验收。",
        ))
        self._set_text("\n".join(lines))

    def _set_status_line(self, value: str) -> None:
        current = self.output.get("1.0", "end-1c")
        self._set_text((current + "\n\n" + value).strip())

    def _set_text(self, value: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.insert("1.0", value)
        self.output.configure(state="disabled")

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.cancel_event.set()
        if self._poll_id is not None:
            try:
                self.window.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        try:
            self.window.destroy()
        except tk.TclError:
            pass

