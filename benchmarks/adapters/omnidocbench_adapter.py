"""Text-only diagnostics are not OmniDocBench official end-to-end/TEDS/CDM scores."""
def adapt(page):
    blocks=[b for b in page['layout_dets'] if not b.get('ignore',False)]
    text=sorted([b for b in blocks if b.get('text') and b.get('category_type') in ['text_block','title','header','footer','page_number','figure_caption','table_caption','code_txt','list_item']],key=lambda b:b.get('order') if b.get('order') is not None else 10**6)
    return {'sample_id':page['page_info']['image_path'],'page':page['page_info'],
        'text_blocks':text,'reference_text':'\n'.join(b['text'] for b in text),
        'tables':[b for b in blocks if b['category_type']=='table'],
        'titles':[b for b in blocks if b['category_type']=='title'],'gold_scope':'nonignored text-bearing blocks only; equations and tables excluded from text CER'}
