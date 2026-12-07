# Case Memory

1. 短期：最近10条消息，每条有token预算；材料、历史状态、工具结果分别限制进入规划上下文的token数量，复用原tokenizer/embedding配置。
2. Case长期：SQL保存用户陈述、Artifact、Segment、Evidence、报告、最近观察与未核实问题。CaseMemoryRevision保存更正/完成时的前后状态；更正通过evidence ID将旧证据inactive，不静默覆盖，也不将另一用户Case混入。
3. 流程状态：LangGraph SqliteSaver按Case UUID保存节点状态。ask调用真实interrupt；新一轮材料使用Command(resume)继续，进程重启后仍可恢复。失败Job可有限重试，同版本从checkpoint恢复；版本已变化则重新载入。中断不是只保留聊天窗口。

用户提供的信息始终标记user_provided/extracted_unverified。摘要不是权威事实。原文密码、完整银行卡/身份证在进入持久化文本前脱敏；原文件私有短期保留，Worker按默认24小时清理，用户也能删除Case。原文件仍可能含敏感内容，不宣传端到端加密或完全无敏感数据落盘。

用户级偏好已有独立模型，但本轮未接入偏好设置API/UI，不宣称其完整可用。没有把历史AIFriends用户、聊天或角色数据复制到新数据库。
