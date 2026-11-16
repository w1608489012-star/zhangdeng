# 掌灯 V2｜V07 快速开始（独立实验）

V07 是基于 V06 的隔离实验版本，**不是正式 V2 产品或真实文件操作引擎**。

## 本轮改进

文件重命名预览与当时的合成文件名列表和计划绑定。如果在确认前：
- 文件列表增加、删除或变化；
- 结果列表或预览计划被修改；
- 重新搜索；

旧预览均不得继续确认，需重新生成预览。成功确认仍只能进行一次。Python、TypeScript 和 C# 示例模型已经分别加入此规则。

## 复现

在 `zhangdeng_v2_archlab` 目录执行：

```sh
bash tools/run_local_validation_v07.sh
```

需要 Python 3、Node.js 和可用 TypeScript 转译工具；脚本会在 `evidence/` 下生成新日志。TypeScript `tsc` 可选，缺失会明确记录 NOT_RUN。

## 当前证据（Linux）

- Python 68/68 单元测试通过（含 V07 新增 9 项）。
- TypeScript V07 过期预览专项 8/8。
- Python/TS 19/19 合同快照完全一致。
- 浏览器前端模拟回归通过。
- C# 编译、Qt/WinUI/Tauri 原生窗口、Windows 11/NTFS 真机操作：**未验证**。

注意：本轮模拟通过“列表快照”判断是否过期；**不是**基于真实文件系统的句柄、文件 ID、权限或防 TOCTOU 方案。不可直接用于用户真实文件的安全操作。原 V06 目录和原始 ZIP 已保留。
