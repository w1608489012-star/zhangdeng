# DIAG01 证据目录说明

本目录保存本轮 EE01 定向核验的原始摘要及日志副本。日志没有测试用户数据、真实剪贴板正文或业务数据库内容。

- `ee01/`：原始 preflight、collection、run 日志副本。
- 9 个 EE01 JSON 摘要保留在仓库原始生成路径 `v2/tools/evidence/`，文件名见上级施工报告与本目录 `SHA256SUMS.txt`。
- 成功执行证据：`gui_closure03` 10/10 PASS；`gui_closure04` 21/21 PASS。两者运行时均为 Qt offscreen。
- 另保存前置依赖缺失、清单 Pin 暂不同步及修复前 verify 的摘要/日志，以保留准备阶段完整轨迹；这些不是业务测试 FAIL。
- 本目录不含真实 Windows 可见 GUI 截图，也不代表 N-05、工作流手动执行或草稿守卫的实机验收。

`SHA256SUMS.txt` 覆盖本轮报告、Bot SOP、76 项矩阵、9 个 EE01 JSON 摘要及本目录日志副本。清单不对自身求哈希。
