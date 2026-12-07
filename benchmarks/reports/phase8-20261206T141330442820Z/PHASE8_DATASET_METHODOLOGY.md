# 数据集构建与冻结

RAG v1：8篇AI撰写的短摘要、8条有场景出处的设计查询、64个待判断query-document对。不是官方原文或人工标注。来源为中国就业网、工信部地方通信管理局与司法部普法平台公开提示，sources.json保留URL/日期/抓取状态/hash。原文仅私有研究缓存。摘要明确content_origin=ai_authored_paraphrase_pending_human_source_review，不伪装官方文章，引用需真人核对。

development2、validation2、test4，按风险场景group隔离；同源文章在集合间共享，已披露，不能声称来源完全独立。8篇语料较小，Recall@10会被语料规模轻易饱和，不能据此证明泛化。manifest冻结输入、SHA256，gold尚未冻结；无人工确认则全为pending，不评正式排名。

OmniDocBench从1651页官方标注中，在推理前固定选择：simplified_chinese/english各自包含table的image_path字典序第一项；共2页。不是随机挑成功样例，不能代表全数据。原图/标注仅raw私有保存，manifest记录数据revision、选择规则和hash。OCR从这两页选择按order第一个>=20字符的非ignore文字块，裁剪后原尺寸/0.5尺寸配对，共4次，独立文字块仅2个。只用于公开研究样例诊断。

原第七阶段合成数据仅用于工程复算，不合并公开OCR/文档分母。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141330442820Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。