# 可疑信息核验助手

上传可疑短信、招聘截图或协议，和 Agent 连续对话，核对风险线索，并追溯每个判断的材料来源。

**[在线演示](https://app8156.acapp.acwing.com.cn/investigations/)** · [架构设计](docs/ARCHITECTURE.md) · [部署说明](docs/CLOUD_DEPLOYMENT.md) · [公开数据集评测](docs/PHISH360_AGENT_EVALUATION_REPORT.md)

![可疑信息核验助手：聊天与证据定位演示](docs/assets/scamcheck-demo.png)

*截图使用合成招聘材料和演示账号，展示图片识别、连续追问与证据定位。在线演示需登录，体验账号可联系仓库作者获取。*

## 能做什么

- **多模态材料分析**：支持文字、截图、PDF、Word 等材料；截图可直接 Ctrl+V 粘贴，OCR 提取文字和位置。
- **按需调用工具**：LangGraph 根据问题与已有结果选择工具，支持重复调用拦截、调用次数限制和超时处理。
- **带来源的回答**：结合材料证据与防范知识检索回答，点击引用查看原文件、页码或段落。
- **多轮跟进**：同一聊天中补充材料、追问和更正信息；不同聊天分别保存历史、证据和记忆。
- **管理员后台**：管理 MCP 服务和工具启停，通过 Trace/Span 查看执行链路、耗时、Token 和异常。
- **账号设置**：验证当前密码后修改密码，旧登录令牌失效，并使用新密码重新登录。

例如：上传一张“入职前先交培训费”的招聘截图，询问收费风险，再补充合同，追问两份材料的金额和说法是否一致。

## Agent 如何工作

```mermaid
flowchart LR
    A[文字与附件] --> B[解析材料与读取会话记忆]
    B --> C[LangGraph 规划]
    C --> D[内部工具 / 安全 MCP]
    D --> C
    C --> E[生成带证据引用的回复]
    E --> F[SSE 返回与会话状态保存]
```

内部工具共 10 个，处理线索提取、知识检索、证据比对和报告等业务；MCP 工具共 6 个，提供 DNS、TLS、RDAP、域名相似度、二维码解码及 OCR。OCR 在材料解析阶段调用。单轮最多 4 次规划、12 次工具调用，执行过程保留 Trace/Span。

## 技术栈

| 部分 | 使用技术 |
|---|---|
| 前端 | Vue 3、Pinia、Vite、SSE |
| 后端与 Agent | Django REST Framework、LangGraph、OpenAI 兼容模型 API |
| 材料解析 | PaddleOCR MCP、Docling，独立 Python 3.12 环境 |
| 检索与持久化 | PostgreSQL + pgvector、BM25 + RRF、SQLite、LangGraph SQLite Checkpoint |
| 部署 | Nginx、Gunicorn、systemd、HTTPS |

## 本地启动

以下命令适用于 Windows PowerShell，需要 uv、Python 3.14 / 3.12、已安装 pgvector 扩展的 PostgreSQL 和符合[前端要求](frontend/package.json)的 Node.js。

```powershell
uv venv --python 3.14 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements-scamcheck.txt
uv venv --python 3.12 .venv-parsing
uv pip install --python .venv-parsing/Scripts/python.exe -r requirements-parsing.lock.txt
npm.cmd ci --prefix frontend
Copy-Item backend/.env.example backend/.env
```

在 backend/.env 填入自己的模型 API 配置和应用密钥，再初始化：

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py bootstrap_admin --username admin --credentials-file .run/admin-credentials.txt
.\.venv\Scripts\python.exe backend/manage.py initialize_scamcheck_mcp
.\.venv\Scripts\python.exe deploy/local-pgvector.py init
.\.venv\Scripts\python.exe backend/manage.py scamcheck_index_knowledge
pwsh -File scripts/start-local.ps1
```

访问 **http://127.0.0.1:5176/**。初始管理员密码保存在本地 .run/admin-credentials.txt，登录后可在账户设置中修改；首次解析可能下载公开模型权重。Linux 云端部署见[部署说明](docs/CLOUD_DEPLOYMENT.md)。

## 验证与当前范围

- 后端 **306 项测试：304 通过、2 项外部模型测试跳过**（含 8 项实际连接 PostgreSQL）；前端 **33 项通过**，类型检查和生产构建通过。
- 已验证云端登录、图片粘贴上传、真实 OCR、PDF/Word 解析、连续追问、证据引用、MCP 管理与权限控制。
- 已完成 **Phish360 的 10 条公开样本 Pilot**：5 条正确分类、5 条 unknown。完整设置、指标与失败分析见[实验报告](docs/PHISH360_AGENT_EVALUATION_REPORT.md)，不是完整数据集成绩。

系统提供有证据的风险提示。域名或证书正常不能证明业务可信；材料不足时保留未知。当前知识库是少量有官方来源的摘要，尚未验证大规模知识覆盖与高并发容量。演示案例属于合成测试材料。

```powershell
Push-Location backend
..\.venv\Scripts\python.exe manage.py test --noinput
Pop-Location
node --test frontend/tests/*.test.js
npm.cmd run build --prefix frontend
```

更多资料：[MCP 管理](docs/MCP_REGISTRY_FIX.md) · [记忆设计](docs/MEMORY_DESIGN.md) · [Trace/Span](docs/TRACE_SPAN_DESIGN.md) · [依赖与数据许可](docs/REFERENCE_ANALYSIS.md)。

聊天会按本轮需求区分材料核验与普通对话；引用使用可点击的短编号，完整来源可展开查看。详情面板保留文件和分组证据，支持搜索与更正历史，管理员执行记录单独提供入口。修改原因和验证见 [聊天衔接与证据展示](docs/CHAT_CONTINUITY_AND_EVIDENCE.md)。

当前防范知识向量存入独立 PostgreSQL 数据库，使用精确余弦检索，与 BM25 通过 RRF 融合；业务账号、会话、记忆和工作流检查点仍使用 SQLite。知识库目前仅 3 条，未启用 HNSW，未宣称检索性能或模型效果提升。迁移与回滚见 [pgvector 说明](docs/PGVECTOR_MIGRATION.md)。保留的历史兼容模块仍可能使用 LanceDB；历史评测结果保持原样。

模型密钥、账号凭据、用户数据库、私有材料和模型权重不随仓库发布；公开数据集的原始文件请按官方许可获取。
