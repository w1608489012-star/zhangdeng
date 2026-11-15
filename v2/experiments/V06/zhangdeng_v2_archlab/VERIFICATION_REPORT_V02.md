# 《掌灯》V2 三架构技术验证 V02 · 可复现证据报告

**时间：** 2026-11-09（本轮）  
**性质：** 独立技术样机补强；非正式V2，不构成Windows真机UAT或产品技术栈冻结。  
**隔离：** 仅修改上一轮ZIP解压得到的**独立样机副本**；没有访问或改动V1仓库、GitHub分支/PR、V1数据库、真实文件和应用启动状态。

## 一、实际查出的两个Tauri前端状态错误

1. 前端每次整页重绘把搜索框的内容恢复为默认“报告”。这与Qt/WinUI的输入保留行为不同，会让同场景对照失真。
2. 初次搜索时，UI显示的默认“报告”未写进模型，导致看似输入了关键词，实际第一次搜索可能是空查询。修正为由UI实际可见输入进入模型，并保持空字符串和无匹配状态，页面切换不再擅自填回默认值。

两问题均通过新增浏览器回归步骤复测：无匹配→禁止预览与确认；清空→仍为空；切页→仍为空；重新搜索“报告”→恢复正确结果。这是Chromium前端模拟测试，不是原生Tauri。

## 二、统一测试合同与执行结果

| 项目 | 本轮结果 | 证据解释 |
|---|---|---|
| Python老用例与结构检查 | **15项原有检查仍通过** | 只覆盖模拟逻辑与源码结构 |
| Python新增回归 | **3项测试方法通过** | 其中一个方法内含13个独立subTest场景 |
| Python共同合同 | **13/13 PASS** | 纯内存状态，不做磁盘写入 |
| TypeScript共同合同 | **13/13 PASS** | TypeScript转译成JS后由Node执行；不运行Rust/Tauri |
| Python/TypeScript状态快照对比 | **13/13完全一致** | 比较JSON语义；另有共同预期字段断言 |
| TypeScript前端类型检查（测试桩） | **PASS** | 用最小Tauri API类型桩，不等于真实npm依赖类型检查 |
| Tauri浏览器前端回归 | **PASS** | Chromium `page.set_content`，不是Tauri WebView2 |
| C#纯合同测试 | **NOT RUN** | 已提供.NET 10控制台入口，当前环境无dotnet |
| WinUI GUI XAML编译/运行 | **NOT RUN** | 仅静态XML/事件名检查，Linux无法验证 |
| Qt/QML GUI原生加载 | **NOT RUN** | 无PySide6/Qt图形环境 |
| Tauri Rust原生构建与GUI | **NOT RUN** | 无Cargo/Rust/WebView2目标环境 |
| Windows 11 DPI、双屏、启动、内存、帧率 | **NOT RUN** | 尚无目标设备数据 |
| 真实文件操作、数据迁移、取消持久化审计 | **NOT RUN** | 当前仍是合成演示，无真实执行器 |

**不把13个场景×2语言说成“26个独立功能已经实现”。** 它们验证的是同一合同在两种模型下的结果一致性。

## 三、共同合同包含什么

`common/contract_cases.json`：C01干净预览；C02未保存草稿预览；C03保存后预览；C04拒绝空名称；C05单文件查询；C06无匹配禁止确认；C07防重复提交；C08新搜索作废旧计划；C09重新预览清除旧确认；C10设置重置不触及业务；C11取消未知不得自动重试；C12多文件顺序一致；C13去首尾空格后的保存语义。

状态快照字段：saved、draft、dirty、version、query、results、plan、confirmed、theme、density、status、result。Python与TypeScript均可复算；C#控制台待Windows环境做第三方验证。

## 四、后续必须补全的真机证据

- Windows 11/.NET 10/Windows App SDK：纯C#合同Runner构建并得到JSON，与另两种模型进行语义对比；WinUI 3项目独立编译、打开真实XAML窗口、执行四页面任务。
- Windows 11/PySide6/Qt Quick：真实QML引擎加载；缩放、键盘、弹窗、减少动态效果、不同刷新率和DPI验证。
- Windows 11/Tauri 2/Rust/TS：真实Rust命令、WebView2窗口、Capability权限、打包启动与离线安装验证。当前浏览器检查不能替代。
- 真实文件执行器必须作为**另行批准的单独试验**，只在隔离临时目录进行，定义授权根与不覆盖、冲突、逐项核验、取消和Unknown语义；不应修改任何用户正式数据。
- V1 schema v12迁移仅使用经过身份确认的只读副本，失败即回退，严禁连接用户唯一原库。
- 性能与发布：同一台Windows 11目标机、同一演示任务，至少5次冷/热启动、CPU/内存、输入到响应、窗口缩放/Present、离线构建/安装、第三方许可清单。

## 五、Go/No-Go状态（截至本轮）

**研究阶段可继续；技术栈裁决仍然NO-GO。** 没有任何候选在Windows 11上跑完真实GUI、文件安全、数据迁移和离线部署门槛。Qt/PySide6仍只具有“优先验证”的顺序，不是技术获胜；WinUI/WPF/Tauri等没有因缺SDK而被判定技术失败。

参考执行：`WINDOWS_UAT.md`；自动预检：`tools/windows_archlab_preflight.ps1`（默认只读）；模型合同：`tools/run_python_contract.py`、`tools/run_typescript_contract.cjs`、`winui3_net10/ContractRunner/`。
