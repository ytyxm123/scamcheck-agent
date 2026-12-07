# 单机演示部署

也可使用 [Docker Compose 部署](docker/README.md)，运行独立的 Nginx 前端与 Gunicorn 后端容器，并持久化 SQLite、媒体和 LanceDB。下面保留原有直接部署方案，供已有站点迁移与回滚参考。

这组配置用于 Linux + Nginx + Gunicorn，应用不直接暴露 8000 端口。当前模板的应用用户为 `acs`，目录为 `/home/acs/AIFriends`；换服务器时同步修改服务文件、安装脚本、域名和私有环境配置。

## 应用准备（普通用户）

使用项目支持的 Python 创建 `.venv`，在项目根目录安装依赖：

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-server.txt
```

在 `backend/.env` 中配置模型与生产环境，文件权限设为 `600`，不要提交到 Git：

- `DJANGO_DEBUG=false`，独立生成 `DJANGO_SECRET_KEY`。
- `DJANGO_ALLOWED_HOSTS` 配置正式域名，`DJANGO_CSRF_TRUSTED_ORIGINS` 配置 HTTPS 来源。
- 经本模板的可信本机反向代理时，设置 `DJANGO_TRUST_PROXY=true`。
- `DJANGO_MEDIA_ROOT=/var/www/aifriends/media`、`DJANGO_MEDIA_URL=/media/`。
- 演示站设置 `ALLOW_REGISTRATION=false`，同时在模型服务商设置消费限制。

前端应显式使用正式 API 地址和 `/vad/`，不要把本机 `.env` 的 `127.0.0.1` 打包进去。构建输出位于 `backend/static/frontend`，VAD 资源准备方式见项目 README。

```bash
cd frontend
npm ci
VITE_API_BASE_URL=https://app8156.acapp.acwing.com.cn VITE_VAD_BASE_URL=/vad/ npm run build
cd ..
bash deploy/initialize.sh
```

初始化脚本会迁移数据库、收集静态文件，并创建 `admin` 管理员和普通演示账号 `yxm`。已有账号不会被重置或自动提升权限；新密码只写入应用用户的 `~/.config/aifriends/admin-credentials.txt` 与 `demo-credentials.txt`，不在命令输出中显示。不要提交这些文件，或把管理员账号提供给访客。

## 系统服务与 HTTPS（需要 sudo）

确保域名已经解析至服务器，安全组只开放必要端口，SSH 限制可信来源；安装 Nginx、Certbot 及其 Nginx 插件后执行：

```bash
sudo bash /home/acs/AIFriends/deploy/install-system.sh
sudo certbot --nginx -d app8156.acapp.acwing.com.cn
```

Certbot 的邮箱、条款确认由服务器使用者交互处理。HTTP 配置仅用于申请证书前的引导阶段；启用 HTTPS 后再登录、使用麦克风，不要为临时 HTTP 关闭安全 Cookie。

服务检查与日志：

```bash
sudo systemctl status aifriends --no-pager
sudo journalctl -u aifriends -n 50 --no-pager
sudo nginx -t
sudo certbot renew --dry-run
```

`/admin/mcp/`、`/admin/traces/` 是前端管理页面；`/admin/` 是 Django 管理后台。代理关闭缓冲以支持 SSE。知识库可从仓库示例文本单独初始化，不会自动上传本地知识库、聊天记录或复刻音色。

SQLite、单进程多线程配置面向低并发演示，不代表生产容量保证。公开演示前仍需验证模型额度、端到端对话、语音、备份策略与访问限流。
