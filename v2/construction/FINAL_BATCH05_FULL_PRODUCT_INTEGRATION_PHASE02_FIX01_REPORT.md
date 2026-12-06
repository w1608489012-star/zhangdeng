# FINAL-BATCH05 Full Product Integration Phase02 FIX01
## DEF-08 正式授权目录只读重命名预览候选报告

状态：实现候选已保存，等待 Antigravity PHASE02-REVIEW01。DEF-08 未关闭；整体仍为 INTEGRATION BLOCK / NOT RELEASE READY。

## 1. Git 身份

- 分支：`v2-final-batch05-layout-redesign-implement01`
- 产品提交：`6df82de832fc7536103d9de24bfb68449fb1bddd`
- 产品 Tree：`6b38078f29bf07acd64e25f471dc876ca043e492`
- Parent：`7ca2698f8129deb969e7f8aed7c4adbff9b33286`
- App Tree：`babee507d04763b0b8a1ad36c2fab4a0f9a50bbe`
- 施工基线产品 Commit：`3a222251b73f1071bf15331468bb1f491574095e`
- 施工基线产品 Tree：`261abdbf5893802404b73fcd464b4d310bc1e42a`
- 施工基线 App Tree：`3433b78d8c5723277d89567131edc477e9d40f74`
- 开工工作树洁净；当前源码只提交于本地，没有推送。

## 2. 本轮范围与实际变更

只修改五个产品源码文件：

- `v2/app/domain/file_search.py`
- `v2/app/domain/readonly_file_rename_preview.py`（新增）
- `v2/app/file_rename_preview_bridge.py`
- `v2/app/main.py`
- `v2/app/qml/pages/FilesPage.qml`

正式产品模式通过已登记目录的 `filesystem.search` 授权生成短时、纯内存名称建议。执行适配器逐项复核权限、授权事件水位、目录登记身份、规范化路径、V1 目录启用状态、文件与父目录身份、目录内容状态以及 Windows 文件名规则。只枚举当前目录名称，不递归，不读取文件正文。路径、目录 ID、授权令牌和文件操作句柄不传给 QML。

开发 `--dev-file-lab` 继续使用原有隔离实验适配器；正式模式改用独立只读适配器。界面明确将动作称为“生成名称预览”，区分冲突、无效、失效、不可用及过期状态，提供取消预览和会话内到期清理。正式模式没有实际重命名入口。

## 3. DEF-08 十项强制安全不变量

| # | 不变量 | 候选实现与证据 | 状态 |
|---|---|---|---|
| 1 | 仅使用已批准的 `filesystem.search` 范围 | 合成登记目录经 FileSearchAdapter 的授权确认流程授予；预览时重新核验登记、目录及授权事实 | PASS（隔离合成目录） |
| 2 | 不自动授予 `filesystem.rename` | 运行记录中搜索授权为启用，重命名授权为关闭；未创建授权记录 | PASS |
| 3 | 不调用 `tasks.prepare_file_rename()` | 探针把该方法替换为立即失败的哨兵；预览成功且哨兵未触发 | PASS |
| 4 | 不写入执行任务或持久化计划 | 预览前后 `file_operation_plans/items` 为 0；另有零重命名任务记录 | PASS |
| 5 | 预览结果纯内存 | 仅保存适配器短时状态，5分钟到期、取消、搜索改变或关闭时清理 | PASS |
| 6 | 不读取文件正文 | 生成期间拦截 `Path.open/read_bytes/read_text` 与 `builtins.open`；均未触发；源代码只取目录项名称及身份/元数据 | PASS（合成数据） |
| 7 | 不创建、移动、修改或删除文件 | 预览前后合成文件 SHA-256、目录元数据和数据库表计数保持一致；本轮没有执行文件操作 | PASS（合成数据） |
| 8 | 身份、规范化路径、越权及撤权复核 | 覆盖授权撤销、撤销后重授权使旧搜索失效、文件身份变化、目录替换、未授权目录、路径分隔符及空选择 | PASS（合成数据） |
| 9 | 符号链接、重解析点及路径逃逸阻断 | 代码逐级检查 reparse 属性并复用 V1 身份验证；分隔符路径测试被拒。当前执行环境创建符号链接/目录联接返回权限错误，无法完成实际链接对象运行验收 | PARTIAL；链接实测 ENV-BLOCKED |
| 10 | FILE-CORE03 保持 LOCKED | 没有正式执行 API/按钮；运行数据库内重命名任务、计划、条目均为 0；安全锁文件及批准节点未改 | PASS（锁未解除） |

“PASS”仅指本报告所列隔离候选行为，不代表 Windows 原生、真实用户目录或发布验收通过。

## 4. 正式模式、实验模式及隔离环境

### 正式模式

以全新临时用户目录启动正常入口，不传任何 `--dev-*` 参数。探针实际观察到：

- `product_mode=true`
- QML 加载成功，创建并关闭一个 `QQuickWindow`
- 使用 `ReadOnlyAuthorizedRenamePreviewAdapter`
- 只读预览标志开启
- 数据库位于该次运行的临时 `LOCALAPPDATA`
- 窗口事件关闭后主循环正常返回，`main` 返回 0

该探针通过替换应用事件循环的测试钩子在窗口创建后发送正常窗口关闭事件，属于原生 Qt 隔离启动/生命周期证据，不是用户可见 GUI 验收。

### 实验模式

以 `--dev-isolated-db --dev-file-lab` 启动隔离实验入口。QML 加载、窗口关闭及退出均正常；`product_mode=false`，使用原有 `FileRenamePreviewAdapter`，新正式只读标志关闭。未执行文件操作。

## 5. 名称、冲突、异常与身份矩阵

| 场景 | 实测结果 |
|---|---|
| 合法批量名称建议 | 2个合成文件生成建议；状态明确说明仅预览 |
| 已存在目标及大小写不敏感冲突 | 标记 `conflict` |
| 多源产生同名目标 | 所有关联行标记冲突 |
| 原名与目标完全相同 | 追加探针标记 `unchanged` |
| 空目标名 | 追加探针标记 `invalid` |
| Windows 保留名称 | 标记无效并解释原因 |
| 非法分隔符/路径穿越片段 | 标记无效；没有生成可执行路径 |
| 尾部空格、句点 | 标记无效 |
| 目标路径超过兼容长度 | 标记无效 |
| 空选择、授权空目录 | 不生成预览 |
| 文件身份变化或文件消失 | 阻止保留结果，状态为 stale/unavailable |
| 目录身份被替换 | 拒绝，旧登记身份没有被复用 |
| 撤权、撤权后重授权 | 搜索结果被清除；旧搜索不能继续产生预览 |
| 目录枚举异常 | 状态变为 unavailable、无结果；清除错误后重试成功 |
| 重复生成、取消、到期、服务关闭 | 取消/关闭和到期清除内存预览；可重新生成 |
| 合成目录条目量 | 扫描约260个目录项。不是长期或大规模压力测试 |

实际源文件和目录未被修改。补充探针在预览前后记录的合成源文件 SHA-256 相同。预览期间任务/事件/权限审计计数不变；搜索本身的任务/审计事实在开始预览前已经存在，不能误称为预览写入。

符号链接与重解析点的实际对象试验受当前 Windows 权限限制：创建符号链接和目录联接均返回 Access Denied/OSError。对应运行状态为 ENV-BLOCKED，而非 PASS。实际 NTFS/重解析点验收需要后续有合法隔离条件的 Windows 验收。

## 6. 界面证据及边界

交付包含 FilesPage 正式只读模式的8张离屏 QML 截图：900×650、1366×768，蓝天/星夜，标准/紧凑。真实 Windows 中文字体文件已在离屏进程中加载（Microsoft YaHei UI；字体族数2），未安装字体或修改系统设置。布局矩阵记录了控件 Token、高度、卡片与列表几何。

Generate/Cancel 按钮在 QTest 离屏控件中实际激活。复选框在 offscreen QTest 的鼠标激活与该基线既有测试表现相同为失败，因此截图夹具通过真实 FileSearchAdapter 设置合成选择，仅作为渲染证据。主题及密度通过测试专用 Palette 设置，不是 SettingsPage 用户路径。以上不是 Windows 可见 GUI、真实鼠标、真实 DPI 或中文输入法验收。

## 7. 定向测试与运行时验证

- Python AST 语法解析：4个修改/新增 Python 文件 PASS。
- `git diff --check`：PASS。
- 正式模式隔离启动及关闭：PASS。
- 隔离 file-lab 模式启动及关闭：PASS。
- 综合合成运行时矩阵：18项记录，主要授权/冲突/身份路径通过；链接创建为环境阻断。
- 补充故障与完整性矩阵：7项 PASS，包括目录读取故障关闭、故障后成功重试、前后文件 SHA-256、数据库快照、重复取消、原名不变、空目标、文件消失。
- 两个既有测试文件共执行32节点：候选和精确基线都为29 PASS、3 FAIL、0 ERROR；逐项失败、顺序及输出一致。三项分别是旧静态断言仍把实验规则集合视为不应出现的“replace”，以及两项 offscreen CheckBox 鼠标点击计数为0。未修改测试。当前证据不支持将其归因于本轮回归；需由测试合同审查及原生验收分别处置。
- 未运行 EE01；未运行任何 static_only；未改正式测试、Pin、runner、安全插件、批准节点、V1。
- 没有执行实际重命名或任何真实外部操作。

## 8. 测试影响与身份 Pin

- 本轮五个产品源码文件在当前 approved catalog 中直接关联23个 approved 范围、316个节点。这是影响计算，不是已运行节点数。
- 当前 catalog 身份核查仍有25个范围/328节点出现 Pin mismatch，涉及47个文件、173条 Pin；另有11个 `@v09` 外部路径没有可核验来源。继承账本此前记录为44个文件/145条 Pin；本候选按当前 `test_scopes.json` 重新计算后的总 mismatch 统计为47/173。具体范围和路径见包内 `ee01-impact.json`。
- 本轮 Pin 与 runner 均未同步。静态锁定的5个范围保持锁定。
- 当前 `main.py` SHA-256：`249906deb2ca40c2c64b7f5c3c1585c1e24e1482c3b1a8ff9324b9fe067e073d`；安全插件 `FINAL_BATCH01_MAIN_SHA256` 仍钉定 `7c6fc102660cf234be34432bd055e080b0975c0afd2c427026f498b7bea14289`。因此插件身份不匹配仍是 EE01/发布门禁事项；本轮不修改安全插件、不绕过门禁。
- `test_runner.py` canonical SHA 保持 `17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`；`approved_nodes.json` SHA-256 为 `3e306f1ee43da05e596c4662dd1fef5c0404dcfd3cabd34602a95072ea9f8268`。

## 9. 44项业务完整性账本

本次生成独立增量版44项账本，不覆盖 FIX04 历史账本：

- FUNC-10 保留原级别 B，补充正式模式搜索授权只读预览候选证据。
- FUNC-13 保留原级别 C、待审候选；正式模式通过显式 `filesystem.search` 生成内存名称建议，实验模式旧预览继续隔离；没有写入、任务或执行入口。未标记完成。
- FUNC-14 保持 F / FILE-CORE03 LOCKED。
- 其余41项按前一版44项账本继承，状态未因本轮自动变更。

## 10. 剩余事项

1. Antigravity PHASE02-REVIEW01 独立复审尚未执行；DEF-08 不关闭。
2. 符号链接/Windows reparse 点实机运行矩阵受权限限制，ENV-BLOCKED。
3. 用户可见 Windows 原生 GUI/实际鼠标验收尚未进行。
4. EE01 尚未执行；测试 Pin 及安全插件需要后续获准后的统一治理。
5. 260项是功能性目录扫描证据，不构成性能压力测试。
6. 不提供真实重命名执行能力；FILE-CORE03 继续 LOCKED。

## 11. 交付文件校验

产品差异、报告、44项账本、隔离运行日志/JSON、UI 矩阵及截图都收录于交付 ZIP，并由包内 SHA256SUMS 覆盖。字体文件、临时数据库、私人数据未打包。
