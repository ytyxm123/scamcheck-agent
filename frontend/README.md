# AIFriends 前端

Vue 3 + Pinia + Vue Router，提供角色浏览、流式聊天、麦克风输入及管理员 MCP / Trace 页面。完整项目安装与后端配置见[根 README](../README.md)。

```bash
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
node --test tests/deployment.test.js
npm run build
```

复制 `.env.example` 为本地 `.env`，仅设置公开的后端与 VAD 地址，不能填写模型密钥。开发时前后端统一使用 `127.0.0.1`，不要混用 localhost。

生产构建输出到 `../backend/static/frontend`，不会直接发布到服务器。构建前核对 `VITE_API_BASE_URL` 与 `VITE_VAD_BASE_URL`，不要误带本机地址。VAD 的 `.mjs` / `.wasm` 资源、MIME 类型和 HTTPS 麦克风权限配置见[部署说明](../deploy/README.md)。

测试覆盖登录资料加载时序和 VAD 资源地址生成，不代表已自动验证真实麦克风、浏览器权限或外部模型服务。后者需要人工端到端测试。
