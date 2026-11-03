# SB-007B-G3-FIX-01 整改提交

## 基线与范围

本轮仅修复总控复验指出的私人正文索引授权范围失效问题。源码基线为 SB-007B-G3 候审包，SHA-256：`0757b88f4ddc5ccf27f4ae73279a330b241144ee57b024aad686c3beeb193358`。主业务 SQLite 仍为 schema v12；没有新增运行依赖、网络访问或 Windows 系统修改。

复现缺陷：目录曾以 `recursive=True` 授权并建立私人正文索引，随后重登记为 `recursive=False` 时，若私人索引服务没有在收窄期间运行，旧目录 ID 和缓存仍在；之后再扩大回 `recursive=True`，仅凭当前授权位无法判断期间发生过收窄。

## 整改内容

- 私人资料库 schema 更新到 v3。v1、v2 升级均保留闪记和直接子目录记录；无法证明的递归范围按“仅授权根目录”处理。迁移使用 SQLite 事务，不改主库 schema v12。
- 显式正文同意记录首次授权审计高水位。每次索引状态、搜索、构建和原件打开都会在既有文件授权锁及主库事务内检查之后发生的目录授权审计。
- 同一目录在同意后发生登记、权限或目录状态变更时，旧递归同意立即失效，清除子目录正文缓存，并要求再次明确同意。即使 `recursive=False → True` 在两次私人索引操作之间连续发生，也不会复用旧缓存。
- 审计检查最多读取 257 条后续授权记录；超出检查上限、标记无效或审计证据无法解析时采用安全拒绝并要求重新同意。
- 预览搜索、主动建索引和打开来源均使用当前第一层授权范围。打开拒绝发生在调用 Windows 文件关联之前。
- 新增收窄后重扩、缓存清理、构建拒绝及原件打开拒绝回归测试；既有授权锁与既有审计记录保留。

## 测试结果

- 基线原有 476 项测试加本轮 4 项新增回归：**480 项通过**。
- 总控提供的独立范围复现脚本：**1 项通过**。
- `python -m compileall -q src tests`：通过。
- 执行环境：Linux x86_64，Python 3.12.14，SQLite 3.53.1，pytest 8.4.2。pytest 仅临时安装于 `/tmp` 测试目录；产品运行依赖未增加。
- 详细输出见 `test-results/SB007B-G3-FIX01-*.txt` 与 `TEST-RESULTS-SB-007B-G3-FIX-01.md`。

这些是 Linux 自动化及测试替身结果，不等同于 Windows 11 / NTFS 实机验证。Windows 实机、真实 Tk、文件关联打开、NTFS junction/reparse 及目标设备性能仍未测试。

## 变更文件

- `src/super_brain/personal_knowledge.py`
- `src/super_brain/tasking.py`
- `src/super_brain/personal_knowledge_gui.py`
- `tests/test_sb007b_g3_personal_knowledge.py`
- `test-results/SB007B-G3-FIX01-*.txt`

完成本次定点整改后停止施工，等待总控复验；不启动 G4。
