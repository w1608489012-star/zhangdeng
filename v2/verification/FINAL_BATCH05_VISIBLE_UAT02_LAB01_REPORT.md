# FINAL-BATCH05-VISIBLE-UAT02-LAB01 实验补验报告

- 阶段：FINAL-BATCH05-VISIBLE-UAT02-LAB01
- 时区：Asia/Shanghai (UTC+8)
- 总控裁决继承：接受 CLOSURE 成果，总体保持 **PARTIAL**
- 本轮不修改产品源码，不推送，不合并，不发布，不启动 Batch 06
- 不宣布关闭 Batch 04/05，不宣布整批最终 PASS
- 五个 static_only 范围与 FILE-CORE03 仍锁定
- 附加核查 t1018u（快捷键管理中心）见 `FINAL_BATCH05_VISIBLE_UAT02_LAB01_SHORTCUT_AUDIT.md`，**不计入 76 项矩阵**

## 1. 开工基线核验

工作树：`D:\codex\zhangdeng-final-batch03`  
分支：`v2-final-batch05`  
本机 Git：`E:\Git\cmd\git.exe`  
机器：`85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`

| 锚点 | Commit | Tree | Parent |
|---|---|---|---|
| 开工时当前 HEAD | `7e850cbd004c6c8e47a5ef86121c3cc7767a9111` | `c69052977211b2d2cccd03a6cbaf6fa898eb9adf` | `809c455beb18ace173b0717a12a5dbcffcfaacae` |
| CLOSURE 补验归档 | `809c455beb18ace173b0717a12a5dbcffcfaacae` | `0065b1e104fc189194c791cbc498f6dcf0afd5e5` | `57e099b9a400e0934f3d4957d485c56f5e030d6a` |
| 产品源码锚点 | `15106f881a3452e6116258b9f405c562fa689402` | `6feeeb0f1bfbbcd10ad03c748747f14652155190` | `5072463f4b928695b347ae2bb05655008dfe2281` |

核验结果：

- 开工时工作树干净。
- `v2/app` 相对产品源码锚点无差异；本轮全程未改产品源码。
- 原 BLOCKED 正式报告 `v2/verification/FINAL_BATCH05_VISIBLE_UAT02_REPORT.md` SHA-256 仍为 `bd81791625dc9faf88323d1cf6a419c0800e48c53e33c49336e4a88dd6579dfa`（未覆盖）。
- CLOSURE 正式报告 SHA-256 仍为 `3231ccc8793822b25d2d87fe6b962f63bc66c0d06ba60ef043e9ba913f2999b7`（未覆盖）。
- RESUME 正式报告亦未覆盖。

继承唯一 76 项矩阵（CLOSURE）：PASS 56 / NOT_RUN 20 / FAIL 0 / BLOCKED 0。本轮在该矩阵上滚动，不另起一套。

## 2. 启动参数与 lab 互斥核验

正式入口（每组仅追加一个已批准 lab 开关，且必须同时使用隔离库）：

```
D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650 <lab-flag>
```

`v2/app/main.py` 互斥结论（只读核验，未改源码）：

- `--dev-device-lab` / `--dev-app-lab` / `--dev-window-lab` / `--dev-skill-lab` 与其他 exclusive lab 互斥。
- `--dev-file-lab` 排除 `--dev-plan-lab`，且要求 isolated-db。
- `--dev-knowledge-lab` 要求 isolated-db；若与其他 exclusive lab 同时开启会被拒绝（除非未授权的 persistent user-app 组合）。
- 不授权 `--dev-personal-skill-lab`、`--dev-app-execution-lab`、`--dev-window-management`、persistent / user-app 组合。

因此六组均按**独立官方会话**运行：一窗、一 flag、`--dev-isolated-db`，WM_CLOSE 结束并确认 TEMP 释放后再开下一组。隔离根均在 `C:\Users\16084\agent-tools\batch05-visible-uat02-lab01\runtime-<group>-<stamp>\`，未放入 `D:\codex` 或真实 LOCALAPPDATA。

官方窗口物理矩形实测：`1143×860`（逻辑 `900×650` + 标题栏/边框，约 125% DPI）。Automation 使用已验证隔离 venv `C:\Users\16084\agent-tools\batch05-poc01-venv\`（pywinauto 0.6.9）。结束用 WM_CLOSE，不用 kill，不开第二扇掌灯窗口。

方法边界：

- 设备分节 Tab 的 UIA Invoke 会返回 ok，但 StackLayout **不会切换**，截图 SHA 不变。本轮对可见 Tab / 新建按钮改用真实鼠标 SendInput。
- 目录 `featureAction_*` 即使按钮在折页下，UIA Invoke 仍可打开对应页面。
- 页面打开、预览成功、业务执行、业务合同验收四者不互相替代。本轮授权是隔离数据、只读检查、预览及必要合成记录，**不是业务执行验收**。

## 3. 分组会话与生命周期

| 组 | lab flag | 代表会话（Asia/Shanghai） | HWND | 子进程/启动器退出码 | TEMP 释放 |
|---|---|---|---|---|---|
| device（第一轮，仅 UIA，表面未切换） | `--dev-device-lab` | 启动 12:57:57 / 关闭 13:04:27 | 657564 | 0 / 0 | 是 |
| device（补跑，真实鼠标） | `--dev-device-lab` | 启动 13:06:28 / 关闭 13:07:09 | 1771656 | 0 / 0 | 是 |
| file（主会话 + 折页滚动补验） | `--dev-file-lab` | 主 13:08:19–13:08:37；补 13:13:10–13:13:28 | 2230102 / 1312966 | 均为 0 / 0 | 是 |
| window | `--dev-window-lab` | 13:09:01–13:09:10 | 592178 | 0 / 0 | 是 |
| app（主会话 + 深滚动补验） | `--dev-app-lab` | 主 13:09:40–13:09:51；补 13:13:34–13:13:44；深滚 13:15:45–关闭同期 | 3344738 / 3737418 / 2427382 | 均为 0 / 0 | 是 |
| knowledge | `--dev-knowledge-lab` | 13:10:24–13:10:34 | 1181888 | 0 / 0 | 是 |
| skill（主会话 + 编辑器补验） | `--dev-skill-lab` | 主 13:11:00–13:11:17；编辑器 13:15:28–关闭同期 | 3606376 / 1116466 | 均为 0 / 0 | 是 |

所有会话结束后枚举确认：无残留掌灯窗口。隔离 TEMP 在关闭后释放（不删除历史 runtime 目录中的日志/RUNNING.json）。未安装新 GUI 工具，未改显示/DPI/安全设置。

## 4. 76 项矩阵滚动结果

滚动后计数：

| 类别 | PASS | NOT_RUN | FAIL | BLOCKED | 合计 |
|---|---:|---:|---:|---:|---:|
| 页面 | 26 | 0 | 0 | 0 | 26 |
| 入口 | 41 | 2 | 0 | 0 | 43 |
| N 项 | 2 | 5 | 0 | 0 | 7 |
| **合计** | **69** | **7** | **0** | **0** | **76** |

本轮 15 项中，**新标 PASS（均为打开/查看或只读自检/预览表面，不是业务合同验收）**：

| ID | 判定 | 证据要点 |
|---|---|---|
| page-10 / ui-14 | 打开/查看 | 真实鼠标点「历史趋势」后截图与监测页 SHA 不同；可见「历史趋势」面板、0 条采样、CPU 使用率「暂无有效数据」。未点「开始监测」。`evidence/device/01-trends.png` |
| page-11 / ui-15 | 打开/查看 + 只读自检 | 「本地自检与报告」分节独立可见；「开始自检」已完成，结果列表与「健康报告预览已就绪」可见。未确认保存诊断包/报告。`evidence/device/02-selfcheck.png` |
| page-12 / ui-17 | 打开/查看 | 「故障与健康记录」分节独立可见，含新增人工观察表单与只读说明。`evidence/device/03-health-panel.png` |
| ui-10 | 打开/查看（预览表面；未生成预览） | 折页滚动后可见「文件整理与重命名规则」「生成重命名预览 / 取消并核验」，已选择 0 项。未执行真实重命名。FILE-CORE03 仍 LOCKED。`evidence/file/11-rename-preview-scrolled.png` |
| ui-11 | 打开/查看（历史表面，无条目详情） | 同页下可见「本次临时会话的文件历史」「刷新历史」；本轮无历史条目。`evidence/file/13-task-details-scrolled.png` |
| ui-19 | 打开/查看 | 「工作空间运行视图」可见合成工作空间 A/B 及合成窗口实例。生成切换预览后未确认切换，未操作真实桌面。`evidence/window/01-workspace-view.png` |
| ui-23 | 打开/查看（空记录） | 深滚动后可见「本应用的相关授权历史」「启动预览任务历史」（均空）。未见启动确认，未点「生成启动前预览」。`evidence/app/20-history-scrolled.png` |
| page-17 / ui-25 | 打开/查看 | 真实鼠标点「本地资料索引」后出现「本地文本索引」面板、隐私说明、固定实验目录「研究资料」。未授权真实私人目录，未建索引，未录入真实私人信息。`evidence/knowledge/01-index-panel.png` |
| ui-26 | 打开/查看后取消 | 真实鼠标点「新建技能卡」，对话框「新建个人技能卡」出现（工作空间型、名称/说明、取消/保存）。随后取消，未保存，未执行技能。`evidence/skill/21-editor-open.png` |

**仍 NOT_RUN：**

| ID | 原因 |
|---|---|
| ui-16 | 健康问题确认对话框未出现。健康记录表面为空，本轮未保存人工观察，故无确认按钮可点。不把健康分节打开写成确认对话框 PASS。 |
| ui-27 | 技能页可见「查看调用预览」，但选中合成技能卡处于「停用」，按钮 UIA enabled=false。本轮未点击「启用」，以免把启停当成预览验收；未确认执行。 |
| n-01 / n-02 / n-04 / n-05 / n-06 | 视觉责任等待总控审核，**不自行标 PASS**。独立视觉证据包已整理，见 VISUAL_PACK。 |

本轮无新 FAIL、无 BLOCKED。

## 5. 视觉证据包

独立整理于 `v2/verification/final-batch05-visible-uat02-lab01-evidence/visual/`（优先复用 RESUME/CLOSURE 已有 PNG，不重复 N-03、N-07 与口袋滚动可达性验收）。

五项视觉责任在矩阵中保持 NOT_RUN，等待总控裁决。详见 `FINAL_BATCH05_VISIBLE_UAT02_LAB01_VISUAL_PACK.md`。

## 6. 缺陷与运行期错误

继续继承 D-UAT02-01 至 D-UAT02-08。关闭期 TypeError（App.qml / 各页在 WM_CLOSE 后出现的 `... of null`）单独记录，不与运行期错误混为一谈。

本轮新观察到的**运行期**问题（未改源码）：

- `DeviceTrendsPanel.qml:399` TypeError：`cutoffUtc` of undefined；以及 93/101 行 Unable to assign undefined。趋势页仍可打开，空数据说明可见。
- `DeviceSelfCheckPanel.qml:73/79` TypeError：`join` on `QVariant(PySide::PyObjectWrapper, …)`。自检仍能完成并显示结果。
- `DeviceLivePanel.qml:130` Unable to assign undefined to QString。
- `WindowSwitchPage.qml:150` ReferenceError：`index is not defined`（影响 `runtimeWorkspace_` AutomationId），以及 337/338 行 Unable to assign undefined。工作空间运行视图在截图中仍可见。

既有关闭期 TypeError 仍会出现，不影响本轮已取证的打开/查看结论。第一轮误对「选择位置并创建诊断包…」发起过点击，事后截图与状态均为「尚未生成诊断包」，隔离目录中无诊断包文件；后续未再点击保存类对话框。

## 7. 未完成责任

见 `FINAL_BATCH05_VISIBLE_UAT02_LAB01_UNFINISHED.md`。主要包括：ui-16、ui-27、五项视觉待审，以及本轮明确未做的业务执行验收。

## 8. 边界声明

- 未修改产品源码；产品源码仍停在 `15106f881a3452e6116258b9f405c562fa689402`。
- 未推送、未开 PR、未合并 main、未发布、未启动 Batch 06。
- 未宣布关闭 Batch 04/05，未宣布整批最终 PASS。总体保持 PARTIAL。
- 未扩大 lab 授权；未启用 persistent / user-app / personal-skill 组合。
- 五个 static_only（`v2_full`、`knowledge`、`app_security`、`v1_safe`、`v09_safe`）仍锁定。
- FILE-CORE03 仍 LOCKED：无真实重命名，无指向真实个人目录的选择器操作。
- 未做真实应用启动、技能执行、真实窗口切换、持续监测、真实私人资料访问。
- 不删除历史残留。
- 附加快捷键核查只读现有实现，未改源码，未纳入 76 项矩阵，未为此重跑验收或另开干扰性窗口。
