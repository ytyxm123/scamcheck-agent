# Docker Compose 部署

运行两个容器：`web` 使用 Nginx 提供 Vue 构建产物并代理 SSE；`backend` 使用 Gunicorn 运行 Django。模型仍调用外部 API，无需 GPU。后端包含 Python、Node/npm/npx 和 uv/uvx，供可信管理员配置 MCP stdio 服务。

## 准备配置

安装 Docker Engine 和 Compose 插件，从项目根目录执行：

```bash
cp deploy/docker/.env.example deploy/docker/.env
chmod 600 deploy/docker/.env
```

编辑私有 `.env`，填写 API 配置、域名与 `DJANGO_SECRET_KEY`。随机密钥可以用 `python -c "import secrets; print(secrets.token_urlsafe(48))"` 生成，不要发到聊天或提交到 Git。已有站点迁移时沿用服务器的私有模型配置，并核对域名。

```bash
docker compose --env-file deploy/docker/.env config --quiet
docker compose --env-file deploy/docker/.env up -d --build
docker compose --env-file deploy/docker/.env ps
docker compose --env-file deploy/docker/.env logs --tail=80 backend
```

第一次构建需要下载依赖。后端启动时自动执行数据库迁移和静态文件收集；前端在构建时准备 VAD 本地资源。没有配置可用的模型密钥时，可以检查页面和登录接口，但不能验证真实 AI 回复。

默认只把容器网页发布到本机 `127.0.0.1:8080`，正式域名继续使用宿主机 Nginx/HTTPS 网关。需要本机 HTTP 预览时可临时设 `DJANGO_DEBUG=true`，保持回环绑定；正式站点使用 `false` 和 HTTPS。

## 账号与知识库

全新数据卷不会复制本机用户、聊天记录、媒体或知识库，也不会自动调用 Embedding API。

创建管理员和普通演示用户：

```bash
docker compose --env-file deploy/docker/.env exec backend python manage.py bootstrap_admin --username admin --credentials-file /data/credentials/admin-credentials.txt
docker compose --env-file deploy/docker/.env exec backend python manage.py bootstrap_admin --username interview_demo --regular-user --credentials-file /data/credentials/demo-credentials.txt
```

密码保存在 `database` 卷的私有文件中，不写入镜像或启动日志；仅维护者在服务器查看，不要公布管理员密码。已有账号不会被重置；同名账号权限冲突时命令会报错，需换用户名。

知识库使用独立卷 `/app/knowledge`。可将自己的文本复制为 `/app/knowledge/data.txt`，再按需构建：

```bash
docker compose --env-file deploy/docker/.env cp backend/web/documents/data.example.txt backend:/app/knowledge/data.txt
docker compose --env-file deploy/docker/.env exec backend python manage.py rebuild_knowledge_base
```

重建会调用 Embedding API并覆盖同名表；已有向量可直接迁入知识库卷，不需要重新付费向量化。

MCP 天气工具在容器中配置为命令 `python`，参数 `["/app/backend/mcp_servers/weather.py"]`。容器内不能使用 Windows Python 路径或 `/home/acs/AIFriends/.venv/bin/python`。其他工具要使用容器内存在的脚本路径；远程工具地址中的 `127.0.0.1` 指该容器自身。

## 持久化与更新

Compose 管理四个命名卷：

| 卷 | 内容 | 后端路径 |
| --- | --- | --- |
| database | SQLite 账号、聊天、记忆、MCP 配置、Trace 和私有初始化凭据 | `/data` |
| media | 上传图片及音频等 | `/app/media` |
| knowledge | LanceDB 向量与知识原文 | `/app/knowledge` |
| staticfiles | Django 后台静态资源 | `/app/staticfiles` |

`docker compose down` 保留数据卷，重建容器不会清空数据。日常更新使用同一项目名和同一环境文件执行 `up -d --build`。不要对已有站点执行 `down -v`，该选项会删除数据卷。

## 从现有服务器迁移

先构建镜像，验证配置，保留旧 systemd 服务、代码、私有配置和 HTTPS 证书。正式切换前安排短暂停机，停止旧服务后再做最终数据备份，避免备份后仍有聊天写入。

1. 执行 `sudo systemctl stop aifriends`。
2. 用 Python `sqlite3.Connection.backup()` 备份旧的 `backend/db.sqlite3`，同时备份原媒体目录和 `backend/web/documents/lancedb_storage`。旧媒体目录以原私有配置为准（本项目已部署站点使用 `/var/www/aifriends/media`）。备份放在权限受限的目录，不提交到仓库。
3. 将 SQLite 备份复制到新 `database` 卷的 `/data/db.sqlite3`，媒体复制到 `media` 卷，完整 LanceDB 目录复制到 `knowledge` 卷。导入到空卷，不覆盖已经运行的新数据库。文件需由容器后端用户 UID/GID `1000:1000` 读写。
4. 执行 `up -d`，确认数据库迁移通过，核对原账号、聊天数、媒体与知识库记录；检查导入的 MCP 配置，并按上面的容器路径修正。
5. 在 HTTPS 网关中把网站请求转发到 `http://127.0.0.1:8080`，配置示例见 `https-gateway.conf.example`。保留原站点的证书与 Certbot 管理的 SSL 配置，先 `sudo nginx -t` 再重载。
6. 检查登录、历史记录、图片、普通聊天、MCP、Trace 与 VAD 的 `.mjs/.wasm` MIME 类型。外层网关也必须关闭 SSE 缓冲。

切换验证通过前保留旧备份。失败时先停新容器，恢复原 Nginx 转发及 `sudo systemctl start aifriends`；若新站点已产生数据，需要另行合并，不能用旧备份直接覆盖。

## 验证边界

`web` 等待后端 HTTP 接口健康后启动；健康检查不验证模型额度、MCP 远程服务或语音权限。正式站点仍需真实端到端检查。只有镜像实际构建、容器启动并验证后，才算完成 Docker 上线迁移。
