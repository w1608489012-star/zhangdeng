"""Generate diagnostic package inventory and optional Windows version resource."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import re
import shutil
import sys


def version_tuple(value: str) -> tuple[int, int, int, int]:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("Windows version requires four explicit numeric components")
    parts = tuple(map(int, value.split(".")))
    if any(part > 65535 for part in parts):
        raise ValueError("Windows version components must fit in 16 bits")
    return parts


def write_version(path: Path, value: str) -> None:
    parts = version_tuple(value)
    fields = {"FileDescription": "掌灯 V2",
              "FileVersion": value, "ProductName": "掌灯 V2", "ProductVersion": value}
    strings = ",".join(f"StringStruct({key!r},{val!r})" for key, val in fields.items())
    content = (f"VSVersionInfo(ffi=FixedFileInfo(filevers={parts!r},prodvers={parts!r},"
               "mask=0x3f,flags=0,OS=0x40004,fileType=1,subtype=0,date=(0,0)),"
               f"kids=[StringFileInfo([StringTable('080404b0',[{strings}])]),"
               "VarFileInfo([VarStruct('Translation',[2052,1200])])])")
    path.write_text(content, encoding="utf-8")


def inventory(stage: Path, version: str | None) -> None:
    licenses = stage / "licenses"
    licenses.mkdir(exist_ok=True)
    components = []
    for name in ("PySide6", "PySide6-Essentials", "PySide6-Addons", "shiboken6", "PyInstaller"):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        component = {"type": "library", "name": dist.metadata["Name"],
                     "version": dist.version,
                     "properties": [{"name": "zhangdeng:inventory-scope",
                                     "value": "build-environment; verify bundled modules"}]}
        components.append(component)
        dest = licenses / re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        dest.mkdir(exist_ok=True)
        for index, entry in enumerate(dist.files or ()):
            if not any(word in entry.name.casefold() for word in ("license", "copying", "notice")):
                continue
            source = Path(dist.locate_file(entry))
            if source.is_file() and source.stat().st_size <= 5_000_000:
                shutil.copyfile(source, dest / f"{index}-{source.name}")
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        shutil.copyfile(python_license, licenses / "Python-LICENSE.txt")
    components.append({"type": "library", "name": "Python",
                       "version": ".".join(map(str, sys.version_info[:3]))})
    hashes = []
    for path in sorted(stage.rglob("*")):
        if path.is_file() and path.name != "sbom.cdx.json":
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            hashes.append({"type": "file", "name": path.relative_to(stage).as_posix(),
                           "hashes": [{"alg": "SHA-256", "content": digest}]})
    data = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "metadata": {"component": {"type": "application", "name": "掌灯 V2",
                                       "version": version or "unapproved-diagnostic"}},
            "components": components + hashes}
    (stage / "sbom.cdx.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version")
    parser.add_argument("--version-file", type=Path)
    parser.add_argument("--stage", type=Path)
    args = parser.parse_args()
    if args.version:
        version_tuple(args.version)
    if args.version_file:
        if not args.version:
            parser.error("--version-file requires an approved version")
        write_version(args.version_file, args.version)
    if args.stage:
        inventory(args.stage, args.version)


if __name__ == "__main__":
    main()
