"""Index parsed documents in a process independent of the chat worker."""
import os
import time
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import now
from django.utils.dateparse import parse_datetime

from web.models.scamcheck import Artifact
from web.scamcheck.attachment_vectors import AttachmentVectorStore, enabled, index_attachment


class Command(BaseCommand):
    help = 'Build scoped pgvector indexes for parsed ScamCheck documents.'

    def add_arguments(self, parser):
        parser.add_argument('--watch', action='store_true')
        parser.add_argument('--case-id')
        parser.add_argument('--created-after', default=os.getenv('SCAMCHECK_ATTACHMENT_INDEX_FROM'))

    def handle(self, *, watch, case_id, created_after, **options):
        if not enabled():
            raise CommandError('Set SCAMCHECK_ATTACHMENT_VECTORS=1 to enable attachment embeddings.')
        store = AttachmentVectorStore.configured()
        if not store.dsn:
            raise CommandError('Configure SCAMCHECK_PGVECTOR_DSN.')
        cutoff = parse_datetime(created_after) if created_after else None
        if created_after and (cutoff is None or cutoff.utcoffset() is None):
            raise CommandError('--created-after must be an ISO timestamp with timezone.')
        store.initialize()
        while True:
            try:
                store.prune()
                indexed = store.indexed()
                pending = Artifact.objects.filter(artifact_type='document', extraction_status='completed')
                if case_id:
                    pending = pending.filter(case_id=case_id)
                else:
                    pending = pending.filter(created_at__gte=now() - timedelta(hours=24))
                    if cutoff is not None:
                        pending = pending.filter(created_at__gte=cutoff)
                pending = pending.select_related('case').order_by('created_at', 'pk')
                processed = 0
                for artifact in pending.iterator(chunk_size=32):
                    if artifact.pk in indexed:
                        continue
                    count = index_attachment(store, artifact)
                    processed += 1
                    self.stdout.write(f'Indexed document segments: {count}')
                    if watch and processed >= 2:
                        break
            except Exception as exc:
                if not watch:
                    raise CommandError(f'Attachment indexing failed ({type(exc).__name__})') from None
                self.stderr.write(f'Attachment indexing will retry ({type(exc).__name__})')
            if not watch:
                break
            time.sleep(10)
