import json
from django.core.management.base import BaseCommand,CommandError
from web.scamcheck.rag import index_knowledge

class Command(BaseCommand):
    def handle(self,*args,**options):
        try:self.stdout.write(json.dumps(index_knowledge(),ensure_ascii=False))
        except Exception as exc:raise CommandError('知识索引构建失败：'+type(exc).__name__) from None
