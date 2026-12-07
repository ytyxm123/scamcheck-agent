"""Source-linked authored paraphrases and explicitly pending human judgments."""
from pathlib import Path
import json,hashlib,requests
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'benchmarks/datasets/rag/v1';out.mkdir(parents=True,exist_ok=True)
def dump(name,data):
    with (out/name).open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
sources=[('recruit','https://chinajob.mohrss.gov.cn/h5/c/2023-06-12/380039.shtml','三部门发布求职招聘十个典型陷阱防范提示','2023-06-12'),
    ('types','https://ynca.miit.gov.cn/xwdt/bsyw/art/2023/art_bdda70df49444be4a8dc492c96f59d2d.html','公安部公布十大高发电信网络诈骗类型','2023-06-16'),
    ('keywords','https://legalinfo.moj.gov.cn/zhfxfzzx/fzzxyw/202506/t20250620_521303.html','公安机关发布20个防诈关键词','2025-06-20')]
source_records=[]
private=ROOT/'.run/phase8/official_sources';private.mkdir(parents=True,exist_ok=True)
for sid,url,title,date in sources:
    try:
        response=requests.get(url,timeout=25);(private/(sid+'.html')).write_bytes(response.content)
        source_records.append({'source_id':sid,'url':url,'title':title,'published_at':date,'http_status':response.status_code,'sha256':hashlib.sha256(response.content).hexdigest()})
    except Exception as e:source_records.append({'source_id':sid,'url':url,'error':type(e).__name__})
dump('sources.json',source_records)
specs=[('recruitment','recruit','招聘收费','核对招聘单位、培训机构及收费接收方。把先交培训费、押金才安排工作作为需核验线索，保留协议和聊天，不凭企业证照确认岗位真实。','招聘方要求先交培训费才能安排面试，我应核实什么？','development'),
 ('brushing','types','兼职刷单','刷单返利常先给予小额回报，再要求垫付更大金额。不要把初次返款视为后续安全依据，核验任务和资金去向。','兼职点赞已经返了十元，现在要求垫付大额订单，怎么看？','development'),
 ('customer_service','keywords','冒充客服','核实来电客服身份，警惕以取消百万保障等理由要求屏幕共享、提供验证码或转账。通过独立官方渠道确认。','客服说百万保障会自动扣费，让我共享屏幕取消，怎么核验？','validation'),
 ('refund','types','退款理赔','电商物流退款需核实订单和官方客服渠道。不要按陌生指引下载软件、提供验证码或为理赔先支付费用。','快递丢了，对方发理赔链接要求验证码，应该检查什么？','validation'),
 ('loan','types','网络贷款','贷款下款前要求保证金、手续费或刷流水值得警惕，核实贷款主体和合同，不为解冻额度向陌生账户转钱。','贷款额度冻结，对方让我先交解冻保证金，怎么办？','test'),
 ('police','keywords','冒充公检法','自称公检法并要求将钱转入安全账户或提供账号密码的说法需要独立核实。保留材料，不按来电要求转账。','有人自称公安说我涉案，要求把钱转到安全账户，怎么核实？','test'),
 ('phishing','types','钓鱼链接','不要仅因页面像官网就输入凭证。独立核对链接域名、发布来源及索取信息，DNS与证书正常不能证明业务可信。','短信链接长得像银行官网，要填账号和验证码，怎样判断？','test'),
 ('investment','types','虚假投资','警惕保证收益和陌生平台投资宣传，核实机构资质及资金流向，不把少量提现成功当作平台安全证明。','投资群推荐保本高收益平台，能提现小额就可信吗？','test')]
docs=[];queries=[];annotations=[]
for index,(scenario,sid,title,content,query,split) in enumerate(specs,1):
    source=next(s for s in sources if s[0]==sid);did='sc-'+scenario;qid=f'Q{index:02d}'
    docs.append({'document_id':did,'title':title,'source_name':source[2],'source_url':source[1],'published_at':source[3],
        'collected_at':datetime.now(timezone.utc).isoformat(),'license':'AI-authored short paraphrase, not official verbatim text; underlying source rights retained',
        'content_origin':'ai_authored_paraphrase_pending_human_source_review','category':scenario,'content':content,
        'content_hash':hashlib.sha256(content.encode()).hexdigest(),'source_group':sid})
    queries.append({'query_id':qid,'query_text':query,'scenario':scenario,'source_reference':source[1],'expected_information':title+'相关核验步骤与边界',
        'split':split,'group_id':scenario,'query_origin':'author-designed based on cited risk pattern'})
for q in queries:
    for d in docs:annotations.append({'query_id':q['query_id'],'document_id':d['document_id'],'relevance_grade':None,'supporting_passage':None,
        'annotation_reason':None,'annotator':None,'annotator_type':None,'review_status':'pending'})
dump('corpus.json',docs);dump('queries.json',queries);dump('annotations.pending.json',annotations)
manifest={'version':'rag-pilot-v1','input_frozen':True,'gold_frozen':False,'human_confirmed_queries':0,'queries':len(queries),'documents':len(docs),
    'split_policy':'scenario groups isolated; source articles intentionally shared across splits, disclosed source/template overlap; no claim of source-independent generalization',
    'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}}
dump('manifest.json',manifest)
lines=['# RAG 小规模试标（尚未人工确认）','请逐 Query 阅读全部8篇候选摘要，填写0/1/2等级、支持原文及理由。AI撰写摘要不是官方原文，先核对出处。','确认后另存 annotations.reviewed.json，不修改冻结 pending 文件。','']
for q in queries:
    lines+=['## '+q['query_id']+' '+q['query_text'],'用途：'+q['split'],'']
    for d in docs:lines+=['- '+d['document_id']+'：'+d['content'],'  等级：__；支持段落：__；理由：__；标注人：__']
(out/'REVIEW_FORM.md').write_text('\n'.join(lines),encoding='utf8')
print('8 source-linked paraphrases, 8 queries, 64 pending pairs; human labels=0')
if __name__=='__main__':pass
