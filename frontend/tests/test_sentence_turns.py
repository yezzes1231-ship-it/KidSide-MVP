import unittest
from backend.sentence_turns import reconcile_sentence_hints


class SentenceReview(unittest.TestCase):
    def check_attempt(self, before="对对。", earlier="小鸡不吃青草。", **changes):
        transcript = [dict(speaker_id=s, start=t, end=e, text=text) for s,t,e,text in [
            (0,46.48,49.76,earlier), (1,56.8,57.6,"爱。"), (0,58.8,59.52,before),
            (1,59.44,61.44,"爱吃米。"), (0,61.44,62.4,"对，好棒。")]]
        row = dict(start=60.88, hint=58.96, review_hint="无提示", character="米",
                   review_character="米", reference=["mi",3], pinyin="mi", feedback="明确认可",
                   next="练习结束", decision="待确认")
        row.update(changes)
        reconcile_sentence_hints([row], transcript)
        return row

    def test_timestamp_points_to_encouragement(self):
        for value in (58.96, "58.96"):
            row = self.check_attempt(hint=value)
            self.assertEqual(row["decision"], "独立读出")
            self.assertEqual(row["raw_hint"], value)

    def test_do_not_override_uncertainty_or_prompts(self):
        for change in [dict(before="白米"), dict(earlier="爱吃白米"), dict(hint="不确定"),
                       dict(hint=44.92),dict(feedback="示范改音"),dict(next="被打断"),
                       dict(review_hint="提前给音"), dict(pinyin="ni"),dict(review_character=None)]:
            with self.subTest(change=change):
                self.assertEqual(self.check_attempt(**change)["decision"], "待确认")

    def test_whole_passage_after_child_is_not_final_character_correction(self):
        def check(parts, **changes):
            transcript = [dict(start=58.56, end=60.96, speaker_id=0, text="真好看。")]
            transcript.extend(dict(start=61.6+i*2, end=63.5+i*2, speaker_id=1, text=s)
                              for i,s in enumerate(parts))
            row = dict(unit="下雪天，真好看。", position=6, character="看", review_character="看",
                       start=59.92,end=60.64, pinyin="kan",reference=["kan",4],hint="无提示",
                       review_hint="无提示",feedback="示范改音",next="练习结束",decision="本次未独立读对")
            row.update(changes)
            reconcile_sentence_hints([row], transcript)
            return row["decision"]

        self.assertEqual(check(["下雪天，","真好看。"]), "独立读出")
        for parts in [["看"], ["真好看"], ["不对，下雪天，真好看。"], ["下雪天，真好看。","再读一遍"]]:
            self.assertEqual(check(parts), "本次未独立读对")
        for changes in [dict(pinyin="gan"), dict(feedback="明确纠正"), dict(hint="提前给音"),
                        dict(next="被打断"), dict(end=62)]:
            self.assertEqual(check(["下雪天，真好看。"], **changes), "本次未独立读对")
