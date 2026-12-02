# Agent 项目语义状态管理研究

本项目研究 Coding Agent 如何构建、维护和使用软件项目知识，以及这些能力能否改善开发正确率和效率。代码、测试和产物提供事实基础，目标、决策、依赖及有出处的判断提供决策依据。系统支持持久化、查询和核验，Agent 在开发中形成判断、采取行动并把新证据写回项目。

**主协议采用逐题揭示、保留同一会话。** 完整链运行器也支持逐题重开会话，用于观察外部状态交接。每题分别记录是否正常交卷、当前修复以及对前题和已有行为的影响。比较对象包括纯净 Pi、作者版 StateHarness 和多代 StateSystem。见[研究意图](docs/intention/intention.md)和[实验协议](docs/specification/specification.md)。

**目前已有单题机制探查、官方线路整链回执和本地 GPU 参数对照。** 本地 Qwen 已验证有硬思考预算的配置可以正常走完 Woodwork 三题，见证却未自主激活。现有证据支持运行与评分口径，尚未证明新版状态机制能稳定改善修复。按线路查阅[单题与官方线路实验](experiments/chainswe-fullchain/HANDOVER_INDEX.md)、[本地 GPU 实验与结果](experiments/chainswe-magpie-sprint/README.md)和[现有实现](docs/implementation/implementation.md)。

StateHarness 提供学术与实验参照，DSH 提供真实工程材料，LongHorizon-Harness 提供独立验收与目标推进的参照。原始来源与复现边界见[调研记录](docs/survey/project-semantic-state/survey.md)。

旧 Change Graph 和双视图设计已[归档](history/design/change-graph-task-state/)。T12 与[离线检查器](tools/work-operation-checks/README.md)保留为规则及案例积累，真实工程材料仍通过 [DSH 历史地图](experiments/dsh-process/dsh-work-history.html)和[已有记录分析](docs/intention/recorded-work-review.md)可查。
