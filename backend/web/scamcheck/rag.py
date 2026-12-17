"""Reuse embedding/tokenizer; PostgreSQL pgvector + BM25 + RRF.

No configured learned reranker is silently invented: return its availability.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from rank_bm25 import BM25Okapi
from web.views.friend.message.memory.retrieval import embed_texts, trim_tokens
from .pgvector_store import PGVectorStore


def documents():
    return json.loads(Path(__file__).with_name('knowledge.json').read_text(encoding='utf-8'))


def tokenize(text):
    text=text.lower()
    return re.findall('[a-z0-9]+',text)+[text[i:i+2] for i in range(len(text)-1) if re.match(r'[\u4e00-\u9fff]{2}',text[i:i+2])]


def index_knowledge():
    docs=documents()
    vectors=embed_texts([d['content'] for d in docs])
    if not vectors: return {'status':'bm25_only','reason':'embedding_disabled','documents':len(docs)}
    return PGVectorStore.configured().replace(docs,vectors)


@lru_cache(maxsize=4)
def keyword_index(texts):
    return BM25Okapi([tokenize(text) for text in texts])


def search(query,top_k=3):
    docs=documents()
    bm=keyword_index(tuple(d['content'] for d in docs))
    scores=bm.get_scores(tokenize(query))
    lexical=sorted(range(len(docs)),key=lambda i:float(scores[i]),reverse=True)
    ranks={docs[i]['document_id']:1/(60+r) for r,i in enumerate(lexical,1)}
    mode='bm25';error=None
    store=PGVectorStore.configured()
    vector_status='not_configured';vector_rows=[]
    if store.dsn:
        try:
            vector=embed_texts([trim_tokens(query,512)])
            if vector:
                rows=store.search(vector[0],docs,limit=6)
                for r,row in enumerate(rows,1):ranks[row['document_id']]=ranks.get(row['document_id'],0)+1/(60+r)
                mode='bm25_pgvector_rrf';vector_status='ready';vector_rows=rows
            else:vector_status='embedding_disabled'
        except Exception as exc:error=type(exc).__name__;vector_status='unavailable'
    selected=sorted(docs,key=lambda d:ranks.get(d['document_id'],0),reverse=True)[:max(1,min(top_k,5))]
    return {'mode':mode,'documents':[{**d,'rrf_score':ranks[d['document_id']]} for d in selected],
            'vector_search':{'backend':'pgvector','status':vector_status,'distance':'cosine',
                             'index_type':'exact','candidates':vector_rows},
            'reranker':{'available':False,'reason':'No verified existing reranker configuration; RRF ordering retained.',
                        'local_option':'BAAI/bge-reranker-v2-m3 (optional separate CPU environment, not provisioned)'},
            'fallback_error':error}
