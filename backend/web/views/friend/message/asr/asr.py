"""Bounded PCM uploads to Paraformer; no raw audio or credentials in logs."""
import asyncio
import json
import logging
import os
import re
import uuid

import websockets
from websockets.exceptions import WebSocketException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)
DEFAULT_ASR_MODEL = 'paraformer-realtime-v2'
MAX_AUDIO_BYTES = 16000 * 2 * 60  # mono PCM16, 16 kHz, at most one minute
ASR_TIMEOUT = 45


class ASRServiceError(RuntimeError):
    def __init__(self, code):
        value = str(code or 'ASRTaskFailed')
        self.code = value if re.fullmatch(r'[\w.-]{1,100}', value) else 'ASRTaskFailed'
        super().__init__(self.code)

    @property
    def user_message(self):
        if any(value in self.code.lower() for value in ('quota', 'freetier', 'balance')):
            return '语音识别额度不足或已到期，请检查服务商额度；可继续使用文字输入。'
        if self.code in ('ConfigurationError', 'InvalidParameter', 'InvalidApiKey', 'AccessDenied'):
            return '语音识别配置或权限异常，请联系管理员检查模型、密钥与服务地域。'
        return '语音识别服务暂时不可用，请稍后重试或使用文字输入。'


class ASRView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        audio = request.FILES.get('audio')
        if audio is None:
            return Response({'result': '请提供音频文件。'}, status=400)
        if audio.size > MAX_AUDIO_BYTES:
            return Response({'result': '单次语音不能超过一分钟，请分段输入。'}, status=413)
        pcm_data = audio.read(MAX_AUDIO_BYTES + 1)
        if not pcm_data or len(pcm_data) % 2:
            return Response({'result': '音频为空或格式不正确，请重新录音。'}, status=400)
        if len(pcm_data) > MAX_AUDIO_BYTES:
            return Response({'result': '单次语音不能超过一分钟，请分段输入。'}, status=413)
        try:
            text = asyncio.run(self.run_asr_tasks(pcm_data))
        except ASRServiceError as error:
            logger.warning('asr_service_failed code=%s', error.code)
            return Response({'result': error.user_message, 'code': error.code}, status=503)
        except TimeoutError:
            logger.warning('asr_timeout')
            return Response({'result': '语音识别超时，请稍后重试。', 'code': 'ASRTimeout'}, status=504)
        except (WebSocketException, OSError) as error:
            logger.warning('asr_connection_failed type=%s', type(error).__name__)
            return Response({'result': '无法连接语音识别服务，请稍后重试。',
                             'code': 'ASRConnectionFailed'}, status=503)
        except Exception as error:
            logger.error('asr_unexpected_error type=%s', type(error).__name__)
            return Response({'result': '语音识别暂时失败，请重试或使用文字输入。',
                             'code': 'ASRFailed'}, status=502)
        if not text.strip():
            return Response({'result': '未识别到有效语音，请靠近麦克风重新说话。',
                             'code': 'NoSpeechDetected'}, status=422)
        return Response({'result': 'success', 'text': text.strip()})

    @staticmethod
    def event(message):
        try:
            data = json.loads(message)
            header = data['header']
            if header['event'] == 'task-failed':
                raise ASRServiceError(header.get('error_code'))
            return header['event'], data
        except (ValueError, KeyError, TypeError) as error:
            raise ASRServiceError('InvalidServiceResponse') from error

    async def asr_sender(self, pcm_data, ws, task_id):
        for offset in range(0, len(pcm_data), 3200):
            await ws.send(pcm_data[offset:offset + 3200])
            await asyncio.sleep(0.01)
        await ws.send(json.dumps({'header': {'action': 'finish-task', 'task_id': task_id,
                                             'streaming': 'duplex'}, 'payload': {'input': {}}}))

    async def asr_receiver(self, ws):
        sentences = []
        async for message in ws:
            event, data = self.event(message)
            if event == 'result-generated':
                sentence = data.get('payload', {}).get('output', {}).get('sentence', {})
                if sentence.get('sentence_end') and not sentence.get('heartbeat'):
                    text = sentence.get('text')
                    if isinstance(text, str):
                        sentences.append(text)
            elif event == 'task-finished':
                return ''.join(sentences)
        raise ASRServiceError('IncompleteResponse')

    async def run_asr_tasks(self, pcm_data):
        key = os.getenv('ASR_API_KEY') or os.getenv('API_KEY')
        url = os.getenv('ASR_WSS_URL') or os.getenv('WSS_URL')
        model = os.getenv('ASR_MODEL', DEFAULT_ASR_MODEL)
        if not key or not url or not url.startswith('wss://') or not model.startswith('paraformer-'):
            raise ASRServiceError('ConfigurationError')
        task_id = uuid.uuid4().hex
        async with asyncio.timeout(ASR_TIMEOUT):
            async with websockets.connect(url, additional_headers={'Authorization': f'Bearer {key}'},
                                          open_timeout=8, close_timeout=3, max_size=1024 * 1024) as ws:
                await ws.send(json.dumps({
                    'header': {'action': 'run-task', 'task_id': task_id, 'streaming': 'duplex'},
                    'payload': {'model': model, 'parameters': {'sample_rate': 16000, 'format': 'pcm'},
                                'input': {}, 'task': 'asr', 'task_group': 'audio', 'function': 'recognition'},
                }))
                async with asyncio.timeout(10):
                    while True:
                        event, _ = self.event(await ws.recv())
                        if event == 'task-started':
                            break
                        if event == 'task-finished':
                            raise ASRServiceError('IncompleteResponse')
                tasks = [asyncio.create_task(self.asr_sender(pcm_data, ws, task_id)),
                         asyncio.create_task(self.asr_receiver(ws))]
                try:
                    _, text = await asyncio.gather(*tasks)
                    return text
                finally:
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
