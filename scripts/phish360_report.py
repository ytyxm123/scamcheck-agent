"""Recalculate pilot metrics from immutable per-sample execution records."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from benchmarks.phish360_v1.metrics import score
from benchmarks.phish360_v1.data import dump


def wilson(k,n):
    if not n:return None
    z=1.959963984540054;p=k/n;d=1+z*z/n
    center=(p+z*z/(2*n))/d
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0,center-half),min(1,center+half)]


def fmt(value):return 'NOT_AVAILABLE' if value is None else f'{value:.2%}'


def fraction(n,d):return f'{n}/{d} ({fmt(n/d if d else None)})'


def build(work,report_dir,update_docs=False):
    work=Path(work);report_dir=Path(report_dir)
    summary=json.loads((work/'summary.json').read_text(encoding='utf8'))
    config=json.loads((work/'pilot-start.json').read_text(encoding='utf8'))
    prepared=json.loads((work/'prepared.json').read_text(encoding='utf8'))
    dataset=json.loads((ROOT/'benchmarks/phish360_v1/dataset_manifest.json').read_text(encoding='utf8'))
    rows=[json.loads(p.read_text(encoding='utf8')) for p in sorted((work/'outputs').glob('*.json'))]
    records=[r['result'] for r in rows]
    if len(records)!=10 or len({r['sample_id'] for r in records})!=10:raise ValueError('Expected ten distinct samples')
    m=score(records)
    if m!=summary['risk_metrics']:raise ValueError('Summary differs from independently re-scored raw results')
    t=dict(summary['engineering_totals']);n=len(records)
    original_framework_count=t['framework_tool_spans']
    allspans=[s for row in rows for trace in row['execution']['traces'] for s in trace['spans']]
    t['framework_tool_spans']=sum(s['span_type']=='tool' and (
        s['name']=='memory_persistence' or (s.get('input',{}).get('dispatch')=='framework' and s['name'] in ['extract_entities','retrieve_case_memory'])) for s in allspans)
    parse_seconds=sum(trace['trace']['duration_ms']/1000 for row in rows for trace in row['execution']['traces']
        if str(trace['trace']['trace_id']) in {str(j['trace_id']) for j in row['execution']['jobs'] if j['kind']=='parse'})
    ocr_spans=[s for s in allspans if s['span_type']=='mcp' and s['name']=='PaddleOCR.ocr']
    t['ocr_mcp_calls']=len(ocr_spans)
    t['ocr_mcp_completed']=sum(s['status']=='success' for s in ocr_spans)
    t['all_dispatched_tool_calls_including_ocr']=t['tool_calls']+len(ocr_spans)
    t['all_dispatched_tool_completed_including_ocr']=t['tool_completed']+t['ocr_mcp_completed']
    t['mcp_tool_discoveries']=sum(s['span_type']=='mcp' and s['name']=='mcp_tool_discovery' for s in allspans)
    toolnames=Counter(i['name'] for r in rows for i in r['execution']['tool_invocations'])
    requests=list((work/'provider/requests').glob('*.json'))
    label_leak=[]
    for path in requests:
        text=path.read_text(encoding='utf8')
        if any(s in text for s in ['Phish360_phish.parquet','Phish360_legit.parquet','label.original.txt','"gold"','/Label/','\\Label\\']):label_leak.append(path.name)
    trace_input=sum(s['input_tokens'] for r in rows for tr in r['execution']['traces'] for s in tr['spans'] if s['span_type']=='llm')
    trace_output=sum(s['output_tokens'] for r in rows for tr in r['execution']['traces'] for s in tr['spans'] if s['span_type']=='llm')
    entries=[entry for r in records for entry in r['provider_records']]
    logical_input=sum((e.get('provider_usage') or {}).get('prompt_tokens',0) for e in entries)
    logical_output=sum((e.get('provider_usage') or {}).get('completion_tokens',0) for e in entries)
    response_audit=[]
    for record in records:
        for entry in record['provider_records']:
            if not entry['stream']:continue
            raw=(work/'provider/cache'/(entry['request_hash']+'.bin')).read_text(encoding='utf8')
            text=''
            for line in raw.splitlines():
                if line.startswith('data: ') and line!='data: [DONE]':
                    for choice in json.loads(line[6:]).get('choices',[]):text+=choice.get('delta',{}).get('content','') or ''
            request=json.loads((work/'provider/requests'/(entry['id']+'.json')).read_text(encoding='utf8'))['request']
            content=request['messages'][-1]['content']
            try:json.loads(content);valid_json=True
            except ValueError:valid_json=False
            import re
            raw_cites=re.findall(r'\[证据:([^\]]+)\]',text)
            valid_ids={e['evidence_id'] for row in rows if row['result']['sample_id']==record['sample_id'] for e in row['execution']['case']['evidence']}
            raw_file=work/'raw-answer-audit'/(record['sample_id']+'.json')
            raw_value={'sample_id':record['sample_id'],'real_provider_answer':text,'final_business_answer':record['answer'],
                       'comparison_is_not_a_second_model_experiment':True}
            if raw_file.exists():
                if json.loads(raw_file.read_text(encoding='utf8'))!=raw_value:raise ValueError('Existing answer audit changed')
            else:dump(raw_file,raw_value)
            response_audit.append({'sample_id':record['sample_id'],'answer_context_valid_json':valid_json,
                'clean_html_evidence_filename_visible':'"original_filename": "'+record['sample_id']+'.txt"' in content,
                'raw_citation_count':len(raw_cites),'exact_valid_citation_count':sum(c in valid_ids for c in raw_cites),
                'whitespace_normalized_valid_citations':sum(c.strip() in valid_ids for c in raw_cites),
                'citation_has_spaces':any(c!=c.strip() for c in raw_cites),
                'grounding_fallback':bool(record['message_metadata'].get('grounding_fallback')),
                'raw_answer_private_path':str(raw_file.relative_to(ROOT))})
    runtime=json.loads((ROOT/'.run/phish360/prepilot-code-audit.json').read_text(encoding='utf8'))
    metrics={'status':summary['status'],'model':'qwen-plus','samples':10,'class_counts':summary['class_counts'],
             'risk':m,'engineering':t,'agent_completed':summary['agent_completed'],
             'structured_predictions':sum(r['prediction_parse']['format_valid'] for r in records),
             'mean_agent_seconds':summary['mean_agent_seconds'],'mean_model_calls':summary['mean_model_calls'],
             'mean_total_processing_seconds':summary['mean_agent_seconds']+parse_seconds/n,
             'mean_parse_seconds':parse_seconds/n,
             'audit_corrections':{'framework_tool_spans':{'initial_name_only_count':original_framework_count,'verified_dispatch_count':t['framework_tool_spans'],
                 'reason':'Model-chosen extract_entities shares the framework span name; input.dispatch distinguishes ten such calls. No risk metrics, predictions, labels or raw records changed.'}},
             'token_usage_complete':summary['token_usage_complete'],'cost':summary['cost'],
             'trace_tokens':{'logical_trace_input':trace_input,'logical_trace_output':trace_output,
                             'logical_provider_plus_cache_input':logical_input,'logical_provider_plus_cache_output':logical_output,
                             'actual_api_input':t['input_tokens'],'actual_api_output':t['output_tokens'],
                             'cache_replayed_input':logical_input-t['input_tokens'],'cache_replayed_output':logical_output-t['output_tokens'],
                             'matches_provider':trace_input==logical_input and trace_output==logical_output},
             'answer_path_audit':response_audit,
             'prompt_label_leak_checks':{'checked_requests':len(requests),'flagged':label_leak,'limitation':'Checks direct label/path strings, not pretraining contamination or hidden benchmark exposure'},
             'confidence_intervals':{name:wilson(m[name]['numerator'],m[name]['denominator']) for name in ['accuracy','false_positive_rate','false_negative_rate_explicit','coverage']},
             'records':[{k:r[k] for k in ['sample_id','gold','prediction','job_status','duration_seconds','engineering']} for r in records],
             'raw_execution_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((work/'outputs').glob('*.json'))},
             'raw_run_directory':str(work.relative_to(ROOT)) if work.is_relative_to(ROOT) else str(work),
             'next_stage':'NOT_RUN; user confirmation required; no additional model calls performed'}
    report_dir.mkdir(parents=True,exist_ok=False)
    dump(report_dir/'metrics.json',metrics)
    docs=ROOT/'docs'
    table=['| 样本 | 官方标签 | 预测 | 状态 | 模型调用 | 输入/输出 Token | Agent 秒 |',
           '|---|---|---|---|---:|---:|---:|']
    for r in records:
        e=r['engineering'];table.append(f"| {r['sample_id']} | {r['gold']} | {r['prediction']} | {r['job_status']} | {e['model_http_calls']} | {e['input_tokens']}/{e['output_tokens']} | {r['duration_seconds']:.2f} |")
    confusion=['| 官方标签 \\ 预测 | phishing | legitimate | unknown |','|---|---:|---:|---:|']
    for label in ['phishing','legitimate']:
        confusion.append('| '+label+' | '+' | '.join(str(m['confusion_matrix'][label][p]) for p in ['phishing','legitimate','unknown'])+' |')
    scores=['| 指标 | 分子/分母 | 结果 |','|---|---|---:|']
    for label,key in [('Accuracy','accuracy'),('Precision（phishing）','precision'),('Recall（phishing）','recall'),('F1（phishing）','f1'),('FPR','false_positive_rate'),('FNR（明确误判合法）','false_negative_rate_explicit'),('钓鱼漏检或弃权率','phishing_miss_or_abstain_rate'),('Coverage','coverage'),('已决样本准确率','selective_accuracy')]:
        v=m[key];scores.append(f"| {label} | {v['numerator']}/{v['denominator']} | {fmt(v['value'])} |")
    scores.append(f"| Macro-F1（两个真实类别） | 两类 F1 的均值 | {fmt(m['macro_f1'])} |")
    e_table=[('队列任务完成',summary['agent_completed'],n),('结构化预测返回',metrics['structured_predictions'],n),
        ('全部显式工具执行（含OCR）',t['all_dispatched_tool_completed_including_ocr'],t['all_dispatched_tool_calls_including_ocr']),
        ('ToolInvocation账本执行 completed',t['tool_completed'],t['tool_calls']),('PaddleOCR MCP执行',t['ocr_mcp_completed'],t['ocr_mcp_calls']),('工具参数错误（账本）',t['parameter_errors'],t['tool_calls']),
        ('工具异常 failed',t['tool_failed'],t['tool_calls']),('工具结果 unknown',t['tool_unknown'],t['tool_calls']),
        ('附件证据可追溯',t['evidence_located'],t['artifact_evidence']),('工具账本有 Span',t['invocations_with_span'],t['tool_calls']),
        ('Trace 完整结束且父链有效',t['trace_complete'],t['trace_total']),
        ('Agent 结果回填 checkpoint',t['state_observation_matched_invocations'],t['agent_tool_calls'])]
    engineering='\n'.join(['| 项目 | 分子/分母 |','|---|---|']+[f'| {name} | {fraction(a,b)} |' for name,a,b in e_table])
    usage=summary['cost']
    conclusion=f"当前 10 条样本中正确分类 {m['accuracy']['numerator']}/10，unknown {m['unknown_phishing']+m['unknown_legitimate']}/10。这里只报告这次固定 Pilot，不能推广为完整 Phish360 成绩或真实业务识别率。"
    report=f'''# Phish360 Agent Pilot 实验报告

日期：2026-12-07。状态：**PILOT_COMPLETED_STOPPED**。只运行 Phish360，一套真实 Agent，10 条后停止。100 条和完整 10,748 条实验均为 **NOT_RUN**。

{conclusion}

## 数据与实验设置

作者数据来源：[项目页](https://web.cs.hacettepe.edu.tr/~selman/phish360-dataset/)、[公开 Parquet 仓库](https://github.com/almakhamreh/Multimodal-Phishing-Benchmarks)、[CrossPhire 论文](https://doi.org/10.3390/app16020751)。数据共 10,748 条（phish 4,332，legit 6,416）。代码 MIT 不等于数据 MIT；数据表单声明学术用途免费、发表需引用。

仅从原始 test（2,771 条）按 seed=20261207 分层抽取各 5 条；未用官网示例 80/20 重划分。两份原始 label.txt 为空，保留原状并使用作者 Parquet Class，未补标、未换题。10 条截图所属 URL 均与 Parquet 一致。样本选择先于 OCR/模型输出冻结。

真实链路：现有 ChatTurn multipart → DRF APIClient HTTP 处理栈 → 独立 SQLite 队列 → 真实 Worker → PaddleOCR MCP/文本解析 → 原有 ChatInvestigation LangGraph（load/plan/execute/report/persist）→ Case Memory/Evidence/Trace。APIClient 不是公网负载测试；模型请求实际经过网络到阿里云。没有独立的 LLM 分类器，用户任务仅要求已有聊天最终回答附 prediction JSON；解析器不按关键词猜类别。

model=qwen-plus、temperature=0；模型 SDK/API 重试 0，样本重跑 0（上限要求为最多2次）。最多 4 次规划和1次回答/样本，Pilot 转发调用上限50次。所有模型、Prompt、代码与数据 hash 见 pilot-start.json。模型是别名，精确不可变权重版本 NOT_AVAILABLE；返回 model 字段逐请求保存。网页全部离线，未访问样本网站。DNS/TLS/RDAP 被双层策略禁止，纯本地 MCP 仍允许。RAG保留原有工具和文档；隔离环境无向量索引，本次可用 BM25，不另建免费/付费 embedding。

## 逐样本实际结果

{chr(10).join(table)}

每条原始回复、provider usage、ToolInvocation、MemoryRevision、Trace/Span、checkpoint 均保存。不得只保留成功记录。

## 风险指标

{chr(10).join(confusion)}

TP={m['TP']}、FP={m['FP']}、TN={m['TN']}、FN={m['FN']}；钓鱼 unknown={m['unknown_phishing']}，合法 unknown={m['unknown_legitimate']}。

{chr(10).join(scores)}

phishing 为正类。Accuracy=(TP+TN)/全部10条；unknown 判为未正确分类，不能当 TN。Precision=TP/(TP+FP)；Recall=TP/(TP+FN+钓鱼unknown)；F1=2TP/(2TP+FP+FN+钓鱼unknown)。合法类 F1 同理，Macro-F1取两类均值。FPR=FP/全部真实合法样本；明确FNR=FN/全部真实钓鱼样本，同时单列 (FN+钓鱼unknown)/全部真实钓鱼，避免弃权掩盖漏检。Coverage=非unknown/全部样本。零分母为 NOT_AVAILABLE，不填虚假的0。

Wilson 95% 区间：{json.dumps(metrics['confidence_intervals'],ensure_ascii=False)}。分母仅5/10条，不能宣称统计显著；强制5:5抽样也不能代表实际流量先验分布。

## Agent 工程指标

{engineering}

显式工具派发总数 {t['all_dispatched_tool_calls_including_ocr']}：其中 ToolInvocation账本{t['tool_calls']}次（Agent动态选择{t['agent_tool_calls']}、附件解析二维码{t['parser_tool_calls']}），另有PaddleOCR MCP {t['ocr_mcp_calls']}次，仅有MCP Span而未进入ToolInvocation账本，单独纳入总数，不漏算。框架自动执行的实体/记忆/持久化工具 Span 共 {t['framework_tool_spans']}，不冒充模型主动选择。账本调用名称统计：`{dict(toolnames)}`。MCP工具发现{t['mcp_tool_discoveries']}次单列，不把list_tools当call_tool。离线策略拦截 {t['offline_policy_blocks']} 次；本轮模型没有请求被禁止的网络方法。工具选择准确率 **NOT_AVAILABLE**（数据无工具选择标准答案）。证据定位完整仅证明来源链存在，不代表证据语义支持结论。

MemoryRevision {t['memory_revision_count']} 条；只验证本轮写入/隔离，不宣称已测多轮记忆能力。平均 Agent 耗时 {summary['mean_agent_seconds']:.3f} 秒，预处理另耗 {prepared['duration_seconds']:.2f} 秒。按各样本parse Trace加Agent执行计算，平均总处理 {metrics['mean_total_processing_seconds']:.3f} 秒（解析平均{parse_seconds/n:.3f}秒），不含离线数据下载和队列等候时间。初版按Span名称计框架工具为{original_framework_count}，审计根据input.dispatch排除10个模型主动同名调用后为{t['framework_tool_spans']}；原始记录保留，分类指标未改变。

## Token、费用与停止条件

实际模型 HTTP 调用 {t['model_http_calls']} 次，缓存命中 {t['model_cache_hits']} 次，平均 {summary['mean_model_calls']:.2f} 次/样本。实际API输入 {t['input_tokens']}、输出 {t['output_tokens']} Token，usage 完整：{summary['token_usage_complete']}。Trace包含缓存回放的逻辑使用量，为输入{trace_input}/输出{trace_output}；其中缓存回放输入{logical_input-t['input_tokens']}/输出{logical_output-t['output_tokens']}。Trace与provider+cache核对：{metrics['trace_tokens']['matches_provider']}，缓存回放不再计入实际API费用。

API 实际扣费：**NOT_AVAILABLE**，接口未返回账单金额，不能将 Trace.cost 或估算当实扣。按北京/非思考档输入0.8元、输出2元/百万Token粗估 {usage['estimated_list_price_cny']:.6f} 元；[价格依据](https://help.aliyun.com/zh/model-studio/model-pricing)。未计免费额度、缓存折扣和账单差异。线性外推完整10,748条约 {usage['full_10748_estimated_cny']:.3f} 元，仅为本10条的粗估，非预算承诺，也没有实际运行。

响应缓存保存原始真实 provider JSON/SSE 字节，不生成假回复；请求 hash 包含模型与完整参数。pilot-start 存在后拒绝自动重跑，扩展需用户确认。当前已停止，后续模型调用0次。

## 复现限制与文件

公开源码 hash/数据版本：benchmarks/phish360_v1/dataset_manifest.json。原始数据和私有输出在 `{work.relative_to(ROOT)}`；可发布复算结果在 `{report_dir.relative_to(ROOT)}/metrics.json`。prepare-v1/v2 的失败记录也保留。GitHub commit查询受HTTP429/网络重置影响为 NOT_AVAILABLE，实际下载源码逐文件 SHA256 可核对。

OCR 配置请求 PP-OCRv5/mobile，但启动输出显示 PP-OCRv6_medium_det/rec，现有 artifact engine 字符串仍宣称v5；因此不能只用该字符串断言权重版本。本轮记录此标识问题，未按模型结果修改OCR或重跑。截图通过OCR转文本，未使用视觉LLM直接识别Logo/布局，不等同CrossPhire的CNN视觉编码器。

原始 ZIP 约5.32GB，仅按作者HTTP Range取得必要成员；全ZIP SHA256 **NOT_AVAILABLE**，记录ETag/长度、每个range及完整截图成员SHA256；两份Parquet全文件SHA256已保存。未重分发原始网页/截图。规则和Prompt不根据这10条结果调整；但模型预训练见过网页/基准的情况无法排除，不宣称零数据泄漏。

## 本次暴露的关键工程问题

10条回答阶段的JSON上下文有 {sum(not a['answer_context_valid_json'] for a in response_audit)} 条因现有整串trim_tokens截断而不再是完整JSON；HTML证据文件名在回答上下文可见 {sum(a['clean_html_evidence_filename_visible'] for a in response_audit)}/10，不能把成功上传等同于所有模态充分进入回答上下文。完整派生材料仍在数据库，未丢原始输入。

最终回答引用门禁触发回退 {sum(a['grounding_fallback'] for a in response_audit)}/10；其中3条原始输出使用`[证据: UUID]`空格形式，现有门禁只接受精确ID而全部剔除引用，随后用保守摘录替换整段回答，prediction JSON也消失。另1条完全没有引用，拦截了无依据的明确分类。原始模型答案与最终业务答案分别保留；正式指标只评最终业务输出，不用原始答案替换它以抬高成绩。这些是工程/输出协议问题，不可全部归因于模型推理能力。个案还存在把第三方网站不属品牌官方域名视为可疑、输出未经核实品牌断言等现象；即使分类正确，也不代表解释事实正确。
'''
    methodology=f'''# Phish360 数据集与 Pilot 构建方法

本轮唯一数据集是 Phish360，不混入其他公开 Benchmark 或合成业务案例。

官方依据：[数据主页](https://web.cs.hacettepe.edu.tr/~selman/phish360-dataset/)、[GitHub](https://github.com/almakhamreh/Multimodal-Phishing-Benchmarks)、[下载表单的用途说明](https://docs.google.com/forms/d/e/1FAIpQLSciuCcXbXalfOB5X4DAEm6GUAMKVriImayq0Xjg5tLBbzZB4w/viewform)。公开表单确认信息中提供原始ZIP地址及解压口令，没有代用户提交个人资料或向作者发消息。仓库 LICENSE 是软件MIT，数据只按学术用途声明处理，未声称原始网页/截图可MIT重分发。

## 原始数据检查

两份Parquet共 {dataset['total_rows']} 行；真实字段为 **Class（大写C）**、URL、full_html、BeautifulSoup_text、image_path等。完整SHA256：

{chr(10).join('- '+r['name']+'：`'+r['sha256']+'`，'+str(r['rows'])+'行，'+str(r['bytes'])+'字节。' for r in dataset['parquet_sources'])}

原始split由image_path的trainval/test目录读取，分别7977/2771；来源文件按类别分开不等于训练/测试划分。官网80/20示例不是本轮所用划分。全表缺失：{dataset['integrity']['missing_text_counts']}；去除URL首尾空白后精确重复 {dataset['integrity']['duplicate_stripped_urls']} 条，不能复述“完全无重复/无泄漏”。

## 固定抽样与标签

先对原始test每类按source_id排序，Python random.Random(20261207)分别sample 5条，不放回，再同一随机流shuffle；selection.json先于OCR和模型输出写入。没有为了识别效果过滤语言、换掉OCR失败或unknown题目。10个不重复 opaque sample_id。原始Class映射：phish→phishing，legit/legitimate→legitimate，其他值报错；官方标签原文保留，模型输入无Class/gold/P-L目录。截图命名使用不含标签前缀的hash ID。

两个原始label.txt内容为空，Parquet Class已有legit，保留两个源文件并披露，不人工补标；非空标签冲突会停止适配。10条原始URL均匹配对应截图归档目录，来源关系和哈希在私有manifest。完整截图来自作者ZIP，未截图渲染HTML替代。ZIP按范围缓存，ETag/长度锁定，逐range及提取成员有SHA256，全ZIP SHA256 NOT_AVAILABLE。

## 离线预处理与业务接入

HTML使用stdlib HTMLParser，仅提取title/可见文本、form action/method、input type/name/placeholder、链接主机；移除script/style/noscript/template，忽略输入value，不执行JS，不渲染，不加载外链。URL只用urlsplit提取原始URL/主机/长度等字符串特征，不访问网页。原始BeautifulSoup_text保留，必要摘录进入派生材料；完整HTML保存在私有raw，不进入Prompt。

派生材料压缩可见文本900 token、原提供文本350 token、form最多6、input最多15、linked_hosts最多10。原始字段未改动，清洗派生文件另存。全体20个附件先通过现有multipart端点并完成真实本地OCR/文本解析，再允许任何LLM调用。图片调用现有PaddleOCR MCP，二维码解码只读不打开URL。

现有LangGraph根据相同用户任务选择工具；10个Internal Tools和5个Security MCP均保留。仅实验进程SCAMCHECK_NETWORK_MODE=offline，桥接和MCP服务两层拦截DNS/TLS/RDAP，纯字符串相似度和二维码工具允许。本地实验使用独立SQLite/private root，原聊天qwen4-max配置及用户数据不改。实验qwen-plus通过原业务模型函数发给真实阿里云，透明代理仅记录/缓存真实响应和usage，不是另一个分类器。

## 冻结与防泄漏

固定一套模型配置/Prompt/预处理/选择规则，pilot-start保存hash；输出、工具账本、checkpoint、Memory、Trace与provider响应逐条保留。无训练、无人工标注、无按结果调Prompt。标签保存在评测侧，未进入模型。已对 {metrics['prompt_label_leak_checks']['checked_requests']} 个请求检查直接gold/源文件路径，命中 {len(label_leak)}。这不等于排除模型预训练污染，也不保证官方数据不同split完全无共享。

100条扩展 NOT_RUN；完整数据 NOT_RUN；其他公开Benchmark NOT_RUN（本轮）。已完成10条后停止。抽样、适配、评分程序均在benchmarks/phish360_v1和scripts/phish360_*.py。
'''
    failures=['# Phish360 Pilot 失败与未知案例','',
              '只分析本轮真实输出，不改标签、不补跑、不选择最好的一次。未知、格式失败、模型/工具错误分别保留。', '']
    for row in rows:
        r=row['result']
        if r['prediction']==r['gold']:continue
        evidence=row['execution']['case']['evidence']
        reason=r['prediction_parse']['reason']
        explanation=('模型显式弃权：证据不足，不等于正确识别为合法。' if r['prediction']=='unknown' and r['prediction_parse']['format_valid'] else
                     '最终业务回答缺少可解析的结构化预测，按预先规则记unknown；不能从正文关键词补猜。' if not r['prediction_parse']['format_valid'] else
                     '模型给出的明确类别与官方标签不一致；下述观察仅作个案诊断，尚无人工原因金标。')
        excerpt=r['answer'][:1500].replace('https://','hxxps://').replace('http://','hxxp://')
        failures.extend([f"## {r['sample_id']}",'',f"官方标签：{r['gold']}；实际预测：{r['prediction']}；解析：{reason}；队列状态：{r['job_status']}。",'',explanation,'',
            f"Agent动态工具：{r['engineering']['agent_tool_names']}；离线阻止：{r['engineering']['offline_policy_blocks']}；附件证据{r['engineering']['artifact_evidence']}条；模型调用{r['engineering']['model_http_calls']}次。",'',
            '最终答复摘录（原始完整文本保存在私有输出，URL已失活显示）：','', '```text',excerpt,'```','',
            f"可追溯文件：{work.relative_to(ROOT)}/outputs/{r['sample_id']}.json；其中含Evidence/Artifact/Span/State原始记录。",''])
    if all(r['prediction']==r['gold'] for r in records):failures.extend(['本轮未观测到分类失败，但不能据10条推断真实错误率为0。',''])
    failures.extend(['## 数据与执行层发现','',
        '- 两条原始label.txt为空，采用作者Parquet已有标签；原文件保留，未人工补标。',
        '- OCR声明v5与实际启动权重名称v6不一致，属于可复现性风险，本轮不在测评中偷偷修后重跑。',
        '- 图片经OCR后输入文本模型，Logo和布局等视觉线索可能丢失；本轮未独立标注OCR正确率，不能把所有分类失败归因于OCR。',
        '- 现有提示词偏保守核验与招聘风险，和网页二分类存在任务差异；这只是可解释假设，不是已证明的因果结论。',
        '- 实际回答Prompt JSON 10/10被整串token截断；HTML/结构字段可能未进入最终回答上下文，具体逐条记录见metrics.answer_path_audit。',
        '- 4/10最终答案触发grounding_fallback：3条引用冒号后有空格，精确ID校验全部移除；1条无引用。回退替换掉prediction字段，按冻结规则记unknown。',
        '- 正确标签也可能伴随未经核实的解释，例如断言某品牌从不发某类优惠；不将类别正确当作解释可靠。',
        '- 工具结果回填成功、引用ID存在、Trace完整均不等于最终判断正确。',
        '- 本轮不根据这些失败修改Prompt或扩大样本；新方案应使用新实验编号和独立确认的预算。',''])
    guide=f'''# Phish360 实验面试说明

**为什么选它？** 作者提供URL、HTML、真实截图和phish/legit标签，适合测试本项目离线材料核验，但不是带工具调用标准轨迹的通用Agent Benchmark。

**到底跑了什么？** 一套现有ScamCheck Agent，原始test固定10条、每类5条，用qwen-plus真实执行。没有另外写一个模型分类脚本：输入经现有上传、队列、PaddleOCR MCP、LangGraph工具循环、回答、Memory与Trace，最后只对已有回答末尾的JSON评分。

**结果是多少？** {conclusion} Precision={fmt(m['precision']['value'])}、Recall={fmt(m['recall']['value'])}、Macro-F1={fmt(m['macro_f1'])}、Coverage={fmt(m['coverage']['value'])}。unknown独立统计，不能当合法。准确率分母包含全部10条。

**标签可靠吗？** 来自作者公开Parquet，不是我标的。发现两份原始label.txt为空，保留并披露，使用同条作者Class标签；没有自行改成想要的答案。官方标签依然可能有噪声，本轮没有人工审定它们。

**为什么只10条？** 用户规定先做Token受控Pilot。它能检查真实链路和暴露失败，不能支持泛化、统计显著或完整Benchmark排名。5:5类平衡是实验设计，和真实网站类别比例不同。

**怎么保证不访问恶意网页？** HTML只本地解析，截图从官方归档解压；URL做字符串特征。实验进程在MCP桥接和服务器双层拦截DNS/TLS/RDAP，允许纯本地相似度/二维码；不执行JS、不打开样本链接。

**动态选工具怎么证明？** 查看真实planner Span中的selected_tools、ToolInvocation和checkpoint observations，区分模型选择与框架自动OCR/实体/记忆步骤。工具显式派发共{t['all_dispatched_tool_calls_including_ocr']}次：Agent选择{t['agent_tool_calls']}、二维码解析{t['parser_tool_calls']}、OCR {t['ocr_mcp_calls']}。OCR只有Span没有ToolInvocation，不漏算也不假装是模型选择。框架自动实体/记忆/持久化另有{t['framework_tool_spans']}个Span。数据没有工具选择gold，不能宣称工具选择准确率。

**Memory/Trace测到了什么？** 共{t['memory_revision_count']}条MemoryRevision，{t['trace_total']}个Trace；验证本轮写入、来源与执行链。没有增加多轮模型调用，因此不能声称本次证明了多轮记忆效果。证据引用完整也不代表语义支持充分。

**费用怎么解释？** 输入{t['input_tokens']}、输出{t['output_tokens']} Token，模型调用{t['model_http_calls']}次。估算{usage['estimated_list_price_cny']:.6f}元，实际扣费NOT_AVAILABLE。不能把免费额度或Trace估价当接口账单；完整10748条的{usage['full_10748_estimated_cny']:.3f}元只是线性外推，未执行。

**如何复现？** 使用dataset_manifest.json的SHA/原始split和seed，在同一冻结预处理/Prompt/模型配置下运行scripts/phish360_prepare.py，再phish360_agent_pilot.py preprocess和pilot，最后phish360_report.py从原始结果复算。默认Pilot目录已冻结，程序拒绝自动重跑或扩大；如经确认另开实验需新目录和编号。精确模型权重版本、全ZIP SHA和官方完整成绩均NOT_AVAILABLE/NOT_RUN，不能承诺不同时间别名输出完全相同。

**最重要的限制？** 样本少、URL有年代变化、仅OCR文本而非直接视觉模型、OCR权重标识不一致、数据自身空标签文件、无法排除预训练污染。不能把工程通过率当诈骗识别准确率，也不能直接和CrossPhire的完整测试结果比较。

**这次最具体的发现？** 10条回答上下文都被整串token裁剪成不完整JSON；4条最终回答被引用门禁回退，3条是引用冒号后空格导致ID精确匹配失败，另1条没有引用。回退后分类字段消失，因此严格算unknown。保留这些失败，没有用模型原稿替换最终业务输出，也没有修Prompt重跑同一测试集。下一步应先修结构化上下文预算和输出协议，再经确认使用独立实验版本验证，不能把这次50%改写为修复后成绩。
'''
    for name,text in [('PHISH360_AGENT_EVALUATION_REPORT.md',report),('PHISH360_DATASET_METHODOLOGY.md',methodology),
                      ('PHISH360_FAILURE_CASES.md','\n'.join(failures)),('PHISH360_INTERVIEW_GUIDE.md',guide)]:
        p=docs/name
        if p.exists():
            if not update_docs:raise FileExistsError('Reports exist; use a new report directory and --update-docs to preserve prior docs')
            previous=report_dir/'previous_docs'/name;previous.parent.mkdir(exist_ok=True)
            with previous.open('x',encoding='utf8') as f:f.write(p.read_text(encoding='utf8'))
            p.write_text(text,encoding='utf8')
        else:
            with p.open('x',encoding='utf8') as f:f.write(text)
    print(json.dumps({'report_directory':str(report_dir),'samples':n,'accuracy':m['accuracy'],'model_calls':t['model_http_calls'],'model_calls_by_reporter':0},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--work',type=Path,default=ROOT/'.run/phish360/agent-pilot-v1')
    parser.add_argument('--report-dir',type=Path,default=ROOT/'benchmarks/reports/phish360-pilot-v1')
    parser.add_argument('--update-docs',action='store_true',help='Keep old docs under the NEW report directory before updating current docs')
    args=parser.parse_args();build(args.work.resolve(),args.report_dir.resolve(),args.update_docs)
