"""Fail-closed named-scope pytest runner for the V2 repository.

Commands from repository root:
  python v2/tools/test_runner.py list
  python v2/tools/test_runner.py verify <named-scope>
  python v2/tools/test_runner.py run efficiency_smoke
  python v2/tools/test_runner.py run skill_core01
  python v2/tools/test_runner.py run skill_core02
  python v2/tools/test_runner.py run skill_visible_fix01
  python v2/tools/test_runner.py run gui_closure01
  python v2/tools/test_runner.py run gui_closure02
  python v2/tools/test_runner.py run gui_closure03
  python v2/tools/test_runner.py run gui_closure04
  python v2/tools/test_runner.py run function_closure01
  python v2/tools/test_runner.py verify function_closure02
  python v2/tools/test_runner.py run function_closure02
  python v2/tools/test_runner.py verify function_closure03
  python v2/tools/test_runner.py run function_closure03
  python v2/tools/test_runner.py verify function_closure04
  python v2/tools/test_runner.py run function_closure04
  python v2/tools/test_runner.py verify product_realuse01
  python v2/tools/test_runner.py run product_realuse01
  python v2/tools/test_runner.py verify product_realuse02
  python v2/tools/test_runner.py run product_realuse02
  python v2/tools/test_runner.py verify product_realuse02_fix01
  python v2/tools/test_runner.py run product_realuse02_fix01
  python v2/tools/test_runner.py verify product_realuse03
  python v2/tools/test_runner.py run product_realuse03
  python v2/tools/test_runner.py verify product_realuse04
  python v2/tools/test_runner.py run product_realuse04
  python v2/tools/test_runner.py verify product_realuse05
  python v2/tools/test_runner.py run product_realuse05
  python v2/tools/test_runner.py verify product_realuse07
  python v2/tools/test_runner.py run product_realuse07
  python v2/tools/test_runner.py verify product_realuse08
  python v2/tools/test_runner.py run product_realuse08
  python v2/tools/test_runner.py verify product_realuse09
  python v2/tools/test_runner.py run product_realuse09
  python v2/tools/test_runner.py verify product_realuse10
  python v2/tools/test_runner.py run product_realuse10
  python v2/tools/test_runner.py verify product_realuse11
  python v2/tools/test_runner.py run product_realuse11
  python v2/tools/test_runner.py verify product_realuse12
  python v2/tools/test_runner.py run product_realuse12
  python v2/tools/test_runner.py verify product_realuse14
  python v2/tools/test_runner.py run product_realuse14
  python v2/tools/test_runner.py verify product_realuse11
  python v2/tools/test_runner.py run product_realuse11
  python v2/tools/test_runner.py verify product_realuse12
  python v2/tools/test_runner.py run product_realuse12

Caller-supplied pytest options, paths and shell commands are never accepted.
"""
from __future__ import annotations

import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "v2" / "tools"
EVIDENCE = TOOLS / "evidence"
CATALOG_PATH = TOOLS / "test_scopes.json"
INVENTORY_PATH = TOOLS / "approved_nodes.json"
PYTEST_CONFIG = TOOLS / "pytest-locked.ini"
SAFETY_PLUGIN = "v2/app/evidence/knowledge_core02_test_safety.py"
EXPECTED_CATALOG_SHA256 = "28e8ca9de33f89ccc77ef76dac2da62fb1aab2dd4214ec998d0e900a9ec5fee0"
BASELINE_SHA = "50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4"
SCOPE_IDS = frozenset({"efficiency_smoke", "v2_full", "knowledge", "app_security", "v1_safe", "v09_safe", "skill_core01", "skill_core02", "skill_visible_fix01", "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04", "function_closure01", "function_closure02", "function_closure03", "function_closure04", "function_closure05", "product_realuse01", "product_realuse02", "product_realuse02_fix01", "product_realuse03", "product_realuse04", "product_realuse05", "product_realuse06", "product_realuse07", "product_realuse08", "product_realuse09", "product_realuse10", "product_realuse11", "product_realuse12", "product_realuse13", "product_realuse14"})
RUN_SCOPES = frozenset({"efficiency_smoke", "skill_core01", "skill_core02", "skill_visible_fix01", "gui_closure01", "gui_closure02", "gui_closure03", "gui_closure04", "function_closure01", "function_closure02", "function_closure03", "function_closure04", "function_closure05", "product_realuse01", "product_realuse02", "product_realuse02_fix01", "product_realuse03", "product_realuse04", "product_realuse05", "product_realuse06", "product_realuse07", "product_realuse08", "product_realuse09", "product_realuse10", "product_realuse11", "product_realuse12", "product_realuse13", "product_realuse14"})
FORBIDDEN_V1 = frozenset({
    "tests/test_sb005e_navigation.py::test_real_tk_navigation_returns_to_source_and_escape_keeps_parent_alive",
    "tests/test_sb00