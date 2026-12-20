# pgvector 迁移记录

2026 年 12 月 7 日，将可疑信息核验助手当前防范知识检索从 LanceDB 改为 PostgreSQL + pgvector。业务数据库、账户、会话记忆与 LangGraph SQLite Checkpoint 没有迁移。原 AIFriends 目录及旧 LanceDB 索引保留。

## 实际实现

- `backend/web/scamcheck/pgvector_store.py` 实现集合写入、版本校验及 SQL 检索；`rag.py` 继续使用 BM25 + RRF。
- 沿用现有 `text-embedding-v4`、1024 维配置，重新嵌入现有 3 条有官方来源的知识摘要。语料 SHA256 为 `9c78e2460478cf2df60b4011bf09c1c4456d805ff133e178de607ce6ddc45c83`。
- 使用 `<=>` 计算余弦距离，按距离从小到大排序。当前数据量小，采用精确搜索，没有建立 HNSW 索引，也没有声称速度或准确率提升。
- `scamcheck_vector_collections` 保存模型、维度、语料摘要、文档数量及更新时间；`scamcheck_knowledge_vectors` 保存文档元数据和向量。
- 写入事务包含集合元数据更新、该集合旧向量删除及新向量插入；失败全部回滚，不执行全表清空。读事务使用一致快照，核对模型、维度及语料版本。数据维度变化需要显式迁移，不自动删除表。
- 数据库连接超时 3 秒、SQL 超时 5 秒、锁等待 2 秒；向量不可用、模型禁用或版本不匹配时保留 BM25，并返回明确状态及错误类型。错误结果不暴露连接密码。
- 向量候选和关键词候选通过 `1/(60+rank)` 累加分数融合，不比较原始分数。当前没有部署学习式 reranker。

## 本地环境

已验证 PostgreSQL 17.11 + pgvector 0.8.6。复用本机已有 PostgreSQL 程序和扩展，在项目 `.run/pgvector/data` 新建独立实例，监听 `127.0.0.1:55432`；没有更改已有 Windows PostgreSQL 服务、数据或密码。

```powershell
.\.venv\Scripts\python.exe deploy/local-pgvector.py init
.\.venv\Scripts\python.exe backend/manage.py scamcheck_index_knowledge
pwsh -File scripts/start-local.ps1
```

初始化脚本生成私有凭据并写入 `backend/.env`；重复初始化复用现有数据库密码。`start-local.ps1` 在发现项目实例配置时先启动数据库。`deploy/local-pgvector.py stop` 只停止该项目实例。需要另行备份 `.run/pgvector/data`，不要将其加入 Git。

## 云端环境

已验证 PostgreSQL 18.6 + pgvector 0.8.1；应用仍使用 Python 3.14.8。Linux 使用 psycopg 3.3.9 + 系统 libpq，Windows 使用相同版本的 binary 包；pgvector Python 客户端为 0.5.1。

在 Ubuntu 26.04 上以 root 安装和配置：

```bash
apt-get install postgresql-18 postgresql-18-pgvector
/home/acs/scamcheck-agent/.venv/bin/python -m pip install psycopg==3.3.9 pgvector==0.5.1
/home/acs/scamcheck-agent/.venv/bin/python /home/acs/scamcheck-agent/deploy/configure-pgvector.py --unix-peer
cd /home/acs/scamcheck-agent/backend
/home/acs/scamcheck-agent/.venv/bin/python manage.py scamcheck_index_knowledge
```

必须确认 PostgreSQL 仅监听回环地址；当前部署设置 shared_buffers=64MB、max_connections=20、work_mem=2MB，以控制小内存机器的基础占用。专用角色 `info_verifier_vector` 非超级用户，无创建数据库/角色权限，连接数上限 8；专用数据库为 `scamcheck_vectors`。不要把真实 DSN 写进命令行、文档或仓库。

`.env` 新增 `SCAMCHECK_PGVECTOR_DSN`、`SCAMCHECK_PGVECTOR_COLLECTION`；文件权限保持 0600。初始化前的配置在私有 `.run/pgvector/env-before-*.txt` 留存。当前更新前另外使用 SQLite backup API 备份了业务库，保留原索引、旧 RAG 代码。队列空闲后才重启新应用的 web/worker，旧 AIFriends 服务不受影响。

## 验证

- 新增 17 项测试，8 项真实数据库集成测试覆盖独立 Python 余弦计算对照、语料/模型版本不匹配、SQL 失败回滚、集合隔离、参数化输入、维度不一致及替换行为。
- 本地全量后端 299 项：297 通过、2 项外部模型测试跳过。实际设置了测试 DSN，8 项数据库测试没有跳过。前端 28 项通过，类型检查及生产构建通过。
- 本地和云端均用真实现有 embedding API 构建 3 条知识，并验证 ID 与原 JSON 完全对应、查询模式为 `bm25_pgvector_rrf`。
- 云端专项和会话隔离共 30 项通过，含 8 项真实 PostgreSQL 集成测试；公网真实 qwen4-max 聊天按需调用知识工具，实际结果为 `bm25_pgvector_rrf`，工具记录与 10 个 Span 关联，Trace 成功，会话记忆保存，SSE 完整返回。该次合成验收耗时 34.71 秒，不是多样本延迟统计。
- 私有验收记录和发布 SHA256 存放 `.run/cloud-deploy/pgvector-*`；不得将此类合成材料验收称为公开 Benchmark 成绩。

独立运行数据库专项测试时，先在当前进程设置 `SCAMCHECK_PGVECTOR_TEST_DSN` 为专用数据库连接，再执行 `manage.py test web.test_pgvector`。每项测试使用随机独立集合并清理，只保留应用的 `anti_fraud` 集合；没有配置 DSN 时 8 项集成测试会明确跳过。

## 会话附件的语义检索

附件复用同一个 PostgreSQL 实例和现有 Embedding 配置。附件索引表只保存会话归属、证据 ID、片段位置和向量。检索按用户和会话限制范围，再用业务库重新校验活跃证据和引用位置。已删除文件的向量由索引进程定期清理。

- 默认沿用关键词和页码排序。启用附件语义检索时，在聊天 Worker 和独立索引进程中设置 `SCAMCHECK_ATTACHMENT_VECTORS=1`。启用后，已解析并脱敏的附件片段会送到现有 Embedding 服务，因此需要该服务可以处理附件数据。
- 从后端目录启动 `python manage.py index_scamcheck_attachments --watch`，也可使用 `deploy/scamcheck-attachment-index.service`。进程扫描最近 24 小时内上传且已解析完成的文档。首次上线可在 `/etc/scamcheck/attachment-index.env` 设置带时区的 `SCAMCHECK_ATTACHMENT_INDEX_FROM`，只索引该时刻之后上传的文档。历史会话可用 `python manage.py index_scamcheck_attachments --case-id <UUID>` 刷新缺失索引。OCR、短文档和明确指定页码的查询继续走现有路径。
- 文档索引未就绪、Embedding 请求失败或数据库不可用时，回复继续使用词法候选。已完成向量化的会话才会为本轮问题请求一次向量，随后用 RRF 合并排名。

参考了 [Open WebUI 的混合检索](https://github.com/open-webui/open-webui/blob/main/backend/open_webui/retrieval/utils.py) 和 [pgvector 的精确近邻](https://github.com/pgvector/pgvector#querying)。

## 回滚与边界

仅删除 DSN 配置会明确降级为 BM25，不会自动切回 LanceDB。如需恢复旧向量后端，使用本次更新前的 Git 提交和私有备份恢复旧 `rag.py`，保留相应 LanceDB 依赖及旧索引，再于空闲时重启 web/worker；业务 SQLite 不需要恢复或覆盖。不要用历史数据库备份覆盖新增用户数据。

原知识索引没有保存足以核对的模型版本元数据，因此这次选择从现有知识 JSON 重新构建，而没有将旧向量强行认定为同一模型。历史 Phish360 10 条 Pilot 及冻结输出保持原样，不用本次检索迁移冒充新的评测效果。保留的 AIFriends 兼容代码仍可能依赖 LanceDB，当前不移除它的基础依赖。
