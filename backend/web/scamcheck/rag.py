"""Reuse AIFriends embedding/tokenizer; LanceDB vectors + BM25 + RRF.

No configured learned reranker is silently invented: return its availability.
"""
import json
import re
from pathlib import Path
from rank_bm25 import BM25Okapi
from .files import private_root
from web.views.friend.message.memory.retrieval import embed_texts, trim_tokens


def documents():
    return json.loads(Path(__file__).with_name('knowledge.json').read_text(encoding='utf-8'))


def tokenize(text):
    text=text.lower()
    return re.findall('[a-z0-9]+',text)+[text[i:i+2] for i in range(len(text)-1) if re.match(r'[\u4e00-\u9fff]{2}',text[i:i+2])]


def index_knowledge():
    import lancedb
    docs=documents()
    vectors=embed_texts([d['content'] for d in docs])
    if not vectors: return {'status':'bm25_only','reason':'embedding_disabled','documents':len(docs)}
    db=lancedb.connect(str(private_root()/'knowledge.lance'))
    db.create_table('anti_fraud',data=[{**d,'vector':v,'updated_at':d['updated_at'] or ''} for d,v in zip(docs,vectors)],mode='overwrite')
    return {'status':'hybrid_ready','documents':len(docs),'dimensions':len(vectors[0])}


def search(query,top_k=3):
    docs=documents();tokens=[tokenize(d['content']) for d in docs]
    bm=BM25Okapi(tokens);scores=bm.get_scores(tokenize(query))
    lexical=sorted(range(len(docs)),key=lambda i:float(scores[i]),reverse=True)
    ranks={docs[i]['document_id']:1/(60+r) for r,i in enumerate(lexical,1)}
    mode='bm25';error=None
    if (private_root()/'knowledge.lance').exists():
        try:
            import lancedb
            vector=embed_texts([trim_tokens(query,512)])
            if vector:
                rows=lancedb.connect(str(private_root()/'knowledge.lance')).open_table('anti_fraud').search(vector[0]).limit(6).to_list()
                for r,row in enumerate(rows,1):ranks[row['document_id']]=ranks.get(row['document_id'],0)+1/(60+r)
                mode='bm25_lancedb_rrf'
        except Exception as exc:error=type(exc).__name__
    selected=sorted(docs,key=lambda d:ranks.get(d['document_id'],0),reverse=True)[:max(1,min(top_k,5))]
    return {'mode':mode,'documents':[{**d,'rrf_score':ranks[d['document_id']]} for d in selected],
            'reranker':{'available':False,'reason':'No verified existing reranker configuration; RRF ordering retained.',
                        'local_option':'BAAI/bge-reranker-v2-m3 (optional separate CPU environment, not provisioned)'},
            'fallback_error':error}
