"""Python 3.12 isolated CPU parser. Receives controlled local paths, no URLs."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK','True')
os.environ.setdefault('OMP_NUM_THREADS','2')


def as_list(value):
    return value.tolist() if hasattr(value,'tolist') else value


def image_ocr(path):
    from paddleocr import PaddleOCR
    engine=PaddleOCR(text_detection_model_name='PP-OCRv5_mobile_det',
                     text_recognition_model_name='PP-OCRv5_mobile_rec',
                     use_doc_orientation_classify=False,use_doc_unwarping=False,
                     use_textline_orientation=False,device='cpu',cpu_threads=2,
                     enable_mkldnn=False)
    segments=[]
    for result in engine.predict(str(path)):
        data=result.json
        if isinstance(data,str):data=json.loads(data)
        data=data.get('res',data)
        for i,(text,score,box) in enumerate(zip(data.get('rec_texts',[]),data.get('rec_scores',[]),data.get('rec_polys',data.get('dt_polys',[])))):
            segments.append({'text':text,'page_number':1,'paragraph_index':i,
                             'bounding_box':as_list(box),'extraction_confidence':float(score),
                             'source_type':'ocr','location':{'image':1}})
    return {'engine':'PaddleOCR PP-OCRv5_mobile_det + PP-OCRv5_mobile_rec CPU',
            'segments':segments,'structured_content':{'page_count':1}}


def docling_parse(path):
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, AcceleratorOptions, AcceleratorDevice
    opts=PdfPipelineOptions()
    opts.do_ocr=True;opts.do_table_structure=True
    opts.accelerator_options=AcceleratorOptions(num_threads=2,device=AcceleratorDevice.CPU)
    converter=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=opts)})
    document=converter.convert(str(path),max_num_pages=int(os.getenv('SCAMCHECK_MAX_PDF_PAGES','50'))).document
    segments=[]
    for i,(item,level) in enumerate(document.iterate_items()):
        text=getattr(item,'text','')
        if not text and hasattr(item,'export_to_markdown'):
            try:text=item.export_to_markdown(doc=document)
            except TypeError:text=item.export_to_markdown()
        if not text:continue
        prov=getattr(item,'prov',[]) or []
        loc=prov[0] if prov else None
        box=loc.bbox.model_dump(mode='json') if loc is not None and loc.bbox else None
        segments.append({'text':text,'page_number':getattr(loc,'page_no',None),
                         'paragraph_index':i,'bounding_box':box,'extraction_confidence':None,
                         'source_type':'document','location':{'label':str(getattr(item,'label','text')),'level':level}})
    return {'engine':'Docling local CPU','segments':segments,
            'structured_content':{'page_count':len(document.pages),'title':document.name,
                                  'markdown':document.export_to_markdown()}}


def native_text(path):
    import email.policy
    from email.parser import BytesParser
    text=path.read_text(encoding='utf-8-sig') if path.suffix.lower()!='.eml' else ''
    meta={}
    if path.suffix.lower()=='.eml':
        msg=BytesParser(policy=email.policy.default).parsebytes(path.read_bytes())
        meta={k:str(msg.get(k,'')) for k in ['From','To','Subject','Date']}
        meta['attachments']=[p.get_filename() for p in msg.walk() if p.get_filename()]
        body=msg.get_body(preferencelist=('plain','html'))
        text=body.get_content() if body else ''
        if body and body.get_content_type()=='text/html':
            from bs4 import BeautifulSoup
            text=BeautifulSoup(text,'html.parser').get_text('\n')
        # Both alternatives may carry distinct hrefs. Never fetch them or unpack attachments.
        from bs4 import BeautifulSoup
        links=[]
        for part in msg.walk():
            if part.get_content_type()=='text/html' and not part.get_filename():
                links.extend(a.get('href') for a in BeautifulSoup(part.get_content(),'html.parser').find_all('a',href=True))
        meta['hyperlinks']=list(dict.fromkeys(links))[:100]
    result={'engine':'stdlib email/text','segments':[{'text':p,'page_number':None,'paragraph_index':i,
            'bounding_box':None,'extraction_confidence':None,'source_type':'email' if meta else 'text','location':{'body_line':i+1}}
            for i,p in enumerate(text.splitlines()) if p.strip()], 'structured_content':meta}
    if meta:
        for field in ['From','To','Subject','Date','attachments','hyperlinks']:
            value=meta[field]
            if value:
                result['segments'].append({'text':field+': '+(json.dumps(value,ensure_ascii=False) if isinstance(value,list) else value),
                    'page_number':None,'paragraph_index':len(result['segments'])+len(text.splitlines()),'bounding_box':None,
                    'extraction_confidence':None,'source_type':'email','location':{'email_field':field}})
    return result


def located_segment(text,index,location,page=None):
    return {'text':text,'page_number':page,'paragraph_index':index,'bounding_box':None,
            'extraction_confidence':None,'source_type':'document','location':location}


def parse(path):
    ext=path.suffix.lower()
    if ext in ['.png','.jpg','.jpeg','.webp']:return image_ocr(path)
    if ext in ['.txt','.md','.csv','.eml']:return native_text(path)
    result=docling_parse(path)
    if ext=='.docx':
        from docx import Document
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        doc=Document(path)
        result['structured_content']['hyperlinks']=[r.target_ref for r in doc.part.rels.values() if r.reltype.endswith('/hyperlink')]
        segments=[];paragraph_no=0;table_no=0
        for element in doc.element.body.iterchildren():
            if element.tag.endswith('}p'):
                paragraph_no+=1;p=Paragraph(element,doc)
                if p.text:segments.append(located_segment(p.text,len(segments),{'paragraph_number':paragraph_no,'style':p.style.name if p.style else ''}))
            elif element.tag.endswith('}tbl'):
                table_no+=1;table=Table(element,doc)
                for row_no,row in enumerate(table.rows,1):
                    segments.append(located_segment(' | '.join(cell.text for cell in row.cells),len(segments),
                        {'table_number':table_no,'row':row_no,'columns':len(row.cells)}))
        for link in result['structured_content']['hyperlinks']:
            segments.append(located_segment('链接：'+link,len(segments),{'relationship':'hyperlink'}))
        result['segments']=segments
        result['engine']+=' + native DOCX locations'
    if ext=='.pptx':
        from pptx import Presentation
        ppt=Presentation(path);slide_segments=[]
        for slide_no,slide in enumerate(ppt.slides,1):
            for index,shape in enumerate(slide.shapes):
                text=getattr(shape,'text','')
                if text:
                    slide_segments.append({'text':text,'page_number':slide_no,'paragraph_index':index,
                        'bounding_box':None,'extraction_confidence':None,'source_type':'document',
                        'location':{'slide_number':slide_no,'shape_id':shape.shape_id}})
                if getattr(shape,'has_table',False):
                    for row_no,row in enumerate(shape.table.rows,1):
                        slide_segments.append(located_segment(' | '.join(cell.text for cell in row.cells),len(slide_segments),
                            {'slide_number':slide_no,'shape_id':shape.shape_id,'table_row':row_no},slide_no))
        # Enumeration must be unique across shapes/tables for stable evidence identity.
        for i,segment in enumerate(slide_segments):segment['paragraph_index']=i
        result['segments']=slide_segments
        result['structured_content']['page_count']=len(ppt.slides)
    if ext=='.xlsx':
        from openpyxl import load_workbook
        formulas=load_workbook(path,data_only=False,read_only=True,keep_links=False)
        cached=load_workbook(path,data_only=True,read_only=True,keep_links=False)
        cells=[];segments=[]
        for sheet in formulas:
            for row in sheet.iter_rows():
                row_values=[]
                for cell in row:
                    if cell.value is not None:
                        cells.append({'sheet':sheet.title,'cell':cell.coordinate,'value':str(cell.value),
                                      'cached_value':cached[sheet.title][cell.coordinate].value})
                        if len(cells)>20000:raise ValueError('工作簿单元格超限')
                        value=str(cell.value)
                        row_values.append(f'{cell.coordinate}: {value}')
                        segments.append(located_segment(value,len(segments),{'sheet':sheet.title,'cell':cell.coordinate,
                            'formula':value if cell.data_type=='f' else None,'cached_value':cached[sheet.title][cell.coordinate].value,
                            'formula_executed':False}))
                if row_values:
                    segments.append(located_segment(' | '.join(row_values),len(segments),
                        {'sheet':sheet.title,'cell_range':f'{row[0].coordinate}:{row[-1].coordinate}','row':row[0].row}))
        result['structured_content']['cells']=cells
        result['segments']=segments
        result['engine']+=' + native XLSX locations (formulas not executed)'
        formulas.close();cached.close()
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('input');parser.add_argument('output')
    args=parser.parse_args();path=Path(args.input).resolve();started=time.monotonic()
    with contextlib.redirect_stdout(sys.stderr):
        try:result={'status':'completed',**parse(path)}
        except Exception as exc:result={'status':'failed','error':type(exc).__name__,'segments':[],'engine':'local parser'}
    result['duration_ms']=int((time.monotonic()-started)*1000)
    Path(args.output).write_text(json.dumps(result,ensure_ascii=False,default=str),encoding='utf-8')


if __name__=='__main__':main()
