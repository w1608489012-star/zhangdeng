"""Unit checks for the fail-closed child-process allowlist; launches no child."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

EVIDENCE_ROOT = Path(__file__).resolve().parents[1] / "evidence"
if str(EVIDENCE_ROOT) not in sys.path:
    sys.path.insert(0, str(EVIDENCE_ROOT))

import knowledge_core02_test_safety as guard  # noqa: E402


def test_unknown_python_c_and_shell_child_are_denied_without_execution():
    kwargs = {
        "cwd": str(guard.APP_ROOT), "env": dict(os.environ),
        "capture_output": True, "text": True, "encoding": "utf-8",
        "timeout": 15, "shell": False,
    }
    assert not guard._safe_child([sys.executable, "-c", "print('unreviewed')"], kwargs)
    assert not guard._safe_child(
        [sys.executable, "-c", "import main,sys; loaded=[n for n in sys.modules if n=='super_brain' or n.startswith('super_brain.')]; print(len(loaded)); assert not loaded"],
        {**kwargs, "shell": True},
    )
    assert not guard._safe_child(
        [sys.executable, str(guard.CHILD_ROOT / "unreviewed.py")],
        {**kwargs, "timeout": 30, "env": {
            **os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8",
        }},
    )


def test_trusted_helper_requires_exact_path_hash_cwd_and_environment():
    helper = guard.CHILD_ROOT / "file_lab_adapter_init.py"
    env = dict(os.environ)
    env.update({
        "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
        "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8",
    })
    kwargs = {
        "cwd": str(guard.REPOSITORY_ROOT), "env": env,
        "capture_output": True, "text": True, "encoding": "utf-8",
        "timeout": 30, "shell": False,
    }
    assert guard._safe_child([sys.executable, str(helper)], kwargs)
    assert not guard._safe_child([sys.executable, str(helper), "--unexpected"], kwargs)
    assert not guard._safe_child(
        [sys.executable, str(helper)], {**kwargs, "cwd": str(guard.APP_ROOT)},
    )
    reopen = guard.CHILD_ROOT / "product_realuse04_reopen.py"
    with tempfile.TemporaryDirectory(prefix="product-realuse04-test-") as temp:
        local_app_data = Path(temp) / "product-realuse04-localappdata"
        local_app_data.mkdir()
        exact = [sys.executable, str(reopen), str(local_app_data)]
        assert guard._safe_child(exact, kwargs)
        assert not guard._safe_child([*exact, "extra"], kwargs)
        assert not guard._safe_child(
            [sys.executable, str(reopen), str(guard.REPOSITORY_ROOT)], kwargs,
        )
    evidence_root = guard.REPOSITORY_ROOT / "v2" / "tools" / "evidence"
    with tempfile.TemporaryDirectory(prefix="product-realuse04-", dir=evidence_root) as temp:
        local_app_data = Path(temp) / "product-realuse04-localappdata"
        local_app_data.mkdir()
        assert guard._safe_child(
            [sys.executable, str(reopen), str(local_app_data)], kwargs,
        )

def test_reviewed_subprocess_run_shape_allows_only_one_matching_popen():
    helper = guard.CHILD_ROOT / "file_lab_adapter_init.py"
    env = dict(os.environ)
    env.update({
        "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
        "PYTHONUTF8": "0", "PYTHONIOENCODING": "utf-8",
    })
    command = [sys.executable, str(helper)]
    run_kwargs = {
        "cwd": str(guard.REPOSITORY_ROOT), "env": env,
        "capture_output": True, "text": True, "encoding": "utf-8",
        "timeout": 30, "shell": False,
    }
    ticket = guard._reviewed_run_ticket(command, run_kwargs)
    assert ticket is not None
    popen_kwargs = {
        "cwd": str(guard.REPOSITORY_ROOT), "env": env,
        "stdout": guard.subprocess.PIPE, "stderr": guard.subprocess.PIPE,
        "text": True, "encoding": "utf-8", "shell": False,
    }
    assert guard._safe_popen_from_run(command, popen_kwargs, ticket)
    assert not guard._safe_popen_from_run(command, popen_kwargs, ticket)

    changed_timeout = {**run_kwargs, "timeout": 300}
    assert guard._reviewed_run_ticket(command, changed_timeout) is None
    assert guard._reviewed_run_ticket(
        [sys.executable, str(helper), "--unreviewed"], run_kwargs,
    ) is None
