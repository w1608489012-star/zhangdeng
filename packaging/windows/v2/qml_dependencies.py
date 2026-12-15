"""Resolve the product's QML imports with the matching Qt import scanner."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QLibraryInfo


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("qml_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    qt_root = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath)).resolve()
    scanner = Path(sys.executable).parent / "pyside6-qmlimportscanner.exe"
    result = subprocess.run(
        [str(scanner), "-rootPath", str(args.qml_root.resolve()), "-importPath", str(qt_root)],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    entries = json.loads(result.stdout)
    modules = set()
    for entry in entries:
        if entry.get("type") != "module" or not entry.get("path"):
            continue
        path = Path(entry["path"]).resolve()
        try:
            relative = path.relative_to(qt_root)
        except ValueError:
            continue  # Product-local modules are shipped with the product QML.
        if (path / "qmldir").is_file():
            modules.add(relative.as_posix())
    if not {"QtQuick", "QtQuick/Controls", "QtQml"}.issubset(modules):
        raise ValueError("Qt scanner did not identify required product modules")
    args.output.write_text(json.dumps(sorted(modules), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
