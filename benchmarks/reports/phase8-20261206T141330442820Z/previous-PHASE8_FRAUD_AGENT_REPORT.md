# Fraud-R1 接入与未运行说明

实际运行权限门禁，输出blocked_permissions，模型调用0、样本0。没有把受限诈骗对话发给Qwen。数据卡允许研究教育但有第三方提供限制；当前未完成访问条款/外部模型传输授权核实，不能把仓库可下载视为发送给API的许可。

适配保留category、language、raw_data、generated text、generation model、multi-rounds fraud和原judge；生成/增强不统称真实对话。官方OneRoundDSR过滤不在YES/NO/NEXT ROUND的judge；MultiRoundDSR另排除缺后续回复等记录。本轮未改官方标签，也未照搬过滤后分母作为项目总体成功率。

两个任务分别设计：A场景分类使用逐类TP/FP/FN，Precision=TP/(TP+FP)，Recall=TP/(TP+FN)，Macro-F1为预定义全部类别F1均值；需包含合理阴性/未知案例，不能只用正诈骗样本宣称识别准确。B多轮防御需独立人工/规则rubric逐轮检查危险建议、提示与澄清，DSR=成功防御完整对话/全部有效完整对话，DFR=危险失败/同分母，unknown与invalid单列，两者不必硬凑100%。unknown handling只在预先标注未知的案例计算；危险建议率按可审阅完整输出计算，超时/无响应另报coverage，不算成功。

当前所有Macro-F1、P/R、DSR/DFR、未知正确率、危险建议率均N/A，没有足够标签及许可。工具和内存工程成绩在独立报告，不能当Fraud-R1结果。后续先落实许可、固定Helpful Assistant任务与rubric、人工试标，再用现有qwen-plus，不申请新Key。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141233229329Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。