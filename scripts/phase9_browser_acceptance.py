"""Real local UI + existing model/parsers/MCP. Only author-created fixtures."""
from pathlib import Path
import json,re,time,requests
from datetime import datetime,timezone
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'.run/phase9'/('browser-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir(parents=True,exist_ok=False)
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
def main():
    raw=(ROOT/'.run/demo-credentials.txt').read_text(encoding='utf-8-sig');fields=dict(re.findall(r'^(Username|Password):\s*(.+)$',raw,re.M))
    session=requests.Session();deadline=time.monotonic()+60
    while True:
        try:r=session.post('http://127.0.0.1:8006/api/user/login/',json={'username':fields['Username'],'password':fields['Password']},timeout=5);r.raise_for_status();break
        except requests.ConnectionError:
            if time.monotonic()>deadline:raise
            time.sleep(.5)
    session.headers['Authorization']='Bearer '+r.json()['access']
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        context=browser.new_context(viewport={'width':1440,'height':960},device_scale_factor=1)
        page=context.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto('http://127.0.0.1:5176/login/');page.get_by_label('用户名',exact=True).fill(fields['Username']);page.get_by_label('密码',exact=True).fill(fields['Password']);page.get_by_role('button',name='登录',exact=True).click();page.wait_for_url('**/investigations/**')
        page.get_by_role('button',name='新建聊天').click();page.locator('.welcome').wait_for();page.screenshot(path=str(OUT/'desktop-empty.png'),full_page=True)
        page.get_by_label('聊天消息').fill('你好，你能做什么？');page.get_by_label('发送消息',exact=True).click();page.get_by_label('停止生成',exact=True).wait_for();page.get_by_label('停止生成',exact=True).wait_for(state='hidden',timeout=240000)
        save('greeting.json',{'assistant':page.locator('.message.assistant').all_text_contents(),'url':page.url})
        page.get_by_role('button',name='新建聊天').click();page.locator('.welcome').wait_for()
        page.get_by_label('聊天消息').fill('帮我分析这份招聘信息有没有风险，结合两份材料说明原因；对方报名网址是 https://example.org，请核验域名基础信息，但不要把证书正常当作安全。')
        page.locator('input[type=file]').set_input_files([str(ROOT/'benchmarks/phase7_v1/datasets/recruitment.png'),str(ROOT/'benchmarks/phase7_v1/datasets/agreement.pdf')])
        page.screenshot(path=str(OUT/'desktop-draft.png'),full_page=True)
        with page.expect_response(lambda r:r.url.endswith('/turns/') and r.request.method=='POST') as response:
            page.get_by_label('发送消息',exact=True).click()
        turn=response.value.json();cid=turn['conversation_id'];save('first-turn-receipt.json',turn)
        page.get_by_label('停止生成',exact=True).wait_for();page.get_by_label('停止生成',exact=True).wait_for(state='hidden',timeout=600000)
        snapshot=session.get(f'http://127.0.0.1:8006/api/scamcheck/cases/{cid}/',timeout=15).json();save('after-first.json',snapshot)
        page.screenshot(path=str(OUT/'desktop-answer.png'),full_page=True)
        page.get_by_label('聊天消息').fill('你为什么觉得有风险？请引用前面材料的具体内容，不要重新要求我上传。');page.get_by_label('发送消息',exact=True).click();page.get_by_label('停止生成',exact=True).wait_for();page.get_by_label('停止生成',exact=True).wait_for(state='hidden',timeout=240000)
        page.locator('input[type=file]').set_input_files(str(ROOT/'.run/fixtures/recruitment.png'));page.get_by_label('聊天消息').fill('补充一张截图，请结合原调查更新，不要丢失前面的两份材料。');page.get_by_label('发送消息',exact=True).click();page.get_by_label('停止生成',exact=True).wait_for();page.get_by_label('停止生成',exact=True).wait_for(state='hidden',timeout=360000)
        snapshot=session.get(f'http://127.0.0.1:8006/api/scamcheck/cases/{cid}/',timeout=15).json();save('after-third.json',snapshot)
        if page.locator('.source-chip').count():page.locator('.source-chip').first.click();page.locator('.details-panel').wait_for();page.screenshot(path=str(OUT/'desktop-evidence.png'),full_page=True);page.get_by_label('关闭详情',exact=True).click()
        before=page.locator('.message').count();page.reload();page.locator('.messages').wait_for();after=page.locator('.message').count()
        page.set_viewport_size({'width':390,'height':844});page.wait_for_function("document.querySelector('.sidebar').getBoundingClientRect().right <= 1");page.screenshot(path=str(OUT/'mobile-chat.png'),full_page=True)
        overflow=page.evaluate('document.documentElement.scrollWidth > window.innerWidth')
        page.get_by_label('打开聊天列表',exact=True).click();page.screenshot(path=str(OUT/'mobile-history.png'),full_page=True)
        save('result.json',{'case_id':cid,'synthetic':True,'live_model':True,'before_reload_messages':before,'after_reload_messages':after,
            'bound_file_count':len(snapshot['messages'][0]['artifact_ids']),'total_files':len(snapshot['artifacts']),
            'assistant_count':len([m for m in snapshot['messages'] if m['role']=='assistant']),
            'citations':sum(len(m['metadata'].get('evidence_ids',[])) for m in snapshot['messages'] if m['role']=='assistant'),
            'mobile_horizontal_overflow':overflow,'page_errors':errors,'all_chat_jobs_completed':all(j['status']=='completed' for j in snapshot['jobs'] if j['kind']=='chat')})
        browser.close()
    print('RESULT',OUT,flush=True)
if __name__=='__main__':main()
