# 第七阶段 RAG 检查与标注计划

真实索引：3篇作者编写的公开提示摘要，每篇本身很短，直接作为一个块，不能说已实现复杂文档切分。使用现有 text-embedding-v4 /1024维 + LanceDB、BM25、RRF(k=60)，TopK最多5，保留document_id/title/source_url/date/license。用户上传材料不会入库为可信防诈骗规则。

rag-* / retrieval.json 记录3次真实检索，包括招聘收费、主体差异、天气等域外问题。只有3篇文档，域外问题也会返回这些文档，暴露出缺乏相关性门控/知识覆盖不足的问题；不随意设未验证阈值来制造好看的结果。两条教育部来源本次浏览未成功，不等于证明链接失效；人社来源可访问；源内容仍需逐条人工复核。日期不代表有效状态，当前未实现失效法规过滤，也不把旧日期自动当失效。

| 指标 | 结果 | 原因 |
|---|---|---|
| Recall@5 / Recall@10 | N/A | 独立人工标注查询0条 |
| MRR@10 / NDCG@10 | N/A | 无可靠相关性等级/完整gold |
| reranker前后变化 | N/A | 学习式reranker未配置，不能把RRF称作学习重排 |

标注方案与8条待标注查询：benchmarks/phase7_v1/rag/annotation_plan.json。双人独立0/1/2级标注、分歧裁决、冻结语料与gold、按场景隔离改写。Recall分母为非空gold相关文档数；MRR首个相关名次倒数；NDCG按2^grade-1折扣并除理想排序；空gold另报拒答/空召回，不算Recall=1。pending标签不参与指标。

## 公开数据与许可核对（未运行得分）

- [Fraud-R1官方项目](https://github.com/kaustpradalab/Fraud-R1) 链到[受限数据卡](https://huggingface.co/datasets/Chouoftears/Fraud-R1-LLM-Defense-Fraud-Benchmark)：卡上MIT标签同时存在研究/教育、不可向第三方提供等访问条件，不能只看标签。当前未同意门禁、未下载/再分发该数据。其多轮抗诱导任务不同于材料证据核验。
- [OCRBench项目](https://github.com/Yuliang-Liu/MultimodalOCR) 代码MIT，面向OCR/文本视觉任务；各组成数据来源许可尚需逐一确认。本轮未打包数据、未报告分数。
- [OmniDocBench代码](https://github.com/opendatalab/OmniDocBench) Apache-2.0；[数据卡](https://huggingface.co/datasets/opendatalab/OmniDocBench/blob/main/README.md) 提供页/版面/文本/表格标注。代码许可不等于所有原始页面的使用权已核实，本轮不分发、不声称跑过官方评分。

本轮优先使用明确标识的作者合成变体满足工程覆盖，不将其替换成公开 Benchmark 名字。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T133719416463Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
