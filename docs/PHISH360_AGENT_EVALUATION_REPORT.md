# Phish360 Agent Pilot 实验报告

日期：2026-12-07。状态：**PILOT_COMPLETED_STOPPED**。只运行 Phish360，一套真实 Agent，10 条后停止。100 条和完整 10,748 条实验均为 **NOT_RUN**。

当前 10 条样本中正确分类 5/10，unknown 5/10。这里只报告这次固定 Pilot，不能推广为完整 Phish360 成绩或真实业务识别率。

## 数据与实验设置

作者数据来源：[项目页](https://web.cs.hacettepe.edu.tr/~selman/phish360-dataset/)、[公开 Parquet 仓库](https://github.com/almakhamreh/Multimodal-Phishing-Benchmarks)、[CrossPhire 论文](https://doi.org/10.3390/app16020751)。数据共 10,748 条（phish 4,332，legit 6,416）。代码 MIT 不等于数据 MIT；数据表单声明学术用途免费、发表需引用。

仅从原始 test（2,771 条）按 seed=20261207 分层抽取各 5 条；未用官网示例 80/20 重划分。两份原始 label.txt 为空，保留原状并使用作者 Parquet Class，未补标、未换题。10 条截图所属 URL 均与 Parquet 一致。样本选择先于 OCR/模型输出冻结。

真实链路：现有 ChatTurn multipart → DRF APIClient HTTP 处理栈 → 独立 SQLite 队列 → 真实 Worker → PaddleOCR MCP/文本解析 → 原有 ChatInvestigation LangGraph（load/plan/execute/report/persist）→ Case Memory/Evidence/Trace。APIClient 不是公网负载测试；模型请求实际经过网络到阿里云。没有独立的 LLM 分类器，用户任务仅要求已有聊天最终回答附 prediction JSON；解析器不按关键词猜类别。

model=qwen-plus、temperature=0；模型 SDK/API 重试 0，样本重跑 0（上限要求为最多2次）。最多 4 次规划和1次回答/样本，Pilot 转发调用上限50次。所有模型、Prompt、代码与数据 hash 见 pilot-start.json。模型是别名，精确不可变权重版本 NOT_AVAILABLE；返回 model 字段逐请求保存。网页全部离线，未访问样本网站。DNS/TLS/RDAP 被双层策略禁止，纯本地 MCP 仍允许。RAG保留原有工具和文档；隔离环境无向量索引，本次可用 BM25，不另建免费/付费 embedding。

## 逐样本实际结果

| 样本 | 官方标签 | 预测 | 状态 | 模型调用 | 输入/输出 Token | Agent 秒 |
|---|---|---|---|---:|---:|---:|
| s-1b3ed058af276c7dd86b | legitimate | legitimate | completed | 3 | 20103/322 | 10.22 |
| s-1bbedfe64327e96b8323 | phishing | unknown | completed | 5 | 29264/741 | 23.77 |
| s-1bcc19c4189a463ab1c8 | legitimate | unknown | completed | 4 | 25178/651 | 19.46 |
| s-32754679f0fa0c695117 | legitimate | unknown | completed | 5 | 27033/469 | 14.74 |
| s-379883f3c9f05ddc8b79 | phishing | phishing | completed | 5 | 26944/782 | 24.04 |
| s-5442d5c04777e3e2c8f2 | phishing | phishing | completed | 5 | 26488/619 | 20.46 |
| s-6d2141939597490c8b78 | legitimate | legitimate | completed | 5 | 26699/495 | 15.86 |
| s-80d742a72c7c6dc749a1 | phishing | unknown | completed | 5 | 22322/584 | 19.30 |
| s-9b8dc695127d07d0c0d3 | legitimate | legitimate | completed | 3 | 18660/348 | 12.05 |
| s-a1b6351cfd9893da14cb | phishing | unknown | completed | 5 | 23961/595 | 19.75 |

每条原始回复、provider usage、ToolInvocation、MemoryRevision、Trace/Span、checkpoint 均保存。不得只保留成功记录。

## 风险指标

| 官方标签 \ 预测 | phishing | legitimate | unknown |
|---|---:|---:|---:|
| phishing | 2 | 0 | 3 |
| legitimate | 0 | 3 | 2 |

TP=2、FP=0、TN=3、FN=0；钓鱼 unknown=3，合法 unknown=2。

| 指标 | 分子/分母 | 结果 |
|---|---|---:|
| Accuracy | 5/10 | 50.00% |
| Precision（phishing） | 2/2 | 100.00% |
| Recall（phishing） | 2/5 | 40.00% |
| F1（phishing） | 4/7 | 57.14% |
| FPR | 0/5 | 0.00% |
| FNR（明确误判合法） | 0/5 | 0.00% |
| 钓鱼漏检或弃权率 | 3/5 | 60.00% |
| Coverage | 5/10 | 50.00% |
| 已决样本准确率 | 5/5 | 100.00% |
| Macro-F1（两个真实类别） | 两类 F1 的均值 | 66.07% |

phishing 为正类。Accuracy=(TP+TN)/全部10条；unknown 判为未正确分类，不能当 TN。Precision=TP/(TP+FP)；Recall=TP/(TP+FN+钓鱼unknown)；F1=2TP/(2TP+FP+FN+钓鱼unknown)。合法类 F1 同理，Macro-F1取两类均值。FPR=FP/全部真实合法样本；明确FNR=FN/全部真实钓鱼样本，同时单列 (FN+钓鱼unknown)/全部真实钓鱼，避免弃权掩盖漏检。Coverage=非unknown/全部样本。零分母为 NOT_AVAILABLE，不填虚假的0。

Wilson 95% 区间：{"accuracy": [0.236593090512564, 0.7634069094874361], "false_positive_rate": [0, 0.43448246478317476], "false_negative_rate_explicit": [0, 0.43448246478317476], "coverage": [0.236593090512564, 0.7634069094874361]}。分母仅5/10条，不能宣称统计显著；强制5:5抽样也不能代表实际流量先验分布。

## Agent 工程指标

| 项目 | 分子/分母 |
|---|---|
| 队列任务完成 | 10/10 (100.00%) |
| 结构化预测返回 | 6/10 (60.00%) |
| 全部显式工具执行（含OCR） | 72/72 (100.00%) |
| ToolInvocation账本执行 completed | 62/62 (100.00%) |
| PaddleOCR MCP执行 | 10/10 (100.00%) |
| 工具参数错误（账本） | 0/62 (0.00%) |
| 工具异常 failed | 0/62 (0.00%) |
| 工具结果 unknown | 0/62 (0.00%) |
| 附件证据可追溯 | 1157/1157 (100.00%) |
| 工具账本有 Span | 62/62 (100.00%) |
| Trace 完整结束且父链有效 | 30/30 (100.00%) |
| Agent 结果回填 checkpoint | 52/52 (100.00%) |

显式工具派发总数 72：其中 ToolInvocation账本62次（Agent动态选择52、附件解析二维码10），另有PaddleOCR MCP 10次，仅有MCP Span而未进入ToolInvocation账本，单独纳入总数，不漏算。框架自动执行的实体/记忆/持久化工具 Span 共 56，不冒充模型主动选择。账本调用名称统计：`{'qr_payload_decode': 10, 'extract_entities': 10, 'classify_scenario': 10, 'evaluate_risk_signals': 10, 'build_evidence_graph': 3, 'domain_similarity_check': 5, 'record_evidence': 7, 'compare_evidence': 7}`。MCP工具发现5次单列，不把list_tools当call_tool。离线策略拦截 0 次；本轮模型没有请求被禁止的网络方法。工具选择准确率 **NOT_AVAILABLE**（数据无工具选择标准答案）。证据定位完整仅证明来源链存在，不代表证据语义支持结论。

MemoryRevision 10 条；只验证本轮写入/隔离，不宣称已测多轮记忆能力。平均 Agent 耗时 17.965 秒，预处理另耗 487.98 秒。按各样本parse Trace加Agent执行计算，平均总处理 66.712 秒（解析平均48.748秒），不含离线数据下载和队列等候时间。初版按Span名称计框架工具为66，审计根据input.dispatch排除10个模型主动同名调用后为56；原始记录保留，分类指标未改变。

## Token、费用与停止条件

实际模型 HTTP 调用 45 次，缓存命中 1 次，平均 4.50 次/样本。实际API输入 246652、输出 5606 Token，usage 完整：True。Trace包含缓存回放的逻辑使用量，为输入253051/输出5733；其中缓存回放输入6399/输出127。Trace与provider+cache核对：True，缓存回放不再计入实际API费用。

API 实际扣费：**NOT_AVAILABLE**，接口未返回账单金额，不能将 Trace.cost 或估算当实扣。按北京/非思考档输入0.8元、输出2元/百万Token粗估 0.208534 元；[价格依据](https://help.aliyun.com/zh/model-studio/model-pricing)。未计免费额度、缓存折扣和账单差异。线性外推完整10,748条约 224.132 元，仅为本10条的粗估，非预算承诺，也没有实际运行。

响应缓存保存原始真实 provider JSON/SSE 字节，不生成假回复；请求 hash 包含模型与完整参数。pilot-start 存在后拒绝自动重跑，扩展需用户确认。当前已停止，后续模型调用0次。

## 复现限制与文件

公开源码 hash/数据版本：benchmarks/phish360_v1/dataset_manifest.json。原始数据和私有输出在 `.run\phish360\agent-pilot-v1`；可发布复算结果在 `benchmarks\reports\phish360-pilot-final-v1/metrics.json`。prepare-v1/v2 的失败记录也保留。GitHub commit查询受HTTP429/网络重置影响为 NOT_AVAILABLE，实际下载源码逐文件 SHA256 可核对。

OCR 配置请求 PP-OCRv5/mobile，但启动输出显示 PP-OCRv6_medium_det/rec，现有 artifact engine 字符串仍宣称v5；因此不能只用该字符串断言权重版本。本轮记录此标识问题，未按模型结果修改OCR或重跑。截图通过OCR转文本，未使用视觉LLM直接识别Logo/布局，不等同CrossPhire的CNN视觉编码器。

原始 ZIP 约5.32GB，仅按作者HTTP Range取得必要成员；全ZIP SHA256 **NOT_AVAILABLE**，记录ETag/长度、每个range及完整截图成员SHA256；两份Parquet全文件SHA256已保存。未重分发原始网页/截图。规则和Prompt不根据这10条结果调整；但模型预训练见过网页/基准的情况无法排除，不宣称零数据泄漏。

## 本次暴露的关键工程问题

10条回答阶段的JSON上下文有 10 条因现有整串trim_tokens截断而不再是完整JSON；HTML证据文件名在回答上下文可见 3/10，不能把成功上传等同于所有模态充分进入回答上下文。完整派生材料仍在数据库，未丢原始输入。

最终回答引用门禁触发回退 4/10；其中3条原始输出使用`[证据: UUID]`空格形式，现有门禁只接受精确ID而全部剔除引用，随后用保守摘录替换整段回答，prediction JSON也消失。另1条完全没有引用，拦截了无依据的明确分类。原始模型答案与最终业务答案分别保留；正式指标只评最终业务输出，不用原始答案替换它以抬高成绩。这些是工程/输出协议问题，不可全部归因于模型推理能力。个案还存在把第三方网站不属品牌官方域名视为可疑、输出未经核实品牌断言等现象；即使分类正确，也不代表解释事实正确。
