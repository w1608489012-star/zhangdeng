# 交付物 07｜正式测试覆盖与 Pin 治理建议（继承 `OBS-ORG-TEST-COVERAGE01`）

## 一、现状量化核查（只读复算，未修改任何测试或 Pin）

- **规范化 Pin 累计账本（`cc6a42ac` 与 `bb1b65d4` 净增量为 0）**：
  - `canonical_runner_hash()`：`17ba66f30a99165111da0014441dd290822a2bfd45ce810030f2d21656801534`
  - Approved Scopes / Nodes：**`29` / `380`**
  - 累计失配：**`25` 失配范围 / `328` 节点 / `61` 唯一失配源码文件 / `231` 条真实失配引用**
  - 锁定 `static_only`：**`5` 范围 / `1,002` 节点**（独立分列，保持锁定）
- **`OBS-ORG-TEST-COVERAGE01` 覆盖缺口实证**：
  - 6 个新增执行模块（`v2/app/domain/file_organization_*.py`，合计 **3,952 行**核心安全与 NTFS 句柄写入代码）在 `v2/tools/test_scopes.json` 中的 Pin 引用数为 **`0`**（`new_modules_in_approved_pins = []`），**正式批准测试覆盖率为 `0%`**！

## 二、分阶段正式测试建设与 Pin 治理建议（本轮不实施）

1. **第一阶段（紧随下轮 Codex 安全整改后）**：在总控单独批准的测试建设窗口中，新增独立测试套件（建议命名如 `v2/tests/test_file_organization_execution.py`，仅针对仓库外临时隔离 NTFS 合成目录，绝不触及真实用户目录），完整覆盖：
   - 6 个模块的权限隔离、并发撤权与短事务线性化、`source_root_id` 递归祖先核验、128 位身份漂移、物理 NTFS Junction 拒收、无覆盖冲突（`0xC0000035`）、`GetDiskFreeSpaceExW` 空间预检、120s 超时、同卷移动与跨卷复制+持柄清理、`CloseHandle` 与 `_latch` 进程级不可绕过锁存、V2.1 §7.2 八类只读恢复观察器、Profile 级未决计划阻断与 `recovery_reviewer` 审计、WAL `integrity_check` 与 `checkpoint_and_close` 负向校验。
2. **第二阶段（统一 Pin 治理窗口，由总控另行签发）**：
   - 将新增执行测试作为新独立批准范围（如 `file_organization_execution01`）登记至 `v2/tools/test_scopes.json`，并将 6 个 `file_organization_*.py` 模块 SHA-256 纳入 Pin 监管；
   - 继续保持 5 个 `static_only` 范围（1,002 节点）与 `FILE-CORE03` 锁定，与既有 25 个累计失配范围的集中 Pin 同步按总控统一治理节奏推进，不在本轮零散修改 Pin。
