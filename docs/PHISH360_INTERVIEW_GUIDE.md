# Phish360 实验面试说明

**为什么选它？** 作者提供URL、HTML、真实截图和phish/legit标签，适合测试本项目离线材料核验，但不是带工具调用标准轨迹的通用Agent Benchmark。

**到底跑了什么？** 一套现有ScamCheck Agent，原始test固定10条、每类5条，用qwen-plus真实执行。没有另外写一个模型分类脚本：输入经现有上传、队列、PaddleOCR MCP、LangGraph工具循环、回答、Memory与Trace，最后只对已有回答末尾的JSON评分。

**结果是多少？** 当前 10 条样本中正确分类 5/10，unknown 5/10。这里只报告这次固定 Pilot，不能推广为完整 Phish360 成绩或真实业务识别率。 Precision=100.00%、Recall=40.00%、Macro-F1=66.07%、Coverage=50.00%。unknown独立统计，不能当合法。准确率分母包含全部10条。

**标签可靠吗？** 来自作者公开Parquet，不是我标的。发现两份原始label.txt为空，保留并披露，使用同条作者Class标签；没有自行改成想要的答案。官方标签依然可能有噪声，本轮没有人工审定它们。

**为什么只10条？** 用户规定先做Token受控Pilot。它能检查真实链路和暴露失败，不能支持泛化、统计显著或完整Benchmark排名。5:5类平衡是实验设计，和真实网站类别比例不同。

**怎么保证不访问恶意网页？** HTML只本地解析，截图从官方归档解压；URL做字符串特征。实验进程在MCP桥接和服务器双层拦截DNS/TLS/RDAP，允许纯本地相似度/二维码；不执行JS、不打开样本链接。

**动态选工具怎么证明？** 查看真实planner Span中的selected_tools、ToolInvocation和checkpoint observations，区分模型选择与框架自动OCR/实体/记忆步骤。工具显式派发共72次：Agent选择52、二维码解析10、OCR 10。OCR只有Span没有ToolInvocation，不漏算也不假装是模型选择。框架自动实体/记忆/持久化另有56个Span。数据没有工具选择gold，不能宣称工具选择准确率。

**Memory/Trace测到了什么？** 共10条MemoryRevision，30个Trace；验证本轮写入、来源与执行链。没有增加多轮模型调用，因此不能声称本次证明了多轮记忆效果。证据引用完整也不代表语义支持充分。

**费用怎么解释？** 输入246652、输出5606 Token，模型调用45次。估算0.208534元，实际扣费NOT_AVAILABLE。不能把免费额度或Trace估价当接口账单；完整10748条的224.132元只是线性外推，未执行。

**如何复现？** 使用dataset_manifest.json的SHA/原始split和seed，在同一冻结预处理/Prompt/模型配置下运行scripts/phish360_prepare.py，再phish360_agent_pilot.py preprocess和pilot，最后phish360_report.py从原始结果复算。默认Pilot目录已冻结，程序拒绝自动重跑或扩大；如经确认另开实验需新目录和编号。精确模型权重版本、全ZIP SHA和官方完整成绩均NOT_AVAILABLE/NOT_RUN，不能承诺不同时间别名输出完全相同。

**最重要的限制？** 样本少、URL有年代变化、仅OCR文本而非直接视觉模型、OCR权重标识不一致、数据自身空标签文件、无法排除预训练污染。不能把工程通过率当诈骗识别准确率，也不能直接和CrossPhire的完整测试结果比较。

**这次最具体的发现？** 10条回答上下文都被整串token裁剪成不完整JSON；4条最终回答被引用门禁回退，3条是引用冒号后空格导致ID精确匹配失败，另1条没有引用。回退后分类字段消失，因此严格算unknown。保留这些失败，没有用模型原稿替换最终业务输出，也没有修Prompt重跑同一测试集。下一步应先修结构化上下文预算和输出协议，再经确认使用独立实验版本验证，不能把这次50%改写为修复后成绩。
