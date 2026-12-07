# 第八阶段 Benchmark 方法与接入状态

实际读取官方 README、许可/数据声明和评分代码；文件 URL/HTTP状态/SHA256 见 benchmarks/manifests/phase8_research.json，缓存 .run/phase8/research。GitHub API返回429，git ls-remote连接失败，部分仓库revision仅为main；对这些记录使用内容SHA256，不谎称锁定commit。OmniDocBench数据revision固定aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec。

| 项目 | 实际检查与许可 | 本轮状态 |
|---|---|---|
| [Fraud-R1](https://github.com/kaustpradalab/Fraud-R1) | OneRoundDSR/MultiRoundDSR；访问条件研究教育、限制第三方提供；无独立仓库许可证不能推定全许可 | 适配字段及默认权限门禁；0条发往Qwen；DSR/分类均N/A |
| [OCRBench](https://github.com/Yuliang-Liu/MultimodalOCR/tree/main/OCRBench) | 代码MIT；example.py/monkey.py使用答案包含匹配，并非整图CER；多个原始子集的图像许可未逐项核清 | 适配结构；0张OCRBench图像运行，不冒用名称 |
| [OmniDocBench](https://github.com/opendatalab/OmniDocBench) | 代码Apache2；数据卡Copyright Statement明确研究用途、非商业；检查end2end匹配和cal_metric/TEDS入口 | 两页本地研究试验，不再分发原图，不上传模型API |
| [BEIR](https://github.com/beir-cellar/beir) | Apache2；evaluation.py基于qrels/pytrec_eval，custom_metrics.py MRR | 借鉴排序指标与分母，未下载BEIR全量数据 |
| [RAGAS](https://github.com/vibrantlabsai/ragas) | Apache2；context_precision/context_recall有LLM与非LLM路径 | 不用生成模型自评来替代人工gold，未重写业务RAG |

统一框架位于benchmarks/adapters、runners、metrics；复现命令见PHASE8_README.md。每次创建新目录，文件以x模式写入拒绝覆盖。单条重跑关联parent-experiment，不改原输出。失败未删：document-pilot.log首次路径错误、v2空order适配失败、v3实际完成；原log保留。首次GitHub429、git连接失败也保留。

本阶段只添加评测模块/测试/报告，没有修改ScamCheck生产业务、原始AIFriends或第七阶段冻结数据。不申请新Key，不训练模型。

任务边界：OCR错误率不是诈骗识别能力；语料排名不是Agent任务成功；合成回归不是公开Benchmark；两页试验不称完整官方得分。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141330442820Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。