# 第七阶段端到端验收

日期：2026-12-06。结论：验证本地工程闭环，不能作为正式诈骗识别 Benchmark 成绩。

所有业务样例都是作者构造的招聘收费场景与受控差异；格式变体不能算独立真实案件。没有独立人工复核者。公开 Benchmark、真实 API 集成、故障注入与单元测试分别存放，不合并准确率。

当前选取 12 种测试编号的最新完整执行，结构化验收通过 12/12；全部修复后执行记录 13 份（含补测，不能当独立任务）。字段条件及原始路径见 PHASE7_TEST_MATRIX.md。

## 实际链路

真实 JWT/multipart → DRF 路由 → 独立数据库队列 → Worker 子进程 → 本地真实解析/MCP → LangGraph 与现有 qwen-plus → 带出处的规则报告/追问 → SQL Case Memory。APIClient 使用真实 Django HTTP 处理栈，未用 TCP 或浏览器替代；另有本地运行地址 smoke 记录，不声称已云部署。

PNG OCR 使用官方 PaddleOCR MCP + CPU shim；PDF/扫描 PDF/DOCX/PPTX/XLSX/EML 均实际上传后解析。扫描表格额外 E2E-ADVPDF 验证。Office 定位来自原段落、表格行、slide/shape、sheet/cell/formula；无可靠页码不编造。

E2E-MIXED 中截图/PDF 保存在同一 Case，依次调查并补充文本/网址，输出公司、手机号、培训金额三类差异及证据 ID。只提示需核对的差异，不断言所有不同主体都属于诈骗。

## 来源与真实失败

报告引用、信号/冲突引用均按该 Case 的数据库 Evidence 检查；MCP Evidence 指向持久 ToolInvocation。图片 bbox 自动检查是否在图内，PDF 页码/原文与 Segment 一致。这些是自动结构和文本一致性检查，不替代人工逐字核对 bbox。

修改前真实文本/DOCX 没有岗位；已修复并保留 before-*。第一轮有初步报告丢检索来源，已修复并以独立 E2E-TEXT 补测保留 3 个知识来源，原报告不改。MCP 异常 JSON 被 AnyIO 包装而误重试一次，修复后真实协议注入复验 retry=0。解析中断工具先两次因自建进程范围校验拒绝终止，不能算中断成功；第三次独立运行成功，原日志仍在。

并行重任务时，一次继承错题模块 MCP 回归退回 local 导致断言失败；独立复验通过，最终串行结果以 full-regression-final.log 为准。未改断言或放宽 8 秒标准，不能据此宣称彻底解决所有服务冷启动问题。

## 回归与保护

后端发现 183 项，其中 181 项通过、2 项跳过；前端 12 项；类型/构建 passed。新增后端 27、前端 2 项。最后一次 MCP Span metadata 补充后又运行全部第七阶段回归，状态 passed，日志 phase7-final-confirmation.log。

原 AIFriends 236/236 源文件哈希一致；既有集成 JSON 4/4 一致。未修改原账号或服务器。

本地 TCP HTTP smoke：`benchmarks/phase7_v1/raw_runs/http-20261206T133802364538Z/result.json`，检查结果 `{"frontend_status": 200, "login_ok": true, "case_list_status": 200, "ordinary_trace_admin_status": 403, "upload_status": 201, "parse_job_status": "completed", "investigation_status": "completed", "report_present": true, "upload_validation_span": true, "request_received_span": true}`。

## 可以演示 / 还需验证

可演示：上传与证据定位、组合材料核验、多轮补充/更正、只读 MCP、报告追问、管理员 Trace。自动验收范围见矩阵。人工仍需核对复杂版面/低清图、真实业务语境、证据位置及误报；端点返回成功不等于研判正确。

公开 Fraud-R1/OCRBench/OmniDocBench 未运行；RAG 人工 gold=0，四项排名指标不报告数值。下一阶段优先：1.扩展且人审冻结业务/检索 gold；2.优化 CPU 解析冷启动并测部署资源；3.生产沙箱、出站网络与更广语义误报测试。

仍有限制：风险规则只覆盖少数要求与否定，high/unknown 尚未校准；OCR/Docling 首次加载和本次并行运行较慢；无 OS 强沙箱/杀毒/公网并发验证；材料数、证据数和上下文有上限；报告正文为确定性规则，模型负责规划工具；不可由几个合成样例推导真实诈骗识别准确率。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T134118848585Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
