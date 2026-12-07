# 内置 MCP 管理页接入修复

## 原因

原业务通过 `mcp_bridge` 创建临时 MCP 连接，安全服务使用当前聊天的域名和附件授权；OCR 使用独立 Python 解析环境。管理页则只读取 `McpServer` / `McpTool` 数据库记录。首次云端初始化只导入账号，没有注册内置服务，因此出现“实际调用过 MCP，但管理页为 0”的情况。

## 修复

- `initialize_scamcheck_mcp` 注册 `ScamCheck Security` 和 `PaddleOCR local`，通过真实 MCP 初始化握手和 `tools/list` 同步描述、参数 Schema。没有手工伪造已发现工具。
- 安全服务实际发现 5 个工具：DNS、TLS、RDAP、域名相似度和二维码解码；PaddleOCR 服务发现 `ocr`。
- 管理员的服务及工具启停、熔断状态在运行时生效。停用工具从后续规划目录隐藏，执行前再次检查，防止旧计划绕过开关。已执行调用不会因为停用而撤销。
- 停用 OCR 时不会转入原生 OCR 备用路径绕过停用策略。普通聊天及其他启用工具继续可用。
- 管理记录不存放任何聊天的授权集合。安全工具调用仍单独注入本聊天的域名、图片映射，不能用全局配置扩大访问范围。
- 内置服务连接配置由系统维护，管理页可调整启停和失败阈值，不能删除、改名或改写授权环境变量。自定义服务保留原 CRUD。
- 通用无聊天授权的旧 MCP loader 排除这两个内置服务，避免在其他请求中启动 OCR 或加载缺少授权的安全工具。
- OCR 延迟到真实 `predict` 才加载模型权重，工具列表同步只获取官方 Schema，不执行 OCR 或访问材料。
- OCR 的协议使用独立 stdout 文件描述符，Python、原生库和进程退出日志始终写入 stderr，避免成功调用结束时的日志污染 JSON-RPC。Windows 与 Linux 均保留官方 MCP 传输和工具 Schema。
- 健康状态只更新健康字段，避免耗时调用结束后用旧对象把管理员刚关闭的服务重新打开。

## 初始化

```bash
cd /home/acs/scamcheck-agent/backend
../.venv/bin/python manage.py initialize_scamcheck_mcp
```

此命令不调用大模型、不申请密钥。重复执行保留已有启停状态和工具开关；平台连接路径可修复为当前运行环境。

Windows 本地同样执行 `..\.venv\Scripts\python.exe manage.py initialize_scamcheck_mcp`。`--register-only` 只建服务记录，不声称同步过工具。

## 验证

- 新增 15 项回归检查，覆盖权限、注册幂等、工具/服务停用、熔断、OCR 备用路径、跨聊天授权、并发开关及真实子进程 stdout 隔离。
- 全量后端 267 项，265 通过，2 项外部模型测试跳过。
- 前端 28 项通过，类型检查和生产构建通过。
- 本地已通过真实 MCP 发现安全工具 5 个、OCR 工具 1 个。
- 云端管理员浏览器的 11 项检查通过；两个真实 MCP 握手返回 200，6 个工具及 Schema 正常显示。通过页面停用一个工具，验证运行时拒绝调用，再恢复原启用状态。
- 云端真实安全工具调用与 OCR 均通过；OCR 从合成截图提取 4 段文本，识别出 3000 元收费，耗时 29,458 ms。此复测未调用模型、未改写历史案例。
- 这些记录单独保存于 `.run/cloud-deploy/`，与历史部署验收、Phish360 Pilot 分开。保留复测发现 stdout 污染的失败日志，不覆盖历史报告和原始实验输出。

访问入口：<https://app8156.acapp.acwing.com.cn/admin/mcp/>。
