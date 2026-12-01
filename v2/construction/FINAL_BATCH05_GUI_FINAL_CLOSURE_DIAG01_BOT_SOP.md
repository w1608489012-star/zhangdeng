# FINAL-BATCH05 GUI 最后责任 Bot 复验 SOP

本文件用于复验 N-05、工作流专用工作空间步骤编辑器显隐，以及工作空间说明草稿状态。不得用于真实用户数据或执行业务操作。

## 通用边界

- 使用经批准的 Python 3.12.4 / PySide6 环境。
- 不调用 Computer Use，除非另有明确授权。
- 只使用新建隔离数据库、合成工作空间和合成目标。
- 不授权、不启动应用，不运行工作流，不触碰正式数据库。
- 完成后正常关闭应用；保留 evidence 与隔离目录，未经另行授权不清理。

## A. N-05：可编辑目标列表

### 启动

在仓库根目录运行：

```powershell
& 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe' -u -B v2/app/main.py --dev-isolated-db --dev-workspace-user-app-lab --dev-window-size 900x650
```

`--dev-workspace-user-app-lab` 依赖 `--dev-isolated-db`。该组合启用本机应用隔离编辑 fixture；无需 `--dev-window-lab`，也不要额外加入 `--dev-workspace-execution-lab`。

### 操作与观察

1. 打开“工作空间”页，选择标为合成/隔离用途的工作空间。
2. 记录目标行的身份、序号以及上移/下移/移除控件是否可见。
3. 如 fixture 为空且需要验证行布局，可通过页面的明确登记/添加入口，仅选择仓库文件 `v2/app/evidence/test_targets/workspace_launch_smoke.exe`。应先核对 SHA-256：`db374c2e6db8c372bd6393be5fad02c7dede91be960f17f4c61d1b5488540907`。登记只写本次临时 SQLite；不要给该目标授权，不要点启动预览或运行确认。
4. 只操作上移/下移/移除草稿控件并观察行序和 dirty 标记；可取消草稿，不保存至任何持久用户库。
5. 截图或日志不得包含用户路径、私人数据或剪贴板正文。

## B. 工作流专用工作空间步骤编辑器

当前源码条件是：页面 `workflowWorkspaceFlowEditor.visible` 绑定 `crossModuleEnabled`；跨模块状态依赖工作流实验、用户应用工作空间持久会话及现有 `--dev-workflow-manual-run` 显式运行许可。

### 许可提醒

`--dev-workflow-manual-run` 可开放经确认的 V1 手动工作流执行。即使本次只观察编辑器，也不可在没有该能力授权的情况下启动该模式。若当前验收授权未包含此既有执行许可，停止此项并登记 BLOCKED，等待批准；不要改源码绕过显隐。

### 隔离准备与启动

仅在已有明确许可后，创建新的临时 LocalAppData 替身并启动：

```powershell
$pythonExe = 'D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe'
$tempProfile = Join-Path $env:TEMP ('zd-workflow-editor-' + [guid]::NewGuid().ToString('N'))
$tempLocalAppData = Join-Path $tempProfile 'LocalAppData'
$previousLocalAppData = $env:LOCALAPPDATA
New-Item -ItemType Directory -Path $tempLocalAppData -Force | Out-Null
try {
    $env:LOCALAPPDATA = $tempLocalAppData
    & $pythonExe -u -B v2/app/main.py --dev-isolated-db --dev-workflow-lab --dev-workflow-manual-run --dev-workspace-user-app-lab --dev-app-workspace-persistent --dev-window-size 900x650
} finally {
    $env:LOCALAPPDATA = $previousLocalAppData
}
```

### 操作与观察

1. 打开工作流中心，选中配置编辑区。
2. 核验 `workflowWorkspaceFlowEditor` 是否可见，记录模式状态和界面文案。
3. 不要点击“启用”“授权”“确认运行”“恢复运行”，不创建或执行工作流。
4. 正常关闭进程后保留 `$tempProfile` 与日志，便于确认写入仅位于此次临时目录；不要触碰真实 `%LOCALAPPDATA%`。

如果仅缺 `--dev-workflow-manual-run` 时编辑器不可见，而加入该已有许可后可见，即与源码合同一致，不构成独立产品缺陷。不要把这次程序性显隐验证说成真实工作流执行通过。

## C. 工作空间说明草稿与守卫

### 稳定形成 dirty

使用新的 `--dev-isolated-db --dev-window-size 900x650` 会话。选择已启用的合成工作空间，在 `coreWorkspaceDescriptionInput` 中全选并键入无个人信息的临时标记。观察 `coreDirtyState` 是否变为未保存状态；不要使用 persistent 模式。

### 离页/关窗检查

仅在一次性隔离会话中进行。源码当前没有把 `workspaceCore.dirty` 纳入统一 Shell 导航守卫或窗口关闭守卫，因此此步骤的目的在于记录是否出现草稿保护提示，不得提前判断通过。可检查普通侧栏导航、Ctrl+K 跳转及关窗时的提示/信号行为；若未出现保护，按 C-01 缺陷记录。临时合成说明可能随会话丢弃，禁止在正式或持久工作空间复现。

不要手动调用 Bridge、直接赋值 QML 属性、跳过页面守卫或用模拟服务回执代替键盘输入。

## 证据清单

每项记录启动参数、实际模式、窗口尺寸、操作步骤、控件状态、导航/关闭结果、时间戳与证据 SHA-256。若授权不满足、窗口无法显示或交互未执行，使用 BLOCKED/NOT_RUN，并写明具体原因；不得以 offscreen 测试替代原生 GUI 证据。
