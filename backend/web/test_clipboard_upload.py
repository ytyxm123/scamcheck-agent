"""Actual PNG/JPEG/WebP bytes through the unchanged multipart turn endpoint."""
from io import BytesIO
import tempfile
import uuid
from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase,override_settings
from rest_framework.test import APIClient
from web.models.scamcheck import InvestigationCase,CaseMessage,InvestigationJob
from web.scamcheck.files import controlled_path


class ClipboardUploadTests(TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        settings=override_settings(SCAMCHECK_PRIVATE_ROOT=temp.name)
        settings.enable();self.addCleanup(settings.disable)
        user=User.objects.create_user('clipboard-test')
        self.case=InvestigationCase.objects.create(owner=user)
        self.client=APIClient();self.client.force_authenticate(user)

    def upload(self,fmt,ext,mime,color='white'):
        out=BytesIO();Image.new('RGB',(24,24),color).save(out,fmt)
        return SimpleUploadedFile('clipboard.'+ext,out.getvalue(),content_type=mime)

    def test_three_real_image_formats_bound_to_one_text_message(self):
        files=[self.upload('PNG','png','image/png'),self.upload('JPEG','jpg','image/jpeg'),self.upload('WEBP','webp','image/webp')]
        original={f.name:f.read() for f in files}
        for f in files:f.seek(0)
        r=self.client.post(f'/api/scamcheck/cases/{self.case.id}/turns/',
            {'request_id':str(uuid.uuid4()),'message':'检查这些截图','attachments':files},format='multipart')
        self.assertEqual(r.status_code,202,r.data)
        self.assertEqual(r.data['conversation_id'],str(self.case.id))
        message=CaseMessage.objects.get(pk=r.data['message_id'])
        self.assertEqual(message.case_id,self.case.id);self.assertEqual(message.content,'检查这些截图')
        self.assertEqual(message.artifacts.count(),3)
        for artifact in message.artifacts.all():
            self.assertEqual(artifact.case_id,self.case.id)
            self.assertEqual(controlled_path(artifact.storage_name).read_bytes(),original[artifact.original_filename])
        job=InvestigationJob.objects.get(pk=r.data['job']['job_id'])
        self.assertEqual(job.message_id,message.id)
        self.assertEqual(self.case.jobs.filter(kind='parse').count(),3)
        history=self.client.get(f'/api/scamcheck/cases/{self.case.id}/').data
        self.assertEqual(len(history['messages'][0]['artifact_ids']),3)
        self.assertTrue(all(a['original_available'] for a in history['artifacts']))

    def test_same_image_bytes_deduplicate_after_server_receives_upload(self):
        a=self.upload('PNG','png','image/png');data=a.read();a.seek(0)
        b=SimpleUploadedFile('renamed.png',data,content_type='image/png')
        r=self.client.post(f'/api/scamcheck/cases/{self.case.id}/turns/',
            {'request_id':str(uuid.uuid4()),'message':'重复图片','attachments':[a,b]},format='multipart')
        self.assertEqual(r.status_code,202,r.data)
        self.assertEqual(self.case.artifacts.count(),1)
        self.assertEqual(CaseMessage.objects.get(pk=r.data['message_id']).artifacts.count(),1)

    def test_filename_mime_mismatch_is_rejected_without_partial_message(self):
        f=self.upload('JPEG','png','image/jpeg')
        r=self.client.post(f'/api/scamcheck/cases/{self.case.id}/turns/',
            {'request_id':str(uuid.uuid4()),'message':'检查截图','attachments':[f]},format='multipart')
        self.assertEqual(r.status_code,400)
        self.assertFalse(self.case.messages.exists());self.assertFalse(self.case.artifacts.exists())
