# 第七阶段 MCP 与内部工具

实际 Security Server：独立官方 SDK stdio；Client initialize → list_tools/schema → call_tool → 解析 → ToolInvocation/Evidence/Span。engineering-* 的 live-discovery.json 与 live-mcp.json/只读 export 可核对。

| 实际工具 | 结果 |
|---|---|
| dns_lookup | 真实公网 DNS 数据 |
| tls_certificate_inspect | 协议完成，SSLCertVerificationError，核验 unknown，不关闭证书验证 |
| rdap_lookup | 真实 RDAP 数据；缺失字段保留空 |
| domain_similarity_check | 真实算法线索，不确认品牌归属 |
| qr_payload_decode | 真实 ZXing 解码；opened=false；不打开二维码链接 |

上述 5 工具使用脚本指定 Graph execute 动作以覆盖全部协议；不声称模型每次都会自行选择全部工具。业务端到端另外使用真实模型选择。

故障 MCP Server 明确标注 synthetic_fault：DNS timeout、RDAP429、TLS fail、NXDOMAIN、异常 JSON、断开、恢复，共7类，均使用真实 stdio 协议、合成返回/退出。不是实际公网故障。失败/未知均不判安全；断开最多1次重试，恢复第二次成功；异常 JSON 修复后0次重试。记录包含schema、Invocation/Span、耗时和 error_types。

10个内部工具均经 Schema 正常/异常参数回归与 Graph 调度/Span 测试；这组调度测试明确使用脚本模型与 RAG stub，真实 RAG 另有现有 embedding/LanceDB 探针。原始真实模型调用过的工具集合和逐 Case 指标见 JSON 的 observed_internal_tool_names/tool_metrics，不能将测试替身调用算成实际模型自动决策。

统计口径：internal_committed_dispatches/mcp_dispatches 为持久派发记录条数；retry_count 为同次只读派发内重试（恢复中未完成重做另记）；unknown_or_failed 包括核验未知，不等于服务崩溃；mean_dispatch_ms 为派发耗时均值（不含排队/LLM）；duplicate_blocks 从 Span 统计。框架直接实体/记忆/报告调用以独立 Span 可见，不混入工具派发账本分母。

| Case / ID前缀 | 内部派发 | MCP派发 | 失败或未知 | 重复阻断 | 重试 | 平均派发ms |
|---|---:|---:|---:|---:|---:|---:|
| E2E-TEXT / 0b5a7ac1 | 4 | 0 | 0 | 0 | 0 | 4.5 |
| E2E-IMAGE / 50490675 | 9 | 1 | 0 | 1 | 0 | 980.0 |
| E2E-SCAN / 6cdce712 | 9 | 0 | 0 | 1 | 0 | 126.22 |
| E2E-DOCX / 0294bf00 | 8 | 0 | 0 | 2 | 0 | 97.5 |
| E2E-PPTX / 3cbf0dc7 | 7 | 0 | 0 | 0 | 0 | 217.43 |
| E2E-XLSX / 9c8e2300 | 9 | 0 | 0 | 3 | 0 | 113.89 |
| E2E-EML / 1769e6d3 | 6 | 4 | 1 | 0 | 0 | 3980.4 |
| E2E-QR / 975cd13b | 6 | 4 | 1 | 0 | 0 | 4281.8 |
| E2E-MIXED / a2f34086 | 10 | 1 | 0 | 2 | 0 | 1011.45 |
| E2E-TEXT / 066e473b | 4 | 0 | 0 | 0 | 0 | 1.0 |
| E2E-ADVIMAGE / 0cdc4200 | 4 | 1 | 0 | 0 | 0 | 1243.6 |
| E2E-ADVPDF / 0a5b99cd | 4 | 0 | 0 | 0 | 0 | 1.25 |
| E2E-ADVDOCX / a98a5985 | 4 | 0 | 0 | 0 | 0 | 1.25 |
| 多轮记忆真实API验收 / 09bc22a8 | 4 | 5 | 1 | 0 | 0 | 5142.22 |

同名Case可能是独立补测输出，按ID区分；不当成独立真实案件。时延是在本机部分并行任务条件下测得，不用于部署容量或服务SLA结论。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T134118848585Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
