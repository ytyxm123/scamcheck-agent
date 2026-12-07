# 第七阶段：修改前实现审计

审计日期：2026-12-06。依据当前源码，而非功能列表；此文件保留修改前发现，修复结论另见本阶段验收报告。

| 能力 | 修改前判断 | 源码依据及缺口 |
|---|---|---|
| 登录及 Case 隔离 | 已实现，需 API 复验 | views.owned/JobDetail 均按 owner 查询；Trace 另走管理员权限 |
| LangGraph 规划 | 已实现 | agent.plan 调用现有模型；异常明确标记 degraded_rules；报告主体为确定性规则，不是自由生成研判 |
| 图片 OCR | 已实现，需完整链路复验 | parsing 经官方 PaddleOCR MCP；失败有显式库回退；已有真实调用记录 |
| PDF/扫描 PDF | 部分实现 | Docling CPU/OCR/page/bbox；尚无完整上传到 Agent 报告的逐格式证据 |
| DOCX/PPTX/XLSX | 部分实现 | DOCX 仅 Docling item 序号；PPTX 重新抽取时漏表格；XLSX 单元格/公式仅存 metadata，未成为可引用证据 |
| EML | 部分实现 | 正文已抽取，From/To/Subject/附件及 HTML href 尚未全部进入证据 |
| 跨材料对比 | 部分实现 | compare_evidence 仅识别收费与不收费；无公司/联系人/金额差异定位 |
| 实体 | 部分实现 | 公司/网址/手机号/金额；缺岗位，中文公司正则容易带前缀 |
| 证据 | 部分实现 | Case FK、segment/page/bbox；报告未带文件名/MIME；MCP 无持久 invocation 关联 |
| 记忆及更正 | 已实现基础版 | Case.state+revision+MemoryRevision+短期消息；需实际多轮测试；并非个人偏好记忆产品 |
| 中断恢复 | 部分实现，有重复风险 | SqliteSaver 节点级恢复；execute 内多个工具仅有 last_tool 记录，中途终止可能重做完成工具 |
| MCP | 已实现实际协议 | 独立 FastMCP，initialize/list/call；5 工具；未知不算安全；尚缺格式异常校验和故障矩阵 |
| 10 内部工具 | 已实现注册及 Schema | 需逐工具正常/异常/Graph/Span 记录；部分框架内部调用未单独计 Span |
| Trace/Span | 部分实现 | SpanID/parent/duration 有字段；finish 才 bulk_create，中途崩溃丢 Span；解析子 Span 未全部挂父节点 |
| RAG | 部分实现 | 3 篇作者编写有来源摘要，BM25+真实 embedding/LanceDB+RRF；每篇一块；无可靠人工相关性标签 |
| Reranker | 未实现 | rag 返回 available=false，无模型或重排结果；不得宣称重排提升 |
| 上传安全 | 部分实现 | 大小/图片格式/ZIP 比率/路径/宏校验；PDF 只查头；MIME 未比对；需边界测试 |
| SSRF | 部分实现 | DNS 公网校验/固定 IP/TLS/重定向；domain_name 会接受非 HTTP scheme 后截 hostname，须修复 |
| 删除 | 部分实现 | Case 删除线程及文件；单文件删除后旧 state/report 仍可留衍生信息，须清理 |
| 公共 Benchmark | 未验收 | 开发样例、真实端到端、公开 Benchmark 必须分开；无公开准确率可报告 |

## 审计约束

- 旧实验和原 AIFriends 只做哈希核验，不改动。
- 新测试材料标为作者合成业务样例，不冒充真实诈骗记录或公开 Benchmark。
- 真实外部 MCP、协议故障注入、LLM 替身回归测试分别标识。
- 修复不证明准确率或规模能力；人审标注、生产隔离和公众服务稳定性仍需独立验证。
