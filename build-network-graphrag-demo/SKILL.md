---
name: build-network-graphrag-demo
description: Rigorously execute and land a Network GraphRAG / Network Digital Twin demo from `deep-research-report.md`. Use when Codex needs to scope, sequence, or implement a 2-4 week prototype with containerlab, FRR, NetBox, Neo4j, Qdrant, Batfish, gNMI, BGP/BGP-LS, SR-TE/PCEP, overlay modeling, evidence-backed explanations, weekly acceptance gates, or strict de-scoping. 中文触发包括：基于 research 落地 demo、按周推进 Network GraphRAG 原型、严格执行网络图谱 demo。
---

# 严格落地 Network GraphRAG Demo

## 先对齐

1. 先读取 `../论文与参考材料/研究报告/deep-research-report.md` 的 `执行摘要`、`图数据模型与摄取流水线`、`架构选型、扩展性与安全`、`四周可执行实施计划`、`可视化、自然语言交互与优先清单`。
2. 先冻结首版技术栈为 `containerlab + FRR + NetBox + Neo4j + Qdrant + Batfish + gNMIc/gnxi + Cytoscape.js`。
3. 先把首版目标限定为“可展示、可复现、可测试”的闭环，不追求全协议、全厂商、全生产化。
4. 先判断当前工作属于哪一阶段，再动手实现。
5. 先通过当前阶段验收，再进入下一阶段。

## 不可违反的原则

- 把系统视为“分层网络数字孪生 + GraphRAG 接口”，不要视为“LLM 网络控制器”。
- 先做闭环，再补协议完备性。
- 分离意图/静态状态与观测/运行状态，不要把 NetBox 期望值和 telemetry、BGP update 混成一个真相源。
- 把 LLM 限定为意图理解、查询编排、证据整合和自然语言解释。
- 把路径计算、影响分析、配置验证和差分交给图查询、图算法和 Batfish。
- 把 `STT` 限定为 schema 和知识层对象，优先用 `VXLAN` 或 `Geneve` 实现 live overlay。
- 默认只开放读与仿真；任何真实控制面写操作都要先拿到显式批准。
- 为所有动态关系或状态附加 `valid_from`、`valid_to`、`source`、`confidence`。
- 用显式证据链接保存解释来源，避免黑盒回答。

## 首版 demo 收敛定义

- 回答当前拓扑、BGP reachability 和当前路径问题。
- 解释路径为什么变化，而不是只返回结果。
- 对链路故障或 BGP withdraw 运行 what-if，返回受影响的 prefix、tunnel 或业务对象。
- 展示拓扑变化、事件时间线和 overlay 关系。
- 给出引用图事实、遥测、文档或仿真结果的解释。
- 在统一 UI 中连通拓扑视图、路径视图、时间线视图和证据视图。

## 不算完成的情况

- 只有向量检索聊天机器人，没有可查询图状态。
- 只有静态拓扑图，没有事件回放和变化解释。
- 只有 LLM 文本答案，没有确定性证据链。
- 只有协议接入，没有路径查询、影响分析或 Batfish 差分。
- 只有演示稿、截图或 notebook，没有可复现的 demo 路径。

## 数据模型硬约束

- 第一阶段至少落下 `Device`、`Interface`、`Link`、`PeerSession`、`Prefix`。
- 第三阶段补齐 `SRPolicy`、`CandidatePath`、`PCE`、`PCC`、`Tunnel`、`TelemetrySample`、`Event`、`SimulationResult`、`DocumentChunk`。
- 至少保留 `HAS_INTERFACE`、`CONNECTED_TO`、`PEERS_WITH`、`ADVERTISES`、`BEST_PATH_TO`、`USES_SID`、`STEERS_TRAFFIC_TO`、`TUNNELS_OVER`、`AFFECTS`、`EXPLAINS`。
- 固定实体 canonical ID，版本化状态，让时间变化主要体现在边或状态记录上。
- 将摄取拆成 `static`、`event`、`materialized snapshot` 三层。
- 把 `EXPLAINS` 作为一等关系，明确把自然语言解释连接到图证据、文档证据和仿真证据。

## 阶段 0：冻结范围

- 采用 research 里的建议代码结构作为默认骨架：`lab/`、`ingest/`、`graph/`、`docs_kb/`、`rag/`、`api/`、`frontend/`、`sim/`、`tests/`。
- 固定首轮必保组件：`containerlab`、`FRR`、`NetBox`、`Neo4j`、`Qdrant`、`Batfish`、`gNMIc/gnxi`、`Cytoscape.js`。
- 明确首轮非目标：`JanusGraph`、`OpenBMP`、真实厂商镜像接入、live `STT` dataplane、多租户扩展、高可用和生产级治理。
- 固定首轮必须回答的自然语言问题，再围绕这些问题倒推实现。
- 优先产出代码、测试、fixture 和 demo 脚本；只有在复现性或验收需要时才补轻量文档。
- 在范围没有冻结前，不要并行扩散到额外协议或替代架构。

## 第一阶段：搭起最小可运行链路

- 用 `containerlab` 拉起一个 4 到 6 节点的 `FRR` 拓扑，并补 1 到 2 个 host namespace。
- 启动 `NetBox`、`Neo4j`、`Qdrant` 和 API 骨架。
- 实现 `import_topology`，从 NetBox 或拓扑 YAML 导入静态拓扑。
- 实现 `import_bgp_snapshot`，从 FRR 或 GoBGP 的 JSON、CLI 输出导入当前 BGP 状态。
- 实现 `query_path`，至少回答固定格式的路径问题。
- 把图查出来、画出来、通过 API 返回出来，再谈实时。
- 只有在“能查图、能画图、能回答静态路径问题”成立后，才进入下一阶段。
- 如果 BGP 接入暂时卡住，就先用保存的 JSON snapshot 把图、API 和 UI 跑通，不要卡死整个 demo。

## 第二阶段：补动态事件和 overlay

- 用 `ExaBGP` 或 `GoBGP` 制造 controlled `announce`、`withdraw` 和简易异常事件。
- 为事件流补 replay 能力，优先接受 synthetic 事件、MRT 文件或 `BGPStream` 数据。
- 用 Linux `ip link` 或 `Open vSwitch` 接一条 `VXLAN` 和一条 `Geneve` 演示链路。
- 把 overlay 作为 `Tunnel` 实体写入图，并建立 underlay 到 overlay 的显式关系。
- 把 `STT` 只作为 `Tunnel(type=stt)` 的 schema 和文档知识对象接入，不强求 live dataplane。
- 只有在“事件能改变图、图能驱动 UI 更新、overlay 能在图里被查询和展示”成立后，才进入下一阶段。
- 如果时间吃紧，就先推迟 `OpenBMP` 和完整 `BMP` pipeline，保留 controlled event injection 和 replay。

## 第三阶段：补 SR-TE、telemetry 和仿真解释

- 用 `FRR pathd` 和相关 `PCEP` 能力，把 `PCE`、`PCC`、`SRPolicy`、`CandidatePath`、session state 放入图中。
- 用 `gnxi gNMI target` 或其他 mock target 跑通 `Subscribe` 链路，不等待真实厂商镜像。
- 用 `gNMIc` 或 `Telegraf` 收集最小 telemetry，并归一化为图事件。
- 至少覆盖接口状态、计数器或 BGP session flap 这类能驱动解释的 telemetry。
- 接入 `Batfish` 差分分析，把仿真结果写成 `SimulationResult` 和 `AFFECTS`、`CHANGES_PATH_TO` 类关系。
- 只有在“至少一条 telemetry 流可用、至少一个 SR policy 可查询、至少一个 what-if 能返回差分结果”成立后，才进入下一阶段。
- 如果 `PCEP` 或 `SR-TE` live 行为受限，就先静态建模并保住查询、可视化和解释链，不要因此放弃整个第三阶段。

## 第四阶段：收敛自然语言交互和证据链

- 把交互严格拆成 `NL -> intent classification -> deterministic plan -> graph/sim/doc execution -> evidence collection -> answer generation`。
- 让 GraphRAG 负责协议知识、运维知识和解释知识，不要让它替代实时拓扑构建。
- 在 UI 中同时保留拓扑视图、路径视图、时间线视图和证据视图。
- 在回答中明确展示引用到的图实体、事件、文档 chunk 和仿真结果。
- 把下面 5 个问题当作首轮端到端用例：
- `显示 R1 到 10.0.3.0/24 现在走哪条路径，为什么？`
- `如果 R2-R4 断了，哪些 prefix 和 tunnel 会受影响？`
- `为什么 14:02 之后业务流量开始绕行？`
- `这个 SR policy 为什么没有被选中？`
- `当前有哪些 overlay tunnel，分别覆盖哪些业务？`
- 只有在这 5 类问题都能得到带证据的回答后，才把 demo 视为落地。
- 如果时间不足，就缩小自然语言表述的多样性，但不要牺牲确定性规划和证据展示。

## 测试和验收

- 维持四层测试：单元测试、集成测试、差分测试、端到端测试。
- 用单元测试覆盖 parser、normalizer、canonical ID、graph upsert、query builder。
- 用集成测试覆盖 lab 启动、BGP 收敛、gNMI subscription、Neo4j 和 Qdrant 写入。
- 用差分测试覆盖链路 down、BGP withdraw、SR policy 变化前后的图结果与 Batfish 结果一致性。
- 用端到端测试直接验证自然语言问题、API 结果、UI 高亮和证据链。
- 用 `lint-and-unit`、`integration-lab`、`e2e` 作为最小 CI 骨架。
- 在测试没有通过，或没有明确记录例外原因前，不要宣布阶段完成。

## 失速时的降级顺序

- 先砍 `OpenBMP`、`JanusGraph`、真实厂商 telemetry、分布式 collector、多租户和生产高可用。
- 再砍次要协议细节和高级 UI 美化。
- 不要砍核心图 schema、BGP snapshot、controlled event injection、gNMI mock、Batfish 差分、证据视图和 5 个端到端问题。

## 需要补读时

- 遇到协议语义不清时，回读 `../论文与参考材料/研究报告/deep-research-report.md` 的协议与标准优先表。
- 遇到图建模摇摆时，回读 `图数据模型与摄取流水线`。
- 遇到范围膨胀时，回读 `目标 demo 的收敛定义` 和四周计划。
- 遇到可视化取舍时，回读 `推荐的可视化与系统行为`。