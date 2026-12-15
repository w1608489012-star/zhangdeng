"""Collect the scanner-resolved QML modules instead of every installed module.

This hook is tied to the pinned PyInstaller 6.22.3 Qt hook API.
"""
import json
import os
from pathlib import Path

from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
root = Path(pyside6_library_info.location["QmlImportsPath"]).resolve()
modules = json.loads(Path(os.environ["ZD_QML_MODULES_FILE"]).read_text(encoding="utf-8"))
for module in modules:
    path = (root / module / "qmldir").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Invalid Qt QML module")
    plugin_binaries, plugin_data = pyside6_library_info._process_qml_plugin(path)
    for paths, destination in ((plugin_binaries, binaries), (plugin_data, datas)):
        for item in paths:
            relative = item.relative_to(root)
            folder = relative if item.is_dir() else relative.parent
            target = Path(pyside6_library_info.qt_rel_dir) / "qml" / folder
            destination.append((str(item), str(target)))

# Debugging plugins are not part of the product's QML imports.
binaries = [(source, dest) for source, dest in binaries
            if "qmltooling" not in {part.casefold() for part in Path(source).parts}]
datas = [(source, dest) for source, dest in datas
         if "qmltooling" not in {part.casefold() for part in Path(source).parts}]
