# 本轮实际验证与交付边界

日期：2026-12-06。机器可读记录：`benchmarks/reports/local-verification.json`。本轮是可运行基础版验证，不是诈骗检测能力的公开Benchmark报告。

## 已真实运行

| 项目 | 实际结果 | 范围 |
|---|---|---|
| 后端全量 | 156项，154通过、2跳过 | 含40项新增ScamCheck测试；跳过既有外部模型测试 |
| 前端 | 10项通过 | 原4项+新增6项，覆盖未知呈现、精确证据定位和旧报告版本 |
| 类型检查 / 生产构建 | 均通过 | 同一Vue项目，主路由改为investigations，无新建独立前端 |
| 原始AIFriends保护 | 236/236源文件Hash一致 | 未复制原用户数据库和媒体；已有模型配置私有复用，应用登录签名另行隔离 |
| 新真实集成 | PNG/PDF/DOCX 3/3完成 | 作者构造的同一招聘情景，不是3个真实诈骗案件 |
| Security MCP | 发现5个工具，实际调用5个 | 域名相似、DNS、RDAP、QR核验返回数据；TLS协议完成但证书核验未知 |
| PaddleOCR MCP | 官方本地服务+CPU适配后成功 | PP-OCRv5 mobile，真实stdio发现与调用，非普通函数冒充 |
| 已有模型 | 实际Qwen工具规划成功 | 不是仅mock；原始记录带Case/Trace ID及持久化状态 |
| RAG | 3篇短摘要、1024维LanceDB索引成功 | 已有embedding + BM25 + RRF；学习式reranker未配置 |

解析扩展实测：扫描PDF（Docling自身OCR）、PPTX（幻灯片编号）、XLSX（单元格、公式原文及缓存值）、EML（头信息、正文）、TXT、MD、CSV。DOCX没有可靠物理页码时保留空，未编造分页。JPEG/JPG/WEBP已实现验证与入口，本轮没有各自独立识别样例；旧DOC不支持。

中文清晰截图标准句为本项目作者构造的23字符句。新真实集成中字符错误0/23，CER=0；只代表这一张清晰图，不能写成中文OCR总体准确率100%。未报告中文WER，因为没有固定分词金标。二维码回传example.org测试链接，opened=false。

## 完整链路与恢复
真实集成记录位于本机`.run/integration/run-*/result.json`，每次新建目录，不覆盖首次失败/回退记录。实际链路包含图片→官方OCR MCP→有位置的Segment/Evidence→内部工具→知识检索→Security MCP→保守报告与Case Memory。模型动态选择工具，重复参数调用会被阻断；工具数/循环/时间都有边界。

浏览器实际验证：登录、新建/提交、SSE进度、刷新后恢复账号与历史、同一Case追加图片、官方OCR完成与置信度展示、继续补充网址、实时DNS等工具过程。页面也保留未知与追问。补充线索不足时产生初步报告并真实interrupt，下一轮可从持久化checkpoint继续；中断恢复、证据更正与跨用户隔离有数据库/Graph测试。

完整Trace沿用原表，真实记录LLM、检索/工具、MCP和记忆操作。管理员可看详情，普通用户仅看本人的任务进度。源内容不写Trace；参数记录哈希与schema。实际风险分类仅high/unknown，判断是风险线索，不是已证实诈骗。

## 实际故障与处理
1. 官方PaddleOCR CLI在本机Paddle3.3.1的CPU oneDNN/PIR路径报NotImplementedError。首次集成明确回退本地PaddleOCR库，原记录保留。后来增加只关闭MKLDNN/设置2线程的工厂适配入口；新的独立集成中官方MCP成功，未触发库回退。
2. TLS对example.org本次返回SSLCertVerificationError。没有关闭证书验证或宣称恶意；记录protocol_status=completed、status=unknown，协议成功与核验成功分开。
3. UI测试发现追问恢复时可能暂时重新显示旧问题，已限制只在初次中断持久化问题，并在任务完成后展示追问；初步报告和问题一起保留，避免刷新丢失。
4. 发现成功OCR MCP结果缺少统一耗时字段会导致持久化后的返回报错，已补齐真实耗时并增加重试不重复写入的回归。

## 本机资源数据
Windows，8物理核、15.2GB RAM，CPU推理、模型文件已缓存。独立库解析的单张截图约11.09秒，进程树峰值RSS约537.8MB；单页PDF约19.02秒、1015.1MB。测量脚本profile_parser.py，不是OCR MCP常驻服务整机内存，也不是并发/服务器容量测试。

2GB旧云服务器没有实际部署此版本，不能保证能同时承载Docling、OCR与应用。生产运行需验证内存、进程超时、队列、出站网络和非特权隔离。本轮仅在本机完成启动。

## 明确未完成
- Fraud-R1、OCRBench、OmniDocBench和Docling-eval完整官方评测，及合法来源的独立盲测集。
- 分类Macro-F1、实体F1、Memory精确召回、未知处理总体准确率、澄清有效率、总体Trace完整率和高并发测试。工程用例通过不能冒充这些指标。
- 更广的真实防范知识覆盖，目前只有3篇官方提示的作者摘要；学习式reranker未接入。
- medium/low校准、更全面的语义否定/引用识别、同形域名与品牌归属判定；现有规则仍可能受语境影响。
- 用户偏好API/UI、PDF原页内高亮、复杂版面/低清图/手写等覆盖；Docling MCP第三服务未部署。
- 强操作系统沙箱、杀毒、云端部署、容器资源基线和多Worker/PostgreSQL并发验证。

## 目录与发布
新项目是`D:/备战工作/projects/scamcheck-agent`，本地入口http://127.0.0.1:5176/。原AIFriends未变。旧city-trip-agent目录删除被工具自动安全审查拒绝，仅返回blocked by policy；本轮没有删除、归档或绕过限制。

密钥、数据库、原始文件、模型、研究缓存与账号文件均忽略提交。原始运行日志在本机.run；复制的verbose日志同样不进入发布清单。轻量发布扫描不等于完整安全审计或所有依赖的许可审计。
