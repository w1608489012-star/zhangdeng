# FINAL-BATCH05-VISIBLE-UAT02-FINAL-CHECK 正式报告

时区：Asia/Shanghai (UTC+8)  
令牌：t1019u / pt1019u  
施工机器：`85b0a0b8-8416-4411-9a4e-ec7dcc9a0b47`（笔墨书香的电脑）。发令机器 `8eb7de2b-016f-4fa5-bc4a-011acb2c896e` 未触碰工作树或实验窗口。

**总体：PARTIAL。不是整批最终 PASS，不宣布 Batch 04/05 关闭，不启动 Batch 06。**

接受 LAB01 成果并在其唯一 76 项矩阵上滚动。未覆盖 LAB01 / CLOSURE / RESUME 正式报告，也未覆盖原 BLOCKED 档案 `v2/verification/FINAL_BATCH05_VISIBLE_UAT02_REPORT.md`。

## 1. 基线核验

| 项目 | 完整身份 |
|---|---|
| 工作树 | `D:\codex\zhangdeng-final-batch03` |
| 分支 | `v2-final-batch05`（本地，未推送） |
| 开工 HEAD | `7aa8c33e08d5e29f9cd33917e2d0b830521a5614`，tree `35c8bcfa7c32d2d92fa8be904960a38c9618d63c`，parent `c050cd6cef01297138fe5eca60bdb5f14f1e4933` |
| LAB01 归档 | `c050cd6cef01297138fe5eca60bdb5f14f1e4933`，tree `850118d9c7043d464f010c6bf57d72ed88eb8047`，parent `7e850cbd004c6c8e47a5ef86121c3cc7767a9111` |
| 产品源码锚点 | `15106f881a3452e6116258b9f405c562fa689402`，tree `6feeeb0f1bfbbcd10ad03c748747f14652155190`，parent `5072463f…` |
| 开工工作树 | CLEAN；`v2/app` 相对产品锚点无差异 |

受保护报告 SHA-256（本轮核验仍保持）：

- BLOCKED `FINAL_BATCH05_VISIBLE_UAT02_REPORT.md`：`bd81791625dc9faf88323d1cf6a419c0800e48c53e33c49336e4a88dd6579dfa`  
- CLOSURE：`3231ccc8793822b25d2d87fe6b962f63bc66c0d06ba60ef043e9ba913f2999b7`  
- LAB01：`3df46a00374904983acedf50bfa48bda3bd5943c088fd4baf5ef4710b2617780`

## 2. 76 项矩阵滚动结果

继承 LAB01：PASS 69 / NOT_RUN 7 / FAIL 0 / BLOCKED 0。  
本轮仅滚动 **ui-16、ui-27**。

| 计数 | 值 |
|---|---|
| PASS | **71** |
| NOT_RUN | **5**（n-01、n-02、n-04、n-05、n-06） |
| FAIL | 0 |
| BLOCKED | 0 |
| 总体 | PARTIAL |

- **ui-16 → PASS（对话框 / 内容 / 取消路径，不是诊断确认或设备修复合同）**。在独立 `--dev-device-lab` + `--dev-isolated-db` 中写入明确测试标记的合成观察，并按产品测试路径追加「待确认问题」笔记后，对话框标题为「确认这条问题？」，按钮为「暂不确认 / 确认问题」。已用真实鼠标点击「暂不确认」，对话框关闭，记录仍为「待观察」。未点击「确认问题」，未执行修复。证据：`final-batch05-visible-uat02-final-check-evidence/device/05-confirm-dialog.png`、`06-after-cancel.png`。  
- **ui-27 → PASS（预览 / 内容 / 取消路径，不是技能执行或生成配置合同）**。在独立 `--dev-skill-lab` + `--dev-isolated-db` 中启用既有「合成工作空间技能卡」。仅启用后「查看调用预览」仍禁用，因 `PersonalSkillsPage.qml` 在非 persistent 绑定时要求 `skillOutputName` 非空。在本轮隔离数据中填写测试名 `FINALCHECK SYNTHETIC WS` 后预览打开，标题「确认生成工作空间配置」，按钮「取消预览 / 确认生成配置」。已点击「取消预览」，未点击「确认生成配置」，未执行技能。证据：`…/skill/03-invocation-preview.png`、`04-after-cancel.png`。  
- **n-01 / n-02 / n-04 / n-05 / n-06 保持 NOT_RUN**，等待总控视觉裁决。快捷键缺口不进入本矩阵。

## 3. 独立 lab 会话

正式入口均为：  
`D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe -u -B v2\app\main.py --dev-isolated-db --dev-window-size 900x650`  
加上且仅加上一个已批准 lab。cwd：`D:\codex\zhangdeng-final-batch03`。隔离根均在 `C:\Users\16084\agent-tools\batch05-visible-uat02-final-check\runtime-*`，不在 `D:\codex` 或真实 LOCALAPPDATA。结束方式：WM_CLOSE。未并行第二扇窗口，未用 pythonw，未改显示/DPI/安全设置。

### 设备 lab（ui-16）

| 项 | 内容 |
|---|---|
| 启动参数 | 上述入口 + `--dev-device-lab` |
| 成功会话隔离 | `runtime-device-20261130T135050`（2026-11-30 13:50:55–13:51:59 Asia/Shanghai） |
| 临时状态 | 仅写入该隔离库：合成观察 + 「待确认问题」笔记。未触正式库。 |
| 退出码 | child 0，launcher 0 |
| TEMP | 已释放（`temp_released: true`，`temp_files: []`） |
| 先前尝试 | pass1（13:45:00–13:45:55）写出观察但「继续记录」折页下误存为「继续观察」，对话框未出；pass2（13:48:38–13:49:38）Unicode 输入未进框，保存按钮禁用。均已归档，退出码 0，TEMP 已释放。 |

### 技能 lab（ui-27）

| 项 | 内容 |
|---|---|
| 启动参数 | 上述入口 + `--dev-skill-lab` |
| 成功会话隔离 | `runtime-skill-20261130T140053`（启动 14:00:58；跑次 14:02:13–14:02:36 Asia/Shanghai） |
| 临时状态 | 仅该隔离库：启用既有合成卡，并填写测试用新工作空间名称以打开预览。未确认生成配置，未触正式库。 |
| 退出码 | child 0，launcher 0 |
| TEMP | 已释放 |
| 先前尝试 | pass1 目录 `featureAction_personal-skills` 未出现，停在「全部工具」；pass2 经 `nav_personal-skills` 启用卡片但预览仍禁用。均已归档，退出码 0，TEMP 已释放。 |

本轮 stderr 再次出现已登记的 D-UAT02-09–11（设备页）以及关闭期 App.qml / 页面 null 引用。无新的独立运行期缺陷号。未把关闭期 TypeError 与 09–11 混记。

## 4. 视觉 PNG 交付

实际 PNG 已放在 box（可供直接作为附件发送），并同步到 agent-tools 与 handoff。全部为复用字节，本轮**未补拍**，**不自行标 PASS**。

共用窗口身份（复用材料）：官方 `--dev-window-size 900x650`，实测外接矩形约 **1143×860** 物理像素，约 **125%** DPI；截图方法 `PrintWindow(PW_RENDERFULLCONTENT)`。Token：`textPlaceholder` 浅 `#566E7D` / 深 `#A9BDCD`；`controlHeight` 紧凑 32 / 标准 40；`navHeight` 紧凑 34 / 标准 40。控件矩形见原 RESUME/LAB01 会话 JSON 与各 PNG。

清单见第 4 节附表及 `/workspace/final-batch05-visible-uat02-final-check/visual-png/SHA256SUMS.txt`。

## 5. 缺陷交接

见 `FINAL_BATCH05_VISIBLE_UAT02_FINAL_CHECK_HANDOFF_DEFECTS.md`。汇总 D-UAT02-01 至 12，本轮不改源码。

## 6. 未完成

见 `FINAL_BATCH05_VISIBLE_UAT02_FINAL_CHECK_UNFINISHED.md`。五项视觉仍 NOT_RUN。快捷键缺口不施工。

## 7. 边界声明

- 未改产品源码，`v2/app` 仍停在 `15106f88…`。  
- 未推送、未开 PR、未合并 main、未发布。  
- 未启动 Batch 06，未宣布关闭 Batch 04/05，未宣布整批最终 PASS。  
- 未扩大实验权限；五个 static_only 与 FILE-CORE03 仍锁定。  
- 未删除历史残留（含 LAB01、本轮 device/skill pass1/pass2 归档）。  
- 快捷键管理中心缺口仅保留记录，暂不施工，未纳入 76 项矩阵。

## 附表：视觉 PNG 清单（box 绝对路径，可直接作附件）

| 责任 | 文件 | box 绝对路径 | SHA-256 | 是否补拍 | 说明 |
|---|---|---|---|---|---|
| N-01 | `n01-home-icons.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-01/n01-home-icons.png` | `68f34915be992d98ab89a9d8eba615e15e41a6fa2534f2398697850c286a6afe` | 否（复用） | N-01 浅色工作台状态/侧栏图标 |
| N-01 | `n01-home-baseline.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-01/n01-home-baseline.png` | `aff7accf30b60da8fcaa36acf27006ad4f3bccff93fc33446cfe205790fcf097` | 否（复用） | N-01 / N-05 浅色工作台基线（与 n05-home-baseline 同 SHA） |
| N-01 | `n01-settings-dark-icons.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-01/n01-settings-dark-icons.png` | `51a2f1a02b567646655f303a87dc9a9dccbefc8949622f5daae4fc2e15e1b902` | 否（复用） | N-01 深色主题侧栏/设置图标（与 n02-settings-dark、n06-settings-dark-standard 同 SHA） |
| N-02 | `n02-settings-light-standard.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-02/n02-settings-light-standard.png` | `3a7950c9d505364362ebbc2631f8c0f892ad749cac04c6067618c6d67df716e3` | 否（复用） | N-02 浅色真实输入框占位「搜索设置关键词」（与 n06 light-standard 同 SHA） |
| N-02 | `n02-settings-dark.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-02/n02-settings-dark.png` | `51a2f1a02b567646655f303a87dc9a9dccbefc8949622f5daae4fc2e15e1b902` | 否（复用） | N-02 深色真实输入框占位「搜索设置关键词」 |
| N-04 | `n04-restore-settings-dialog.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-04/n04-restore-settings-dialog.png` | `1cd428ec534a598ed1fa2d077de91cd6bbe7a7a43abf9fe9039e812f77b924d8` | 否（复用） | N-04 恢复默认界面设置弹窗 |
| N-04 | `n04-add-favorite-dialog.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-04/n04-add-favorite-dialog.png` | `79d08b34339f22bd2babb235f54731495967c07ea32d6d5de5c53e22818139f4` | 否（复用） | N-04 添加常用入口弹窗 |
| N-05 | `n05-home-baseline.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-home-baseline.png` | `aff7accf30b60da8fcaa36acf27006ad4f3bccff93fc33446cfe205790fcf097` | 否（复用） | N-05 工作台 |
| N-05 | `n05-pocket-work.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-pocket-work.png` | `c1e24b1a850c19c4e92de9ed17a16f9815a56e641ba3af81a13d268e3bbd3f6a` | 否（复用） | N-05 四次元口袋·工作 |
| N-05 | `n05-pocket-automation.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-pocket-automation.png` | `138a93891c3496e19d725bea579ee38038c6e57247e94246a1928353489af3d7` | 否（复用） | N-05 四次元口袋·自动化 |
| N-05 | `n05-pocket-knowledge.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-pocket-knowledge.png` | `d7f0f601b399e831b470c00b87d4ab51e165d2c57ee242ee95f1caf9de723d3f` | 否（复用） | N-05 四次元口袋·资料 |
| N-05 | `n05-pocket-tools.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-pocket-tools.png` | `c55d9cde6db450ea62bf3b4476cde76e80e5d1865085386eb726c16194f73d8e` | 否（复用） | N-05 四次元口袋·工具 |
| N-05 | `n05-workspace-view.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-workspace-view.png` | `95549d3a09fba17e5fac33ffe2f022b9e9b8e3f548f05f9f45d22cc54aefe03d` | 否（复用） | N-05 工作空间运行视图列（LAB01 运行窗口页） |
| N-05 | `n05-workspace-nav.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-05/n05-workspace-nav.png` | `5fd405a252d18e66f63815477ec1ab7c4a872971724931092c541ddfeecfe026` | 否（复用） | N-05 工作空间配置页（底部「编辑当前空间」被折页裁切） |
| N-06 | `n06-settings-light-standard.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-06/n06-settings-light-standard.png` | `3a7950c9d505364362ebbc2631f8c0f892ad749cac04c6067618c6d67df716e3` | 否（复用） | N-06 浅色+标准密度 |
| N-06 | `n06-settings-dark-compact.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-06/n06-settings-dark-compact.png` | `8df8f53e6d972949f4d450687753bc7d656a363efa2d94cc14f53cf57f0f114b` | 否（复用） | N-06 深色+紧凑密度 |
| N-06 | `n06-settings-dark-standard.png` | `/workspace/final-batch05-visible-uat02-final-check/visual-png/N-06/n06-settings-dark-standard.png` | `51a2f1a02b567646655f303a87dc9a9dccbefc8949622f5daae4fc2e15e1b902` | 否（复用） | N-06 深色+标准密度（与紧凑对照） |

说明：部分文件因复用同一原始截图而 SHA 相同，仍按责任分目录各放一份，便于直接附文件。
