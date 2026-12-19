import unittest
from pathlib import Path
from unittest.mock import patch

from backend.materials import resolve_material
from backend.recognize import _expand_sounds, recognize


class SoundTimingTests(unittest.TestCase):
    def setUp(self):
        self.book = resolve_material({}, {}, [{"start_ms": 0, "text": "大马小马白马"}])
        self.bad = {"sounds": [{"start": 0, "end": .4, "pinyin": "da"},
                               {"start": .4, "pinyin": "ma"}]}
        probe = patch("backend.recognize.subprocess.check_output", return_value=b"3")
        probe.start()
        self.addCleanup(probe.stop)

    def test_missing_end_retries_whole_stage(self):
        stages = [self.bad, {"sounds": [{"start": "0", "end ": "1", "pinyin": "da ma"}]},
                  {"attempts": [[1, "大", "无提示"], [2, "马", "无提示"]]},
                  {"events": [[i, "无提示", "中性重复", "大马", 1.2, "自然继续", ""] for i in (1, 2)]}]
        with patch("backend.recognize._request", side_effect=stages) as request:
            result = recognize(Path(__file__), self.book, "test")
        self.assertEqual(result["confirmed"], ["大", "马"])
        self.assertTrue(request.call_args_list[1].kwargs["fresh"])
        self.assertEqual(len(result["rows"]), 2)

    def test_invalid_twice_explains_failure(self):
        with patch("backend.recognize._request", return_value=self.bad) as request:
            with self.assertRaisesRegex(RuntimeError, "音节时间"):
                recognize(Path(__file__), self.book, "test")
        self.assertEqual(request.call_count, 2)

    def test_invalid_time_never_guessed(self):
        for end in (None, True, "NaN", "inf", "?", 1, .9):
            with self.subTest(end=end), self.assertRaises(ValueError):
                _expand_sounds([dict(start=1, end=end, pinyin="ma")])
