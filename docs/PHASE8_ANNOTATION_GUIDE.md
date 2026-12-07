# 人工标注规范与当前状态

已准备REVIEW_FORM.md与annotations.pending.json：8个问题×8篇语料，64对。人工确认0个Query；当前不得计算正式Recall/MRR/NDCG。没有把AI生成标签冒充人工。

步骤：先核对摘要与source URL含义，再读查询expected_information；对所有候选文档评0不相关、1部分支持、2直接支持，填写supporting_passage、annotation_reason、annotator真实姓名/代号、annotator_type=human、review_status=confirmed。摘要依据不足先修订为新语料版本，不静默改冻结v1。最好两人独立试标再裁决，保存原始分歧；目前没有第二人复核，不伪造一致率。

另存annotations.reviewed.json；最终测试gold冻结hash后才正式评分。评分门禁检查完整判断池、唯一query/document、等级、人工身份/理由与confirmed。0相关文档的空gold独立评拒答，不写Recall=1；pending与未标注绝不当0。

正式汇总只取split=test；开发/验证单独报告；不根据测试排名改标签或调参。当前脚本保存逐Query指标，未实现可冒充官方的宏汇总，审阅时必须按split明确分母。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141330442820Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。