from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QObject, QPointF, QTimer, Qt, qVersion
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "v2" / "app"
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(REPO / "src"))

import main as app_main  # noqa: E402


RESULT: dict[str, object] = {
    "probe": "FUNCTION-CLOSURE01 official Qt6 isolated app integration",
    "evidence_kind": "official Qt 6.8.3 offscreen QML runtime plus synthetic isolated services",
    "real_system_clipboard_access": False,
    "target_program_started": False,
    "product_user_profile_access": False,
}
WINDOW_SIZE = os.environ.get("FC01_WINDOW_SIZE", "1366x768")
RESULTS_TAG = os.environ.get("FC01_RESULTS_TAG", WINDOW_SIZE.replace("x", "-"))
RESULTS_DIR = Path(__file__).resolve().parents[1] / "results" / RESULTS_TAG
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
MESSAGES: list[dict[str, str]] = []
_BASE_TEMP = Path(tempfile.mkdtemp(prefix="function-closure01-qt-")).resolve()
for name in ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP"):
    path = _BASE_TEMP / name.lower()
    path.mkdir(parents=True, exist_ok=True)
    os.environ[name] = str(path)


def _qt_message_handler(kind, context, message):
    MESSAGES.append({"type": str(kind), "message": str(message)[:1000]})


from PySide6.QtCore import qInstallMessageHandler  # noqa: E402
qInstallMessageHandler(_qt_message_handler)


def _wait():
    QTest.qWait(120)
    app = QGuiApplication.instance()
    if app is not None:
        app.processEvents()


def _find(root, name):
    value = root.findChild(QQuickItem, name)
    if value is None and isinstance(root, QQuickWindow):
        stack = [root.contentItem()]
        while stack:
            item = stack.pop()
            if item is None:
                continue
            if str(item.objectName()) == name:
                value = item
                break
            stack.extend(item.childItems())
    if value is None:
        raise RuntimeError(f"QML item not found: {name}")
    return value


def _visual_names(root, token):
    if not isinstance(root, QQuickWindow):
        return []
    names, stack = [], [root.contentItem()]
    while stack:
        item = stack.pop()
        if item is None:
            continue
        name = str(item.objectName())
        if token in name:
            names.append(name)
        stack.extend(item.childItems())
    return names


def _click(window, item):
    if not item.isVisible() or not item.isEnabled():
        raise RuntimeError(
            f"item is not visible/enabled: {item.objectName()} "
            f"visible={item.isVisible()} enabled={item.isEnabled()}"
        )
    center = QPointF(item.width() / 2.0, item.height() / 2.0)
    position = item.mapToScene(center).toPoint()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, position)
    _wait()


def _key_text(window, text):
    for character in text:
        key = Qt.Key.Key_Space if character == " " else Qt.Key(ord(character.upper()))
        QTest.keyClick(window, key)
    _wait()


def _capture(window, name, *, theme="", density=""):
    image = window.grabWindow()
    if image.isNull():
        raise RuntimeError(f"Qt offscreen screenshot was empty: {name}")
    destination = RESULTS_DIR / name
    if not image.save(str(destination), "PNG"):
        raise RuntimeError(f"Qt offscreen screenshot could not be saved: {name}")
    return {
        "file": str(destination.relative_to(REPO)),
        "pixel_size": [int(image.width()), int(image.height())],
        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "logical_window": [int(window.width()), int(window.height())],
        "theme": theme,
        "density": density,
        "evidence_kind": "Qt 6.8.3 offscreen render; not Windows native interaction",
    }


class CapturingEngine(app_main.QQmlApplicationEngine):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
        if not font_path.is_file():
            raise RuntimeError("local Windows Chinese font was not available for readable evidence")
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        if font_id < 0 or "Microsoft YaHei UI" not in families:
            raise RuntimeError(f"could not register local Chinese font: {families}")
        app = QGuiApplication.instance()
        app.setFont(QFont("Microsoft YaHei UI"))
        RESULT["font"] = {
            "source": str(font_path),
            "registration_id": font_id,
            "families": list(families),
            "selected_family": "Microsoft YaHei UI",
            "scope": "local Qt offscreen evidence only; not a product font packaging test",
        }

    def load(self, url):
        super().load(url)
        QTimer.singleShot(250, self.run_scenario)

    def run_scenario(self):
        try:
            app = QGuiApplication.instance()
            root = self.rootObjects()[0] if self.rootObjects() else None
            if root is None or not isinstance(root, QQuickWindow):
                raise RuntimeError("official App.qml did not produce a QQuickWindow")
            root.show()
            _wait()
            ctx = self.rootContext()
            shell = ctx.contextProperty("shell")
            core = ctx.contextProperty("workspaceCore")
            user_bridge = ctx.contextProperty("workspaceUserApplication")
            associations = ctx.contextProperty("workspaceAssociations")
            favorites = ctx.contextProperty("favoritesStore")
            clipboard = ctx.contextProperty("clipboardReader")
            if not all((shell, core, user_bridge, associations, favorites, clipboard)):
                raise RuntimeError("official isolated app composition omitted a required bridge")

            # A missing service must stay visibly unavailable; this is not a
            # permission grant and must never synthesize registration success.
            from user_application_workspace_bridge import UserApplicationWorkspaceBridge
            unavailable_bridge = UserApplicationWorkspaceBridge(None)
            unavailable_result = {
                "enabled": bool(unavailable_bridge.enabled),
                "select_rejected": not bool(unavailable_bridge.selectExecutable("C:/not-a-real-app.exe")),
                "register_rejected": not bool(unavailable_bridge.registerSelected()),
            }
            if not all((not unavailable_result["enabled"], unavailable_result["select_rejected"],
                        unavailable_result["register_rejected"])):
                raise RuntimeError("missing application-registration service did not fail closed")
            RESULT["FC01-A-unavailable-service"] = {
                "result": "PASS",
                **unavailable_result,
                "interpretation": "no service attached; does not claim a distinct permission-denial path",
            }

            page_loader = _find(root, "pageLoader")

            # FC01-A: choose a repository-owned synthetic .exe without launching it,
            # then use the real AppsPage confirmation button and the existing adapter.
            if not shell.navigate("apps"):
                raise RuntimeError("navigation to AppsPage was rejected unexpectedly")
            _wait()
            apps_page = page_loader.property("item")
            if apps_page is None or apps_page.objectName() != "appsPage":
                raise RuntimeError("AppsPage failed to load in official App.qml")
            RESULT.setdefault("screenshots", {})["apps-page"] = _capture(
                root, "fc01-a-apps-page-offscreen.png")
            adapter = user_bridge.adapter
            before_rows = int(adapter._store.connection.execute(
                "SELECT COUNT(*) FROM application_targets").fetchone()[0])
            invalid = Path(adapter._root) / "FUNCTION-CLOSURE01-invalid.txt"
            invalid.write_text("synthetic non-executable selection", encoding="utf-8")
            invalid_accepted = bool(user_bridge.selectExecutable(str(invalid)))
            if invalid_accepted or user_bridge.canRegister or user_bridge.registerSelected():
                raise RuntimeError("invalid non-.exe path was accepted or registered")
            if int(adapter._store.connection.execute(
                    "SELECT COUNT(*) FROM application_targets").fetchone()[0]) != before_rows:
                raise RuntimeError("invalid selection changed the application registry")
            RESULT["FC01-A-invalid-path"] = {
                "result": "PASS", "non_executable_path_accepted": invalid_accepted,
                "can_register": bool(user_bridge.canRegister), "registry_unchanged": True,
                "status": str(user_bridge.status),
            }
            synthetic_source = REPO / "v2" / "app" / "evidence" / "test_targets" / "workspace_launch_smoke.exe"
            payload = synthetic_source.read_bytes()
            expected_hash = "db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907"
            if hashlib.sha256(payload).hexdigest() != expected_hash:
                raise RuntimeError("repository synthetic test target hash mismatch")
            selected = Path(adapter._root) / "FUNCTION-CLOSURE01-SYNTHETIC-NOT-TO-RUN.exe"
            selected.write_bytes(payload)
            selection_ok = bool(user_bridge.selectExecutable(str(selected)))
            _wait()
            if not selection_ok or not user_bridge.canRegister:
                raise RuntimeError(f"synthetic app selection did not become registerable: {user_bridge.status}")
            register_button = _find(root, "registerSelectedApplication")
            _click(root, register_button)
            confirm_button = _find(root, "confirmAppRegistration")
            _wait()
            if not confirm_button.isVisible() or not confirm_button.isEnabled():
                raise RuntimeError("app registration confirmation was not safely available")
            RESULT.setdefault("screenshots", {})["app-registration-confirmation"] = _capture(
                root, "fc01-a-registration-confirmation-offscreen.png")
            cancel_button = _find(root, "cancelAppRegistration")
            _click(root, cancel_button)
            if bool(user_bridge.registered) or int(adapter._store.connection.execute(
                    "SELECT COUNT(*) FROM application_targets").fetchone()[0]) != before_rows:
                raise RuntimeError("cancelling registration created a target")
            RESULT["FC01-A-confirmation-cancel"] = {
                "result": "PASS", "registered_after_cancel": bool(user_bridge.registered),
                "registry_unchanged": True,
            }
            _click(root, register_button)
            confirm_button = _find(root, "confirmAppRegistration")
            _click(root, confirm_button)
            if not user_bridge.registered or user_bridge.authorized:
                raise RuntimeError("application registration did not remain ungranted")
            if not any(Path(row["path"]) == selected for row in adapter._registered_targets.values()):
                raise RuntimeError("registered app identity was not read back from the isolated service")
            after_rows = int(adapter._store.connection.execute(
                "SELECT COUNT(*) FROM application_targets").fetchone()[0])
            if after_rows != before_rows + 1:
                raise RuntimeError("app registration did not create exactly one registry row")
            duplicate_selection = bool(user_bridge.selectExecutable(str(selected)))
            duplicate_registration = bool(user_bridge.registerSelected())
            duplicate_rows = int(adapter._store.connection.execute(
                "SELECT COUNT(*) FROM application_targets").fetchone()[0])
            if not duplicate_selection or duplicate_registration or duplicate_rows != after_rows:
                raise RuntimeError("duplicate application selection created another registry entry")
            RESULT["FC01-A"] = {
                "result": "PASS",
                "selection": "synthetic repository payload copied into isolated app fixture root",
                "selection_service_accepted": selection_ok,
                "actual_qml_confirmation_button_mouse_event": True,
                "registered": bool(user_bridge.registered),
                "authorized": bool(user_bridge.authorized),
                "target_program_started": False,
                "persistent_registry_count_before_after": [before_rows, after_rows],
                "duplicate_selection_reused_existing_identity": duplicate_selection,
                "duplicate_register_rejected": not duplicate_registration,
                "registry_count_after_duplicate": duplicate_rows,
                "details": "Existing V1 TaskService and UserSelectedApplicationAdapter performed registration; page did not grant or launch.",
            }

            # Build two normal, reference-only associations in the isolated LocalStore.
            selected_workspace = str(core.selectedId)
            if not selected_workspace or not bool(core.selectedEnabled):
                raise RuntimeError("isolated workspace is not in a selectable enabled state")
            workspace_ids = [str(row["workspace_id"]) for row in core.workspaces]
            favorite_target_id = next((value for value in workspace_ids if value != selected_workspace), "")
            blocked_target_id = next((value for value in workspace_ids
                                      if value not in {selected_workspace, favorite_target_id}), "")
            if not favorite_target_id or not blocked_target_id:
                raise RuntimeError("isolated fixture did not provide three workspace identities")
            favorite_added = bool(favorites.addTarget("workspace", favorite_target_id))
            favorite_associated = bool(associations.associateFavorite("workspace", favorite_target_id))
            if not (favorite_added and favorite_associated):
                raise RuntimeError(
                    f"isolated favorite setup failed: favorite={favorite_added}, "
                    f"favorite_association={favorite_associated}"
                )

            # Workspace favorite navigation must travel through App.qml's existing
            # requestNavigate/openFavoriteTarget path.
            if not shell.navigate("workspace"):
                raise RuntimeError("navigation to workspace was rejected unexpectedly")
            _wait()
            workspace_loader = page_loader.property("item")
            workspace_page = workspace_loader.property("item") if workspace_loader else None
            if workspace_page is None or workspace_page.objectName() != "workspaceCorePage":
                raise RuntimeError("WorkspaceCorePage failed to load in the official workspace loader")
            workspace_page.setProperty("workspaceDetailTab", "associations")
            _wait()
            RESULT.setdefault("screenshots", {})["workspace-associations"] = _capture(
                root, "fc01-b-workspace-associations-offscreen.png")
            association_repeater = workspace_page.findChild(QQuickItem, "workspaceAssociationRows")
            association_delegate = association_repeater.itemAt(0) if association_repeater else None
            RESULT["favorite_button_diagnostics"] = {
                "rows": list(associations.associations),
                "selected_workspace": str(core.selectedId),
                "tab": str(workspace_page.property("workspaceDetailTab")),
                "workspace_visible": bool(workspace_page.isVisible()),
                "workspace_size": [workspace_page.width(), workspace_page.height()],
                "card_visible": bool(workspace_page.findChild(QQuickItem, "workspaceAssociationsCard").isVisible())
                    if workspace_page.findChild(QQuickItem, "workspaceAssociationsCard") else None,
                "repeater_count": int(association_repeater.property("count")) if association_repeater else None,
                "repeater_item_at_zero": bool(association_delegate),
                "delegate_object_names": [str(obj.objectName()) for obj in
                    association_delegate.findChildren(QObject)] if association_delegate else [],
                "matching_objects": _visual_names(root, "workspaceAssociation"),
            }

            favorite_button = _find(root, f"openWorkspaceAssociation_favorite_{favorite_target_id}")
            _click(root, favorite_button)
            _wait()
            if str(shell.currentPage) != "workspace" or str(core.selectedId) != favorite_target_id:
                raise RuntimeError(f"favorite did not select the associated workspace: {core.selectedId}")
            RESULT["FC01-B-favorite"] = {
                "result": "PASS",
                "actual_qml_button_mouse_event": True,
                "route_after_action": str(shell.currentPage),
                "workspace_after_action": str(core.selectedId),
                "navigation_guard_path": "WorkspaceCorePage signal -> App.qml openFavoriteTarget -> FavoritesBridge.selectTarget -> WorkspaceCoordinator/WorkspaceEditor",
                "permissions_changed": False,
                "target_program_started": False,
            }

            # The selected workspace has a separate saved association to a third
            # workspace so the dirty-draft selection guard has a real target.
            dirty_source_id = str(core.selectedId)
            second_favorite_added = bool(favorites.addTarget("workspace", blocked_target_id))
            second_association_added = bool(associations.associateFavorite("workspace", blocked_target_id))
            if not (second_favorite_added and second_association_added):
                raise RuntimeError(
                    f"could not attach the second isolated favorite: target={blocked_target_id}, "
                    f"favorite={second_favorite_added}, association={second_association_added}, "
                    f"favorites_status={favorites.status}, association_status={associations.status}"
                )
            workspace_loader = page_loader.property("item")
            workspace_page = workspace_loader.property("item") if workspace_loader else None
            workspace_page.setProperty("workspaceDetailTab", "overview")
            _wait()
            name_field = _find(root, "coreWorkspaceNameInput")
            name_field.forceActiveFocus()
            QTest.keyClick(root, Qt.Key.Key_End)
            _key_text(root, " draft")
            _wait()
            if not bool(core.dirty):
                raise RuntimeError("Qt keyboard input did not create an isolated dirty workspace draft")
            workspace_page.setProperty("workspaceDetailTab", "associations")
            _wait()
            favorite_button = _find(root, f"openWorkspaceAssociation_favorite_{blocked_target_id}")
            _click(root, favorite_button)
            if (str(shell.currentPage) != "workspace" or str(core.selectedId) != dirty_source_id
                    or not bool(core.dirty)):
                raise RuntimeError("dirty workspace favorite navigation was not blocked with draft preserved")
            RESULT["FC01-B-favorite-draft-guard"] = {
                "result": "PASS",
                "dirty_created_by_qt_key_events": True,
                "selection_blocked": str(core.selectedId) == dirty_source_id,
                "draft_retained": bool(core.dirty),
                "one_shot_favorite_token_cleared": not bool(root.property("pendingFavoriteToken")),
            }
            # Isolated probe cleanup: discard only this newly created synthetic draft.
            core.discardAndReload()
            _wait()
            if bool(core.dirty):
                raise RuntimeError("isolated draft cleanup did not return to a clean state")
            favorite_button = _find(root, f"openWorkspaceAssociation_favorite_{blocked_target_id}")
            _click(root, favorite_button)
            _wait()
            if str(core.selectedId) != blocked_target_id:
                raise RuntimeError("favorite did not work after the dirty draft was explicitly discarded")
            preset_associated = bool(associations.associateClipboardPreset(
                "合成文本整理", "fc01-preset-001", ["trim"],
            ))
            if not preset_associated:
                raise RuntimeError("could not save the isolated clipboard preset association")
            workspace_page.setProperty("workspaceDetailTab", "associations")

            workspace_page.setProperty("workspaceDetailTab", "overview")
            _wait()
            name_field = _find(root, "coreWorkspaceNameInput")
            name_field.forceActiveFocus()
            QTest.keyClick(root, Qt.Key.Key_End)
            _key_text(root, " pending")
            _wait()
            if not bool(core.dirty):
                raise RuntimeError("Qt keyboard input did not create the preset navigation draft")
            workspace_page.setProperty("workspaceDetailTab", "associations")
            _wait()
            preset_button = _find(root, "useWorkspaceClipboardPreset_fc01-preset-001")
            _click(root, preset_button)
            if str(shell.currentPage) != "workspace" or not bool(core.dirty):
                raise RuntimeError("dirty draft did not block clipboard preset navigation")
            if root.property("pendingWorkspaceClipboardPreset") is None:
                raise RuntimeError("deferred preset navigation was not retained for the explicit decision")
            continue_button = _find(root, "continueWorkspaceDraftEditing")
            if not continue_button.isVisible():
                raise RuntimeError("workspace draft guard did not appear for preset navigation")
            _click(root, continue_button)
            if root.property("pendingWorkspaceClipboardPreset") is not None:
                raise RuntimeError("cancelled deferred navigation left a stale clipboard preset")
            core.discardAndReload()
            _wait()
            if bool(core.dirty):
                raise RuntimeError("preset guard probe draft cleanup did not complete")
            RESULT["FC01-B-clipboard-preset-draft-guard"] = {
                "result": "PASS",
                "dirty_created_by_qt_key_events": True,
                "navigation_blocked": str(shell.currentPage) == "workspace",
                "draft_retained_until_test_cleanup": True,
                "continue_editing_cleared_one_shot_preset": root.property("pendingWorkspaceClipboardPreset") is None,
                "clipboard_text_read_or_written": False,
            }
            workspace_page.setProperty("workspaceDetailTab", "associations")

            # Clipboard preset application validates its association again after
            # guarded navigation. Replace the backend with a fail-closed spy so any
            # implicit read/write attempt is visible and never reaches the OS.
            clipboard_calls = {"backend_factory": 0}

            def denied_clipboard_factory():
                clipboard_calls["backend_factory"] += 1
                raise RuntimeError("probe denies access to the real system clipboard")

            clipboard._backend_factory = denied_clipboard_factory
            preset_button = _find(root, "useWorkspaceClipboardPreset_fc01-preset-001")
            _click(root, preset_button)
            _wait()
            if str(shell.currentPage) != "clipboard":
                raise RuntimeError(f"clipboard preset did not navigate: {shell.currentPage}")
            clipboard_page = page_loader.property("item")
            selected_value = clipboard_page.property("selectedTransformOperations")
            selected_value = selected_value.toVariant() if hasattr(selected_value, "toVariant") else selected_value
            selected_ops = list(selected_value or [])
            if selected_ops != ["trim"]:
                raise RuntimeError(
                    f"clipboard preset did not prefill exact operations: {selected_ops}; "
                    f"page_status={clipboard_page.property('statusText')}; "
                    f"bridge_status={associations.status}"
                )
            if clipboard_calls["backend_factory"] != 0 or clipboard._snapshots or clipboard._transform_previews:
                raise RuntimeError("preset path unexpectedly accessed clipboard or created a preview")
            RESULT["FC01-B-clipboard-preset"] = {
                "result": "PASS",
                "actual_qml_button_mouse_event": True,
                "route_after_action": str(shell.currentPage),
                "selected_operations": selected_ops,
                "clipboard_backend_factory_calls": clipboard_calls["backend_factory"],
                "snapshots_created": len(clipboard._snapshots),
                "transform_previews_created": len(clipboard._transform_previews),
                "clipboard_text_read_or_written": False,
                "permissions_changed": False,
                "task_started": False,
            }
            RESULT.setdefault("screenshots", {})["clipboard-preset-prefill"] = _capture(
                root, "fc01-b-clipboard-preset-offscreen.png")

            removed = bool(associations.removeClipboardPreset("fc01-preset-001"))
            stale_preset = associations.prepareClipboardPreset(
                "fc01-preset-001", str(core.selectedId))
            if not removed or bool(stale_preset.get("success")):
                raise RuntimeError("removed clipboard preset remained usable")
            RESULT["FC01-B-stale-preset"] = {
                "result": "PASS", "association_removed": removed,
                "stale_preset_accepted": bool(stale_preset.get("success")),
                "status": str(stale_preset.get("message", "")),
            }

            # Use the real SettingsPage controls, not direct preference mutation,
            # to collect the small affected-page theme/density matrix.
            preferences = ctx.contextProperty("preferences")
            visual_matrix = []
            for theme in ("light", "dark"):
                for density in ("standard", "compact"):
                    if not shell.navigate("settings"):
                        raise RuntimeError("could not open real SettingsPage for visual matrix")
                    _wait()
                    settings_page = page_loader.property("item")
                    if settings_page is None or settings_page.objectName() != "settingsPage":
                        raise RuntimeError("SettingsPage did not load for theme/density matrix")
                    _click(root, _find(root, "themeLightButton" if theme == "light" else "themeDarkButton"))
                    _click(root, _find(root, "densityStandardButton" if density == "standard"
                                       else "densityCompactButton"))
                    if (str(preferences.theme) != theme or str(preferences.density) != density
                            or str(settings_page.property("currentTheme")) != theme
                            or str(settings_page.property("currentDensity")) != density):
                        raise RuntimeError(
                            f"real settings controls did not apply {theme}/{density}: "
                            f"prefs={preferences.theme}/{preferences.density}, "
                            f"page={settings_page.property('currentTheme')}/"
                            f"{settings_page.property('currentDensity')}"
                        )
                    if not shell.navigate("apps"):
                        raise RuntimeError("could not open AppsPage for visual matrix")
                    _wait()
                    apps_page = page_loader.property("item")
                    visual_matrix.append(_capture(
                        root, f"apps-{theme}-{density}.png", theme=theme, density=density))
                    if not shell.navigate("workspace"):
                        raise RuntimeError("could not open WorkspaceCorePage for visual matrix")
                    _wait()
                    workspace_loader = page_loader.property("item")
                    workspace_page = workspace_loader.property("item") if workspace_loader else None
                    if workspace_page is None or workspace_page.objectName() != "workspaceCorePage":
                        raise RuntimeError("WorkspaceCorePage did not load for visual matrix")
                    workspace_page.setProperty("workspaceDetailTab", "associations")
                    _wait()
                    visual_matrix.append(_capture(
                        root, f"workspace-associations-{theme}-{density}.png",
                        theme=theme, density=density))
                    if not shell.navigate("clipboard"):
                        raise RuntimeError("could not open ClipboardPage for visual matrix")
                    _wait()
                    visual_matrix.append(_capture(
                        root, f"clipboard-preset-{theme}-{density}.png",
                        theme=theme, density=density))
            RESULT["visual_matrix"] = {
                "settings_controls_used": True,
                "settings_values_rechecked": True,
                "screenshots": visual_matrix,
            }

            RESULT["environment"] = {
                "PySide6": __import__("PySide6").__version__,
                "Qt": qVersion(),
                "platform": QGuiApplication.platformName(),
                "QT_QPA_PLATFORM": os.environ.get("QT_QPA_PLATFORM"),
                "logical_window": [root.width(), root.height()],
            }
            RESULT["warnings"] = [m for m in MESSAGES if "Error" in m["message"] or "Warning" in m["message"]]
            RESULT["result"] = "PASS"
        except Exception as exc:
            RESULT["result"] = "FAIL"
            RESULT["error"] = f"{type(exc).__name__}: {exc}"
            RESULT["traceback"] = traceback.format_exc()
            RESULT["warnings"] = MESSAGES
        finally:
            try:
                QTimer.singleShot(0, QGuiApplication.instance().quit)
            except Exception:
                pass


_ORIGINAL_ENGINE = app_main.QQmlApplicationEngine
app_main.QQmlApplicationEngine = CapturingEngine
sys.argv = [str(APP_DIR / "main.py"), "--dev-isolated-db", "--dev-workspace-user-app-lab",
            "--dev-window-size", WINDOW_SIZE]
exit_code = app_main.main()
RESULT["app_exit_code"] = int(exit_code)
RESULT["qt_messages"] = MESSAGES
payload = json.dumps(RESULT, ensure_ascii=False, indent=2, default=str)
evidence_path = RESULTS_DIR / "integration-qt-offscreen-1366.json"
evidence_path.write_text(payload + "\n", encoding="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
print(payload)
raise SystemExit(0 if RESULT.get("result") == "PASS" and exit_code == 0 else 1)
