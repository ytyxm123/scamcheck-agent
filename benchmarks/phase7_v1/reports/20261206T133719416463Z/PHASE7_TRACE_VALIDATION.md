# 第七阶段 Trace/Span

已结束 Trace 39 条、Span 381 条；自动一致性问题 0 项。范围是本阶段只读导出的验收数据库，不含未结束或历史业务 Trace。

使用原有 TraceRecorder/Trace/Span，新增 opt-in durable 写入，旧聊天仍保持批量模式。SpanID 有唯一约束；子节点关联同 Trace 的父 Span；开始/结束/耗时自动复算。已完成工具在进程终止前落库；恢复沿用 Trace 和根 Span，并把未完成的旧子 Span 标为 worker_interrupted。

调查链记录 request_received、load_case_state、extract_entities、retrieve_case_memory、llm_reasoning、MCP discovery/调用、具体内部工具、report、memory_persistence/clarification_persistence。解析链记录 parse_request → artifact_validation、artifact_parsing → PaddleOCR.ocr/qr_payload_decode。API接收/验证 Span 是后续修复加入，首轮已存 raw 记录并非都包含这些新节点，不回填历史 Span。

MCP Invocation ID、schema、参数 hash、重试/状态记录到 metadata；完整材料/密码/银行卡/身份证不写入本阶段 Trace，实际自动回归用已知敏感哨兵检查。Trace 存通用 Case/Artifact UUID；业务原文件仍私有短期落盘，不能宣传完全无敏感存储。

管理员前端新增按 parent_span_id 缩进；历史孤儿/环不隐藏而标警告，running 不显示为成功。相关前端逻辑测试通过。未声称已人工逐条浏览全部 Trace。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T133719416463Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
