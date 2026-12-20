"""Optional semantic retrieval for private, parsed documents in a single case."""
import logging
import os
import re
from itertools import islice

from web.models.scamcheck import Artifact, Evidence
from web.views.friend.message.memory.retrieval import embed_texts, trim_tokens

from .pgvector_store import PGVectorStore, validate_vectors

logger = logging.getLogger(__name__)
MIN_SEGMENTS = 10
MAX_CHUNKS = 1200
QUERY_TIMEOUT = 1.2
ATTACHMENT_REQUEST = re.compile(
    r'^(?:请|麻烦)?(?:帮我)?(?:核验|分析|检查|看看|看一下|阅读|读取)'
    r'(?:一下)?(?:刚刚|刚才|之前|本轮)?(?:我)?(?:上传的)?'
    r'(?:这个|这一份|这份|这篇|这张|上述|上面|本次|本|该|这)?'
    r'(?:文件|附件|文档|材料|合同|协议|截图|图片)(?:一下)?'
    r'[，,。.!！：:\s]+'
)
OUTPUT_REQUEST = re.compile(
    r'(?:[，,。.!！；;？?]\s*|^)'
    r'(?:请)?(?:用[一二两三四五六七八九十0-9]+句话(?:回答|说明)|简要回答|简短回答|'
    r'(?:并)?(?:引用|标注)(?:相关|对应)?(?:原文|条款|证据|出处))'
    r'(?=\s*([，,。.!！；;？?]|$))'
)


def enabled():
    return os.getenv('SCAMCHECK_ATTACHMENT_VECTORS', '').lower() in {'1', 'true'}


def embedding_question(question):
    """Keep the retrieval topic while preserving the original prompt for the Agent."""
    topic = ATTACHMENT_REQUEST.sub('', question.strip())
    topic = OUTPUT_REQUEST.sub('', topic).strip(' ，,。.!！；;？?')
    return topic or question


def source_rows(artifact):
    return (
        Evidence.objects.filter(
            artifact_id=artifact.pk, case_id=artifact.case_id, active=True,
            source_location__segment_id__isnull=False,
        ).exclude(content='').order_by('created_at', 'pk').values_list('pk', 'content')
    )


def chunks(rows):
    for evidence_id, text in rows:
        for offset in range(0, len(text), 400):
            piece = text[offset:offset + 480]
            if piece.strip():
                yield evidence_id, offset, piece
            if offset + 480 >= len(text):
                break


class AttachmentVectorStore(PGVectorStore):
    def initialize(self):
        with self.connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS scamcheck_attachment_indexes (
                artifact_id uuid PRIMARY KEY, owner_id bigint NOT NULL, case_id uuid NOT NULL,
                model text NOT NULL, dimensions integer NOT NULL, chunk_count integer NOT NULL,
                indexed_at timestamptz NOT NULL DEFAULT now())""")
            conn.execute("""CREATE INDEX IF NOT EXISTS scamcheck_attachment_case_idx
                ON scamcheck_attachment_indexes (owner_id, case_id)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS scamcheck_attachment_vectors (
                artifact_id uuid NOT NULL REFERENCES scamcheck_attachment_indexes(artifact_id) ON DELETE CASCADE,
                evidence_id uuid NOT NULL, start_offset integer NOT NULL, embedding vector NOT NULL,
                PRIMARY KEY (artifact_id, evidence_id, start_offset))""")

    def indexed(self):
        with self.connect(readonly=True) as conn:
            return dict(conn.execute(
                'SELECT artifact_id, chunk_count FROM scamcheck_attachment_indexes WHERE model=%s AND dimensions=%s',
                (self.model, self.dimensions),
            ).fetchall())

    def prune(self):
        # SQLite owns artifact lifetimes. Remove derived rows after a deletion,
        # including rows from older embedding model versions.
        from uuid import UUID
        after = UUID(int=0)
        while True:
            with self.connect() as conn:
                ids = [row[0] for row in conn.execute(
                    """SELECT artifact_id FROM scamcheck_attachment_indexes
                       WHERE artifact_id > %s ORDER BY artifact_id LIMIT 400""", (after,),
                )]
                if not ids:
                    break
                live = set(Artifact.objects.filter(pk__in=ids).values_list('pk', flat=True))
                missing = [artifact_id for artifact_id in ids if artifact_id not in live]
                if missing:
                    conn.execute('DELETE FROM scamcheck_attachment_indexes WHERE artifact_id=ANY(%s)', (missing,))
            after = ids[-1]

    def replace_attachment(self, artifact, batch, vectors):
        from pgvector import Vector
        from pgvector.psycopg import register_vector

        if len(batch) != len(vectors):
            raise ValueError('Attachment embedding count mismatch')
        validate_vectors(vectors, self.dimensions)
        with self.connect() as conn:
            register_vector(conn)
            conn.execute("""INSERT INTO scamcheck_attachment_indexes
                (artifact_id,owner_id,case_id,model,dimensions,chunk_count)
                VALUES (%s,%s,%s,%s,%s,%s)
                ON CONFLICT(artifact_id) DO UPDATE SET model=EXCLUDED.model,
                dimensions=EXCLUDED.dimensions,chunk_count=EXCLUDED.chunk_count,indexed_at=now()""",
                (artifact.pk, artifact.case.owner_id, artifact.case_id, self.model, self.dimensions, len(batch)))
            conn.execute('DELETE FROM scamcheck_attachment_vectors WHERE artifact_id=%s', (artifact.pk,))
            with conn.cursor() as cursor:
                cursor.executemany("""INSERT INTO scamcheck_attachment_vectors
                    (artifact_id,evidence_id,start_offset,embedding) VALUES (%s,%s,%s,%s)""",
                    [(artifact.pk, evidence_id, offset, Vector(vector))
                     for (evidence_id, offset, _), vector in zip(batch, vectors)])

    def retrieve(self, case, text):
        from pgvector import Vector
        from pgvector.psycopg import register_vector

        scope = [case.owner_id, case.pk, self.model, self.dimensions]
        filter_sql = '''i.owner_id=%s AND i.case_id=%s AND i.model=%s AND i.dimensions=%s
            AND i.chunk_count>0'''
        with self.connect(readonly=True) as conn:
            conn.execute("SET LOCAL statement_timeout='300ms'")
            ready = conn.execute(
                'SELECT 1 FROM scamcheck_attachment_indexes i WHERE ' + filter_sql + ' LIMIT 1', scope,
            ).fetchone()
            if not ready:
                return {}
            vectors = embed_texts([trim_tokens(embedding_question(text), 384)], timeout=QUERY_TIMEOUT)
            if not vectors:
                return {}
            validate_vectors(vectors, self.dimensions)
            register_vector(conn)
            rows = conn.execute("""WITH eligible AS MATERIALIZED (
                SELECT v.evidence_id, v.start_offset, v.embedding
                FROM scamcheck_attachment_vectors v JOIN scamcheck_attachment_indexes i USING (artifact_id)
                WHERE """ + filter_sql + """)
                SELECT evidence_id,start_offset,embedding <=> %s AS distance
                FROM eligible ORDER BY distance,evidence_id,start_offset LIMIT 12""",
                (*scope, Vector(vectors[0]))).fetchall()
        hits = {}
        for evidence_id, offset, _ in rows:
            hits.setdefault(evidence_id, offset)
        return hits


def semantic_hits(case, question):
    if not enabled() or not question.strip():
        return {}
    store = AttachmentVectorStore.configured()
    if not store.dsn:
        return {}
    try:
        return store.retrieve(case, question)
    except Exception as exc:
        # Existing lexical results remain available when the optional path fails.
        logger.info('Attachment semantic retrieval fell back (%s)', type(exc).__name__)
        return {}


def index_attachment(store, artifact):
    rows = source_rows(artifact)
    if len(list(rows[:MIN_SEGMENTS])) < MIN_SEGMENTS:
        store.replace_attachment(artifact, [], [])
        return 0
    batch = list(islice(chunks(rows.iterator(chunk_size=128)), MAX_CHUNKS))
    vectors = embed_texts([piece for _, _, piece in batch])
    if not vectors:
        return 0
    if not Artifact.objects.filter(pk=artifact.pk, case_id=artifact.case_id).exists():
        return 0
    store.replace_attachment(artifact, batch, vectors)
    return len(batch)
