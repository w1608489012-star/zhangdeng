# 交付物 10：后端执行层收口裁决建议、正式测试建设与最小产品装配路线（Section XI）

## 一、总控三选一裁决建议

在以下三项总控候选中：
- **A. 后端执行层收口，可进入受控正式测试建设与最小产品装配准备**
- B. 仍有阻断项，退回 Codex 窄范围补修
- C. 存在未覆盖原生风险，要求定向补证

**Google Antigravity 正式建议：选定 A — `后端执行层收口，可进入受控正式测试建设与最小产品装配准备`。**

### 选定 A 的充分依据
1. `CENTRAL-AUDIT01` 登记的全部 6 项缺陷/缺口（`CA01-GAP-01`、`CA01-DEF-01`、`CA01-DEF-02`、`CA01-GAP-02`、`CA01-DEF-03`、`CA01-DEF-04`）均已在本轮真实集成栈 + 真实 NTFS + 独立子进程复审中 **6/6 PASS**，未发现任何新的 P0/P1/P2 源码阻断。
2. Codex 在 AppContainer 沙箱中无法实测的同卷跨目录移动盲区，已由 Google 在标准非提权、非 AppContainer Windows 11 Build `10.0.26300` 本地双 NTFS 卷上端到端实测通过（`N0~N5` 6/6 PASS），不存在留给 C 的未覆盖后端原生盲区。
3. 本轮发现的 4 项细节观察（`OBS-CR01-01~04`）均属 fail-closed 冗余保守或非执行态一致性优化，不构成安全绕过或退回 B 的阻断理由，完全可在下一轮“正式测试建设与最小装配”中顺带收口。

## 二、后续分阶段受控推进路线（严禁跳级开放）

### 阶段 1：正式测试建设与 Pin 治理（承接 `OBS-ORG-TEST-COVERAGE01`）
- **目标**：为 6 个新增执行层后端模块建立正式批准测试范围（受控隔离合成目录、零触碰真实用户目录），覆盖：
  1. 8 类恢复观察 + 3 类反例 + Profile 门禁四态与重启 + 人工确认审计 + 真实 `os._exit` 崩溃恢复；
  2. 独立子进程 `CloseHandle` / 账本写失败全局锁存与 `prepareClose` 披露；
  3. 递归/非递归源根链、4 类替换攻击与（合法环境下的）物理 NTFS Junction；
  4. 跨卷空间预检、`ERROR_DISK_FULL` 清理与 120s 协作截止；
  5. WAL 并发撤权先提交后通知、失败撤权静默与 4 类授权变更广播；
  6. 负 WAL 帧、磁盘 B-tree 损坏启动 `PRAGMA integrity_check` 与 `temp_cleanup_requested -> unknown`。
- **可选顺带微调（非阻断，须总控书面批准单文件范围）**：
  - `OBS-CR01-01`：为 `confirm_recovery_review` 增加单次 review token / 观察 TTL（阻止 `maintain_block` 重复重放）；
  - `OBS-CR01-02`：在 `review_plan()` 增加 `_assert_profile_recovery_clear()`；
  - `OBS-CR01-04`：将 `prepare_from_search:302` 统一改为 `open_directory_relative(destination_root, ...)`；
  - `OBS-CR01-03`：与产品/总控明确“计划 `unknown` 期间撤权后的孤儿计划解阻策略”。
- **治理动作**：经总控批准后统一纳入正式测试与 Pin 同步，严禁未批修改测试、Pin、runner 或安全插件。

### 阶段 2：最小产品装配（继续默认关闭执行能力）
- 仅在总控逐文件书面授权下开展最小 UI/服务装配（不破坏 43 项稳定入口、不解冻视觉施工线、保留蓝天/星夜双主题、不改动冻结 V1 与 `FILE-CORE03`）：
  - 注册默认关闭的 `FileOrganizationBridge` 与只读恢复审查视图；
  - 接入独立 `file.organize` 技能开关与双目录（来源/目标）显式授权交互；
  - 接入 `FilesPage.qml` 双重确认、协作取消、逐项结果/UNKNOWN 披露及恢复审查确认面板；
  - 接入 `prepareClose()` 与主窗口生命周期协调器。

### 阶段 3：Google 独立复审 + Grok Bot Windows 11 原生人工验收
- Google 对最小装配与正式测试增量开展独立安全复审；
- Grok Bot 在真实 Windows 11 桌面环境开展键鼠双确认、DPI/缩放、IME、取消、锁存提示、关窗/重启恢复、目录占用与权限拒绝等原生人工验收（离屏 Qt6 与脚本探针不可替代）。

### 阶段 4：正式产品执行能力开放（独立书面总控令）
- 必须同时满足四项前置条件：(1) Google 装配复审 PASS；(2) Grok Windows 11 原生人工验收 PASS；(3) 产品负责人书面确认“跨卷仅复制并保留来源”业务语义与风险告知；(4) 总控单独签发正式产品执行能力开放令。
- 在此之前，继续严格维持：`INTEGRATION BLOCK / NOT RELEASE READY`、`FUNC-15 PARTIAL`、`FILE-CORE03 LOCKED`、`DEF-08 PARTIAL`、`V03B UNRESOLVED`、`REM-005 MITIGATED`、`D-UAT02-02 OPEN`，44 项业务成熟度评级零变动。
