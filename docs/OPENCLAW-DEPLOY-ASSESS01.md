# 《掌灯》OPENCLAW-DEPLOY-ASSESS01 审查报告

**审查日期：** 2026-10-30（定点文档校正）  
**审查范围：** Issue #10；只读源码审计、官方文档/发行版核对、诊断方案设计。未安装、启动或配置 OpenClaw、Node、WSL2；未发送模型推理请求。  
**主线基线：** `main` `7a2b3a65ca3356068c3436a48209ac055558ec97`。  
**结论：** 当前选择继续《掌灯》G5 + AI Core，不部署 OpenClaw。未来如另行批准，仅把 Windows 原生 CLI、Tauri + Bundled Bun、Windows Hub 和 WSL2 作为待测候选；没有目标机资源及安全实测，不能断言 WSL2 优于原生路线。WSL2 本身不是安全沙箱。本报告不构成部署授权。

## 1. PASS / FAIL / UNKNOWN 总表

| 项目 | 结论 | 证据与边界 |
|---|---|---|
| 现有 G5 本地模型通道 | **PASS（代码边界）** | 固定 `127.0.0.1`、用户显式触发、只发文本、拒绝工具调用响应；不会安装或启动外部模型服务。真实模型聊天为用户报告，非本批重测。 |
| AIC01–AIC04 的建议/授权/事实分离 | **PASS（代码审计）** | 模型输出只作为不可信建议；严格解析 `ac_plan.v1/v2`；计划与一次性用户批准分开；实际步骤在 Python 内复核。现有 AI Core 不把模型声称当作执行事实。 |
| OpenClaw 官方支持 LM Studio | **PASS（接口层）** | 有官方 LM Studio provider 文档，支持模型发现和 OpenAI-compatible / Anthropic-compatible 请求路径。接口文档不证明目标模型的真实响应兼容。 |
| LM Studio `127.0.0.1:1234` API 在目标机可达 | **UNKNOWN** | Issue 记录了本机接口地址及既往离线对话，但本批没有在目标机发起 TCP/HTTP 检查；普通聊天不证明 Gateway 所需 API 可达。 |
| Qwen3.5-4B 已加载及有效上下文 ≥16K | **UNKNOWN** | 目标机当前 loaded instance、实例 context 均无本批证据；目录最大 context 不能替代已加载实例配置。 |
| OpenClaw 与 Qwen 的单轮 completion | **UNKNOWN** | 本批未通过 OpenClaw 选择的实际 transport 发起真实 completion。 |
| Qwen 的工具调用协议往返 | **UNKNOWN** | 未验证结构化工具调用、参数、工具消息回放；一般离线聊天或 `trained_for_tool_use` 元数据不足以升级。 |
| OpenClaw 多轮 Agent 任务 | **UNKNOWN** | 未在目标机完成多轮计划/工具往返、取消、超时及重复调用检查。 |
| 目标电脑空闲 RAM、模型加载 RAM/VRAM、WSL/虚拟化、可用盘空间 | **UNKNOWN** | Issue 有硬件规格和普通聊天测速，但没有本批可确认属于目标机的加载中测量。请用附带只读脚本在目标电脑本地查看。 |
| Windows Hub 官方发行状态 | **PASS（版本页核对） / UNKNOWN（本机适配）** | 官方 Releases 页列出稳定 tag `v2026.9.8`；较新的 `v2026.10.5-alpha.4` 明确为预发布，Hub 与 Core/Gateway 版本配对、资源及本机行为仍未验证。 |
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

1. **OpenClaw 核心稳定版：** 本报告评估的稳定 tag `v2026.10.8` 于 2026-10-27 发布。Windows CLI 通过 PowerShell 安装器/npm 路径部署，不是独立 Windows CLI 安装包。该稳定 tag 的 `package.json` 引擎字段要求 `>=24.22.1 <25 || >=26.12.1`；如缺少运行时，安装流程可能补装 Node。Gateway 可被配置为计划任务/后台服务；本批没有执行安装或服务注册。
2. **Windows Hub：** 官方平台文档称 Hub 是推荐 Windows 桌面入口，支持 Windows 11、无需管理员安装，首次本地设置会创建 app-owned WSL Gateway。Hub 提供托盘、自动更新、Windows node 能力（包括受控 `system.run`）、Local MCP 模式和登录启动选项。Hub 与 CLI/Gateway 独立发布；截至本次核对，稳定版为 `v2026.9.8`，较新的 `v2026.10.5-alpha.4` 属预发布。官方 setup 要求校验 SHA-256 并称安装器已签名；本批未下载或独立验签。
3. **Hub 版本组合：** Hub 与 CLI/Gateway 独立发布。官方文档说明 regular stable releases 可镜像一份经过验证的 Hub build，而 standalone Hub 可独立更新；两者可能不同步。版本独立并不代表不兼容，但目标组合及其升级通道未实测，未来评估时应只使用官方稳定配对，不手工混装 alpha Gateway。
4. **Node 版本分层：** OpenClaw 当前通用兼容文档列出的运行底线为 Node `24.16.0+ <25` 或 `26.1.0+`，并要求通过实际 `node:sqlite` 能力检查；Node `24.22.1+` / `26.12.1+` 是官方强烈推荐的安全补丁版本，通用文档说明兼容的旧版本通过检查时仍可能被接受。但本次评估的具体稳定 tag `v2026.10.8` 在其官方 `package.json` 中把最低引擎收紧为 `>=24.22.1 <25 || >=26.12.1`，所以这两个补丁线也是该版本的实际兼容要求。掌灯项目准入门槛拟定为至少该版本的补丁线，并通过 SQLite 检查；这是项目门槛，不能替代上游版本字段。本批只核对、不补装或覆盖共享 Node。
5. **OpenClaw × LM Studio：** 官方 provider 文档说明会查询 `/api/v1/models`；只有 LM Studio 报告具备工具训练且有效上下文至少 16K 的 LLM 才会被自动提供。已加载实例的 context 优先于目录最大 context；首次配置还会通过所选 transport 做真实 completion。LM Studio key 使用 `author/model-name` 格式，OpenClaw 引用形如 `lmstudio/<key>`。OpenClaw 当前 LM Studio provider 的默认聊天使用 LM Studio Anthropic-compatible Messages API（要求 `/v1/messages`），即使模型配置标为 `api: "openai-completions"`；结构化输出可切到 Chat Completions，显式选择其他 transport 也会保留。LM Studio 的 `/v1` OpenAI-compatible 接口和 `/api/v1/models` 目录可访问，不足以证明 `/v1/messages`、Qwen 原生工具调用或多轮回放兼容，须测实际请求路径。
6. **Qwen3.5-4B：** LM Studio 模型目录标注原生 262,144 context；这只是模型目录信息，不是目标实例实际配置，也不是 16GB Windows 下 262K 可用或不额外占用资源的保证。LM Studio 的通用工具调用文档展示了兼容 OpenAI 格式的 `tool_calls` 示例，但未证明目标机的 Qwen3.5-4B GGUF 构建经 OpenClaw 完成多轮工具结果回放。模型版本、量化、已加载上下文和运行时协议均需实测。
7. **资源底线：** OpenClaw 官方安装文档没有给出此种 Windows + LM Studio + 4B 模型组合的固定最低 RAM、VRAM、CPU 核数或磁盘余量；Hub、Gateway、Node 和 WSL2 的常驻/峰值占用均未对本机测量。OpenClaw Gateway 是编排层，不负责 Qwen 推理；本地 Qwen 的 RAM/VRAM 仍由 LM Studio 负责。任何固定占用数字都只能在目标机测量，不能从 CI 或普通对话测速外推。
8. **断网：** G5 用户报告的离线中文聊天证明其当次模型路径可离线回答，不证明服务从不联网转发。OpenClaw 安装、Hub 首次配套 WSL、WSL 发行版和 npm 包的获取需要先准备本地安装介质/网络。全部组件预置后“只连 `127.0.0.1:1234` 的运行能否完全断网”仍需另行验收；不能开启云端 fallback、消息渠道或更新检查来绕过离线要求。

### 3.1 模型证据等级（本批状态）

| 等级 | 要证明的事实 | 证据要求 | 本批状态 |
|---|---|---|---|
| M0 | API 可达 | 目标机固定 loopback TCP/HTTP 检查；HTTP GET `/api/v1/models` 仅证明目录 API 可访问。 | **UNKNOWN**：未在目标机测量。 |
| M1 | 模型被发现 | 返回精确模型 key 与工具训练元数据；这仍只证明模型目录可见。 | **UNKNOWN**：未读取目标机模型目录。 |
| M2 | 模型已加载且上下文有效 | 至少一个 loaded instance；读取该实例 `context_length`。缺少实例或上下文为 **UNKNOWN**，明确没有实例为 **NO**；小于 16K 不满足 provider 初筛。 | **UNKNOWN**。 |
| M3 | 单次真实 completion | 由目标 OpenClaw 版本使用实际配置 transport 对目标模型完成无敏感文本请求，并确认无云端 fallback。 | **UNKNOWN**：本批没有推理。 |
| M4 | 工具调用协议兼容 | 受控无副作用工具的结构化调用、参数解析、工具结果回放均成功；模型要求调用不代表工具已运行或获授权。 | **UNKNOWN**：本批没有工具请求。 |
| M5 | 多轮 Agent 成功 | 目标机真实 OpenClaw 多轮任务完成预期回合；上下文/工具消息往返、取消、超时、去重、资源回收和禁用工具边界均通过实测。 | **UNKNOWN**：本批没有真实 OpenClaw/Gateway/Agent 测试。 |

任何关键字段缺失都保持 **UNKNOWN**，不因前一级通过而自动升级。`LoadedInstanceCount=0` 时模型就绪为 **NO**；计数或有效上下文无法读取时为 **UNKNOWN**。预检脚本中的 API / model metadata 字段不构成 `ModelReady=PASS`。模型输出始终只是建议；授权事实来自掌灯原确认与 Python 权限服务，执行事实来自服务回报和校验，不能来自模型自述或 Gateway 日志。

官方参考：

- [OpenClaw Windows 平台说明](https://docs.openclaw.ai/platforms/windows)
- [OpenClaw 安装与系统要求](https://docs.openclaw.ai/install)
- [OpenClaw Node 兼容性与安全补丁](https://docs.openclaw.ai/install/node-compatibility)
- [OpenClaw LM Studio provider](https://docs.openclaw.ai/providers/lmstudio)
- [OpenClaw Gateway 工具策略](https://docs.openclaw.ai/gateway/config-tools/tool-policy)
- [OpenClaw 安全说明](https://docs.openclaw.ai/gateway/security)
- [OpenClaw 2026.10.8 稳定发行版与发布日期](https://github.com/openclaw/openclaw/releases/tag/v2026.10.8)
- [OpenClaw v2026.10.8 官方 Node 引擎字段](https://raw.githubusercontent.com/openclaw/openclaw/v2026.10.8/package.json)
- [Windows Hub 2026.9.8 稳定发行版](https://github.com/openclaw/openclaw-windows-node/releases/tag/v2026.9.8)
- [Windows Hub 官方发布页](https://github.com/openclaw/openclaw-windows-node/releases)
- [Windows Hub 官方安装与 SHA-256 校验说明](https://github.com/openclaw/openclaw-windows-node/blob/main/docs/SETUP.md)
- [LM Studio Qwen3.5-4B 模型目录](https://lmstudio.ai/models/qwen/qwen3.5-4b)
- [LM Studio 工具调用 API 说明](https://lmstudio.ai/docs/developer/openai-compat/tools)
- [Microsoft WSL 资源与默认全局上限、发行版设置](https://learn.microsoft.com/windows/wsl/wsl-config)
- [Microsoft WSL 文件权限与 DrvFS](https://learn.microsoft.com/en-us/windows/wsl/file-permissions)
- [Microsoft WSL 企业指南：Windows 文件访问沿用启动 WSL 的 Windows 用户权限](https://learn.microsoft.com/en-us/windows/wsl/enterprise)
- [Microsoft WSL FAQ：默认挂载 Windows 固定磁盘及 WSL 与 Windows 互操作](https://learn.microsoft.com/en-us/windows/wsl/faq)
- [Microsoft WSL Windows/Linux 互操作机制](https://learn.microsoft.com/en-us/windows/dev-environment/wsl-interop)
- [Microsoft WSL 网络模式](https://learn.microsoft.com/windows/wsl/networking)
- [OpenClaw Bun runtime 与桌面应用随包运行时](https://docs.openclaw.ai/install/bun)
- [OpenClaw Tauri 桌面端说明](https://docs.openclaw.ai/platforms/linux)
- [OpenClaw 卸载说明](https://docs.openclaw.ai/install/uninstall)

## 4. Windows 路线比较（现有方案与 OpenClaw 候选）

本机 CPU/GPU/RAM 型号来自目标机描述，不是本批实测。OpenClaw 候选路线的进程常驻、峰值内存、磁盘增长、停止后释放和离线行为均未在目标机测量；不能根据“WSL 更像 Linux”推断其必然比 Windows 原生更省资源或更安全。

| 路线 | 实际取舍 | 资源、隐私与安全边界 | 判定 |
|---|---|---|---|
| **A. 不安装 OpenClaw：G5 + AI Core** | 复用现有掌灯模型入口、`ac_plan.v2`、用户确认与 Python 权限服务；不新增 OpenClaw/Node/WSL Gateway。 | OpenClaw 新增占用为零；LM Studio/Qwen 本身仍占用既有资源。离线中文对话为用户既有报告；本批未重测联网行为或运行资源。 | **当前推荐 / PASS（既有代码边界）**；是本机当前唯一有现成掌灯授权链的路线。 |
| **B. Windows 原生 CLI + Gateway** | PowerShell/npm 路径；Gateway 与 LM Studio 在同一 Windows 环境，访问 loopback 最直接；可由获批的前台进程启动，免 WSL VM/VHD。 | 需要合适 Node；安装器可能补装运行时，初始化/服务命令可能注册计划任务。进程处于启动该程序的 Windows 用户权限边界；任何开出的工具能力直接触达宿主。Node/Gateway 常驻与峰值开销未测。 | **候选、未推荐部署**：接口路径简单，但需强制最小工具策略、避免服务/自启，并实测资源。 |
| **C. Tauri Windows 桌面端 + Bundled Bun 本机 Gateway** | 官方称 Windows 版为备用桌面方案；普通 OpenClaw releases 可提供 Tauri 安装器，在 Windows 本机通过随包管理的 Bun 建立 Gateway，也可连远端。可避免另装共享系统 Node。 | Bundled Bun 不等于沙箱；本地 Gateway 仍在 Windows 用户权限范围内。安装包签名/更新、托盘行为、Gateway 生命周期/是否有后台服务、峰值资源与退出后释放均需核对具体稳定包并在目标机实测；不能据此承诺轻量或完全离线。 | **优先列入未来对比测试，不是已选部署路线**；是否比原生 CLI 或 WSL2 适合 16GB 机为 **UNKNOWN**。 |
| **D. Windows Hub** | 官方推荐的 Windows 桌面入口；托盘/诊断；首次本地配置会建立 app-owned WSL Gateway；无需管理员安装。 | Hub 自动更新与登录启动可增加常驻行为；附带 Windows node、受控 `system.run` 与 Local MCP 能力，若开启会扩大宿主权限面。Hub 首次创建的 app-owned WSL distro 是否关闭 Windows 磁盘挂载与互操作未核实，不能默认视为沙箱。Hub 与 Gateway/Core 独立发版；须确认稳定配对。资源/联网/退出回收未知。 | **本批不部署 / 目标适配 UNKNOWN**；不能因为官方“推荐桌面入口”就视为权限最小或更适配此笔记本。 |
| **E. 手动 WSL2 Gateway** | 提供 Linux 兼容性，便于使用 Linux Gateway 运行时；可以按 distro 配置。 | 默认 `[automount] enabled=true`，Windows 固定磁盘通常自动挂载为 `/mnt/c` 等；默认 `[interop] enabled=true`、`appendWindowsPath=true`，可从 Linux 启动 Windows 程序并沿用启动 WSL 的 Windows 用户权限。专用 distro、默认 Linux 用户或无管理员身份都不会自动建立宿主安全沙箱。WSL2 默认内存上限为 Windows 总内存的 50%、swap 默认为 Windows 总内存的 25%（按最近 GB 向上取整）；16GB 机器对应的是允许上限和磁盘 swap 配置，不是已实测占用。NAT 下 WSL 访问 Windows 服务通常需 host IP；mirrored 网络允许 localhost 双向访问但需 Windows 11 22H2+ 配置和 WSL 重启。虚拟盘/Swap 会使用磁盘。如未来要收紧边界，须另行批准逐发行版设置 `[automount] enabled=false`、`[interop] enabled=false`、`appendWindowsPath=false`，并实测 Windows 磁盘未自动挂载、Windows 可执行程序无法从该 distro 启动及权限边界；即使通过也只是配置加固，不等于安全沙箱。 | **候选、未推荐为优于原生**：只有 Linux 兼容性理由；loopback、资源和安全隔离均须实测。需未来单独批准所有隔离/WSL 配置更改。 |

**路线建议：** 现在明确选择 A：继续掌灯 G5 + AI Core，OpenClaw 部署 NO-GO。未来若单独批准一次 OpenClaw 适配评估，先比较 C（Tauri + 随包 Bun）与 B（Windows 原生前台 Gateway）的宿主权限和资源，再把 E（WSL2）作为 Linux 兼容性选项；只有目标机测量能证明其资源与残余安全风险可接受时，才选具体路线。当前证据不足以给任何 OpenClaw 安装路线 GO。

## 5. 目标机只读检查与资源门禁

附带 `tools/assess_openclaw_readiness.ps1`。本轮只审计报告，不运行或修改该脚本。脚本设计为不要求管理员权限，不写文件、不扫描用户目录、不采集序列号/用户名/路径/命令行/凭据/聊天文本、不调用 `openclaw`，不安装组件、不改设置、不启动服务、不发推理请求。它只读取 Windows/CIM 指标、WSL/Node 可用状态；可选固定只读 `nvidia-smi` 查询；对 `127.0.0.1:1234/api/v1/models` 发 GET，只显示目标模型键和目录/loaded-instance 元数据。其输出只支持上述 M0–M2 部分证据；不得把 GET 成功、目录模型存在、tool-training 标记或 `ExpectedModelFound=true` 汇总成模型就绪 PASS。目标机未运行该脚本，所有目标资源与模型状态仍为 UNKNOWN。

在目标机由用户本地查看（本批未执行）：

1. 先核对机型、Windows 11、CPU、物理内存和 GPU 名称；若与 issue 规格不符，停止并修订硬件基线。
2. 记录 LM Studio 未加载模型时的 Available RAM、C: 空闲空间、GPU VRAM 使用；手动在 LM Studio 加载现有 Qwen3.5-4B Q4_K_M 后，再运行一次同一只读检查。不要由脚本加载/卸载模型。
3. 检查 `/api/v1/models` 是否能在本机直连、工具训练标志和 loaded instance 的有效上下文；如果只有 catalog 最大 context、没有已加载实例 context，则有效 context 记 UNKNOWN。
4. 检查 WSL 是否已存在、发行版状态、Windows 虚拟化特性是否启用、Node 版本和本机端口 1234。命令不可读/权限不足一律记 UNKNOWN；不得为获取数据而提权或启用 Windows 功能。
5. 运行结果只显示在控制台，由用户自行决定是否分享摘要；脚本没有上传、日志、文件输出或自动上报功能。若 Windows 执行策略阻止脚本，不得修改执行策略；改为人工查看报告内相同只读项目。

### 将来经批准的试验资源限制（掌灯建议值，不是实机测量或上游保证）

以下是建议性防护门槛，不是目标电脑实测结果，不是 OpenClaw、Microsoft 或 LM Studio 的最低配置或安全保证；目标机是否达到仍全部 **UNKNOWN**。WSL2 的 `%UserProfile%\.wslconfig` 是全局设置，会影响该用户的所有 WSL2 发行版，不只专用 distro；任何改动须单独批准并记录原值。

- 仅在未来获批 WSL2 试验时，Gateway VM 上限建议 `memory=2GB`、`processors=2`、`swap=1GB`，不把模型放进 WSL；若限额后不稳定，停止，不自行放宽。
- Qwen 已加载后，建议启动 Gateway 前 Windows Available RAM 至少 4 GiB；运行中低于 2 GiB、G5 状态为 severe/unknown、明显节流或模型崩溃即停止。4/2 GiB 是项目风险线，不是厂商保证。
- 安装卷建议开始前至少保留 25 GiB；低于 15 GiB 停止。此为防动态 VHD/软件包挤占系统盘的项目保护线，不表示安装固定需要该容量。
- 初始模型与 Agent 评估只配 16K effective context。低于 16K 不进入 provider 试验；达到 16K 只满足文档所述的发现门槛，不代表复杂 Agent 足够。始终使用 loaded-instance context，不用 262K 目录最大值替代。
- Gateway 必须前台运行、单进程、loopback、无 Windows 节点/插件/MCP/渠道/消息/浏览器/文件/Shell/exec/计划任务/服务/登录自启。OpenClaw `tools.gatewayPolicy.allow: []` 只限制模型导向的底层工具目录；Gateway/Operator 控制接口仍须保留 loopback 和私有认证，不授予外部客户端。
- Gateway 的 CPU/RAM/VRAM 占用、退出后回收和离线运行能力目前均为 UNKNOWN。后续若另行获批，按单次 completion、无害工具往返、多轮任务分别记录峰值 RAM/VRAM、响应时间、错误与停止后回收；不根据 Gateway 是编排层就推断占用为零。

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
| Tauri + Bundled Bun | 可能安装桌面程序、随包 Bun、Gateway/应用状态或启动项；是否创建 Windows Gateway 服务及关闭窗口后的生命周期以该具体版本文档和实测为准。 | 使用该版本官方卸载流程；先关闭 Tauri/Gateway 并核对服务、任务、启动项、端口及 app-owned 状态目录，只移除明确由本次试验新增且已备份的内容。保留用户模型、G5 数据和共享 Node；逐项确认后再删除 app-owned 临时状态。 |
| 手动 WSL2 | 若未启用则需安装 WSL/发行版、下载 Linux 包和 OpenClaw；资源 `.wslconfig` 是全局 WSL2 设置，`/etc/wsl.conf` 则按发行版设置；WSL 虚拟盘动态增长。 | 停止 Gateway；用对应卸载流程核对并移除试验包/状态；恢复 `.wslconfig` 原内容并复查其他 distro 资源；确认 distro 专用于本试验、已备份后才可移除。绝不删除其他 distro、共享 Node、G5 或用户模型；复查 Windows 登录项、计划任务、监听端口和原 AI Core。 |

OpenClaw 官方 uninstall 提供 `openclaw uninstall --dry-run --all`、service/state/workspace/app 范围选择和 npm 安装者对应的移除方式。回退时不得直接删除共享 Node/共享 PATH 或不明 WSL 数据；备份和目标核验必须先于删除。

## 8. 本批交付与结论

- 在既有独立分支修订本报告；本轮没有修改预检脚本、应用代码、Issue #9 或 PR #8，也没有合并 `main`。
- 报告没有将本次 Codex 运行环境的即时系统/模型数据写进 PR；用户可在目标电脑本地运行脚本并自主决定是否分享汇总。
- 附带只读预检尚未在目标机运行；HP 光影精灵 6 Pro 的资源状态及 API、loaded model、context、工具调用和 Agent 指标均为 UNKNOWN。结果由用户本地查看，不自动上报。
- **决策：** 继续现有 G5 + AI Core；OpenClaw 本批 **NO-GO**。没有目标机资源、Gateway 生命周期或安全隔离实测，故不指定 WSL2 为优胜路线。以后若另行批准，先比较 Tauri + Bundled Bun 和 Windows 原生前台方案，再以 WSL2 作为 Linux 兼容路线比较；所有安装、`.wslconfig` / `/etc/wsl.conf` 改动及模型推理均须单独授权。
