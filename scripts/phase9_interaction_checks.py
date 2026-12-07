"""UI rename/delete, safe Markdown, refresh and real cancellation checks."""
from pathlib import Path
import os,sys,json,re,time,sqlite3,uuid
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));os.environ.setdefault('DJANGO_SETTINGS_MODULE','backend.settings')
import django
django.setup()
from django.contrib.auth.models import User
from web.models.scamcheck import InvestigationCase,CaseMessage,InvestigationJob
from playwright.sync_api import sync_playwright
OUT=ROOT/'.run/phase9'/('interactions-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir(parents=True,exist_ok=False)
def row(sql,args):
    with sqlite3.connect(ROOT/'backend/db.sqlite3') as db:return db.execute(sql,args).fetchone()
def main():
    user=User.objects.get(username='demo');case=InvestigationCase.objects.create(owner=user,title='交互验收专用（合成记录）')
    CaseMessage.objects.create(case=case,role='assistant',content='## 排版测试\n\n| 字段 | 值 |\n|---|---|\n| 金额 | 3000元 |\n\n<script>window.UNSAFE_EXECUTED=true</script>\n\n![外链图片](https://example.invalid/never-open.png)\n\n[危险链接](javascript:alert(1))')
    raw=(ROOT/'.run/demo-credentials.txt').read_text(encoding='utf-8-sig');f=dict(re.findall(r'^(Username|Password):\s*(.+)$',raw,re.M));result={}
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        page=browser.new_page(viewport={'width':1280,'height':900});external=[];page.on('request',lambda r:external.append(r.url) if 'example.invalid' in r.url else None)
        page.goto('http://127.0.0.1:5176/login/');page.get_by_label('用户名',exact=True).fill(f['Username']);page.get_by_label('密码',exact=True).fill(f['Password']);page.get_by_role('button',name='登录',exact=True).click();page.wait_for_url('**/investigations/**')
        page.goto(f'http://127.0.0.1:5176/investigations/?chat={case.id}');page.locator('.message').wait_for()
        result['markdown_table']=page.locator('.chat-prose table').count()==1;result['no_script_execution']=page.evaluate('!window.UNSAFE_EXECUTED');result['no_external_image_fetch']=not external
        page.locator('.history-row.selected summary').click();page.once('dialog',lambda d:d.accept('已重命名的验收聊天'));page.locator('.history-row.selected').get_by_role('button',name='重命名',exact=True).click()
        page.wait_for_function("document.querySelector('.chat-header h1')?.textContent==='已重命名的验收聊天'")
        result['rename_persisted']=row('SELECT title FROM web_investigationcase WHERE id=?',(case.id.hex,))[0]=='已重命名的验收聊天'
        page.reload();page.get_by_role('heading',name='已重命名的验收聊天',exact=True).wait_for();result['renamed_after_reload']=True
        page.locator('.history-row.selected summary').click();page.once('dialog',lambda d:d.accept());page.locator('.history-row.selected').get_by_role('button',name='删除聊天',exact=True).click();page.locator('.welcome').wait_for();result['delete_persisted']=row('SELECT COUNT(*) FROM web_investigationcase WHERE id=?',(case.id.hex,))[0]==0
        page.get_by_role('button',name='新建聊天').click();page.locator('.welcome').wait_for();page.get_by_label('聊天消息').fill('请详细解释钓鱼链接、域名证书和网站业务真实性之间的关系，并举例说明逐步核验的方法。');page.get_by_label('发送消息',exact=True).click();page.get_by_label('停止生成',exact=True).wait_for()
        page.locator('.message.assistant .chat-prose').wait_for(timeout=120000)
        if page.get_by_label('停止生成',exact=True).is_visible():page.get_by_label('停止生成',exact=True).click()
        page.get_by_label('停止生成',exact=True).wait_for(state='hidden',timeout=120000)
        cid=page.url.split('chat=')[-1];j=row("SELECT status,response_message_id FROM web_investigationjob WHERE case_id=? AND kind='chat' ORDER BY created_at DESC LIMIT 1",(uuid.UUID(cid).hex,));m=row('SELECT content,status FROM web_casemessage WHERE id=?',(j[1],))
        result['cancel_status']=j[0];result['partial_content_retained']=bool(m[0]);result['partial_message_status']=m[1]
        page.reload();page.locator('.message.assistant .chat-prose').wait_for();result['partial_after_reload']=m[0][:20] in page.locator('.message.assistant').inner_text()
        page.set_viewport_size({'width':390,'height':844});page.wait_for_function("document.querySelector('.sidebar').getBoundingClientRect().right<=1");page.screenshot(path=str(OUT/'mobile-final.png'),full_page=True)
        result['mobile_no_horizontal_overflow']=page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        browser.close()
    (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps({'result':result,'path':str(OUT)},ensure_ascii=False))
if __name__=='__main__':main()
