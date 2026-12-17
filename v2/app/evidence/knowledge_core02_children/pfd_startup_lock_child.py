"""Fixed synthetic child for the PFD cross-process session-lock regression."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        return 64
    app_root = Path(argv[1]).resolve(strict=True)
    src_root = Path(argv[2]).resolve(strict=True)
    local_app_data = Path(argv[3]).resolve(strict=True)
    marker_token = argv[4]
    marker = local_app_data.parent / ".pfd-startup-lock-owned"
    if (not re.fullmatch(r"[0-9a-f]{48}", marker_token)
            or local_app_data.name != "LocalAppData"
            or not marker.is_file()
            or marker.is_symlink()
            or marker.read_text(encoding="ascii") != marker_token):
        return 65

    sys.path[:0] = [str(app_root), str(src_root)]
    from domain.persistent_app_workspace import (
        PersistentDataLease,
        PersistentWorkspaceAccessError,
        PersistentWorkspaceBusyError,
        PersistentWorkspaceUnverifiedError,
        resolve_persistent_data_root,
    )

    try:
        profile_root = resolve_persistent_data_root(local_app_data, profile="product")
        lease = PersistentDataLease(profile_root, profile="product")
    except PersistentWorkspaceBusyError as exc:
        print(json.dumps({
            "result": "confirmed_busy",
            "message": str(exc),
            "windows_error_code": exc.windows_error_code,
            "source_errno": exc.source_errno,
        }, ensure_ascii=False))
        return 23
    except PersistentWorkspaceAccessError as exc:
        print(json.dumps({"result": "access_denied", "message": str(exc)}, ensure_ascii=False))
        return 24
    except PersistentWorkspaceUnverifiedError as exc:
        print(json.dumps({"result": "unverified", "message": str(exc)}, ensure_ascii=False))
        return 25
    else:
        lease.close()
        print(json.dumps({"result": "opened"}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
