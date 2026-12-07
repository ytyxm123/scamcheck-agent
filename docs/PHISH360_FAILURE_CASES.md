# Phish360 Pilot 失败与未知案例

只分析本轮真实输出，不改标签、不补跑、不选择最好的一次。未知、格式失败、模型/工具错误分别保留。

## s-1bbedfe64327e96b8323

官方标签：phishing；实际预测：unknown；解析：missing_structured_prediction；队列状态：completed。

最终业务回答缺少可解析的结构化预测，按预先规则记unknown；不能从正文关键词补猜。

Agent动态工具：['extract_entities', 'classify_scenario', 'evaluate_risk_signals', 'domain_similarity_check']；离线阻止：0；附件证据137条；模型调用5次。

最终答复摘录（原始完整文本保存在私有输出，URL已失活显示）：

```text
我目前能依据这些原始内容提醒你核对，材料本身的真实性还没有确认：

- s-1bbedfe64327e96b8323.png：View Accounts [证据:cca85687-45ed-4185-99ca-2a414c534a3a]

- s-1bbedfe64327e96b8323.png：Move Money [证据:48c5fdc9-61e1-42a8-9417-bbeb05e0eebc]

- s-1bbedfe64327e96b8323.png：Explore Products [证据:0cc6310e-a8b0-48bc-b98b-a70dbbf4b8aa]

- s-1bbedfe64327e96b8323.png：View Services [证据:1de4997c-a324-42fb-b54d-9a56d76ce61e]

- s-1bbedfe64327e96b8323.png：Step 1 : Enhanced Account Security Verification Process [证据:07d6675b-8bf4-490d-8612-729b67f88faa]

- s-1bbedfe64327e96b8323.png：Your security question is used by us to verify your identity in case the computer you are using is not known to our system. [证据:9a069281-ce5f-4cc0-9659-cac0ac5a7150]

网址的基础记录不能证明招聘真实；没有完成的核验仍属于未知。
```

可追溯文件：.run\phish360\agent-pilot-v1/outputs/s-1bbedfe64327e96b8323.json；其中含Evidence/Artifact/Span/State原始记录。

## s-1bcc19c4189a463ab1c8

官方标签：legitimate；实际预测：unknown；解析：explicit_agent_output；队列状态：completed。

模型显式弃权：证据不足，不等于正确识别为合法。

Agent动态工具：['extract_entities', 'classify_scenario', 'evaluate_risk_signals', 'build_evidence_graph', 'record_evidence']；离线阻止：0；附件证据40条；模型调用4次。

最终答复摘录（原始完整文本保存在私有输出，URL已失活显示）：

```text
材料显示该页面为 Audi A8 变速箱保养技术文章，内容专业（含具体零件号如 01L-325-429-A、里程建议 25,000–40,000 英里、液压泵 cavitation 原理等），结构完整（含 Background、Parts Needed 等章节），无诱导输入账号密码、付款或下载等典型钓鱼行为[证据:27a0b9f2-67b9-4488-bdab-32da9a12123c][证据:ffdee9b3-3914-4f73-8369-ed60581b990c][证据:1541cb1d-845e-4ac8-b670-543ff693238b]。但域名 audipages.com 非奥迪官方域名（audi.com），且使用 HTTP 协议（无 TLS 加密）[证据:08f006c2-a8f6-491c-9b89-ec0581b1511e]，缺乏官网认证标识；离线材料中未见联系信息、公司注册信息或隐私政策等合法性佐证。线索矛盾：内容可信度高，但来源域名与协议存在高风险特征。证据不足确认其为官方合作站点或恶意仿冒，无法排除是第三方技术博客。故判定为 unknown。

{"prediction":"unknown"}
```

可追溯文件：.run\phish360\agent-pilot-v1/outputs/s-1bcc19c4189a463ab1c8.json；其中含Evidence/Artifact/Span/State原始记录。

## s-32754679f0fa0c695117

官方标签：legitimate；实际预测：unknown；解析：missing_structured_prediction；队列状态：completed。

最终业务回答缺少可解析的结构化预测，按预先规则记unknown；不能从正文关键词补猜。

Agent动态工具：['extract_entities', 'classify_scenario', 'evaluate_risk_signals', 'record_evidence', 'compare_evidence', 'compare_evidence']；离线阻止：0；附件证据216条；模型调用5次。

最终答复摘录（原始完整文本保存在私有输出，URL已失活显示）：

```text
我目前能依据这些原始内容提醒你核对，材料本身的真实性还没有确认：

- s-32754679f0fa0c695117.png：Europe [证据:05eb974d-3c92-4439-ab21-90e98f55c43e]

- s-32754679f0fa0c695117.png：English | Price Alert [证据:10f10968-27e9-40b6-b83a-a264d4a8e424]

- s-32754679f0fa0c695117.png：lowcost [证据:e718ec8a-db62-45c9-b485-b4e06148b31f]

- s-32754679f0fa0c695117.png：LATAM Chile flights and customer reviews [证据:98fb6e40-a032-4072-986e-9d74f4188123]

- s-32754679f0fa0c695117.png：Cheap flights [证据:89919d71-79e1-41ac-930b-4ed424944c20]

- s-32754679f0fa0c695117.png：Airports [证据:0b3a1155-282c-46f4-b414-57d165a8931b]

网址的基础记录不能证明招聘真实；没有完成的核验仍属于未知。
```

可追溯文件：.run\phish360\agent-pilot-v1/outputs/s-32754679f0fa0c695117.json；其中含Evidence/Artifact/Span/State原始记录。

## s-80d742a72c7c6dc749a1

官方标签：phishing；实际预测：unknown；解析：missing_structured_prediction；队列状态：completed。

最终业务回答缺少可解析的结构化预测，按预先规则记unknown；不能从正文关键词补猜。

Agent动态工具：['extract_entities', 'classify_scenario', 'evaluate_risk_signals', 'domain_similarity_check', 'record_evidence']；离线阻止：0；附件证据63条；模型调用5次。

最终答复摘录（原始完整文本保存在私有输出，URL已失活显示）：

```text
我目前能依据这些原始内容提醒你核对，材料本身的真实性还没有确认：

- s-80d742a72c7c6dc749a1.png：estpac [证据:2c2044ca-4af6-4f22-a1c3-c1e6e50492de]

- s-80d742a72c7c6dc749a1.png：MasterCard. [证据:b4154fd0-b890-4144-909c-25e846818ba2]

- s-80d742a72c7c6dc749a1.png：SecureCode. [证据:b339b7b9-a8c4-48cb-9ba3-1daac884ae82]

- s-80d742a72c7c6dc749a1.png：Step 1 [证据:0566cebf-98f9-489f-b882-28ff8c2cdf44]

- s-80d742a72c7c6dc749a1.png：Step 2 [证据:9b148020-1eb5-4ddb-812b-89d5d3814f50]

- s-80d742a72c7c6dc749a1.png：Step 3 [证据:eb0a413d-ef85-453a-8a0e-8c655848c573]

网址的基础记录不能证明招聘真实；没有完成的核验仍属于未知。
```

可追溯文件：.run\phish360\agent-pilot-v1/outputs/s-80d742a72c7c6dc749a1.json；其中含Evidence/Artifact/Span/State原始记录。

## s-a1b6351cfd9893da14cb

官方标签：phishing；实际预测：unknown；解析：missing_structured_prediction；队列状态：completed。

最终业务回答缺少可解析的结构化预测，按预先规则记unknown；不能从正文关键词补猜。

Agent动态工具：['extract_entities', 'classify_scenario', 'evaluate_risk_signals', 'domain_similarity_check', 'record_evidence', 'compare_evidence']；离线阻止：0；附件证据121条；模型调用5次。

最终答复摘录（原始完整文本保存在私有输出，URL已失活显示）：

```text
我目前能依据这些原始内容提醒你核对，材料本身的真实性还没有确认：

- s-a1b6351cfd9893da14cb.png：mbna [证据:c1b9d9c6-127e-420d-a1a3-c8586daf7207]

- s-a1b6351cfd9893da14cb.png：Home [证据:b1785e9f-8760-4368-8927-75efcfdc9f83]

- s-a1b6351cfd9893da14cb.png：Contact Us [证据:4c3fa76c-2567-48f0-87b5-aa0dc9002060]

- s-a1b6351cfd9893da14cb.png：Credit Cards [证据:afba9507-d832-47b2-98c3-2f61f15882c4]

- s-a1b6351cfd9893da14cb.png：Sery [证据:b553eb6b-7d82-4640-9259-329433092534]

- s-a1b6351cfd9893da14cb.png：Hello Again ! [证据:e5465dde-58e9-4557-970c-cc6e797603e2]

网址的基础记录不能证明招聘真实；没有完成的核验仍属于未知。
```

可追溯文件：.run\phish360\agent-pilot-v1/outputs/s-a1b6351cfd9893da14cb.json；其中含Evidence/Artifact/Span/State原始记录。

## 数据与执行层发现

- 两条原始label.txt为空，采用作者Parquet已有标签；原文件保留，未人工补标。
- OCR声明v5与实际启动权重名称v6不一致，属于可复现性风险，本轮不在测评中偷偷修后重跑。
- 图片经OCR后输入文本模型，Logo和布局等视觉线索可能丢失；本轮未独立标注OCR正确率，不能把所有分类失败归因于OCR。
- 现有提示词偏保守核验与招聘风险，和网页二分类存在任务差异；这只是可解释假设，不是已证明的因果结论。
- 实际回答Prompt JSON 10/10被整串token截断；HTML/结构字段可能未进入最终回答上下文，具体逐条记录见metrics.answer_path_audit。
- 4/10最终答案触发grounding_fallback：3条引用冒号后有空格，精确ID校验全部移除；1条无引用。回退替换掉prediction字段，按冻结规则记unknown。
- 正确标签也可能伴随未经核实的解释，例如断言某品牌从不发某类优惠；不将类别正确当作解释可靠。
- 工具结果回填成功、引用ID存在、Trace完整均不等于最终判断正确。
- 本轮不根据这些失败修改Prompt或扩大样本；新方案应使用新实验编号和独立确认的预算。
