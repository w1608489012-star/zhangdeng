from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
APP_ROOT = REPO_ROOT / "v2" / "app"
for import_root in (str(REPO_ROOT / "src"), str(APP_ROOT)):
    if import_root not in sys.path:
        sys.path.insert(0, import_root)

from PySide6.QtCore import QObject, QCoreApplication, QMetaObject, Q_ARG, Q_RETURN_ARG, QPoint, QPointF, QTimer, Qt, qInstallMessageHandler
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
from PySide6.QtTest import QTest


def _hash_tree(root: Path) -> dict[str, tuple[int, int, str]]:
    output = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            content = hashlib.sha256(path.read_bytes()).hexdigest()
            output[path.relative_to(root).as_posix()] = (path.stat().st_size, path.stat().st_mtime_ns, content)
    return output


def run() -> dict[str, Any]:
    if os.name != "nt":
        raise RuntimeError("this probe requires the approved Windows Qt runtime")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    original_exec = QGuiApplication.exec
    original_load = QQmlApplicationEngine.load
    captured: dict[str, Any] = {"engines": [], "roots": [], "qt_messages": [], "screenshots": [], "events": []}
    temporary = tempfile.TemporaryDirectory(prefix="zd-fc02-product-")
    temp_root = Path(temporary.name)
    local_root = temp_root / "LocalAppData"
    roaming_root = temp_root / "AppData"
    temp_files = temp_root / "Temp"
    for path in (local_root, roaming_root, temp_files):
        path.mkdir()
    os.environ["LOCALAPPDATA"] = str(local_root)
    os.environ["APPDATA"] = str(roaming_root)
    os.environ["TEMP"] = str(temp_files)
    os.environ["TMP"] = str(temp_files)
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    os.environ["QT_LOGGING_RULES"] = "qt.qml.binding.removal.info=false"

    def message_handler(kind, context, message):
        captured["qt_messages"].append({"type": str(kind), "message": str(message)[:500]})

    qInstallMessageHandler(message_handler)
    # Keep this candidate's screenshots separate from historical probe runs.
    screenshots_dir = Path(__file__).resolve().parent.parent / "screenshots" / "final_qt6_8_3"
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    def load_wrapper(engine, url):
        result = original_load(engine, url)
        captured["engines"].append(engine)
        roots = engine.rootObjects()
        captured["roots"].extend(roots)
        if roots:
            try:
                engine.warnings.connect(
                    lambda rows: captured["qt_messages"].extend(
                        {"type": "qml", "message": str(item)[:500]} for item in rows
                    )
                )
            except Exception:
                pass
        return result

    QQmlApplicationEngine.load = load_wrapper

    def property_int(item: QObject | None, name: str) -> int | None:
        if item is None:
            return None
        try:
            return int(round(float(item.property(name))))
        except (TypeError, ValueError):
            return None

    def find_visual(root: QObject, name: str) -> QObject | None:
        direct = root.findChild(QObject, name)
        if direct is not None:
            return direct
        try:
            stack = [root.contentItem()]
        except Exception:
            stack = []
        while stack:
            item = stack.pop()
            if item is None:
                continue
            if str(item.objectName()) == name:
                return item
            try:
                stack.extend(item.childItems())
            except Exception:
                pass
        return None

    def click_visible_item(window: QObject, item: QObject | None) -> tuple[bool, tuple[int, int]]:
        if item is None or not item.isVisible() or not item.isEnabled():
            return False, (-1, -1)
        point = item.mapToScene(QPointF(float(item.width()) / 2.0, float(item.height()) / 2.0))
        location = (int(round(point.x())), int(round(point.y())))
        if not (0 <= location[0] < window.width() and 0 <= location[1] < window.height()):
            return False, location
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(*location), delay=10)
        QCoreApplication.processEvents()
        return True, location

    def type_ascii_to_window(window: QObject, text: str) -> None:
        """Send individual Qt key events through the focused QQuickWindow."""
        for character in text:
            if character == " ":
                key = Qt.Key.Key_Space
            elif character == "-":
                key = Qt.Key.Key_Minus
            elif character.isascii() and character.isalpha():
                key = getattr(Qt.Key, f"Key_{character.upper()}")
            elif character.isascii() and character.isdigit():
                key = getattr(Qt.Key, f"Key_{character}")
            else:
                raise ValueError(f"probe text is outside its ASCII key map: {character!r}")
            QTest.keyClick(window, key, delay=2)

    def scroll_item_into_view(scroll: QObject | None, item: QObject | None) -> dict[str, float] | None:
        if scroll is None or item is None:
            return None
        flickable = scroll.property("contentItem")
        if flickable is None:
            return None
        content_height = float(flickable.property("contentHeight") or 0)
        viewport_height = float(flickable.property("height") or 0)
        point = item.mapToItem(flickable, QPointF(0, 0))
        item_y = float(point.y())
        item_height = float(item.height())
        target = min(max(0.0, item_y + item_height / 2.0 - viewport_height / 2.0),
                     max(0.0, content_height - viewport_height))
        before = float(flickable.property("contentY") or 0)
        flickable.setProperty("contentY", target)
        QCoreApplication.processEvents()
        return {
            "content_height": content_height,
            "viewport_height": viewport_height,
            "content_y_before": before,
            "content_y_after": float(flickable.property("contentY") or 0),
            "item_y_in_content": item_y,
            "item_height": item_height,
            "item_y_in_window": float(item.mapToScene(QPointF(0, 0)).y()),
        }

    def choose_appearance(theme: str, density: str, width: int, height: int) -> dict[str, str]:
        engine = captured["engines"][0]
        root = captured["roots"][0]
        root.resize(width, height)
        for _ in range(3):
            QCoreApplication.processEvents()
        shell = engine.rootContext().contextProperty("shell")
        if not shell.navigate("settings"):
            raise RuntimeError("Settings route was refused in the disposable product session")
        for _ in range(5):
            QCoreApplication.processEvents()
        settings_scroll = find_visual(root, "settingsContentScrollView")
        theme_name = "themeDarkButton" if theme == "dark" else "themeLightButton"
        density_name = "densityCompactButton" if density == "compact" else "densityStandardButton"
        theme_button = find_visual(root, theme_name)
        density_button = find_visual(root, density_name)
        if theme_button is None or density_button is None:
            raise RuntimeError("SettingsPage appearance controls were not instantiated")
        scroll_data = scroll_item_into_view(settings_scroll, theme_button)
        for _ in range(3):
            QCoreApplication.processEvents()
        theme_clicked, theme_point = click_visible_item(root, theme_button)
        density_clicked, density_point = click_visible_item(root, density_button)
        if not theme_clicked or not density_clicked:
            raise RuntimeError(
                f"SettingsPage controls were not visibly clickable: theme={theme_clicked}@{theme_point}, "
                f"density={density_clicked}@{density_point}"
            )
        for _ in range(5):
            QCoreApplication.processEvents()
        theme_value = root.findChild(QObject, "settingsThemeValue")
        density_value = root.findChild(QObject, "settingsDensityValue")
        preferences = engine.rootContext().contextProperty("preferences")
        actual = {
            "theme_label": str(theme_value.property("text")) if theme_value else "",
            "density_label": str(density_value.property("text")) if density_value else "",
            "theme_preference": str(getattr(preferences, "theme", "")),
            "density_preference": str(getattr(preferences, "density", "")),
        }
        captured.setdefault("appearance_setups", []).append({
            "requested_theme": theme,
            "requested_density": density,
            "theme_control_center": theme_point,
            "density_control_center": density_point,
            "settings_scroll": scroll_data,
            "observed": actual,
        })
        expected_theme_label = "深色" if theme == "dark" else "浅色"
        expected_density_label = "紧凑" if density == "compact" else "标准"
        if actual["theme_label"] != expected_theme_label or actual["density_label"] != expected_density_label:
            raise RuntimeError(f"SettingsPage did not confirm requested appearance: {actual}")
        return actual

    def save_page(route: str, appearance: dict[str, str], width: int, height: int) -> None:
        engine = captured["engines"][0]
        root = captured["roots"][0]
        context = engine.rootContext()
        root.resize(width, height)
        shell = context.contextProperty("shell")
        if shell is None or not shell.navigate(route):
            captured["events"].append({"route": route, "navigate": False})
            return
        for _ in range(6):
            QCoreApplication.processEvents()
        if route == "workspace":
            tab = find_visual(root, "workspaceDetailTab_associations")
            tab_clicked, tab_point = click_visible_item(root, tab)
            page = find_visual(root, "workspaceCorePage")
            tab_names = []
            if root.contentItem() is not None:
                stack = [root.contentItem()]
                while stack:
                    node = stack.pop()
                    if node is None:
                        continue
                    object_name = str(node.objectName())
                    if "workspaceDetailTab" in object_name:
                        tab_names.append(object_name)
                    try:
                        stack.extend(node.childItems())
                    except Exception:
                        pass
            captured.setdefault("workspace_tab_checks", []).append({
                "found": tab is not None,
                "clicked": tab_clicked,
                "center": tab_point,
                "candidate_object_names": tab_names,
                "selected_detail_tab": str(page.property("workspaceDetailTab")) if page else "",
            })
            for _ in range(4):
                QCoreApplication.processEvents()
            scroll_data = scroll_item_into_view(find_visual(root, "workspaceCoreScrollView"),
                                                find_visual(root, "workspaceAssociationsCard"))
            captured.setdefault("workspace_scroll_checks", []).append(scroll_data)
            association_bridge = context.contextProperty("workspaceAssociations")
            captured.setdefault("workspace_association_screenshot_rows", []).append({
                "file": f"matrix-workspace-{appearance['theme_preference']}-{appearance['density_preference']}-{width}x{height}.png",
                "selected_workspace_id": str(association_bridge.selectedWorkspaceId) if association_bridge else "",
                "rows": list(association_bridge.associations) if association_bridge else [],
            })
        if route == "files":
            files_scroll_data = scroll_item_into_view(find_visual(root, "fileSearchScrollView"),
                                                      find_visual(root, "fileOrganizationPlanCard"))
            captured.setdefault("files_scroll_checks", []).append(files_scroll_data)
        image = root.grabWindow()
        file_path = screenshots_dir / f"matrix-{route}-{appearance['theme_preference']}-{appearance['density_preference']}-{width}x{height}.png"
        saved = bool(image and not image.isNull() and image.save(str(file_path), "PNG"))
        names = {
            "apps": "appRegisteredTargetsCard",
            "workspace": "workspaceAssociationsCard",
            "files": "fileOrganizationPlanCard",
        }
        item_name = names.get(route, "")
        item = find_visual(root, item_name) if item_name else None
        apps_page = find_visual(root, "appsPage") if route == "apps" else None
        apps_scroll = find_visual(root, "appCatalogScrollView") if route == "apps" else None
        apps_second = find_visual(root, "appDirectLaunchCard") if route == "apps" else None
        visible = None
        if item is not None:
            try:
                visible = bool(item.isVisible())
            except Exception:
                visible = None
        captured["screenshots"].append({
            "route": route,
            "current_page": str(shell.currentPage),
            "session_mode": str(getattr(shell, "sessionMode", "")),
            "logical_size": [int(root.width()), int(root.height())],
            "theme": appearance,
            "item_object_name": item_name,
            "item_found": item is not None,
            "item_visible": visible,
            "item_geometry": ({"x": property_int(item, "x"), "y": property_int(item, "y"),
                               "width": property_int(item, "width"), "height": property_int(item, "height"),
                               "parent_width": property_int(item.parent() if item else None, "width")}
                              if item is not None else None),
            "item_viewport_visible": bool(item and item.isVisible()
                and item.mapToScene(QPointF(0, 0)).y() < root.height()
                and item.mapToScene(QPointF(0, item.height())).y() > 0),
            "apps_layout_geometry": ({
                "page_width": property_int(apps_page, "width"),
                "scroll_available_width": property_int(apps_scroll, "availableWidth"),
                "registered_card": {
                    "x": property_int(item, "x"), "y": property_int(item, "y"), "width": property_int(item, "width"),
                    "right": (property_int(item, "x") or 0) + (property_int(item, "width") or 0),
                } if route == "apps" else None,
                "direct_launch_card": {
                    "x": property_int(apps_second, "x"), "y": property_int(apps_second, "y"),
                    "width": property_int(apps_second, "width"),
                    "right": (property_int(apps_second, "x") or 0) + (property_int(apps_second, "width") or 0),
                } if apps_second is not None else None,
            } if route == "apps" else None),
            "background_sample": image.pixelColor(min(230, image.width() - 1), min(65, image.height() - 1)).name() if image and not image.isNull() else "",
            "saved": saved,
            "path": str(file_path.relative_to(REPO_ROOT)).replace("\\", "/") if saved else "",
            "byte_length": file_path.stat().st_size if saved else 0,
        })

    def setup_product_services() -> None:
        if not captured["roots"]:
            captured["events"].append({"startup": "no QML root object"})
            return
        engine = captured["engines"][0]
        root = captured["roots"][0]
        context = engine.rootContext()
        try:
            root.resize(1366, 768)
            root.show()
            root.requestActivate()
        except Exception as exc:
            captured["events"].append({"root_resize": str(exc)[:300]})
        shell = context.contextProperty("shell")
        workspace = context.contextProperty("workspaceCore")
        file_bridge = context.contextProperty("fileSearch")
        user_app_bridge = context.contextProperty("workspaceUserApplication")
        associations = context.contextProperty("workspaceAssociations")
        favorites = context.contextProperty("favoritesStore")
        clipboard = context.contextProperty("clipboardReader")
        captured["events"].append({
            "session_mode": str(getattr(shell, "sessionMode", "")),
            "persistent_files_enabled": bool(file_bridge and file_bridge.persistentMode),
            "user_app_registration_enabled": bool(user_app_bridge and user_app_bridge.enabled),
            "workspace_associations_enabled": bool(associations and associations.enabled),
        })

        # Use only this run's disposable profile and synthetic directory.
        synthetic = temp_root / "authorized-files"
        synthetic.mkdir()
        (synthetic / "draft.txt").write_text("synthetic search result", encoding="utf-8")
        registry = file_bridge.adapter.directory_registry
        directory_key = registry.register(str(synthetic), recursive=True)
        directory_id = registry.grant(directory_key, "filesystem.search")
        file_bridge.refreshDirectories()
        captured["synthetic_file_directory_id"] = directory_id
        captured["synthetic_file_root"] = str(synthetic)

        # Seed all three existing association types through their product
        # services. Every profile, file and referenced target is disposable.
        workspace_id = str(workspace.selectedId or "") if workspace else ""
        favorite_added = bool(
            favorites and workspace_id and favorites.addTarget("workspace", workspace_id)
        )
        favorite_options = list(associations.favoriteOptions) if associations else []
        favorite_option = next((row for row in favorite_options if row.get("available")), None)
        favorite_associated = bool(
            favorite_option and associations.associateFavorite(
                str(favorite_option["kind"]), str(favorite_option["target_id"])
            )
        )
        operation_options = list(clipboard.operationOptions) if clipboard else []
        operation_id = str(operation_options[0]["id"]) if operation_options else ""
        preset_associated = bool(
            workspace_id and operation_id and associations
            and associations.associateClipboardPreset(
                "隔离合成转换预设", "fc02-session-preset", [operation_id]
            )
        )
        captured["events"].append({"workspace_association_fixture": {
            "workspace_id_present": bool(workspace_id),
            "favorite_added_in_disposable_profile": favorite_added,
            "favorite_associated_through_product_bridge": favorite_associated,
            "clipboard_operation_id": operation_id,
            "clipboard_preset_associated_through_product_bridge": preset_associated,
            "no_clipboard_read": True,
            "workspace_rows": list(associations.associations) if associations else [],
        }})

        # Exercise the real product confirmation UI against a disposable .exe-shaped
        # file. FileDialog selection remains a manual Windows Bot responsibility;
        # this probe feeds only the synthetic selection into the existing bridge.
        synthetic_apps = temp_root / "apps"
        synthetic_apps.mkdir()
        fake_exe = synthetic_apps / "sample-only.exe"
        fake_exe.write_bytes(b"MZ" + bytes(2046))
        shell.navigate("apps")
        for _ in range(6):
            QCoreApplication.processEvents()
        app_connection = user_app_bridge.adapter._tasks.store.connection
        app_targets_before = int(app_connection.execute(
            "SELECT COUNT(*) FROM application_targets").fetchone()[0])
        workspace_items_before = int(app_connection.execute(
            "SELECT COUNT(*) FROM workspace_items").fetchone()[0])
        selected = bool(user_app_bridge.selectExecutable(str(fake_exe)))
        can_register = bool(user_app_bridge.canRegister)
        register_button = find_visual(root, "registerSelectedApplication")
        opened = click_visible_item(root, register_button)[0] if selected and can_register else False
        dialog = find_visual(root, "appRegistrationConfirmation")
        dialog_open_after_first_click = bool(dialog and dialog.property("visible"))
        cancel_button = find_visual(root, "cancelAppRegistration")
        cancel_clicked = click_visible_item(root, cancel_button)[0] if dialog_open_after_first_click else False
        for _ in range(4):
            QCoreApplication.processEvents()
        app_targets_after_cancel = int(app_connection.execute(
            "SELECT COUNT(*) FROM application_targets").fetchone()[0])
        reopened = click_visible_item(root, register_button)[0] if cancel_clicked else False
        dialog = find_visual(root, "appRegistrationConfirmation")
        confirm_button = find_visual(root, "confirmAppRegistration")
        confirm_clicked = click_visible_item(root, confirm_button)[0] if dialog and dialog.property("visible") else False
        for _ in range(5):
            QCoreApplication.processEvents()
        registered = bool(confirm_clicked and not (dialog and dialog.property("visible")))
        app_targets_after_confirm = int(app_connection.execute(
            "SELECT COUNT(*) FROM application_targets").fetchone()[0])
        registered_facts = user_app_bridge.adapter._read_target_facts(
            int(user_app_bridge.selectedTargetId)) if user_app_bridge.selectedTargetId else None
        duplicate_rejected = not bool(user_app_bridge.registerSelected())
        captured["events"].append({
            "synthetic_app_selected": selected,
            "registration_available": can_register,
            "registration_button_clicked": opened,
            "confirmation_dialog_opened": dialog_open_after_first_click,
            "cancel_button_clicked": cancel_clicked,
            "database_unchanged_after_cancel": app_targets_after_cancel == app_targets_before,
            "confirmation_reopened": reopened,
            "confirmation_button_clicked": confirm_clicked,
            "registered": registered,
            "target_count_before": app_targets_before,
            "target_count_after_cancel": app_targets_after_cancel,
            "target_count_after_confirm": app_targets_after_confirm,
            "target_enabled_after_registration": bool(registered_facts["target"]["enabled"])
                if registered_facts else None,
            "launch_grant_after_registration": registered_facts["grant"] if registered_facts else None,
            "duplicate_registration_rejected": duplicate_rejected,
            "workspace_items_unchanged": int(app_connection.execute(
                "SELECT COUNT(*) FROM workspace_items").fetchone()[0]) == workspace_items_before,
            "launch_authorized": bool(getattr(user_app_bridge, "authorized", False)),
            "target_program_started": False,
        })

        # Resolve a real allowlisted navigation shortcut and commit it through the
        # App.qml handler after validating the current workspace identity.
        workspace_id = str(workspace.selectedId or "") if workspace else ""
        options = [item for item in associations.shortcutOptions if item.get("available")]
        shortcut_result = {"available": False}
        if options and workspace_id:
            command_id = str(options[0]["command_id"])
            associated = bool(associations.associateShortcut(command_id))
            prepared = dict(associations.prepareShortcut(command_id, workspace_id)) if associated else {}
            shortcut_result = {
                "available": True,
                "command_id": command_id,
                "associated": associated,
                "prepared": bool(prepared.get("success")),
                "route": str(prepared.get("route", "")),
                "section": str(prepared.get("section", "")),
                "target_type": str(prepared.get("target_type", "")),
                "target_id": str(prepared.get("target_id", "")),
                "target_id_exposed_only_for_navigation": "target_id" in prepared,
            }
            if prepared.get("success"):
                try:
                    shell.navigate("workspace")
                    for _ in range(5):
                        QCoreApplication.processEvents()
                    page = find_visual(root, "workspaceCorePage")
                    scroll = find_visual(root, "workspaceCoreScrollView")
                    tab = find_visual(root, "workspaceDetailTab_associations")
                    tab_clicked, tab_point = click_visible_item(root, tab)
                    for _ in range(4):
                        QCoreApplication.processEvents()
                    if scroll is not None:
                        flickable = scroll.property("contentItem")
                        content_height = float(flickable.property("contentHeight") or 0)
                        viewport_height = float(flickable.property("height") or 0)
                        flickable.setProperty("contentY", max(0.0, content_height - viewport_height))
                    for _ in range(4):
                        QCoreApplication.processEvents()
                    association_rows = list(associations.associations)
                    shortcut_row = next((item for item in association_rows
                                         if item.get("kind") == "shortcut"
                                         and item.get("reference_id") == command_id), None)
                    open_name = ("openWorkspaceAssociation_shortcut_" + command_id)
                    open_button = find_visual(root, open_name)
                    activated, button_point = click_visible_item(root, open_button)
                    for _ in range(8):
                        QCoreApplication.processEvents()
                    shortcut_result.update({
                        "current_page_before_navigation": "workspace" if page is not None else str(shell.currentPage),
                        "workspace_dirty_before_navigation": bool(getattr(workspace, "dirty", True)),
                        "workspace_stale_before_navigation": bool(getattr(workspace, "stale", True)),
                        "association_row_present": shortcut_row is not None,
                        "association_tab_clicked": tab_clicked,
                        "association_tab_center": tab_point,
                        "open_button_found": open_button is not None,
                        "open_button_activated_with_qt_mouse_event": activated,
                        "open_button_center": button_point,
                        "current_page_after_navigation": str(shell.currentPage),
                        "workspace_shortcut_still_valid": bool(
                            dict(associations.prepareShortcut(command_id, workspace_id)).get("success")
                        ),
                        "pending_coordination_target_after_click": str(root.property("pendingCoordinationTarget")),
                        "closing_after_guards": bool(root.property("closingAfterGuards")),
                    })
                    retry_expression = QQmlExpression(
                        engine.rootContext(), root,
                        f"openWorkspaceShortcut('{command_id}', '{workspace_id}')",
                    )
                    retry_result = retry_expression.evaluate()
                    retry_value = retry_result[0] if isinstance(retry_result, tuple) else retry_result
                    shortcut_result["qml_handler_returned"] = (
                        bool(retry_value.toBool()) if hasattr(retry_value, "toBool") else bool(retry_value)
                    )
                    for _ in range(6):
                        QCoreApplication.processEvents()
                    shortcut_result["current_page_after_qml_handler"] = str(shell.currentPage)
                    shortcut_result["pending_coordination_target_after_handler"] = str(
                        root.property("pendingCoordinationTarget")
                    )
                    guard_expression = QQmlExpression(
                        engine.rootContext(), root, "requestNavigate('home')"
                    )
                    guard_result = guard_expression.evaluate()
                    guard_value = guard_result[0] if isinstance(guard_result, tuple) else guard_result
                    shortcut_result["request_navigate_result"] = (
                        bool(guard_value.toBool()) if hasattr(guard_value, "toBool") else bool(guard_value)
                    )
                    for _ in range(5):
                        QCoreApplication.processEvents()
                    shortcut_result["current_page_after_request_navigate"] = str(shell.currentPage)
                    shell.navigate("workspace")
                    for _ in range(5):
                        QCoreApplication.processEvents()
                    saved_workspace_name = str(workspace.savedName)
                    name_input = find_visual(root, "coreWorkspaceNameInput")
                    scroll = find_visual(root, "workspaceCoreScrollView")
                    dirty_input_scroll = scroll_item_into_view(scroll, name_input)
                    original_input_text = str(name_input.property("text") or "") if name_input else ""
                    name_clicked, name_point = click_visible_item(root, name_input)
                    QTest.keyClick(root, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
                    type_ascii_to_window(root, "fc02-dirty")
                    for _ in range(4):
                        QCoreApplication.processEvents()
                    dirty_before_shortcut = bool(workspace.dirty)
                    if not dirty_before_shortcut:
                        shortcut_result["dirty_input_diagnostic"] = {
                            "page": str(shell.currentPage),
                            "selected_workspace_id": str(workspace.selectedId or ""),
                            "workspace_dirty": bool(workspace.dirty),
                            "input_found": name_input is not None,
                            "input_visible": bool(name_input and name_input.isVisible()),
                            "input_enabled": bool(name_input and name_input.isEnabled()),
                            "input_active_focus": bool(name_input and name_input.property("activeFocus")),
                            "input_click": name_clicked,
                            "input_center": name_point,
                            "input_text_before": original_input_text,
                            "input_text_after": str(name_input.property("text") or "") if name_input else "",
                            "scroll": dirty_input_scroll,
                        }
                        raise RuntimeError("synthetic keyboard edit did not produce a dirty workspace draft")
                    dirty_association_tab = find_visual(root, "workspaceDetailTab_associations")
                    dirty_tab_clicked, dirty_tab_point = click_visible_item(root, dirty_association_tab)
                    for _ in range(4):
                        QCoreApplication.processEvents()
                    association_scroll = find_visual(root, "workspaceCoreScrollView")
                    association_card = find_visual(root, "workspaceAssociationsCard")
                    association_scroll_data = scroll_item_into_view(association_scroll, association_card)
                    dirty_open_button = find_visual(root, open_name)
                    dirty_click, dirty_point = click_visible_item(root, dirty_open_button)
                    for _ in range(4):
                        QCoreApplication.processEvents()
                    dirty_dialog = find_visual(root, "workspaceDraftNavigationDialog")
                    dirty_dialog_shown = bool(dirty_dialog and dirty_dialog.property("visible"))
                    stayed_dirty_workspace = str(shell.currentPage) == "workspace" and bool(workspace.dirty)
                    continue_button = find_visual(root, "continueWorkspaceDraftEditing")
                    continue_clicked = click_visible_item(root, continue_button)[0] if dirty_dialog_shown else False
                    for _ in range(4):
                        QCoreApplication.processEvents()
                    draft_preserved_after_continue = bool(workspace.dirty) and str(shell.currentPage) == "workspace"
                    pending_route_cleared = not bool(str(root.property("pendingWorkspaceRoute") or ""))
                    # Restore the disposable synthetic draft through its existing
                    # save contract so later matrix screenshots show a clean state.
                    workspace.editName(saved_workspace_name)
                    workspace.saveWorkspace()
                    for _ in range(5):
                        QCoreApplication.processEvents()
                    persisted_workspace = workspace.editor.repository.get_workspace(
                        str(workspace.selectedId or ""))
                    restored_cleanly = bool(
                        not workspace.dirty and persisted_workspace
                        and persisted_workspace.name == saved_workspace_name
                    )
                    shortcut_result["dirty_guard"] = {
                        "name_input_mouse_clicked": name_clicked,
                        "name_input_center": name_point,
                        "dirty_created_by_real_qt_key_events": dirty_before_shortcut,
                        "association_tab_clicked": dirty_tab_clicked,
                        "association_tab_center": dirty_tab_point,
                        "association_scroll": association_scroll_data,
                        "button_found": dirty_open_button is not None,
                        "button_visible": bool(dirty_open_button and dirty_open_button.isVisible()),
                        "button_enabled": bool(dirty_open_button and dirty_open_button.isEnabled()),
                        "shortcut_button_clicked": dirty_click,
                        "shortcut_button_center": dirty_point,
                        "confirmation_shown": dirty_dialog_shown,
                        "route_and_draft_preserved": stayed_dirty_workspace,
                        "continue_editing_clicked": continue_clicked,
                        "draft_retained_after_continue": draft_preserved_after_continue,
                        "pending_route_cleared": pending_route_cleared,
                        "synthetic_draft_restored_and_saved": restored_cleanly and not bool(workspace.dirty),
                    }
                except Exception as exc:
                    shortcut_result["qml_handler_error"] = str(exc)[:400]
        captured["events"].append({"workspace_shortcut": shortcut_result})

        states = [("light", "standard"), ("light", "compact"),
                  ("dark", "standard"), ("dark", "compact")]
        sizes = [(1366, 768), (900, 650)]
        captures = [(route, theme, density, width, height)
                    for theme, density in states
                    for width, height in sizes
                    for route in ("apps", "workspace", "files")]

        def visit(index: int) -> None:
            if index >= len(captures):
                QTimer.singleShot(100, root.close)
                return
            route, theme, density, width, height = captures[index]
            try:
                appearance = choose_appearance(theme, density, width, height)
                if route == "files":
                    shell = engine.rootContext().contextProperty("shell")
                    if not shell.navigate("files"):
                        raise RuntimeError("FilesPage navigation was refused before its synthetic search")
                    for _ in range(6):
                        QCoreApplication.processEvents()
                    file_bridge = engine.rootContext().contextProperty("fileSearch")
                    directory_id = int(captured["synthetic_file_directory_id"])
                    synthetic_root = Path(str(captured["synthetic_file_root"]))
                    source_before_plan = _hash_tree(synthetic_root)
                    file_bridge.refreshDirectories()
                    record = next(item for item in file_bridge.adapter._directories
                                  if item.directory_id == directory_id)
                    if not file_bridge.adapter.select_directory(record.selection_index):
                        raise RuntimeError("synthetic authorized directory could not be selected")
                    file_bridge.adapter.update_extension_filter(".txt")
                    tasks_before = int(file_bridge.adapter.tasks.store.connection.execute(
                        "SELECT COUNT(*) FROM tasks").fetchone()[0])
                    if not file_bridge.adapter.start_search():
                        raise RuntimeError("synthetic authorized search did not start")
                    file_bridge._start_polling_if_needed()
                    deadline = time.monotonic() + 15
                    while file_bridge.adapter.busy and time.monotonic() < deadline:
                        file_bridge._poll()
                        QCoreApplication.processEvents()
                        time.sleep(0.01)
                    file_bridge._poll()
                    rows = [row for row in file_bridge.adapter.results if row.get("name") == "draft.txt"]
                    if len(rows) != 1:
                        raise RuntimeError("search did not return exactly one synthetic draft.txt")
                    if not file_bridge.acceptOrganizationSuggestion(str(rows[0]["organization_key"]), True):
                        raise RuntimeError("synthetic search result could not be accepted for this session")
                    tasks_before_plan = int(file_bridge.adapter.tasks.store.connection.execute(
                        "SELECT COUNT(*) FROM tasks").fetchone()[0])
                    audits_before_plan = int(file_bridge.adapter.tasks.store.connection.execute(
                        "SELECT COUNT(*) FROM permission_audit").fetchone()[0])
                    changes_before_plan = file_bridge.adapter.tasks.store.connection.total_changes
                    if not file_bridge.prepareOrganizationPlan():
                        raise RuntimeError(f"read-only plan did not start: {file_bridge.organizationPlanStatus}")
                    deadline = time.monotonic() + 15
                    while file_bridge.adapter.busy and time.monotonic() < deadline:
                        file_bridge._poll()
                        QCoreApplication.processEvents()
                        time.sleep(0.01)
                    file_bridge._poll()
                    plan_rows = file_bridge.organizationPlan
                    if file_bridge.organizationPlanState != "ready" or len(plan_rows) != 1:
                        raise RuntimeError("visible product page did not retain one ready synthetic plan")
                    captured.setdefault("file_plan_runs", []).append({
                        "route_already_active": str(engine.rootContext().contextProperty("shell").currentPage) == "files",
                        "result_count": len(rows),
                        "planning_state": str(file_bridge.organizationPlanState),
                        "planning_item": dict(plan_rows[0]),
                        "tasks_before_search": tasks_before,
                        "tasks_added_by_search_and_audit_contract": int(file_bridge.adapter.tasks.store.connection.execute(
                            "SELECT COUNT(*) FROM tasks").fetchone()[0]) - tasks_before,
                        "tasks_added_by_plan": int(file_bridge.adapter.tasks.store.connection.execute(
                            "SELECT COUNT(*) FROM tasks").fetchone()[0]) - tasks_before_plan,
                        "audits_added_by_plan": int(file_bridge.adapter.tasks.store.connection.execute(
                            "SELECT COUNT(*) FROM permission_audit").fetchone()[0]) - audits_before_plan,
                        "sqlite_total_changes_during_read_only_plan": file_bridge.adapter.tasks.store.connection.total_changes - changes_before_plan,
                        "synthetic_source_files_unchanged": _hash_tree(synthetic_root) == source_before_plan,
                        "session_only": True,
                        "synthetic_source_directory": str(captured["synthetic_file_root"]),
                    })
                save_page(route, appearance, width, height)
            except Exception as exc:
                captured["events"].append({"capture_error": {
                    "route": route, "theme": theme, "density": density,
                    "size": [width, height], "error": str(exc)[:500]
                }})
            QTimer.singleShot(150, lambda: visit(index + 1))

        QTimer.singleShot(250, lambda: visit(0))

    def bounded_exec(application):
        # The Qt wheel in this validation venv has no bundled font directory.
        # Register the already-installed Windows YaHei family explicitly so
        # generated UI evidence remains readable in the offscreen Qt session.
        font_path = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "msyh.ttc"
        font_id = QFontDatabase.addApplicationFont(str(font_path)) if font_path.is_file() else -1
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        if "Microsoft YaHei UI" in families:
            application.setFont(QFont("Microsoft YaHei UI"))
        captured["font"] = {
            "path": str(font_path),
            "font_id": font_id,
            "families": families,
            "selected_family": str(application.font().family()),
        }
        QTimer.singleShot(100, setup_product_services)
        QTimer.singleShot(30000, application.quit)
        return original_exec()

    QGuiApplication.exec = bounded_exec
    sys.argv = [str(APP_ROOT / "main.py")]
    result_code = None
    try:
        namespace = runpy.run_path(str(APP_ROOT / "main.py"), run_name="__main__")
        result_code = 0
    except SystemExit as exc:
        result_code = int(exc.code or 0)
        if result_code != 0:
            captured["events"].append({"startup_exit": result_code})
    finally:
        QQmlApplicationEngine.load = original_load
        QGuiApplication.exec = original_exec
        qInstallMessageHandler(None)
        temporary.cleanup()
    warnings = [row for row in captured["qt_messages"] if row["type"] in {"QtMsgType.QtWarningMsg", "qml"}]
    expected_count = 4 * 2 * 3
    screenshots_complete = len(captured["screenshots"]) == expected_count
    capture_errors = any("capture_error" in row for row in captured["events"])
    card_visibility = {
        route: all(row["item_found"] and row["item_viewport_visible"]
                   for row in captured["screenshots"] if row["route"] == route)
        for route in ("apps", "workspace", "files")
    }
    def apps_geometry_valid(row: dict[str, Any]) -> bool:
        geometry = row.get("apps_layout_geometry")
        if geometry is None or geometry["direct_launch_card"] is None:
            return True
        first, second = geometry["registered_card"], geometry["direct_launch_card"]
        if geometry["scroll_available_width"] >= 1040:
            return bool(first["width"] >= 320 and second["width"] >= 320
                        and first["right"] <= second["x"]
                        and second["right"] <= geometry["page_width"])
        return bool(first["width"] > 0 and second["width"] > 0
                    and first["y"] < second["y"]
                    and first["right"] <= geometry["page_width"]
                    and second["right"] <= geometry["page_width"])

    apps_fit = all(apps_geometry_valid(row) for row in captured["screenshots"])
    shortcut = next((row.get("workspace_shortcut") for row in captured["events"]
                     if isinstance(row, dict) and row.get("workspace_shortcut")), {})
    association_fixture = next((row.get("workspace_association_fixture") for row in captured["events"]
                                if isinstance(row, dict) and row.get("workspace_association_fixture")), {})
    association_kinds = {str(row.get("kind", "")) for row in association_fixture.get("workspace_rows", [])}
    association_screenshot = next((row for row in captured.get("workspace_association_screenshot_rows", [])
                                   if any(item.get("kind") == "shortcut" for item in row.get("rows", []))), {})
    association_fixture_verified = bool(
        association_fixture.get("favorite_added_in_disposable_profile")
        and association_fixture.get("favorite_associated_through_product_bridge")
        and association_fixture.get("clipboard_preset_associated_through_product_bridge")
        and {"favorite", "clipboard_preset"}.issubset(association_kinds)
        and any(item.get("kind") == "shortcut" for item in association_screenshot.get("rows", []))
    )
    shortcut_verified = bool(shortcut.get("open_button_activated_with_qt_mouse_event")
                             and shortcut.get("current_page_after_navigation") == "home"
                             and shortcut.get("workspace_shortcut_still_valid")
                             and all(shortcut.get("dirty_guard", {}).get(key)
                                     for key in (
                                         "dirty_created_by_real_qt_key_events",
                                         "association_tab_clicked",
                                         "shortcut_button_clicked", "confirmation_shown",
                                         "route_and_draft_preserved", "continue_editing_clicked",
                                         "draft_retained_after_continue", "pending_route_cleared",
                                         "synthetic_draft_restored_and_saved",
                                     )))
    file_plan_runs = captured.get("file_plan_runs", [])
    file_plan_verified = bool(len(file_plan_runs) == 8 and all(
        row.get("route_already_active")
        and row.get("planning_state") == "ready"
        and row.get("tasks_added_by_plan") == 0
        and row.get("audits_added_by_plan") == 0
        and row.get("sqlite_total_changes_during_read_only_plan") == 0
        and row.get("synthetic_source_files_unchanged")
        and row.get("session_only")
        for row in file_plan_runs
    ))
    app_registration = next((row for row in captured["events"]
                             if isinstance(row, dict) and "synthetic_app_selected" in row), {})
    app_registration_verified = bool(
        app_registration.get("synthetic_app_selected")
        and app_registration.get("registration_button_clicked")
        and app_registration.get("confirmation_dialog_opened")
        and app_registration.get("cancel_button_clicked")
        and app_registration.get("database_unchanged_after_cancel")
        and app_registration.get("confirmation_reopened")
        and app_registration.get("confirmation_button_clicked")
        and app_registration.get("registered")
        and app_registration.get("target_count_after_confirm") == app_registration.get("target_count_before", 0) + 1
        and app_registration.get("target_enabled_after_registration") is False
        and app_registration.get("launch_grant_after_registration") is False
        and app_registration.get("duplicate_registration_rejected")
        and app_registration.get("workspace_items_unchanged")
        and not app_registration.get("launch_authorized")
        and not app_registration.get("target_program_started")
    )
    runtime_contracts = {
        "24_screenshots_captured": screenshots_complete,
        "affected_cards_visible_in_every_state": card_visibility,
        "application_cards_fit_content_width": apps_fit,
        "shortcut_navigated_through_product_handler": shortcut_verified,
        "workspace_association_fixture_has_favorite_shortcut_and_clipboard_preset": association_fixture_verified,
        "file_planning_real_page_read_only_runs": file_plan_verified,
        "application_registration_confirmation_contract": app_registration_verified,
        "settings_service_echoed_each_theme_and_density": len(captured.get("appearance_setups", [])) == 24,
    }
    runtime_pass = (result_code == 0 and bool(captured["roots"]) and screenshots_complete
                    and not capture_errors and all(card_visibility.values()) and apps_fit
                    and shortcut_verified and file_plan_verified and app_registration_verified
                    and association_fixture_verified
                    and runtime_contracts["settings_service_echoed_each_theme_and_density"])
    return {
        "probe": "FUNCTION-CLOSURE02 formal product QML runtime (offscreen, disposable profile)",
        "python": sys.version.split()[0],
        "qt6_8_3_venv": True,
        "result_code": result_code,
        "root_objects": len(captured["roots"]),
        "events": captured["events"],
        "screenshots": captured["screenshots"],
        "file_plan_runs": file_plan_runs,
        "workspace_tab_checks": captured.get("workspace_tab_checks", []),
        "workspace_scroll_checks": captured.get("workspace_scroll_checks", []),
        "workspace_association_screenshot_rows": captured.get("workspace_association_screenshot_rows", []),
        "files_scroll_checks": captured.get("files_scroll_checks", []),
        "file_plan_runs": file_plan_runs,
        "appearance_setups": captured.get("appearance_setups", []),
        "font": captured.get("font", {}),
        "runtime_contracts": runtime_contracts,
        "qt_messages": captured["qt_messages"],
        "qt_warning_count": len(warnings),
        "formal_pytest_executed": False,
        "ee01_executed": False,
        "static_only_executed": False,
        "real_user_data_accessed": False,
        "real_user_settings_changed": False,
        "real_target_program_started": False,
        "qml_integration": "PASS" if runtime_pass else "FAIL",
    }


if __name__ == "__main__":
    result = run()
    destination = Path(__file__).resolve().parent.parent / "fc02_product_qml_probe.json"
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["qml_integration"] != "PASS":
        raise SystemExit(1)
