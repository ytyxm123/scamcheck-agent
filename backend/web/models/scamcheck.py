import uuid
from django.db import models
from django.contrib.auth.models import User


class InvestigationCase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=120, default='新的信息核验')
    state = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class CaseMessage(models.Model):
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=12)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    request_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=16, default='completed')
    metadata = models.JSONField(default=dict)
    artifacts = models.ManyToManyField('Artifact', blank=True, related_name='messages')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['case','request_id'],name='case_message_request_unique')]


class Artifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='artifacts')
    artifact_type = models.CharField(max_length=20)
    original_filename = models.CharField(max_length=200)
    mime_type = models.CharField(max_length=100)
    file_hash = models.CharField(max_length=64)
    storage_name = models.CharField(max_length=200, blank=True)
    extraction_status = models.CharField(max_length=20, default='pending')
    extracted_text = models.TextField(blank=True)
    structured_content = models.JSONField(default=dict)
    extraction_engine = models.CharField(max_length=100, blank=True)
    error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['case','file_hash'], name='case_artifact_hash_unique')]


class ExtractedSegment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name='segments')
    text = models.TextField()
    page_number = models.PositiveIntegerField(null=True)
    paragraph_index = models.PositiveIntegerField(default=0)
    bounding_box = models.JSONField(null=True)
    source_type = models.CharField(max_length=30)
    extraction_confidence = models.FloatField(null=True)
    location = models.JSONField(default=dict)


class Evidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='evidence')
    artifact = models.ForeignKey(Artifact, null=True, on_delete=models.SET_NULL)
    invocation = models.ForeignKey('ToolInvocation', null=True, blank=True, on_delete=models.SET_NULL, related_name='evidence')
    evidence_type = models.CharField(max_length=40)
    content = models.TextField()
    source_location = models.JSONField(default=dict)
    source_url = models.URLField(max_length=2000, blank=True)
    extraction_method = models.CharField(max_length=80)
    confidence = models.FloatField(null=True)
    verification_status = models.CharField(max_length=30, default='user_provided')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class RiskReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='reports')
    revision = models.PositiveIntegerField()
    risk_level = models.CharField(max_length=10, default='unknown')
    content = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class InvestigationJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='jobs')
    artifact = models.ForeignKey(Artifact, null=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, default='investigate')
    status = models.CharField(max_length=12, default='pending')
    progress = models.JSONField(default=list)
    checkpoint = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    trace_id = models.UUIDField(null=True)
    retry_count = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    lease_until = models.DateTimeField(null=True)
    message = models.ForeignKey(CaseMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name='jobs')
    response_message = models.ForeignKey(CaseMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name='response_jobs')
    cancel_requested = models.BooleanField(default=False)


class CaseMemoryRevision(models.Model):
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='memory_revisions')
    revision = models.PositiveIntegerField()
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    reason = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)


class InvestigationPreference(models.Model):
    owner = models.OneToOneField(User, on_delete=models.CASCADE)
    concise_report = models.BooleanField(default=True)


class ToolInvocation(models.Model):
    """Committed read-only tool results survive a crash inside a Graph node.

    A running call can be retried: exactly-once external execution is NOT promised.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.CASCADE, related_name='tool_invocations')
    job = models.ForeignKey(InvestigationJob, on_delete=models.CASCADE, related_name='tool_invocations')
    signature = models.CharField(max_length=64)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12)
    status = models.CharField(max_length=12, default='running')
    arguments_hash = models.CharField(max_length=64)
    result = models.JSONField(default=dict)
    span_id = models.UUIDField(null=True)
    retry_count = models.PositiveIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=200, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['job','signature'], name='scam_tool_job_signature_unique')]
