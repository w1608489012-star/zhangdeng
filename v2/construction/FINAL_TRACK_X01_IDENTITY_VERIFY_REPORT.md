# 《掌灯 V2》FINAL-TRACK-X01 最终身份校验收口报告

- 写成时间：2026-11-26 15:00 Asia/Shanghai（UTC+8）
- 授权：总控 t970u。仅处理祖先进程创建时间未用于校验这一项剩余责任。
- 机器：笔墨书香的电脑，`85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`
- 目录 / 分支：`D:\codex\zhangdeng-track-x01`，`v2-final-track-x01`
- 开工前已核验 HEAD=`45d48fa277775cf53ad74811b5c4c19ddf32f9ed`，tree=`90aa82c72bcd4556945fc8b750eab429d5fefd4c`，未改写历史。
- 本报告同字节副本：`/workspace/final-track-x01/FINAL_TRACK_X01_IDENTITY_VERIFY_REPORT.md`

未重复完整 Track X 诊断，未再验收截图/预检工具，未改 V1、Batch 00、WSL 主仓，未解锁 FILE-CORE03，未新增正式批准节点。

## 1. 问题是否确认

**已确认，与总控回读一致。** 在开工时的 `v2/app/domain/registered_application_windows.py` 中，`_target_for_registered_descendant()` 调用 `_process_identity(ancestor)` 后写成 `ancestor_path, _ancestor_created = live`，随后只用映像路径匹配已登记启动器。`_ancestor_created` 被丢弃，未与子进程 `process_created` 比较，也未与先前登记的祖先创建时间比较。因此祖先 PID 若被复用，仍可能错误继承登记身份。`_registered_ancestor_target()` 同样只用候选行中的 target，未校验创建时间关系。

## 2. 修了什么

仅 V2 上述文件（SHA-256 `b71edd0fe1a83e716634d46add56b7103570a98b8f2fe7a189764a0cbe292ca9`，23530 字节，LF）：

- 新增 `_creation_relationship_ok`：子进程创建时间必须可比较且 **晚于或等于** 活祖先创建时间；若存在已记录的祖先创建时间，必须与活祖先一致，否则视为 PID 复用。
- `_target_for_registered_descendant` 使用取得的 `ancestor_created` 做上述校验；祖先身份不可确认、进程树断裂、时间倒序或不可比较时失败关闭，并写入诚实说明（`_bind_refusal`）。
- 快照时把已登记启动器的 `(created, path, target_id)` 记入既有 `_process_identities`，供后续活祖先对照。
- `activate_window` 在拒绝时优先返回上述具体原因。

合法已登记启动器自身及其时间关系正常的子孙仍可绑定。EE01 仅更新 `test_scopes.json` 中该文件哈希行（保持 CRLF）和 `EXPECTED_CATALOG_SHA256`（现为 `411717a1dff9a12da3b0fba323d2b44fd6c58bfbce5bb92edea697b1870599fe`）。runner 规范哈希仍为 `24d494819f158b2cf1c6a063b08028109f04c8c44e21d4a5a02535efd976ea62`。未改 `pytest-locked.ini`、`approved_nodes.json`。

## 3. 反例与正向结果

使用注入的确定性进程树与创建时间（不启动用户应用，不等待操作系统随机 PID 复用）。证据：`v2/construction/track-x01-evidence/identity-verify/`。8 项全部通过：

| 用例 | 结果 |
| --- | --- |
| 合法子孙（子创建时间晚于祖先） | 绑定成功 |
| 合法子孙（同一时间刻度） | 绑定成功 |
| 已登记启动器自身 | 绑定成功 |
| 时间关系倒序 | 拒绝：「子进程创建时间早于已登记祖先，时间关系异常」 |
| 祖先 PID 复用（记录创建时间与活进程不一致） | 拒绝：「祖先进程创建时间与登记记录不一致，可能已发生 PID 复用」 |
| 祖先退出 / 身份不可确认 | 拒绝：「祖先身份不可确认或进程树断裂」 |
| 进程树断裂（子 PID 不在快照中） | 拒绝：「进程树断裂，无法确认祖先关系」 |
| 创建时间不可确认（0） | 拒绝：「祖先或子进程创建时间不可确认」 |

## 4. REALUSE05 回归

- verify：VERIFIED，7 节点
- run id：`20261126T065948612133Z`（约 2026-11-26 14:59:48 Asia/Shanghai UTC+8）
- **7 passed / 0 failed / 0 skipped / 0 error**，执行 4.0 秒

## 5. Git 身份与远端

本报告入仓前的提交身份将在入仓后由随后提交记录。开工父提交为 `45d48fa277775cf53ad74811b5c4c19ddf32f9ed`。允许非强制快进推送 `v2-final-track-x01`。不推 main，不 force，不自行 merge。

## 6. 证据哈希

目录：`v2/construction/track-x01-evidence/identity-verify/`

| 文件 | 字节 | SHA-256 |
| --- | --- | --- |
| `ancestor_created_identity_cases.py` | 5803 | `BC3E3F0456F6E3212EB7C2769F7991E76F647ADA866AD6A4E56C9EC7E9C2E7B4` |
| `ancestor-created-synthetic-cases.json` | 2164 | `99C8A0A541D0554388E5191D074AD785A957C4B9DF22B77C2CC014137EB63BA6` |
| `realuse05-ee01-identity-verify-pass.json` | 558 | `132E4EB95B800900D3677BCBE834B9A4FCC25CF37FB63C60BAD64DF2A4BCA346` |
| `ee01-20261126T065948612133Z-summary.json` | 5535 | `57D0914D39FC425EDBC2D73E84FF565AC987333D740F301123204A8B159455D8` |

受影响源码：`v2/app/domain/registered_application_windows.py` SHA-256 `b71edd0fe1a83e716634d46add56b7103570a98b8f2fe7a189764a0cbe292ca9`。

## 7. 保留责任

- V03B：本标准桌面 MITIGATED，历史根因 UNRESOLVED；FILE-CORE03 LOCKED。
- 创建时间校验依赖 Windows `GetProcessTimes` 的 FILETIME（整数可比较）。本轮用注入数据证明逻辑，不声称已观察到真实操作系统随机 PID 复用。
- 等待并入主线；本轮不自行 merge。

完成后停止，等待总控将本分支并入主线。
