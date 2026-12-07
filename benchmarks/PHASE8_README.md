# 第八阶段实验入口

所有命令在项目根目录运行，使用现有 `.venv`；实际解析子进程使用 `.venv-parsing`。

```powershell
.\.venv\Scripts\python.exe -m benchmarks.runners.rag
.\.venv\Scripts\python.exe -m benchmarks.runners.document_pilot
.\.venv\Scripts\python.exe -m benchmarks.runners.ocr_crops
.\.venv\Scripts\python.exe -m benchmarks.runners.engineering
.\.venv\Scripts\python.exe -m benchmarks.runners.fraud
```

- RAG：A向量/B BM25/C RRF真实检索，D未配置。没有确认的人审标签则不出正式指标。
- 文档：仅已下载的两页 OmniDocBench 研究子集，输入清单及hash在 manifests，私有raw不提交。
- OCR：同两页中事先固定的文字块，原分辨率/半分辨率，4次观察来自2个块，不是OCRBench成绩。
- engineering：对第七阶段既有原始记录重新计算，不能计为新实验。
- fraud：访问/研究/第三方传输条件未落实，默认记录blocked并零模型调用。

每次生成独立 phase8_runs/experiment_id，输出有output_id、配置/源码hash/起止时间。含研究受限原文、页面和预测的运行目录被git忽略，公开报告只保留数值和文件hash。

单条重跑不覆盖原结果：

```powershell
.\.venv\Scripts\python.exe -m benchmarks.runners.document_pilot --sample-id IMAGE_FILENAME --parent-experiment OLD_ID
.\.venv\Scripts\python.exe -m benchmarks.runners.score benchmarks/phase8_runs/OCR_EXPERIMENT_ID
```

人审后：另存 annotations.reviewed.json，填写真实human/confirmed/标注人/理由/引用段落。不得改冻结pending模板。正式重评分需完整判断池：

```powershell
.\.venv\Scripts\python.exe -m benchmarks.runners.score benchmarks/phase8_runs/RAG_EXPERIMENT_ID --annotations annotations.reviewed.json --corpus benchmarks/datasets/rag/v1/corpus.json
```

待标注表见 datasets/rag/v1/REVIEW_FORM.md。输入冻结与gold冻结是两件事，当前gold未冻结。不能直接把试标开发集与验证集指标当测试集。
