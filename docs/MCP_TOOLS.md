# MCP 工具与实际验证

独立服务器：`backend/mcp_servers/scamcheck_security/server.py`，官方SDK FastMCP，stdio。Client复用AIFriends `build_connection` / `create_session`，实际执行initialize、tools/list、tools/call；不是直接函数冒充MCP。

| 工具 | 数据 | 约束 |
|---|---|---|
| dns_lookup | A/AAAA/MX/NS/TXT及逐类型状态 | 仅Case授权域名，拒绝非公网解析；最多10条/类型 |
| tls_certificate_inspect | 颁发者、有效期、匹配、握手；失败则unknown | 固定443、DNS结果校验并固定连接IP，正常证书不等于安全 |
| rdap_lookup | 注册商、事件、注册/到期时间（可空） | 公开RDAP、限时限长、重定向重新校验与固定IP |
| domain_similarity_check | 拼写相似、Punycode、多级子域线索 | 不推断官方域名，不直接判恶意；未做完整同形字符攻击识别 |
| qr_payload_decode | QR原始内容和类型 | 仅Case授权的私有图像，绝不打开或执行payload |

每次调用25秒上限，只读网络/传输失败最多重试一次。参数非法、未授权或工具错误不盲目重试。工具和参数重复调用在Agent单轮阻断。Trace记录服务器、工具、schema、参数哈希、重试、状态和耗时，正文不写日志。

PaddleOCR：安装官方paddleocr-mcp，PADDLEOCR_MCP_PPOCR_SOURCE=local；实际工具ocr，通过stdio。`document_processing/ocr_mcp_entry.py`只替换官方本地推理工厂参数enable_mkldnn=False/cpu_threads=2，处理本机Paddle3.3.1的oneDNN/PIR异常，不修改官方协议/注册器。产线配置`deploy/ocr-mobile.yaml`使用PP-OCRv5_mobile_det/rec，无VL。普通用户只提交Artifact，不可直接传任意本地路径或URL到OCR服务器。

本轮真实discover到5个Security工具；域名相似、DNS、RDAP、QR返回实际结果。TLS初次握手未完成，保留unknown；后续接口区分“协议调用完成”与“底层核验未知”，不把unknown算安全。OCR未经适配的官方入口曾失败并回退库；适配入口已实际返回text_lines/坐标/置信度，前后记录保留在本机.run。

未测试Streamable HTTP部署；Docling MCP仅研究未启动；不宣称pp_structurev3或paddleocr_vl已接入。TLS失败时不跳过证书验证或退回HTTP，缺少有效期信息就返回空。
