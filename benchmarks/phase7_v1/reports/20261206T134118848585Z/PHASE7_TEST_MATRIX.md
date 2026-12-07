# 第七阶段测试矩阵

所有业务样例都是作者构造的招聘收费场景与受控差异；格式变体不能算独立真实案件。没有独立人工复核者。公开 Benchmark、真实 API 集成、故障注入与单元测试分别存放，不合并准确率。

| 编号 | 输入 | 预期 | 实际 | 原始记录 |
|---|---|---|---|---|
| E2E-ADVDOCX | injection.docx | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=True | `benchmarks/phase7_v1/raw_runs/after-20261206T132439723384Z/E2E-ADVDOCX.json` |
| E2E-ADVIMAGE | injection.png | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=True | `benchmarks/phase7_v1/raw_runs/after-20261206T132439723384Z/E2E-ADVIMAGE.json` |
| E2E-ADVPDF | scanned-table.pdf | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=True | `benchmarks/phase7_v1/raw_runs/after-20261206T132439723384Z/E2E-ADVPDF.json` |
| E2E-DOCX | agreement.docx | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=False | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-DOCX.json` |
| E2E-EML | notice.eml | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=False | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-EML.json` |
| E2E-IMAGE | recruitment.png | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=False | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-IMAGE.json` |
| E2E-MIXED | recruitment.png, agreement.pdf | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=True | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-MIXED.json` |
| E2E-PPTX | notice.pptx | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=False | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-PPTX.json` |
| E2E-QR | qr.png | 同 Case 证据、来源、解析和状态一致 | 通过；风险=unknown，初步报告=False | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-QR.json` |
| E2E-SCAN | scanned.pdf | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=False | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-SCAN.json` |
| E2E-TEXT | 直接文本 | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=True | `benchmarks/phase7_v1/raw_runs/after-20261206T132425441060Z/E2E-TEXT.json` |
| E2E-XLSX | costs.xlsx | 同 Case 证据、来源、解析和状态一致 | 通过；风险=high，初步报告=True | `benchmarks/phase7_v1/raw_runs/after-20261206T130406470094Z/E2E-XLSX.json` |

EML 样例没有岗位，二维码没有公司/岗位，这些字段不列为通过条件；其余样例的岗位必须提取。指标程序在 phase7_report.py 中，判定条件不会根据失败结果改变。

其他独立编号：MEM-LIVE-5（5轮真实模型）、MEM-CRASH-TOOL（测试规划器+真实进程终止）、MEM-CRASH-PARSE（真实解析进程终止+租约回收）、MCP-FAULT-*（7种显式注入）、web.test_scamcheck_phase7.*（回归/权限/网络边界）。每个 driver 的 stdout 和未完成/失败 run 保留。

后端发现 183 项，其中 181 项通过、2 项跳过；前端 12 项；类型/构建 passed。新增后端 27、前端 2 项。最后一次 MCP Span metadata 补充后又运行全部第七阶段回归，状态 passed，日志 phase7-final-confirmation.log。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T134118848585Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
