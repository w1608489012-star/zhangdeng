from __future__ import annotations

import importlib.util
from pathlib import Path

from super_brain import app as app_module
from super_brain.control_center import SETTINGS_CATEGORIES
from super_brain.navigation import NAVIGATION_FEATURES
from super_brain.quick_commands import _FEATURES


PACKAGE_ROOT = Path(app_module.__file__).parent


def test_model_service_and_agent_modules_are_removed():
    for module_name in ("local_ai", "local_ai_gui", "ai_core", "ai_core_gui", "ai_personalization"):
        assert not (PACKAGE_ROOT / f"{module_name}.py").exists()
        assert importlib.util.find_spec(f"super_brain.{module_name}") is None


def test_application_catalogs_no_longer_expose_model_routes():
    assert all(category.category_id != "ai" for category in SETTINGS_CATEGORIES)
    assert all(feature.feature_id != "ai.local" for feature in NAVIGATION_FEATURES)
    assert all(feature.command_id != "quick.local.ai" for feature in _FEATURES)
    source = Path(app_module.__file__).read_text(encoding="utf-8")
    assert "open_local_ai_center" not in source
    assert "open_ai_core_center" not in source

 
def test_user_facing_ui_and_runtime_dependencies_are_non_ai():
    ui_files = (
        "app.py", "automation_gui.py", "automation_rules_gui.py",
        "control_center.py", "file_gui.py", "personal_knowledge_gui.py",
        "report.py",
    )
    for filename in ui_files:
        content = (PACKAGE_ROOT / filename).read_text(encoding="utf-8")
        assert "最强大脑" not in content
        assert "proactive.autonomy" not in content

    repository_root = PACKAGE_ROOT.parents[1]
    manifests = (
        repository_root / "requirements.txt",
        repository_root / "pyproject.toml",
    )
    forbidden_dependencies = (
        "openai", "anthropic", "transformers", "ollama", "lmstudio",
        "llama-cpp", "litellm",
    )
    for manifest in manifests:
        text = manifest.read_text(encoding="utf-8").lower()
        assert all(package not in text for package in forbidden_dependencies)

