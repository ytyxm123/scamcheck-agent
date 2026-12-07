from django.conf import settings
from django.db import models
from django.utils.timezone import now


class PracticeAttempt(models.Model):
    class Status(models.TextChoices):
        PROCESSING = 'processing'
        GRADED = 'graded'
        FAILED = 'failed'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    request_id = models.UUIDField()
    question_key = models.CharField(max_length=40)
    question_text = models.TextField()
    answer = models.TextField(max_length=4000)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PROCESSING)
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=now)
    updated_at = models.DateTimeField(default=now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'request_id'], name='unique_practice_user_request'),
        ]
        indexes = [
            models.Index(fields=['user', 'question_key', '-id'], name='practice_user_question_idx'),
            models.Index(fields=['created_at'], name='practice_created_at_idx'),
        ]


class PracticeQuestion(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=80)
    prompt = models.CharField(max_length=500)
    points = models.JSONField(default=list)


class PracticeDiscussion(models.Model):
    attempt = models.ForeignKey(PracticeAttempt, on_delete=models.CASCADE)
    request_id = models.UUIDField()
    message = models.CharField(max_length=1200)
    reply = models.TextField(blank=True)
    sources = models.JSONField(default=list)
    trace = models.ForeignKey('web.Trace', null=True, blank=True, on_delete=models.SET_NULL)
    claimed_at = models.DateTimeField(null=True, default=now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['attempt', 'request_id'], name='unique_practice_discussion_request'),
        ]
