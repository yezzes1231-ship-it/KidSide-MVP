"""Offline tests for the formal Pi path. No account, model weights or private audio required."""
import asyncio
import json
import tempfile
from pathlib import Path
import unittest
import wave
from unittest.mock import patch
from uuid import uuid4

import httpx

from backend.pi import engine, speech
from backend.pi.library import background_groups
from backend.web_server import app


class PiApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch('backend.pi.runlog.LOGS',Path(tmp)))
        env = self.enterContext(patch.dict('os.environ', DEEPSEEK_API_KEY='sk-test-local-only', DASHSCOPE_API_KEY='test'))
        env.pop('KIDSIDE_ANALYZER', None)
        env.pop('KIDSIDE_PI_MODEL', None)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://127.0.0.1:8787',
            headers={'Origin':'http://localhost:5173', 'X-Local-Analysis':'1','X-Analysis-Id':str(uuid4())})
        self.addAsyncCleanup(self.client.aclose)
        self.files = {'audio':('test.wav', b'synthetic')}

    async def test_default_pipeline(self):
        def prepare(work, data, materials, **kwargs):
            with wave.open(str(work/'录音.wav'),'wb') as wav:
                wav.setparams((1,2,16000,0,'NONE',''))
                wav.writeframes(bytes(32000*8))
            return 8000, None

        async def transcribe(client,model,uri):
            if model == speech.ASR:
                return [dict(begin_time=0,end_time=4000,text='还，快，你要说还。',speaker_id=1),
                        dict(begin_time=4100,end_time=4900,text='还。',speaker_id=0)]
            return [dict(start=0,end=4,text='还，快，你要说还。',heard='not used')]

        class Process:
            returncode=0
            async def wait(self):
                return 0

            async def stream(self):
                answer=dict(objects=[['还',0.2,'独立读出','孩子先读，家长补读','character',None]])
                for i,args in enumerate([dict(action='read',file='ASR.json'),dict(action='asr')]):
                    yield json.dumps(dict(type='tool_execution_start',toolCallId=str(i),args=args)).encode()
                    yield json.dumps(dict(type='tool_execution_end',toolCallId=str(i),isError=False)).encode()
                msg=dict(role='assistant',stopReason='stop',usage=dict(output=8),
                         content=[dict(type='text',text=json.dumps(answer))])
                yield json.dumps(dict(type='message_end',message=msg)).encode()

            @property
            def stdout(self):
                return self.stream()

        async def pi(*args,**opts):
            self.assertEqual(args[args.index('--model')+1],'deepseek/deepseek-flash')
            self.assertNotIn('DASHSCOPE_API_KEY',opts['env'])
            doc=json.loads((opts['cwd']/'ASR.json').read_text())
            self.assertEqual([r['speaker_id'] for r in doc['rows']],[1,0])
            self.assertNotIn('heard',doc['transcript'][0])
            return Process()

        with (patch.object(engine,'prepare',side_effect=prepare),
              patch.object(speech,'request',side_effect=transcribe) as request,
              patch.object(engine.asyncio,'create_subprocess_exec',side_effect=pi)):
            response=await self.client.post('/api/analysis',files=self.files)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual([c.args[1] for c in request.await_args_list],[speech.ASR,speech.OMNI])
        result=response.json()
        self.assertEqual(result['independentCharacters'],['还'])
        self.assertEqual(result['pi']['usage']['output'],8)
        self.assertEqual(result['details'][0]['rows'][0]['decision'],'独立读出')

    async def test_model_resume_and_logs(self):
        ready, release = asyncio.Event(), asyncio.Event()
        async def pending(data, materials, update, **opts):
            self.assertEqual((opts['model'],opts['thinking']), ('deepseek-v4-pro','off'))
            opts['log'].write('教材匹配', candidates=[{'kind':'sentence','text':'小雨停了'}])
            ready.set()
            await release.wait()
            return {'pi':{},'independentCharacters':['雨']}
        with patch.object(engine, 'analyze', side_effect=pending) as analyze:
            start = asyncio.create_task(self.client.post('/api/analysis',files=self.files,
                data={'model':'deepseek-v4-pro','thinking':'off'}))
            await asyncio.wait_for(ready.wait(), 2)
            resume = asyncio.create_task(self.client.post('/api/analysis',headers={'X-Resume':'1'}))
            await asyncio.sleep(0)
            release.set()
            result = (await start).json()
            self.assertEqual((await resume).json(), result)
            self.assertEqual((await self.client.post('/api/analysis',headers={'X-Resume':'1'})).json(), result)
            analyze.assert_awaited_once()
            path='/api/runs/'+result['pi']['runId']
            self.assertEqual((await self.client.post(path+'/materials')).json()[0]['text'],'小雨停了')
            self.assertEqual((await self.client.post(path)).json()['summary']['status'],'完成')
            self.assertEqual((await self.client.post('/api/runs')).json()[0]['thinking'],'off')
            self.assertEqual((await self.client.post(path,headers={'Origin':'https://example.com'})).status_code,403)

    async def test_cancel(self):
        ready=asyncio.Event()

        async def pending(data,materials,update,**kwargs):
            update('reading','核对话轮',1)
            ready.set()
            await asyncio.Event().wait()
        with patch.object(engine,'analyze',side_effect=pending):
            task=asyncio.create_task(self.client.post('/api/analysis',files=self.files))
            await asyncio.wait_for(ready.wait(),2)
            self.assertEqual((await self.client.post('/api/analysis-progress')).json()['calls'],1)
            denied=await self.client.post('/api/analysis-cancel',headers={'Origin':'https://example.com'})
            self.assertEqual(denied.status_code,403)
            self.assertTrue((await self.client.post('/api/analysis-cancel')).json()['stopped'])
            self.assertEqual((await task).status_code,409)
            self.assertEqual((await self.client.post('/api/analysis-progress')).json(),{})

    async def test_explicit_revision(self):
        material = [dict(kind='word', text='小鸡')]
        with patch.object(engine, 'analyze', return_value={'reason':'测试'}) as analyze:
            valid=await self.client.post('/api/analysis',files=self.files,data={'materials':json.dumps(material)})
            self.assertEqual(valid.status_code,200)
            self.assertEqual(analyze.await_args.args[1],material)
            self.client.headers["X-Analysis-Id"]=str(uuid4())
            invalid=await self.client.post('/api/analysis',files=self.files,data={'materials':json.dumps(material*2)})
            self.assertEqual(invalid.status_code,400)
            analyze.assert_awaited_once()

    def test_paragraph(self):
        left='小鸡不吃青草，它爱吃米'
        hits=background_groups([dict(text='山羊黄牛都爱吃青草，大白马也爱吃青草。小鸡不爱吃青草，它爱吃米')])
        self.assertEqual(hits[0]['terms'],['山羊、黄牛都爱吃青草，大白马也爱吃青草。'+left])
        a,b=hits[0]['terms'][0].split('。')
        raw=json.dumps(dict(objects=[[a,0,'独立读出','先读','sentence','独'*17],
                                     [b,3,'独立读出','仅增字','sentence','独'*10]]))
        result=engine.convert(raw,6000,None,[dict(text=a+'。'+b,kind='sentence')],1)
        self.assertEqual(len(result['details']),1)
        self.assertEqual(len(result['details'][0]['rows']),27)
        self.assertEqual(result['independentCount'],18)
