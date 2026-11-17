# 掌灯 V2 Windows 11 可见验收 UAT02

日期：2026-11-18（Asia/Taipei）。本报告为阶段性真实操作结果，未完成项不能视为通过。GitHub 分支 `v2-win11-visible-uat02` 从指定基线 `685235acb210ed1155a7a34757a10959d26f17ef` 创建，基线 tree `43b91c16f2508ed5806b3dbb1d3ba12a0d0248d0`。本机 Git 未获取远端 commit 对象；本地工作树使用 tree 一致的 `1cf5d46846ca796e2a7aa6460c2424f6bc408ab5`。原生 `git fetch` 报 `Could not resolve host: github.com`，退出 128，**原生远端检出 BLOCKED**。

## 运行环境与启动

Windows 11，Python 3.12.4、PySide6 6.8.3，现有 `.venv-win11-uat`。Windows Forms 报屏幕逻辑边界 1536×864，工作区 1536×816；`AppliedDPI=120`（125%），未改变系统设置。未取得独立物理像素分辨率。可见窗口使用如下命令，启动前清除 `QT_QPA_PLATFORM` 和 `QT_QUICK_BACKEND`，两次分别运行，正常关闭后均退出码 0：

```powershell
Remove-Item Env:QT_QPA_PLATFORM,Env:QT_QUICK_BACKEND -ErrorAction SilentlyContinue
$python = 'D:\codex\zhangdeng-v2-win11-uat01\.venv-win11-uat\Scripts\python.exe'
Set-Location 'D:\codex\zhangdeng-v2-win11-visible-uat02'
& $python -B v2/app/main.py --dev-isolated-db --dev-file-lab
# 关闭上一个窗口后，另行启动：
& $python -B v2/app/main.py --dev-isolated-db --dev-plan-lab
```

两种模式互斥，使用新建临时 SQLite 与合成夹具。实际窗口截图：[首页](uat02-evidence/file-home.png)、[文件工具](uat02-evidence/file-search.png)、[文件预览](uat02-evidence/file-preview.png)、[文件历史](uat02-evidence/file-history.png)、[工作空间](uat02-evidence/workspace.png)、[启动前计划](uat02-evidence/workspace-plan.png)。截图只包含实验应用，窗口尺寸未精确测量为指定值。

## 可见操作矩阵

| 项目 | 状态 | 实际观察 |
|---|---|---|
| 文件模式启动、首页、文件工具 | PASS | 可见窗口和两页显示，侧栏对应页面高亮 |
| 合成目录搜索 | PASS | 选择重命名预览合成目录，空关键词搜索显示匹配 4、扫描 5 |
| 选择文件、生成预览 | PASS | 选择 alpha.txt，界面显示 alpha.txt → copy-alpha.txt，1 项，预检通过 |
| 取消并核验 | PASS | 界面显示 V1 取消、任务、计划、逐项和审计已核验；1 项未尝试 |
| 刷新历史及两项详情 | PASS | 两条记录：搜索已完成、匹配 4；预览已取消、计划已取消、1 项未尝试。分别点击并观察对应详情 |
| 收起详情、改条件、切页残留 | NOT_RUN | 收起操作已点击，但未完成全部后续检查 |
| 合成文件名称、内容、修改时间前后对照 | NOT_RUN | 未取得操作前后独立清单；界面提示不能代替文件事实核验 |
| 历史浏览不写库 | NOT_RUN | 未对本次 GUI 会话做数据库前后快照 |
| 计划模式启动、首页到工作空间 | PASS | 独立启动，显示计划实验模式，导航到工作空间 |
| 草稿、保存、版本 | PASS | 修改名称显示未保存；点击其他空间被阻止并保留草稿；保存后显示重新读取 v2 |
| 生成及取消启动前计划 | PASS | v2，两个合成目标分别显示可通过预检、预检受限；取消后界面显示审计一致、未执行 |
| 工作空间历史关联与详情 | NOT_RUN | 取消后列表自动显示一条 v2 已取消记录；未打开详情或跨空间复核 |
| Ctrl+K 搜索、选择、返回与焦点 | NOT_RUN | 实际按 Ctrl+K 打开面板，Esc 关闭；搜索、选择、返回和焦点恢复未完成 |
| 未解决计划切换保护 | NOT_RUN | 未在未取消状态切换 |
| 900×650、1366×768、裁切及按钮可达 | NOT_RUN | 未设置并测量两个指定窗口尺寸 |
| 鼠标、滚动、Tab、Shift+Tab、Enter、Esc | NOT_RUN | 鼠标点击、滚轮和 Esc 实际使用；完整键盘序列未检查 |
| 侧栏双蓝色复查 | NOT_RUN | 此次首页、文件和工作空间各观察到对应侧栏高亮；未完成完整切换与焦点组合复查 |
| 正常关闭和资源释放 | NOT_RUN | 两次进程退出码 0；未独立检查临时目录清理 |

## 回归、缺陷和限制

离屏自动化仅作为程序性回归，不能替代上表可见验收。V2 全量 195 项：194 通过、1 跳过；V1 快捷命令 19、V03C 32、V04C 31 项通过；V09 80 项中 50 通过、30 项平台跳过，退出码均为 0。相关日志位于 `uat02-evidence/`。V03B 八项原生重命名执行失败继续为 **UNRESOLVED**，本轮未重跑。此前查询结果限制不等于扫描成本上限，稀疏匹配仍可能遍历较多时间索引项。

首页的“文件工具”快捷入口显示“尚未接入”，而文件实验模式侧栏实际可进入并完成搜索；这一文案差异已在首页截图中保留，原因未调查，本轮不擅自改设计。其他尚未完整复现的视觉或功能疑点不认定为缺陷。未修改应用源码、V1 main、src 或原有测试，未访问正式数据库或个人文件，未执行重命名或实际启动。

## 独立打开与继续人工验收

在本机现有候选目录和虚拟环境中运行上面的 PowerShell 命令；每次仅选一种参数，先关闭窗口再启动另一种。文件模式依次进入文件工具，选择“合成重命名预览目录”，搜索、选择结果、生成预览、取消、刷新历史；计划模式进入工作空间，编辑合成空间并保存，再生成及取消计划。以上均为临时会话，关闭后配置与记录不作为持久数据。尚未检查的尺寸、键盘与文件事实应按上表继续验收。
