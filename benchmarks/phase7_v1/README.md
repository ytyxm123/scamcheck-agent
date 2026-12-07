# Phase7 验收证据

- `before/`：修改前源码、历史 JSON 哈希及原有全量测试。
- `datasets/`：作者合成、按覆盖需求构造的格式变体及冻结 manifest。不是独立真实诈骗案件。
- `raw_runs/before-*`：修改前真实 API/Worker/模型输出。
- `raw_runs/after-*`：修复后真实 API/Worker/解析/MCP/模型输出。
- `faults/`：显式故障注入协议记录，不能解释成真实公网结果。
- `reports/`：从原始记录计算的指标、引用/Span 一致性及限制。
- `rag/`：人工标注计划与待标注查询；不得把 pending 标签用于准确率。

可复现命令（项目根目录）：

```powershell
.\.venv-parsing\Scripts\python.exe scripts\phase7_fixtures.py # 仅首次；已冻结后会拒绝重写
.\.venv\Scripts\python.exe scripts\phase7_acceptance.py --stage after
```

模型/API 沿用本地私有配置。每次新建时间戳目录及独立 SQLite/原文件目录（`.run/phase7`，不提交）。网络及模型输出可能变化，原始记录按运行保留。使用 Django APIClient 通过真实路由/JWT/multipart，Worker 为真实子进程；不是浏览器自动化或公网部署验收。
