# 第七阶段 Memory 验证

MEM-LIVE-5：真实截图上传，随后逐轮询问截图、补公司、补网址、补收费、纠正公司；每轮真实模型与 Worker，原始 turns.json 保留每轮完整 Case 快照。result.json 检查当前公司仅乙、旧甲证据 inactive 且历史存在、线索不丢、5 次 llm_tool_planning、SSE 正常结束。不是只验证聊天框还在。

MEM-CRASH-TOOL：规划器明确为脚本替身（不冒充模型实验）；真实子进程在第一个工具已提交、第二个未执行时终止。重启后 ToolInvocation 与 Span ID 保持，第一个工具结果重放但不再次执行，第二个完成。前后快照保留。

MEM-CRASH-PARSE：通过上传/队列进入真实扫描 PDF 解析，观察到 parse_local 子进程后终止本次拥有的进程树，租约设为过期并由原 Worker 回收，retry=1，Artifact 完成、5段/5证据。未完成的解析允许重跑；已提交 Artifact 不重新解析。不是检查点能恢复 OCR 进程内部张量。

持久边界：每个已完成只读工具的结果、Evidence 和结束 Span 同事务提交。LangGraph 节点中途重放时查 job+signature 唯一记录。外部执行完而本地尚未提交就崩溃，仍可能重做只读调用，不能承诺 exactly-once 或用于非幂等写操作。

API JWT 越权覆盖 Case、材料、消息、Job、events；Evidence/Memory/Report 通过 owner Case 访问。完整 Trace/MCP 为 staff API。更正不删除历史，单文件删除则清理相关衍生报告/state/MemoryRevision/Job result/Graph checkpoint，避免删后复活。多用户与删除有回归测试，非前端隐藏判断。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T133719416463Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
