"""Real Edge + real multipart/OCR/Agent acceptance; never intercept upload APIs.

PNG/mixed/text tests use the OS clipboard and trusted Ctrl+V. JPEG/WebP and
unreadable/oversized payloads use explicit browser ClipboardEvents with real
binary files. These sources are recorded separately, not claimed as app tests.
"""
import base64
from datetime import datetime,timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import time
import requests
from PIL import Image,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.run/phase11'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
BASE='http://127.0.0.1:8006'


def fixture(name,lines,fmt):
    image=Image.new('RGB',(1100,360),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',32)
    for i,line in enumerate(lines):draw.text((35,25+70*i),line,font=font,fill='#222222')
    path=OUT/name;image.save(path,fmt);return path


def main():
    OUT.mkdir(parents=True,exist_ok=False)
    a=fixture('recruitment.png',['合成招聘测试截图','星河科技招聘客服','入职前先交培训费 3000 元','请先核实，不向个人账户付款'],'PNG')
    b=fixture('conversation.jpg',['合成聊天测试截图','对方：先支付保证金 2000 元','我：为什么要先付款？','对方：交费后安排入职'],'JPEG')
    c=fixture('notice.webp',['合成通知测试截图','入职不收任何费用','不要向陌生账户转账','请保留原始聊天证据'],'WEBP')
    d=fixture('mixed.png',['混合粘贴测试素材','此图仅验证文字与图片同时粘贴'],'PNG')
    text_file=OUT/'selected.txt';text_file.write_text('上传按钮回归测试（合成）',encoding='utf8')
    credentials=dict(re.findall(r'^(Username|Password):\s*(.+)$',(ROOT/'.run/demo-credentials.txt').read_text(encoding='utf-8-sig'),re.M))
    session=requests.Session();login=session.post(BASE+'/api/user/login/',json={'username':credentials['Username'],'password':credentials['Password']},timeout=15);login.raise_for_status()
    session.headers['Authorization']='Bearer '+login.json()['access']
    checks={};case_id=None;turn=None;errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        context=browser.new_context(viewport={'width':1360,'height':960},permissions=['clipboard-read','clipboard-write'])
        page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
        try:
            page.goto('http://127.0.0.1:5176/login/');page.get_by_label('用户名',exact=True).fill(credentials['Username']);page.get_by_label('密码',exact=True).fill(credentials['Password']);page.get_by_role('button',name='登录',exact=True).click();page.wait_for_url('**/investigations/**')
            page.get_by_role('button',name='新建聊天').click();page.wait_for_function("!document.querySelector('textarea').disabled && location.search.includes('chat=')");page.locator('.welcome').wait_for()
            case_id=page.url.split('chat=')[-1]
            page.evaluate("""()=>{window.clipboardEvents=[];window.clipboardPayloads=[];window.progressTexts=[];document.querySelector('textarea').addEventListener('paste',e=>{window.clipboardEvents.push({trusted:e.isTrusted,mimes:[...e.clipboardData.items].map(i=>i.type)});for(const item of e.clipboardData.items){const f=item.kind==='file'&&item.getAsFile();if(f)f.arrayBuffer().then(b=>crypto.subtle.digest('SHA-256',b)).then(h=>window.clipboardPayloads.push({mime:f.type,hash:[...new Uint8Array(h)].map(b=>b.toString(16).padStart(2,'0')).join('')}))}});new MutationObserver(()=>window.progressTexts.push(document.querySelector('.chat-progress')?.textContent||'')).observe(document.querySelector('.composer-wrap'),{subtree:true,childList:true,characterData:true})}""")
            area=page.get_by_label('聊天消息',exact=True)

            def ready(count):
                page.wait_for_function('n=>document.querySelectorAll(".draft-file").length===n && !document.querySelector(".chat-progress")?.textContent.includes("正在添加附件")',arg=count)
                if count:page.wait_for_function('()=>[...document.querySelectorAll(".draft-file img")].every(i=>i.complete&&i.naturalWidth>0)')

            def native_png(path,text=None):
                area.focus()
                page.evaluate("""async ({bytes,text})=>{const blob=new Blob([Uint8Array.from(atob(bytes),c=>c.charCodeAt(0))],{type:'image/png'});const data={'image/png':blob};if(text!==null)data['text/plain']=new Blob([text],{type:'text/plain'});await navigator.clipboard.write([new ClipboardItem(data)])}""",{'bytes':base64.b64encode(path.read_bytes()).decode(),'text':text})
                page.keyboard.press('Control+V')

            def event_file(path,mime):
                area.evaluate("""(el,{bytes,name,mime})=>{const dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob(bytes),c=>c.charCodeAt(0))],name,{type:mime}));el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}))}""",{'bytes':base64.b64encode(path.read_bytes()).decode(),'name':path.name,'mime':mime})

            native_png(a);ready(1);page.wait_for_function('window.clipboardPayloads.length>0');clipboard_png_hash=page.evaluate('window.clipboardPayloads[0].hash');checks['native_os_png_ctrl_v']=True
            native_png(a);page.get_by_role('alert').filter(has_text='相同内容已添加').wait_for();ready(1);checks['repeated_clipboard_content_not_duplicated']=True
            event_file(b,'image/jpeg');ready(2);checks['jpeg_browser_event_preview']=True
            event_file(c,'image/webp');ready(3);checks['webp_browser_event_preview']=True
            names=page.locator('.draft-file strong').all_text_contents();checks['image_order_preserved']=names[1:]==['conversation.jpg','notice.webp']

            area.fill('开头__结尾');area.evaluate('(el)=>{el.focus();el.setSelectionRange(2,4)}')
            native_png(d,'这段混合文字');ready(4)
            checks['native_mixed_paste_preserves_text_at_selection']=area.input_value()=='开头这段混合文字结尾'
            page.locator('.draft-file').last.get_by_label('移除附件',exact=True).click();ready(3);checks['remove_pasted_image']=True
            area.fill('前后');area.evaluate('(el)=>{el.focus();el.setSelectionRange(1,1)}');page.evaluate("navigator.clipboard.writeText('普通文字')");page.keyboard.press('Control+V')
            checks['native_plain_text_unaffected']=area.input_value()=='前普通文字后' and page.locator('.draft-file').count()==3

            area.evaluate("""el=>{const dt=new DataTransfer();dt.items.add(new File(['not an image'],'file.bin',{type:'application/octet-stream'}));el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}))}""")
            page.get_by_role('alert').filter(has_text='仅支持').wait_for();checks['non_image_clipboard_no_attachment']=page.locator('.draft-file').count()==3
            area.evaluate("""el=>{const dt=new DataTransfer();dt.items.add(new File([new Uint8Array(20*1024*1024+1)],'oversized.png',{type:'image/png'}));el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}))}""")
            page.get_by_role('alert').filter(has_text='20MB').wait_for();checks['over_20mb_rejected']=page.locator('.draft-file').count()==3
            area.evaluate("""el=>{const e=new ClipboardEvent('paste',{bubbles:true,cancelable:true});Object.defineProperty(e,'clipboardData',{value:{items:[],files:[],types:['Files'],getData:()=>''}});el.dispatchEvent(e)}""")
            page.get_by_role('alert').filter(has_text='未提供可读取').wait_for();checks['unreadable_clipboard_has_manual_upload_guidance']=True

            page.locator('input[type=file]').set_input_files(str(text_file));ready(4)
            checks['existing_file_picker_works']=page.locator('.draft-file').last.locator('strong').inner_text()=='selected.txt'
            page.locator('.draft-file').last.get_by_label('移除附件',exact=True).click();ready(3)
            page.locator('.chat-shell').evaluate("""(el,{bytes})=>{const dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob(bytes),c=>c.charCodeAt(0))],'dropped.png',{type:'image/png'}));el.dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true}))}""",{'bytes':base64.b64encode(d.read_bytes()).decode()});ready(4)
            checks['existing_drop_upload_works']=page.locator('.draft-file').last.locator('strong').inner_text()=='dropped.png'
            page.locator('.draft-file').last.get_by_label('移除附件',exact=True).click();ready(3)

            # A real invalid upload must fail on the backend, preserving the draft.
            bad=OUT/'invalid.png';bad.write_bytes(b'not actually a PNG image')
            event_file(bad,'image/png');page.wait_for_function('document.querySelectorAll(".draft-file").length===4');page.wait_for_function('!document.querySelector(".chat-progress")?.textContent.includes("正在添加附件")')
            text='帮我分析一下这三张合成招聘截图有没有诈骗风险，引用图片中的具体内容。'
            area.fill(text)
            with page.expect_response(lambda r:r.url.endswith('/turns/')) as failed:page.get_by_label('发送消息',exact=True).click()
            checks['invalid_upload_really_rejected']=failed.value.status==400
            page.get_by_role('alert').filter(has_text='上传失败').wait_for()
            checks['failed_upload_keeps_text_and_files']=area.input_value()==text and page.locator('.draft-file').count()==4
            empty=session.get(BASE+f'/api/scamcheck/cases/{case_id}/',timeout=15).json()
            checks['failed_upload_has_no_partial_server_message']=not empty['messages'] and not empty['artifacts']
            page.screenshot(path=str(OUT/'upload-failure.png'),full_page=True)
            page.locator('.draft-file').last.get_by_label('移除附件',exact=True).click();ready(3)
            page.screenshot(path=str(OUT/'clipboard-draft.png'),full_page=True)

            with page.expect_response(lambda r:r.url.endswith('/turns/')) as received:page.get_by_label('发送消息',exact=True).click()
            assert received.value.status==202,received.value.status
            turn=received.value.json();(OUT/'turn-receipt.json').write_text(json.dumps(turn,ensure_ascii=False,indent=2),encoding='utf8')
            page.get_by_label('停止生成',exact=True).wait_for(timeout=30000)
            page.get_by_label('停止生成',exact=True).wait_for(state='hidden',timeout=600000)
            response=session.get(BASE+f'/api/scamcheck/cases/{case_id}/',timeout=15);response.raise_for_status();snapshot=response.json()
            (OUT/'server-snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding='utf8')
            user=next(m for m in snapshot['messages'] if m['id']==turn['message_id'])
            checks['same_turn_correct_conversation_and_message']=turn['conversation_id']==case_id and user['content']==text and len(user['artifact_ids'])==3
            artifacts={a['artifact_id']:a for a in snapshot['artifacts']}
            # The OS/browser can re-encode a copied PNG. Compare upload bytes with
            # the actual paste payload, and independently verify original pixels.
            hashes={clipboard_png_hash,*[hashlib.sha256(p.read_bytes()).hexdigest() for p in [b,c]]}
            checks['all_three_real_binary_uploads_saved']={a['file_hash'] for a in artifacts.values()}==hashes
            png=next(a for a in artifacts.values() if a['mime_type']=='image/png')
            original=session.get(BASE+f'/api/scamcheck/cases/{case_id}/artifacts/{png["artifact_id"]}/content/',timeout=15)
            original.raise_for_status()
            decoded=Image.open(BytesIO(original.content)).convert('RGB');expected=Image.open(a).convert('RGB')
            checks['os_clipboard_png_preserves_original_pixels']=decoded.size==expected.size and decoded.tobytes()==expected.tobytes()
            checks['all_three_real_ocr_jobs_completed']=all(a['extraction_status']=='completed' and len(a['segments'])>0 for a in artifacts.values())
            checks['all_three_ocr_used_actual_mcp']=all(a['structured_content'].get('ocr_transport')=='MCP stdio' for a in artifacts.values())
            answer=[m for m in snapshot['messages'] if m['role']=='assistant'][-1]
            checks['agent_answer_has_image_citations']=bool(answer['metadata'].get('evidence_ids')) and any(x in answer['content'] for x in ['培训','保证金','付款','费用'])
            checks['agent_model_not_degraded']=not answer['metadata'].get('degraded')
            checks['upload_progress_visible']=any('上传附件' in t or '已上传' in t for t in page.evaluate('window.progressTexts'))
            event_log=page.evaluate('window.clipboardEvents')
            checks['native_clipboard_events_are_trusted']=sum(e['trusted'] for e in event_log)>=4
            page.reload();page.locator('.message.user .sent-files button').first.wait_for()
            page.wait_for_function('()=>document.querySelectorAll(".sent-files img").length===3&&[...document.querySelectorAll(".sent-files img")].every(i=>i.complete&&i.naturalWidth>0)')
            checks['refresh_restores_message_and_images']=page.locator('.message.user .sent-files button').count()==3 and text in page.locator('.message.user').inner_text()
            page.screenshot(path=str(OUT/'clipboard-answer-restored.png'),full_page=True)
            checks['no_browser_errors']=not errors
            result={'checks':checks,'all_passed':all(checks.values()),'case_id':case_id,'job_id':turn['job']['job_id'],
                'clipboard_events':event_log,'sources':{'png_mixed_plain_text':'OS clipboard + trusted Ctrl+V','jpeg_webp_invalid_oversize':'browser ClipboardEvent with binary File payloads'},'errors':errors,'live_upload':True,'live_ocr':True,'live_model':True}
            (OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
            print(json.dumps({'path':str(OUT),**result},ensure_ascii=False),flush=True)
            assert result['all_passed'],checks
        except Exception:
            page.screenshot(path=str(OUT/'failure.png'),full_page=True)
            (OUT/'partial.json').write_text(json.dumps({'checks':checks,'case_id':case_id,'errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
            print('FAILED_ARTIFACTS',str(OUT),flush=True)
            raise
        finally:
            browser.close()


if __name__=='__main__':main()
