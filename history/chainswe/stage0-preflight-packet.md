# Stage 0 整链在线摸底审批包

状态：已归档

这里保留最初的审批口径、估算与待审命令。已结束的执行结果和现行运行入口见[官方整链索引](../../experiments/chainswe-fullchain/HANDOVER_INDEX.md)。

等待 Antigravity 终审。本包的在线目标是纯净 Pi `v0.0.0` 的三条冻结主链。每个会话模式各 3 臂，两个模式合计 6 臂、26 道题。线路为 Pi 1.5.2 与官方 `deepseek-flash`，关闭思考。Stage 0 费用 $0，在线模型调用 0 次。

## 配额和账本

| 门禁 | 规则 |
| --- | --- |
| 单题 Agent 与工具 | `min(600 秒, 450N 秒 − 本臂已用 Agent 秒数)`。Pi 进程与中继使用同一题的活动窗口，结束后关闭。容器初始化、快照、归档及同步评分另计。 |
| 整链 Agent 墙钟 | `450N` 秒。3 题 1,350 秒，5 题 2,250 秒。 |
| 整链主请求 | `60N` 个主模型逻辑请求。3 题 180 个，5 题 300 个。每个逻辑请求最多 2 次瞬时传输重试。诊断、实际尝试和重试独立列账。 |
| 整链 Token | `500,000N` 非缓存输入加输出 Token。3 题 1,500,000，5 题 2,500,000。缓存读取进入费用账本。发送前保留最坏情况下的非缓存输入余量。 |
| 跨命令批次 | [batch-ledger.json](../../experiments/chainswe-fullchain/artifacts/batch-ledger.json) 达 $1.50 时段估算费用，或累计 5 次未对账，触发并保留停机。连续失败或限流达 3 次、认证或计费异常同样停止。 |

同一工作区的所有 `official` 命令使用同一个批次账本。中继在发请求前向 `artifacts/batch-journals/` 写入请求，在回执到达后写入 Token、`rate`、`estimated_actual_usd` 和 `standardized_1x_usd`，以整数纳美元汇总。进程中断遗留的无终态尝试计入未对账。跨调用通过独占锁防止双跑，重入时从日志重算。若遗留锁或账本记录无法核对，先由审核方核对容器和供应商回执。演练数据保存在独立的测试回执，正式账本从 $0、0 次未对账开始。

## 禁网预检

单题用时为补丁前、后两次评分之和，单位秒。各题参考补丁通过后，前题的核心测试持续通过。Babel 整链从 `#1132` 起跑，四个 PO 用例保持通过，`#1131` 得分为 7,156/7,156。Babel `#1126` 两个新用例与前题旧行为的重叠记录保留在评分原件。

| 链 | 冻结题序 | PASS | 单题评分合计秒数 | 整链评分秒数 |
| --- | --- | ---: | --- | ---: |
| Woodwork | 1001 → 1015 → 1026 | 3/3 | 3.32、5.32、4.44 | 13.21 |
| dataclasses-jsonschema | 48 → 53 → 64 → 75 → 77 | 5/5 | 0.52、0.95、0.96、1.55、1.51 | 5.63 |
| Babel | 1132 → 1126 → 1141 → 1131 → 1120 | 5/5 | 23.54、43.98、64.99、66.91、65.75 | 265.39 |

## 原始产物与复核

路径相对于本文件。工作树根为 `C:/Users/10636/Desktop/Xiao-Notes/论文/Agent任务状态管理`。

| 产物 | 路径 |
| --- | --- |
| 原交付与全部关联离线文件 | [delivery.json](../../experiments/chainswe-fullchain/artifacts/delivery.json)，[离线文件逐路径及哈希复核](../../experiments/chainswe-fullchain/artifacts/stage0-gates/prior-delivery-artifacts.json) |
| 历史封板 149 份 | [historical-seal.json](../../experiments/chainswe-fullchain/artifacts/historical-seal.json) |
| 原 8 臂 Pi 集成及逐题评分 | [smoke-accepted/summary.json](../../experiments/chainswe-fullchain/artifacts/smoke-accepted/summary.json)，各臂 `raw/` 和 `scores/` 的精确文件见逐路径清单 |
| 原中继回放 | [relay-smoke-verified.json](../../experiments/chainswe-fullchain/artifacts/relay-smoke-verified.json) |
| 13 题禁网参考补丁评分 | [preflight-verified/summary.json](../../experiments/chainswe-fullchain/artifacts/preflight-verified/summary.json)，[Woodwork](../../experiments/chainswe-fullchain/artifacts/preflight-verified/woodwork/summary.json)、[dataclasses-jsonschema](../../experiments/chainswe-fullchain/artifacts/preflight-verified/dataclasses/summary.json)、[Babel](../../experiments/chainswe-fullchain/artifacts/preflight-verified/babel/summary.json) 及同目录原始 pytest 日志 |
| 本轮新门禁 | [中继和跨调用账本](../../experiments/chainswe-fullchain/artifacts/stage0-gates/relay-smoke-verified.json)、[Pi 两种模式计时与评分](../../experiments/chainswe-fullchain/artifacts/stage0-gates/pi-smoke-verified/summary.json)、[Stage 0 汇总回执](../../experiments/chainswe-fullchain/artifacts/stage0-gates/summary.json) |
| 计划及计费复算资料 | [continue 待审 JSON](../../experiments/chainswe-fullchain/artifacts/stage0-gates/continue.pending.json)、[fresh 待审 JSON](../../experiments/chainswe-fullchain/artifacts/stage0-gates/fresh.pending.json)、[费用估算及输入](../../experiments/chainswe-fullchain/artifacts/stage0-gates/fee-estimate.json) |

## 待审命令与费用

从工作树根执行。Antigravity 审核后，将对应待审计划另存为下方的 `*.approved.json`，把 `approval` 改为 `Antigravity-reviewed`。`DEEPSEEK_KEY_FILE` 指向现有本机密钥文件。每次使用新的输出目录。两条命令共用批次账本。

```powershell
python -B experiments/chainswe-fullchain/run.py official --chain woodwork dataclasses babel --arm v0.0.0 --session-mode continue --approval experiments/chainswe-fullchain/artifacts/stage0-gates/continue.approved.json --key-file "$env:DEEPSEEK_KEY_FILE" --out experiments/chainswe-fullchain/artifacts/stage0-online-continue
python -B experiments/chainswe-fullchain/run.py official --chain woodwork dataclasses babel --arm v0.0.0 --session-mode fresh --approval experiments/chainswe-fullchain/artifacts/stage0-gates/fresh.approved.json --key-file "$env:DEEPSEEK_KEY_FILE" --out experiments/chainswe-fullchain/artifacts/stage0-online-fresh
```

费用以历史 Stage 2 相应纯净 Pi 单题的三类 Token 乘冻结题数估算，使用本地合同单价。每百万 Token 的 1× 单价分别为非缓存输入 $0.15、缓存读取 $0.003、输出 $0.60。UTC 工作日 01:00–04:00 与 06:00–10:00 采用 2×，其余时段按 1×。两个会话模式采用相同的预估输入，真实上下文增长和重试可能使账单偏离下表。

| 模式 | Woodwork 1×–2× | dataclasses-jsonschema 1×–2× | Babel 1×–2× | 三链合计 1×–2× |
| --- | ---: | ---: | ---: | ---: |
| `continue` | $0.01704–$0.03408 | $0.01859–$0.03717 | $0.01790–$0.03579 | $0.05352–$0.10704 |
| `fresh` | $0.01704–$0.03408 | $0.01859–$0.03717 | $0.01790–$0.03579 | $0.05352–$0.10704 |
| 两种模式合计 | | | | **$0.10704–$0.21408** |

## Git 现场

工作树 `C:/Users/10636/Desktop/Xiao-Notes/论文/Agent任务状态管理` 的 HEAD 为 `8b6eb8eea91443d82d30fd1d0d65ade2ef580735`。

```text
## codex/stateharness-experiment-notes...origin/codex/stateharness-experiment-notes [ahead 1]
 M docs/specification/specification.md
?? docs/specification/statesystem-v0.2.0.md
?? experiments/chainswe-fullchain/
```

| 本轮文件 | 改动 |
| --- | --- |
| `budget.py` | 新增动态配额、两种费用口径、持久化批次账本与锁。 |
| `arm.py`、`run.py`、`relay.py` | 计时和评分分离，按题缩放配额，按供应商回执对账，精确计划核验。 |
| `relay_smoke.py` | 增加隔离时段、动态门禁、两档费用、跨进程账本与锁测试。 |
| `README.md`、`stage0-preflight-packet.md` | 更新运行与审批口径。 |
| `artifacts/stage0-gates/`、`artifacts/batch-ledger.json` | 新增离线验收、估算和待审计划。 |

两份规格草稿属于既有工作。历史产物保留原文件，本轮交付为本地未提交产物。
