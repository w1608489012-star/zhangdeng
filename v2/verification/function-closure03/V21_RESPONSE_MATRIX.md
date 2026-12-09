# V2.1 定向设计响应矩阵

**状态：设计勘误候选；待 Google 对本次差异进行窄范围复审。**

## 基线与证据

- Branch：`v2-final-batch05-layout-redesign-implement01`
- Product Commit：`bb1b65d4a54fd4b1d5f1c31a613b4ac9867506b4`
- Product Tree：`d9ae7f78a45ab499541955b7f92f778c987d9a4c`
- Product Parent：`c573179aff5186d4f590c60277c33f531ac3415a`
- Product App Tree：`c9e72d5d9e57c9a68769cfd06e118c369eb56afc`
- Evidence HEAD（开工）：`51395a95bec882ea45fc89200135bdcde015edce`
- Evidence Tree（开工）：`a673c85f5ef5ba7f535637b7366a1a520f238942`
- REVIEW03 archive manifest hash：`ebe732821436440a5be97d7e0979589ecfb5f12b88c5e119b50fab5feba0dc54`；14/14 entries matched.
- Product source and App Tree are unchanged by this design-only package.

## V21-01 至 V21-04 响应

| 责任 | 修订位置 | 处置 | 尚未证明 |
|---|---|---|---|
| V21-01 Windows 原生 rename | §4.4、§4.6、§13 | 明确 class 10 BOOLEAN 与 class 65 ULONG Flags 分离；选择 `NtSetInformationFile` 作为本设计候选；说明 RootDirectory 的官方文档事实与本仓 V1 注释/Google 报告是不同证据层 | 未运行 SetFileInformationByHandle/NtSetInformationFile；未验证文件系统和 OS 兼容性；结构 ABI 仍需未来实现时真实断言及实机测试 |
| V21-02 跨卷权限与临时清理 | §4.3–4.6 | 对应列出源/父目录/临时文件最小访问位；class 13 持柄 disposition；仅清理已确认属于本计划且未发布的 temp；失败进入 UNKNOWN，不按路径删 | 未执行文件写入或清理；访问检查、关闭和部分完成状态均未运行验证 |
| V21-03 grant/状态/SQLite | §2、§5.1、§5.3、§6.1–6.3、§7.1、§9–10 | recursive_scope 移至 grant；计划绑定 grant ID/role/revision/scope snapshot；非法枚举 CHECK；增加 failed 严格条件与 invalidated；锁定 WAL/FULL/foreign_keys/busy_timeout/checkpoint | DDL 未执行；触发器、事务、WAL 崩溃恢复及状态迁移未经验证 |
| V21-04 CloseHandle 锁存 | §3.4、§5.3、§7.1、§9–10 | 关闭失败触发不可清除的进程级执行锁存；不重关、不重开解锁；进程终止后只读核验，不自动恢复许可 | 未注入 CloseHandle 失败；未验证账本失败和重启路径 |

### Windows API 证据冲突的明确处理

Microsoft Win32 `FILE_RENAME_INFO` 文档明确说：若 `FileName` 是相对名，`RootDirectory` 可是用于解析的目录句柄。WDK `FILE_RENAME_INFORMATION` 也把相对文件名与 RootDirectory 句柄列为有效形式。Google REVIEW03 对 `SetFileInformationByHandle` 非空 RootDirectory 的拒绝结论按其仓内运行观察登记，但其归档未提供本轮可复核的原始运行日志；仓内 V1 源码注释也记录 wrapper 在受测 runner 出错。故本设计不把“Win32 一律不支持”写成普遍事实，而基于 V1 既有相对句柄原语选择 `NtSetInformationFile` 候选，等待 Google 指出是否需进一步更正或补证。

| API/结构 | 信息类 | 首字段/不覆盖表达 | 当前设计结论 |
|---|---:|---|---|
| `NtSetInformationFile` + `FILE_RENAME_INFORMATION` | `FileRenameInformation=10` | `BOOLEAN ReplaceIfExists=FALSE` | 默认候选；RootDirectory 为已验证目标父目录句柄；名称为单一相对叶组件 |
| `NtSetInformationFile` + `FILE_RENAME_INFORMATION` Ex 布局 | `FileRenameInformationEx=65` | `ULONG Flags=0` | 可选；Windows 10 1709 起枚举可用，文件系统支持仍须验证；未获能力确认即 fail-closed |
| `SetFileInformationByHandle` + `FILE_RENAME_INFO` | `FileRenameInfo` / `FileRenameInfoEx` | class 对应 union 的 BOOLEAN / DWORD Flags | 官方文档允许 RootDirectory 相对路径；不是本设计默认路径，不能将 wrapper 个案泛化 |

class 65 不得与 BOOLEAN ReplaceIfExists 结构混用。NTSTATUS、IO_STATUS_BLOCK、Win32 BOOL/`GetLastError` 是不同返回合同；保留原始 NTSTATUS，映射失败或未知结果只显示 UNKNOWN。

## 14 项安全合同影响

| 合同 | REVIEW03 原裁决 | V2.1 是否改动 | 本轮处置 |
|---|---|---|---|
| #1 独立能力/双授权 | DESIGN PASS | 是 | recursive_scope 改为 grant 级，待复审 |
| #2 撤权线性化 | DESIGN PASS | 是 | 新旧计划失效与运行中取消边界明确，待复审 |
| #3 稳定身份 | DESIGN PASS | 否 | 原设计保持 |
| #4 重解析点/路径组件 | DESIGN PASS | 否 | 原设计保持 |
| #5 句柄边界/关闭 | DESIGN PARTIAL | 是 | 同进程锁存修正，待复审 |
| #6 原生操作协议 | DESIGN FAIL | 是 | API/结构/权限修订，待复审与实机 |
| #7 无覆盖冲突 | DESIGN PASS | 否 | 原设计保持 |
| #8 move/copy/delete 边界 | DESIGN PASS | 否 | 原设计保持；跨卷保留源 |
| #9 TTL/重核验 | DESIGN PASS | 是 | grant identity/scope 纳入 digest，待复审 |
| #10 双确认/票据 | DESIGN PASS | 否 | 原设计保持 |
| #11 状态事实 | DESIGN PARTIAL | 是 | failed 迁移与副作用条件修正，待复审 |
| #12 取消/temp 清理 | DESIGN PASS | 是 | 具体访问权与持柄 disposition，待复审 |
| #13 schema/恢复 | DESIGN PARTIAL | 是 | grant scope、CHECK、WAL 策略修订，DDL 未执行 |
| #14 UNKNOWN 停止 | DESIGN PASS | 是 | close latch 和 restart 语义细化，待复审 |

## 8 项补强状态

| 补强项 | REVIEW03 状态 | 本轮候选处置 |
|---|---|---|
| #1 权限模型 | PARTIAL | 设计差异已回应，待复审 |
| #2 Windows 原生写协议 | FAIL | 设计差异已回应，待复审；API 运行兼容未测 |
| #3 跨卷保留来源 | PASS | 保持，不变 |
| #4 限额/冲突/云文件 | PASS | 保持，不变 |
| #5 digest/票据/状态 | PARTIAL | failed 条件补齐，待复审 |
| #6 DDL/恢复 | PARTIAL | DDL 与 WAL 候选补齐，待复审/未执行 |
| #7 文件/冻结边界 | PASS | 保持，不变 |
| #8 验证门禁 | PASS | 保持门禁，不代表已验证 |

## 九项后续授权申请（均未获批）

| # | 申请/所需书面授权 | 精确模块/权限/schema | 隔离测试副作用上限 | Windows 原生验证 | 复审及开放先决条件 |
|---|---|---|---|---|---|
| 1 | 逐文件实施范围批准 | 六个 V2 domain 模块；`FilesPage.qml`/目录/装配逐文件审批；零 V1、schema、测试、Pin、runner、安全插件及 main.py 默认开关 | 只允许之后令文明确内容 | 标准非管理员与真实服务装配 | Google 审代码边界；默认关闭 |
| 2 | 三项权限词汇与跨卷语义批准 | `file.organize`、`filesystem.organize_source`、`filesystem.organize_dest`，默认关闭；不改 PermissionService | 仅批准合成授权根 | 撤权、重启、拒绝路径 | Google 复核；产品负责人书面接受跨卷复制保留来源后才可申请开关 |
| 3 | Sidecar schema v1/生命周期批准 | `file_organize_v1.sqlite3`；不改主库/私密库/V1 schema | 隔离 profile DB/WAL/SHM 故障注入 | 本地 NTFS checkpoint、crash/只读恢复 | Google 审 DDL；不自动开放能力 |
| 4 | 合成写测试目录与副作用授权 | 限定隔离临时目录/双本地 NTFS 卷 | 每批≤100项、单文件≤512 MiB、跨卷≤2 GiB | 标准非管理员，目录快照和哈希 | Google 先审安全护栏；不是生产许可 |
| 5 | 14项合同施工验收授权 | 仅获准文件和以上权限 | 仅施工令列名故障/副作用 | NTFS same/cross volume、Junction、确认/取消/关窗 | Google 全14合同红蓝复审 |
| 6 | Windows 平台能力矩阵确认 | 无提权、不支持组合拒绝 | 仅合成对象 | Windows 11、NTFS同卷和双卷、Junction、句柄占用、拒绝和重启；其余组合逐项 ENV-BLOCKED | Google 审原始系统调用/身份记录 |
| 7 | 独立安全复审准入 | 只审最终候选，无权限扩张 | 不新增 | 不替代原生 | Google PASS 必须先于 Grok |
| 8 | 正式产品功能开放 | 单独 UI/service execution gate | 不得由隔离写测试继承 | Grok Windows 11 原生验收 | Google PASS + Grok PASS + 产品负责人签认跨卷语义，再由总控独立开放 |
| 9 | 分开的总控签字 | (a)权限；(b)sidecar schema；(c)隔离写副作用；(d)正式 UI/执行能力开放 | (c) 逐次列具体路径/上限；未签前零写入 | 各阶段分开证据 | (d) 必须在前三阶段与 Google/Grok/产品条件完成后单独签发 |

## 本轮未做与结论

- 未修改产品源码、V1、数据库或 schema 实物、测试、Pin、runner、安全插件、approved nodes。
- 未执行 DDL、文件操作、正式 pytest、EE01 或 static_only。
- 未做 Windows native rename、cross-volume、junction 或 CloseHandle fault-injection 验证。
- V2 原件及 Google 历史报告未覆盖或改写。
- 最终状态只能写“设计勘误候选，待 Google 窄审”；不关闭 FUNC-15、不解锁 FILE-CORE03、不开放执行器。
