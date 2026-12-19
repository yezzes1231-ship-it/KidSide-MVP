import unittest

from backend.character_turns import reconcile_characters
from backend.materials import resolve_material


class CharacterTurns(unittest.TestCase):
    def setUp(self):
        self.units = resolve_material({}, {}, [{"start_ms": 0, "text": "跳着了你又弟妹东"}])["units"]
        self.transcript = []
        self.turns = []
        for time, role, text in [
            (11.2, 1, "跳"), (13.2, 0, "跳"), (17.36, 1, "这"), (18.4, 0, "嗯？"),
            (18.8, 1, "不知道，这"), (20.4, 0, "这"), (26.64, 0, "这里有什么字啊？"),
            (30.56, 1, "乐"), (31.44, 0, "啊，乐"), (33.28, 1, "乐"), (33.76, 0, "乐"),
            (35.2, 1, "你"), (35.92, 0, "你"), (37.68, 1, "又"), (38.32, 0, "又"),
            (39.04, 1, "弟"), (39.6, 0, "弟"), (41.92, 0, "对呀"), (43.12, 1, "妹"),
            (43.6, 0, "妹"), (48.24, 1, "东"), (48.8, 0, "对了，东和乐长得好像")]:
            self.transcript.append(dict(start=time, end=time+.5, speaker_id=role, text=text))
            self.turns.append(dict(start=time-.2, speaker="孩子" if role else "家长", text=text))
        # 确认页上只剩跳、东。盲听漏了妹，其他尝试有时间偏移。
        self.rows = [dict(start=t, character=c, pinyin=py, decision=d) for t,c,py,d in [
            (11,"跳","tiao","独立读出"), (17.1,"着","zhe","待确认"),
            (31,"了","le","提示后读出"), (32.8,"了","le","跟读"),
            (34.6,"你","mi","待确认"), (37.1,"又","you","跟读"),
            (38.5,"弟","di","提示后读出"), (47.8,"东","dong","独立读出")]]

    def result(self):
        reconcile_characters(self.rows, self.turns, self.transcript, self.units)
        return ''.join(r['character'] for r in self.rows if r['decision'] == '独立读出')

    def test_missing_attempt_and_reversed_feedback(self):
        self.assertEqual(self.result(), '跳了你又弟妹东')
        self.assertEqual(self.rows[3]['decision'], '跟读')

    def test_reverse_speaker_ids(self):
        for r in self.transcript:
            r['speaker_id'] = 1-r['speaker_id']
        self.assertEqual(self.result(), '跳了你又弟妹东')

    def test_no_role_evidence(self):
        self.turns.clear()
        self.assertEqual(self.result(), '跳东')

    def test_parent_first_and_correction(self):
        self.transcript[17]['text'] = '跟我读，妹'
        self.rows[5]['feedback'] = '明确纠正'
        self.rows[6]['hint'] = '同步读'
        self.assertEqual(self.result(), '跳了你东')

    def test_child_says_unsure(self):
        self.rows[1]['decision'] = '独立读出'
        self.assertNotIn('着', self.result())

    def test_parent_leads_whole_exercise(self):
        for t in self.turns:
            t['speaker'] = '家长' if t['speaker']=='孩子' else '孩子'
        self.rows.clear()
        self.assertEqual(self.result(), '')

    def test_missing_turns_with_consistent_role_cues(self):
        # 模型只听到了第二次 le，且把东之前的错音挂成了纠正。
        self.turns.clear()
        self.transcript.insert(6, dict(start=21, end=22, speaker_id=0, text='啊，对呀'))
        self.transcript.insert(-2, dict(start=47.12, end=47.76, speaker_id=1, text='乐'))
        self.rows = [dict(start=33.74, character='了', pinyin='le', decision='跟读'),
                     dict(start=47.74, character='了', pinyin='le', decision='待确认', feedback='明确纠正')]
        self.assertEqual(self.result(), '跳了你又弟妹东')

    def test_do_not_infer_an_isolated_homophone(self):
        self.transcript[9]['text'] = '再试试'
        self.rows.pop(2)
        self.assertNotIn('了', self.result())

    def test_completed_word_before_parent_echo(self):
        self.rows[6]['next'] = '被打断'
        self.rows.append(dict(start=42.6, character='妹', pinyin='mei', decision='待确认', next='被打断'))
        self.transcript.insert(20, dict(start=44.16, end=45.8, speaker_id=1, text='她是我妹妹'))
        self.transcript.insert(17, dict(start=40.32, end=41.9, speaker_id=1, text='他是我弟弟'))
        self.assertEqual(self.result(), '跳了你又弟妹东')

    def test_actual_interruption_not_overridden(self):
        self.rows[6]['next'] = '被打断'
        self.assertNotIn('弟', self.result())

    def test_other_lesson_and_prompt_before_first_answer(self):
        self.units = resolve_material({}, {}, [{"start_ms": 0, "text": "马米哥姐来黑去出"}])["units"]
        self.transcript, self.turns, self.rows = [], [], []
        for i, word in enumerate(['跟我读，马', '马', '马', '米', '米', '哥', '哥', '姐', '姐']):
            self.transcript.append(dict(start=i, end=i+.6, speaker_id=i%2, text=word))
            self.turns.append(dict(start=i, speaker='孩子' if i%2 else '家长', text=word))
        self.assertEqual(self.result(), '米哥姐')
