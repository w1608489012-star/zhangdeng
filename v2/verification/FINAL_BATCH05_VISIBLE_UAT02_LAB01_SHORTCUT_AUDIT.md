# 附加快捷键管理中心核查（t1018u）

**本文件为附加核查，不计入 76 项矩阵，不作为 LAB01 正式验收通过项。**  
只陈述现有实现，不修改源码，不提出未经授权的整改作为本轮必须项。  
核查方式：只读源码与已有设置页截图（RESUME `settings-shortcuts.png`）。未为此另开干扰 LAB01 的第二扇窗口。

时区：Asia/Shanghai (UTC+8)  
源码身份：产品锚点 `15106f881a3452e6116258b9f405c562fa689402`。

## 1. 是否具有统一的快捷键管理中心

**部分 / 无（就「统一、覆盖全部快捷键」而言：无；就「设置中的快捷键编辑分类」而言：有一个范围很窄的编辑页）。**

掌灯在设置页有分类「快捷键编辑」（`settingsCategory: "shortcuts"`，FeatureCatalog id `settings-shortcut-editor`，控件 `settingsShortcuts`）。该页只编辑**两项应用内快捷键**：打开命令面板、关闭命令面板。它不是覆盖全部快捷键的统一管理中心。

证据：

- `v2/app/qml/pages/FeatureCatalog.js`：`settings-shortcut-editor`，说明「快捷键保存后作用于掌灯应用；冲突校验不注册系统全局热键」。
- `v2/app/qml/pages/SettingsPage.qml`：分类 `{ id: "shortcuts", label: "快捷键编辑" }` 及草稿编辑区。
- 已有截图：`v2/verification/final-batch05-visible-uat02-resume-evidence/group-F/settings-shortcuts.png`。

工作空间页的「快捷入口关联」（`workspaceShortcutChoice` / `associateShortcut`）是把功能命令关联到工作空间，**不是键盘快捷键管理**。见 `v2/app/qml/pages/WorkspaceCorePage.qml`、`v2/app/domain/workspace_associations.py`。

## 2. 六项能力现状

| 能力 | 现状 | 证据 |
|---|---|---|
| 集中查看全部快捷键 | **无** | 设置页只列出打开/关闭命令面板两项。`App.qml` 中 `quickControlShortcut`（`Ctrl+Shift+Space`）未出现在该页。未见其它全局清单页。 |
| 功能说明 | **部分** | 快捷键页有范围说明（只编辑应用内快捷键、草稿须保存才生效）及两项「当前值」标签；不是全量快捷键的功能说明书。`SettingsPage.qml` `shortcutDraftScopeNotice`、`shortcutOpenPaletteRow`、`shortcutClosePaletteRow`。 |
| 默认键位 | **部分** | 代码默认：打开面板 `Ctrl+K`，关闭面板 `Escape`（`settings_preferences.py` 中 `DEFAULT_OPEN_SHORTCUT` / `DEFAULT_CLOSE_SHORTCUT`）。界面以「当前值」展示已应用键位，不一定单独标注「出厂默认」。`quickControlShortcut` 的默认 `Ctrl+Shift+Space` 不在设置页展示。 |
| 自定义键位 | **部分** | 可以对上述两项填写草稿并「保存并应用」（`shortcutOpenPaletteDraft` / `shortcutClosePaletteDraft` / `saveShortcutDrafts`）。词汇表受 `normalize_app_shortcut` 约束。不能在此页自定义快捷控制等其它键位。不注册系统热键。 |
| 冲突检测 | **部分** | `validateShortcuts` / `validateShortcutDrafts` 检查这两项草稿之间是否同一组合，以及不受支持的格式。测试见 `test_product_realuse10.py`（例如两项相同则失败）。**不覆盖**未纳入该页的其它应用内快捷键，也**不覆盖**操作系统全局热键（产品明确不注册全局热键）。 |
| 恢复默认设置 | **部分** | 快捷键页的「取消」只把草稿恢复为**当前已应用**值（`cancelShortcutDrafts`），不是出厂默认。出厂默认通过「高级与恢复」中的「恢复默认界面设置」走 `preferenceService.restoreDefaults()`，其中会 `saveShortcuts(DEFAULT_OPEN_SHORTCUT, DEFAULT_CLOSE_SHORTCUT)`。没有单独的「仅恢复快捷键默认」按钮列在快捷键页。 |

## 3. 系统级全局快捷键 vs 应用内快捷键

### 系统级全局快捷键

**无现成实现。** `ShortcutPreferenceStore` 文档写明「never registers OS hotkeys」。设置页声明「不会注册系统热键（包括全局热键）或修改 Windows 设置」。FeatureCatalog 同样写明冲突校验不注册系统全局热键。未见 `QHotkey` / `RegisterHotKey` 一类全局注册。

因此：没有可列出的系统级全局快捷键，谈不上对它们的展示、自定义或冲突检测。

### 应用内快捷键

在 `v2/app/qml/App.qml` 以 `context: Qt.ApplicationShortcut` 注册：

| objectName | 默认 / 来源 | 是否可在设置页自定义 | 作用 |
|---|---|---|---|
| `commandPaletteShortcut` | 偏好 `openPaletteShortcutSequences`，默认 `Ctrl+K` | 是 | 打开命令面板 |
| `commandPaletteEscapeShortcut` | 偏好 `closePaletteShortcut`，默认 `Escape` | 是 | 在面板打开时关闭面板 |
| `quickControlShortcut` | 硬编码 `Ctrl+Shift+Space` | **否**（本页未暴露） | 导航到快捷控制，且在面板未打开时启用 |

冲突检测只覆盖前两项草稿之间的冲突，不覆盖与 `quickControlShortcut` 或系统热键的冲突。

持久化：`shortcuts.json`（`ShortcutPreferenceStore`），与主题等偏好分文件存放。

## 4. 缺口记录（仅备忘，非本轮必须项）

- 没有覆盖全部应用内快捷键的统一清单。
- `Ctrl+Shift+Space`（快捷控制）不在设置页，也不能在该页自定义。
- 冲突检测范围仅限设置页两项草稿。
- 「恢复默认」对快捷键是通过通用「恢复默认界面设置」间接完成，不是快捷键页上的独立恢复默认。

以上只记录现状，不作为本轮 LAB01 或 76 项矩阵的整改必须项。
