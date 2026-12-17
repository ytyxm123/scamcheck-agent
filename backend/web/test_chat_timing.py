from datetime import timedelta
import json
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils.timezone import now
from rest_framework.test import APIClient

from web.models.scamcheck import InvestigationCase, InvestigationJob


class ChatTimingTests(TestCase):
    def test_active_and_terminal_timestamps_use_the_same_reply(self):
        user = User.objects.create_user(username='chat-timing')
        case = InvestigationCase.objects.create(owner=user)
        client = APIClient()
        client.force_authenticate(user)
        base = f'/api/scamcheck/cases/{case.pk}/'
        reply = client.post(base+'turns/', {'message':'你好','request_id':str(uuid4())}, format='json')
        self.assertEqual(reply.status_code, 202)
        data = reply.data['job']
        job = InvestigationJob.objects.get(pk=data['job_id'])
        self.assertEqual(data['response_message_id'], job.response_message_id)
        self.assertEqual(data['created_at'], job.created_at.isoformat())
        self.assertIsNone(data['finished_at'])

        finished = now() + timedelta(seconds=2)
        InvestigationJob.objects.filter(pk=job.pk).update(status='completed', updated_at=finished)
        terminal = client.get(base).data['jobs'][0]
        self.assertEqual(terminal['finished_at'], finished.isoformat())
        response = client.post(f'/api/scamcheck/jobs/{job.pk}/chat-events/')
        try:
            events = [json.loads(line.decode()[6:]) for line in response.streaming_content
                      if line.startswith(b'data: {')]
        finally:
            response.close()
        end = next(item for item in events if item['type']=='message_done')
        self.assertEqual(end['finished_at'], terminal['finished_at'])
        self.assertEqual(end['created_at'], terminal['created_at'])
        self.assertEqual(end['response_message_id'], job.response_message_id)
