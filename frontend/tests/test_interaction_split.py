import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.split import interaction as cut
from backend.pipeline import _segment_rows


def fixture(lines, anchors):
    rows = [dict(text=line, start_ms=i*2000, end_ms=i*2000+1000, speaker_id=i%2)
            for i, line in enumerate(lines)]
    _, owners = cut.reading_units.timeline(rows)
    segments = []
    for i, anchor in enumerate(anchors):
        a = 0 if not i else rows[anchor]["start_ms"]-500
        b = rows[anchors[i+1]]["start_ms"]-500 if i+1 < len(anchors) else rows[anchor]["end_ms"]+500
        segments.append(dict(index=i+1, start=a/1000, end=b/1000, start_ms=a, end_ms=b,
                             text=lines[anchor], audio_group={}, core_start_ms=rows[anchor]["start_ms"],
                             core_end_ms=rows[anchor]["end_ms"], transcript_start=owners.index(anchor),
                             transcript_end=len(owners)-owners[::-1].index(anchor)))
    return dict(rows=rows, segments=segments, duration_ms=len(lines)*2000,
                cuts=[dict(ms=s["start_ms"]) for s in segments[1:]])


class TestInteraction(unittest.TestCase):
    def model(self, data, answer):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cut, "_request", return_value=answer):
            return cut.refine(data, online=True, cache=Path(tmp))

    def test_extended_discussion_and_switch(self):
        d = fixture(["松树很高", "这是什么旁？", "拿一下水", "左边那一半", "木", "对了", "去睡觉"], [0])
        result = self.model(d, {"ranges":[[0,0,5]]})
        s = result["segments"][0]
        self.assertEqual(result["interaction"]["source"], "deepseek")
        self.assertEqual(s["end_ms"], 11500)
        self.assertEqual(len(_segment_rows(s, d["rows"])), 6)
        self.assertEqual(d["segments"][0]["end_ms"], 1500)

    def test_lead_is_not_previous_lesson(self):
        d = fixture(["水很清", "船", "手指着", "小船来了", "今天就到这里"], [0,3])
        r = self.model(d, {"ranges":[[0,0,1],[1,3,3]]})
        a,b = r["segments"]
        self.assertEqual(a["end_ms"], 1500)
        self.assertEqual(a["end_ms"], b["start_ms"])
        self.assertEqual(r["cuts"][0]["ms"], b["start_ms"])
        self.assertLess(b["end_ms"],8000)

    def test_invalid_responses_keep_core(self):
        d = fixture(["门", "这是什么字", "风", "关灯"], [0,2])
        for x in (None, [], [[0,0,2],[1,1,3]], [[0,0,1000],[1,2,3]], [[False,0,1],[1,2,2]]):
            a,b = self.model(d, {"ranges":x})["segments"]
            self.assertLessEqual(a["end_ms"],b["start_ms"])
            for s in (a,b):
                self.assertLessEqual(s["start_ms"],s["core_start_ms"])
                self.assertGreaterEqual(s["end_ms"],s["core_end_ms"])

    def test_overlapping_speech(self):
        d = fixture(["海边", "对了", "好了", "下一本"], [0])
        d["rows"][2]["start_ms"]=2900
        r = self.model(d, {"ranges":[[0,0,1]]})
        self.assertGreaterEqual(r["segments"][0]["end_ms"],5000)

    def test_cache_is_by_text_not_file_name(self):
        d = fixture(["太阳升起", "好"], [0])
        with tempfile.TemporaryDirectory() as tmp, patch.object(cut,"_request",return_value={"ranges":[[0,0,1]]}) as req:
            for text in ("好", "好", "好啦"):
                d["rows"][-1]["text"]=text
                cut.refine(d,online=True,cache=Path(tmp))
            self.assertEqual(req.await_count,2)

    def test_local_continuation_on_failure(self):
        d = fixture(["林间小路", "林里面有什么？", "两个木", "你继续吧", "下一行"], [0])
        with tempfile.TemporaryDirectory() as tmp, patch.object(cut,"_request",side_effect=RuntimeError):
            r = cut.refine(d,online=True,cache=Path(tmp))
            self.assertEqual(r["interaction"]["source"],"local")
            self.assertEqual(r["segments"][0]["end_ms"],5500)

    def test_offline_and_empty(self):
        with patch.object(cut,"_request") as model:
            for d in (fixture(["飞", "好"],[0]),fixture(["读书"],[]),fixture(["红日"],[0])):
                cut.refine(d,online=False)
            model.assert_not_called()

    def test_shared_windows(self):
        d = fixture(["石头", "白云", "答对了"],[0,1])
        for seg in d["segments"]:
            seg.update(start_ms=0,end_ms=3500,start=0,end=3.5,shared_audio=True)
        d["cuts"]=[]
        r = self.model(d, {"ranges":[[0,0,2]]})
        self.assertEqual([s["end_ms"] for s in r["segments"]],[6000,6000])

    def test_web_pipeline_refines_once(self):
        from backend.pipeline import split_audio
        d = fixture(["四季是春季夏季秋季冬季春季草青夏季花开秋季叶落冬季雪飞",
                     "春里面有什么？", "日", "还有一个三", "你继续吧"], [0])
        with patch("backend.split.prepare", return_value=(None, "sha", d["duration_ms"], [], d["rows"])), \
                patch.object(cut, "_ranges", return_value=([(0, 3)], "deepseek")) as check:
            result = split_audio(Path(__file__))
        check.assert_called_once()
        self.assertEqual(result["interaction"]["source"], "deepseek")
        self.assertEqual(result["segments"][0]["end_ms"], 7500)
        transcript = _segment_rows(result["segments"][0], d["rows"])
        self.assertEqual(transcript[-1]["text"], "还有一个三")


if __name__ == "__main__":
    unittest.main()
