"""OCRBench is QA. Only explicitly full-transcript recognition rows allow CER."""
def adapt(row):
    return {'sample_id':str(row.get('id',row.get('image_path',''))),'question':row.get('question'),
        'answers':row.get('answers',row.get('answer',[])),'task':row.get('type',row.get('question_type')),
        'dataset':row.get('dataset'),'cer_eligible':row.get('gold_scope')=='full_image_transcript',
        'requires_original_source_license':True}
