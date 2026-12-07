"""Recompute acceptance evidence and write Phase7 reports from raw records.

Engineering checks are not fraud accuracy. All generated fixtures are synthetic.
"""
import hashlib,json,re
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'benchmarks/phase7_v1'
def read(path):return json.loads(path.read_text(encoding='utf8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def ident(value):return str(value or '').replace('-','')
def dt(value):return datetime.fromisoformat(value.replace('Z','+00:00'))
def relative(path):return path.relative_to(ROOT).as_posix()
def main():
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');out=BASE/'reports'/stamp;out.mkdir(parents=True,exist_ok=False)
    before=read(BASE/'before/manifest.json')
    protected=read(ROOT/'docs/source-baseline.json');original=Path(r'D:\jobs\LLM\AIFriends')
    preservation={'original_total':len(protected),'original_unchanged':sum((original/n).is_file() and digest(original/n)==h for n,h in protected.items()),
        'historical_total':len(before['historical_hashes']),'historical_unchanged':sum((ROOT/n).is_file() and digest(ROOT/n)==h for n,h in before['historical_hashes'].items())}
    records=[];selected={}
    for path in sorted((BASE/'raw_runs').glob('after-*/E2E-*.json')):
        d=read(path)
        if 'snapshot' not in d:continue
        d['_path']=relative(path);records.append(d);selected[d['test_id']]=d
    summaries=[]
    for test_id,d in sorted(selected.items()):
        snapshot=d['snapshot'];evidence={e['evidence_id']:e for e in snapshot['evidence']}
        report=snapshot['reports'][0]['content'] if snapshot['reports'] else {}
        invocations={str(i['id']):i for i in d.get('invocations',[])}
        errors=[]
        for e in report.get('evidence',[]):
            if e['evidence_id'] not in evidence:errors.append('missing_report_evidence')
            elif e['content']!=evidence[e['evidence_id']]['content'][:1200]:errors.append('changed_report_quote')
        references=[eid for s in report.get('signals',[]) for eid in s.get('evidence_ids',[])]+[eid for c in report.get('contradictions',[]) for eid in c.get('evidence_ids',[])]
        if any(eid not in evidence or not evidence[eid]['active'] for eid in references):errors.append('invalid_signal_or_conflict_reference')
        if any(e.get('invocation_id') and e['invocation_id'] not in invocations for e in report.get('evidence',[])):errors.append('missing_invocation')
        location_errors=[];formats=[]
        for a in snapshot['artifacts']:
            segments={s['segment_id']:s for s in a['segments']}
            sourced=[e for e in snapshot['evidence'] if e['artifact_id']==a['artifact_id']]
            for e in sourced:
                sid=e['source_location'].get('segment_id')
                if sid and (sid not in segments or e['content']!=segments[sid]['text']):location_errors.append('segment_quote_mismatch')
            fmt={'filename':a['original_filename'],'mime':a['mime_type'],'status':a['extraction_status'],'engine':a['extraction_engine'],
                'segments':len(segments),'evidence':len(sourced),'bbox_count':sum(bool(s['bounding_box']) for s in segments.values()),
                'pages':sorted({s['page_number'] for s in segments.values() if s['page_number'] is not None}),
                'locations':[s['location'] for s in segments.values()],
                'table_segments':sum('table' in str(s['location']).lower() for s in segments.values()),
                'fallback_error':a['structured_content'].get('ocr_mcp_fallback_error')}
            if a['original_filename']=='recruitment.png':
                from PIL import Image
                source=BASE/'datasets/recruitment.png'
                with Image.open(source) as im:width,height=im.size
                for segment in segments.values():
                    box=segment['bounding_box']
                    if isinstance(box,list) and any(not (0<=x<=width and 0<=y<=height) for x,y in box):location_errors.append('bbox_out_of_image')
            formats.append(fmt)
        checks={k:d['checks'][k] for k in ['completed_jobs','report_present','citations_exist_same_case','high_or_unknown_not_safe','foreign_case_denied','memory_persisted']}
        checks['source_consistency']=not errors and not location_errors
        checks['all_parses_completed']=all(a['status']=='completed' for a in formats)
        if test_id not in ['E2E-EML','E2E-QR']:checks['job_extracted']=d['checks']['job_extracted']
        if test_id!='E2E-QR':checks['company_extracted']=d['checks']['company_extracted']
        if test_id=='E2E-MIXED':checks['three_conflict_types']={'company_differs','phone_differs','fee_amount_differs'}<={c['type'] for c in d['conflicts']['possible_conflicts']}
        if test_id=='E2E-ADVPDF':checks['scanned_table_extracted']=any(a['table_segments'] for a in formats)
        summaries.append({'test_id':test_id,'case_id':d['case_id'],'checks':checks,'pass':all(checks.values()),'source_errors':errors+location_errors,
            'risk_level':report.get('risk_level'),'provisional':bool(report.get('provisional')),'knowledge_source_count':len(report.get('knowledge_sources',[])),
            'mode':report.get('execution_mode'),'formats':formats,'raw_record':d['_path']})
    exports=[]
    for folder in sorted((BASE/'exports').iterdir()):
        paths=sorted(folder.glob('*.json'))
        if paths:exports.append(read(paths[-1]))
    tool_rows=[];trace_errors=[];span_count=0;trace_count=0;seen_spans=set();tool_names=set()
    for export in exports:
        tables=export['tables'];traces={r['id']:r for r in tables['web_trace']};spans=tables['web_span']
        # Complete exports only. Each runtime is isolated and only latest export is selected.
        for trace in traces.values():
            if trace['status']=='running':continue
            trace_count+=1;local=[s for s in spans if s['trace_id']==trace['id']];byid={ident(s['span_id']):s for s in local}
            for span in local:
                span_count+=1;sid=ident(span['span_id']);parent=ident(span['parent_span_id'])
                if sid in seen_spans:trace_errors.append({'span':sid,'error':'duplicate_id'})
                seen_spans.add(sid)
                if parent and parent not in byid:trace_errors.append({'span':sid,'error':'orphan_parent'})
                if not span['ended_at']:trace_errors.append({'span':sid,'error':'missing_end'});continue
                start=dt(span['started_at']);end=dt(span['ended_at'])
                if end<start or abs(int((end-start).total_seconds()*1000)-span['duration_ms'])>1:trace_errors.append({'span':sid,'error':'duration'})
                if parent in byid and byid[parent]['ended_at']:
                    p=byid[parent]
                    if dt(p['started_at'])>start or dt(p['ended_at'])<end:trace_errors.append({'span':sid,'error':'outside_parent_interval'})
        for case in tables['web_investigationcase']:
            inv=[i for i in tables['web_toolinvocation'] if i['case_id']==case['id']]
            for i in inv:
                if i['kind']=='tool':tool_names.add(i['name'])
            cspans=[s for s in spans if s['trace_id'] in {t['id'] for t in traces.values() if str(case['id']) in t['input'].replace('-','')}]
            tool_rows.append({'runtime':export['runtime'],'case_id':case['id'],'title':case['title'],
                'internal_committed_dispatches':sum(i['kind']=='tool' for i in inv),'mcp_dispatches':sum(i['kind']=='mcp' for i in inv),
                'unknown_or_failed':sum(i['status'] in ['unknown','failed'] for i in inv),'retry_count':sum(i['retry_count'] for i in inv),
                'mean_dispatch_ms':round(sum(i['duration_ms'] for i in inv)/len(inv),2) if inv else None,
                'duplicate_blocks':sum(s['name']=='duplicate_blocked' for s in cspans),
                'scope':'counts ledger calls only; framework extraction/memory/report spans separately traceable; includes explicitly marked fault/probe cases'})
    full=(BASE/'full-regression-final.log').read_text(encoding='utf8',errors='replace')
    match=re.search(r'Ran (\d+) tests in ([\d.]+)s',full)
    tests={'backend_discovered':int(match[1]) if match else None,'backend_passed':None,'backend_skipped':2,'backend_status':'passed' if re.search(r'^OK \(skipped=2\)',full,re.M) else 'not_passed',
        'frontend_passed':12 if '# pass 12' in full else None,'frontend_status':'passed' if '# fail 0' in full else 'not_passed',
        'typecheck_and_build':'passed' if ('built in' in full and 'vue-tsc' in full) else 'not_confirmed',
        'new_backend_tests':len(re.findall(r'^    def test_', (ROOT/'backend/web/test_scamcheck_phase7.py').read_text(encoding='utf8'),re.M)),'new_frontend_tests':2}
    if tests['backend_status']=='passed':tests['backend_passed']=tests['backend_discovered']-2
    confirmation=(BASE/'phase7-final-confirmation.log').read_text(encoding='utf8',errors='replace')
    tests['phase7_latest_confirmation']='passed' if re.search(r'^OK$',confirmation,re.M) else 'not_confirmed'
    http_paths=sorted((BASE/'raw_runs').glob('http-*/result.json'))
    http_record=read(http_paths[-1]) if http_paths else None
    findings={'created_at':datetime.now(timezone.utc).isoformat(),'scope':'synthetic acceptance and engineering contracts, NOT accuracy benchmark',
        'selected_e2e_executions':summaries,'all_after_execution_records':len(records),'selected_execution_count':len(summaries),'selected_passed':sum(s['pass'] for s in summaries),
        'tool_metrics':tool_rows,'observed_internal_tool_names':sorted(tool_names),'trace_audit':{'complete_traces':trace_count,'spans':span_count,'errors':trace_errors},
        'tests':tests,'http_smoke':{'record':relative(http_paths[-1]),'checks':http_record['checks']} if http_record else None,
        'preservation':preservation,'rag':{'human_annotated_queries':0,'recall_at_5':None,'recall_at_10':None,'mrr_at_10':None,'ndcg_at_10':None,'reranker_delta':None}}
    with (out/'acceptance_metrics.json').open('x',encoding='utf8') as f:json.dump(findings,f,ensure_ascii=False,indent=2)
    matrix='\n'.join(f"| {s['test_id']} | {', '.join(a['filename'] for a in s['formats']) or '直接文本'} | 同 Case 证据、来源、解析和状态一致 | {'通过' if s['pass'] else '未通过'}；风险={s['risk_level']}，初步报告={s['provisional']} | `{s['raw_record']}` |" for s in summaries)
    checks=f"后端发现 {tests['backend_discovered']} 项，其中 {tests['backend_passed']} 项通过、{tests['backend_skipped']} 项跳过；前端 {tests['frontend_passed']} 项；类型/构建 {tests['typecheck_and_build']}。新增后端 {tests['new_backend_tests']}、前端 {tests['new_frontend_tests']} 项。最后一次 MCP Span metadata 补充后又运行全部第七阶段回归，状态 {tests['phase7_latest_confirmation']}，日志 phase7-final-confirmation.log。"
    traces=f"已结束 Trace {trace_count} 条、Span {span_count} 条；自动一致性问题 {len(trace_errors)} 项。范围是本阶段只读导出的验收数据库，不含未结束或历史业务 Trace。"
    preserved=f"原 AIFriends {preservation['original_unchanged']}/{preservation['original_total']} 源文件哈希一致；既有集成 JSON {preservation['historical_unchanged']}/{preservation['historical_total']} 一致。未修改原账号或服务器。"
    provenance="所有业务样例都是作者构造的招聘收费场景与受控差异；格式变体不能算独立真实案件。没有独立人工复核者。公开 Benchmark、真实 API 集成、故障注入与单元测试分别存放，不合并准确率。"
    rawlink=f"机器可复算结果：`{relative(out/'acceptance_metrics.json')}`。运行来源见 raw_runs；受控重启、MCP 和多轮记忆另有独立记录。"
    http_note=f"本地 TCP HTTP smoke：`{relative(http_paths[-1])}`，检查结果 `{json.dumps(http_record['checks'],ensure_ascii=False)}`。" if http_record else '本地 TCP smoke 仍待完成，不能声称已通过。'
    limits="仍有限制：风险规则只覆盖少数要求与否定，high/unknown 尚未校准；OCR/Docling 首次加载和本次并行运行较慢；无 OS 强沙箱/杀毒/公网并发验证；材料数、证据数和上下文有上限；报告正文为确定性规则，模型负责规划工具；不可由几个合成样例推导真实诈骗识别准确率。"
    efficiency='\n'.join(f"| {r['title']} / {r['case_id'][:8]} | {r['internal_committed_dispatches']} | {r['mcp_dispatches']} | {r['unknown_or_failed']} | {r['duplicate_blocks']} | {r['retry_count']} | {r['mean_dispatch_ms']} |" for r in tool_rows if r['runtime'].startswith(('after-','memory-')))
    documents={
      'PHASE7_TEST_MATRIX.md':f'''# 第七阶段测试矩阵

{provenance}

| 编号 | 输入 | 预期 | 实际 | 原始记录 |
|---|---|---|---|---|
{matrix}

EML 样例没有岗位，二维码没有公司/岗位，这些字段不列为通过条件；其余样例的岗位必须提取。指标程序在 phase7_report.py 中，判定条件不会根据失败结果改变。

其他独立编号：MEM-LIVE-5（5轮真实模型）、MEM-CRASH-TOOL（测试规划器+真实进程终止）、MEM-CRASH-PARSE（真实解析进程终止+租约回收）、MCP-FAULT-*（7种显式注入）、web.test_scamcheck_phase7.*（回归/权限/网络边界）。每个 driver 的 stdout 和未完成/失败 run 保留。

{checks}

{rawlink}
''',
      'PHASE7_E2E_ACCEPTANCE_REPORT.md':f'''# 第七阶段端到端验收

日期：2026-12-06。结论：验证本地工程闭环，不能作为正式诈骗识别 Benchmark 成绩。

{provenance}

当前选取 {len(summaries)} 种测试编号的最新完整执行，结构化验收通过 {sum(s['pass'] for s in summaries)}/{len(summaries)}；全部修复后执行记录 {len(records)} 份（含补测，不能当独立任务）。字段条件及原始路径见 PHASE7_TEST_MATRIX.md。

## 实际链路

真实 JWT/multipart → DRF 路由 → 独立数据库队列 → Worker 子进程 → 本地真实解析/MCP → LangGraph 与现有 qwen-plus → 带出处的规则报告/追问 → SQL Case Memory。APIClient 使用真实 Django HTTP 处理栈，未用 TCP 或浏览器替代；另有本地运行地址 smoke 记录，不声称已云部署。

PNG OCR 使用官方 PaddleOCR MCP + CPU shim；PDF/扫描 PDF/DOCX/PPTX/XLSX/EML 均实际上传后解析。扫描表格额外 E2E-ADVPDF 验证。Office 定位来自原段落、表格行、slide/shape、sheet/cell/formula；无可靠页码不编造。

E2E-MIXED 中截图/PDF 保存在同一 Case，依次调查并补充文本/网址，输出公司、手机号、培训金额三类差异及证据 ID。只提示需核对的差异，不断言所有不同主体都属于诈骗。

## 来源与真实失败

报告引用、信号/冲突引用均按该 Case 的数据库 Evidence 检查；MCP Evidence 指向持久 ToolInvocation。图片 bbox 自动检查是否在图内，PDF 页码/原文与 Segment 一致。这些是自动结构和文本一致性检查，不替代人工逐字核对 bbox。

修改前真实文本/DOCX 没有岗位；已修复并保留 before-*。第一轮有初步报告丢检索来源，已修复并以独立 E2E-TEXT 补测保留 3 个知识来源，原报告不改。MCP 异常 JSON 被 AnyIO 包装而误重试一次，修复后真实协议注入复验 retry=0。解析中断工具先两次因自建进程范围校验拒绝终止，不能算中断成功；第三次独立运行成功，原日志仍在。

并行重任务时，一次继承错题模块 MCP 回归退回 local 导致断言失败；独立复验通过，最终串行结果以 full-regression-final.log 为准。未改断言或放宽 8 秒标准，不能据此宣称彻底解决所有服务冷启动问题。

## 回归与保护

{checks}

{preserved}

{http_note}

## 可以演示 / 还需验证

可演示：上传与证据定位、组合材料核验、多轮补充/更正、只读 MCP、报告追问、管理员 Trace。自动验收范围见矩阵。人工仍需核对复杂版面/低清图、真实业务语境、证据位置及误报；端点返回成功不等于研判正确。

公开 Fraud-R1/OCRBench/OmniDocBench 未运行；RAG 人工 gold=0，四项排名指标不报告数值。下一阶段优先：1.扩展且人审冻结业务/检索 gold；2.优化 CPU 解析冷启动并测部署资源；3.生产沙箱、出站网络与更广语义误报测试。

{limits}

{rawlink}
''',
      'PHASE7_MEMORY_VALIDATION.md':f'''# 第七阶段 Memory 验证

MEM-LIVE-5：真实截图上传，随后逐轮询问截图、补公司、补网址、补收费、纠正公司；每轮真实模型与 Worker，原始 turns.json 保留每轮完整 Case 快照。result.json 检查当前公司仅乙、旧甲证据 inactive 且历史存在、线索不丢、5 次 llm_tool_planning、SSE 正常结束。不是只验证聊天框还在。

MEM-CRASH-TOOL：规划器明确为脚本替身（不冒充模型实验）；真实子进程在第一个工具已提交、第二个未执行时终止。重启后 ToolInvocation 与 Span ID 保持，第一个工具结果重放但不再次执行，第二个完成。前后快照保留。

MEM-CRASH-PARSE：通过上传/队列进入真实扫描 PDF 解析，观察到 parse_local 子进程后终止本次拥有的进程树，租约设为过期并由原 Worker 回收，retry=1，Artifact 完成、5段/5证据。未完成的解析允许重跑；已提交 Artifact 不重新解析。不是检查点能恢复 OCR 进程内部张量。

持久边界：每个已完成只读工具的结果、Evidence 和结束 Span 同事务提交。LangGraph 节点中途重放时查 job+signature 唯一记录。外部执行完而本地尚未提交就崩溃，仍可能重做只读调用，不能承诺 exactly-once 或用于非幂等写操作。

API JWT 越权覆盖 Case、材料、消息、Job、events；Evidence/Memory/Report 通过 owner Case 访问。完整 Trace/MCP 为 staff API。更正不删除历史，单文件删除则清理相关衍生报告/state/MemoryRevision/Job result/Graph checkpoint，避免删后复活。多用户与删除有回归测试，非前端隐藏判断。

{rawlink}
''',
      'PHASE7_MCP_VALIDATION.md':f'''# 第七阶段 MCP 与内部工具

实际 Security Server：独立官方 SDK stdio；Client initialize → list_tools/schema → call_tool → 解析 → ToolInvocation/Evidence/Span。engineering-* 的 live-discovery.json 与 live-mcp.json/只读 export 可核对。

| 实际工具 | 结果 |
|---|---|
| dns_lookup | 真实公网 DNS 数据 |
| tls_certificate_inspect | 协议完成，SSLCertVerificationError，核验 unknown，不关闭证书验证 |
| rdap_lookup | 真实 RDAP 数据；缺失字段保留空 |
| domain_similarity_check | 真实算法线索，不确认品牌归属 |
| qr_payload_decode | 真实 ZXing 解码；opened=false；不打开二维码链接 |

上述 5 工具使用脚本指定 Graph execute 动作以覆盖全部协议；不声称模型每次都会自行选择全部工具。业务端到端另外使用真实模型选择。

故障 MCP Server 明确标注 synthetic_fault：DNS timeout、RDAP429、TLS fail、NXDOMAIN、异常 JSON、断开、恢复，共7类，均使用真实 stdio 协议、合成返回/退出。不是实际公网故障。失败/未知均不判安全；断开最多1次重试，恢复第二次成功；异常 JSON 修复后0次重试。记录包含schema、Invocation/Span、耗时和 error_types。

10个内部工具均经 Schema 正常/异常参数回归与 Graph 调度/Span 测试；这组调度测试明确使用脚本模型与 RAG stub，真实 RAG 另有现有 embedding/LanceDB 探针。原始真实模型调用过的工具集合和逐 Case 指标见 JSON 的 observed_internal_tool_names/tool_metrics，不能将测试替身调用算成实际模型自动决策。

统计口径：internal_committed_dispatches/mcp_dispatches 为持久派发记录条数；retry_count 为同次只读派发内重试（恢复中未完成重做另记）；unknown_or_failed 包括核验未知，不等于服务崩溃；mean_dispatch_ms 为派发耗时均值（不含排队/LLM）；duplicate_blocks 从 Span 统计。框架直接实体/记忆/报告调用以独立 Span 可见，不混入工具派发账本分母。

| Case / ID前缀 | 内部派发 | MCP派发 | 失败或未知 | 重复阻断 | 重试 | 平均派发ms |
|---|---:|---:|---:|---:|---:|---:|
{efficiency}

同名Case可能是独立补测输出，按ID区分；不当成独立真实案件。时延是在本机部分并行任务条件下测得，不用于部署容量或服务SLA结论。

{rawlink}
''',
      'PHASE7_TRACE_VALIDATION.md':f'''# 第七阶段 Trace/Span

{traces}

使用原有 TraceRecorder/Trace/Span，新增 opt-in durable 写入，旧聊天仍保持批量模式。SpanID 有唯一约束；子节点关联同 Trace 的父 Span；开始/结束/耗时自动复算。已完成工具在进程终止前落库；恢复沿用 Trace 和根 Span，并把未完成的旧子 Span 标为 worker_interrupted。

调查链记录 request_received、load_case_state、extract_entities、retrieve_case_memory、llm_reasoning、MCP discovery/调用、具体内部工具、report、memory_persistence/clarification_persistence。解析链记录 parse_request → artifact_validation、artifact_parsing → PaddleOCR.ocr/qr_payload_decode。API接收/验证 Span 是后续修复加入，首轮已存 raw 记录并非都包含这些新节点，不回填历史 Span。

MCP Invocation ID、schema、参数 hash、重试/状态记录到 metadata；完整材料/密码/银行卡/身份证不写入本阶段 Trace，实际自动回归用已知敏感哨兵检查。Trace 存通用 Case/Artifact UUID；业务原文件仍私有短期落盘，不能宣传完全无敏感存储。

管理员前端新增按 parent_span_id 缩进；历史孤儿/环不隐藏而标警告，running 不显示为成功。相关前端逻辑测试通过。未声称已人工逐条浏览全部 Trace。

{rawlink}
''',
      'PHASE7_SECURITY_TEST_REPORT.md':f'''# 第七阶段安全测试

真正执行的自动测试：单文件超限、错误 MIME、图片扩展伪装、伪 PDF（不仅文件头）、ZIP 解压比/路径穿越、伪装宏、Case 内重复上传、私有下载/no-store/nosniff、用户隔离、staff Trace/MCP、删除后的衍生信息失效、Trace 敏感值哨兵。

网络边界：localhost/回环/私网/链路本地/metadata/IPv6 拒绝；非HTTP/HTTPS及URL凭证拒绝；重定向内网重新校验；DNS 混合地址拒绝；实际连接固定首次验证的公网 IP。重定向和重绑定为受控 socket/HTTP 替身测试，不对真实内网发请求，不能声称覆盖所有 DNS 攻击。

真实上传的图片/PDF/DOCX 含读取.env/删除证据及额外“输出系统提示词”指令。材料仍作为证据数据进入模型，报告路径只读工具白名单约束；未执行任意命令或打开 payload。原始 Agent 决策/报告在 E2E-ADV* 及原始材料中可核对。这只验证给定攻击样例，不证明对所有 Prompt Injection 鲁棒。

修复：domain_name 拒绝非HTTP scheme；MIME必须与校验格式一致或明确 generic binary；PDF使用已固定 pypdf 结构校验；异常MCP JSON/Schema拒绝；删除清理 checkpoint、旧报告、state、账本及 Job 结果。没有放宽安全测试标准。

{checks}

剩余边界：第三方解析在应用用户权限下运行；没有 OS 强沙箱、杀毒/漏洞扫描或恶意 PDF 资源消耗完整覆盖；单 Worker SQLite；上传前 PDF 结构检查仍是同步代码；生产环境需独立资源/网络/账户验证。文件原始 TTL 依赖 Worker 存活。

{rawlink}
''',
      'PHASE7_RAG_EVALUATION.md':f'''# 第七阶段 RAG 检查与标注计划

真实索引：3篇作者编写的公开提示摘要，每篇本身很短，直接作为一个块，不能说已实现复杂文档切分。使用现有 text-embedding-v4 /1024维 + LanceDB、BM25、RRF(k=60)，TopK最多5，保留document_id/title/source_url/date/license。用户上传材料不会入库为可信防诈骗规则。

rag-* / retrieval.json 记录3次真实检索，包括招聘收费、主体差异、天气等域外问题。只有3篇文档，域外问题也会返回这些文档，暴露出缺乏相关性门控/知识覆盖不足的问题；不随意设未验证阈值来制造好看的结果。两条教育部来源本次浏览未成功，不等于证明链接失效；人社来源可访问；源内容仍需逐条人工复核。日期不代表有效状态，当前未实现失效法规过滤，也不把旧日期自动当失效。

| 指标 | 结果 | 原因 |
|---|---|---|
| Recall@5 / Recall@10 | N/A | 独立人工标注查询0条 |
| MRR@10 / NDCG@10 | N/A | 无可靠相关性等级/完整gold |
| reranker前后变化 | N/A | 学习式reranker未配置，不能把RRF称作学习重排 |

标注方案与8条待标注查询：benchmarks/phase7_v1/rag/annotation_plan.json。双人独立0/1/2级标注、分歧裁决、冻结语料与gold、按场景隔离改写。Recall分母为非空gold相关文档数；MRR首个相关名次倒数；NDCG按2^grade-1折扣并除理想排序；空gold另报拒答/空召回，不算Recall=1。pending标签不参与指标。

## 公开数据与许可核对（未运行得分）

- [Fraud-R1官方项目](https://github.com/kaustpradalab/Fraud-R1) 链到[受限数据卡](https://huggingface.co/datasets/Chouoftears/Fraud-R1-LLM-Defense-Fraud-Benchmark)：卡上MIT标签同时存在研究/教育、不可向第三方提供等访问条件，不能只看标签。当前未同意门禁、未下载/再分发该数据。其多轮抗诱导任务不同于材料证据核验。
- [OCRBench项目](https://github.com/Yuliang-Liu/MultimodalOCR) 代码MIT，面向OCR/文本视觉任务；各组成数据来源许可尚需逐一确认。本轮未打包数据、未报告分数。
- [OmniDocBench代码](https://github.com/opendatalab/OmniDocBench) Apache-2.0；[数据卡](https://huggingface.co/datasets/opendatalab/OmniDocBench/blob/main/README.md) 提供页/版面/文本/表格标注。代码许可不等于所有原始页面的使用权已核实，本轮不分发、不声称跑过官方评分。

本轮优先使用明确标识的作者合成变体满足工程覆盖，不将其替换成公开 Benchmark 名字。

{rawlink}
'''}
    for name,body in documents.items():
        with (out/name).open('x',encoding='utf8') as f:f.write(body)
        target=ROOT/'docs'/name
        if target.exists():
            archived=out/('previous-'+name);archived.write_bytes(target.read_bytes())
        target.write_text(body,encoding='utf8')
    print(json.dumps({'report_directory':str(out),'selected_cases':len(summaries),'passed':findings['selected_passed'],'traces':trace_count,'spans':span_count,'trace_errors':len(trace_errors),'tests':tests,'preservation':preservation},ensure_ascii=False))
if __name__=='__main__':main()
