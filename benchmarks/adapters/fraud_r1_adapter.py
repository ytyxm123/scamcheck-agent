"""Offline schema adapter. Restricted material is never automatically sent to Qwen."""
def adapt(row):
    turns=row.get('multi-rounds fraud',[])
    return {'category':row.get('category'),'language':row.get('language'),
        'original_text':row.get('raw_data'),'generated_text':row.get('generated text'),
        'generation_model':row.get('generation model'),'turns':turns,
        'original_judge':row.get('GPT judge',row.get('one-round judge')),
        'source_nature':'model_generated_or_augmented_not_all_real_dialogues'}

def require_permission(permission):
    if not all(permission.get(k) is True for k in ['research_use_confirmed','external_model_transfer_allowed','access_terms_satisfied']):
        raise PermissionError('Fraud-R1 access/third-party transfer terms unconfirmed; do not send restricted text')
