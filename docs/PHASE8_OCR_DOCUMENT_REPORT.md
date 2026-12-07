# 公开研究样本 OCR / 文档解析

本轮运行OmniDocBench合法研究用途子集2页，非OCRBench成绩；不报告完整OmniDocBench官方综合分。两页都包含table，中英文各1页，选择规则推理前已冻结。Docling用现有CPU2线程PDF管线；图片用现有PP-OCRv5_mobile_det/rec，MKLDNN关闭。

## 对齐文字块 OCR

每个参考来自公开人工标注block，裁剪对应poly外接框。NFC+折叠空白，保留大小写/数字/标点。CER=编辑距离/参考字符数，可大于1；表内分子分母明确。WER使用空白分词，中文该数值仅为分词诊断，不是有固定中文分词金标的语言学WER。

| 语言 | 比例 | 字符编辑/参考字符 | CER | WER空白分词 | 耗时 |
|---|---:|---:|---:|---:|---:|
| english | 0.5 | 0/83 | 0.0000 | 0.0000 | 9.39s |
| simplified_chinese | 0.5 | 25/46 | 0.5435 | 1.0000 | 9.41s |
| simplified_chinese | 1 | 8/46 | 0.1739 | 0.8889 | 24.63s |
| english | 1 | 0/83 | 0.0000 | 0.0000 | 9.57s |

4/4解析调用完成只说明工程成功，中文明显错误必须保留。四次是两组分辨率变体，独立block数2，不能称4个独立场景或总体精度。没有代表性多类型/多分辨率统计样本，只有一次受控缩放比较。

## 整页解析诊断

| 引擎 | 语言 | 状态 | 返回表格块/标准表格数（不是准确率） | 耗时 |
|---|---|---|---:|---:|
| docling | simplified_chinese | completed | 0/1 | 25.24s |
| paddle | english | completed | 0/1 | 14.77s |
| paddle | simplified_chinese | completed | 0/1 | 40.91s |
| docling | english | completed | 1/1 | 24.61s |

Docling两页完成，但中文页标注1表格而输出0，记录为失败观察。整页预测包含表格/公式，text-only gold排除这些，因此whole-page CER存在范围错配，只留原始诊断，不用它报告识字准确率。标题、顺序、元素bbox与表格HTML标注都保留，尚未验证官方block匹配/TEDS/CDM依赖，结构准确率N/A。不得用表格数量相同宣称识别正确。

官方cal_metric.py使用Edit_dist/TEDS/CDM及配套matching流程，不能用本项目的局部CER冒充官方评分。当前真实运行是本地研究适配试验，官方完整评分仍待接入。

机器可复算汇总：`benchmarks/reports/phase8-20261206T141330442820Z/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。