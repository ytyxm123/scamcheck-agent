from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from docx import Document
from pptx import Presentation
from openpyxl import Workbook
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import hashlib,json,qrcode,os
root=Path(__file__).resolve().parents[1] if '__file__' in globals() and '<stdin>' not in __file__ else Path.cwd()
folder=root/'.run/fixtures';folder.mkdir(parents=True,exist_ok=True)
font=Path(os.getenv('SCAMCHECK_TEST_FONT',r'C:\Windows\Fonts\msyh.ttc'))
if not font.exists():raise RuntimeError('Set SCAMCHECK_TEST_FONT to a local Chinese font; font files are not redistributed.')
text='测试招聘通知：入职前要求先交培训费3000元。'
im=Image.new('RGB',(1400,230),'white');ImageDraw.Draw(im).text((30,70),text,font=ImageFont.truetype(str(font),40),fill='black');im.save(folder/'recruitment.png')
doc=Document();doc.add_heading('测试招聘通知',0);doc.add_paragraph(text);doc.add_paragraph('资料仅供软件测试，所有情景均为人工构造。');doc.save(folder/'recruitment.docx')
pdfmetrics.registerFont(TTFont('testfont',str(font),subfontIndex=0));c=canvas.Canvas(str(folder/'recruitment.pdf'));c.setFont('testfont',15);c.drawString(30,750,text);c.drawString(30,715,'仅供测试，不是真实诈骗案例。');c.save()
c=canvas.Canvas(str(folder/'scanned.pdf'));c.drawImage(str(folder/'recruitment.png'),30,500,width=520,height=85);c.save()
qrcode.make('https://example.org/not-opened').save(folder/'qr.png')
ppt=Presentation();s=ppt.slides.add_slide(ppt.slide_layouts[1]);s.shapes.title.text='测试招聘通知';s.placeholders[1].text='要求先交培训费3000元。';ppt.save(folder/'recruitment.pptx')
w=Workbook();w.active['A1']='培训费';w.active['B1']=3000;w.active['C1']='=B1*2';w.save(folder/'recruitment.xlsx')
(folder/'notice.eml').write_text('From: example@example.org\nTo: tester@example.org\nSubject: Test Notice\nContent-Type: text/plain; charset=utf-8\n\n测试材料，要求先交培训费3000元。',encoding='utf8')
for ext in ['txt','md','csv']:(folder/f'notice.{ext}').write_text(text,encoding='utf8')
manifest={'source_type':'author_constructed_regression_fixtures','public_benchmark':False,'independent_scenarios':1,'expected_ocr_text':text,'qr_payload':'https://example.org/not-opened','risk_signal':'upfront_payment','risk_level':'high','files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.suffix in ['.png','.pdf','.docx','.pptx','.xlsx','.eml','.txt','.md','.csv']}}
(folder/'fixture-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
print('Author-created fixtures prepared; not real scam records.')
