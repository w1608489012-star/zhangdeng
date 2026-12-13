# 交付物 09：V2.1 权威设计账本校准与 14 项安全合同最新裁决矩阵

## 一、Section II 权威账本校准（纠正 Codex 施工报告第 69 行勘误）

- **施工报告勘误位置**：`FINAL_BATCH05_FILE_ORGANIZATION_EXECUTION_CENTRAL_FIX01_REPORT.md` 第 69 行误将 `10 DESIGN PASS、3 DESIGN PARTIAL、1 DESIGN FAIL` 标注为“V2.1 原始设计状态”。
- **权威校准事实**（依据 `D:\codex\handoff\final-batch05-file-organization-design-v21-review01\` 归档）：
  - `10 DESIGN PASS / 3 DESIGN PARTIAL / 1 DESIGN FAIL` 是 **V2 设计（REVIEW03）** 的历史裁决；
  - **V2.1 权威设计账本**（`V21-REVIEW01`）为：**`14/14 DESIGN PASS`** 且 **`8/8` 实现级设计补强 `PASS`**；
  - 设计通过、后端源码实现、隔离/原生专项验证、正式测试覆盖、Grok 原生 GUI 人工验收与正式产品开放六层门禁必须继续严格分账，互不替代。

## 二、14 项安全合同最新独立裁决矩阵（候选 `bd95b204`）

| # | 安全合同核心要求 | V2.1 设计状态 | 上轮审计状态 (`CENTRAL-AUDIT01`) | 本轮复审后端裁决 (`bd95b204`) | 本轮关键依据 | 剩余正式产品门禁（后端以外） |
|---:|---|---|---|---|---|---|
| 1 | 独立 `file.organize` 与双目录授权，不从 search 推导写权 | DESIGN PASS | PASS | **PASS** | 继承通过 + `N5` 默认关闭隔离复验 | 正式授权 UI 装配与 Grok 原生验收 |
| 2 | 逐项授权核验与并发撤权停后续 | DESIGN PASS | PARTIAL (`CA01-DEF-03`) | **PASS** | `E1` 真 WAL + 跨卷慢 I/O 并发撤权先提交后通知；`E2/E3` 4 类变更广播多执行器 | 正式测试覆盖 + UI 撤权联动验收 |
| 3 | 源根/源父/源文件/目标根/目标父 128 位稳定身份 | DESIGN PASS | PARTIAL (`CA01-DEF-02`) | **PASS** | `C1~C5`、`C7` 全链路相对打开 + 四级替换全拒；保留非阻断观察 `OBS-CR01-04` | 正式测试覆盖 |
| 4 | 全路径组件拒绝 symlink/Junction/reparse/cloud | DESIGN PASS | PARTIAL (`CA01-DEF-02`) | **PASS**（本地 NTFS + Junction；symlink/云未实机验证保持 `ENV-BLOCKED`） | `C6` 四类真物理 NTFS Junction 全拒且 0 诱饵访问 | symlink（若合法环境可用）与云占位符原生补证 |
| 5 | 全链路句柄边界、TOCTOU 与不可逆进程锁存 | DESIGN PASS | FAIL (`CA01-DEF-01`) | **PASS** | `B1~B4` 真实 `execute()` 内 `CloseHandle` 失败单次即锁存、阻断构造与兄弟实例、重启持久阻断 | 正式测试 + Grok 锁存提示与退程重启验收 |
| 6 | 同卷移动、跨卷复制、目录创建、临时清理原生协议 | DESIGN PASS | PASS（本地 NTFS） | **PASS**（Win11 本地 NTFS） | `N1~N4` 在 `bd95b204` 全量原生通过 | Win10/ReFS/FAT/exFAT 继续 fail-closed / `ENV-BLOCKED` |
| 7 | 禁止覆盖与冲突清晰处理 | DESIGN PASS | PASS | **PASS** | `N2` `0xC0000035` + `B4` 预检冲突双保护 | 正式测试覆盖 |
| 8 | 区分 move / copy-keep-source，不夹带批量删除 | DESIGN PASS | PASS | **PASS** | `N1` 守住 `FILE-CORE03`、`N3` 2.8 MB 跨卷完整保留来源 | 产品负责人书面确认“跨卷复制保留来源”语义 |
| 9 | 短 TTL 与执行前全链重验（含空间预检） | DESIGN PASS | PARTIAL (`CA01-GAP-02`) | **PASS** | `D1.1~D1.4` 空间公式、原生 `GetDiskFreeSpaceExW`、多文件预检与写满清理 | 正式测试覆盖 |
| 10 | 双重确认、取消安全与一次性防重放 | DESIGN PASS | PASS | **PASS** | 继承通过 + `N4` 取消安全复验 | 正式双确认 UI 交互（Grok 原生验收） |
| 11 | 逐项/计划终态准确、120s 截止与持久化回读 | DESIGN PASS | PARTIAL (`CA01-GAP-02`, `DEF-04`) | **PASS** | `D2.1~D2.2` 真实项间/块间 120s 截止 + `F1` `temp_cleanup_requested -> unknown` | 正式测试覆盖 |
| 12 | 协作取消不称回滚；持柄临时清理安全 | DESIGN PASS | PASS | **PASS** | `N4` `FileDispositionInformation=13` + `_confirm_absent` 复验 | 正式测试覆盖 |
| 13 | Sidecar schema、完整完整性检查、WAL 恢复与人工复核 | DESIGN PASS | FAIL (`CA01-GAP-01`, `DEF-04`) | **PASS** | `A1~A4`（8 类真 NTFS 观察 + `os._exit(99)` 崩溃恢复）+ `F2/F3`（负 WAL + 真磁盘损坏拒收）；保留 `OBS-CR01-01~03` | 正式测试 + 恢复审查 UI 装配与 Grok 原生验收 |
| 14 | UNKNOWN / 关闭不明即停，Profile 门禁与禁止自动重试 | DESIGN PASS | FAIL (`CA01-GAP-01`, `DEF-01`) | **PASS** | `A2.1~A2.5` + `B2/B2b` + `F4` 全链实测通过 | 恢复解锁/锁存提示 UI 原生验收 |

**汇总结论**：后端执行层 6 模块在 `bd95b204` 上达到 **14/14 后端源码与受控隔离安全合同 PASS**（0 项 P0/P1/P2 源码缺陷；仅存 4 项非阻断观察 `OBS-CR01-01~04` 及明确登记的平台/UI/测试门禁边界）。
