# FINAL-BATCH05-PHASE02-DEF11 施工与定向验证报告

状态：**IMPLEMENTED / REVIEW PENDING**。本报告不关闭 DEF-11，不代表 DEF-08、DEF-09、DEF-10 或 Batch 05 通过。

## 1. 责任与施工范围

DEF-11 为原路线图中的 P2 CLI 启动参数缺陷。原始责任行及来源身份见 [DEF11_SOURCE_CONTRACT.md](DEF11_SOURCE_CONTRACT.md)。本次仅修改 `v2/app/main.py` 的启动模式选择：移除“窗口尺寸已设置”即视为请求开发/实验模式的附加判定。未修改窗口参数解析、窗口调整调用、实验模式字段、Bridge、数据库、权限或业务逻辑。

## 2. Git 身份

| 项目 | 身份 |
|---|---|
| 分支 | `v2-final-batch05-layout-redesign-implement01` |
| 施工前 HEAD | `47734cd5ca8cd8ec450af5ed5d402712563eaab7` |
| 施工前 Tree / Parent / App Tree | `1b928b3d9a7f3db6f862674ac12a86578e986ad4` / `2c1b714415dd2c9db85e165990e2e55c6da12f07` / `de66db177856e662508e07dd3b1ed56c48e592e2` |
| DEF-11 产品源码提交 | `ff1a08c13ad13d33563a3ec2c11375074c077a72` |
| 产品提交 Tree / Parent / App Tree | `ef1960ee0e6a512d26fca83ce8304f69c2a3cb81` / `47734cd5ca8cd8ec450af5ed5d402712563eaab7` / `2ada96a0ff3aba0b93b924641853ef3e85f0dbe4` |
| 产品变更文件 | 仅 `v2/app/main.py`；1 行删除，0 行业务代码新增 |

施工前确认 Product Commit `f583045f0fdcb8f3d85bebf6d7ee7dd3cc908eab`、Tree `9188eee6886c4da102893d78c9cebfd877e2de02`、Parent `f6a3af94ec429458d648553a6d43b79f579fc3a1` 之后的档案提交未改变 `v2/app`：`git diff --exit-code f583045... 47734... -- v2/app` 通过，App Tree 一致。DEF-09/10 ZIP 与 Bundle 完整性核验结果见 [DEF09_DEF10_ARCHIVE_VERIFICATION.md](DEF09_DEF10_ARCHIVE_VERIFICATION.md)。

## 3. 根因与最小修复

原实现将 `options.dev_window_size is not None` 并入 `requested_development`。因此单独指定尺寸会令 `product_mode=False`，而没有其他实验标志时 `resolve_session_mode()` 回落为 `demo`；与显式 `--demo-shell` 同用时还会错误触发冲突。窗口尺寸只负责后续 Qt 窗口 `resize()`，不应改变会话配置。

最小修复删除该附加判定。实际实验标志仍由 `_DEVELOPMENT_MODE_FIELDS` 决定。无实验标志且未显式请求 demo 时，保持默认 Product profile；窗口值原样保留供后续尺寸调整。`--demo-shell` 与实际开发/实验标志的冲突拒绝保持不变。

## 4. 定向 RED / GREEN 证据

可复现脚本：[def11_startup_profile_probe.py](def11_startup_profile_probe.py)。原始结果：[RED_baseline.json](RED_baseline.json)、[GREEN_candidate.json](GREEN_candidate.json)。脚本从指定 Git 源码及候选源码 AST 提取并执行生产版 `apply_startup_profile`、`resolve_session_mode` 和 `parse_window_size` 定义；不导入 Qt，不调用 `main()`，不启动产品，不打开数据库。

| 场景 | 修正前（`47734...`） | 修正后（`ff1a...`） | 结果 |
|---|---|---|---|
| 默认启动 | `product_mode=True`, `product` | `product_mode=True`, `product` | 保持 |
| 仅 `--dev-window-size 1366x768` | `False`, `demo` | `True`, `product`；保留 `(1366, 768)` | RED → GREEN |
| `--dev-isolated-db --dev-window-size 900x650` | `False`, `isolated_workspace` | `False`, `isolated_workspace` | 保持 |
| `--dev-isolated-db --dev-file-lab --dev-window-size 900x650` | `False`, `isolated_filelab` | `False`, `isolated_filelab` | 保持 |
| 显式 `--demo-shell --dev-window-size 900x650` | 错误拒绝（`ValueError`） | `False`, `demo`；保留尺寸 | RED → GREEN |
| `--demo-shell` 与真实实验标志并用 | `ValueError` | `ValueError` | 安全冲突合同保持 |
| 尺寸解析 | 900×650、1366×768 接受；639×480 拒绝 | 同左 | 保持 |

基线结果五个合同场景中两个失败，正好命中 DEF-11；候选全部通过。候选 `main.py` 全文件 Python `compile()` 通过，`git diff --check` 通过。

**证据边界：** 这是执行生产函数定义的合成参数探针和源码语法验证，不是完整 `main.py` 启动、QML 离屏渲染、Windows 可见 GUI、真实鼠标键盘或用户档案验收。当前调用用 Python 3.12.4；该解释器未安装 PySide6，未尝试安装。没有连接真实产品数据库、个人资料或系统资源。Windows 原生产品验收保留待办。

## 5. 依赖与保护合同

- **DEF-08：** 本次不改安全目录枚举、文件搜索或重命名预览路径；DEF-08 仍 `PARTIAL`。仅窗口尺寸参数不增添文件、权限或执行能力。
- **DEF-09 / DEF-10：** 不改入口目录、页面路由、功能状态或服务桥接；两项继续 `IMPLEMENTED / REVIEW PENDING`。从 demo 回到默认 Product profile 是原无参数启动合同，风险操作仍由各自既有授权守卫负责。
- **DEF-12 至 DEF-15：** 未施工。没有发现阻断本项单行模式分类修复的依赖。
- V1 源码、43 个 UI ID、44 项业务评级、数据库 schema、正式测试、`test_scopes.json`、`approved_nodes.json`、`test_runner.py`、安全插件均未改变。
- 未启动正式应用，未访问真实私人资料，未执行目标程序、任务、自动化或工作流；未运行正式 pytest、EE01 或 static_only。

## 6. Pin 与批准范围影响

`main.py` 已在施工前就存在 Pin 失配：施工前实际 SHA-256 为 `249906deb2ca40c2c64b7f5c3c1585c1e24e1482c3b1a8ff9324b9fe067e073d`，23 个批准范围中的既有 Pin 均为 `7c6fc102660cf234be34432bd055e080b0975c0afd2c427026f498b7bea14289`。新候选 SHA-256 为 `4bbf10db40bf4973f939fad6582d668371754e59e5f2b1ccf21e4edca8043701`。

范围明细在 [DEF11_PIN_IMPACT.csv](DEF11_PIN_IMPACT.csv)：23 个批准范围、316 个节点引用；根据 `approved_nodes.json` 去重后是 **316 个唯一节点**，范围间无节点身份重叠。该文件及 runner catalog 锚点未更新，本轮未执行正式测试。基于 DEF-10 已归档累计账本的 25 范围 / 328 节点、51 源文件 / 207 条失配 Pin，本次 main.py 变更全部落在已登记的 23 范围和已登记文件内，累计数量不增加；这不是质量合格或测试通过结论。

## 7. 归档与待独立审查

产品源码提交已单独保存。证据脚本、结果、原始责任合同、Pin 影响表、报告及校验清单另作本地证据提交；最终 Git 身份及 Bundle / ZIP 校验见交付包的 `GIT_RECEIPT.md`。不推送、不合并、不发布。

提交给总控初审及后续集中独审的责任：

1. 复核这一行启动分类差异及 RED/GREEN 证据。
2. 复核 23 个 Pin 消费范围和既有累计账本的非重复计数。
3. 决定是否准入 DEF-12；本报告不申请或开始 DEF-12 施工。
4. 在独立 Windows 环境以临时用户目录验证单独窗口参数确实进入 Product profile，再确认显式实验与 demo 路径不变；不得将本次函数级探针当作原生验收。

DEF-11 当前仅为 **IMPLEMENTED / REVIEW PENDING**；DEF-08、DEF-09、DEF-10 和 Batch 05 均保持原状态。
