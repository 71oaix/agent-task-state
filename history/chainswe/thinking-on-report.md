# Thinking=on 短对照（6 臂）与 Thinking=off 成对审计报告

状态：已归档

本报告保留六臂短对照完成时的分析。原批次出现输出截断，报告中的假说裁决按该批范围解释。后续硬预算与采样证据见[本地实验入口](../../experiments/chainswe-magpie-sprint/README.md)。

## 1. 隔离、环境与思考激活核验

- **队列完成状态**：[summary.json](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/summary.json) 记录 `"stop": "queue_exhausted"`、`"model": "qwen3.8-27b"`、`"thinking": "on"`、`"expected_arms": 6`、`"completed": 0`（6 臂全部因触发每臂输出截断或 600s 墙钟上限终止并保存完整回执）；运行起止为 `2026-12-01T14:31:14+08:00` 至 `2026-12-01T15:24:18+08:00`（[LIVE_PROGRESS.md](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/LIVE_PROGRESS.md)）。
- **官方与历史资产隔离**：
  - [official-integrity-before.json](../../experiments/chainswe-magpie-sprint/official-integrity-before.json) 的 7 项官方脚本与账本 SHA-256 跑后核验 **7/7 零变动**；6 臂 `summary.json` 均记录 `official_hashes_verified: 7`。
  - [batch-ledger.json](../../experiments/chainswe-fullchain/artifacts/batch-ledger.json) 保持 `cost_nanos = 686156571`（`\$0.686156571`）、`unaccounted = 3`、`stop_reasons = []`。
  - 原 23 臂 [overnight-summary.json](../../experiments/chainswe-magpie-sprint/overnight-summary.json) 未受触动（`queue_exhausted`、`23` 臂、`completed = 8`）。
  - 非产物代码检索 `api.deepseek.com` 与 `DEEPSEEK_KEY_FILE` 命中 **0 处**；`docker ps -a` 无残留 `fullchain-*` / `magpie-*` 容器，无残留 `.lock` 文件；6 臂均记录 `resources_removed = true`、`leftovers = []`、`workspace_violation = false`、`network = "none"`、`online_model_calls = 0`。
- **HTTP、思考生效、截断与 64K 压缩总览**：
  - 全队列 `attempts = 309`（`main = 309`，`diagnostic = 0`），**308 次完整返回全部为 HTTP 200**（`retries = 0`，`missing_usage = 0`，`provider_auth_failed = false`，`gateway_unreachable = false`）；唯一 1 次未完成请求为 `p2-babel-v0.0.0-fresh-s1` 第 2 题命中 600s 墙钟强杀（`exit = -9`）时的 `IncompleteRead`（[provider.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.0.0-fresh-s1/provider.jsonl#L168)）。
  - 全部 6 臂累计 `reasoning_chars = 726,544`（对照 `thinking=off` 6 臂为 `0`），**6/6 臂均精确发生 1 次 `finish_reason == "length"` 且 `length_without_complete_tool_calls == true`**（每次均耗尽 `route.json` 的 `max_output_tokens = 8192`），`tool_argument_parse_errors = 1`（仅 `p2-babel-v0.0.0-fresh-s1`）。
  - **64K 上下文压缩次数**：`thinking=on` 6 臂全程 **0 次** compaction；对应 `thinking=off` 6 臂共 **6 次**（`p1-woodwork-v0.0.0` 第 1 题 2 次、`p1-babel-v0.0.0` 第 1 题 2 次、`p1-babel-v0.2.1-exp` 第 4 题 2 次）。

---

## 2. 6 臂成对对照表（`thinking=off` vs `thinking=on`）

> `thinking=off` 对照数据直接取自 `artifacts/overnight/` 对应 `p1`/`p2` `fresh s1` 原始回执（其中 `babel` 的 `v0.0.0` 与 `v0.2.1-exp` 在 23 臂队列中编号为 `p1-babel-*`，在 6 臂队列中编号为 `p2-babel-*`，二者任务序列完全相同）。

| 链 / 臂 | Thinking | 臂状态 | 完成题数 | 逐题 `fix` 与终局 `stable` | 主请求 `(cmp/att)` | Agent / Grade (s) | 总 Token `(in / cached / out)` | `reasoning_chars` (峰值) | `length` / 压缩 | 中止原因 |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| `woodwork` / `v0.0.0` | `off` | `failed` | `0/3` | `#1:0/1[inc]`; `stb=0/9` | `180 (180/180)` | `550.9 / 2.1` | `5,614,756` (`5,585,478 / 5,438,512 / 29,278`) | `0` (`0`) | `0 / 2` | `#1` 达 `main_requests=180` (`429`) |
| `woodwork` / `v0.0.0` | `on` | `failed` | `2/3` | `#1:1/1; #2:0/1; #3:0/1[inc]`; `stb=12/15` | `59 (59/59)` | `386.6 / 8.8` | `471,362` (`442,127 / 407,883 / 29,235`) | `97,436` (`35,535`) | **`1 / 0`** | `#3` `length` 无完整 tool call |
| `woodwork` / `v0.2.1-exp` | `off` | `completed` | **`3/3`** | `#1:1/1; #2:0/1; #3:1/1`; `stb=12/15` | `75 (75/75)` | `275.2 / 12.0` | `846,033` (`835,722 / 813,759 / 10,311`) | `0` (`0`) | `0 / 0` | 正常完成 |
| `woodwork` / `v0.2.1-exp` | `on` | `failed` | `2/3` | `#1:1/1; #2:0/1; #3:0/1[inc]`; `stb=12/15` | `64 (64/64)` | `607.7 / 8.4` | `879,411` (`834,046 / 790,423 / 45,365`) | `144,786` (`34,972`) | **`1 / 0`** | `#3` `length` 无完整 tool call |
| `woodwork` / `v0.1.0` | `off` | `completed` | **`3/3`** | `#1:1/1; #2:0/1; #3:1/1`; `stb=12/15` | `79 (79/79)` | `284.0 / 11.6` | `870,480` (`860,085 / 835,402 / 10,395`) | `0` (`0`) | `0 / 0` | 正常完成 |
| `woodwork` / `v0.1.0` | `on` | `failed` | `2/3` | `#1:1/1; #2:0/1; #3:0/1[inc]`; `stb=12/15` | `85 (85/85)` | `680.5 / 9.7` | `1,213,407` (`1,169,434 / 1,122,820 / 43,973`) | `133,128` (`31,385`) | **`1 / 0`** | `#3` `length` 无完整 tool call |
| `babel` / `v0.0.0` | `off` | `failed` | `0/5` | `#1:4/4[inc]`; `stb=7144/7144` | `300 (300/300)` | `492.9 / 17.8` | `10,066,460` (`10,046,170 / 9,885,787 / 20,290`) | `0` (`0`) | `0 / 2` | `#1` 重复只读耗尽 `300` 请求 (`429`) |
| `babel` / `v0.0.0` | `on` | `failed` | `1/5` | `#1:4/4; #2:1/2[inc,exit=-9]`; `stb=7148/7154` | `56 (55/56)` | `817.8 / 59.2` | `908,735` (`843,117 / 802,123 / 65,618`) | `209,427` (`29,451`) | **`1 / 0`** | `#2` req 42 `length`+`parse_err=1`，req 56 达 `600.1s` `exit=-9` |
| `babel` / `v0.2.1-exp` | `off` | `failed` | `4/5` | `#1:4/4; #2:1/2; #3:1/1; #4:1/2; #5:0/1[inc]`; `stb=7114/7165` | `300 (300/300)` | `1101.6 / 182.6` | `7,457,661` (`7,399,077 / 7,183,461 / 58,584`) | `0` (`0`) | `0 / 2` | `#5` 达 `main_requests=300` (`429`) |
| `babel` / `v0.2.1-exp` | `on` | `failed` | `0/5` | `#1:0/4[inc]`; `stb=7144/7144` | `17 (17/17)` | `257.1 / 18.7` | `237,516` (`217,930 / 199,047 / 19,586`) | `65,657` (`32,179`) | **`1 / 0`** | `#1` req 17 `length` 无完整 tool call |
| `babel` / `v0.1.0` | `off` | `failed` | `1/5` | `#1:4/4; #2:0/2[inc]`; `stb=7148/7154` | `300 (300/300)` | `478.9 / 37.3` | `6,314,342` (`6,295,204 / 6,261,530 / 19,138`) | `0` (`0`) | `0 / 0` | `#2` 达 `main_requests=300` (`429`) |
| `babel` / `v0.1.0` | `on` | `failed` | `0/5` | `#1:0/4[inc]`; `stb=7144/7144` | `28 (28/28)` | `269.2 / 18.5` | `415,662` (`395,635 / 373,181 / 20,027`) | `76,110` (`44,169`) | **`1 / 0`** | `#1` req 28 `length` 无完整 tool call |

- **6 臂汇总对比**：
  - `thinking=off`：完成 `11/24` 题（`2` 臂全通）、主请求 `1,234`、Agent 总耗时 `3,183.4s`、总 Token `31,169,732`（`output = 147,996`）、`length_finishes = 0`、compaction `6`。
  - `thinking=on`：完成 `7/24` 题（`0` 臂全通）、主请求 `309`、Agent 总耗时 `3,018.9s`、总 Token `4,126,093`（`output = 223,804`，`reasoning_chars = 726,544`）、`length_finishes = 6`、compaction `0`。

---

## 3. 三项核心假说裁决

### H1（裸 Pi 止环）：**成立，但被 8K 输出截断与 600s 超时打断**

- **已核验事实**：
  - 在 `thinking=off` 下，裸 Pi（`v0.0.0`）在两链均卡死在第 1 题：
    - `woodwork`：`p1-woodwork-v0.0.0-fresh-s1` 在 `#1001` 消耗 `180` 请求、`550.9s`、触发 `2` 次 compaction，获 `fix = 0/1`（[trajectory.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/overnight/p1-woodwork-v0.0.0-fresh-s1/raw/01/trajectory.jsonl#L370) 以 `429` 截断）。
    - `babel`：`p1-babel-v0.0.0-fresh-s1` 在 `#1132` 虽已改通 `fix = 4/4`，却连续执行 265 次 `git show ... | sed -n` 至耗尽 `300` 请求（[trajectory.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/overnight/p1-babel-v0.0.0-fresh-s1/raw/01/trajectory.jsonl#L598-L610)）。
  - 开启 `thinking=on` 后，裸 Pi（`v0.0.0`）彻底摆脱第 1 题死循环：
    - `woodwork`：[p1-woodwork-v0.0.0-fresh-s1](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.0.0-fresh-s1/summary.json) 第 `#1` 题以 `130.7s`、`28` 次工具调用、`fix = 1/1`、`stable = 9/9` 正常收工（[01/trajectory.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.0.0-fresh-s1/raw/01/trajectory.jsonl#L62) `stop`）；第 `#2` 题 `99.5s`、`21` 次工具调用收工（`fix = 0/1`）；推进至第 `#3` 题（`#1026`）第 `59` 次请求因 `reasoning_chars = 35,535` 吃满 `output = 8,192` 触发 `finish_reason = "length"` 中止（[provider.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.0.0-fresh-s1/provider.jsonl#L177)）。
    - `babel`：[p2-babel-v0.0.0-fresh-s1](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.0.0-fresh-s1/summary.json) 第 `#1` 题以 `217.6s`、`35` 次工具调用、`fix = 4/4`、`stable = 7144/7144` 正常收工（[01/trajectory.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.0.0-fresh-s1/raw/01/trajectory.jsonl#L73) `stop`）；进入第 `#2` 题（`#1126`）在 req 42 遭遇 `length` 截断并附带 1 次 `tool_argument_parse_errors`（[provider.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.0.0-fresh-s1/provider.jsonl#L126)），随后继续运行至 req 56 触发 `600.1s` 墙钟强杀（`exit = -9`，[provider.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.0.0-fresh-s1/provider.jsonl#L168)，结束时 `#2` 已获 `fix = 1/2`）。

### H2（27B 协议破零激活）：**Witness 协议首次破零激活且零误报，但 `anchors.json` / JIT 仍为 `0` 命中**

- **已核验事实**：
  - `woodwork v0.2.1-exp`（`thinking=on`）：
    - 在第 `#2` 题（`#1015`），模型主动遵循 `INTEGRATED_STATE.md` 写入 `/testbed/system_state/witnesses/test_init_series_validation.py` 与 `/testbed/system_state/claims.json` 并自测通过（[02/trajectory.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.2.1-exp-fresh-s1/raw/02/trajectory.jsonl#L84-L91)）。
    - 跨题冻结至第 `#3` 题时，[witness-registration.json](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.2.1-exp-fresh-s1/raw/03/witness-registration.json) 录得 `active = ["init-series-validates-input"]`（`rejected = []`）；[03/witness.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.2.1-exp-fresh-s1/raw/03/witness.jsonl#L1-L5) 证实 `phase = "start"` 执行 1 次并 `verdict = "PASS"`（`model_calls = 0`），`batch` x3 与第 5 行的 `settle` 均为 `VALID / PASS`，**假 `WITNESS_ERROR` 为 0、无假拦门**。
    - 然而模型在 `#01`–`#03` 均未写入 `anchors.json`（第 `#2` 题 [trajectory.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.2.1-exp-fresh-s1/raw/02/trajectory.jsonl#L26) 中仅出现过 `cat /testbed/INTEGRATED_STATE.md` 的读取文本），因此全臂 `[StateSystem JIT]` 命中仍为 **0**。
  - `babel v0.2.1-exp`（`thinking=on`）：
    - 在第 `#1` 题第 `17` 次请求即因 `reasoning_chars = 32,179` 吃满 `8,192` token 触发 `length` 中止（[provider.jsonl](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.2.1-exp-fresh-s1/provider.jsonl#L51)），未能进入注册阶段；`witness-registration.json` 为 `{"active": [], "rejected": []}`，`claims.json` / `anchors.json` / `witnesses` / `[StateSystem JIT]` / `WITNESS_ERROR` 均为 `0`。

### H3（时延 / 64K 压缩代价与默认开关建议）：**核心致命瓶颈不是 64K 压缩（0 次），而是 `max_output_tokens = 8192` 被长思考吃满引发的 100% 截断失活**

- **已核验事实与根因**：
  - **64K 上下文压缩并非瓶颈**：由于几乎所有 `thinking=on` 臂都在 17–85 次请求内被 `length` 截断，6 臂 `compactions = 0`（反而 `thinking=off` 出现过 6 次 compaction）。
  - **真正的结构性失败机制是单轮 `output = 8,192` token 上限 + 推理耗时膨胀**：
    - `qwen3.8-27b` 开思考后单题壁钟显著放大（如 `woodwork #1001`：在 `v0.2.1-exp` 上从 `90.2s` 增至 `167.2s`，在 `v0.1.0` 上从 `94.5s` 增至 `394.9s`；`woodwork #1015` 在 `v0.2.1-exp` 上从 `73.1s` 暴涨至 `348.6s`）。
    - 更致命的是，**6/6 臂无一例外地在某一轮将全部 `8,192` output token 消耗在 `reasoning_content`（`29,451`–`44,169` 字符）中**，导致在未吐出有效工具调用前被截断（[woodwork-v0.0.0](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.0.0-fresh-s1/provider.jsonl#L177)、[woodwork-v0.2.1-exp](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.2.1-exp-fresh-s1/provider.jsonl#L192)、[woodwork-v0.1.0](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p1-woodwork-v0.1.0-fresh-s1/provider.jsonl#L255)、[babel-v0.2.1-exp](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.2.1-exp-fresh-s1/provider.jsonl#L51)、[babel-v0.1.0](../../experiments/chainswe-magpie-sprint/artifacts/thinking-on-ablation/arms/p2-babel-v0.1.0-fresh-s1/provider.jsonl#L84)）。这使得 `woodwork v0.2.1-exp` 与 `v0.1.0` 从 `OFF` 的 `3/3`（`2/3` 题全过）倒退为 `2/3` 中断，`babel v0.2.1-exp` 从跑完 4 题倒退为死在第 1 题第 17 步。
- **工程建议（当前批量 & 切换 Gemma 4）**：
  1. **当前 `qwen3.8-27b`（`64K ctx / 8K max_output_tokens / 600s question_seconds`）本地批量实验**：**必须保持默认 `thinking=off`**；在当前网关/输出上限配置下开 Thinking 会造成 100% `length` 早夭且总得分全面倒退。
  2. **若未来重测 Thinking 或切换至 Gemma 4**：
     - **先默认以 `thinking=off` 跑通探针建立无截断基线**，切勿直接全量开 Thinking 跑多题长链；
     - 若需启用 Thinking，必须先通过配置治理消除 8K 输出截断与墙钟挤压：**放宽 `max_output_tokens`（或设置硬性 `reasoning_budget` 封顶，保证工具调用有充足输出余量）并复核单题 600s 墙钟上限**，在 `Woodwork #1001` 与至少 1 条长链探针均满足 `length_without_complete_tool_calls == 0` 后，再决定是否作为批量默认配置。
