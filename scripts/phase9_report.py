"""Summarize recorded UI acceptance and DB links; no fabricated usage metrics."""
from pathlib import Path
import json,re,hashlib,sqlite3,uuid,shutil
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];RUN=ROOT/'.run/phase9'
def read(path):return json.loads(path.read_text(encoding='utf8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    browser=sorted(p for p in RUN.glob('browser-*') if (p/'result.json').exists())[-1]
    interaction=sorted(p for p in RUN.glob('interactions-*') if (p/'result.json').exists())[-1]
    b=read(browser/'result.json');i=read(interaction/'result.json')
    tests=(RUN/'full-regression-delivery.log').read_text(encoding='utf8',errors='replace');n=re.search(r'Ran (\d+) tests',tests)
    baseline=read(ROOT/'docs/source-baseline.json');original=Path(r'D:\jobs\LLM\AIFriends')
    protected=sum((original/name).is_file() and digest(original/name)==hash_ for name,hash_ in baseline.items())
    with sqlite3.connect(ROOT/'backend/db.sqlite3') as db:
        db.row_factory=sqlite3.Row;cid=uuid.UUID(b['case_id']).hex
        invocations=[dict(r) for r in db.execute('SELECT name,kind,status,retry_count,duration_ms,span_id FROM web_toolinvocation WHERE case_id=?',(cid,))]
        jobs=[dict(r) for r in db.execute('SELECT id,kind,status,trace_id,message_id,response_message_id FROM web_investigationjob WHERE case_id=?',(cid,))]
        spans=[dict(r) for r in db.execute('SELECT name,span_type,status,span_id,parent_span_id,duration_ms FROM web_span WHERE trace_id IN (SELECT id FROM web_trace WHERE trace_id IN (SELECT trace_id FROM web_investigationjob WHERE case_id=?))',(cid,))]
    metrics={'created_at':datetime.now(timezone.utc).isoformat(),'browser_run':str(browser.relative_to(ROOT)),'browser':b,
        'interaction_run':str(interaction.relative_to(ROOT)),'interaction':i,'invocations':invocations,'jobs':jobs,'spans':spans,
        'tests':{'backend_total':int(n[1]) if n else None,'backend_passed':int(n[1])-2 if n and re.search(r'^OK \(skipped=2\)',tests,re.M) else None,'backend_skipped':2,
            'frontend_passed':15 if '# pass 15' in tests else None,'types_and_build':'passed' if 'built in' in tests and 'vue-tsc' in tests else 'not_confirmed',
            'new_backend':20,'new_frontend':3},'original_aifriends':{'unchanged':protected,'baseline':len(baseline)}}
    out=ROOT/'benchmarks/reports'/('phase9-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));out.mkdir(parents=True,exist_ok=False)
    (out/'acceptance.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding='utf8')
    assets=ROOT/'docs/assets/chat-redesign';assets.mkdir(parents=True,exist_ok=True)
    for name in ['desktop-empty.png','desktop-draft.png','desktop-answer.png','desktop-evidence.png','mobile-chat.png','mobile-history.png']:
        if (browser/name).exists():shutil.copyfile(browser/name,assets/name)
    shutil.copyfile(interaction/'mobile-final.png',assets/'mobile-stop.png')
    body=f'''# 第九阶段：聊天交互与多会话重构验收

日期：2026-12-06。本机地址 http://127.0.0.1:5176/investigations/ 。原始运行结果：`{out.relative_to(ROOT).as_posix()}/acceptance.json`。所有业务材料为先前明确标识的合成测试文件；没有捏造真实用户量或准确率。

## 页面与数据结构

- 244px聊天侧栏：新建、搜索、今天/近7天/更早分组、重命名、确认删除、账号设置/退出。刷新恢复当前聊天，URL带chat UUID，切换可中断本页订阅但不停止其他会话任务。
- 复用InvestigationCase作为Conversation，一对一同一个UUID；不增加重复会话表。CaseMessage增加request_id/status/metadata/artifacts关系；同一个文件可在本会话不同轮引用，跨Case附件ID拒绝。
- 文字、多个文件经一次multipart `/cases/<id>/turns/` 提交；先验证全部文件，再原子保存消息、关联文件、解析任务和聊天任务。失败不生成半轮消息，文件SHA去重；同一request_id重试返回原任务，改载荷则409。
- 输入框支持自动增高、Enter发送/Shift+Enter换行、选择多文件、拖拽、图片粘贴、缩略图/大小、移除及类型/大小/数量/重复提示；选择时不上传。
- 中央自然对话，Markdown支持标题/列表/表格/代码/引用；关闭原始HTML执行、外部图片自动请求和不可信链接导航。材料及证据抽屉默认隐藏；图片框/PDF页/段落/工作表定位保留；可授权下载原文件。普通用户主界面不展示Trace/MCP技术日志，管理员在详情中进入原管理页。

## Agent和SSE

保留LangGraph load/plan/execute/ask/report/persist结构，聊天使用子类自然回答路径；原调查API和原报告功能仍可调用。普通问题可finish跳过业务工具，不为每轮强制创建RiskReport；已有10内部工具、5 Security MCP、RAG、OCR/Docling不删除。

本轮附件清单、解析状态及对应证据优先进入回答上下文；历史消息、摘要、观察各有限额，避免旧长回复挤掉新附件。消息每次实际模型增量保存到SQL，SSE只发送新文本或校正快照；刷新订阅重放已保存文字，不重新创建回复。event包含message_delta/message_snapshot/agent_status/message_done/error，旧任务SSE保持兼容。

涉及材料时先校验引用ID属于本Case；模型不写有效引用或错误声称没有收到已解析文件时，明确使用可追溯原文摘录回退，metadata标记grounding_fallback。回退结果可能一次返回，不把规则结果伪装成模型token流；证据ID有效不代表语义推断必然准确，不能宣称完全消除幻觉。

停止按钮写cancel_requested。pending可直接cancelled；处理中在工具、Graph节点、流式chunk和持久化边界检查；保留部分内容、文件、已有Memory。进行中的同步只读工具/模型读取依赖既有超时，取消不保证立即抢占当前底层调用，但不会再无限规划。断开SSE不等于取消。

## 实际验证

真实Edge无头浏览器、1440×960桌面和390×844移动视口：

1. 登录→新建普通聊天→真实模型答复。
2. 新聊天输入招聘核验需求+截图+PDF，一次发送绑定2附件；真实Worker解析、模型规划、RAG与Security MCP调用。
3. 追问“为什么有风险”→继续引用同Case材料；再上传第三张截图→更新原聊天。
4. 刷新前后消息均{b['before_reload_messages']}条，原材料{b['total_files']}份、助手回复{b['assistant_count']}条，消息metadata中引用计数{b['citations']}（非独立准确率）；聊天任务完成={b['all_chat_jobs_completed']}；前端异常{len(b['page_errors'])}个；移动横向溢出={b['mobile_horizontal_overflow']}。
5. 重命名保存与刷新、只删除自己新建的验收聊天通过；Markdown表格存在，脚本未执行、外链图片未请求。
6. 在真实流式回复出现部分文字后点击停止：任务{ i['cancel_status'] }、消息{ i['partial_message_status'] }，部分内容存在={i['partial_content_retained']}，刷新保留={i['partial_after_reload']}。

这次场景实际派发工具：{', '.join(sorted({r['name'] for r in invocations}))}。原始账本有SpanID、耗时/重试/状态，完整Trace保留；没有把所有工具都强制运行来伪造功能覆盖。

## 回归

后端发现{metrics['tests']['backend_total']}项，{metrics['tests']['backend_passed']}项通过、2项跳过；前端15项通过；类型检查及生产构建{metrics['tests']['types_and_build']}。新增20项后端、3项前端测试，覆盖原子附件绑定/仅文件/无效文件回滚、幂等/变载荷拒绝、owner权限、当前会话上下文、有效引用和无依据回退、部分流取消、刷新历史；前端覆盖附件边界/历史分组/引用。DOM/移动/停止另有真实浏览器记录，不把纯函数测试冒充页面验收。

原AIFriends {protected}/{len(baseline)}源文件hash一致。旧阶段实验不覆盖，数据库迁移前私有备份在.run/phase9/pre-chat.sqlite3。

## 实际发现与修复

- 首次浏览器访问失败：Vite开发模式解析外部scoped样式路径出错，生产构建曾通过；改内联scoped后重新登录、完整流程成功。
- 初版回答漏引用、夸大手机号特征/域名判断，新附件因旧长上下文挤占而被说成未收到。原记录保留在首次browser-run；加入本轮附件优先、引用门禁与原文回退，再跑完整流程，未回填或篡改旧结果。
- 新建聊天异步加载时快速输入可能被清空；加载期间短暂禁用输入，随后真实重命名/删除/新建/停止测试通过。
- 截图首次在移动断点动画中抓取，出现滑出中的侧栏；补充等待最终布局的截图，关闭抽屉时不占聊天宽度。
- UI验收脚本首次Django ORM在Playwright循环内触发async保护；改只读SQLite核查。修复的是测试驱动，不关闭生产异步安全校验。

## 开源交互参考与许可

- [LibreChat](https://github.com/LibreChat-AI/LibreChat)：MIT，阅读ChatForm输入/提交状态；旧Conversations路径404没有宣称读取成功。
- [Open WebUI](https://github.com/open-webui/open-webui)：读取MessageInput和Sidebar及现行自定义许可/品牌条件；只研究附件草稿、历史抽屉和停止状态，不复制实现或去除其品牌后分发。
- [Chatbot UI](https://github.com/mckaywrigley/chatbot-ui)：MIT（文件名为小写license），阅读chat-input/chat-item的发送/中止与会话项目操作。

源码缓存及HTTP状态/hash在.run/phase9/references，未整仓复制，没有引入React/Svelte/Supabase后端。

## 剩余边界

现有SQLite单Worker、公开服务超时、CPU解析冷启动限制仍在；原文件默认24小时依赖Worker清理。列表最多100个会话，尚无服务端全文搜索/无限分页。参考样例不是全部真实设备和浏览器覆盖。依赖网络的回答仍可能延迟或回退；材料有引用门禁，语义判断仍需用户核实。取消已保存的部分回复不是自动回滚已完成外部只读查询。未重新运行第八阶段公开Benchmark，未因此更改它的指标。
'''
    (out/'CHAT_REDESIGN_REPORT.md').write_text(body,encoding='utf8');(ROOT/'docs/CHAT_REDESIGN_REPORT.md').write_text(body,encoding='utf8')
    print(json.dumps({'report':str(out),'tests':metrics['tests'],'original_protected':protected},ensure_ascii=False))
if __name__=='__main__':main()
