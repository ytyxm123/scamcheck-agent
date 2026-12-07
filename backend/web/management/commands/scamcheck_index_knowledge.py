from django.core.management.base import BaseCommand
from web.scamcheck.rag import index_knowledge

class Command(BaseCommand):
    def handle(self,*args,**options):
        try:self.stdout.write(str(index_knowledge()))
        except Exception as exc:self.stdout.write('BM25 fallback: '+type(exc).__name__)
