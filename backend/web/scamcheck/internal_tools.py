"""Case-scoped structured internal business tools, distinct from MCP tools."""
import re
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field
from django.db.models import Case, IntegerField, When
from web.models.scamcheck import Evidence, RiskReport
from .privacy import redact
from .network import domain_name
from . import rag


class ToolArgs(BaseModel):
    model_config=ConfigDict(extra='forbid')


class EmptyArgs(ToolArgs):pass
class SearchArgs(ToolArgs):
    query:str=Field(min_length=1,max_length=1000)
    top_k:int=Field(default=3,ge=1,le=5)
class EvidenceArgs(ToolArgs):
    evidence_ids:list[str]=Field(default_factory=list,max_length=30)


def current_text(case):
    # Active evidence plus the bounded recent user turns; corrected evidence stays in audit but inactive.
    return '\n'.join(e.content for e in case.evidence.filter(active=True).order_by('created_at')[:500])[:40000]


def extract_entities(case,args):
    # Tool-returned URLs cannot authorize new network targets.
    text='\n'.join(e.content for e in case.evidence.filter(active=True).exclude(evidence_type='mcp_observation')[:500])[:40000]
    urls=list(dict.fromkeys(re.findall(r'https?://[^\s<>"，。；）)]+',text)))[:15]
    domains=[]
    for url in urls:
        try:domains.append(domain_name(urlsplit(url).hostname or ''))
        except (ValueError,UnicodeError):pass
    return {'urls':urls,'domains':sorted(set(domains)),
            'phones':list(dict.fromkeys(re.findall(r'(?<!\d)1[3-9]\d{9}(?!\d)',text)))[:10],
            'emails':list(dict.fromkeys(re.findall(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}',text)))[:10],
            'amounts':list(dict.fromkeys(re.findall(r'\d+(?:\.\d+)?\s*(?:元|万元|RMB)',text)))[:20],
            'jobs':list(dict.fromkeys(re.findall(r'(?:岗位|职位)[：:\s]+([^\n，。；|]{2,40})',text)))[:10],
            'companies':list(dict.fromkeys(re.findall(r'[\u4e00-\u9fffA-Za-z]{2,30}(?:有限公司|集团|公司)',text)))[:10]}


def classify_scenario(case,args):
    text=current_text(case)
    rules={'recruitment':['招聘','入职','培训费','岗位'],'refund':['退款','退费','客服'],
           'loan':['贷款','借款'],'impersonation':['公安','警察','安全账户']}
    scores={k:sum(word in text for word in words) for k,words in rules.items()}
    best=max(scores,key=scores.get)
    return {'scenario':best if scores[best] else 'unknown','method':'keyword_clues','scores':scores}


def search_anti_fraud_knowledge(case,args):return rag.search(args.query,args.top_k)


def retrieve_case_memory(case,args):
    from web.views.friend.message.memory.retrieval import trim_tokens
    recent=list(case.messages.order_by('-id')[:10]);recent.reverse()
    return {'revision':case.revision,'case_state':case.state,
            'recent_messages':[{'role':m.role,'content':trim_tokens(m.content,350)} for m in recent],
            'active_evidence_count':case.evidence.filter(active=True).count(),
            'previous_report':case.reports.order_by('-created_at').values('risk_level','content').first()}


def record_evidence(case,args,*,priority_artifacts=()):
    # The model may select existing grounded evidence, but cannot mint a factual assertion.
    query=case.evidence.filter(active=True)
    if args.evidence_ids:query=query.filter(id__in=args.evidence_ids)
    if priority_artifacts:
        query = query.order_by(Case(When(artifact_id__in=priority_artifacts, then=0),
                                    default=1, output_field=IntegerField()), 'created_at', 'id')
    return {'evidence':[{'evidence_id':str(e.id),'content':e.content[:1200],'verification_status':e.verification_status,
                         'artifact_id':str(e.artifact_id) if e.artifact_id else None,'source_location':e.source_location,
                         'original_filename':e.artifact.original_filename if e.artifact_id else None,
                         'mime_type':e.artifact.mime_type if e.artifact_id else None,'extraction_method':e.extraction_method,
                         'confidence':e.confidence,'invocation_id':str(e.invocation_id) if e.invocation_id else None} for e in query.select_related('artifact')[:200]]}


def compare_evidence(case,args):
    chosen=record_evidence(case,args)['evidence']
    positive=[e['evidence_id'] for e in chosen if re.search(r'(先交|先付|缴纳|支付).{0,15}(培训费|保证金|押金)',e['content'])]
    negative=[e['evidence_id'] for e in chosen if re.search(r'(不收|无需|不用).{0,10}(培训费|保证金|押金)',e['content'])]
    conflicts=[{'type':'fee_statements_disagree','evidence_ids':positive+negative}] if positive and negative else []
    # Report discrepancies, not a verdict: separate companies may legitimately appear together.
    patterns={'company':r'[\u4e00-\u9fffA-Za-z]{2,30}(?:有限公司|集团|公司)',
              'phone':r'(?<!\d)1[3-9]\d{9}(?!\d)',
              'fee_amount':r'\d+(?:\.\d+)?\s*(?:万元|元|RMB)'}
    for field,pattern in patterns.items():
        values={}
        for e in chosen:
            if e.get('invocation_id'):continue
            if field=='fee_amount' and not re.search('培训费|保证金|押金|收费',e['content']):continue
            for value in re.findall(pattern,e['content']):values.setdefault(value,[]).append(e['evidence_id'])
        if len(values)>1:conflicts.append({'type':field+'_differs','values':values,
            'evidence_ids':list(dict.fromkeys(i for ids in values.values() for i in ids))})
    return {'possible_conflicts':conflicts,
            'status':'requires_context_review' if conflicts else 'no_explicit_conflict_found',
            'note':'不同材料主体、日期或引用语境可能不同，不自动选定一方为真。'}


def evaluate_risk_signals(case,args):
    signals=[]
    for e in case.evidence.filter(active=True).exclude(evidence_type='mcp_observation'):
        text=e.content
        for kind,pattern,description in [
            ('upfront_payment',r'(?:要求|需要|必须|先交|先付|缴纳|支付).{0,18}(?:培训费|保证金|押金|解冻费)','材料出现先付款、押金或培训收费要求，需核验收费主体及条件。'),
            ('credential_request',r'(?:提供|发送|告诉|索取|提交).{0,12}(?:验证码|银行卡密码|支付密码)','材料出现索取验证码或支付凭证的要求。'),
            ('safety_account',r'(?:转账|转入|汇款).{0,15}安全账户','材料出现向所谓安全账户转账的要求。')]:
            if re.search(pattern,text) and not re.search(r'(?:不要|禁止|切勿|不能).{0,10}'+pattern,text):
                signals.append({'signal_id':kind+':'+str(e.id),'category':kind,'severity':'high',
                                'description':description,'evidence_ids':[str(e.id)],'verification_status':'observed_in_material'})
    return {'risk_level':'high' if signals else 'unknown','signals':signals,
            'meaning':'风险提示不是诈骗定性；未命中规则不代表安全。'}


def build_evidence_graph(case,args):
    risk=evaluate_risk_signals(case,args)
    return {'nodes':[{'id':str(e.id),'kind':e.evidence_type,'verified':e.verification_status} for e in case.evidence.filter(active=True)[:100]],
            'edges':[{'from':eid,'to':s['signal_id'],'relation':'supports_risk_signal'} for s in risk['signals'] for eid in s['evidence_ids']]}


def summarize_investigation(case,args):
    risk=evaluate_risk_signals(case,args)
    return {'risk_level':risk['risk_level'],'signals':len(risk['signals']),
            'summary':f'调查已收集{case.evidence.filter(active=True).count()}条有效线索，当前发现{len(risk["signals"])}类风险提示；仍需独立核验主体与具体要求。',
            'unverified':['材料内容的真实性','对方与声称机构的关系','收费或凭证索取的实际上下文']}


def generate_risk_report(case,args):
    risk=evaluate_risk_signals(case,args)
    conflicts=compare_evidence(case,EvidenceArgs())
    evidence=record_evidence(case,EvidenceArgs())['evidence']
    # Every report reference is validated against this case, never an arbitrary model citation.
    valid={e['evidence_id'] for e in evidence}
    risk['signals']=[s for s in risk['signals'] if set(s['evidence_ids'])<=valid]
    risk['risk_level']='high' if risk['signals'] else 'unknown'
    report={**risk,'summary':summarize_investigation(case,args)['summary'],
            'confirmed_facts':[{'description':'系统已收到并提取此条材料；内容真实性未独立确认','evidence_id':e['evidence_id']} for e in evidence[:8]],
            'evidence':evidence,'contradictions':conflicts['possible_conflicts'],
            'unverified':['招聘或服务主体的真实身份','域名归属与声称机构的关系','材料是否完整、是否有更新版本'],
            'recommended_actions':['核实对方身份及原始发布渠道','在独立核实前暂停付款和提供敏感凭证','保留原始聊天、文件与相关记录'],
            'clarification_questions':['信息从哪里获得？','对方是否要求先付款或提供验证码？','能否补充原始链接、完整聊天或协议？']}
    return report


TOOLS={
    'extract_entities':(EmptyArgs,extract_entities,'从当前有效材料提取网址、金额、机构等线索'),
    'classify_scenario':(EmptyArgs,classify_scenario,'识别当前材料的业务场景线索'),
    'search_anti_fraud_knowledge':(SearchArgs,search_anti_fraud_knowledge,'检索有来源的防范知识'),
    'retrieve_case_memory':(EmptyArgs,retrieve_case_memory,'读取本调查的近期对话与长期调查状态'),
    'record_evidence':(EvidenceArgs,record_evidence,'选择已有证据并返回定位，不创造事实'),
    'compare_evidence':(EvidenceArgs,compare_evidence,'检查当前材料中的明确冲突'),
    'evaluate_risk_signals':(EmptyArgs,evaluate_risk_signals,'用确定性规则检查有证据的风险要求'),
    'build_evidence_graph':(EmptyArgs,build_evidence_graph,'建立材料与风险信号的引用关系'),
    'summarize_investigation':(EmptyArgs,summarize_investigation,'形成当前调查的结构化摘要'),
    'generate_risk_report':(EmptyArgs,generate_risk_report,'生成引用可定位、区分未知的风险报告'),
}


def execute(case,name,arguments):
    if name not in TOOLS:raise ValueError('未注册的内部工具')
    schema,fn,_=TOOLS[name]
    return fn(case,schema.model_validate(arguments))


def schemas():
    return [{'name':name,'description':description,'input_schema':schema.model_json_schema()} for name,(schema,fn,description) in TOOLS.items()]
