"""ASR request/protocol regression tests. No paid provider calls."""
import asyncio
import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from web.views.friend.message.asr.asr import ASRServiceError, ASRView

MODULE = 'web.views.friend.message.asr.asr'


def event(name, **header):
    return json.dumps({'header': {'event': name, **header}})


def sentence(text, final=True, heartbeat=False):
    return json.dumps({'header': {'event': 'result-generated'}, 'payload': {'output': {
        'sentence': {'text': text, 'sentence_end': final, 'heartbeat': heartbeat}}}})


class Socket:
    def __init__(self, events):
        self.events = list(events)
        self.sent = []

    async def send(self, value):
        self.sent.append(value)

    async def recv(self):
        return self.events.pop(0)

    async def __aiter__(self):
        while self.events:
            yield self.events.pop(0)


class Connection:
    def __init__(self, socket):
        self.socket = socket

    async def __aenter__(self):
        return self.socket

    async def __aexit__(self, *args):
        pass


class ASRProtocolTests(SimpleTestCase):
    def run_protocol(self, socket):
        with patch.dict(os.environ, {'API_KEY': 'test-key', 'WSS_URL': 'wss://example.invalid',
                'ASR_MODEL': 'paraformer-realtime-v2', 'ASR_API_KEY': '', 'ASR_WSS_URL': ''}), \
                patch(MODULE + '.websockets.connect', return_value=Connection(socket)):
            return asyncio.run(ASRView().run_asr_tasks(b'\x00\x00' * 32))

    def test_paraformer_protocol_collects_only_final_sentences(self):
        socket = Socket([event('task-started'), sentence('临时', final=False),
                         sentence('心跳', heartbeat=True), sentence('你好。'), sentence('今天天气如何？'),
                         event('task-finished')])
        self.assertEqual(self.run_protocol(socket), '你好。今天天气如何？')
        request = json.loads(socket.sent[0])
        self.assertEqual(request['payload']['model'], 'paraformer-realtime-v2')
        self.assertEqual(request['payload']['parameters'], {'sample_rate': 16000, 'format': 'pcm'})
        self.assertEqual(json.loads(socket.sent[-1])['header']['action'], 'finish-task')

    def test_startup_failure_does_not_send_audio(self):
        socket = Socket([event('task-failed', error_code='InvalidParameter')])
        with self.assertRaises(ASRServiceError) as raised:
            self.run_protocol(socket)
        self.assertEqual(raised.exception.code, 'InvalidParameter')
        self.assertFalse(any(isinstance(value, bytes) for value in socket.sent))

    def test_failure_during_recognition_is_not_silently_returned_as_text(self):
        socket = Socket([event('task-started'), event('task-failed', error_code='AllocationQuota.FreeTierOnly')])
        with self.assertRaises(ASRServiceError) as raised:
            self.run_protocol(socket)
        self.assertIn('额度', raised.exception.user_message)

    def test_connection_end_without_finished_event_is_not_success(self):
        with self.assertRaises(ASRServiceError):
            asyncio.run(ASRView().asr_receiver(Socket([sentence('半句') ])))

    def test_missing_credentials_fail_before_connecting(self):
        with patch.dict(os.environ, {'API_KEY': '', 'ASR_API_KEY': ''}), \
                patch(MODULE + '.websockets.connect') as connect:
            with self.assertRaises(ASRServiceError):
                asyncio.run(ASRView().run_asr_tasks(b'\x00\x00'))
            connect.assert_not_called()


class ASREndpointTests(SimpleTestCase):
    def request(self, content=b'\x00\x00' * 32, authenticated=True):
        data = {} if content is None else {'audio': SimpleUploadedFile('voice.pcm', content)}
        request = APIRequestFactory().post('/api/friend/message/asr/asr/', data, format='multipart')
        if authenticated:
            force_authenticate(request, user=SimpleNamespace(is_authenticated=True))
        return ASRView.as_view()(request)

    def test_success(self):
        with patch.object(ASRView, 'run_asr_tasks', new=AsyncMock(return_value='  你好  ')):
            response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['text'], '你好')

    def test_empty_speech_is_an_explicit_retry_message(self):
        with patch.object(ASRView, 'run_asr_tasks', new=AsyncMock(return_value='')):
            response = self.request()
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data['code'], 'NoSpeechDetected')

    def test_invalid_audio_does_not_contact_provider(self):
        with patch.object(ASRView, 'run_asr_tasks', new=AsyncMock()) as run:
            for content in [None, b'', b'\x00']:
                self.assertEqual(self.request(content).status_code, 400)
            run.assert_not_called()

    def test_oversized_audio_is_rejected(self):
        with patch(MODULE + '.MAX_AUDIO_BYTES', 8):
            self.assertEqual(self.request(b'\x00' * 10).status_code, 413)

    def test_upstream_failures_are_handled_without_500_or_secret_leaks(self):
        for error, status in [(ASRServiceError('InvalidParameter'), 503), (TimeoutError(), 504),
                              (OSError('private-error'), 503), (ValueError('secret-key'), 502)]:
            with patch.object(ASRView, 'run_asr_tasks', new=AsyncMock(side_effect=error)):
                response = self.request()
            self.assertEqual(response.status_code, status)
            self.assertNotIn('secret-key', str(response.data))
            self.assertNotIn('private-error', str(response.data))

    def test_authentication_is_required(self):
        self.assertEqual(self.request(authenticated=False).status_code, 401)
