# 第九阶段：改造前检查

- 当前 InvestigationCase 已是 owner 隔离的持久会话，Message/Artifact/Evidence/Memory/Job/Trace 都归属于 Case；直接复用 Case 作为 Conversation，不新建重复会话表。
- 已有创建、列表、详情、删除、上传与消息 API；缺重命名、同轮附件绑定、请求幂等、停止生成。
- CaseMessage 只有文本，文件单独上传后无 message 外键/关系；刷新虽能看材料，却不知道属于哪一轮。
- 现有页面三栏常驻，上传立即执行，输入与文件分开；消息只有固定摘要，不是自然多轮回答。
- 现有 SSE 是任务快照，不是 token 流。LangGraph 负责工具规划，每次最终都走规则报告；需在保留旧调查 API 的同时增加聊天回答路径。
- 现有 Worker 单 SQLite 队列、同步只读工具有超时；停止需要真实持久取消标记，在节点/工具/输出边界检查，不可把关闭 SSE 当作取消。
- Case owner / 工具授权 / OCR / Docling / LanceDB / Security MCP / 10内部工具 / Trace 复用，不删除已有能力。

设计：会话列表240px；正文一栏、右侧详情按需打开；统一附件草稿与输入；通过一次 multipart 请求将文字、多文件、message、job 原子关联。可选旧上传 artifact ID 必须属于当前 Case。生成与解析异步，UI只呈现用户可理解的状态。

参考源码和许可证研究缓存：.run/phase9/references；只研究交互，不复制整站或引入新后端。实际读取文件状态/hash在manifest，最终取舍见CHAT_REDESIGN_REPORT.md。
