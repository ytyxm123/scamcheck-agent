"""RAG regression and real PostgreSQL integration, not model benchmarks.

Set SCAMCHECK_PGVECTOR_TEST_DSN to a dedicated app DB. Every integration
test uses a unique collection; existing knowledge and other collections stay.
"""
import math
import os
import uuid
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase

from web.scamcheck import rag
from web.scamcheck.pgvector_store import PGVectorStore, VectorIndexMismatch, corpus_hash, validate_vectors


class VectorValidationTests(SimpleTestCase):
    def test_invalid_dimensions_and_values(self):
        for vectors, dimensions in [([[1]], 0), ([[1]], 2001), ([[1]], 2),
                                    ([[float('nan'), 1]], 2), ([[float('inf'), 1]], 2),
                                    ([[0, 0]], 2), ([['x', 1]], 2)]:
            with self.subTest(dimensions=dimensions), self.assertRaises(ValueError):
                validate_vectors(vectors, dimensions)

    def test_nonzero_negative_values_are_valid(self):
        validate_vectors([[-1, 0, 2]], 3)

    def test_hash_ignores_document_order_but_detects_content_change(self):
        docs = [{'document_id': 'a', 'content': 'one'}, {'document_id': 'b', 'content': 'two'}]
        self.assertEqual(corpus_hash(docs), corpus_hash(list(reversed(docs))))
        self.assertNotEqual(corpus_hash(docs), corpus_hash([{**docs[0], 'content': 'changed'}, docs[1]]))

    def test_credentials_not_in_store_repr(self):
        self.assertNotIn('private-value', repr(PGVectorStore('private-value', 1024, 'test')))

    def test_duplicate_ids_fail_before_database_access(self):
        docs = [{'document_id': 'a'}, {'document_id': 'a'}]
        with patch.object(PGVectorStore, 'connect') as connect, self.assertRaises(ValueError):
            PGVectorStore('', 2, 'test').replace(docs, [[1, 0], [0, 1]])
        connect.assert_not_called()


class RagFallbackTests(SimpleTestCase):
    def test_missing_configuration_uses_bm25_without_embedding_call(self):
        with patch.object(PGVectorStore, 'configured', return_value=PGVectorStore('', 1024, 'test')), patch.object(rag, 'embed_texts') as embed:
            result = rag.search('招聘培训费')
        self.assertEqual(result['mode'], 'bm25')
        self.assertEqual(result['vector_search']['status'], 'not_configured')
        self.assertTrue(result['documents']); embed.assert_not_called()

    def test_database_error_degrades_without_leaking_connection(self):
        with patch.object(PGVectorStore, 'configured', return_value=PGVectorStore('private-connection', 1024, 'test')), patch.object(rag, 'embed_texts', return_value=[[1] * 1024]), patch.object(PGVectorStore, 'search', side_effect=RuntimeError('private-connection')):
            result = rag.search('培训费')
        self.assertEqual(result['mode'], 'bm25')
        self.assertEqual(result['fallback_error'], 'RuntimeError')
        self.assertEqual(result['vector_search']['status'], 'unavailable')
        self.assertNotIn('private-connection', str(result))

    def test_disabled_embedding_is_explicit(self):
        with patch.object(PGVectorStore, 'configured', return_value=PGVectorStore('configured', 1024, 'test')), patch.object(rag, 'embed_texts', return_value=None):
            result = rag.search('招聘')
        self.assertEqual(result['mode'], 'bm25')
        self.assertEqual(result['vector_search']['status'], 'embedding_disabled')

    def test_rrf_combines_database_order_and_lexical_rank(self):
        docs = rag.documents(); row = {'document_id': docs[-1]['document_id'], 'cosine_distance': .1}
        with patch.object(PGVectorStore, 'configured', return_value=PGVectorStore('configured', 1024, 'test')), patch.object(rag, 'embed_texts', return_value=[[1] * 1024]), patch.object(PGVectorStore, 'search', return_value=[row]):
            result = rag.search(docs[0]['content'])
        self.assertEqual(result['mode'], 'bm25_pgvector_rrf')
        hit = next(d for d in result['documents'] if d['document_id'] == row['document_id'])
        self.assertGreater(hit['rrf_score'], 1 / 61)
        self.assertEqual(result['vector_search']['candidates'], [row])
        self.assertFalse(result['reranker']['available'])


@skipUnless(os.getenv('SCAMCHECK_PGVECTOR_TEST_DSN'), 'Dedicated PostgreSQL test DSN not set')
class RealPGVectorTests(SimpleTestCase):
    def setUp(self):
        self.store = PGVectorStore(os.environ['SCAMCHECK_PGVECTOR_TEST_DSN'], 1024, 'integration-vector-v1', 'test_' + uuid.uuid4().hex)
        self.docs = [{'document_id': 'a', 'content': 'alpha'}, {'document_id': 'b', 'content': 'beta'}, {'document_id': 'c', 'content': 'gamma'}]
        self.vectors = [[1., 0.] + [0.] * 1022, [0., 1.] + [0.] * 1022, [1., 1.] + [0.] * 1022]
        self.addCleanup(self.cleanup_collection, self.store.collection)
        self.store.replace(self.docs, self.vectors)

    def cleanup_collection(self, collection):
        with self.store.connect() as conn:
            conn.execute('DELETE FROM scamcheck_vector_collections WHERE collection=%s', (collection,))

    def test_cosine_order_and_distances_match_independent_python(self):
        query = [1., .2] + [0.] * 1022
        def distance(v):
            return 1 - sum(a * b for a, b in zip(query, v)) / (math.sqrt(sum(a * a for a in query)) * math.sqrt(sum(b * b for b in v)))
        expected = sorted(zip(self.docs, self.vectors), key=lambda item: distance(item[1]))
        rows = self.store.search(query, self.docs)
        self.assertEqual([r['document_id'] for r in rows], [d['document_id'] for d, v in expected])
        for row, (doc, vector) in zip(rows, expected): self.assertAlmostEqual(row['cosine_distance'], distance(vector), places=6)

    def test_stale_corpus_is_rejected(self):
        changed = [{**self.docs[0], 'content': 'changed'}, *self.docs[1:]]
        with self.assertRaises(VectorIndexMismatch): self.store.search(self.vectors[0], changed)

    def test_wrong_embedding_model_is_rejected(self):
        other = PGVectorStore(self.store.dsn, 1024, 'different-model', self.store.collection)
        with self.assertRaises(VectorIndexMismatch): other.search(self.vectors[0], self.docs)

    def test_failed_replace_rolls_back_deleted_vectors_and_metadata(self):
        # NOT NULL fails on INSERT after metadata UPDATE and collection DELETE.
        from psycopg.errors import NotNullViolation
        invalid = [{'document_id': None, 'content': 'invalid identifier'}]
        with self.assertRaises(NotNullViolation): self.store.replace(invalid, self.vectors[:1])
        rows = self.store.search(self.vectors[0], self.docs)
        self.assertEqual(len(rows), 3)

    def test_collections_are_isolated_and_strings_parameterized(self):
        name = "test_'quoted_" + uuid.uuid4().hex
        self.addCleanup(self.cleanup_collection, name)
        other = PGVectorStore(self.store.dsn, 1024, self.store.model, name)
        other.replace([{'document_id': 'other', 'content': 'separate'}], [self.vectors[1]])
        self.assertEqual(other.search(self.vectors[0], [{'document_id': 'other', 'content': 'separate'}])[0]['document_id'], 'other')
        self.assertEqual(len(self.store.search(self.vectors[0], self.docs)), 3)

    def test_invalid_update_preserves_committed_collection(self):
        with self.assertRaises(ValueError): self.store.replace(self.docs, [[0] * 1024] * 3)
        self.assertEqual(self.store.search(self.vectors[0], self.docs)[0]['document_id'], 'a')

    def test_successful_replacement_removes_stale_rows(self):
        self.store.replace(self.docs[:1], self.vectors[:1])
        self.assertEqual(len(self.store.search(self.vectors[0], self.docs[:1])), 1)

    def test_dimension_change_requires_explicit_migration(self):
        wrong = PGVectorStore(self.store.dsn, 2, self.store.model, self.store.collection)
        with self.assertRaises(VectorIndexMismatch): wrong.replace(self.docs[:1], [[1, 0]])
        self.assertEqual(len(self.store.search(self.vectors[0], self.docs)), 3)
