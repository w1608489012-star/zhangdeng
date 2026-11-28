"""Interactive, explicit migration of an operator-selected V1 data folder.

This tool is intentionally separate from normal product startup: it only reads
the fixed allowlisted assets in the supplied folder, previews their names and
sizes, and writes a new V2 profile after an exact one-time confirmation.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="迁移用户明确选择的本地 V1 数据副本")
    parser.add_argument("source_directory", help="用户已经选择并核验过的旧资料目录")
    args = parser.parse_args(argv)
    if not sys.stdin.isatty():
        print("迁移需要交互式二次确认；没有读取或写入资料。", file=sys.stderr)
        return 2
    try:
        repository_root = Path(__file__).resolve().parents[2]
        # The migration domain lives in v2/app/domain and imports the frozen
        # V1 package from src/. Make both roots visible for this standalone CLI.
        for import_root in (repository_root / "v2" / "app", repository_root / "src"):
            if import_root.is_dir() and str(import_root) not in sys.path:
                sys.path.insert(0, str(import_root))
        from domain.data_migration import ProfileMigrationService
        service = ProfileMigrationService(
            os.environ.get("LOCALAPPDATA", ""), repository_root,
        )
        preview = service.preview(Path(args.source_directory))
    except Exception as exc:
        message = str(exc) if exc.__class__.__name__ == "MigrationError" else "来源无法安全预览；没有迁移任何数据。"
        print(message, file=sys.stderr)
        return 1

    print("迁移预览（不含文件路径和个人正文）")
    print(f"V1 数据结构版本：{preview.schema_version}")
    print(f"待复制资产：{len(preview.artifact_names)} 项；{preview.total_bytes} 字节")
    for name in preview.artifact_names:
        print(f"- {name}")
    print("目标：新建 V2 专属本机资料区；现有目标或已创建资料不会被覆盖。")
    expected = f"迁移 {preview.token}"
    print(f"一次性确认短语：{expected}")
    try:
        answer = input("确认迁移请完整输入本次显示的确认短语；其他输入均取消：").strip()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer != expected:
        service.cancel(preview.token)
        print("已取消；来源与目标均未修改。")
        return 0
    result = service.confirm(preview.token, user_confirmed=True)
    print(str(result.get("message", "迁移结果需要复核。")))
    print(f"状态：{result.get('state', 'unknown')}")
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
