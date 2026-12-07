# ScamCheck 源码研究与取舍（2026-12-06）

本轮基于 `D:/jobs/LLM/AIFriends` 的236个必要源文件建立独立副本。未拷贝Git、node_modules、虚拟环境、聊天数据库、媒体、缓存、日志和原知识库数据。已有私有模型配置只复制到被忽略的backend/.env，不公开密钥。

复用：Django/DRF、JWT与刷新Cookie、Vue/Pinia/Axios、streamApi SSE、MemoryGraph模型封装、Memory的token预算和embedding函数、MCP连接构造与官方会话、MCP后台、TraceRecorder/Trace/Span及其后台。Case采用独立模型，不强行伪造旧Friend对象。新业务位于web/scamcheck，保留旧源模块兼容测试，不在界面展示旧角色与练习业务。

## 研究记录
实际读取README、依赖、许可文件及以下核心源码。抓取SHA和文件校验另见reference-manifest.json；仅选择文件作私有研究缓存，未复制整仓库或移植第三方前端。

| 项目 | 许可 | 核心源码与得到的结论 | 本项目取舍 |
|---|---|---|---|
| [Scam-Shield-AI](https://github.com/Nexsoium-labs/Scam-Shield-AI) | Apache-2.0 | `lib/ocr/index.ts` 使用Tesseract.js，`package.json`包含ZXing、Gemini；`app/api/analyze/route.ts`当前快照限定具备hash的服务器自有合成fixture，并非任意用户材料都能发给Gemini；analysis-result展示证据和降级状态 | 参考材料入口、证据定位与显式降级。保留Vue，不引入React、Next.js或Gemini，不把此仓库直接称生产核验服务 |
| [Docling](https://github.com/docling-project/docling) | 代码MIT，模型单独授权 | `document_converter.py`与`standard_pdf_pipeline.py`按格式选择pipeline、OCR和表格模型，文档item/prov保留页码和框；当前安装docling/docling-slim 2.156.0 | 作为PDF与Office主解析器，私有本地路径输入、CPU独立进程、页数/超时限制；PPTX/XLSX再补准确幻灯片/单元格信息 |
| [Docling MCP](https://github.com/docling-project/docling-mcp) | MIT | `tools/converters/local.py`延迟创建converter、缓存转换结果，本地/远程源有独立适配层；`servers/mcp_server.py`和依赖定义单独服务 | 参考本地转换与缓存边界。本轮未启动第三个Docling MCP；使用本地库，避免重复解析与多余服务 |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | Apache-2.0 | `_pipelines/ocr.py`及官方MCP文档支持本地CPU。实际安装3.8.0；官方源码`inference/ocr/local.py`用PaddleOCR，`tasks/base.py`注册ocr，detailed结果有text_lines/bbox/confidence | 明确指定PP-OCRv5_mobile_det/rec，不启用VL。原CLI在本机oneDNN/PIR报NotImplementedError；添加工厂参数适配，关闭MKLDNN、2线程，保留官方MCP工具/协议 |
| [PaddleOCR MCP文档](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/integrations/mcp_server.md) | 随PaddleOCR Apache-2.0 | 工具ocr、pp_structurev3、paddleocr_vl；local/自建/API方式不同；local配置来自PADDLEOCR_MCP_PPOCR_SOURCE | 实际只启动并调用local模式ocr；不调用官方云API、千帆、VL或pp_structurev3。另保留本地库回退并公开回退原因 |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | MIT | initialize → tools/list → tools/call；stdio与Streamable HTTP不同。研究的main已是2.x，`fastmcp.py`明确提示FastMCP重命名；不能照搬main代码到旧SDK | 应用继续使用已验证mcp 1.30.0/adapter 0.3.2。解析环境官方PaddleOCR MCP使用mcp 2.3.0/FastMCP 4.2.7，实测协议互通。Security服务器使用应用环境官方SDK；本轮实测stdio，不宣称已测试HTTP部署 |
| [Fraud-R1](https://github.com/kaustpradalab/Fraud-R1) | README仅限教育研究；快照无独立LICENSE文件 | 阅读README、MultiRoundDSR.py、OneRoundDSR.py及base/levelup中文首条记录结构。包含raw_data、generated text、generation model，levelup增加multi-rounds fraud；FP-base是模型生成、levelup是增强，不是所有项均为真实对话。官方DSR脚本依赖评判结果且会跳过无效/空记录 | 未把数据集打包、未运行并声称官方DSR。未来先明确许可和固定适配协议；替换judge或将任务改成分类不能称原版Benchmark成绩 |

## 模型与附加依赖许可
- [PP-OCRv5_mobile_det](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det) 和 [mobile_rec](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec) 模型卡标注Apache-2.0。
- [Docling模型集合](https://huggingface.co/docling-project/docling-models) 模型卡列出CDLA-Permissive-2.0与Apache-2.0。代码MIT不代表所有权重MIT；部署应保留对应模型许可与元数据。
- 不将模型权重随本仓库分发。Torch、RapidOCR、PaddlePaddle、ZXing等依赖独立安装；这不是全部传递依赖的法务审计。

## 评测参考边界
[OCRBench](https://github.com/Yuliang-Liu/MultimodalOCR)、[OmniDocBench](https://github.com/opendatalab/OmniDocBench)、[Docling-eval](https://github.com/docling-project/docling-eval) 已做项目入口研究，未下载、执行完整公开评测，也未完成其所有数据子集许可检查。不能把本地OCR截图或151项工程回归写成这些Benchmark的成绩。

## 本轮实际复用与限制
基础多轮调查采用单个LangGraph，动态结构化选择内部/MCP工具；确定性规则掌管有证据引用的风险提示。实际知识库仅3条作者撰写、链接官方来源的短摘要，成功建立LanceDB 1024维向量索引并结合BM25/RRF。本轮没有已验证的学习式reranker，返回明确availability=false；未以词面重排冒充模型Reranker。风险目前实现high/unknown，medium/low尚无校准依据。
