import asyncio
import threading
from uuid import uuid4
from backend import progress
import unittest
from unittest.mock import patch

import httpx

from backend.web_server import app, api


class LegacyRecordingApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict('os.environ', KIDSIDE_ANALYZER='legacy'))
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url='http://localhost:5173',
            headers={'Origin': 'http://localhost:5173', 'X-Local-Analysis': '1'},
        )
        self.addAsyncCleanup(self.client.aclose)
        self.enterContext(patch.object(api, 'read_key', return_value='test'))

    async def test_audio_upload(self):
        with patch('backend.local_api.process_audio', return_value={'independentCount': 0, 'independentCharacters': []}) as process:
            response = await self.client.post('/api/analysis', files={'audio': ('test.wav', b'test', 'audio/wav')},
                                              data={'targets': '[]', 'note': ''})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['independentCount'], 0)
            args = process.call_args
            self.assertEqual(args.args[1], 'test')
            self.assertTrue(args.kwargs['online'])
            invalid = await self.client.post('/api/analysis', data={'audio': 'not a file'})
            self.assertEqual(invalid.status_code, 400)
            process.assert_called_once()

    async def test_transcript_route_removed(self):
        response = await self.client.post('/api/report-from-transcript', json={'segments': []})
        self.assertEqual(response.status_code, 404)

    async def test_progress_is_scoped_to_the_running_request(self):
        ready, release = threading.Event(), threading.Event()

        def analyze(*args, **kwargs):
            progress.stage('reading', current=2, total=5)
            progress.reading_step('feedback', kind='word')
            ready.set()
            release.wait(5)
            return {'independentCharacters': []}

        endpoint = '/api/analysis-progress'
        headers = {'X-Analysis-Id': str(uuid4())}
        upload = {'headers': headers, 'files': {'audio': ('a.wav', b'test')}}
        with patch('backend.local_api.process_audio', analyze):
            task = asyncio.create_task(self.client.post('/api/analysis', **upload))
            try:
                self.assertTrue(await asyncio.to_thread(ready.wait, 3))
                self.assertEqual((await self.client.post(endpoint, headers=headers)).json(),
                                 dict(stage='reading', current=2, total=5, step='feedback', kind='word'))
                self.assertEqual((await self.client.post(endpoint, headers={'X-Analysis-Id': str(uuid4())})).json(), {})
                self.assertEqual((await self.client.post('/api/analysis', **upload)).status_code, 409)
                denied = await self.client.post(endpoint, headers={**headers, 'Origin': 'https://example.com'})
                self.assertEqual(denied.status_code, 403)
            finally:
                release.set()
                self.assertEqual((await task).status_code, 200)
        self.assertEqual((await self.client.post(endpoint, headers=headers)).json(), {})
        with patch('backend.local_api.process_audio', side_effect=ValueError('failed')):
            self.assertEqual((await self.client.post('/api/analysis', **upload)).status_code, 502)
        self.assertEqual((await self.client.post(endpoint, headers=headers)).json(), {})
