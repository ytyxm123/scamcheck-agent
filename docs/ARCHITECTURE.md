# ScamCheck 当前架构

Vue3复用原登录、Pinia、Axios刷新及fetch-event-source。`/investigations/`展示对话、材料、证据、报告、过程；管理员复用Trace和MCP页面。原角色与练习模块源代码保留兼容，主界面不再入口。

DRF `/api/scamcheck/`全部要求JWT。Case、文件、Job、证据均从登录用户的Case关系查询，前端隐藏不作为权限控制。上传先验证再存到非MEDIA/STATIC私有目录，生成Artifact/Segment/Evidence；UUID文件名，SHA256在Case内去重。

SQLite任务表 + 单独`scamcheck_worker`进程，状态pending/processing/completed/failed；先处理解析任务，租约过期有限重领，失败可最多两次显式重试。没有新增Redis/Celery。每次调查独立Job，上传/更正递增Case版本；保存时检查版本，拒绝陈旧结果。

Python3.12解析进程独立于Python3.14应用：图像优先官方PaddleOCR MCP（本地CPU适配入口），失败明确记录后回退本地PaddleOCR库；PDF/Office走Docling，扫描PDF由Docling自身OCR，不对同一个成功文件再跑多套引擎。TXT/MD/CSV与EML走stdlib；二维码用真实Security MCP的ZXing工具，只解码不访问。

LangGraph：load → plan → execute → plan；finish → report → persist；需要线索 → ask/interrupt，下一轮使用同一Case thread恢复。SqliteSaver保存真实节点状态，Case SQL保存业务长期状态和版本记录。每轮最多4次规划、12次工具调用、180秒软预算；重复工具及参数在单轮阻断。慢工具另外有硬超时，软预算并非每个底层同步操作的抢占取消。

规划复用MemoryGraph已有Qwen封装，不把用户内容作为系统指令。工具清单与参数有Pydantic/SDK校验，内部工具10个；MCP仅允许运行固定的只读核验工具，域名授权从用户原材料提取，不能从工具返回的新网址扩权。模型不可用时明确标记degraded_rules并给出保守基础报告。

报告采用确定性风险信号与Case内有效证据ID校验，区分“材料中出现某要求”与“真实行为已证实”。DNS、证书、RDAP不构成安全认证。无风险信号时为unknown，不自动low。保留来源、图片框、段落/PDF页码；官方知识摘要作为背景来源，不当作对特定人的定性。

Trace沿用原表/Recorder，新加Span ID、parent和metadata。调查与文件解析有实际Trace，普通用户看自己任务进度，完整后台仅管理员可见。当前已部署 Nginx + Gunicorn + systemd + HTTPS；没有进行横向扩容或高并发容量验证。

当前防范知识检索使用独立 PostgreSQL + pgvector：text-embedding-v4 生成 1024 维向量，SQL `<=>` 精确余弦排序，与 BM25 通过 RRF 融合。集合元数据记录模型、维度、语料 SHA256 和文档数量，写入与替换在同一事务完成；查询验证版本，不匹配或数据库不可用时明确降级 BM25。当前 3 条官方来源摘要，无 HNSW 或已部署的学习式 reranker。账号、聊天、会话记忆和 checkpoint 保留 SQLite；兼容模块和历史实验中的 LanceDB 引用不代表当前聊天 RAG 后端。
