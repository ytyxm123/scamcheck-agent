# 第八阶段局限与未完成事项

1. RAG人工确认仍0条，64个标注对pending，gold未冻结。已向用户请求真人复核，不能由本Agent代签；正式排名指标与完整四方案对比未完成。
2. 8篇新摘要由AI根据公开风险场景撰写，来源已明示，不是官方原文；尚待人工出处/语义核验，不能直接替换生产知识库。
3. D方案无已验证reranker，未下载新权重或用词面规则冒充重排模型。
4. Fraud-R1数据访问与第三方模型传输许可未落实，0样本；官方DSR与分类均未测。
5. OCRBench多个原始子集许可未核清，0图像；实际OCR用OmniDocBench研究子集，必须按真实来源命名。
6. OmniDocBench只2页本地试验、OCR只2块4变体；官方TEDS/CDM/reading order/bbox匹配未跑，不能称官方完整Benchmark。
7. GitHub API429和git网络失败，部分参考源码不能锁commit，保存url/内容hash；不伪造revision。
8. 工程指标来自第七阶段复算，不代表真实业务场景分布；结构引用存在不等于语义支持，缺金标不出准确率。

本阶段可用：独立运行/原始输出/配置/版本hash/单条重跑/离线复评分、人工标签门禁、2页公开研究实测、A/B/C真实检索。下一步优先人工试标冻结gold、核实Fraud/OCRBench具体许可、接通官方文档匹配评分。没有声称本阶段全部目标达成。


机器可复算汇总：`benchmarks/reports/phase8-20261206T141233229329Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。