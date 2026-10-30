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
