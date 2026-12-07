# ScamCheck 云端部署

目标服务器：`47.102.255.47`。入口：<https://app8156.acapp.acwing.com.cn/investigations/>。

## 运行方式

- Nginx 提供 Vue 生产构建和 HTTPS，并将 API、SSE 转发到 `127.0.0.1:8006`。
- `scamcheck-web.service`：独立 Gunicorn，1 个进程、4 个线程。
- `scamcheck-worker.service`：单个持久队列消费者，执行解析和真实 LangGraph Agent。
- 应用目录：`/home/acs/scamcheck-agent`；主环境 Python 3.14.8，解析环境 Python 3.12.16。
- OCR 使用 PaddleOCR 官方 MCP、PP-OCRv5 mobile CPU 权重；文档使用 Docling CPU。
- Hugging Face 权重事先下载到独立缓存，worker 设置 `HF_HUB_OFFLINE=1`，避免每次解析等待外网检查。此设置只针对本地解析模型，不禁止聊天模型 API 或安全工具网络访问。
- 聊天、记忆模型使用现有 `qwen4-max`；生产配置与历史 Phish360 `qwen-plus` 实验分开。
- SQLite 保存业务数据和队列；私有原件只通过鉴权后的附件接口提供，不放入 Nginx 静态根目录。
- 当前知识向量使用独立 PostgreSQL 18 + pgvector，仅监听 127.0.0.1；使用受限应用角色连接，不开放公网数据库端口。原 SQLite 业务库和旧 LanceDB 索引保留。安装、配置、回滚见 [pgvector 迁移](PGVECTOR_MIGRATION.md)。

这是适配约 1.7 GiB 可用内存、4 GiB swap 的单 worker 演示部署。文档解析会排队；本次没有进行高并发容量验证。

## 账号和隔离

从旧云端数据库只读导入 12 个账号、密码哈希、权限和用户资料，保留原 `admin`、`yxm` 权限；不重设已有密码。不导入原聊天记录，不上传本机数据库和用户材料。

另有普通验收账号，其凭据仅保存在服务器 `/home/acs/.config/scamcheck/demo-credentials.txt` 与本地 `.run/cloud-deploy/demo-credentials.txt`。不在本文列出密码。

旧 `/home/acs/AIFriends`、旧数据库及 `aifriends.service` 保留。新项目使用独立代码、虚拟环境、数据库和静态目录。原项目 236 个本地基线文件校验未发现变化。

生产 `.env` 权限为 `0600`；`DEBUG=false`，关闭公开注册，启用安全 Cookie，复用已有 TLS 证书。普通用户访问 Trace API 必须返回 403。

## 部署文件

`deploy/scamcheck-prepare.py` 接收标准输入中的私有配置，执行数据库备份、迁移和账号导入。重复执行不覆盖已有私有配置，也不重复导入账号。不要把模型密钥放进命令行参数。

`deploy/requirements-parsing-linux.txt` 使用 CPU Torch/Torchvision 和 Paddle，不安装 Windows 专用包。`requirements-scamcheck.txt` 的 checkpoint SQLite 版本与主环境 checkpoint 4.x 保持兼容。

以 root 执行：

```bash
bash /home/acs/scamcheck-agent/deploy/scamcheck-system.sh prepare
```

`prepare` 只准备服务和静态文件，保留原公网入口。真实业务验收通过后再执行：

```bash
bash /home/acs/scamcheck-agent/deploy/scamcheck-system.sh activate
```

`activate` 备份原 Nginx 配置，通过 `nginx -t` 后 reload。每次备份路径打印在命令输出中；配置校验失败会恢复旧配置。

## 验收及证据

本次使用自编合成招聘截图、PDF、DOCX，调用真实上传接口、持久队列、MCP、模型和 SSE，不属于公开 Benchmark 追加实验。

- 本地后端：252 项，250 通过，2 项外部模型测试跳过。
- 前端：28 项通过；生产构建和类型检查通过。
- 云端会话隔离、聊天和剪贴板后端回归：36 项通过。
- 云端部署专项：3 项通过。
- 云端真实业务验收与公网浏览器结果：本地 `.run/cloud-deploy/` 下 JSON、日志和截图。失败轮次单独保留，不能用后续成功结果覆盖。
- 单独的缓存离线 PDF 解析检查：30,508 ms，4 段真实文本。

最终状态、当前发布文件 SHA256 和实际公网检查以同目录的 `deployment-verification.json` 为准。

## 日常检查与回滚

```bash
systemctl status scamcheck-web scamcheck-worker nginx
journalctl -u scamcheck-worker -n 80 --no-pager
nginx -t
```

服务已配置开机启动和失败重启。更新程序前等待队列空闲，避免中断用户任务。

回滚时，从实际 `SCAMCHECK_DEPLOYED backup=...` 输出找到备份目录，恢复其中的 `nginx-aifriends.conf` 到 `/etc/nginx/sites-available/aifriends`，执行 `nginx -t`，成功后 `systemctl reload nginx`。旧 AIFriends 服务和目录仍在，无需覆盖新旧数据库。

备份业务数据库时使用 SQLite backup API，并同时备份受控私有附件目录；不要直接复制正在写入的 SQLite 文件。私有备份和凭据不能提交到 Git。
