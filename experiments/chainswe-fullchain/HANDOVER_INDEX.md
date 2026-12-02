# ChainSWE 整链实验交接索引

本页用于定位单题探索、冻结管道验收与已结束的官方线路整链批次。代码及运行口径见[整链运行器](README.md)。表中代码路径相对于仓库根，原始实验材料保存在本机。实验室本地模型单列于[实验室 GPU 实验](../chainswe-magpie-sprint/README.md)。

## 冻结资产与入口

| 对象 | 路径 | 核验口径 |
| --- | --- | --- |
| 12 条主链 | `experiments/chainswe-baseline/sample-v1.json` | 读 `main` 的链 ID、基线提交、完整题序。评分和题面分别在 `evidence/pi-baseline/frozen-chainswe-v1/<chain_id>/scoring.json` 和 `prompts.json`。 |
| 纯净 Pi `v0.0.0` | `evidence/pi-baseline/calibration/meltano-sdk/magpie-preliminary/run-isolated.ps1`（`-Stage sequential -StateHarnessArm A0`），新入口 `experiments/chainswe-fullchain/run.py`（`--arm v0.0.0`） | Pi 1.5.2。新入口只加载审计观察器，零状态目录、零诊断。 |
| 原论文 SH | `evidence/pi-baseline/stateharness-port/author-extension.ts`、`diagnostic-bin/claude`，原版钩子在 `evidence/agent-task-state/third-party/stateharness-archive-3de667b1/state_harness_skills/` | 原钩子通过 Pi A4 接入。原入口为同行上方历史入口的 `-StateHarnessArm A4 -StateHarnessDiagnostics`。新入口用 `--arm SH`，派生副本保留原钩子并在中继和 Pi 两侧按诊断 ID 对账。 |
| 上代 SS | `evidence/pi-baseline/statesystem/versions/v0.1.0/release.json`、`extension.ts`、`pi-smoke.py` | 源文件链接与跨题归档。历史入口 `-StateSystemVersion v0.1.0`。新入口 `--arm v0.1.0` 关闭模型诊断。 |
| 合体 SS | `evidence/pi-baseline/statesystem/versions/v0.2.0-integrated/extension.ts`、`launch.ps1`、`stage1-approval.md` | Stage 2 从受控前题树单跑后题。新入口 `--arm v0.2.0-integrated` 按自然前题登记逐题启用见证。既有源码通过独立副本复用。 |

## 历史证据

| 样本或方向 | 精确路径 | 独立抽查 |
| --- | --- | --- |
| Dulwich 历史整链 | `evidence/pi-baseline/frozen-chainswe-v1/jelmer_dulwich_20250528_f6783819103714d8/paired-result.json` | A0 / A4 同会话三题。由 `A0.run` / `A4.run` 在 `evidence/pi-baseline/calibration/meltano-sdk/magpie-preliminary/` 定位会话和逐题补丁。历史得分使用累计末补丁，A4 用量导出有缺口。 |
| mpmath 历史整链尝试 | `evidence/pi-baseline/frozen-chainswe-v1/mpmath_mpmath_20250301_26ac66000759325e/paired-result.json` | 同一校准目录下 `pi-chainswe-deepseek-sequential-locked-20261123-190451/` 和 `pi-chainswe-deepseek-sequential-locked-a4-20261123-193525/`。双方达整链时限，A0 未见最后一题。 |
| v0.1.0 版本验证与实际运行 | `evidence/pi-baseline/statesystem/runs/pi-chainswe-magpie-sequential-locked-first-issue-statesystem-v0.1.0-20261124-144134/` | 查 `experiment.json`、`grader.log`、`session/`、`agent.patch`，这是 Magpie 首题切片。 |
| 切口一，Woodwork 自然检查点 | `evidence/pi-baseline/statesystem/usage-jit/woodwork-1015-1026/run-20261127/result.md` | 查 #1015 的自然前题评分和后题未启动门禁。 |
| 切口一，mpmath #925 即时投影 | `evidence/pi-baseline/statesystem/usage-jit/retry-deepseek-20261126/summary.json` | 同目录的 `static-link/`、`immediate-note/` 各有 Pi 会话 `2026-11-24T06-41-36-089Z_01a20c49-d959-752b-bbc4-d8ea6557997c.jsonl`、`observations.jsonl`、首改与终稿评分。 |
| 切口二，mpmath #925 见证 | `evidence/pi-baseline/statesystem/versions/v0.2.0-witness-mvp/step1b-mpmath/summary.json` | 同目录 `control/trajectory.jsonl`、`witness/trajectory.jsonl` 与 `provider.jsonl`。对照的克隆编辑由 `control/reconstructed-first.patch`、`reconstructed-final.patch` 还原并保存复核收据。 |
| 切口二，Babel Step 2 | `evidence/pi-baseline/statesystem/versions/v0.2.0-witness-mvp/step2-babel/summary.json`、`final-acceptance.md` | 同目录 `control/` 与 `witness/` 的 `trajectory.jsonl`、`provider.jsonl`、`score-first/`、`score-final/`。 |
| 切口二，初始声明复核 | `evidence/pi-baseline/statesystem/versions/claim-review/`、`evidence/pi-baseline/statesystem/runs/claim-review/` | 独立的行区间方案、夹具及早期产物。 |
| 切口三，构建状态 | `history/construction/statesystem-v0.2.0-scope-mvp.md`、`evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/` | 两臂各自 `session/trajectory.jsonl`，按结案文件复核止损口径。 |
| 合体 Stage 2，正式 9 臂 | `evidence/pi-baseline/statesystem/versions/v0.2.0-integrated/stage2-runs/summary.json`、`stage2-final.md` | 同目录下 `{woodwork,babel,dataclasses}/{v0.0.0,v0.1.0,v0.2.0-integrated}/`。独立评分在版本目录的 `results/<chain>-candidate-<arm>-{first,final}/summary.jsonl`。 |
| 合体 Stage 2，中止 1 臂 | `evidence/pi-baseline/statesystem/versions/v0.2.0-integrated/stage2-runs/archive/woodwork-v0.1.0-interrupted/` | `run/exit-status` 为 143，`run/batch-stop` 为 `unaccounted_request`。`original-batch-summary.json` 保留初始账，正式结果的 Woodwork `v0.1.0` 属于获准重跑。 |
| 历史文件封板清单 | `experiments/chainswe-fullchain/artifacts/historical-seal.json` | 每个要点文件的相对路径、字节数和 SHA-256，另列 9 个正式终态、1 个中止终态及工作树状态。 |

## 官方线路整链回执

| 批次或校验 | 入口 | 复核口径 |
| --- | --- | --- |
| 初期校准及原审批 | [首轮维护校准](../chainswe-baseline/state-maintenance-pilot.md) · [历史 Stage 0 审批包](../../history/chainswe/stage0-preflight-packet.md) | 保留阶段配置与原估算。dataclasses 后续仅作为历史靶场。 |
| 纯净 Pi `continue` | [原批次](artifacts/stage0-online-continue/summary.json) · [续批](artifacts/stage0-online-continue-part2/summary.json) · [独立重评](artifacts/stage0-online-continue-regraded/summary.json) | Babel 的历史原始评分受源码排除缺陷影响，引用得分时采用独立重评。原始记录可同时核对。 |
| 纯净 Pi `fresh` | [Woodwork 与 Babel 起批](artifacts/stage0-online-fresh-wb/summary.json) · [Babel 单独回执](artifacts/stage0-online-fresh-babel/summary.json) | 分链核对终态，批次记录包括中止或未全跑的情形。 |
| Dulwich 接替靶场 | [接入预检](artifacts/dulwich-onboarding/summary.json) · [防克隆误判修复](artifacts/dulwich-observe-fix/summary.json) · [continue 初跑](artifacts/stage0-online-dulwich-continue/summary.json) · [continue 重跑](artifacts/stage0-online-dulwich-continue-r2/summary.json) · [fresh](artifacts/stage0-online-dulwich-fresh/summary.json) | 初跑强杀与后续获准重跑分别复核。 |
| Batch 3 `fresh` | [预检](artifacts/batch3-precheck/summary.json) · [审批快照](artifacts/batch3-plans/) · [SH 初跑目录](artifacts/batch3-online-fresh-sh/) · [SH 重跑](artifacts/batch3-online-fresh-sh-r2/summary.json) · [合体臂](artifacts/batch3-online-fresh-v020/summary.json) | SH 重跑批次有完整终态；合体批次包括 Dulwich 未走完整链。 |
| 环境和历史门禁 | [首次离线交付](artifacts/delivery.json) · [整链预检](artifacts/preflight-verified/summary.json) · [跨版本 Python 烟测](artifacts/stage0-py37-compat-smoke/summary.json) · [替代链扫描](artifacts/chain-cleanliness-scan.json) | 交付和审批材料按生成时点解读。正式用量回执见[累计账本](artifacts/batch-ledger.json)及[批次日志](artifacts/batch-journals/)。 |

## 环境与评分口径

| 项目 | 核验点 |
| --- | --- |
| Babel 预存 PO 失败 | 单题受控 `#1141` 起点的 4 个节点见 `evidence/pi-baseline/statesystem/versions/v0.2.0-witness-mvp/step2-babel/approved-po-exclusions.json`。该单题口径为 7,152 有效项。整链先做 `#1132`，四项作为正式前题核心测试继续计分。 |
| Babel 冻结用例重叠 | #1126 的两个新失败用例也出现在 #1132 的旧行为列表。预检在 #1126 补丁前如实记录两项失败，补丁后恢复，#1132 的四项核心用例持续通过。 |
| Babel 参数化项 | 冻结 ID 包含被旧日志截断的参数名。按节点前缀匹配所有收集到的实例，全部通过时计一项，结果不一致、缺失或混合失败均保留原状态。 |
| dataclasses-jsonschema 收集顺序 | `test_all.py` 与 `test_core.py` 需要各自按题的冻结文件顺序独立收集，避免后者类注册改变前者预期。 |
| 原位编辑 | `/testbed` 是唯一代理工作树。每题检查 Git 根、起止树哈希、替代 checkout 及本题补丁哈希。评分器在独立 `--network none` 容器运行，评分输入和结果与 Pi 分离。 |
| 新管道集成回执 | `experiments/chainswe-fullchain/artifacts/smoke-accepted/summary.json` 及每臂 `raw/` 和 `scores/`；三链参考评分见 `experiments/chainswe-fullchain/artifacts/preflight-verified/summary.json`。 |
