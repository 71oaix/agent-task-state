# ChainSWE 实验室 GPU 实验

本目录保存本地 Qwen 的整链摸底、思考对照和参数标定。运行器保留早期 Magpie 实验目录名。接入实验室 GPU 后使用 Qwen3.8-27B、Pi 1.5.2 和 65,536 Token 上下文，沿用冻结题面及独立禁网评分。各批次按实际模型、采样和预算回执解读。

| 批次 | 观察 | 对应证据 |
| --- | --- | --- |
| Magpie 接入与扩展烟测 | 留存路由鉴权阻塞、接入尝试及离线见证和中继检查。 | [初次接入](artifacts/summary.json) · [dsv4.1 鉴权回执](artifacts/dsv41-precheck.json) · [见证烟测](artifacts/witness-smoke/) |
| 本地接口探针 | Woodwork #1001 验证原生工具调用、输出字段兼容和评分链路。 | [Thinking off](artifacts/live-probe-qwen38-woodwork-1001/summary.json) · [Thinking on](artifacts/live-probe-qwen38-thinking-on-1001/summary.json) |
| Thinking off 整链摸底 | 23 臂结束，8 臂走完整链。新见证与即时投影均未激活。六个重点首题在首次压缩前已开始重复动作，其中一臂全程没有压缩。 | [批次终态](overnight-summary.json) · [逐臂补丁、轨迹和评分](artifacts/overnight/) |
| Thinking on 六臂短对照 | 六臂均遇到 8,192 Token 输出截断，均未走完整链。中继仅保留了思考字符数，无法从这批数据判定思考正文是否复读。 | [批次终态](artifacts/thinking-on-ablation/summary.json) · [历史成对审计](../../history/chainswe/thinking-on-report.md) |
| 硬思考预算与参数标定 | 单请求预算生效。方案 2 在固定起点的 Woodwork #1026 和 Babel #1132 均满分交卷。Woodwork 三题冒烟走完，#1015 未过，见证未激活。 | [标定与冒烟汇总](artifacts/param-calibration/summary.json) · [受测配置](artifacts/param-calibration/recommended-route.json) |
| 方案 2 与 Qwen 官方采样 | Woodwork #1015 用两个 seed 配对。四臂都加了输入校验、正常交卷、零截断，冻结得分均为 0/1。方案 2 未匹配报错文案，官方采样选了另一种异常类型。 | [对照配置](artifacts/param-calibration/sampling-ablation/plan.json) · [四臂结果](artifacts/param-calibration/sampling-ablation/summary.json) |

方案 2 提供有实测依据的工作配置。现有试验覆盖两个固定标定题、一次 Woodwork 完整链和一次双 seed 采样对照，尚无跨项目参数最优性或自主见证收益的证据。中继移除推理字段以兼容 Pi，跨轮传回思考尚未对照。

## 复核入口

- [单臂运行器](sprint_run.py) 固定 `/testbed`，归档 `raw/`、`provider.jsonl` 及 `scores/`。[中继](sprint_relay.py)保存请求和响应回执。标定臂另保存包含思考分片和采样参数的 `reasoning_trace.jsonl`。
- [整链调度](overnight_driver.py)与[参数标定](calibrate.py)保存设计和执行入口。旧批审批和启动条件见[历史交接](../../history/chainswe/lab-sprint-handoff.md)。
- 原始回执保存在各批本地 `artifacts/`。官方线路文件哈希见[保护清单](official-integrity-before.json)，本机归档范围和校验摘要见[归档清单](artifacts/archive-manifest-2026-12-02.json)。
