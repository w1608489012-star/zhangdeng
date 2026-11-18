# 掌灯 V2｜SETTINGS-PREF01 界面偏好持久化报告

日期：2026-11-18（Asia/Taipei）  
仓库：`w1608489012-star/zhangdeng`  
分支：`v2-settings-pref01`  
指定基线：`v2-settings-ui01` @ `fd1aaf6472a1329288ad783c9f0da9fdd5ce149b`

## 结果摘要

已为 V2 增加浅色/深色主题及标准/紧凑密度的独立持久化。配置严格限定为 `schema_version`、`theme`、`density` 三个字段，存放在 Windows 当前用户 `%LOCALAPPDATA%\ZhangdengV2-Lab\preferences.json`。默认演示、文件实验和计划实验共用这份界面偏好；工作空间、任务与文件实验业务数据仍按原模式隔离。

真实 Windows 可见窗口完成了三个独立进程的保存、跨实验模式读取、恢复默认和再次启动验证。自动化、V1/V09 回归、编译及差异检查均通过，V2 全量结果为 216 项运行、215 通过、1 项按 Windows 环境条件跳过、0 失败。窗口截图不能可靠导出为仓库文件，仍 **BLOCKED**；本报告没有使用离屏截图替代。

## 实现内容与边界

- 新增 [settings_preferences.py](../app/domain/settings_preferences.py)：Python 专用 `PreferenceStore` 和 Qt `SettingsPreferenceService`。默认路径为 `%LOCALAPPDATA%\ZhangdengV2-Lab\preferences.json`，允许注入临时路径供测试使用。
- 文件读取上限为 1024 字节，严格按 UTF-8 解码和 JSON 解析；拒绝重复字段、额外字段、非法枚举、非法 JSON、非支持版本及超限文件。遇到损坏、不可访问或路径缺失时安全回退到浅色/标准，并保留具体状态码供界面展示。
- 保存采用同目录临时文件，写入后 flush/fsync，再以 `os.replace` 原子替换。只在用户显式变更主题、密度或确认恢复默认时写入；初始化、导航、普通刷新及相同值选择均不落盘。
- 保存失败时本次窗口偏好仍生效，界面明确显示“本次已生效，未能保存到下次启动”。恢复默认只有在磁盘写入成功后才显示已保存状态；失败时不宣称下次启动可恢复。
- 恢复默认只写入浅色/标准两个偏好字段，不删除或更改其他文件、V1 配置、工作空间、任务、审计、授权或实验数据库。
- QML 不自行写文件。应用创建偏好服务后再加载窗口；`App.qml` 在窗口可见前从服务应用主题与密度。

## RED / GREEN 证据

先运行跨进程恢复回归，当时服务只有会话内状态，新进程不能还原选择，测试按预期失败。另保留新模块尚不存在时的导入失败记录。随后实现存储服务与 UI 接线，重新运行对应测试均通过：

| 阶段 | 结果 | 证据 |
|---|---|---|
| RED：跨进程主题和密度恢复 | 1 项失败，复现只在会话内生效的问题 | [pref01-red-cross-restart.log](../verification/settings-pref01-evidence/pref01-red-cross-restart.log) |
| RED：偏好存储模块尚未实现 | 导入失败，记录实现前状态 | [pref01-red-store-contract.log](../verification/settings-pref01-evidence/pref01-red-store-contract.log) |
| GREEN：存储与服务 | 10/10 通过：默认、白名单、跨服务读取、跨模式共享、格式/版本/字段拒绝、大小限制、访问失败、写入失败及中断替换 | [pref01-domain-green.log](../verification/settings-pref01-evidence/pref01-domain-green.log) |
| GREEN：设置页和新服务重载回归 | 6/6 通过，覆盖保存失败文案、恢复默认确认与范围、主题/密度可见状态及新服务从文件重载 | [pref01-settings-ui-green.log](../verification/settings-pref01-evidence/pref01-settings-ui-green.log) |
| GREEN：模式与业务隔离集成 | 17/17 通过；三个模式共享偏好，设置操作不增加隔离数据库业务写入 | [pref01-cross-mode-green.log](../verification/settings-pref01-evidence/pref01-cross-mode-green.log) |

所有新增测试均使用注入的独立临时目录；没有以测试修改真实 `%LOCALAPPDATA%`。

## Windows 可见双进程验证

本次使用现有 `.venv-win11-uat` 的 Python 3.12.4 和 PySide6 6.8.3，从 Windows 图形桌面前台启动应用。启动前清除了 `QT_QPA_PLATFORM` 和 `QT_QUICK_BACKEND`，不是 offscreen 测试。为避免真实用户数据，`LOCALAPPDATA` 临时指向证据目录内替身路径。

1. 默认演示新进程显示浅色/标准；切换深色/紧凑后当前窗口立即变化，替身偏好文件精确包含三个白名单字段。
2. 关闭后启动全新计划实验进程，窗口读取深色/紧凑；确认恢复默认后窗口显示浅色/标准。
3. 关闭后第三个新进程再次显示浅色/标准，并报告从 V2 偏好文件读取。
4. 三次正常关闭均退出码 0；没有遗留运行进程。计划实验仍不执行启动或授权。

每次启动的命令、观察结果、进程码、最终 JSON 与截图限制见 [visible-cross-process-record.md](../verification/settings-pref01-evidence/visible-cross-process-record.md)。真实窗口曾在桌面会话中显示，但截图没有可用的可靠导出路径，因此截图交付 **BLOCKED**，没有把离屏 QML 图像作为证据。

## 测试与静态检查

| 范围 | 结果 |
|---|---|
| V2 全量 | 216 项运行，215 通过、1 跳过、0 失败，退出码 0；相对本批 203 项基线增加 13 项。唯一跳过为 Windows 策略不允许创建合成符号链接。见 [v2-full.log](../verification/settings-pref01-evidence/v2-full.log)。 |
| V1 快捷命令回归 | 19/19 通过，退出码 0。见 [v1-quick-commands.log](../verification/settings-pref01-evidence/v1-quick-commands.log)。 |
| V1 V03C 回归 | 32/32 通过，退出码 0。见 [v1-v03c.log](../verification/settings-pref01-evidence/v1-v03c.log)。 |
| V1 V04C 回归 | 31/31 通过，退出码 0。见 [v1-v04c.log](../verification/settings-pref01-evidence/v1-v04c.log)。 |
| V09 隔离回归 | 80 项运行，50 通过、30 跳过、0 失败，退出码 0。跳过项不计为通过。见 [v09-isolated.log](../verification/settings-pref01-evidence/v09-isolated.log)。 |
| `compileall` | `python -B -m compileall -q v2/app` 通过，退出码 0。 |
| `git diff --check` | 通过，退出码 0；Git 提示部分 LF 文件未来可能转换为 CRLF，不是空白错误。 |

V1 `main`、`src/` 和原有测试没有修改。本地 Git 工作目录的初始 HEAD 与指定 GitHub 基线对象不同，因此交付以 GitHub 已确认的基线提交 `fd1aaf6472a1329288ad783c9f0da9fdd5ce149b` 为父提交，通过 GitHub Git 数据接口构建独立提交；不会把本地合成 HEAD 当作远端提交依据。源码提交及最终远端 HEAD 的完整 SHA 将在推送后补录。

## 状态与遗留限制

| 项目 | 状态 | 说明 |
|---|---|---|
| 双进程保存、读取与恢复默认 | PASS | Windows 11 真实可见窗口；见进程记录。 |
| 配置损坏、版本/字段非法、超限、不可访问 | PASS（自动化） | 各自安全回退为浅色/标准并报告状态；不是可见窗口故障注入。 |
| 保存失败、替换中断、原有配置保留 | PASS（自动化） | 会话显示保留，提示下次启动不能恢复；临时文件清理。 |
| 偏好操作不触发业务行为 | PASS（自动化） | 跨模式集成验证业务 SQLite 无额外写入；真实窗口没有执行文件或计划动作。 |
| 设置窗口截图文件 | BLOCKED | 桌面截图不能可靠导出到仓库；没有离屏或合成截图替代。 |
| SETTINGS-UI01 指定尺寸、完整 Shift+Tab/Enter 焦点链 | NOT_RUN | 继续沿用 UI01 报告状态，不以本轮偏好测试代替。 |
| UAT02 其他未完成可见验收 | NOT_RUN / 原状态保留 | 本批只验证设置偏好跨进程恢复，不推断文件详情、指定尺寸或键盘验收通过。 |
| V03B 八项 Windows 原生重命名执行失败 | UNRESOLVED | 本批未运行或改变该结论。 |

本批没有开放真实文件操作、授权或程序执行，没有安装系统级工具、提权、合并或发布；没有冻结 V2 技术路线。默认演示、文件实验、计划实验共享的仅是三项界面偏好，业务会话数据仍独立隔离。

## 提交

- 指定基线完整 SHA：`fd1aaf6472a1329288ad783c9f0da9fdd5ce149b`
- 源码、测试、证据及报告主体的远端提交 SHA：`90dc47c5ff36b6c516f2c735be915c412acb6d52`（以指定基线为父提交）。
- 本次为将该提交 SHA 写入报告而产生的最终报告修订提交，其完整 SHA 由交付回复给出；两者均位于 `v2-settings-pref01`，未合并。

