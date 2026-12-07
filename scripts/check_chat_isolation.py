"""Headless real-Vue race checks with synthetic, intercepted chat API responses.

Uses the private local demo login; never reads or edits the user's chat records.
The browser runs the actual app, while all ScamCheck requests use this fixture.
No model calls, OCR calls or production data writes are made by this script.
"""
import asyncio
import base64
import copy
import json
from pathlib import Path
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
A = 'aaaaaaaa-1111-4111-8111-111111111111'
B = 'bbbbbbbb-2222-4222-8222-222222222222'
C = 'cccccccc-3333-4333-8333-333333333333'
JA = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
JC = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'
AA = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd'
OUT = ROOT / '.run/isolation-audit' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')


def message(mid, role, text):
    return dict(id=mid, role=role, content=text, created_at='2026-12-06T08:00:00Z',
                status='completed', metadata={}, artifact_ids=[])


def conversation(cid, title, text):
    return dict(case_id=cid, title=title, revision=1, state={},
                messages=[message(1 if cid == A else 2, 'user', text)] if text else [],
                artifacts=[], evidence=[], reports=[], jobs=[])


async def main():
    OUT.mkdir(parents=True, exist_ok=False)
    cases = {A: conversation(A, '隔离测试 A', 'A_ONLY：甲喜欢排球'),
             B: conversation(B, '隔离测试 B', 'B_ONLY：乙喜欢游泳')}
    cases[A]['artifacts'] = [dict(artifact_id=AA, artifact_type='image', original_filename='A_ONLY.png',
        extraction_status='completed', original_available=True, structured_content={},
        segments=[dict(segment_id='s-a', text='A_ONLY 附件内容', paragraph_index=0, location={})])]
    case_requests = []
    slow_detail = False
    slow_preview = False
    stream_a = False
    checks = {}
    credentials = dict(re.findall(r'^(Username|Password):\s*(.+)$',
        (ROOT / '.run/demo-credentials.txt').read_text(encoding='utf-8-sig'), re.M))
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', headless=True)
        page = await browser.new_page(viewport={'width':1280, 'height':900})
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))

        async def api(route):
            nonlocal slow_detail, stream_a
            path = urlparse(route.request.url).path
            if path == '/api/scamcheck/cases/':
                if route.request.method == 'POST':
                    cases[C] = conversation(C, '新聊天', '')
                    return await route.fulfill(json=cases[C], status=201)
                return await route.fulfill(json=[dict(id=k,title=v['title'],updated_at='2026-12-06T08:00:00Z') for k,v in cases.items()])
            m = re.fullmatch(r'/api/scamcheck/cases/([^/]+)/',path)
            if m:
                cid = m[1]
                data = copy.deepcopy(cases[cid])
                case_requests.append(cid)
                if cid == A and slow_detail:
                    slow_detail = False
                    await asyncio.sleep(1.2)
                return await route.fulfill(json=data)
            if path.endswith('/content/'):
                if slow_preview: await asyncio.sleep(1)
                return await route.fulfill(content_type='image/png', body=base64.b64decode(
                    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j2ioAAAAASUVORK5CYII='))
            if path.endswith('/turns/'):
                cid = path.split('/')[4]
                checks['new_turn_sent_to_new_case'] = cid == C
                j = dict(job_id=JC, conversation_id=C,kind='chat',status='processing')
                cases[C]['messages']=[message(30,'user','C_ONLY 我是丙'),message(31,'assistant','')]
                cases[C]['jobs']=[j]
                return await route.fulfill(status=202,json=dict(conversation_id=C,message_id=30,job=j))
            if path.endswith('/chat-events/'):
                jid = path.split('/')[4]
                if jid == JA:
                    await asyncio.sleep(1)
                    cases[A]['jobs']=[]
                    event=dict(type='message_snapshot',conversation_id=A,job_id=JA,message_id=10,content='A_LATE_STREAM')
                else:
                    # Deliberately valid message ID but foreign conversation/job.
                    # The event must never appear even transiently in the DOM.
                    event=dict(type='message_snapshot',conversation_id=A,job_id=JA,message_id=31,content='FOREIGN_EVENT_MUST_NOT_RENDER')
                    cases[C]['messages'][1]['content']='C_ONLY 当前聊天回复'
                    cases[C]['jobs']=[]
                return await route.fulfill(content_type='text/event-stream',body='data: '+json.dumps(event)+'\n\ndata: [DONE]\n\n')
            raise AssertionError('Unexpected fixture request: '+path)

        await page.route('**/api/scamcheck/**',api)
        await page.goto('http://127.0.0.1:5176/login/')
        await page.get_by_label('用户名',exact=True).fill(credentials['Username'])
        await page.get_by_label('密码',exact=True).fill(credentials['Password'])
        await page.get_by_role('button',name='登录',exact=True).click()
        await page.wait_for_url('**/investigations/**')
        await page.goto(f'http://127.0.0.1:5176/investigations/?chat={A}')
        await page.get_by_role('heading',name='隔离测试 A',exact=True).wait_for()
        await page.locator('.detail-toggle').click()
        slow_preview=True
        await page.locator('.file-row').click()
        await page.get_by_role('button',name=re.compile('隔离测试 B')).click()
        await page.get_by_role('heading',name='隔离测试 B',exact=True).wait_for()
        await page.locator('.detail-toggle').click()
        await page.wait_for_timeout(1400)
        checks['no_previous_file_selection_or_late_preview'] = 'A_ONLY' not in await page.locator('.details-panel').inner_text() and await page.locator('.original-image').count()==0
        checks['b_messages_only'] = 'B_ONLY' in await page.locator('.messages').inner_text() and 'A_ONLY' not in await page.locator('.messages').inner_text()
        await page.get_by_label('关闭详情',exact=True).click()
        slow_detail=True
        await page.get_by_role('button',name=re.compile('隔离测试 A')).click()
        await page.get_by_role('button',name=re.compile('隔离测试 B')).click()
        await page.wait_for_timeout(1600)
        checks['late_detail_cannot_replace_current_chat'] = await page.locator('.chat-header h1').inner_text()=='隔离测试 B' and 'A_ONLY' not in await page.locator('.messages').inner_text()

        # Router changes without remounting (browser back/forward semantics).
        await page.evaluate("cid=>{history.pushState(history.state,'','?chat='+cid);dispatchEvent(new PopStateEvent('popstate',{state:history.state}))}", A)
        await page.get_by_role('heading',name='隔离测试 A',exact=True).wait_for()
        checks['route_query_loads_matching_chat'] = 'A_ONLY' in await page.locator('.messages').inner_text()

        cases[A]['jobs']=[dict(job_id=JA,conversation_id=A,kind='chat',status='processing')]
        cases[A]['messages'].append(message(10,'assistant',''))
        await page.get_by_role('button',name=re.compile('隔离测试 B')).click()
        await page.get_by_role('heading',name='隔离测试 B',exact=True).wait_for()
        await page.get_by_role('button',name=re.compile('隔离测试 A')).click()
        await page.get_by_label('停止生成',exact=True).wait_for()
        await page.get_by_role('button',name=re.compile('隔离测试 B')).click()
        await page.wait_for_timeout(1400)
        checks['old_stream_detached_on_switch'] = await page.get_by_label('停止生成',exact=True).count()==0 and 'A_LATE_STREAM' not in await page.locator('.messages').inner_text()

        await page.get_by_role('button',name='新建聊天').click()
        await page.wait_for_url('**chat='+C)
        await page.locator('.welcome').wait_for()
        checks['new_chat_starts_empty'] = await page.locator('.message').count()==0 and await page.locator('.details-panel').count()==0
        await page.evaluate("""()=>{window.seenChatTexts=[];new MutationObserver(()=>window.seenChatTexts.push(document.querySelector('.messages')?.textContent||'')).observe(document.querySelector('.chat-main'),{childList:true,subtree:true,characterData:true})}""")
        await page.get_by_label('聊天消息',exact=True).fill('C_ONLY 我是丙')
        await page.get_by_label('发送消息',exact=True).click()
        await page.get_by_text('C_ONLY 当前聊天回复',exact=True).wait_for()
        checks['foreign_sse_event_never_rendered'] = await page.evaluate("!window.seenChatTexts.some(t=>t.includes('FOREIGN_EVENT_MUST_NOT_RENDER'))")
        checks['new_chat_reply_isolated'] = 'A_ONLY' not in await page.locator('.messages').inner_text() and 'B_ONLY' not in await page.locator('.messages').inner_text()
        await page.screenshot(path=str(OUT/'isolated-new-chat.png'))
        checks['no_browser_errors'] = not errors
        await browser.close()
    result=dict(checks=checks,errors=errors,all_passed=all(checks.values()),model_calls=0,production_writes=0)
    (OUT/'browser-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'path':str(OUT),**result},ensure_ascii=False))
    assert result['all_passed'],result


if __name__=='__main__':asyncio.run(main())
