# Phish360 数据集与 Pilot 构建方法

本轮唯一数据集是 Phish360，不混入其他公开 Benchmark 或合成业务案例。

官方依据：[数据主页](https://web.cs.hacettepe.edu.tr/~selman/phish360-dataset/)、[GitHub](https://github.com/almakhamreh/Multimodal-Phishing-Benchmarks)、[下载表单的用途说明](https://docs.google.com/forms/d/e/1FAIpQLSciuCcXbXalfOB5X4DAEm6GUAMKVriImayq0Xjg5tLBbzZB4w/viewform)。公开表单确认信息中提供原始ZIP地址及解压口令，没有代用户提交个人资料或向作者发消息。仓库 LICENSE 是软件MIT，数据只按学术用途声明处理，未声称原始网页/截图可MIT重分发。

## 原始数据检查

两份Parquet共 10748 行；真实字段为 **Class（大写C）**、URL、full_html、BeautifulSoup_text、image_path等。完整SHA256：

- Phish360_phish.parquet：`a51994803125dd560ec27b0541f969c22ee2477dfa3f8f12262e3d68cdbca788`，4332行，137932113字节。
- Phish360_legit.parquet：`03be48554be83838c0117a2cc1a168a55726a4194bf13eafae9315b302fcf442`，6416行，500062998字节。

原始split由image_path的trainval/test目录读取，分别7977/2771；来源文件按类别分开不等于训练/测试划分。官网80/20示例不是本轮所用划分。全表缺失：{'full_html': 0, 'BeautifulSoup_text': 23}；去除URL首尾空白后精确重复 114 条，不能复述“完全无重复/无泄漏”。

## 固定抽样与标签

先对原始test每类按source_id排序，Python random.Random(20261207)分别sample 5条，不放回，再同一随机流shuffle；selection.json先于OCR和模型输出写入。没有为了识别效果过滤语言、换掉OCR失败或unknown题目。10个不重复 opaque sample_id。原始Class映射：phish→phishing，legit/legitimate→legitimate，其他值报错；官方标签原文保留，模型输入无Class/gold/P-L目录。截图命名使用不含标签前缀的hash ID。

两个原始label.txt内容为空，Parquet Class已有legit，保留两个源文件并披露，不人工补标；非空标签冲突会停止适配。10条原始URL均匹配对应截图归档目录，来源关系和哈希在私有manifest。完整截图来自作者ZIP，未截图渲染HTML替代。ZIP按范围缓存，ETag/长度锁定，逐range及提取成员有SHA256，全ZIP SHA256 NOT_AVAILABLE。

## 离线预处理与业务接入

HTML使用stdlib HTMLParser，仅提取title/可见文本、form action/method、input type/name/placeholder、链接主机；移除script/style/noscript/template，忽略输入value，不执行JS，不渲染，不加载外链。URL只用urlsplit提取原始URL/主机/长度等字符串特征，不访问网页。原始BeautifulSoup_text保留，必要摘录进入派生材料；完整HTML保存在私有raw，不进入Prompt。

派生材料压缩可见文本900 token、原提供文本350 token、form最多6、input最多15、linked_hosts最多10。原始字段未改动，清洗派生文件另存。全体20个附件先通过现有multipart端点并完成真实本地OCR/文本解析，再允许任何LLM调用。图片调用现有PaddleOCR MCP，二维码解码只读不打开URL。

现有LangGraph根据相同用户任务选择工具；10个Internal Tools和5个Security MCP均保留。仅实验进程SCAMCHECK_NETWORK_MODE=offline，桥接和MCP服务两层拦截DNS/TLS/RDAP，纯字符串相似度和二维码工具允许。本地实验使用独立SQLite/private root，原聊天qwen4-max配置及用户数据不改。实验qwen-plus通过原业务模型函数发给真实阿里云，透明代理仅记录/缓存真实响应和usage，不是另一个分类器。

## 冻结与防泄漏

固定一套模型配置/Prompt/预处理/选择规则，pilot-start保存hash；输出、工具账本、checkpoint、Memory、Trace与provider响应逐条保留。无训练、无人工标注、无按结果调Prompt。标签保存在评测侧，未进入模型。已对 46 个请求检查直接gold/源文件路径，命中 0。这不等于排除模型预训练污染，也不保证官方数据不同split完全无共享。

100条扩展 NOT_RUN；完整数据 NOT_RUN；其他公开Benchmark NOT_RUN（本轮）。已完成10条后停止。抽样、适配、评分程序均在benchmarks/phish360_v1和scripts/phish360_*.py。
