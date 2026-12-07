"""PostgreSQL knowledge vectors, isolated from the existing SQLite business DB.

Collection metadata and vectors change in one transaction. Readers use a
repeatable snapshot and verify corpus/model/dimensions before mixing ranks.
"""
import hashlib
import json
import math
import os
from dataclasses import dataclass, field


class VectorStoreUnavailable(RuntimeError):
    pass


class VectorIndexMismatch(RuntimeError):
    pass


def corpus_hash(documents):
    return hashlib.sha256(json.dumps(sorted(documents,key=lambda d:d['document_id']),
        sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def validate_vectors(vectors,dimensions):
    if not 1<=dimensions<=2000:
        raise ValueError('向量维度必须在 1 至 2000 之间')
    for vector in vectors:
        if len(vector)!=dimensions or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in vector):
            raise ValueError('向量维度或数值无效')
        if not any(v!=0 for v in vector):
            raise ValueError('余弦检索不接受零向量')


@dataclass
class PGVectorStore:
    dsn: str = field(repr=False)
    dimensions: int
    model: str
    collection: str = 'anti_fraud'

    @classmethod
    def configured(cls):
        from web.views.friend.message.memory.config import setting
        return cls(os.getenv('SCAMCHECK_PGVECTOR_DSN',''),setting('EMBEDDING_DIMENSIONS'),
                   setting('EMBEDDING_MODEL'),os.getenv('SCAMCHECK_PGVECTOR_COLLECTION','anti_fraud'))

    def connect(self,*,readonly=False):
        if not self.dsn:
            raise VectorStoreUnavailable('pgvector 未配置')
        if not self.collection or len(self.collection)>100:
            raise ValueError('知识集合标识无效')
        import psycopg
        conn=psycopg.connect(self.dsn,connect_timeout=3,application_name='information_verifier_rag',
                            options='-c statement_timeout=5000 -c lock_timeout=2000',
                            prepare_threshold=None)
        conn.isolation_level=psycopg.IsolationLevel.REPEATABLE_READ
        conn.read_only=readonly
        return conn

    def replace(self,documents,vectors):
        if not documents or len(documents)!=len(vectors):
            raise ValueError('文档与向量数量不一致或集合为空')
        ids=[d['document_id'] for d in documents]
        if len(ids)!=len(set(ids)):
            raise ValueError('文档标识重复')
        validate_vectors(vectors,self.dimensions)
        from psycopg import sql
        from psycopg.types.json import Jsonb
        from pgvector import Vector
        from pgvector.psycopg import register_vector
        with self.connect() as conn:
            register_vector(conn)
            # Serialize index writers; reads continue against the old committed
            # collection until this transaction commits. No global TRUNCATE.
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('information_verifier_vectors'))")
            conn.execute('''CREATE TABLE IF NOT EXISTS scamcheck_vector_collections (
                collection text PRIMARY KEY, embedding_model text NOT NULL,
                dimensions integer NOT NULL, corpus_sha256 text NOT NULL,
                document_count integer NOT NULL, indexed_at timestamptz NOT NULL DEFAULT now())''')
            conn.execute(sql.SQL('''CREATE TABLE IF NOT EXISTS scamcheck_knowledge_vectors (
                collection text NOT NULL REFERENCES scamcheck_vector_collections(collection) ON DELETE CASCADE,
                document_id text NOT NULL, metadata jsonb NOT NULL,
                embedding vector({}) NOT NULL, PRIMARY KEY(collection,document_id))''').format(sql.Literal(self.dimensions)))
            actual=conn.execute("SELECT format_type(a.atttypid,a.atttypmod) FROM pg_attribute a WHERE a.attrelid='scamcheck_knowledge_vectors'::regclass AND a.attname='embedding'").fetchone()[0]
            if actual!=f'vector({self.dimensions})':
                raise VectorIndexMismatch('数据库向量维度与配置不一致，需要显式迁移')
            digest=corpus_hash(documents)
            conn.execute('''INSERT INTO scamcheck_vector_collections
                (collection,embedding_model,dimensions,corpus_sha256,document_count)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT(collection) DO UPDATE SET
                embedding_model=EXCLUDED.embedding_model,dimensions=EXCLUDED.dimensions,
                corpus_sha256=EXCLUDED.corpus_sha256,document_count=EXCLUDED.document_count,indexed_at=now()''',
                (self.collection,self.model,self.dimensions,digest,len(documents)))
            conn.execute('DELETE FROM scamcheck_knowledge_vectors WHERE collection=%s',(self.collection,))
            with conn.cursor() as cursor:
                cursor.executemany('''INSERT INTO scamcheck_knowledge_vectors
                    (collection,document_id,metadata,embedding) VALUES (%s,%s,%s,%s)''',
                    [(self.collection,d['document_id'],Jsonb(d),Vector(v)) for d,v in zip(documents,vectors)])
        return {'status':'hybrid_ready','backend':'pgvector','documents':len(documents),
                'dimensions':self.dimensions,'embedding_model':self.model,'corpus_sha256':digest,
                'distance':'cosine','index_type':'exact'}

    def search(self,vector,documents,limit=6):
        validate_vectors([vector],self.dimensions)
        from pgvector import Vector
        from pgvector.psycopg import register_vector
        with self.connect(readonly=True) as conn:
            register_vector(conn)
            metadata=conn.execute('''SELECT embedding_model,dimensions,corpus_sha256,document_count
                FROM scamcheck_vector_collections WHERE collection=%s''',(self.collection,)).fetchone()
            expected=(self.model,self.dimensions,corpus_hash(documents),len(documents))
            if metadata!=expected:
                raise VectorIndexMismatch('知识索引与当前文档或嵌入模型不一致')
            rows=conn.execute('''SELECT document_id,embedding <=> %s AS distance
                FROM scamcheck_knowledge_vectors WHERE collection=%s
                ORDER BY distance ASC,document_id ASC LIMIT %s''',
                (Vector(vector),self.collection,max(1,min(int(limit),50)))).fetchall()
            known={d['document_id'] for d in documents}
            if any(row[0] not in known for row in rows):
                raise VectorIndexMismatch('索引包含未知文档')
        return [{'document_id':row[0],'cosine_distance':float(row[1])} for row in rows]
