class GenerationCancelled(Exception):pass

def check_cancel(job):
    if job.kind!='chat':return
    from web.models.scamcheck import InvestigationJob
    if InvestigationJob.objects.filter(pk=job.pk,cancel_requested=True).exists():raise GenerationCancelled()
