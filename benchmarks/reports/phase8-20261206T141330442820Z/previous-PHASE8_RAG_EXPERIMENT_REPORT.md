# RAG 首轮真实检索

数据：8篇有出处但未人审的短摘要，8条查询（开发2/验证2/测试4）。全部采用现有text-embedding-v4/1024维、同一冻结数据，LanceDB向量距离沿用现有默认，BM25用生产中文bigram/英文词tokenizer，混合RRF k=60。没有将新语料灌入用户生产知识库。模型是供应商alias，非固定权重revision。

| 方案 | 实际Query数 | 平均耗时ms | 正式排名指标 |
|---|---:|---:|---|
| A | 8 | 419.94 | N/A |
| B | 8 | 0.22 | N/A |
| C | 8 | 420.18 | N/A |
| D 混合+Reranker | 0 | N/A | 未配置验证过的Reranker |

耗时：A含query embedding及LanceDB搜索，不含索引构建；B只BM25；C按A+B+融合组合计算。非并发/SLA试验，单次测量无置信区间。完整排序/score逐Query保存，D没有伪造替代排序。

Recall@5/10、MRR@10、NDCG@10全部N/A：人工确认0。公式：Recall相关集合命中/所有gold相关；MRR首个相关倒数；NDCG增益2^grade-1/log2(rank+1)除理想DCG；正相关定义grade>0。公式实现有手算回归测试，不靠LLM判分。8条试标确认后才能讨论真实效果；测试gold未冻结。

这轮完成A/B/C运行及D缺失披露，未完成四组正式有标签对比。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141233229329Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。