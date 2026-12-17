# 交付物 08｜剩余 Windows 原生验收与环境兼容性责任

严格区分“源码整改责任（Codex）”与“整改后剩余原生验收/环境责任（Grok Bot / 合规测试机）”：

| 类别 | 编号 | 责任项 | 当前状态 | 验收前置条件与通过标准 |
|---|---|---|---|---|
| **整改后必补原生复验** | `NAT-01` | V2.1 §7.2 完整只读恢复流程原生验收（含真实崩溃/模拟未决 `running` 与 `unknown` 计划、重启新进程八类观察输出、无授权时 `access_denied` 零打开、Profile 级阻断新执行、`recovery_reviewer` 人工确认后方可恢复） | 待整改后复验 | Codex 完成 `CA01-GAP-01` 并经 Google 独立复审 PASS 后，由 Grok Bot 在标准 Win11 桌面执行。 |
| **整改后必补原生复验** | `NAT-02` | 执行中途（`move_same_volume` / `copy_cross_volume` 业务链内）真实触发 `CloseHandle` 失败 + 账本提交不确定，验证同进程全执行器实例锁存与重启新进程对 `UNKNOWN` 计划的只读核验及持续阻断 | PARTIAL（此前仅在 `confirm_absent` 路径验证） | 需 `CA01-DEF-01` + `CA01-GAP-01` 整改落地后复验。 |
| **整改后必补原生复验** | `NAT-03` | 真实并发双线程/双进程在慢速跨卷复制与目录创建期间执行 `revoke_grant()` / `set_skill_enabled(False)`，验证无 `SQLITE_BUSY` 饥饿、协作取消立即触发且未开始项 100% `not_attempted` | PARTIAL（此前为单线程顺序验证） | 需 `CA01-DEF-03` 整改落地后复验。 |
| **整改后必补原生复验** | `NAT-04` | `GetDiskFreeSpaceExW` 空间不足拒绝、120 秒批次硬超时中止、以及递归目录移动时祖先源根替换拒收（`source_root_id`） | 未实现→待整改后复验 | 需 `CA01-GAP-02` & `CA01-DEF-02` 整改落地后复验。 |
| **未来产品装配原生 UAT** | `NAT-05` | 正式装配后标准非管理员 Windows 11 桌面真键鼠交互：双目录授权、双确认弹窗、取消/关窗保护、只读恢复界面与蓝天/星夜双主题 DPI/IME 体验 | 待产品装配授权后 | 仅在总控另发装配施工令并经 Google 复审后开展。 |
| **环境阻断 / 未验证平台** | `ENV-01` | 真实文件/目录符号链接（`mklink`/`mklink /D`，标准非提权环境无 `SeCreateSymbolicLinkPrivilege`）、真实 OneDrive/云占位符对象、Windows 10 旧版 `OBJ_DONT_REPARSE` 兼容分支、ReFS/FAT/exFAT/网络盘/32 位 ABI | **`ENV-BLOCKED` / `UNVERIFIED`** | 维持 fail-closed，绝不宣称全版本/全文件系统兼容，不提权不改宿主机 ACL。 |
