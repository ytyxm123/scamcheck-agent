// Administrator-facing translations; MCP identifiers and schemas stay intact.
const descriptions = {
  'ScamCheck Security': {
    dns_lookup: '查询当前聊天已授权域名的 IP、邮件服务器等 DNS 记录，辅助核验域名基础信息。',
    tls_certificate_inspect: '检查 HTTPS 证书、有效期和域名匹配情况。证书有效不代表业务可信。',
    rdap_lookup: '查询域名注册时间、到期时间和注册商；资料缺失或查询失败时标记为未知。',
    domain_similarity_check: '检查域名拼写相似度、特殊编码和仿冒线索，仅凭相似度不能判定诈骗。',
    qr_payload_decode: '读取当前聊天图片中的二维码文字或链接，只解码，不自动访问链接。',
  },
  'PaddleOCR local': {
    ocr: '识别已上传图片中的文字，返回文字位置和识别置信度，供材料核验与证据引用。',
  },
}

export function toolDescription(tool) {
  return descriptions[tool.server_name]?.[tool.name] || tool.description || '暂无工具描述'
}
