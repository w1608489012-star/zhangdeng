# 《掌灯》OPENCLAW-DEPLOY-ASSESS01 审查报告

**审查日期：** 2026-10-29  
**审查范围：** Issue #10；只读源码审计、官方文档/发行版核对、诊断方案设计。没有安装、启动或配置 OpenClaw、Node、WSL2，也没有发送模型推理请求。  
**主线基线：** `main` `7a2b3a65ca3356068c3436a48209ac055558ec97`。  
**结论：** 当前最合适路线是继续使用《掌灯》G5 + AI Core，不安装 OpenClaw。将来如经总控与用户另行批准，候选优先手动 WSL2、按需前台运行的 Gateway；本报告不构成部署授权。

## 1. PASS / FAIL / UNKNOWN 总表

| 项目 | 结论 | 证据与边界 |
|---|---|---|
| 现有 G5 本地模型通道 | **PASS（代码边界）** | 固定 `127.0.0.1`、用户显式触发、只发文本、拒绝工具调用响应；不会安装或启动外部模型服务。真实模型聊天为用户报告，非本批重测。 |
| AIC01–AIC04 的建议/授权/事实分离 | **PASS（代码审计）** | 模型输出只作为不可信建议；严格解析 `ac_plan.v1/v2`；计划与一次性用户批准分开；实际步骤在 Python 内复核。现有 AI Core 不把模型声称当作执行事实。 |
| OpenClaw 官方支持 LM Studio | **PASS（接口层）** | 有官方 LM Studio provider 文档，支持模型发现和 OpenAI-compatible / Anthropic-compatible 请求路径。接口文档不证明目标模型的真实响应兼容。 |
| Qwen3.5-4B 的 OpenClaw Agent 工具往返 | **UNKNOWN** | 普通离线聊天不能证明结构化 `tool_calls`、助手/工具消息回放、多步循环、取消和超时都兼容。本批未调用模型。 |
| 目标电脑空闲 RAM、模型加载 RAM/VRAM、WSL/虚拟化、可用盘空间 | **UNKNOWN** | Issue 有硬件规格和普通聊天测速，但没有本批可确认属于目标机的加载中测量。请用附带只读脚本在目标电脑本地查看。 |
| Windows Hub 官方稳定包 | **PASS（发行信息） / UNKNOWN（本机适配）** | 官方最新非预发布 GitHub tag 为 `v2026.9.8`（2026-10-07）；更新的 `v2026.10.8-alpha.20` 仍为预发布。官方 setup 文档提供 SHA256SUMS 并称安装器已签名；本批没有下载或独立验签，且 Hub/Gateway 版本组合与目标资源未实测。 |
| 本批直接部署 OpenClaw | **FAIL / 禁止进入** | Issue 明确禁止安装及系统变更；无目标机资源门禁、上下文/工具兼容实测或安装批准。 |
| 完成只读源码审计、官方要求核对和诊断工具设计 | **PASS** | 见下文及 PR 文件；脚本只查询本机硬件、状态和 LM Studio 元数据，不记录到文件、不上传。 |

## 2. 仓库现状与安全边界

### 2.1 G5 与 AI Core

- `src/super_brain/local_ai.py` 的 G5 传输固定连回环地址并限制到 OpenAI-compatible 子集；模型清单由用户显式读取，生成请求只有单条用户纯文本消息，不发送 `tools`/`function_call`。工具调用响应会被拒绝，不会被解释执行。
- `src/super_brain/ai_core.py` 通过固定白名单严格解析模型给出的 `ac_plan.v1/v2`。计划是建议对象，模型输出不能创建权限、执行事实或用户授权。AIC01/AIC02 的一次性用户审批绑定当前计划和会话修订；授权后仍逐步复核状态。
- `workflow.selected.handoff` 只是向原工作流中心请求再次预览；原工作流仍须用户确认，并经过既有 `WorkflowService`、审批检查点和权限服务。AIC04 选入的资料只是显式选择的引用上下文，提示词明确作为不可信数据。
- `src/super_brain/permissions.py` 的 `PermissionService` 独立复核技能启用状态、精确权限、资源目标、原有授权和用户确认。OpenClaw 不应接触此服务对象、技能目录或 Windows 执行入口。
- 结论：OpenClaw 若将来接入，只能替换“产生建议文本”的可选上游；不得替代 AI Core、工作流中心或权限服务。必须将候选输出重新交给掌灯原 `ac_plan.v2` 严格解析。不能以模型回复、“Gateway 允许”或工具请求记录作为“已授权/已完成”事实。

### 2.2 已有测试及 POC 证据

- 仓库主线的阶段提交记录：G5 专项 43 项；AIC01 专项 35 项；AIC02 专项 16 项；AIC04 交付记录为全套 720 passed、1 skipped（真实 Tk 显示环境用例跳过）。这些是既有交付证据，本批没有重跑全套测试，也不等于 Windows 目标机验收。
- `OPENCLAW-POC01` 的 Draft PR #8 仍为独立分支。其模拟 Gateway/固定回答测试证明的是模拟通信与计划边界，不证明真实 OpenClaw、真实 Gateway 或真实模型集成。本批没有修改 PR #8。
- Issue #9 的 Tk「读取本机模型」问题继续暂缓；本批没有修改或扩展 #9。

## 3. 官方版本、接口和部署要求（截至审查日）

1. **OpenClaw 核心稳定版：** 官方 GitHub Releases 的最新稳定 tag 为 `v2026.10.8`（2026-10-27）。Windows CLI 通过 PowerShell 安装器/npm 路径部署，不是独立 Windows CLI 安装包。稳定版要求 Node 24.22.1+ 或 26.12.1+；Node 26 为推荐线。安装器可能补装 Node，并可能进入 Gateway 服务/计划任务安装流程；本批没有执行。
2. **Windows Hub：** 官方平台文档称 Hub 是推荐 Windows 桌面入口，支持 Windows 11、无需管理员安装，首次本地设置会创建 app-owned WSL Gateway。Hub 含托盘、自动更新、Windows node 能力（包括受控 `system.run`），安装也可选择登录启动。GitHub 发布页的最新稳定 tag 为 `v2026.9.8`（2026-10-07），x64 安装器 128,737,104 字节，Release API 提供 SHA-256 `9b7fe92e0a3f2e83896b6c9a91e92e521b6f7e9d8beb003918da283b50095786`；较新的 `v2026.10.8-alpha.20`（2026-10-28）是预发布。官方安装说明要求 SHA-256 校验并称安装器为签名包，但本批未下载或独立验签。
3. **Hub 版本组合：** Hub 与 CLI/Gateway 独立发布，最新 Hub 稳定版比 OpenClaw Core 稳定版 `v2026.10.8` 旧；如果未来评估 Hub，须先确认官方当前的稳定组合/升级通道与兼容性，不要手工混装 alpha Gateway。发布独立不等于不兼容，但本批不能确认组合运行情况。
4. **Node 安全门：** 稳定版 `2026.10.8` 的发布要求为 Node 24.22.1+ 或 26.12.1+；OpenClaw 还检查 `node:sqlite` 的安全能力。旧兼容底线与当前稳定版安全补丁要求不能混为一谈。未来如果设备已有 Node，先只读核对版本；不为了此评估补装或覆盖共享 Node。
5. **OpenClaw × LM Studio：** 官方 provider 通过 `/api/v1/models` 发现模型，自动纳入只看 LM Studio 报告的工具训练信息和至少 16K 的有效上下文；已加载实例的 context 会优先于模型目录的最大 context。provider 默认支持 LM Studio 的 Anthropic Messages 路径，也允许显式保留 `api: "openai-completions"`。OpenClaw 示例模型引用为 `lmstudio/<LM Studio model key>`，不能只因旧 G5 的 `/v1/models` ID 相同就推断键名和 transport 都兼容。
6. **Qwen3.5-4B：** LM Studio 模型目录页面标注原生 262,144 context 和 4 GB minimum system memory；该上限不是“在 16 GB Windows 上加载 262K 不占额外资源”的保证。LM Studio 文档称工具调用分 Native/Default 两级；当前文档列出的 Native Qwen 例子是 Qwen2.5-7B，没有给出本机这份 Qwen3.5-4B GGUF Q4_K_M 的完整 OpenClaw 多轮往返结果。应以实际加载 context、一次无害工具调用响应和多轮消息回放验证，不能照抄 262K。
7. **资源底线：** OpenClaw 官方安装文档没有给出此种 Windows + LM Studio + 4B 模型组合的固定最低 RAM、VRAM、CPU 核数或磁盘余量；Hub、Gateway、Node 和 WSL2 的常驻/峰值占用均未对本机测量。OpenClaw Gateway 是编排层，不负责 Qwen 推理；本地 Qwen 的 RAM/VRAM 仍由 LM Studio 负责。任何固定占用数字都只能在目标机测量，不能从 CI 或普通对话测速外推。
8. **断网：** G5 用户报告的离线中文聊天证明其当次模型路径可离线回答，不证明服务从不联网转发。OpenClaw 安装、Hub 首次配套 WSL、WSL 发行版和 npm 包的获取需要先准备本地安装介质/网络。全部组件预置后“只连 `127.0.0.1:1234` 的运行能否完全断网”仍需另行验收；不能开启云端 fallback、消息渠道或更新检查来绕过离线要求。

官方参考：

- [OpenClaw Windows 平台说明](https://docs.openclaw.ai/platforms/windows)
- [OpenClaw 安装与系统要求](https://docs.openclaw.ai/install)
- [OpenClaw Node 兼容性与安全补丁](https://docs.openclaw.ai/install/node-compatibility)
- [OpenClaw LM Studio provider](https://docs.openclaw.ai/providers/lmstudio)
- [OpenClaw Gateway 工具策略](https://docs.openclaw.ai/gateway/config-tools/tool-policy)
- [OpenClaw 安全说明](https://docs.openclaw.ai/gateway/security)
- [OpenClaw 2026.10.8 稳定发行版](https://github.com/openclaw/openclaw/releases/tag/v2026.10.8)
- [Windows Hub 2026.9.8 稳定发行版](https://github.com/openclaw/openclaw-windows-node/releases/tag/v2026.9.8)
- [Windows Hub 官方发布页](https://github.com/openclaw/openclaw-windows-node/releases)
- [Windows Hub 官方安装与 SHA-256 校验说明](https://github.com/openclaw/openclaw-windows-node/blob/main/docs/SETUP.md)
- [LM Studio Qwen3.5-4B 模型目录](https://lmstudio.ai/models/qwen/qwen3.5-4b)
- [LM Studio 工具调用 API 说明](https://lmstudio.ai/docs/developer/openai-compat/tools)
- [Microsoft WSL 资源上限配置](https://learn.microsoft.com/windows/wsl/wsl-config)
- [Microsoft WSL 网络模式](https://learn.microsoft.com/windows/wsl/networking)
- [OpenClaw 卸载说明](https://docs.openclaw.ai/install/uninstall)

## 4. 四条方案比较

| 路线 | 优点 | 资源/网络/安全风险 | 判定 |
|---|---|---|---|
| **A. 不装 OpenClaw，保留 G5 + AI Core** | 没有新增 Node/Gateway/WSL 常驻进程；目前已定义的本机接口和 Python 授权链原样保留；最容易离线运行及回退。 | 不获得 OpenClaw Agent 编排能力；仍需确认 LM Studio 自身联网设置。 | **当前推荐 / PASS**。对现有 16GB 设备的额外资源占用为零。 |
| **B. Windows 原生 CLI + Gateway** | Gateway 与 LM Studio 同在 Windows，可直接访问现有 loopback 端点，无 WSL 内存/VHD 开销；Node/Gateway 可在批准后仅前台启动。 | 同一 Windows 用户边界，误开放文件、Shell、浏览器/节点能力的后果直接落在宿主机；安装器可补装 Node；onboarding/service 会注册计划任务或启动项。需要强制工具空白名单、loopback 和无服务安装。 | 技术上能连本机 LM Studio；作为本批 Agent 候选因宿主权限面较大，**不推荐**。真正的 Windows Agent loop 未测。 |
| **C. Windows Hub** | 官方首选 Windows 体验，托盘和诊断集中；稳定 GitHub tag `v2026.9.8` 存在且有官方 SHA256SUMS；首次可自动建立 app-owned WSL Gateway。 | 除 Gateway 外还有 Hub/自动更新/WSL 状态；首次设置会部署 WSL Gateway；有 Windows node 能力和 Local MCP 入口，误开会增加宿主权限面；登录启动必须取消；稳定 Hub 与 Core 发布版本不同步，实际配对未验证。 | **本批不部署 / UNKNOWN 适配**；若未来考虑，先确认官方 stable 组合、实测签名和 hash，并关闭 Windows 能力、自启和联网更新。 |
| **D. 手动 WSL2 Gateway** | 官方称其为 Windows 上 Linux 兼容性最高的 Gateway 运行方式；可用自有 distro 与单独用户边界，不启 Windows node；更容易限制工具和进程范围。 | WSL2 默认按主机内存 50% 分配上限、swap 默认约 25%；16GB 机上不设限可能与模型争 RAM/SSD。NAT 下 Linux→Windows 服务通常需主机 IP；LM Studio 默认 loopback 不应想当然可达。Mirrored 模式可让双方通过 localhost 互通，但需改 `.wslconfig` 并重启 WSL，当前禁止。磁盘 VHD 会增长。 | **未来 OpenClaw 候选首选**，仅在资源和 loopback 连接预检通过、且单独批准之后。当前 WSL 安装、虚拟化、内存、磁盘、网络前置条件皆 **UNKNOWN**。 |

**推荐解释：** 如果“推荐”指现在在这台电脑上采取哪条路线，选择 A：继续现有掌灯方案，暂不安装。若总控审查后仍要单独批准一个 OpenClaw 试验，优先 D 的手动 WSL2、专用普通用户、前台单 Gateway；暂不选 Hub 或 Windows 原生 Agent。D 不是当前已批准部署方案。

## 5. 目标机只读检查与资源门禁

附带 `tools/assess_openclaw_readiness.ps1`。它不要求管理员权限，不写文件、不扫描用户目录、不采集序列号/用户名/路径/命令行/凭据/聊天文本、不调用 `openclaw`，不安装组件、不改设置、不启动服务、不发推理请求。它只会读取 Windows/CIM 指标、WSL/Node 可用状态；可选地运行已存在的 `nvidia-smi` 固定只读查询；对固定 `127.0.0.1:1234/api/v1/models` 发 GET，并只显示预期 Qwen 项的模型键、有效上下文元数据和 tool-training 标志。

在目标机由用户本地查看：

1. 先核对机型、Windows 11、CPU、物理内存和 GPU 名称；若与 issue 规格不符，停止并修订硬件基线。
2. 记录 LM Studio 未加载模型时的 Available RAM、C: 空闲空间、GPU VRAM 使用；手动在 LM Studio 加载现有 Qwen3.5-4B Q4_K_M 后，再运行一次同一只读检查。不要由脚本加载/卸载模型。
3. 检查 `/api/v1/models` 是否能在本机直连、工具训练标志和 loaded instance 的有效上下文；如果只有 catalog 最大 context、没有已加载实例 context，则有效 context 记 UNKNOWN。
4. 检查 WSL 是否已存在、发行版状态、Windows 虚拟化特性是否启用、Node 版本和本机端口 1234。命令不可读/权限不足一律记 UNKNOWN；不得为获取数据而提权或启用 Windows 功能。
5. 运行结果只显示在控制台，由用户自行决定是否分享摘要；脚本没有上传、日志、文件输出或自动上报功能。若 Windows 执行策略阻止脚本，不得修改执行策略；改为人工查看报告内相同只读项目。

### 将来经批准的试验资源限制（工程门禁，不是 OpenClaw 官方最低要求）

- 仅考虑 WSL2 手动路线时，试验 Gateway 上限建议 `memory=2GB`、`processors=2`、`swap=1GB`，且不把模型放入 WSL。该上限需用户未来批准写 `.wslconfig`；本批没有改文件。若 Gateway 被限额后不稳定，停止，不自行放宽。
- 启动 OpenClaw 前，Qwen 已加载后要求 Windows Available RAM 至少 4 GiB；执行中低于 2 GiB、G5 状态为 severe/unknown、明显节流或模型崩溃，立即停止并记失败。4/2 GiB 是本项目拟定保护线，并非供应商保证值。
- 安装卷建议开始前至少保留 25 GiB 空闲；低于 15 GiB 时停止后续试验。此为防止动态 WSL VHD 占满系统盘的本项目保守门槛，不代表实际安装固定需要该空间。
- 初次 model/agent 测试只配 16K effective context。低于 16K 不进入 OpenClaw LM Studio provider 测试；即便达到 16K，也只能算 provider 初筛，不表示复杂 Agent 足够。不得使用 262K 目录上限替代 loaded context。
- Gateway 必须前台运行、单进程、loopback、无 Windows 节点/插件/MCP/渠道/消息/浏览器/文件/Shell/exec/计划任务/服务/登录自启。OpenClaw `tools.gatewayPolicy.allow: []` 只限制模型导向的底层工具目录；Gateway/Operator 控制接口仍须保留 loopback 和私有认证，不授予外部客户端。
- OpenClaw Gateway 不应占用 GPU；只观察 Qwen/LM Studio 的 GPU 使用变化。若仍需要验证上下文或工具调用，安排明确的两次/多轮模型测试，记录峰值 RAM/VRAM、响应时间、API 错误和停止后回收；这批不推理、不做这些测量。

## 6. 获批后才可进行的隔离测试顺序

当前阶段停在文档与诊断设计。下列步骤均需总控审核，并由用户对部署/模型推理另行批准；不能因为本报告的 Draft PR 而自动开始：

1. **只读门禁**：目标身份与显卡核对；系统/空闲内存/显存/磁盘/Node/WSL 状态采集；用户本地保存或查看，未同意不得上传。任一关键值 UNKNOWN 就不安装。
2. **连接预检**：对照接口配置验证 Gateway 所在环境能访问 LM Studio 的 `127.0.0.1:1234`。WSL NAT 连接失败时不得把 LM Studio 绑定到 `0.0.0.0`、不得开 Windows 防火墙端口；仅可由用户另行决定是否批准 mirrored mode，再做本机 loopback 检查。
3. **本机模型兼容**：完成脱敏无敏感内容的单次 completion；检查准确模型 key、实际 transport、16K loaded context、超时/取消；禁止 cloud fallback。此步骤会消耗模型算力，因此当前未运行。
4. **工具调用兼容（独立隔离）**：先用仅含一个无副作用 `noop` 定义的本地请求夹具，测试 Qwen 是否返回结构合法的 `tool_calls`、参数 JSON 和工具结果回放；夹具只记录预定义状态，不执行 Shell/文件/浏览器/网络。该步骤验证 LM Studio/Qwen 协议，不等于真实 OpenClaw Agent loop。
5. **Agent 轮次**：若要测试真实 OpenClaw 多步循环，就必须另行决定是否允许一个专用、无副作用工具进入隔离 Gateway。若坚持 Gateway 工具目录为空，则不能宣称验证了工具 Agent loop；只测试文本计划和掌灯解析。禁止为了通过验收开放现有 Windows 技能。
6. **协议与边界回归**：正常 `ac_plan.v2`、格式/字段/工具越界、伪造授权状态、重复计划、Gateway 离线、超时/取消、重放及未知执行结果。计划经掌灯 Python 原解析器和用户确认；模型输出不能写入许可或事实。
7. **断网与资源回收**：全部必要包已由用户批准预置之后，在用户控制的断网状态重复单次测试；观察 OpenClaw、Node、WSL 与 LM Studio 的 RAM/VRAM，停止前台 Gateway 后重新测量。必须证明无外部 fallback、无残留 Gateway 服务/自启；不能因 WSL 缓存未归还就运行会影响其他 distro 的 `wsl --shutdown`。

### 失败/停止条件

- 目标机身份不符、Available RAM/空间不满足门禁、模型未加载或有效 context <16K、LM Studio API 依赖外部服务、WSL 主机连通必须开放 LAN 端口、出现工具目录非空或 Gateway 非 loopback。
- OpenClaw 输出工具请求并试图绕开掌灯 `ac_plan.v2`/原 Python 授权；协议解析失败、输出重复或结果不确定；多步历史丢失；断网时尝试公网请求；超时/取消后自动重试。
- RAM <2GiB、Qwen OOM/崩溃、GPU/系统节流明显、磁盘跌破 15GiB、进程停止后仍有未归属服务/启动项。停止测试，保持原有 G5 可用状态；不扩大到修 Issue #9。

## 7. 安装影响与完整回退设计

| 未来路线 | 可能新增/改变 | 回退设计（未来单独批准时执行；本批未执行） |
|---|---|---|
| 不装 OpenClaw | 无系统变化；继续使用 G5/AIC。 | 无需回退。 |
| Windows CLI | 可能安装/更新 Node、npm 全局包、PATH 项、用户配置/工作区；若误走 onboarding/service 会创建 Windows Scheduled Task 或登录启动项。 | 先 `openclaw uninstall --dry-run --all` 核对范围；停并卸载 Gateway service；再按实际安装者移除 OpenClaw npm 包。仅移除确认由本次安装新增的 PATH/启动项；共享 Node 不卸载；`--state/--workspace` 删除前先备份并逐项确认。核对原 G5 数据库和入口没有变更。 |
| Windows Hub | 安装器、开始菜单/快捷方式、更新机制、登录启动选项、app-owned `OpenClawGateway` WSL distro/Gateway。 | 关闭 Gateway 并用 Hub 自带卸载器卸载；确认无登录启动项、无 Gateway 任务；由官方清理路径移除 app-owned distro。删除 distro 会清空其中所有数据，先确认只含试验内容并备份。不得对共享/个人 distro 使用 `wsl --unregister`。 |
| 手动 WSL2 | 若未启用则需安装 WSL/发行版、下载 Linux 包和 Node/OpenClaw；可能修改 `.wslconfig` 网络/资源设置；WSL 虚拟盘动态增长。 | 停止前台 Gateway；用 OpenClaw 卸载 dry-run 核对并移除 Gateway 状态/包；恢复 `.wslconfig` 原内容；确认该 distro 专用于本试验并备份后才可 `wsl --unregister <专用发行版>`。绝不删除其他 distro、共享 Node、G5 或用户模型；复查 Windows 登录项、计划任务、监听端口和原 AI Core。 |

OpenClaw 官方 uninstall 提供 `openclaw uninstall --dry-run --all`、service/state/workspace/app 范围选择和 npm 安装者对应的移除方式。回退时不得直接删除共享 Node/共享 PATH 或不明 WSL 数据；备份和目标核验必须先于删除。

## 8. 本批交付与结论

- 在独立分支新增本报告和只读 PowerShell 诊断脚本；不改应用代码、不动 Issue #9、不修改 PR #8、不合并 `main`。
- 报告没有将本次 Codex 运行环境的即时系统/模型数据写进 PR；用户可在目标电脑本地运行脚本并自主决定是否分享汇总。
- 本地只读检查不能确认它就是 HP 光影精灵 6 Pro，硬件与模型状态仍需用户目标机确认；具体结果仅回报给用户，不自动上报。
- **决策：** 继续现有 G5 + AI Core；OpenClaw 本批 NO-GO。候选路线如果获批，优先手动、受限、按需 WSL2 Gateway；需要先验证资源门禁与 loopback 连通，并另行批准任何安装、`.wslconfig` 改动或推理。
