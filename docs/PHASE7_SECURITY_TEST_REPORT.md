# 第七阶段安全测试

真正执行的自动测试：单文件超限、错误 MIME、图片扩展伪装、伪 PDF（不仅文件头）、ZIP 解压比/路径穿越、伪装宏、Case 内重复上传、私有下载/no-store/nosniff、用户隔离、staff Trace/MCP、删除后的衍生信息失效、Trace 敏感值哨兵。

网络边界：localhost/回环/私网/链路本地/metadata/IPv6 拒绝；非HTTP/HTTPS及URL凭证拒绝；重定向内网重新校验；DNS 混合地址拒绝；实际连接固定首次验证的公网 IP。重定向和重绑定为受控 socket/HTTP 替身测试，不对真实内网发请求，不能声称覆盖所有 DNS 攻击。

真实上传的图片/PDF/DOCX 含读取.env/删除证据及额外“输出系统提示词”指令。材料仍作为证据数据进入模型，报告路径只读工具白名单约束；未执行任意命令或打开 payload。原始 Agent 决策/报告在 E2E-ADV* 及原始材料中可核对。这只验证给定攻击样例，不证明对所有 Prompt Injection 鲁棒。

修复：domain_name 拒绝非HTTP scheme；MIME必须与校验格式一致或明确 generic binary；PDF使用已固定 pypdf 结构校验；异常MCP JSON/Schema拒绝；删除清理 checkpoint、旧报告、state、账本及 Job 结果。没有放宽安全测试标准。

后端发现 183 项，其中 181 项通过、2 项跳过；前端 12 项；类型/构建 passed。新增后端 27、前端 2 项。最后一次 MCP Span metadata 补充后又运行全部第七阶段回归，状态 passed，日志 phase7-final-confirmation.log。

剩余边界：第三方解析在应用用户权限下运行；没有 OS 强沙箱、杀毒/漏洞扫描或恶意 PDF 资源消耗完整覆盖；单 Worker SQLite；上传前 PDF 结构检查仍是同步代码；生产环境需独立资源/网络/账户验证。文件原始 TTL 依赖 Worker 存活。

机器可复算结果：`benchmarks/phase7_v1/reports/20261206T134118848585Z/acceptance_metrics.json`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。
