# 掌灯 V2｜设计与实验源码（目前 V08）

> 这是独立技术实验和原型备份，不是可以直接发布的 V2 正式产品。

## 目录

- `experiments/V09/zhangdeng_v2_archlab/`：最新 V09 Qt Quick QML 原生引擎烟测源码及 Windows CI 工作流；Windows Server offscreen QQuickWindow 12/12 通过，Tauri TypeScript 前端构建通过，但 Windows 11 真机 GUI 未验收。
- [V09 Windows CI 原始结果](https://github.com/w1608489012-star/zhangdeng/actions/runs/43780607604)（具体证据见 V09 的 `VERIFICATION_REPORT_V09.md`）。
- `experiments/V08/zhangdeng_v2_archlab/`：Windows NTFS 严格验收门禁与跨语言合同；使用 GitHub Windows Server 2025 验证，**Windows 11 原生 GUI 仍待检**。
- `experiments/V07/zhangdeng_v2_archlab/`：2026-11-16 V07 历史实验源码、预览失效保护测试和回归脚本（合成数据，非正式 V2）。
- `experiments/V06/zhangdeng_v2_archlab/`：2026-11-16 V06 实验源码、测试、运行说明及非二进制证据。
- `design/round14/`：第14轮首页、四页面 A/B/C 对照和任务交互的 HTML 源稿及说明文件。
- `archives/`：原始 V06 完整包、原始第14轮完整设计包（含设计截图与其他二进制材料）。
- `docs/`：第15轮产品方向评审稿与全栈技术架构 V0.9 候选稿。
- `SHA256-ORIGINALS.txt`：原始文件校验值。

## 项目状态

- **V08 Windows Server 2025 CI 已通过：** [Run 43779029050](https://github.com/w1608489012-star/zhangdeng/actions/runs/43779029050)。Windows Python 77 项运行（47 通过、30 项平台跳过）；Python、TypeScript、C# 19/19 合同一致；NTFS 临时目录测试 8/8 通过。证据见 [`verification/V08_WINDOWS_CI_20261116.md`](verification/V08_WINDOWS_CI_20261116.md)。Linux 本地 77/77 测试通过。
- **V07 已在隔离 Linux 环境测试：Python 68/68、TypeScript stale-preview 8/8、Python/TypeScript 19/19 场景一致、浏览器模拟回归通过。** Windows 11、C# 编译及三种原生 GUI 仍未验证；详见 `experiments/V07/zhangdeng_v2_archlab/VERIFICATION_REPORT_V07.md`。
- V06 的 Python / TypeScript 实验合同测试与浏览器回归此前有通过记录；具体证据见 `experiments/V06/zhangdeng_v2_archlab/VERIFICATION_REPORT_V06.md`。
- **仅 C# .NET10 控制台合同程序已在 Windows Server 上编译运行。** WinUI3 GUI 工程、Qt Quick/Tauri 原生窗口、Windows 11 本机交互、安装与用户验收仍 **NOT_RUN**。
- V2 架构与产品方向均未正式冻结；这里的材料不代表授权合并或发布。
- 不修改 V1 `main`，也不修改/合并 PR #35。

## 使用建议

请优先阅读 `experiments/V08/zhangdeng_v2_archlab/V08_QUICK_START.md` 与 `VERIFICATION_REPORT_V08.md`。V06、V07 均保留用于历史对比。HTML 原型是研究设计稿，并非真实文件操作界面。

历史原始文件与 SHA256 校验清单保留不变；新增 V07、V08 独立目录，不会覆盖 V06。
