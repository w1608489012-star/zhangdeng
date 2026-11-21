# ENGINEERING-EFFICIENCY01 施工报告

## 范围与基线

- 仓库：`w1608489012-star/zhangdeng`
- 分支：`v2-engineering-efficiency01`
- 基线：`50e7e2c20c3f007ee7e25c2bc4f930eda3fcdfe4`
- 基线 tree：`1bffaacee258be283ab4acc091cc3a92152b321e`
- MMLR 施工方法：只读参考 `v2-construction-mmlr-standard01` 的 `v2/construction/V2_MMLR_CONSTRUCTION_STANDARD.md`（blob `e4367b216ea7667cfedf1a53b1fe693333b93967`）；未合并该分支。

本批只新增测试工具、测试和证据，不改 V1 源码/旧测试、产品业务或稳定 UI ID。不运行可见 GUI。V03B 仍为 `UNRESOLVED`，FILE-CORE03 仍为 `LOCKED`。

GitHub 分支在施工开始时指向指定基线。当前本地为无 `.git` 元数据的 GitHub 源码导出：原生 Git clone/fetch、status 与 `git diff --check` 均为 **BLOCKED**，未将 API tree/blob 核对描述成原生检出。以 GitHub API 读取的基线递归 tree 核对本地继承源码 Git blob：51 个继承测试/守卫源码均匹配；另 1 个工具测试文件是本批新增，基线中不存在。证据见 `v2/tools/evidence/ee01-source-provenance.log`。

## 新入口

在仓库根目录、使用既有 Python 3.12 / PySide6 6.8.3 / pytest 7.4.4 环境：

```powershell
python v2/tools/test_runner.py list
python v2/tools/test_runner.py verify efficiency_smoke
python v2/tools/test_runner.py run efficiency_smoke
```

对继承范围只做审定清单和源码静态核验：

```powershell
python v2/tools/test_runner.py verify v2_full
python v2/tools/test_runner.py verify knowledge
python v2/tools/test_runner.py verify app_security
python v2/tools/test_runner.py verify v1_safe
python v2/tools/test_runner.py verify v09_safe
```

参数形式严格为 `list`、`verify <名称>` 或 `run <名称>`。工具拒绝未知范围、额外参数、路径参数和任意 pytest 参数；目前只有 `efficiency_smoke` 获准执行，其余范围调用 `run` 会被拒绝。入口不接受 shell 字符串，也不转发调用者的命令参数。

## 清单与执行前保护

- `test_scopes.json` 固定基线 SHA、六个具名范围、测试文件 SHA-256、既有安全插件哈希、pytest 配置哈希和节点数；其哈希写入运行入口，入口自身另有规范化哈希。`approved_nodes.json` 保存精确完整节点 ID，参数化实例按节点逐项核对。
- 每次执行先核验清单与源码，收集完整 pytest 节点，再核对批准文件、节点集合、重复项、漏项和新增项；重新核验源码之后才按清单逐节点执行。任一差异整批阻断。pytest 自动插件加载关闭，固定配置清空 addopts，命令固定且 `shell=False`，不使用并行。
- 固定子进程环境只传递审定变量、临时 TEMP/TMP、最小 PATH 与完整白名单 PYTHONPATH；要求 offscreen/software、UTF-8 IO、关闭插件自动加载，拒绝环境变量注入。运行时检查 Python/pytest/PySide6 的准确版本。
- 显式加载既有 `knowledge_core02_test_safety.py`，保留它对子进程、脚本哈希、路径、工作目录及环境的第二道限制；没有移除或放宽该守卫。
- V1 历史范围固定为 277 节点、14 个测试文件；另有 4 个禁用 Tk 函数，7 个实例均被拒绝规则覆盖。纯校验测试将这 7 个节点形态逐个交给拒绝函数，且 runner 级用 `subprocess.run` 记录桩验证：混入禁用节点时零子进程调用。没有收集或执行禁用 Tk 节点。
- V09 范围保持专用历史根目录、11 个测试文件、固定 crash worker/NTFS probe 哈希和 probe 路径校验。V09 本批只静态核验，未执行。

## 验证结果

### 负向验证

最终执行范围含 13 个新纯策略测试和 2 个既有安全守卫测试，共 15 项。负向覆盖：未知范围/参数、静态范围执行、禁用 Tk 节点、未批准文件、节点数与重复节点、缺失或被改写的清单、安全插件哈希不符、V09 信任脚本哈希不符、Qt/pytest/PYTHONPATH 环境注入、依赖缺失及收集错误分类。

禁用节点、文件、清单、哈希或环境不符合时，测试使用纯函数/猴子补丁验证入口在收集或执行前阻断；没有运行危险节点，也没有通过真实卸载依赖制造环境故障。

### 正向与失败行为

- 最终 `efficiency_smoke`：收集 **15** 个批准节点；执行 **15 passed, 0 failed, 0 skipped, 0 errors**；pytest 退出码 **0**。收集 0.875 秒，执行 0.937 秒。最终原始收集日志、原始 pytest 日志及 JSON 摘要位于 `v2/tools/evidence/`，run ID `20261121T004743464215Z`。
- 前一轮真实包装器运行出现 **12 passed, 1 failed**，退出码 **1**；失败节点为 PYTHONPATH 注入拒绝测试。运行器如实返回非零，没有吞掉失败。修复为完整核对 PYTHONPATH 后，最终 15 项通过。整理证据时误删了该次自动生成的原始日志；失败节点、断言和退出码已从当时工具回显核对，并在 `ee01-red-green.log` 中明确标成回显重建记录，未冒称原始日志仍在。
- 第一轮静态验证发现 V09 探针哈希变量漏接，另一轮发现同一 site-packages 同时提供 pytest/PySide6 时被错误拒绝；都在测试启动前暴露并修复。对应过程见 `ee01-red-green.log`。最终六个范围均完成清单/源码校验；`efficiency_smoke` 的 `verify` 另完成 collect-only 精确节点核对。
- `compileall`（本批两个 Python 文件）**PASS**；UTF-8 文本尾随空白扫描 **PASS**（52 个文件，0 个发现）。`git diff --check` **BLOCKED**：导出目录无 `.git` 元数据。

| 范围 | 清单节点 / 文件 | 本批状态 | 执行状态 |
|---|---:|---|---|
| efficiency_smoke | 15 / 2 | PASS | 15 passed |
| v2_full | 479 / 36 | STATIC_VERIFIED | NOT_RUN |
| knowledge | 62 / 1 | STATIC_VERIFIED | NOT_RUN |
| app_security | 104 / 5 | STATIC_VERIFIED | NOT_RUN |
| v1_safe | 277 / 14 | STATIC_VERIFIED | NOT_RUN |
| v09_safe | 80 / 11 | STATIC_VERIFIED | NOT_RUN |

V2/知识域/应用安全/V1/V09 的大范围回归没有因新入口而自动获得执行授权。清单节点来自既有审定 collection 日志与对应安全清单；静态核验没有冒充本批重新执行。

## 证据与成本

本批新增 5 个受维护文件：运行入口、节点清单、范围/哈希清单、锁定 pytest 配置、策略测试；另有施工报告和小型结构化证据。每次执行保留收集日志、运行日志和一个 JSON 摘要；静态范围核对每范围生成一个摘要。日志脱敏本地路径并限制单文件大小。

历史参考值按任务书记录：V2 全量 229.85 秒、知识域 36.50 秒、应用安全 59.85 秒、V1 指定回归 45.12 秒。这些是历史参考，不是同机对照，本批不宣称节省时间或 Token。

本批未做 xdist 并行、增量运行、缓存、CI 平台或大型测试编排；这些性能优化均未实施，也不应降低指定全量回归门槛。

## 结果与遗留

- **Model：PASS** — 命名范围、精确节点、源码哈希、既有守卫和阻断语义可追溯。
- **Material：N/A** — 本批是工程入口，无产品页面变化。
- **Lighting：PASS** — PASS/FAIL/SKIP/BLOCKED/NOT_RUN 分开记录；未知范围及预检失败不会显示为通过。
- **Rendering：N/A / NOT_RUN** — 不涉及产品窗口；本批没有 GUI 验收。
- **远端交付：待推送核验。** 最终 GitHub commit/tree SHA 在推送并读取远端引用后提供。由于报告文件本身属于提交树，不能在同一文件中自引用最终 commit/tree SHA；最终值随交付消息给出。

