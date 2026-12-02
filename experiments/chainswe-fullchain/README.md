# ChainSWE 冻结整链运行器

`run.py` 以冻结主链题序启动一个可写 `/testbed` 容器，每题只送入当题题面。每次交卷保存累积 `chain.patch`、增量 `delta.patch`、起止树及补丁哈希，然后把累积补丁交给另一个禁网 Docker 容器独立评分。评分器恢复冻结测试并记录当前修复分、当前旧行为分和所有前题的修复及旧行为分。评分结果、参考补丁和未来题面留在 Pi 容器外。

| 模式 | 继承内容 |
| --- | --- |
| `--session-mode continue` | 同一 Pi 会话 ID 与其原始 JSONL，保留自然上下文和压缩事件。 |
| `--session-mode fresh` | 新 Pi 会话 ID，延续代码树和本臂外部状态。上一题会话与临时目录清除，原始回执归档在宿主机。 |

离线验收从仓库根运行，每个 `--out` 采用新目录。

当前靶场为 Woodwork、Babel 和 Dulwich。dataclasses-jsonschema 保留离线查证入口。Dulwich 的 Pi 镜像由冻结评分镜像和本机 Pi 1.5.2 工具层派生，构建配方见 [Dockerfile.dulwich](Dockerfile.dulwich)。评分和 Pi 容器都以原始冻结提交开始，在容器内归一到 `/testbed`。

```powershell
python -B experiments/chainswe-fullchain/run.py smoke --out experiments/chainswe-fullchain/artifacts/reproduce-smoke
python -B experiments/chainswe-fullchain/run.py preflight --out experiments/chainswe-fullchain/artifacts/reproduce-preflight
python -B experiments/chainswe-fullchain/run.py smoke --chain dulwich --arm v0.0.0 SH v0.2.0-integrated --out experiments/chainswe-fullchain/artifacts/reproduce-dulwich-smoke
```

烟测默认在两种会话模式上各运行纯净 Pi 和 SH 两题。`--arm v0.0.0 SH v0.1.0 v0.2.0-integrated` 补验两代 SS，合体臂还核验前题登记的见证在后题实际执行。一份合计 `summary.json` 指向各臂的 `raw/trajectory.jsonl`、`raw/events.jsonl`、`raw/provider.jsonl`、`raw/diagnostic.jsonl`、`raw/workspace-hashes.jsonl`、逐题快照和 `scores/*/summary.json`。这些自包含产物放在本地忽略目录。实验索引见 [HANDOVER_INDEX.md](HANDOVER_INDEX.md)。

线上运行由 Antigravity 审核。先用 `run.py plan` 为当轮生成待审 JSON，再由 `run.py official` 检查链、臂、会话模式及配额是否与已审核 JSON 完全相符。线路固定为官方 `deepseek-flash`，关闭思考。已结束批次及其审批包见[结果索引](HANDOVER_INDEX.md#官方线路整链回执)。

单题 Agent 与工具执行上限 600 秒。N 题臂的上限为 450N 秒 Agent 时间、60N 主模型逻辑请求、500,000N 非缓存输入加输出 Token。独立评分在每题快照后同步执行，另计 `grade_wall_seconds`。缓存读取单列，对标准化费用和时段估算费用均计费。中继最多两次短退避，供应商尝试和诊断另列。

所有正式命令共享 `artifacts/batch-ledger.json` 和 `artifacts/batch-journals/`。中继发请求前持久化尝试，并在供应商回执到达后持久化金额和计费倍数。新命令持独占锁重算累计费用与未对账次数。累计实际时段估算达到 $1.50 或未对账达 5 次时停止。单臂连续失败或限流达 3 次、认证或计费异常也会锁住批次。异常退出如遗留 `batch-ledger.lock`，先核对容器及供应商回执，再由审核方处置。

合体臂的可执行见证从当臂真实完成题目的 `system_state/` 登记，在下一题激活，见 [INTEGRATED_STATE.md](INTEGRATED_STATE.md)。原扩展的 5 秒子进程、只读副本、低权限进程组及源码完整性机制继续使用。参考解与隐藏评分断言只在评分容器内。
