# 面向自然语言驱动动态网络图的 Network GraphRAG 深度研究报告

## 执行摘要

“Natural-Language Driven Dynamic Network Graph”最适合被理解为一个**分层系统**，而不是单一数据库或单一 LLM 应用：底层用协议与遥测把网络的**结构、控制平面、转发路径与实时状态**变成事件流；中间层把这些事件沉淀为**时态图模型**；上层再把**图查询、文档检索、仿真/验证**与自然语言解释组合起来。对于你要做的“Network GraphRAG”，最关键的不是把 GraphRAG 硬套到网络上，而是把 **BGP/BGP-LS、SR-TE/PCEP、遥测、Overlay、配置源-of-truth、what-if 验证**组织成一条可解释的数据与决策链。BGP 提供全局可达性与路径传播语义，BGP-LS 提供拓扑与 TE 属性，SR Policy 与 PCEP 提供显式路径与控制意图，gNMI/OpenConfig 与 YANG-Push 提供状态订阅，VXLAN/Geneve/STT 则让 overlay 成为图中的一等对象。citeturn0search0turn0search5turn0search2turn0search3turn1search0turn1search1turn1search2turn1search6turn1search3

如果目标是在 Linux 环境里 **两到四周做出一个像样 demo**，最优先、成功率最高的路线不是“一次性把所有协议全打通”，而是先做一个**可演示的闭环**：用 containerlab/FRR/GoBGP 或 ExaBGP 建一个可控实验网络，借助 FRR 的 BGP-LS 与 pathd/PCEP 支持表达控制平面与 SR-TE 路径，用 NetBox 提供静态源-of-truth，用 gNMIc、gnmi-gateway 或一个轻量 gNMI target 提供 telemetry 接口，再把结构化图数据写入 Neo4j、把协议文档/配置说明/故障手册写入 Qdrant，最后由 FastAPI + Cytoscape.js/React 前端提供**实时拓扑观察、路径重算、what-if 变更、自然语言问答与解释**。Batfish 应当作为“仿真/验证后端”接入，而不是替代实时图。citeturn6search0turn6search14turn21search1turn14search4turn13search7turn23search3turn11search0turn8search0turn8search6turn13search0

从研究与工程价值看，最有含金量的设计原则有三条。第一，**把“意图/计划状态”与“观测/运行状态”分层存储**，避免把 NetBox 或配置期望与实时 telemetry/BGP update 混成一个图。第二，所有边和状态都应当**带时间、来源、置信度和可回放事件序列**，这样系统才能支持“实时观察变化”“回放变更影响”“解释为什么绕路了”。第三，LLM 最适合做 **意图理解、查询编排、证据整合与自然语言解释**；而拓扑计算、路径选择、影响分析、配置验证不应交给模型“猜”，而应交给图查询、算法和 Batfish/PCEP/策略逻辑来完成。Batfish 的“what-if”分析与配置验证、BGPStream/OpenBMP 的 BGP 事件分析、Network Digital Twin 与 Intent-Based Networking 的研究路线，和 Microsoft GraphRAG 的结构化检索思路，恰好构成了这套系统的理论骨架。citeturn3search13turn3search4turn20search5turn20search3turn20search4turn22search2turn5search6turn9search10

对于协议优先级，建议按 **BGP → BGP-LS/BMP → SR-TE/SR Policy → PCEP → gNMI/OpenConfig/YANG-Push → VXLAN/Geneve → STT** 的顺序学习与接入。原因很简单：前四者定义了“网络图如何形成、变化以及如何被显式控制”，而后几者决定“状态如何实时到达”和“overlay 如何被建模”。其中 STT 仍然主要以过期 Internet-Draft 的形式存在；相比之下，VXLAN 与 Geneve 既有正式 RFC，也有更成熟的实际工程落地与工具生态。因此，在短期 demo 里，更合理的做法是**把 STT 先作为图中的 overlay 类型与文档知识对象建模**，而把 live dataplane 实现优先放在 VXLAN/Geneve。citeturn1search3turn1search2turn1search6turn24search1turn24search2

## 协议、规范与厂商文档基线

BGP、BGP-LS、SR-TE、PCEP、遥测与 overlay 协议之间并不是并列关系。它们在系统里的职责是分层互补的：BGP/MP-BGP 贡献路由与传播语义，BGP-LS 抽取 topology/TE database，SR Architecture 与 SR Policy 提供源路由与 candidate path 语义，PCEP 连接 PCC/PCE 并承载路径计算与 LSP 生命周期，gNMI/OpenConfig 与 YANG-Push 提供配置和 state/telemetry 的现代订阅接口，VXLAN/Geneve/STT 则把虚拟网络边、VNI、VTEP 与隧道 metadata 变成图上的实体。citeturn0search0turn15search2turn0search5turn15search1turn0search2turn0search3turn1search0turn1search1turn1search5turn1search2turn1search6turn1search3

### 协议与标准优先表

| 主题 | 为什么重要 | 你在系统里要抓的核心对象 | 首选规范 |
|---|---|---|---|
| BGP-4 | 跨 AS 可达性与路径传播基础；天然适合构造成 prefix、AS、peer、best-path 图 | AS_PATH、NEXT_HOP、LOCAL_PREF、MED、peer、prefix、withdraw | RFC 4271 citeturn0search0 |
| MP-BGP | 为 EVPN、VPNv4、BGP-LS 等地址族提供扩展框架 | AFI/SAFI、MP_REACH_NLRI、MP_UNREACH_NLRI | RFC 4760 citeturn15search2 |
| BGP-LS | 把 link-state/TE 信息从路由器暴露给外部 consumer，是动态拓扑图的黄金数据源 | Node/Link/Prefix descriptors、TE metric、带宽、SRLG | RFC 9552 citeturn0search5 |
| BGP-LS for SR | 把 SR 相关信息经 BGP-LS 携带出来，便于把 SID/adjacency/prefix SR 属性映射到图模型 | SR capabilities、SID、MSD 等 | RFC 9085 citeturn18search7 |
| BMP | 以低侵扰方式观测 BGP 会话与 route views，适合事件流与历史回放 | peer up/down、route monitoring、BGP updates | RFC 7854 citeturn15search0 |
| SR Architecture | 定义 segment、source routing 与 per-flow state only at ingress 的基本思想 | Segment、SID、headend、active segment | RFC 8402 citeturn15search1 |
| SR Policy | 定义 `(headend, color, endpoint)` 与 candidate path/segment list，是 SR-TE 图建模的锚点 | color、endpoint、candidate path、segment list、BSID | RFC 9256 citeturn0search2 |
| PCE 架构 | 解释为什么路径计算需要外部计算实体，适合“自然语言 → 受约束路径”场景 | PCE、PCC、多域/多层路径计算 | RFC 4655 citeturn22search1 |
| PCEP | PCC 与 PCE 的基础协议；Network GraphRAG 的“算路控制面接口” | PCReq、PCRep、notification、session | RFC 5440 citeturn0search3 |
| Stateful PCE | 让 PCE 能掌握 LSP state，而不只是无状态算路 | LSP state、delegation、synchronization | RFC 8231 citeturn18search0 |
| PCE-initiated LSP | 允许 PCE 发起 LSP setup，适合自动化与 closed-loop 控制 | PCE-initiated LSP lifecycle | RFC 8281 citeturn18search5 |
| PCEP for SR | 把 SR TE path constraints 与 stateful PCE 结合 | SR path constraints、SR LSP | RFC 8664 citeturn18search2 |
| gNMI | 高性能、双向、安全的配置与 telemetry 接口 | Get/Set/Subscribe、ONCE/STREAM/POLL、JSON_IETF/Proto | OpenConfig gNMI Spec citeturn19search0 |
| gNMI 安全 | 指定 gRPC 通道安全、认证与授权要求；对生产系统是硬约束 | TLS/mTLS、authorization、accounting | OpenConfig gNMI Authentication citeturn19search4 |
| YANG Notifications / YANG-Push | 标准化订阅事件流与 datastore updates | configured subscriptions、dynamic subscriptions、datastore updates | RFC 8639 / RFC 8641 citeturn1search1turn1search5 |
| VXLAN | 最成熟的 L2 over L3 overlay 之一，适合 day-1 overlay demo | VNI、VTEP、overlay edge | RFC 7348 citeturn1search2 |
| Geneve | 更灵活的 overlay header，适合需要携带 metadata 的场景 | VNI、options、metadata | RFC 8926 citeturn1search6 |
| STT | overlay 历史与概念依然值得建模，但在今天更适合文本知识层与兼容层 | tunnel endpoint、TCP-like header、offload-oriented design | draft-davie-stt citeturn1search3 |

### OpenConfig 与厂商文档的实践价值

OpenConfig 公开发布了大量 vendor-neutral YANG 模型，其中与你的系统直接相关的包括 `openconfig-bgp`、`openconfig-bgp-rib`、`openconfig-network-instance`、`openconfig-network-instance-srte-policy`、`openconfig-pcep`、`openconfig-telemetry` 等；这意味着你完全可以把图模型的“字段语义”尽量建立在标准 YANG path 之上，而不是自造字段名。citeturn17search2turn17search14turn21search3turn22search7

Cisco 文档很适合补“协议如何上机”：其 IOS XR 文档直接把 BGP-LS 描述为**为增强拓扑可视化分发 IGP link-state information**；SR-TE 配置文档则明确说明 SR-TE policy 通过 SID list steering traffic，不必走 IGP shortest path。Juniper 文档更适合补 OpenConfig/gNMI 的设备侧实践，包括 Junos Telemetry Interface、ON_CHANGE heartbeat、OpenConfig-to-Junos 映射。Arista TerminAttr 文档则说明 EOS 可通过 TerminAttr 向第三方应用以 gNMI 方式输出 streaming telemetry。对于 demo，这三类文档的价值不是让你选择某一家，而是帮助你把“实验室版本的协议模型”对准真实厂商使用方式。citeturn2search0turn2search1turn2search2turn2search10turn2search3turn2search7

## 学术与方法论脉络

“Network GraphRAG”目前并没有一个现成、标准化的学术名词；真正相关的研究线索来自四个方向。第一条线是**网络测量与控制平面分析**，代表性工作是 BGPStream，它把历史与实时 BGP 数据分析变成了一套可复用的软件框架。第二条线是**配置建模与 what-if 验证**，代表性工作是 Batfish，它证明了：从网络配置出发，能够在上线前主动发现错误、进行故障假设分析并回答差分问题。第三条线是**Network Digital Twin 与 Intent-Based Networking**，它们给出了“数字孪生 + 闭环自动化 + 意图表达”的概念框架。第四条线才是**GraphRAG/知识图谱型检索**，用于把协议文档、运维 runbook、拓扑实体和事件说明整合成可解释回答。citeturn3search4turn3search13turn20search5turn20search3turn20search4turn5search6

### 高价值论文与文档优先表

| 文献 | 时间 | 价值判断 | 对本项目的直接启发 | 主来源 |
|---|---:|---|---|---|
| *A General Approach to Network Configuration Analysis* | 2015 | **必读的奠基工作**。证明配置级模型可以做主动验证与 what-if 分析 | 把 Batfish 接入为“仿真/解释引擎”，而不是只做 NOC 仪表盘 | USENIX NSDI 论文 citeturn3search13 |
| *BGPStream: A Software Framework for Live and Historical BGP Data Analysis* | 2016 | **BGP 事件流处理的经典工作** | 你的 BGP 历史回放、route leak/withdraw 解释、训练/测试数据都可基于其接口 | CAIDA 论文页 citeturn3search4 |
| *A Network in a Laptop* / Mininet | 2010 | **实验与教学环境的经典基础设施** | 若你需要最轻量仿真环境，Mininet 仍然有价值；但对协议生态完整度而言，containerlab 通常更实用 | 原始论文 / 官方站点 citeturn22search0turn22search4 |
| *RouteNet* | 2019 | **图神经网络做网络性能建模的代表** | “动态图 + 路径 + KPI 预测”的思想可用于拥塞/时延预测模块 | arXiv 原文 citeturn4search1turn4search5 |
| *MimicNet* | 2021 | **机器学习驱动的网络性能近似器** | 适合未来把“实时图”扩展到“近实时性能预测图” | SIGCOMM 论文 / GitHub citeturn5search0turn5search8 |
| *Network Digital Twin: Context, Enabling Technologies and Opportunities* | 2022 | **NDT 概念与 architecture 的重要综述** | 你的系统可被定位成一个偏控制平面与 observability 的 Network Digital Twin | arXiv /作者页 citeturn20search5turn20search15 |
| *Network Digital Twins: Towards a Future Proof Reference Architecture* | 2023 | **把 NDT 当作架构问题来看的关键文献** | 很适合指导你把 source-of-truth、ingestion、analytics、actuation 分层 | 原始 PDF citeturn20search3 |
| *A Survey on Intent-Based Networking* | 2023 | **理解“自然语言/意图 → 网络行为”的最佳综述之一** | 用于设计 NL 接口、intent pipeline 与 assurance loop | PDF / DBLP citeturn20search4turn20search14 |
| *Towards Intent-Based Network Management: Large Language Models for Intent Extraction in 5G Core Networks* | 2024 | **LLM 进入网络意图提取的直接近邻工作** | 提醒你：LLM 应负责 intent extraction 与 orchestration，而不是替代 network logic | arXiv citeturn20search2turn20search6 |
| *From Local to Global: A Graph RAG Approach to Query-Focused Summarization* | 2024 | **GraphRAG 的核心文献** | 可借鉴“全局社区摘要 + 局部实体证据”的回答策略，用于网络事件解释与影响摘要 | arXiv / GraphRAG 文档 citeturn5search3turn5search6turn9search10 |
| RFC 9315 *Intent-Based Networking – Concepts and Definitions* | 2022 | **术语与概念边界的标准化参考** | 让你的“自然语言接口”不会混淆 intent、policy、goal、assurance | RFC 9315 citeturn22search2 |

从方法论上说，最合理的系统分解是这样的：**Batfish 负责验证与差分；BGPStream/OpenBMP 负责 route event ingestion；BGP-LS/OpenConfig/telemetry 负责状态与拓扑事实；GraphRAG 负责证据组织与解释；图算法与策略引擎负责真实推理与路径计算。** 这也是为什么我不建议把系统叫成“LLM network controller”，而更建议叫成 **Network GraphRAG / Network Digital Twin with GraphRAG interface**。这样的命名更准确，也更容易在后续论文、项目说明或面试中自圆其说。citeturn3search13turn3search4turn0search5turn19search0turn5search6

## 开源生态与复用评估

在开源生态里，真正能高效复用的项目并不平均分布。网络实验环境方面，containerlab 在今天通常比 Mininet 更适合协议和控制平面 demo；BGP/路径与控制方面，FRRouting、GoBGP、ExaBGP 和 Batfish 的组合最实用；BGP 观测与流式摄取方面，OpenBMP、BGPStream、pmacct 已经非常接近“现成零件”；源-of-truth 与网络观测方面，NetBox 与 SuzieQ 的心智模型非常值得借鉴；图与 AI 方面，Neo4j/Qdrant/Cytoscape.js/GraphRAG 基本就是“一条成熟主线”。citeturn6search0turn6search1turn6search14turn11search2turn11search7turn13search0turn7search10turn16search10turn12search0turn7search12turn7search9turn8search0turn8search6turn9search0turn9search2

### 网络实验、协议与观测项目

| 项目 | 角色 | 复用判断 | 复用工作量 | 说明与来源 |
|---|---|---|---|---|
| containerlab | 容器化网络实验室编排 | **强烈推荐** 作为 demo 基座 | 低 | 单二进制、YAML 拓扑、适配 CI，天然适合快速反复销毁/重建实验网。citeturn6search0turn6search8 |
| Mininet | 轻量网络仿真 | 适合教学/算法原型；若你主要做 BGP/SR/telemetry，可作为备选 | 中 | 单机数百节点原型能力很好，但现代多厂商协议生态不如 containerlab 直接。citeturn6search1turn22search0 |
| FRRouting | 路由协议栈 | **核心复用件** | 中 | 支持 BGP、BMP、BGP-LS、pathd/PCEP、Segment Routing 相关能力，适合作为 demo 路由器。citeturn6search14turn21search1turn14search4 |
| GoBGP | BGP/BGP-LS 可编程实现 | **非常适合** 做注入器、回放器、API 入口 | 中 | 现代 Go 实现，可库方式集成，文档中有 BGP-LS 用法。citeturn11search2turn21search4 |
| ExaBGP | BGP 事件注入“瑞士军刀” | **很适合** 制造 controlled events | 低 | 非常适合构造 announce/withdraw、route leak、黑洞等演示事件。citeturn11search7 |
| OpenBMP | BMP 收集与历史存储 | 若你需要真实 BGP event pipeline，价值很高 | 中到高 | 能从 BMP sender 收 route monitoring，并维护 RIB state 与历史；体系较完整但组件较重。citeturn7search10turn16search15 |
| BGPStream | 历史/实时 BGP 数据分析框架 | **研究与外部数据接入首选** | 中 | 适合离线分析、外部真实 Internet BGP 事件回放。citeturn16search10turn16search18 |
| pmacct | 多源被动观测与 telemetry/BGP/BMP 汇聚 | 如果你想做“全量收集器”，很值得保留 | 中到高 | 可同时处理流量、BGP、BMP、streaming telemetry，覆盖面大。citeturn12search0turn21search10 |
| Batfish / PyBatfish | what-if 验证与差分分析 | **必须保留** 作为模拟与解释后端 | 中 | 直接回答“链路断了会怎样”“策略改了路径怎么变”这类问题。citeturn13search0turn13search1turn13search8 |
| NetBox | 源-of-truth | **强烈推荐** | 低到中 | 通过 REST API 输出意图状态、设备/接口/IP/站点/租户信息。citeturn7search12turn13search10 |
| SuzieQ | 多厂商 network observability | 适合作为对照与灵感来源 | 中 | 它的“回答网络问题”的交互模型和表抽象很值得借鉴。citeturn7search9 |

### 遥测、图与 RAG 项目

| 项目 | 角色 | 复用判断 | 复用工作量 | 说明与来源 |
|---|---|---|---|---|
| gNMIc | gNMI CLI/collector | **推荐** 用于 telemetry 订阅、collector 与测试 | 低 | 同时支持 gNMI RPC 与多种输出，适合 demo。citeturn7search15turn23search16 |
| gnmi-gateway | 分布式 gNMI gateway | 若你要多 target 与高可用 collector，值得用 | 中 | 能基于外部 target source 动态建连，并内置 Prometheus 等导出。citeturn11search0turn11search8 |
| gnxi gNMI Target | 轻量 mock gNMI target | **解决 demo 缺乏真实 gNMI 设备的问题** | 低 | 可提供 in-memory config 与 telemetry，适合测试链路。citeturn23search9turn23search5 |
| Telegraf gNMI input | telemetry 接入与转换 | 如果你要把 gNMI 直接送入时序系统，很好用 | 低到中 | vendor-agnostic，支持 TLS。citeturn10search1turn10search5 |
| gtexporter | gNMI → Prometheus exporter | 适合 metrics dashboard | 中 | 强调 YANG-model-aware 的指标导出。citeturn10search2turn10search10 |
| Prometheus / Grafana | 指标存储与可视化 | **建议保留**，但不应替代图数据库 | 低 | 它们很适合 KPI、告警与时序图，不适合复杂拓扑关系查询。citeturn12search7turn12search2 |
| Neo4j | 原型期图数据库 | **最推荐的第一选择** | 低到中 | Cypher 上手快，生态成熟，图可视与 Python 支持非常强。citeturn8search0turn19search1 |
| JanusGraph | 大规模分布式图数据库 | 若未来规模很大可考虑 | 高 | 适合大规模多机分布式图，但运维复杂度明显高。citeturn8search1turn8search13 |
| NetworkX | 内存图算法库 | **原型期必备** | 低 | 非数据库，但极适合在 ingestion/impact-analysis 中做算法层。citeturn14search9 |
| Qdrant | 向量库 | **推荐** 用于协议文档/RFC/runbook 检索 | 低到中 | 支持安全、API key、TLS、hybrid search 路线清晰。citeturn8search6turn19search2 |
| Faiss | 本地向量近邻库 | 适合单机离线或无服务模式 | 低 | 单机简单高效，但缺少服务化与多租户能力。citeturn8search3 |
| Cytoscape.js | 前端图可视化 | **前端首选之一** | 低 | 图语义强，交互成熟，适合 topology UI。citeturn9search0turn9search8 |
| React Flow | 节点/流程 UI | 适合意图编排与工作流可视化 | 低到中 | 若想画 path pipeline、NL 解释流、变更审批流，很好用。citeturn9search9 |
| Microsoft GraphRAG | 图式文档抽取与多层摘要 | **推荐** 作为文档知识层而非实时运算层 | 中 | 适合 RFC/vendor docs/runbook 侧的结构化知识抽取。citeturn9search2turn9search14 |

从复用角度看，**最省力且最有展示效果的组合**是：containerlab + FRR + ExaBGP/GoBGP + gnmi target/gNMIc + NetBox + Neo4j + Qdrant + Batfish + Cytoscape.js。相比之下，JanusGraph、OpenBMP、pmacct 更像第二阶段或规模化阶段的升级选项；它们都很好，但在两到四周的 demo 周期里，除非你已经熟悉这些堆栈，否则很容易把时间耗在基础设施上。这个判断是基于这些项目的定位、部署复杂度和接口成熟度做出的工程推断。citeturn6search0turn6search14turn11search7turn11search2turn23search9turn7search12turn8search0turn8search6turn13search0turn9search0

## 图数据模型与摄取流水线

真正决定系统成败的，是**图数据模型**。一个好的 Network GraphRAG 图，不应该只是“设备和链路”的图，而应该是一个**多层、时态、带来源的 property graph**：既能表示物理与逻辑拓扑，也能表示控制平面传播、策略约束、overlay 封装、遥测状态、告警、仿真结果与自然语言解释证据。BGP-LS 的 Node/Link/Prefix descriptors、SR 的 segment 与 policy 概念、PCEP 的 PCC/PCE/LSP 模型、OpenConfig 的 YANG 路径与 SR-TE/PCEP schema，都为这个图提供了相当稳固的字段基础。citeturn0search5turn18search7turn15search1turn0search2turn22search7turn21search3turn17search14

```mermaid
flowchart LR
    A[静态源-of-truth\nNetBox / 拓扑YAML / 配置文件] --> G[图摄取层]
    B[控制平面事件\nBGP / BMP / BGP-LS / PCEP] --> G
    C[遥测事件\ngNMI / YANG-Push / Telegraf] --> G
    D[Overlay状态\nVXLAN / Geneve / STT] --> G
    E[仿真与验证\nBatfish / 差分结果] --> G
    F[文档知识层\nRFC / 厂商文档 / Runbook] --> R[向量与知识抽取层]
    R --> Q[LLM 编排层]
    G --> H[(时态图数据库)]
    H --> Q
    Q --> U[前端与 API\n拓扑 / 查询 / 解释 / 回放]
```

### 推荐的节点、边与属性

| 类型 | 建议主键 | 关键属性 | 来源建议 |
|---|---|---|---|
| `Device` | `vendor:hostname` | role、platform、site、asn、loopback、mgmt_ip | NetBox、配置文件、OpenConfig platform/system citeturn7search12turn17search6turn22search15 |
| `Interface` | `device:ifname` | admin/oper state、mtu、ip、counters | OpenConfig interfaces、gNMI telemetry citeturn19search0turn17search14 |
| `Link` | `src_if:dst_if` | metric、te_metric、delay、bandwidth、srlg、utilization | BGP-LS、遥测、静态清单 citeturn0search5 |
| `Prefix` | `afi:safi:prefix` | origin_as、vrf、reachability、bestpath | BGP、RIB、OpenConfig BGP RIB citeturn0search0turn17search14 |
| `PeerSession` | `local:remote:af` | state、uptime、capabilities、holdtime | BGP、BMP、OpenConfig BGP citeturn15search0turn19search0 |
| `AS` | `asn` | name、role、is_internal | BGP-derived / external registry（可选） citeturn0search0 |
| `SID` | `sid` | type、algorithm、scope、owner | SR/BGP-LS SR ext | citeturn15search1turn18search7 |
| `SRPolicy` | `headend:color:endpoint` | preference、binding-sid、state | RFC 9256、OpenConfig SR-TE policy citeturn0search2turn21search3 |
| `CandidatePath` | `policy:path_name` | priority、segment_lists、constraints | RFC 9256、OpenConfig SR-TE policy citeturn0search2turn21search3 |
| `PCE` / `PCC` | `id` | addr、session_state、capabilities | PCEP、OpenConfig PCEP citeturn0search3turn22search7 |
| `Tunnel` | `type:vni:src:dst` | type、vni、dst_port、metadata、tenant | VXLAN/Geneve/STT、Linux/OVS state citeturn1search2turn1search6turn1search3turn24search1 |
| `TelemetrySample` | `source:path:ts` | value、encoding、subscription_mode | gNMI/YANG-Push | citeturn19search0turn1search5 |
| `Event` | `uuid` | type、ts、source、severity、payload_hash | ingest pipeline 自定义 |
| `DocumentChunk` | `doc_id:chunk_id` | source、section、embedding_id | RFC/vendor docs/Runbook citeturn9search2turn5search10 |

推荐的边则应至少包括：`HAS_INTERFACE`、`CONNECTED_TO`、`RUNS_PROTOCOL`、`PEERS_WITH`、`ADVERTISES`、`BEST_PATH_TO`、`DERIVED_FROM_BGP_LS`、`USES_SID`、`STEERS_TRAFFIC_TO`、`TUNNELS_OVER`、`OBSERVED_BY`、`AFFECTS`、`VIOLATES`、`EXPLAINS`。其中 `EXPLAINS` 边非常关键，因为它把“自然语言解释文本”与“证据实体”连接起来，让回答不只是文本生成，而是带 provenance 的图式说明。这样的设计与 GraphRAG 的“实体—关系—摘要”路线是兼容的。citeturn5search6turn9search10

### 静态、事件与时态三层摄取策略

我建议把摄取拆成三层。**静态层**来自 NetBox、拓扑 YAML、FRR/BIRD/GoBGP 配置与厂商 inventory，用来表达 intended state。**事件层**来自 BGP UPDATE/BMP/BGP-LS/PCEP/gNMI/YANG-Push，写入 append-only event log。**实体快照层**则通过事件归并，把当前状态 materialize 成图数据库中的最新视图。这样做的结果是：实时 UI 查的是快照层，时间回放与差分解释查的是事件层，Natural Language 问答则可同时调两者。BGPStream、OpenBMP、RIS Live 与 MRT 数据特别适合作为事件层的 replay/test 数据源。citeturn16search10turn7search10turn16search1turn16search8

一个非常实用的工程技巧是：**把实体 ID 固定，把状态版本化，把边时态化。** 例如 `Device(R1)` 永远是同一个节点，但 `CONNECTED_TO`、`BEST_PATH_TO`、`HAS_TELEMETRY_VALUE` 这些边都应带 `valid_from`、`valid_to`、`source` 和 `confidence`。这样你才能自然地回答：  
“R1 到 10.0.3.0/24 的 best path 在 14:02 为什么从 R2 改成 R3？”  
系统会先在事件层回放相关 BGP withdraw/metric change/telemetry anomaly，再在图上 reconstruct 当时的路径与解释链。这个能力本质上就是 Network Digital Twin 中“同步数字镜像 + 历史演化”的要求。citeturn20search5turn20search3

## 架构选型、扩展性与安全

对于你的目标，最合理的总体架构是**双存储 + 双推理面**：结构化关系放图数据库，非结构化文档放向量库；确定性计算放图算法/验证引擎，语义层编排放 LLM。这样既保留了 GraphRAG 的解释优势，也避免让大模型直接“拍脑袋”决定路径与网络影响。citeturn9search10turn13search0turn14search9

```mermaid
flowchart TB
    subgraph Lab[实验网络]
      CL[containerlab / FRR / GoBGP / ExaBGP]
      OV[Linux VXLAN/Geneve]
      GT[gNMI target / gNMIc]
    end

    subgraph Ingest[摄取与流处理]
      EV[事件总线 / Kafka 或轻量队列]
      PAR[Parsers\nBGP/BMP/BGP-LS/PCEP/gNMI]
      NORM[Normalizer\nOpenConfig/YANG + Canonical IDs]
    end

    subgraph Stores[存储]
      GDB[(Neo4j / JanusGraph)]
      VDB[(Qdrant / FAISS)]
      TS[(Prometheus)]
      OBJ[(对象存储 / 原始事件归档)]
    end

    subgraph Logic[后端逻辑]
      ALG[Graph Algorithms\nNetworkX]
      BF[Batfish / PyBatfish]
      AG[LLM Agent / Query Planner]
      API[FastAPI / GraphQL]
    end

    subgraph UI[交互层]
      CY[Cytoscape.js Topology]
      DB[指标与时间线面板]
      NL[NL Chat / Explain / What-if]
    end

    CL --> EV
    OV --> EV
    GT --> EV
    EV --> PAR --> NORM
    NORM --> GDB
    NORM --> TS
    NORM --> OBJ
    GDB --> ALG
    GDB --> AG
    VDB --> AG
    BF --> AG
    AG --> API
    ALG --> API
    API --> CY
    API --> DB
    API --> NL
```

### 三种主流架构选择

| 方案 | 适用场景 | 优点 | 缺点 | 我的判断 |
|---|---|---|---|---|
| Neo4j + Qdrant + FastAPI + Cytoscape.js | **最适合 2–4 周 demo 与中型原型** | 上手快、Cypher 生产力高、Python/JS 生态成熟、可解释性好 | 大规模分布式扩展不如 JanusGraph 路线 | **首选**。对你当前目标最平衡。citeturn8search0turn8search6turn9search0 |
| JanusGraph + OpenSearch/外部索引 + Kafka | 大规模、多租户、长期演进 | 图规模上限更高，天然偏分布式 | 运维复杂，查询开发门槛更高 | 适合二阶段，不适合第一个 demo。citeturn8search1turn8search13 |
| NetworkX + DuckDB/FAISS + 轻前端 | 单机研究或 notebook 原型 | 最轻、开发速度快、算法实验友好 | 没有真正图数据库能力，多用户与实时性差 | 最适合前一周快速打桩，不适合最终演示版。citeturn14search9turn8search3 |

这里有一个很重要的工程判断：**Neo4j 负责“关系与查询”，Qdrant 负责“文档检索”，Prometheus 负责“时间序列 KPI”，Batfish 负责“what-if 验证”，NetworkX 负责“在线影响分析/补充算法”**。不要试图让任何一个组件包打天下。Prometheus/Grafana 很适合做 utilization、latency、prefix count、session flap 等时序图，但它们不适合表达“这条路径为何改变、哪一个 SR policy 影响了哪些业务”。同理，Qdrant 很适合检索“RFC 中关于 SR Policy 的定义”“Juniper gNMI ON_CHANGE heartbeat 的含义”，却不适合算最短路或找受影响业务。citeturn12search7turn12search2turn8search6turn13search0turn14search9

### 可扩展性与性能建议

在规模未定的前提下，建议在数据面上采用**分区而非过早分布式**的策略。也就是说，先按 `tenant / site / time bucket / protocol source` 对事件与图做逻辑分区，把实体 canonical ID 与索引设计好；等到证明图规模、写入率或查询并发真的成为瓶颈时，再考虑把 Neo4j 原型迁移至 JanusGraph 或增加物化层。JanusGraph 明确面向多机、十亿级顶点和边；Neo4j 更擅长开发效率与复杂查询生产力。这个取舍本质上是“原型速度 vs 运维复杂度”的交换。citeturn8search1turn8search13turn8search0

### 安全与治理建议

这类系统天然接近网络控制面，所以安全边界一定要前置。gNMI 规范与其认证文档都强调了安全双向通信、认证、授权与管理操作审计；Qdrant 官方文档明确给出了 API key、TLS 与 audit log 能力；Neo4j 文档也明确有认证/授权、TLS 与安全事件日志机制。NetBox 官方安全建议则强调不要把系统直接暴露到公网、不要共享账户、限制数据库访问。综合起来，生产化最少要做到三件事：**遥测与控制接口 mTLS；图/向量库启用认证与最小权限；默认只开放读与仿真，任何 write/change 都走显式审批或 gNOI/控制接口隔离通道。**citeturn19search4turn19search0turn19search2turn19search1turn19search5turn19search11turn17search3

## 四周可执行实施计划

下面这条路线，是我认为**最适合交给 Codex 或工程代理逐步执行**的实现路径。它假设 Linux 环境、LLM 未定，并默认你希望先做出“可展示、可复现、可测试”的垂直切片，而不是一开始就追求全协议全真实设备接入。

### 目标 demo 的收敛定义

第一个可交付 demo 建议限定在以下能力集合：  
用户能用自然语言查询当前拓扑、BGP reachability、某条路径为何变化、某链路 down 后哪些 prefix/业务受影响、某个 SR policy 如何 steering 流量；系统能实时显示拓扑变化、回放事件时间线，并给出**引用 RFC/厂商文档和图证据**的解释。BGP/BGP-LS、部分 SR-TE/PCEP、gNMI mock telemetry、VXLAN/Geneve 实做、STT 建模、Batfish 差分仿真应全部接入到统一 UI。citeturn21search1turn14search4turn23search9turn1search2turn1search6turn13search8

### 建议的代码仓结构

```text
network-graphrag/
  lab/
    containerlab/
    frr/
    gobgp/
    overlays/
    telemetry/
  ingest/
    parsers/
    normalizers/
    eventbus/
  graph/
    neo4j/
    networkx/
    schemas/
  docs_kb/
    rfcs/
    vendor/
    runbooks/
  rag/
    qdrant/
    embeddings/
    prompts/
  api/
    app/
    tests/
  frontend/
    web/
  sim/
    batfish/
  tests/
    unit/
    integration/
    fixtures/
  .github/workflows/
  docker-compose.yml
  Makefile
  README.md
```

### 第一周

第一周只做**骨架和最小可运行链路**。先用 containerlab 拉起一个四到六节点 FRR 拓扑，再加一到两个 host namespace；同时起 NetBox、Neo4j、Qdrant、FastAPI 骨架。FRR 是协议平面核心，containerlab 是实验网编排核心，NetBox 是静态意图层，Neo4j/Qdrant 是双存储核心。citeturn6search0turn6search14turn7search12turn8search0turn8search6

建议的最小启动命令可以这样写：

```bash
git clone <your-repo>
cd network-graphrag

docker compose up -d neo4j qdrant netbox

sudo containerlab deploy -t lab/containerlab/topology.clab.yml
```

容器实验网方面，containerlab 官方示例已经展示了 FRR ring lab 的组织方式；你可以从它的 FRR 示例改成更接近你需求的 spine-leaf 或双路径拓扑。citeturn10search3turn10search11

与此同时，把第一版图 schema 固定下来，至少写出 `Device`、`Interface`、`Link`、`PeerSession`、`Prefix` 五类节点/边，并实现以下脚本：  
`import_topology.py` 从 NetBox/YAML 导入静态拓扑；  
`import_bgp_snapshot.py` 从 FRR/GoBGP 的 JSON/CLI 输出导入当前 BGP state；  
`query_path.py` 能回答固定格式的路径问题。  
这一周的验收标准不是“实时”，而是**能查到图，能画出来，能回答静态问题**。citeturn13search10turn14search9

### 第二周

第二周补**动态事件与 overlay**。BGP 动态事件最简单的办法，是用 ExaBGP 或 GoBGP 注入 controlled announce/withdraw；对外部真实 BGP 数据的回放，可以使用 BGPStream、RIS Live 或 MRT 文件。OpenBMP 与 BMP 很好，但若时间紧张，可先放到第二优先级。citeturn11search7turn11search2turn16search10turn16search1turn16search8turn7search10

建议再建两个 overlay 演示节点，用 Linux `ip link` 或 Open vSwitch 做 VXLAN/Geneve。Open vSwitch FAQ 明确把 VXLAN 描述为在现有 L3 网络上承载 L2 overlay 的机制；Linux `ip-link` 手册也直接列出了 `vxlan` 与 `geneve` 作为 link type。citeturn24search1turn24search2turn24search9

一个可直接纳入 demo 的 Geneve/VXLAN 例子可以是：

```bash
# VXLAN
ip link add vxlan100 type vxlan id 100 remote 10.0.0.2 dev eth1 dstport 4789
ip link set vxlan100 up

# Geneve
ip link add gnv100 type geneve id 100 remote 10.0.0.2
ip link set gnv100 up
```

STT 这时不建议强行 live 实现；更好的做法是把它作为 `Tunnel(type=stt)` 的 schema 支持与文档知识接入对象，在 UI 中体现“系统理解 STT”，但 dataplane demo 以 VXLAN/Geneve 为主。因为 STT 在你当前可访问的、标准化的信息源里主要仍是 Internet-Draft，而 VXLAN/Geneve 已经是正式标准并有更成熟的 Linux/OVS 落地路径。citeturn1search3turn1search2turn1search6turn24search1

### 第三周

第三周接入**SR-TE、PCEP、telemetry 与仿真解释**。FRR 的 pathd 文档和开发文档说明了 PCEP support 与 `pathd_pcep` 模块；这使得你至少可以把 `PCE`、`PCC`、`SRPolicy`、`CandidatePath` 与 PCEP session state 放进图中。FRR 文档还给出了 pathd 与 PCEPlib 的关系，说明它已经是一个可以拿来表达 PCEP semantics 的开源基件。citeturn14search4turn14search0turn14search12

遥测方面，如果没有可合法获取的厂商镜像，最现实的路径是用 **gnxi gNMI target** 或其他 mock gNMI server 先把 Subscribe 流与 OpenConfig 路径跑通，再用 gNMIc 或 Telegraf 收集。OpenConfig gNMI 规范定义了 Get/Set/Subscribe、STREAM/POLL/ONCE，以及 JSON_IETF/Proto 等编码；gNMIc 提供 CLI 和 collector 能力；Telegraf gNMI input 则是现成的收集器。citeturn19search0turn23search9turn23search3turn10search1

一个很实用的最小链路如下：

```bash
# 启动轻量 gNMI target
gnmi_target \
  -bind_address :9339 \
  -config lab/telemetry/openconfig-demo.json \
  -key certs/server.key \
  -cert certs/server.crt \
  -ca certs/ca.crt

# 订阅 telemetry
gnmic -a 127.0.0.1:9339 --tls-ca certs/ca.crt \
  --username admin --password admin \
  sub --mode stream --path /interfaces/interface/state/oper-status
```

随后把 telemetry 归一化为图事件：接口 up/down、counters、queue depth、latency、loss、CPU、memory、BGP session flap。Prometheus/Grafana 在此阶段用于显示 KPI 时间线，但不要让主业务逻辑依赖它们。citeturn10search4turn12search7turn12search2

同时接入 Batfish。Batfish 文档已经有 “getting started”、failure impact analysis、VXLAN/EVPN 等相关页面；你的第一版集成不需要很复杂，只要能把某一时刻配置快照丢进去，并返回“断链前后 reachability/path changes”的差分结果即可。然后把这些结果作为 `SimulationResult` 节点和 `AFFECTS` / `CHANGES_PATH_TO` 边写回图。citeturn13search1turn13search8

### 第四周

第四周把系统收敛成**自然语言可交互产品**。这一周要做的不是开发新的协议接入，而是把现有能力串成一个像样的 agent pipeline：

1. NL → Intent classification  
2. Intent → Graph query / simulation / telemetry query / document retrieval plan  
3. 执行确定性查询与仿真  
4. 收集证据  
5. LLM 生成带证据的解释  
6. UI 联动高亮受影响节点、边、路径与时间线

文档层建议把 RFC、OpenConfig 文档、Cisco/Juniper/Arista 文档、实验 runbook 切块后写入 Qdrant，并把 GraphRAG 用于实体抽取与社区摘要，而不是把整个实时拓扑图交给 GraphRAG pipeline 去“构图”。实时拓扑图应由 ingest pipeline 决定，GraphRAG 更适合负责**协议知识、运维知识与解释知识**。citeturn9search2turn9search14turn5search6

### 测试、CI 与样例数据

测试必须分为四层。**单元测试**测试 parser、normalizer、canonical ID、graph upsert、Cypher query builder。**集成测试**测试 containerlab 拓扑启动、BGP session 收敛、gNMI subscription、Neo4j/Qdrant 写入。**差分测试**测试链路 down、BGP withdraw、SR policy 变更前后图与 Batfish 结果是否一致。**端到端测试**则直接从自然语言 prompt 出发，断言 UI/API 返回的实体、路径和解释是否符合预期。Batfish、ygnmi/gnmi mock infrastructure 都非常适合做这类测试夹具。citeturn13search8turn23search15

GitHub Actions 的最小 CI 建议包括三个 job：  
`lint-and-unit` 跑 Ruff/Black/MyPy/Pytest；  
`integration-lab` 起 Neo4j/Qdrant 与最小 mock gNMI/BGP 容器；  
`e2e` 用 Playwright 或 API tests 跑关键 NL 场景。containerlab 官方就明确提到其非常适合在 GitHub Actions 这类 CI 中快速起实验床。citeturn6search8

样例数据方面，建议准备三种：  
本地 synthetic lab 事件；  
RIPE RIS Live 实时流；  
MRT 历史文件回放。  
这样你既能演示“实验室可控变化”，也能演示“真实 Internet 外部路由事件接入”。citeturn16search1turn16search5turn17search5

## 可视化、自然语言交互与优先清单

前端不要只做一张力导图。网络运维场景里，**多个视角并行**远比一张“大网图”更有用。理想的 UI 至少应该有四个视图：拓扑视图、路径视图、时间线视图、证据视图。拓扑视图用 Cytoscape.js 展示 device/interface/link/tunnel；路径视图用高亮的 ordered path 展示 current/expected/before-after 差异；时间线视图用 Grafana/自定义事件流显示 BGP updates、telemetry anomalies、simulation runs；证据视图展示使用了哪些 RFC、厂商文档、运行日志和图实体来支撑解释。Cytoscape.js 适合 topology，React Flow 更适合展示意图编排、agent workflow 或 SR policy candidate path 选择流。citeturn9search0turn9search9turn12search2

### 推荐的可视化与系统行为

| 场景 | 推荐视图 | 预期行为 |
|---|---|---|
| 实时观察网络变化 | 全局拓扑 + 侧边时间线 | BGP peer flap、链路 down、telemetry threshold crossing 时高亮受影响节点和边，并显示变化来源 |
| 查询某 prefix 的当前路径 | 路径视图 + 邻接拓扑高亮 | 显示 best path、next hop、经过的设备与链路，同时解释采用该路径的属性依据 |
| what-if 链路故障 | 差分拓扑 + 受影响业务表 | 删除或降低某边后，重算 reachability/path，并展示 before/after 与 Batfish 验证结果 |
| SR-TE policy 观察 | policy 视图 + segment list 视图 | 显示 `(headend,color,endpoint)`、candidate paths、selected segment list 与匹配流量 |
| overlay 观察 | underlay/overlay 双层切换 | 在物理拓扑上叠加 VTEP/VNI/Geneve/VXLAN tunnel 关系 |
| 故障解释 | 证据视图 | 给出图证据、遥测证据、文档证据与仿真证据，避免黑盒回答 |

### 示例自然语言提示与预期行为

| 自然语言提示 | 系统应做什么 |
|---|---|
| “显示 R1 到 10.0.3.0/24 现在走哪条路径，为什么？” | 查询图中的 best-path 和 next-hop，展示路径，并用 BGP 属性与当前链路/策略解释 |
| “如果 R2-R4 断了，哪些 prefix 和 tunnel 会受影响？” | 调用差分引擎与 Batfish，重算 reachability，返回受影响实体集合并可视化 |
| “为什么 14:02 之后业务流量开始绕行？” | 回放该时间窗内 BGP/BMP/gNMI 事件，找出导致路径变化的最小解释集 |
| “这个 SR policy 为什么没有被选中？” | 查询 policy preference、candidate path validity、PCEP/session/constraint 状态，返回解释 |
| “当前有哪些 overlay tunnel，分别覆盖哪些业务？” | 读取 `Tunnel`、`Flow`、`Tenant` 相关节点与边，按 VNI/type 聚合展示 |
| “把这类异常写成变更后预检查规则。” | 基于当前解释链生成 Batfish 或 policy assertion 模板，供后续自动验证 |

### 优先阅读清单

| 优先级 | 读物 | 为什么先读 | 来源 |
|---|---|---|---|
| 第一优先 | RFC 4271、RFC 9552、RFC 9256、RFC 5440 | 这四篇分别定义 BGP、BGP-LS、SR Policy、PCEP，是整个系统的控制平面骨架 | citeturn0search0turn0search5turn0search2turn0search3 |
| 第一优先 | OpenConfig gNMI spec、gNMI auth、RFC 8639/8641 | 决定 telemetry 接入与安全模型 | citeturn19search0turn19search4turn1search1turn1search5 |
| 第一优先 | Batfish NSDI 论文 + PyBatfish getting-started | 决定 what-if 与 deterministic explanation 怎么做 | citeturn3search13turn13search8 |
| 第一优先 | Microsoft GraphRAG 论文与文档 | 决定文档知识层与证据组织方式 | citeturn5search6turn9search10 |
| 第二优先 | RFC 8402、RFC 8231、RFC 8281、RFC 8664、RFC 9085 | 把 SR/PCEP/BGP-LS 扩展补齐 | citeturn15search1turn18search0turn18search5turn18search2turn18search7 |
| 第二优先 | Network Digital Twin 与 IBN 文献 | 帮你把系统讲成“数字孪生 + 意图解释”而非工具拼装 | citeturn20search5turn20search3turn20search4turn22search2 |
| 第三优先 | VXLAN/Geneve/STT 文档 | 把 overlay 建模补齐 | citeturn1search2turn1search6turn1search3 |

### 优先仓库清单

| 优先级 | 仓库/项目 | 用途 | 来源 |
|---|---|---|---|
| 第一优先 | containerlab | 实验网基座 | citeturn6search0 |
| 第一优先 | FRRouting | BGP/BGP-LS/PCEP/SR 主要路由协议栈 | citeturn6search2turn21search1turn14search4 |
| 第一优先 | NetBox | 静态 source-of-truth | citeturn7search0 |
| 第一优先 | Neo4j | 图存储 | citeturn8search0 |
| 第一优先 | Qdrant | 向量检索 | citeturn8search6 |
| 第一优先 | Batfish / PyBatfish | 仿真与差分验证 | citeturn13search0turn13search2 |
| 第一优先 | Cytoscape.js | 前端图展示 | citeturn9search0 |
| 第二优先 | GoBGP、ExaBGP | BGP 事件注入/回放/API | citeturn11search2turn11search7 |
| 第二优先 | gNMIc、gnmi-gateway、gnxi gNMI target | telemetry collector / gateway / mock target | citeturn23search3turn11search0turn23search9 |
| 第二优先 | OpenBMP、BGPStream、pmacct | BGP/BMP/telemetry 全量观测与回放 | citeturn7search10turn16search10turn12search0 |
| 第三优先 | JanusGraph、Faiss、React Flow、SuzieQ | 扩展规模、替代存储、工作流 UI、可观察性思路 | citeturn8search1turn8search3turn9search9turn7search9 |

综合来看，最值得立即投入的组合不是“最完整”而是“最有闭环感”的那一组：**containerlab + FRR + NetBox + Neo4j + Qdrant + Batfish + gNMIc/gnxi + Cytoscape.js**。如果你把这组做好，系统就已经能自然支撑以下陈述：  
“我能把网络的静态意图、控制平面状态、实时遥测与 overlay 关系整合成动态图；自然语言查询会被转成图查询、路径计算、仿真与文档检索；最后由可引用证据的解释层输出结果。”  
这已经非常接近一个成熟的 “Network GraphRAG” 原型了。citeturn6search0turn6search14turn7search12turn8search0turn8search6turn13search0turn23search3turn23search9turn9search0