"""Deterministic metrics; no model-generated gold accepted."""
import math,re,unicodedata

def distance(a,b):
    previous=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        current=[i]
        for j,y in enumerate(b,1):current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(x!=y)))
        previous=current
    return previous[-1]

def transcription(gold,prediction):
    # NFC + collapsed whitespace; preserve case, punctuation, digits and Chinese characters.
    norm=lambda s:' '.join(unicodedata.normalize('NFC',s).split())
    a,b=norm(gold),norm(prediction)
    return {'character_edits':distance(a,b),'reference_characters':len(a),
        'word_edits':distance(a.split(),b.split()),'reference_words':len(a.split()),
        'cer':distance(a,b)/len(a) if a else None,'wer_whitespace':distance(a.split(),b.split())/len(a.split()) if a.split() else None}

def ranking(ranked,grades):
    if len(ranked)!=len(set(ranked)):raise ValueError('duplicate ranked document')
    relevant={k for k,v in grades.items() if v>0}
    if not relevant:return {'recall_at_5':None,'recall_at_10':None,'mrr_at_10':None,'ndcg_at_10':None,'empty_gold':True}
    dcg=lambda values:sum((2**g-1)/math.log2(i+2) for i,g in enumerate(values))
    ideal=dcg(sorted(grades.values(),reverse=True)[:10])
    return {'recall_at_5':len(set(ranked[:5])&relevant)/len(relevant),'recall_at_10':len(set(ranked[:10])&relevant)/len(relevant),
        'mrr_at_10':next((1/i for i,k in enumerate(ranked[:10],1) if k in relevant),0),
        'ndcg_at_10':dcg([grades.get(k,0) for k in ranked[:10]])/ideal,'empty_gold':False}

def reviewed_qrels(rows,query_id,document_ids):
    rows=[r for r in rows if r['query_id']==query_id]
    if len({r['document_id'] for r in rows})!=len(rows):raise ValueError('duplicate annotation')
    if {r['document_id'] for r in rows}!=set(document_ids):raise ValueError('incomplete judgment pool')
    for row in rows:
        if row.get('review_status')!='confirmed' or row.get('annotator_type')!='human' or not row.get('annotator') or not row.get('annotation_reason'):
            raise ValueError('human review pending')
        if row['relevance_grade'] not in [0,1,2]:raise ValueError('invalid grade')
    return {r['document_id']:r['relevance_grade'] for r in rows}

def fraction(n,d):return {'numerator':n,'denominator':d,'value':n/d if d else None}
