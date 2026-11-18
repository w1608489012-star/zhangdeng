# WORKSPACE-MMLR-UAT03 验收报告

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-workspace-mmlr-uat03`
- 验收基线：任务书提交 `0764676c4293a54ec663d6873beadaebf0e82176`；产品与盘点基线 `43d92090f05ae52a2dc1ce6119620624475ef5dc`
- 实现与证据提交：`464a5cc604d0b2707d31058296ca6feef6c6f17c`
- 最终报告提交的完整 SHA：由报告提交后的远端分支 HEAD 确认，并在本次交付摘要中列出。
- 日期：2026-11-18
- 总结：**PARTIAL**。已在真实桌面显示并操作隔离工作空间实验应用，完成主要业务链和两个窗口客户区尺寸的可见复核；键盘同名项目选择与部分焦点/历史详情检查仍为部分验收。未执行真实程序启动或真实文件操作。

## 1. 范围与安全边界

本批运行 `--dev-isolated-db --dev-plan-lab`，使用临时 SQLite 与合成工作空间。计划通过 V1 预览、取消服务生成并核验；未授权、未启动任何真实应用，也未执行真实文件操作。每次会话关闭后，运行记录显示隔离数据库及合成临时根目录已删除。V1 `main`、`src/` 和原有测试没有改动；没有合并、发布或冻结技术路线。

V03B 八项 Windows 原生重命名执行失败继续为 **UNRESOLVED**；FILE-CORE03 继续锁定。

## 2. 真实可见运行环境

- 使用既有 `.venv-win11-uat`：Python 3.12.4、PySide6 6.8.3、Qt 6.8.3。
- 启动方式：在该虚拟环境中运行 `v2/verification/workspace-mmlr-uat03-evidence/launch_workspace_uat.py`；启动器实际调用 `v2/app/main.py --dev-isolated-db --dev-plan-lab`，仅加入合成同名工作空间及只读事件记录。
- 启动前清除 `QT_QPA_PLATFORM`、`QT_QUICK_BACKEND` 与 `PYTHONUTF8`。本次截图来自真实可见桌面窗口，不是 offscreen、QML 离屏测试或合成图。
- 可见客户区：900×650、1366×768；截图包含系统窗口边框，分别为 902×682、1368×799。
- 主屏幕边界读取值：1536×864；窗口 DPI：120 DPI（125%）；未更改系统 DPI。显示器面板原生物理分辨率：UNKNOWN。
- Windows 版本记录有冲突：注册表 `ProductName` 为 `Windows 10 Pro`，但 `CurrentBuild=26300.9818` 与 Microsoft Windows 11 26H2 发布信息相符。故确认了 Windows 桌面可见渲染，但将本机版本标识记为 **PARTIAL**，不隐去注册表差异。[Microsoft Windows 11 release information](https://learn.microsoft.com/en-us/windows/release-health/windows11-release-information)

## 3. 可见验收矩阵

| 验收项 | 结果 | 证据与说明 |
|---|---|---|
| 首页可见、进入工作空间 | PASS | 900×650 与 1366×768 实际窗口截图。 |
| Ctrl+K 搜索两个同名合成工作空间 | PASS | 两个结果同时可见，显示描述及短 ID；Python 运行记录以完整稳定 ID 判断对象，仅以 SHA-256 留证。 |
| 正确选中同名目标 | PARTIAL | 900×650 键盘选择目标正确。1366×768 的一次 Down/Down/Enter 选择到另一条同名对象，事件记录明确检出后，再按可见目标条目选择成功。结果不冒充首次键盘选择正确。 |
| 修改草稿、保存并回读版本 | PASS | 保存后版本从 v1 到 v2；通过工作空间服务回读保存快照。 |
| 脏草稿保护 | PASS | 脏草稿期间切换受保护；计划预览明确说明使用已保存快照、不包含未保存草稿；取消前后草稿未丢失。 |
| 启动前计划预览及状态 | PASS | 实际显示逐项预检结果；没有授权或真实启动。 |
| 未解决计划的工作空间切换保护 | PASS | 工作空间列表切换被拦截，草稿与计划仍保持原对象；未绕过授权或自动取消。 |
| 取消计划与历史核验 | PASS | 使用 V1 取消接口；详情显示 `verified_cancelled`，任务、运行、事件和审计关联到预期工作空间。 |
| 取消后的状态反馈 | PASS（修复后） | 修复前可见截图显示取消后仍残留“未解决计划”提示；修复后更新为“已核验取消”，并可安全切换。未知或未核实状态仍由守卫阻止切换。 |
| 历史详情读取不写库 | PASS | 详情前后 SQLite `total_changes` 均为 56；单次详情选择未增加任务、审计或其他数据库记录。 |
| 返回搜索与焦点恢复 | PARTIAL | 两个尺寸都恢复查询文字并可见搜索框焦点提示；sky 无法可靠提供原生焦点树，故不将精确 OS 焦点恢复记为 PASS。 |
| Tab、Shift+Tab、Enter、Esc | PARTIAL | 实际窗口中测试过 Tab、Shift+Tab 的焦点提示变化，Enter 选择及 Esc 关闭搜索；焦点遍历的原生顺序证据不充分。 |
| 历史详情关闭、改查询、切页后清理旧记录 | PARTIAL | 真实窗口中做过详情进出与跨对象切换观察；修复后可见运行覆盖了历史详情与返回，但未在最终源码每个尺寸下完整重复全部组合。 |
| 900×650、1366×768 布局 | PASS | 两个真实客户区尺寸均可见；900 下使用纵向滚动，关键操作可滚动到达；未观察到关键控件被遮挡或无法到达。 |
| 关闭、进程退出与临时资源清理 | PASS | Alt+F4 正常关闭，进程退出码 0；事件记录确认隔离数据库与合成根目录已清理。 |
| 真实应用启动 / 真实文件操作 | NOT_RUN | 本批明确禁止。 |

## 4. MMLR 四要素

- **Model — PASS：** 同名工作空间以完整内部 ID 识别；保存版本回读为 v2；预览和取消状态与对应任务/历史核验一致。查询日志不泄露完整 ID，只保留哈希。
- **Material — PARTIAL：** 两种尺寸的真实布局保持现有视觉体系，窄窗口采用滚动呈现；未做未经批准的视觉路线或页面重设计。键盘焦点路径和同名对象键盘定位仍有验收缺口。
- **Lighting — PARTIAL：** 未解决、草稿未保存、预览限制及已核验取消的状态可见。修复了取消后仍遗留旧阻断提示；但 1366 下同名结果的一次键盘序列落在另一条记录，需保留为交互风险。
- **Rendering — PASS（窗口呈现范围）：** 应用在实际 Windows 桌面以真实可见窗口运行，已量取两个客户区尺寸并保存原始截图。系统版本字符串冲突和原生面板分辨率未知按上文保留限制。

## 5. 缺陷修复与 RED→GREEN

复现缺陷：选择另一个工作空间被未解决计划安全守卫拦截后，用户随后成功取消并核验计划，但编辑器状态仍保留旧的“存在未解决计划”文字，与实际取消状态矛盾。

最小修复位于 `v2/app/domain/workspace_coordination.py`：仅当计划生命周期已核验为 `cancelled` 或 `partial_cancelled` 且当前文字仍是该守卫的旧提示时，更新为已核验取消提示并发出状态变更通知。未知、待授权或未核验取消状态不清除阻断。`v2/app/main.py` 将状态通知连接到现有 Qt bridge。

- RED：新增域回归测试先失败；7 项定向测试中 1 项预期失败、6 项通过。失败说明：核验取消后旧阻断提示仍存在。
- GREEN：域集成 7/7 通过；QML 状态通知定向测试 5/5 通过。
- 修复截图：`900-plan-cancelled.jpg`（修复前）与 `900-postfix-cancel-status.jpg`（修复后）。

## 6. 自动化与静态检查

测试使用远端 43d9209 产品源码树对齐的应用文件及临时隔离数据。V2 全量结果：**211 项，210 通过、1 跳过，退出码 0**。唯一跳过是 Windows 策略拒绝合成符号链接创建；未将跳过项写为 PASS。

| 回归范围 | 结果 |
|---|---:|
| V2 全量 | 211 总计；210 通过；1 跳过 |
| V1 快捷命令相关 | 19/19 通过 |
| V1 V03C | 32/32 通过 |
| V1 V04C | 31/31 通过 |
| V09 | 80 总计；50 通过；30 跳过（POSIX 专用或非 Windows 负向检查） |
| `compileall` | PASS，退出码 0 |
| `git diff --check` | PASS，退出码 0 |

详见本目录 `*-baseline43d.*` 日志。V1 回归均为只读/隔离测试，V1 源码与测试文件未修改。

## 7. 基线、交付完整性与远端状态

任务书要求的远端起始 ref 在开工及提交前均通过 GitHub API 核对为 `0764676c4293a54ec663d6873beadaebf0e82176`，父提交为产品基线 `43d92090f05ae52a2dc1ce6119620624475ef5dc`。实现证据提交 `464a5cc604d0b2707d31058296ca6feef6c6f17c` 以该任务书提交为父提交，树从远端任务书 tree 构建，未强推。

本地预置目录一开始实际位于旧 detached HEAD `1cf5d46846ca796e2a7aa6460c2424f6bc408ab5`，不符合任务书基线。已停止依赖其提交历史；通过 GitHub API 对比并从准确产品树补齐两个文件历史源码/测试 blob，验证其 blob SHA 后再跑测试。V1 `src/` 71/71、V1 `tests/` 57/57 与产品基线匹配；其余既有 V2 app 源码与基线匹配。远端比本地多出的 28 项历史证据由远端基树继承，没有覆盖或删除。

Git 原生 `fetch/clone` 因 `Could not resolve host: github.com` **BLOCKED**。因此本批不声称 Git 原生干净克隆通过；远端变更通过授权 GitHub API 以期望 SHA `0764676c...` 更新 ref，并会在最终交付前回读分支、提交、树和新增文件 blob 核实。

## 8. 截图与复查入口

真实窗口 JPEG、SHA-256、截图尺寸与说明见 [`workspace-mmlr-uat03-evidence/SCREENSHOT_MANIFEST.md`](workspace-mmlr-uat03-evidence/SCREENSHOT_MANIFEST.md)。图像只含合成实验界面。示例：

- [900×650 首页](workspace-mmlr-uat03-evidence/home-900x650.jpg)
- [900×650 同名搜索结果](workspace-mmlr-uat03-evidence/search-duplicate-900x650.jpg)
- [900×650 未解决计划切换保护](workspace-mmlr-uat03-evidence/900-switch-blocked-plan-unresolved.jpg)
- [900×650 修复后取消提示](workspace-mmlr-uat03-evidence/900-postfix-cancel-status.jpg)
- [900×650 历史详情](workspace-mmlr-uat03-evidence/900-final-history-detail.jpg)
- [1366×768 计划预览](workspace-mmlr-uat03-evidence/1366-plan-preview.jpg)
- [1366×768 历史详情](workspace-mmlr-uat03-evidence/1366-final-history-detail.jpg)

原生 Git 拉取仍受 DNS 限制；如需用户本机独立复验，可在 Windows 网络可达 GitHub 后检出 `v2-workspace-mmlr-uat03`，使用现有 `.venv-win11-uat`，运行 `python v2/app/main.py --dev-isolated-db --dev-plan-lab`。该命令只启用工作空间计划实验，不执行启动或文件操作。

## 9. 遗留风险与最终状态

1. 同名结果的键盘顺序在 1366×768 的一次具体按键序列先选择了另一条记录；目标可通过可见条目正确选择，但该键盘路径按 **PARTIAL** 保留。
2. 精确原生焦点顺序、全组合的历史详情残留检查尚未完全闭环，按 **PARTIAL**，不以程序性 QML 测试替代真实 GUI。
3. 本环境注册表系统产品名与 OS build 记录不一致；面板物理分辨率未取得。
4. Git 原生 fetch/clone 受 DNS 阻断；远端 API tree/commit/blob 核查与分支 ref 更新不等同于原生 clone。
5. V03B 八项原生执行失败保持 **UNRESOLVED**；真实应用启动、真实文件操作、FILE-CORE03 均 **NOT_RUN / 锁定**。

本批到此结束，交由总控独立审核；不开始其他施工线。

