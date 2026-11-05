from __future__ import annotations

import ast
import os
import subprocess
from pathlib import Path

from zd_final_safety_uat01_runner import PRODUCT_SOURCE_SHA, TEST_CLASS, TEST_NAMES


ROOT = Path(__file__).resolve().parents[1]
PRODUCT = Path(os.environ.get("PRODUCT_CHECKOUT", str(ROOT / "product"))).resolve()


def git_sha(path: Path) -> str:
    return subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True,
    ).strip()


def main() -> int:
    expected = os.environ.get("EXPECTED_PRODUCT_SHA", "")
    actual = git_sha(PRODUCT)
    if expected != PRODUCT_SOURCE_SHA or actual != PRODUCT_SOURCE_SHA:
        raise SystemExit(f"product SHA mismatch: expected={expected} actual={actual}")
    if git_sha(ROOT) != os.environ.get("GITHUB_SHA", git_sha(ROOT)):
        raise SystemExit("tool source SHA mismatch")
    test_file = PRODUCT / "tests" / "test_v03b.py"
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=str(test_file))
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == TEST_CLASS]
    if len(classes) != 1:
        raise SystemExit("expected FileSkillsTests class was not uniquely found")
    names = [
        node.name for node in classes[0].body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    ]
    missing = sorted(set(TEST_NAMES) - set(names))
    if missing:
        raise SystemExit("locked native test names missing from source: " + ", ".join(missing))
    print(f"PRODUCT_SHA={actual}")
    print(f"TOOL_SOURCE_SHA={git_sha(ROOT)}")
    print("LOCKED_TEST_SOURCE=PASS; all seven requested node ids exist in the locked source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
