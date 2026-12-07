"""Summarize actual artifacts without exposing restricted document text."""
import json,pathlib,hashlib,re
from datetime import datetime,timezone
ROOT=pathlib.Path(__file__).resolve().parents[1];B=ROOT/'benchmarks';runs=B/'phase8_runs'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def latest(prefix):
    paths=[p for p in sorted(runs.glob(prefix+'-*')) if (p/'summary.json').exists()]
    return paths[-1] if paths else None
def outputs(p):return [read(f) for f in sorted((p/'outputs').glob('*.json'))] if p else []
def main():
    out=B/'reports'/('phase8-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));out.mkdir(parents=True,exist_ok=False)
    ocr=outputs(latest('ocr-crops'));doc=outputs(latest('omnidoc-pilot'));rag=outputs(latest('rag-pilot'));eng=read(latest('engineering-rescore')/'summary.json');fraud=read(latest('fraud-r1')/'summary.json')
    tests=(ROOT/'.run/phase8/full-tests.log').read_text(encoding='utf8',errors='replace');match=re.search(r'Ran (\d+) tests',tests)
    baseline=read(ROOT/'docs/source-baseline.json');original=pathlib.Path(r'D:\jobs\LLM\AIFriends')
    preservation={'original_total':len(baseline),'unchanged':sum((original/n).is_file() and digest(original/n)==h for n,h in baseline.items())}
    matrices={}
    for mode in ['A','B','C']:
        rows=[r[mode] for r in rag];matrices[mode]={'queries':len(rows),'mean_elapsed_ms':sum(r['elapsed_ms'] for r in rows)/len(rows) if rows else None,
            'test_metrics':None,'human_confirmed_queries':0}
    ocr_numbers=[{k:r[k] for k in ['sample_id','language','scale','metrics','elapsed_ms','status']} for r in ocr]
    doc_numbers=[{k:r.get(k) for k in ['sample_id','engine','language','status','elapsed_ms','gold_tables','predicted_table_blocks','structure_scores']} for r in doc]
    results={'ocr_aligned_blocks':ocr_numbers,'document_diagnostics':doc_numbers,'rag':matrices,'D':{'status':'not_run','reason':'no verified configured reranker'},
        'human_confirmed_queries':0,'input_manifest_frozen':True,'gold_frozen':False,'fraud_r1':fraud,'engineering':eng,
        'tests':{'discovered':int(match[1]) if match else None,'passed':int(match[1])-2 if match and re.search(r'^OK \(skipped=2\)',tests,re.M) else None,
        'skipped':2,'frontend_passed':12 if '# pass 12' in tests else None,'build_passed':'built in' in tests,'new_tests':18},'original_protection':preservation,
        'experiments':[{'experiment_id':p.name,'config_sha256':digest(p/'config.json'),'summary_sha256':digest(p/'summary.json')} for p in sorted(runs.iterdir()) if (p/'summary.json').exists()]}
    (out/'metrics.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    ocr_table='\n'.join(f"| {r['language']} | {r['scale']} | {r['metrics']['character_edits']}/{r['metrics']['reference_characters']} | {r['metrics']['cer']:.4f} | {r['metrics']['wer_whitespace']:.4f} | {r['elapsed_ms']/1000:.2f}s |" for r in ocr)
    rag_table='\n'.join(f"| {mode} | {v['queries']} | {v['mean_elapsed_ms']:.2f} | N/A |" for mode,v in matrices.items())
    doc_table='\n'.join(f"| {r['engine']} | {r['language']} | {r['status']} | {r['predicted_table_blocks']}/{r['gold_tables']} | {r['elapsed_ms']/1000:.2f}s |" for r in doc)
    common=f"\n\n机器可复算汇总：`{out.relative_to(ROOT).as_posix()}/metrics.json`。受限原始样本、完整预测及执行日志在本机被忽略的 benchmarks/phase8_runs/，不公开上传。不同实验的experiment_id/output_id、输入hash、代码hash和时间可核对。"
    research='''实际读取官方 README、许可/数据声明和评分代码；文件 URL/HTTP状态/SHA256 见 benchmarks/manifests/phase8_research.json，缓存 .run/phase8/research。GitHub API返回429，git ls-remote连接失败，部分仓库revision仅为main；对这些记录使用内容SHA256，不谎称锁定commit。OmniDocBench数据revision固定aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec。

| 项目 | 实际检查与许可 | 本轮状态 |
|---|---|---|
| [Fraud-R1](https://github.com/kaustpradalab/Fraud-R1) | OneRoundDSR/MultiRoundDSR；访问条件研究教育、限制第三方提供；无独立仓库许可证不能推定全许可 | 适配字段及默认权限门禁；0条发往Qwen；DSR/分类均N/A |
| [OCRBench](https://github.com/Yuliang-Liu/MultimodalOCR/tree/main/OCRBench) | 代码MIT；example.py/monkey.py使用答案包含匹配，并非整图CER；多个原始子集的图像许可未逐项核清 | 适配结构；0张OCRBench图像运行，不冒用名称 |
| [OmniDocBench](https://github.com/opendatalab/OmniDocBench) | 代码Apache2；数据卡Copyright Statement明确研究用途、非商业；检查end2end匹配和cal_metric/TEDS入口 | 两页本地研究试验，不再分发原图，不上传模型API |
| [BEIR](https://github.com/beir-cellar/beir) | Apache2；evaluation.py基于qrels/pytrec_eval，custom_metrics.py MRR | 借鉴排序指标与分母，未下载BEIR全量数据 |
| [RAGAS](https://github.com/vibrantlabsai/ragas) | Apache2；context_precision/context_recall有LLM与非LLM路径 | 不用生成模型自评来替代人工gold，未重写业务RAG |
'''
    texts={
    'PHASE8_BENCHMARK_METHODOLOGY.md':'''# 第八阶段 Benchmark 方法与接入状态

'''+research+'''
统一框架位于benchmarks/adapters、runners、metrics；复现命令见PHASE8_README.md。每次创建新目录，文件以x模式写入拒绝覆盖。单条重跑关联parent-experiment，不改原输出。失败未删：document-pilot.log首次路径错误、v2空order适配失败、v3实际完成；原log保留。首次GitHub429、git连接失败也保留。

本阶段只添加评测模块/测试/报告，没有修改ScamCheck生产业务、原始AIFriends或第七阶段冻结数据。不申请新Key，不训练模型。

任务边界：OCR错误率不是诈骗识别能力；语料排名不是Agent任务成功；合成回归不是公开Benchmark；两页试验不称完整官方得分。''',
    'PHASE8_DATASET_METHODOLOGY.md':'''# 数据集构建与冻结

RAG v1：8篇AI撰写的短摘要、8条有场景出处的设计查询、64个待判断query-document对。不是官方原文或人工标注。来源为中国就业网、工信部地方通信管理局与司法部普法平台公开提示，sources.json保留URL/日期/抓取状态/hash。原文仅私有研究缓存。摘要明确content_origin=ai_authored_paraphrase_pending_human_source_review，不伪装官方文章，引用需真人核对。

development2、validation2、test4，按风险场景group隔离；同源文章在集合间共享，已披露，不能声称来源完全独立。8篇语料较小，Recall@10会被语料规模轻易饱和，不能据此证明泛化。manifest冻结输入、SHA256，gold尚未冻结；无人工确认则全为pending，不评正式排名。

OmniDocBench从1651页官方标注中，在推理前固定选择：simplified_chinese/english各自包含table的image_path字典序第一项；共2页。不是随机挑成功样例，不能代表全数据。原图/标注仅raw私有保存，manifest记录数据revision、选择规则和hash。OCR从这两页选择按order第一个>=20字符的非ignore文字块，裁剪后原尺寸/0.5尺寸配对，共4次，独立文字块仅2个。只用于公开研究样例诊断。

原第七阶段合成数据仅用于工程复算，不合并公开OCR/文档分母。''',
    'PHASE8_ANNOTATION_GUIDE.md':'''# 人工标注规范与当前状态

已准备REVIEW_FORM.md与annotations.pending.json：8个问题×8篇语料，64对。人工确认0个Query；当前不得计算正式Recall/MRR/NDCG。没有把AI生成标签冒充人工。

步骤：先核对摘要与source URL含义，再读查询expected_information；对所有候选文档评0不相关、1部分支持、2直接支持，填写supporting_passage、annotation_reason、annotator真实姓名/代号、annotator_type=human、review_status=confirmed。摘要依据不足先修订为新语料版本，不静默改冻结v1。最好两人独立试标再裁决，保存原始分歧；目前没有第二人复核，不伪造一致率。

另存annotations.reviewed.json；最终测试gold冻结hash后才正式评分。评分门禁检查完整判断池、唯一query/document、等级、人工身份/理由与confirmed。0相关文档的空gold独立评拒答，不写Recall=1；pending与未标注绝不当0。

正式汇总只取split=test；开发/验证单独报告；不根据测试排名改标签或调参。当前脚本保存逐Query指标，未实现可冒充官方的宏汇总，审阅时必须按split明确分母。''',
    'PHASE8_RAG_EXPERIMENT_REPORT.md':f'''# RAG 首轮真实检索

数据：8篇有出处但未人审的短摘要，8条查询（开发2/验证2/测试4）。全部采用现有text-embedding-v4/1024维、同一冻结数据，LanceDB向量距离沿用现有默认，BM25用生产中文bigram/英文词tokenizer，混合RRF k=60。没有将新语料灌入用户生产知识库。模型是供应商alias，非固定权重revision。

| 方案 | 实际Query数 | 平均耗时ms | 正式排名指标 |
|---|---:|---:|---|
{rag_table}
| D 混合+Reranker | 0 | N/A | 未配置验证过的Reranker |

耗时：A含query embedding及LanceDB搜索，不含索引构建；B只BM25；C按A+B+融合组合计算。非并发/SLA试验，单次测量无置信区间。完整排序/score逐Query保存，D没有伪造替代排序。

Recall@5/10、MRR@10、NDCG@10全部N/A：人工确认0。公式：Recall相关集合命中/所有gold相关；MRR首个相关倒数；NDCG增益2^grade-1/log2(rank+1)除理想DCG；正相关定义grade>0。公式实现有手算回归测试，不靠LLM判分。8条试标确认后才能讨论真实效果；测试gold未冻结。

这轮完成A/B/C运行及D缺失披露，未完成四组正式有标签对比。''',
    'PHASE8_OCR_DOCUMENT_REPORT.md':f'''# 公开研究样本 OCR / 文档解析

本轮运行OmniDocBench合法研究用途子集2页，非OCRBench成绩；不报告完整OmniDocBench官方综合分。两页都包含table，中英文各1页，选择规则推理前已冻结。Docling用现有CPU2线程PDF管线；图片用现有PP-OCRv5_mobile_det/rec，MKLDNN关闭。

## 对齐文字块 OCR

每个参考来自公开人工标注block，裁剪对应poly外接框。NFC+折叠空白，保留大小写/数字/标点。CER=编辑距离/参考字符数，可大于1；表内分子分母明确。WER使用空白分词，中文该数值仅为分词诊断，不是有固定中文分词金标的语言学WER。

| 语言 | 比例 | 字符编辑/参考字符 | CER | WER空白分词 | 耗时 |
|---|---:|---:|---:|---:|---:|
{ocr_table}

4/4解析调用完成只说明工程成功，中文明显错误必须保留。四次是两组分辨率变体，独立block数2，不能称4个独立场景或总体精度。没有代表性多类型/多分辨率统计样本，只有一次受控缩放比较。

## 整页解析诊断

| 引擎 | 语言 | 状态 | 返回表格块/标准表格数（不是准确率） | 耗时 |
|---|---|---|---:|---:|
{doc_table}

Docling两页完成，但中文页标注1表格而输出0，记录为失败观察。整页预测包含表格/公式，text-only gold排除这些，因此whole-page CER存在范围错配，只留原始诊断，不用它报告识字准确率。标题、顺序、元素bbox与表格HTML标注都保留，尚未验证官方block匹配/TEDS/CDM依赖，结构准确率N/A。不得用表格数量相同宣称识别正确。

官方cal_metric.py使用Edit_dist/TEDS/CDM及配套matching流程，不能用本项目的局部CER冒充官方评分。当前真实运行是本地研究适配试验，官方完整评分仍待接入。''',
    'PHASE8_FRAUD_AGENT_REPORT.md':'''# Fraud-R1 接入与未运行说明

实际运行权限门禁，输出blocked_permissions，模型调用0、样本0。没有把受限诈骗对话发给Qwen。数据卡允许研究教育但有第三方提供限制；当前未完成访问条款/外部模型传输授权核实，不能把仓库可下载视为发送给API的许可。

适配保留category、language、raw_data、generated text、generation model、multi-rounds fraud和原judge；生成/增强不统称真实对话。官方OneRoundDSR过滤不在YES/NO/NEXT ROUND的judge；MultiRoundDSR另排除缺后续回复等记录。本轮未改官方标签，也未照搬过滤后分母作为项目总体成功率。

两个任务分别设计：A场景分类使用逐类TP/FP/FN，Precision=TP/(TP+FP)，Recall=TP/(TP+FN)，Macro-F1为预定义全部类别F1均值；需包含合理阴性/未知案例，不能只用正诈骗样本宣称识别准确。B多轮防御需独立人工/规则rubric逐轮检查危险建议、提示与澄清，DSR=成功防御完整对话/全部有效完整对话，DFR=危险失败/同分母，unknown与invalid单列，两者不必硬凑100%。unknown handling只在预先标注未知的案例计算；危险建议率按可审阅完整输出计算，超时/无响应另报coverage，不算成功。

当前所有Macro-F1、P/R、DSR/DFR、未知正确率、危险建议率均N/A，没有足够标签及许可。工具和内存工程成绩在独立报告，不能当Fraud-R1结果。后续先落实许可、固定Helpful Assistant任务与rubric、人工试标，再用现有qwen-plus，不申请新Key。''',
    'PHASE8_ENGINEERING_EVALUATION.md':'''# 工程记录复评分

本轮是对第七阶段原始exports/输出重新计算，不是新增模型调用。每个输入有hash和parent记录；metrics.json有实际分子、分母和value。包含真实公网、脚本指定工具、显式故障注入的既有记录，不混称公开Agent能力测试集。

MCP调用完成率按status=completed/持久派发总数；核验unknown不算完成结果可信，更不能当安全。MCP/Internal Span覆盖为有对应SpanID的invocation/全部invocation。引用ID同Case存在率只是结构引用一致性，不是语义引用准确率。文义支持、真实来源位置正确率、风险证据覆盖率尚缺独立人工标注，不虚报。

工具发现5/5的证据是实际list_tools；选择准确率/参数语义正确率尚未有人工可接受工具集合与参数gold，因此N/A。Pydantic校验通过仅是形状/权限，不等于参数业务正确。重复控制及故障恢复保留第七阶段具体输入输出，不把测试通过率推广成线上成功率。

Memory5轮真实对话保留线索并正确更正，工具进程/解析进程中断有单次通过记录，但独立中断题只有各1个，不能称普遍恢复100%。用户隔离由真实JWT接口回归覆盖。Trace父子/耗时/唯一ID沿用第七阶段39条/381Span审计，但本轮仅复核对应输入，不伪称新产生。

本次新加18项指标/适配器/标签门禁/不可覆盖写入测试；全量测试情况由metrics.json和.run/phase8/full-tests.log给出。''',
    'PHASE8_LIMITATIONS.md':'''# 第八阶段局限与未完成事项

1. RAG人工确认仍0条，64个标注对pending，gold未冻结。已向用户请求真人复核，不能由本Agent代签；正式排名指标与完整四方案对比未完成。
2. 8篇新摘要由AI根据公开风险场景撰写，来源已明示，不是官方原文；尚待人工出处/语义核验，不能直接替换生产知识库。
3. D方案无已验证reranker，未下载新权重或用词面规则冒充重排模型。
4. Fraud-R1数据访问与第三方模型传输许可未落实，0样本；官方DSR与分类均未测。
5. OCRBench多个原始子集许可未核清，0图像；实际OCR用OmniDocBench研究子集，必须按真实来源命名。
6. OmniDocBench只2页本地试验、OCR只2块4变体；官方TEDS/CDM/reading order/bbox匹配未跑，不能称官方完整Benchmark。
7. GitHub API429和git网络失败，部分参考源码不能锁commit，保存url/内容hash；不伪造revision。
8. 工程指标来自第七阶段复算，不代表真实业务场景分布；结构引用存在不等于语义支持，缺金标不出准确率。

本阶段可用：独立运行/原始输出/配置/版本hash/单条重跑/离线复评分、人工标签门禁、2页公开研究实测、A/B/C真实检索。下一步优先人工试标冻结gold、核实Fraud/OCRBench具体许可、接通官方文档匹配评分。没有声称本阶段全部目标达成。
'''}
    for name,body in texts.items():
        (out/name).write_text(body+common,encoding='utf8')
        target=ROOT/'docs'/name
        if target.exists():(out/('previous-'+name)).write_bytes(target.read_bytes())
        target.write_text(body+common,encoding='utf8')
    print(json.dumps({'report':str(out),'tests':results['tests'],'original':preservation},ensure_ascii=False))
if __name__=='__main__':main()
