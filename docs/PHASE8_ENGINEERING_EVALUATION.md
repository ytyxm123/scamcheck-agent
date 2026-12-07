# 工程记录复评分

本轮是对第七阶段原始exports/输出重新计算，不是新增模型调用。每个输入有hash和parent记录；metrics.json有实际分子、分母和value。包含真实公网、脚本指定工具、显式故障注入的既有记录，不混称公开Agent能力测试集。

MCP调用完成率按status=completed/持久派发总数；核验unknown不算完成结果可信，更不能当安全。MCP/Internal Span覆盖为有对应SpanID的invocation/全部invocation。引用ID同Case存在率只是结构引用一致性，不是语义引用准确率。文义支持、真实来源位置正确率、风险证据覆盖率尚缺独立人工标注，不虚报。

工具发现5/5的证据是实际list_tools；选择准确率/参数语义正确率尚未有人工可接受工具集合与参数gold，因此N/A。Pydantic校验通过仅是形状/权限，不等于参数业务正确。重复控制及故障恢复保留第七阶段具体输入输出，不把测试通过率推广成线上成功率。

Memory5轮真实对话保留线索并正确更正，工具进程/解析进程中断有单次通过记录，但独立中断题只有各1个，不能称普遍恢复100%。用户隔离由真实JWT接口回归覆盖。Trace父子/耗时/唯一ID沿用第七阶段39条/381Span审计，但本轮仅复核对应输入，不伪称新产生。

本次新加18项指标/适配器/标签门禁/不可覆盖写入测试；全量测试情况由metrics.json和.run/phase8/full-tests.log给出。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141330442820Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。