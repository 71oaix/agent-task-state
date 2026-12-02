# 实验室 GPU 完整链实验交接

状态：已被取代 → ../../experiments/chainswe-magpie-sprint/README.md

本交接记录对应早期 23 臂队列启动。历史队列已结束。

本目录使用实验室 SSH 隧道 `http://127.0.0.1:18080/v1`。每臂先核对模型目录中的 `qwen3.8-27b`、65,536 上下文和 Q4_K_M 量化，并记录 `mtp4-27b-64k-q8` 配置、MTP、采样参数与 Thinking 设置。主请求与 SH 诊断共用串行中继。隧道默认使用占位凭据，实验室启用鉴权时可设置 `LLAMA_SPRINT_API_KEY`。

## 批量启动

Antigravity 核验 [Woodwork #1001 活体探针](../../experiments/chainswe-magpie-sprint/artifacts/live-probe-qwen38-woodwork-1001/summary.json) 的 `probe_passed` 后，从仓库根启动 23 臂串行队列。各臂沿用单题 600 秒、整链题数乘以 450 秒和 60 次主请求的上限，禁网评分时间单列。

```powershell
python -B experiments/chainswe-magpie-sprint/overnight_driver.py --deadline none --validated-probe experiments/chainswe-magpie-sprint/artifacts/live-probe-qwen38-woodwork-1001/summary.json
```

续跑在同一命令末尾加 `--resume`，保留已完成臂和中断回执。每臂清理后更新 `LIVE_PROGRESS.md`。队列结束或接收 Ctrl+C 时写入 `overnight-summary.json`。强制关闭若留下旧锁，由接手方先核对进程和 `magpie-sprint-*` 容器，再处理锁。

## 工程与回执

| 文件 | 用途 |
| --- | --- |
| `route.json`、`sprint_relay.py` | 锁定实验室路由，关闭 Thinking，保留工具消息，逐次记录尝试、回执与最多六次退避。 |
| `sprint_run.py`、`sprint_arm.py`、`sprint_support.py` | 隔离运行、冻结评分器只读复用、禁网评分和本臂资源清理。 |
| `v0.2.1-exp/` | 独立见证结果通道、噪声日志、精简登记指引及 JIT 相关性过滤。 |
| `overnight_driver.py` | 四阶段固定队列，支持截止、续跑及连续三臂网关故障停机。 |
| `witness_smoke.py`、`relay_smoke.py` | 三镜像见证和拦门回归，以及退避和用量回归。 |
| [活体探针请求回执](../../experiments/chainswe-magpie-sprint/artifacts/live-probe-qwen38-woodwork-1001/provider.jsonl) | 用量、Thinking 关闭请求的原始响应字段和重试记录。 |
