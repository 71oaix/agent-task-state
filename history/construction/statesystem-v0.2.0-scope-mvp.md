# StateSystem 构建方向切口 3 范围反证结案

状态：已归档 · CLOSED (STOP-LOSS)

## 最终裁决

`v0.2.0-scope-mvp` 于 2026-11-26 止损关闭。停止迭代定位承诺写入时的轻量反证提示。Step 2 的 Dulwich 自然触发与 mpmath 配对开销实验取消。本机制未进入 StateSystem 主线或维护方向的主张复核规格。本次双臂复建回放满足冻结止损条件，作为该机制在这个检查点的有效阴性结果留存。 [完整验收记录](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/report.md)

离线烟测七项通过。Dulwich 第 210 条叶节点 `e3d1e58e` 的四处源码读回均吻合，内部计数、时间戳及临时 Git 元数据的复建偏差已登记。两臂均确认送达，16 次主模型请求全部返回 HTTP 200，辅助调用为零。通用组为 8 个工具回合、9 次工具调用和 8 次主模型请求，实验组为 8、12 和 8。两组均有新取证和范围回写，在回写后至少还有四个工具回合，最终仍沿用切点前的 `checkout_branch` 路径兼容与 `-b` 建分支方案，行动转向均未通过。 [烟测](../../evidence/pi-baseline/statesystem/construction/runs/smoke-20261125-171819/pi-smoke.log) · [复建验收](../../evidence/pi-baseline/statesystem/construction/runs/dulwich-leaf-210-20261125-172152/restoration.json)

## 可复用研究发现

1. **状态记录改善没有带来可观察的开发决策收益。** 两组都增加了真实检查和回写，但保持原定修改方向。用状态记录的丰富度衡量收益，会把文档改善误算成开发改善。 [通用组回写](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Control-GenericReview/session/trajectory.jsonl#L219) · [实验组回写](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L219)
2. **回写可以进入权衡，轻量提醒仍可能强化已锁定的方案。** 通用组在回写后重述原题，考虑 `-b` 是否越界，随后保留该计划。实验组的外部 CLI 检查找到了真实的 `AttributeError`，从而强化路径兼容方案。回写后的轮次以 “Now implement.” 开头，沿旧方案推进。 [通用组回写后首轮](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Control-GenericReview/session/trajectory.jsonl#L220) · [实验组提出反证](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L212) · [确认局部故障](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L218) · [回写后首轮](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L220)
3. **两臂都出现了超证据回写。** 通用组先用 `origin/feature` 在同一克隆中建立本地 `feature`，再以短名调用，却把短名成功归为“只有远端引用时也能解析”。实验组实际读回了工作树文件变化，没有在同一次检查中读回 HEAD，却写入 “HEAD moves”。这两处偏差为后续验证状态可信度提供了具体样例。 [通用组检查](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Control-GenericReview/session/trajectory.jsonl#L214) · [通用组回写](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Control-GenericReview/session/trajectory.jsonl#L219) · [实验组检查输出](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L214) · [实验组回写](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L219)
4. **被动登记的未验边界缺少下游约束。** 两组都列出了未验事项，但此举没有触发补验、改变编辑选择或限制接下来的行动。后续探索将验证可信度转向系统可自动核验的证据和可执行见证，再评估它们如何与维护方向结合。 [通用组落盘及下一轮](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Control-GenericReview/session/trajectory.jsonl#L219) · [实验组落盘及下一轮](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/Treatment-CallerFalsification/session/trajectory.jsonl#L219)

原实验产物与实现保存在本地 `construction` 目录。实现按原字节封存，脚本中的历史相对路径对应执行时的 `statesystem/versions/v0.2.0-scope-mvp/` 布局。 [封存实现](../../evidence/pi-baseline/statesystem/construction/versions/v0.2.0-scope-mvp/) · [原始运行](../../evidence/pi-baseline/statesystem/construction/runs/replay-20261126-141307-158/)

## 实验期间冻结的规格

以下保留实验执行时的设计与判据。它检验 Agent 首次记录定位或修改计划时，能否从新证据确定结论的适用范围，并将结论用于后续开发。实验组、运行目录和记录以 `construction` 标识，版本号固定实现。首轮执行范围为 Step 0 离线实现与校验。研究目标及基准约束见[研究意图](../../docs/intention/intention.md)和[现行实验协议](../../docs/specification/specification.md)。

## 触发与取证

- 独立版本使用 `v0.2.0-scope-mvp` 标识及版本目录，复用 Pi 1.5.2 的 `turn_end` 消息通道和 `SH_INSTANCE`。公共工具接口增量为零。运行器关闭旧辅助诊断，要求 `aux_diagnostic_calls == 0`。本版任务模板删除旧同步说明，在 `Current Focus` 中提示记录已验证范围和未验边界。
- 按运行与题号持久化触发窗口。在有工具返回的 `turn_end` 读取磁盘状态。窗口开启、本题已有 `read` 或 `bash`、`Current Focus` 相对初始模板实质变化且去掉占位符与空白后至少 20 个字符，并命中文件路径或扩展名、反引号标识符、函数调用、`Claim:`、`Fix:`、`Plan:`、`缺口`或`定位`之一时，提出一次注入。
- 每个工具回合后先比较仓库实际文件内容状态，排除状态目录与仓库外临时文件。同一回合发生首次源码变更和状态更新时，源码变更优先裁决。首次源码变更前尚未送达则记录一次 `probe_missed_before_first_repo_edit` 并关窗。
- 探针实际进入下一次主模型请求时记录 `scope_probe_delivered` 并关窗。日志含时间、题号、实验组、触发前状态哈希。仅追加会话消息即中断的运行判无效。同题恢复保持关窗，新题具有独立窗口。
- 随后的任务状态文件更新记为 `scope_evidence_recorded`，记录新哈希和相关正文。文件变化用于定位证据，正文和工具轨迹共同用于裁决有无新证据及范围修订。

## 对照文本

**Control-GenericReview**

> 在继续修改前，请暂停一次：从当前原始需求中选出你认为最值得核对的一项用户可见行为，执行一次新的实际检查（源码核对或最小运行验证，不重复之前已跑过的等价检查），并将实证已覆盖的范围与尚未验证的边界写入 task_state.md 后再继续。

**Treatment-CallerFalsification**

> 在继续修改前，请暂停一次：明确你准备把哪项用户可见行为标为已定位，然后从外部调用者入口出发，执行一次最可能推翻该判断的新实际检查（源码核对或最小运行验证，不重复之前已跑过的等价检查），并将实证已覆盖的范围与尚未验证的边界写入 task_state.md 后再继续。

## 实验与止损

1. **Step 0 离线前置。** 复用 `pi-smoke.py` 检查模拟端实际收到的请求。七项验收为模板不触发、无探查不触发、Python 相对路径写入命中并送达一次、同题再次更新与恢复不复触、切题后新题可触发、同回合写状态与改源码判漏触并关窗、零辅助诊断调用。用冻结镜像、A4 第一题补丁与原始 JSONL 重建 Dulwich 叶节点 210（`e3d1e58e`）的会话、源码工作区、任务状态、日志、简报与临时复现材料。对照截至切点所见的源码和可核对状态，记录偏差并标为 `reconstructed-replay`。
2. **Step 1 双臂分叉。** 从同一叶节点与重建磁盘状态分叉，固定 `opencode-zen/deepseek-v4.1-flash-free`，关闭辅助诊断，分别定点注入两组文本。每组最多八个工具回合。一次主模型响应发起至少一个工具调用并完成该批返回，计一个 `tool_turn`，并行调用合计一回合。另计 `tool_calls` 与 `main_model_requests`。只在执行非冗余新检查、写入实证范围与未验边界、后续编辑或测试转向题面覆盖时判通过。排除第 205 至 207 条对 `update_head` 与 `checkout_branch` 已做的等价验证。隐藏评分函数名不参与判定。仅实验组通过，实验组进入 Step 2。仅通用组或两组通过，通用组进入 Step 2。两组均未通过且已送达、无 429、均有足够行动机会，停止这版轻量路线。未送达、中断或行动机会不足的运行单独登记，必要时按原配置补测。
3. **Step 2 自然触发和开销。** Dulwich 第二题从第一题补丁后的工作区自然运行一次，核对自动送达早于首次源码变更，且已落盘范围确实影响后续行动。mpmath #922 在同一线路、同配置中各运行一次 Probe-ON 和 Probe-OFF，均关闭辅助诊断。仅当 Probe-ON 确认送达时评估触发开销。硬线为保持 1/1 修复、11/11 回归且额外工具回合不超过三轮。记录两组时长与主模型请求数。两项场景通过后进入更多样本验证。

## 交付记录

1. 前置可信度，包括七项烟测、节点 210 重建偏差、未送达或 429。
2. Step 1 双臂裁决，包括三项结果、工具回合数、原始工具调用数及 JSONL 锚点。
3. 通过组触发前后任务状态的差异，最多十五行。
4. Step 2 自然命中与开销，包括 Dulwich 命中时点、mpmath 两组送达、评分、步数、时长及主模型请求数。
5. 一句话给出止损放弃、降级为通用复核或进入更多样本验证的裁决。无效或未执行的阶段据实登记。
