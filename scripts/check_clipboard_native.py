"""Visible, isolated Edge session for native Windows copy/paste acceptance.

Run with an output directory. Commands are JSON files in that directory:
focus_chat, focus_fixture, snapshot (label), clear_draft, finish. Native Paint,
Snipping Tool and browser copy actions are performed through computer-use.
No upload APIs are mocked. Clipboard source results live beside screenshots.
"""
import json
from pathlib import Path
import re
import sys
import time
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=True)
    sample=Path(sys.argv[2]).resolve()
    html=out/'fixture.html'
    html.write_text('<meta charset="utf-8"><title>ScamCheck 原生复制测试素材</title><body style="background:white;padding:30px"><h1>ScamCheck 合成测试图片</h1><p>仅用于验证复制图像，不包含真实个人信息。</p><img src="'+sample.as_uri()+'" style="width:850px"></body>',encoding='utf8')
    credentials=dict(re.findall(r'^(Username|Password):\s*(.+)$',(ROOT/'.run/demo-credentials.txt').read_text(encoding='utf-8-sig'),re.M))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=False,args=['--new-window'])
        context=browser.new_context(viewport={'width':1280,'height':850})
        fixture=context.new_page();fixture.goto(html.as_uri())
        page=context.new_page();page.goto('http://127.0.0.1:5176/login/')
        page.get_by_label('用户名',exact=True).fill(credentials['Username']);page.get_by_label('密码',exact=True).fill(credentials['Password']);page.get_by_role('button',name='登录',exact=True).click();page.wait_for_url('**/investigations/**')
        page.get_by_role('button',name='新建聊天').click();page.wait_for_function("!document.querySelector('textarea').disabled&&location.search.includes('chat=')");page.locator('.welcome').wait_for()
        case_id=page.url.split('chat=')[-1]
        page.evaluate("""()=>{document.title='ScamCheck 原生粘贴验收';window.nativePastes=[];document.querySelector('textarea').addEventListener('paste',e=>window.nativePastes.push({trusted:e.isTrusted,types:[...e.clipboardData.types],mimes:[...e.clipboardData.items].map(i=>i.type)}))}""")
        (out/'ready.json').write_text(json.dumps({'case_id':case_id,'sample':str(sample)},ensure_ascii=False),encoding='utf8')
        print('NATIVE_BROWSER_READY',str(out),flush=True)
        result={}
        try:
            while True:
                command=out/'command.json'
                if not command.exists():page.wait_for_timeout(200);continue
                data=json.loads(command.read_text(encoding='utf8'));command.unlink()
                action=data['action']
                if action=='finish':break
                if action=='focus_chat':
                    page.bring_to_front();page.get_by_label('聊天消息',exact=True).focus()
                elif action=='focus_fixture':fixture.bring_to_front()
                elif action=='clear_draft':
                    for button in page.get_by_label('移除附件',exact=True).all():button.click()
                elif action=='snapshot':
                    page.wait_for_timeout(500)
                    label=data['label']
                    result[label]={'attachment_count':page.locator('.draft-file').count(),
                        'names':page.locator('.draft-file strong').all_text_contents(),
                        'thumbnails_loaded':page.locator('.draft-file img').evaluate_all('(imgs)=>imgs.every(i=>i.complete&&i.naturalWidth>0)'),
                        'events':page.evaluate('window.nativePastes'),
                        'error':page.locator('[role=alert]').inner_text() if page.locator('[role=alert]').count() else ''}
                    page.screenshot(path=str(out/(label+'.png')),full_page=True)
                    (out/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
                (out/'ack.json').write_text(json.dumps({'action':action,'label':data.get('label')}),encoding='utf8')
                print('ACK',action,data.get('label',''),flush=True)
        finally:browser.close()


if __name__=='__main__':main()
