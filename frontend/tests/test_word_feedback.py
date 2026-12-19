"""词语复述与独立性判断的离线回归。"""
from pathlib import Path
import unittest
from unittest.mock import patch

from backend.materials import resolve_material
from backend.recognize import _deduplicate_feedback, recognize


class WordFeedbackTests(unittest.TestCase):
    def test_08_complete_words_keep_individual_hints(self):
        book = resolve_material({}, {}, [{"start_ms": 0, "text": "大马小马白马黑马大米小米白米黑米"}])
        self.assertEqual(book["type"], "word")
        sounds, review, events = [], [], []
        for unit in book["units"]:
            end = len(sounds) + len(unit["syllables"])
            for ch, py, tone in unit["syllables"]:
                i = len(sounds) + 1
                sounds.append(dict(start=i-1, end=i-.3, pinyin=py, tone=tone))
                review.append([i, ch, "提前给音" if ch == "来" else "无提示"])
                events.append([i, "无提示", "中性重复", unit["text"], end-.1, "自然继续", ""])
        with patch("backend.recognize._request", side_effect=[
                {"sounds": sounds}, {"attempts": review}, {"events": events}]), \
                patch("backend.recognize.subprocess.check_output", return_value=b"85"):
            result = recognize(Path(__file__), book, "test")
        self.assertEqual(result["confirmed"], list("大马小白黑米哥姐天出去"))
        self.assertEqual([r["decision"] for r in result["rows"] if r["character"] == "来"], ["提示后读出"])

    def feedback(self, units, quote="大马。", at=5, label="中性重复", word=True):
        sounds = [dict(start=i, end=i+.8) for i in range(len(units))]
        events = [dict(quote=quote, feedback_at=at, feedback=label) for _ in units]
        targets = [dict(unit_id=text, unit=text, position=pos) for text,pos in units]
        _deduplicate_feedback(sounds, events, targets if word else None)
        return [e["feedback"] for e in events]

    def test_repetition_only_covers_last_attempt(self):
        self.assertEqual(self.feedback([("大马",1),("大马",2)]*2),
                         ["不确定","不确定","中性重复","中性重复"])

    def test_no_sharing_across_words_or_outside_word_mode(self):
        pair = [("大马",1),("大马",2)]
        for kwargs in (dict(word=False), dict(at=1.5), dict(quote="马"), dict(quote="小马")):
            self.assertEqual(self.feedback(pair, **kwargs), ["不确定","中性重复"])
        self.assertEqual(self.feedback([("大马",1),("小马",2)]), ["不确定","中性重复"])
        self.assertEqual(self.feedback(pair, label="明确纠正"), ["不确定","明确纠正"])

    def test_longer_word(self):
        self.assertEqual(self.feedback([("下雪天",i) for i in (1,2,3)], quote="下雪天"), ["中性重复"]*3)

    def test_two_words_sharing_initial_do_not_share_prompt(self):
        from backend.word_turns import reconcile_words
        units = resolve_material({}, {}, [{"start_ms": 0, "text": "大马小马白马出来出去"}])["units"]
        book = {u["text"]: u for u in units}
        transcript = [dict(start=t, end=t+.8, text=w, speaker_id=s)
                      for t,w,s in [(1,"大马",0),(3,"小马",0),(5,"白马",0),
                                    (79.36,"出来",1),(80.88,"出来",0),(83.68,"出去",0)]]
        def row(t,w,pos,decision="独立读出"):
            u = book[w]
            ch,py,_ = u["syllables"][pos-1]
            return dict(start=t,unit=w,unit_id=u["id"],position=pos,character=ch,pinyin=py,
                        decision=decision,review_hint="跟读" if decision=="跟读" else "无提示",
                        feedback="未听到反馈",next="自然继续")
        for last in ("独立读出","跟读"):
            rows = [row(1,"大马",1),row(3,"小马",1),row(5,"白马",1),
                    row(80.86,"出去",1,"跟读"),row(83.74,"出去",2,last)]
            reconcile_words(rows, transcript, units)
            self.assertEqual([(r["unit"],r["character"],r["decision"]) for r in rows if 80 <= r["start"] < 82],
                             [("出来","出","跟读"),("出来","来","跟读")])
            independent = [r["character"] for r in rows if r["start"] > 82 and r["decision"]=="独立读出"]
            self.assertEqual(independent, ["出","去"] if last=="独立读出" else [])

    def test_first_syllable_uncertain_and_unlabelled_echo(self):
        from backend.word_turns import reconcile_words
        from backend.pipeline import _summarize
        units = resolve_material({}, {}, [{"start_ms": 0, "text": "大马小马白马出来出去"}])["units"]
        book = {u["text"]: u for u in units}
        transcript, rows = [], []
        for i, (speaker, word) in enumerate([(0,"大马"),(1,"大马"),(0,"小马"),(1,"小马"),
                                            (0,"白马"),(1,"白马"),(0,"出了"),(1,"出来"),
                                            (0,"出来"),(0,"出去")]):
            transcript.append(dict(start=i,end=i+.8,text=word,speaker_id=speaker))
            if speaker or word not in book:
                continue
            u = book[word]
            for pos,(ch,py,_) in enumerate(u["syllables"],1):
                rows.append(dict(start=i+.3*(pos-1),unit=word,unit_id=u["id"],position=pos,
                                 pinyin=py,character=ch,feedback="不确定",hint="无提示",
                                 decision="待确认" if ch in "小白" else "独立读出"))
        reconcile_words(rows, transcript, units)
        result = _summarize({"details":[{"rows":rows}]})
        self.assertEqual(result["independentCharacters"], list("大马小白出去"))
        self.assertEqual(result["nonIndependentCharacters"], ["来"])
        self.assertEqual(result["independentCount"], 6)
        rows[2].update(decision="提示后读出", hint="部分提示")
        reconcile_words(rows, transcript, units)
        self.assertEqual(rows[2]["decision"], "提示后读出")
