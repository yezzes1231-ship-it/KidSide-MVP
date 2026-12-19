"""录音分析管线的离线回归测试，不依赖 API 密钥或本机模型缓存。"""
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.alignment import align, supported
from backend.materials import load_lessons, resolve_material, validate_unit
from backend.recognize import _deduplicate_feedback, _expand_sounds, _stage_rows, recognize
from backend.split import split_audio


def material(text):
    return resolve_material({}, {}, [{"start_ms": 0, "text": text}])


def sounds(pinyin):
    return _expand_sounds([{"start": 0, "end": 10, "pinyin": pinyin}])


class ReadingAlignmentTests(unittest.TestCase):
    def test_order_repetition_and_validation(self):
        unit = material("夏季花开秋季叶落")["units"][0]
        rows = unit["syllables"]
        self.assertEqual([i for i, row in enumerate(rows, 1) if row[0] == "季"],
                         [2, 5, 7, 9, 11, 13, 17, 21, 25])
        self.assertEqual(rows[18], ["开", "kai", 1])
        self.assertEqual(rows[21:23], [["叶", "ye", 4], ["落", "luo", 4]])
        for invalid in (rows[:-1], rows[::-1], [[rows[0][0], "si", 8], *rows[1:]]):
            with self.assertRaises(ValueError):
                validate_unit(dict(unit, syllables=invalid))

    def test_all_units_retain_their_positions(self):
        for lesson in load_lessons():
            for unit in lesson["units"]:
                audio = [{"pinyin": p, "tone": tone} for _, p, tone in unit["syllables"]]
                result = align(audio, [unit])
                self.assertEqual([r["position"] for r in result], list(range(1, len(audio) + 1)))

    def test_polyphonic(self):
        unit = dict(type="sentence", id="test", text="银行行走",
                    syllables=[["银", "yin", 2], ["行", "hang", 2], ["行", "xing", 2], ["走", "zou", 3]])
        validate_unit(unit)
        targets = align(sounds("yin hang xing zou"), [unit])
        self.assertEqual([t["reference"][0] for t in targets[1:3]], ["hang", "xing"])

    def test_unit_selection(self):
        for text, expected in [("我家的小白狗和小花猫是好朋友", ["s01"]),
                               ("蓝蓝的天上有白白的云。青青的草地上有红花", ["s02", "s03"]),
                               ("草地草青，夏季花开秋季叶落", ["s04"]),
                               ("我家我家会我学会好多生字", ["s05"])]:
            self.assertEqual([u["id"][-3:] for u in material(text)["units"]], expected)
        self.assertEqual(material("马米哥姐来黑去出")["type"], "character")
        self.assertEqual(material("大狗小狗黄狗黑狗")["type"], "word")
        self.assertIsNone(material("今天去散步吧"))

    def test_05_does_not_split_on_weak_transition(self):
        rows = [
            dict(start_ms=start, end_ms=end, text=text, speaker_id=0)
            for start, end, text in [
                (15000, 20320, "秋季、冬季、秋、春季。"),
                (22080, 25680, "草地、草青。"),
                (26240, 31520, "夏季花开，秋季。"),
            ]
        ]
        with patch("backend.split.prepare", return_value=(None, "test", 32000, [], rows)):
            result = split_audio(Path(__file__), online=False)
        self.assertEqual(result["cuts"], [])
        self.assertEqual(len(result["segments"]), 1)
        self.assertIn("夏季花开", result["segments"][0]["text"])

    def test_05_extra_repeated_wrong_and_skipped_syllables(self):
        units = material("夏季花开秋季叶落")["units"]
        seq = sounds("shi4 ji shi qiu ji xia ji qiu tian qiu ji dong ji chun ji cao di cao qing "
                     "xia ji hua kai qiu ji ye luo dong ji xia xue fei")
        targets = align(seq, units)
        self.assertEqual([t and t["position"] for t in targets],
                         [1, 2, 3, 4, 5, 6, 7, 8, None, 8, 9, 10, 11, 12, 13, 14, None, 14,
                          15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, None, 26, 27])
        self.assertFalse(targets[3]["phonetic_match"])
        self.assertFalse(supported(targets[3], {"character": "秋"}))
        self.assertTrue(supported(targets[3], {"character": "春"}))
        skipped = align(sounds("xia ji hua kai qiu ji luo dong ji xue fei"), units)
        self.assertNotIn("叶", [t["character"] for t in skipped if t])

    def test_06_blind_phrase_key_and_tone(self):
        first = _expand_sounds([{"start": .72, "end": 4.92, "pinyin ": "wo xue hui hao duo sheng zi",
                                 "tone": [3, 2, 4, 3, 1, 1, 4]}])
        self.assertEqual(len(first), 7)
        self.assertEqual(first[-1]["end"], 4.92)
        self.assertEqual(sounds("ba4 ba5")[1]["tone"], 0)

    def test_06_multiple_attempts_and_hint(self):
        book = material("我学会好多生字")
        seq = sounds("wo xue hui hao duo sheng zi wo jia wo xue hui hao duo sheng zi ba ba ma ma")
        candidates = "我学会好多生字我家我学会好多生字爸爸妈妈"
        review = [[i, ch, "跟读" if 10 <= i <= 12 else "无提示"] for i, ch in enumerate(candidates, 1)]
        feedback = [[s["id"], "无提示", "未听到反馈", None, None, "自然继续", ""] for s in seq]
        stages = [{"sounds": seq}, {"attempts": review}, {"events": feedback}]
        with patch("backend.recognize._request", side_effect=stages), \
                patch("backend.recognize.subprocess.check_output", return_value=b"12.0"):
            out = recognize(Path(__file__), book, "test")
        self.assertEqual(out["confirmed"], list("我学会好多生字"))
        self.assertEqual(len(out["rows"]), len(seq))
        self.assertEqual([r["decision"] for r in out["rows"][9:12]], ["跟读"] * 3)
        self.assertEqual([r["position"] for r in out["rows"][-4:]], [None] * 4)
        self.assertEqual([r["decision"] for r in out["rows"][-4:]], ["待确认"] * 4)

    def test_bad_ids_retry_and_duplicate_feedback(self):
        with patch("backend.recognize._request", side_effect=[{"events": [[1], [1]]},
                                                               {"events": [[1], [2]]}]) as request:
            rows = _stage_rows("03", "events", "id", [1, 2], "", "", None, "test", None)
        self.assertTrue(request.call_args.kwargs["fresh"])
        self.assertEqual(rows, [{"id": 1}, {"id": 2}])
        events = [dict(quote="对了", feedback_at=11, feedback="明确认可") for _ in range(2)]
        _deduplicate_feedback(sounds("hai ai"), events)
        self.assertEqual([e["feedback"] for e in events], ["不确定", "明确认可"])

    def test_07_single_characters_require_child_and_review(self):
        book = material("跳跳跳这乐你又弟妹东")
        self.assertEqual([u["text"] for u in book["units"]], list("跳着了你又弟妹东"))
        # 盲听话轮有「跳」但音节漏记，且把「你」听成 mi。家长复述不补为孩子尝试。
        times = [11.23, 17.36, 30.4, 35.04, 37.52, 38.88, 42.96, 48.24]
        turns = [dict(start=t, end=t+.5, speaker="孩子", text=ch)
                 for t, ch in zip(times, "跳这乐米右地妹东")]
        turns.insert(1, dict(start=13.15, end=13.8, speaker="家长", text="跳"))
        transcript = [dict(start=t["start"]+.1, end=t["end"], text=ch+"。")
                      for t, ch in zip(turns, "跳跳这乐你又弟妹东")]
        seq = [dict(start=t, end=t+.5, pinyin=py)
               for t, py in zip(times[1:], "zhe le mi you di mei dong".split())]
        review = [[i, ch, "无提示"] for i, ch in enumerate("跳着了你又弟妹东", 1)]
        feedback = [[i, "无提示", "不确定" if i == 2 else "中性重复", None, None,
                     "自然继续", ""] for i in range(1, 9)]

        def replay():
            stages = [{"turns": turns, "sounds": seq}, {"attempts": review}, {"events": feedback}]
            with patch("backend.recognize._request", side_effect=stages), \
                    patch("backend.recognize.subprocess.check_output", return_value=b"67.496"):
                return recognize(Path(__file__), book, "test", transcript=transcript)

        out = replay()
        self.assertEqual(out["confirmed"], list("跳了你又弟妹东"))
        self.assertEqual(len(out["rows"]), 8)
        self.assertIsNone(out["rows"][0]["pinyin"])
        self.assertFalse(out["rows"][3]["pronunciation_match"])
        review[0][2] = "跟读"
        review[3][1] = None
        self.assertEqual(replay()["confirmed"], list("了又弟妹东"))
