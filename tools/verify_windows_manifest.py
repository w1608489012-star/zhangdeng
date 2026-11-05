"""Validate the app's DPI, execution, and compatibility manifest settings."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from xml.etree import ElementTree

ASM = "urn:schemas-microsoft-com:asm.v1"
ASMV3 = "urn:schemas-microsoft-com:asm.v3"
COMPAT = "urn:schemas-microsoft-com:compatibility.v1"
SMI_2005 = "http://schemas.microsoft.com/SMI/2005/WindowsSettings"
SMI_2016 = "http://schemas.microsoft.com/SMI/2016/WindowsSettings"
SUPPORTED_WINDOWS = {
    "{e2011457-1546-43c5-a5fe-008deee3d3f0}",
    "{35138b9a-5d96-4fbd-8e2d-a2440225f93a}",
    "{4a2f28e3-53b9-4441-ba9c-d69d4a4a6e38}",
    "{1f676c76-80e1-4239-95bb-83d0f6d0da78}",
    "{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}",
}


def _one(parent: ElementTree.Element, path: str) -> ElementTree.Element:
    matches = parent.findall(path)
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one manifest element at {path!r}; found {len(matches)}")
    return matches[0]


def validate_manifest(xml_bytes: bytes) -> dict[str, str]:
    """Return the verified contract or raise ValueError for any drift."""
    try:
        root = ElementTree.fromstring(xml_bytes)
    except (ElementTree.ParseError, TypeError) as exc:
        raise ValueError("Manifest is not valid XML") from exc

    if root.tag != f"{{{ASM}}}assembly" or root.get("manifestVersion") != "1.0":
        raise ValueError("Manifest root or version is invalid")

    execution = _one(
        root,
        f"{{{ASMV3}}}trustInfo/{{{ASMV3}}}security/"
        f"{{{ASMV3}}}requestedPrivileges/{{{ASMV3}}}requestedExecutionLevel",
    )
    if execution.get("level") != "asInvoker" or execution.get("uiAccess") != "false":
        raise ValueError("Manifest must preserve the non-elevating asInvoker execution level")

    compatibility = _one(root, f"{{{COMPAT}}}compatibility/{{{COMPAT}}}application")
    supported = {
        element.get("Id", "").lower()
        for element in compatibility.findall(f"{{{COMPAT}}}supportedOS")
    }
    if supported != {item.lower() for item in SUPPORTED_WINDOWS}:
        raise ValueError("Supported Windows compatibility declarations changed")

    settings = _one(root, f"{{{ASMV3}}}application/{{{ASMV3}}}windowsSettings")
    legacy_dpi = _one(settings, f"{{{SMI_2005}}}dpiAware")
    modern_dpi = _one(settings, f"{{{SMI_2016}}}dpiAwareness")
    long_paths = _one(settings, f"{{{SMI_2016}}}longPathAware")
    if (legacy_dpi.text or "").strip().casefold() != "true":
        raise ValueError("Legacy Windows DPI fallback must remain system aware")
    if (modern_dpi.text or "").strip().casefold() != "system":
        raise ValueError("Modern Windows DPI mode must remain System aware")
    if (long_paths.text or "").strip().casefold() != "true":
        raise ValueError("Long path awareness must be preserved")

    common_controls = [
        item
        for item in root.findall(
            f"{{{ASM}}}dependency/{{{ASM}}}dependentAssembly/{{{ASM}}}assemblyIdentity"
        )
        if item.get("name") == "Microsoft.Windows.Common-Controls"
    ]
    if len(common_controls) != 1:
        raise ValueError("Manifest must contain one Common Controls v6 dependency")
    identity = common_controls[0]
    expected_controls = {
        "type": "win32",
        "version": "6.0.0.0",
        "processorArchitecture": "*",
        "publicKeyToken": "6595b64144ccf1df",
        "language": "*",
    }
    if any(identity.get(key) != value for key, value in expected_controls.items()):
        raise ValueError("Common Controls dependency no longer matches the PyInstaller baseline")

    return {
        "dpi_aware_legacy": "true",
        "dpi_awareness": "system",
        "execution_level": "asInvoker",
        "long_path_aware": "true",
        "common_controls": "6.0.0.0",
    }


def verify_executable(executable: Path, manifest_path: Path) -> dict[str, str]:
    """Compare the source contract with the manifest embedded in a built EXE."""
    source_result = validate_manifest(manifest_path.read_bytes())
    try:
        from PyInstaller.utils.win32.winmanifest import read_manifest_from_executable
    except ImportError as exc:
        raise RuntimeError("Pinned PyInstaller is required to inspect the PE manifest") from exc
    embedded = read_manifest_from_executable(str(executable))
    embedded_result = validate_manifest(embedded)
    if embedded_result != source_result:
        raise ValueError("Embedded EXE manifest does not match the reviewed source manifest")
    return embedded_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args(argv)
    if not args.exe.is_file() or not args.manifest.is_file():
        parser.error("--exe and --manifest must identify existing files")
    try:
        result = verify_executable(args.exe, args.manifest)
    except Exception as exc:  # the build gate must fail closed on any inspection error
        print(f"EMBEDDED_MANIFEST_STATUS=FAIL: {exc}", file=sys.stderr)
        return 1
    print("SOURCE_MANIFEST_STATUS=PASS")
    print("EMBEDDED_RT_MANIFEST_STATUS=PASS")
    for key, value in result.items():
        print(f"{key.upper()}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

