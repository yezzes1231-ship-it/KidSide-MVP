"""正式版逐字认读回归，使用合成话轮。"""
import unittest
from pypinyin import lazy_pinyin
from backend.materials import hanzi
from backend.reading import review
from backend.reading.early_attempts import recover
from backend.reading.evidence import build
from backend.reading.assessment import KNOWN, HELP, CHECK, judge


def conversation(target,lines,kind='word'):
    units=[dict(id=i,text=t,syllables=[[c,py,1] for c,py in zip(t,lazy_pinyin(t))])
           for i,t in enumerate(target.split())]
    seg=dict(start_ms=0,end_ms=3000*len(lines),index=1,audio_group=dict(type=kind,units=units))
    rows=[]
    for i,(speaker,text) in enumerate(lines):
        role={'c':'孩子','p':'家长','?':'未分离'}[speaker]
        words=[dict(start=i*3000+j*170,end=i*3000+j*170+160,text=ch) for j,ch in enumerate(hanzi(text))]
        rows.append(dict(block=1,speaker_id=speaker,role=role,speakerLabel=role,text=text,
                         words=words,start_ms=i*3000,end_ms=i*3000+2700))
    return build(seg,rows)


def results(g):
    judge(dict(segments=[g]))
    return [p['assessment']['status'] for p in g['positions']]


class TestAssessment(unittest.TestCase):
    def test_complete_interactions(self):
        for kind in ('character','word','sentence'):
            for lines,expected in [
                ([('c','不知道'),('p','你再看看'),('c','树')],KNOWN),
                ([('p','树'),('c','树')],HELP),
                ([('c','树'),('p','树'),('c','不知道'),('p','跟我读，树')],KNOWN),
                ([('c','树'),('p','不对，应该读树'),('c','树')],HELP),
                ([('c','树'),('p','不对，再想想'),('c','树')],KNOWN),
                ([('p','树')],CHECK),([('?','树')],CHECK),
            ]:
                with self.subTest(kind=kind,lines=lines):
                    self.assertEqual(results(conversation('树',lines,kind)),[expected])

    def test_partial_cues_and_restarts(self):
        self.assertEqual(results(conversation('白云朵朵',[('p','白云'),('c','白云朵朵')])),
                         [HELP,HELP,KNOWN,KNOWN])
        self.assertEqual(results(conversation('开小车 开小船',[('c','开小船'),('p','开小'),('c','开小车')])),
                         [KNOWN]*6)
        self.assertEqual(results(conversation('小鸟在唱歌',[('c','小小鸟小鸟小鸟在唱歌')])),[KNOWN]*5)
        self.assertEqual(results(conversation('小鸟在唱歌',[('c','今天小鸟在唱歌')])),[CHECK]*5)

    def test_prompt_scope(self):
        for before,after,expected in [
            ('白云，这个字怎么读','白云朵朵',[HELP,HELP,KNOWN,KNOWN]),
            ('白云朵朵','跟我读，白云朵朵',[KNOWN]*4)
        ]:
            roles='pc' if expected[0]==HELP else 'cp'
            self.assertEqual(results(conversation('白云朵朵',list(zip(roles,(before,after))))),expected)
        self.assertEqual(results(conversation('白 白云',[('c','白'),('p','白'),('c','白云')])),[KNOWN]*3)
        self.assertEqual(results(conversation('山',[('c','山'),('p','不对，是山')])),[HELP])
        self.assertEqual(results(conversation('小山坡',[('c','小河坡'),('p','是山'),('c','山')])),
                         [KNOWN,HELP,KNOWN])

    def test_delayed_follow_up(self):
        for prompt,want in [('这个字怎么读？',KNOWN),('应该读天。',HELP)]:
            g=conversation('蓝蓝的天上有云',[('c','蓝蓝的大上有云。'),('p',prompt),('c','天。')],'sentence')
            self.assertEqual(results(g),[KNOWN]*3+[want]+[KNOWN]*3)
        g=conversation('绿叶',[('p','绿叶'),('c','绿叶')])
        g['asr'][1]['start']=0
        for p in g['positions']:
            p['links'][1].update(start=0,end=400)
        self.assertEqual(results(g),[CHECK,CHECK])
        self.assertEqual(len(review.windows(g)),1)

    def test_unresolved(self):
        g=conversation('山上有羊',[('c','山上有羊'),('p','对了'),('c','山上有羊'),('p','应该读羊')])
        self.assertEqual(results(g),[KNOWN]*4)
        g=conversation('小花猫',[('c','小冬猫')])
        self.assertEqual(results(g),[KNOWN,CHECK,KNOWN])
        self.assertEqual(g['asr'][0]['text'],'小冬猫')
        g['asr'][0]['end']=g['end']=50000
        self.assertFalse(review.windows(g))
        self.assertFalse(g['positions'][1]['assessment']['reviewable'])


class TestSequenceAlignment(unittest.TestCase):
    def test_insertions_preserve_real_offsets(self):
        for target,spoken,skipped in [
            ('小牛吃草地','小牛也吃草地',2),
            ('红花开在山上','红花开在高山上',4),
            ('东 南 西 北','东南和西北',2),
            ('青山 绿水','青山和绿水',2)
        ]:
            g=conversation(target,[('c',spoken),('p',target.replace(' ',''))])
            self.assertEqual(results(g),[KNOWN]*len(g['positions']))
            self.assertEqual(g['asr'][0]['text'],spoken)
            offsets=[next(l['offset'] for l in p['links'] if l['turn']==0) for p in g['positions']]
            self.assertEqual(offsets,[i for i in range(len(spoken)) if i!=skipped])
            self.assertEqual(g['asr'][0]['insertions'][0]['text'],spoken[skipped])

    def test_dont_supply_missing_characters(self):
        g=conversation('晴空万里',[('c','晴空里')])
        self.assertEqual(results(g)[2],CHECK)
        for spoken,want in [('民东西',KNOWN),('鱼东西',CHECK)]:
            g=conversation('山 明 东 西 北',[('p','北，'),('p','这是什么字？'),('c','山'),('c',spoken),('c','北')])
            self.assertEqual(results(g),[KNOWN,want,KNOWN,KNOWN,KNOWN])
            self.assertEqual(g['asr'][3]['text'],spoken)
        self.assertEqual(results(conversation('云 朵',[('p','朵'),('c','云'),('c','朵')])),[KNOWN,HELP])

    def test_prompt_scope(self):
        g=conversation('飞鸟 飞鱼',[('c','飞，飞了。'),('p','飞鸟'),('c','飞鸟')])
        self.assertEqual(results(g),[KNOWN,HELP,CHECK,CHECK])
        g=conversation('飞鸟 飞鱼',[('c','飞。')])
        self.assertEqual(results(g),[CHECK]*4)

    def test_feedback_after_question(self):
        for reply,want in [('追，对了。',KNOWN),('追。',CHECK),('不对，应该读追。',HELP)]:
            g=conversation('小猫追蝴蝶',[('c','小猫飞蝴蝶'),('p','小猫，这个是'),('c','飞'),('p',reply)])
            self.assertEqual(results(g),[KNOWN,KNOWN,want,KNOWN,KNOWN])

def simulate(lines, *, previous=None, shared=False, gap=0, items=('小鸟飞上树梢',), original=0):
    rows = [dict(start_ms=1000*i, end_ms=1000*i+800, text=line)
            for i,line in enumerate(lines)]
    rows[-1]['start_ms'] += gap
    rows[-1]['end_ms'] += gap
    start = rows[-1]['start_ms'] - 100
    seg = dict(original_window_ms=[original,rows[-1]['end_ms']], start_ms=start,
               end_ms=rows[-1]['end_ms'], shared_audio=shared,
               audio_group=dict(units=[dict(text=t) for t in items]))
    recover(seg, rows, previous)
    return seg


class TestEarlyAttempts(unittest.TestCase):
    def test_retry(self):
        seg = simulate(['小小鸟飞','小鸟非','接着读','小鸟回到树梢','小鸟飞上树梢'])
        self.assertEqual(seg['start_ms'],0)
        self.assertEqual([r['source'] for r in seg['early_attempts']],[0,1,3])
        self.assertEqual(seg['split_start_ms'],3900)

    def test_no_unrelated_speech(self):
        for lines in [['小鸟飞','先喝水','小鸟飞上树梢'],['小鸟呀','小鸟飞上树梢'],
                      ['小','小鸟飞上树梢'],['再看这里','小鸟飞上树梢']]:
            self.assertNotIn('early_attempts',simulate(lines))
        for options in [dict(shared=True),dict(gap=6000),dict(previous=dict(end_ms=800,text='上一组'))]:
            self.assertNotIn('early_attempts',simulate(['小鸟飞','小鸟飞上树梢'],**options))
        self.assertEqual(simulate(['上一组','小鸟飞','小鸟飞上树梢'],
                                   previous=dict(end_ms=950,text='上一组'))['start_ms'],950)

    def test_dialogue_before_candidate(self):
        for target in ('风','微风','微风吹过'):
            with self.subTest(target=target):
                seg = simulate(['不知道，'+target,'嗯',target,'什么'+target+'呢',
                                '请用'+target+'造句',target], items=[target,'山'], original=1800)
                self.assertEqual(seg['start_ms'],0)
                self.assertEqual([r['source'] for r in seg['early_attempts']],[0,2])

    def test_single_item_needs_independent_evidence(self):
        for lines in [['今天风很大','风'],['风','喝水','风'],['风','山','风'],
                      ['风','和我聊聊天吧','风'],['风','下课了','今天结束了','风']]:
            self.assertNotIn('early_attempts', simulate(lines, items=['风','山']))
        self.assertNotIn('early_attempts',simulate(['风','风'],items=['风'],gap=6000))
        self.assertNotIn('early_attempts',simulate(['风','风'],items=['风'],
                                                  previous=dict(end_ms=800,text='风吹过')))


class TestProductionUpload(unittest.IsolatedAsyncioTestCase):
    async def test_upload_uses_interaction_evidence(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import httpx
        from backend.web_server import app, api
        from backend.reading import pipeline
        from backend.split import qwen_transcribe as asr

        raw = [dict(begin_time=a, end_time=b, speaker_id=s, text=line, words=[])
               for a,b,s,line in [(880,2600,1,'来，这是什么字？'), (2960,3840,2,'马。'),
                                   (5680,12160,2,'你哥姐来黑去出。')]]
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', KIDSIDE_ANALYZER='legacy'), \
                patch.object(api,'read_key',return_value='offline'), \
                patch.object(pipeline,'OUT',Path(tmp)/'results'), \
                patch.object(asr,'HERE',Path(tmp)), \
                patch.object(asr.stable,'probe_audio',return_value=(14000,[])), \
                patch.object(asr.subprocess,'check_output',return_value=bytes(14000*32)), \
                patch.object(asr,'request_asr',return_value=raw), \
                patch.object(pipeline.split.interaction,'_request',side_effect=ValueError('offline')), \
                patch.object(pipeline.split,'_proposals',side_effect=ValueError('offline')), \
                patch.object(pipeline.recognize,'_request') as omni:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url='http://localhost:5173') as client:
                response=await client.post('/api/analysis',
                    headers={'Origin':'http://localhost:5173','X-Local-Analysis':'1'},
                    files={'audio':('test.wav',b'simulated','audio/wav')})
            self.assertEqual(response.status_code,200,response.text[:150])
            result=response.json()
            self.assertEqual(result['decisionVersion'],pipeline.VERSION)
            self.assertEqual(result['independentCount'],8)
            self.assertEqual(result['independentCharacters'],list('马米哥姐来黑去出'))
            self.assertTrue(list(pipeline.OUT.glob('*/认读证据.json')))
            omni.assert_not_called()
