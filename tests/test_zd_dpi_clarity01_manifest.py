from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from tools.verify_windows_manifest import validate_manifest

MANIFEST = PROJECT_ROOT / "packaging" / "windows" / "superbrain.manifest"
BUILD_SCRIPT = PROJECT_ROOT / "build_windows_ci.ps1"


def test_manifest_sets_system_dpi_without_changing_security_or_compatibility():
    result = validate_manifest(MANIFEST.read_bytes())
    assert result == {
        "dpi_aware_legacy": "true",
        "dpi_awareness": "system",
        "execution_level": "asInvoker",
        "long_path_aware": "true",
        "common_controls": "6.0.0.0",
    }


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b">System</dpiAwareness>", b">PerMonitorV2</dpiAwareness>"),
        (b"level=\"asInvoker\"", b"level=\"requireAdministrator\""),
        (b">true</longPathAware>", b">false</longPathAware>"),
        (b">true</dpiAware>", b">false</dpiAware>"),
    ],
)
def test_manifest_rejects_dpi_or_security_contract_drift(old, new):
    raw = MANIFEST.read_bytes()
    assert old in raw
    with pytest.raises(ValueError):
        validate_manifest(raw.replace(old, new, 1))


def test_candidate_build_embeds_and_checks_the_reviewed_manifest():
    script = BUILD_SCRIPT.read_text(encoding="utf-8")
    assert "packaging\\windows\\superbrain.manifest" in script
    assert "'--manifest', $windowsManifestPath" in script
    assert "verify_windows_manifest.py" in script
    assert "EMBEDDED_RT_MANIFEST_STATUS=PASS" in (
        PROJECT_ROOT / "tools" / "verify_windows_manifest.py"
    ).read_text(encoding="utf-8")

