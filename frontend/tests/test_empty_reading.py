import unittest
from pathlib import Path
from unittest.mock import patch

from backend.pipeline import process_audio
from backend.recognize import NoChildReading, recognize


class EmptyReadingTests(unittest.TestCase):
    def analyze(self, outcomes):
        segments = [dict(index=i+1, start=i*10, end=(i+1)*10, start_ms=i*10000,
                         end_ms=(i+1)*10000) for i in range(len(outcomes))]
        data = dict(segments=segments, rows=[], material={})
        with patch("backend.pipeline.split_audio", return_value=data), patch("backend.pipeline._slice"), \
                patch("backend.pipeline.recognize", side_effect=outcomes):
            return process_audio(__file__, None, lambda *_: dict(type="sentence", units=[]))

    def test_empty_before_or_after_real_reading(self):
        for pos in [0, 1]:
            outcomes = [dict(kind="sentence", rows=[dict(character="山", decision="独立读出")])]
            outcomes.insert(pos, NoChildReading("未检出"))
            result = self.analyze(outcomes)
            self.assertEqual(result["independentCharacters"], ["山"])
            self.assertEqual(result["emptyReadingSegments"], [pos+1])
            self.assertEqual(result["details"][pos]["skipped"], "未检出")

    def test_all_empty_is_not_zero_literacy(self):
        with self.assertRaisesRegex(NoChildReading, "孩子认读"):
            self.analyze([NoChildReading(),NoChildReading()])

    def test_other_model_failures_not_suppressed(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP"):
            self.analyze([NoChildReading(), RuntimeError("HTTP 400")])

    def test_only_two_valid_empty_lists_allow_skip(self):
        for first, error in [({"sounds":[]}, NoChildReading), ({}, RuntimeError),
                             ({"sounds":None}, RuntimeError), ({"sounds":[{"start":0}]}, RuntimeError)]:
            with patch("backend.recognize._request", side_effect=[first,{"sounds":[]}]) as req, \
                    patch("backend.recognize.subprocess.check_output",return_value=b"17"):
                with self.assertRaises(error) as caught:
                    recognize(Path(__file__), {"type":"sentence"}, "test")
                self.assertIs(type(caught.exception), error)
                self.assertEqual(req.call_count,2)
