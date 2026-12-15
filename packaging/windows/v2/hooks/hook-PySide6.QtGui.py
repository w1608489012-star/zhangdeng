"""Exclude the unused on-screen keyboard plugin from the Qt GUI payload.

Windows' native input methods remain available through the Windows platform
plugin. The product does not import Qt Quick Virtual Keyboard.
"""
from pathlib import Path
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = [(source, dest) for source, dest in binaries
            if Path(source).name.casefold() != "qtvirtualkeyboardplugin.dll"]
