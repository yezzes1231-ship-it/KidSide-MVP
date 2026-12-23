"""音频分组（audio_groups）读取与校验的离线回归测试。"""
import unittest

from backend.materials import load_lessons, resolve_audio_group, validate_audio_group


class AudioGroupTests(unittest.TestCase):
    def test_load_lessons_has_audio_groups(self):
        lessons = load_lessons()
        self.assertTrue(lessons)
        for lesson in lessons:
            self.assertIn("audio_groups", lesson)
            groups = lesson["audio_groups"]
            cards_only = lesson["id"] in {"45kuaiDu-2-17", "45kuaiDu-2-19", "45kuaiDu-2-20"}
            expected = {"character"} if cards_only else {"character", "word", "sentence"}
            self.assertEqual({g["type"] for g in groups}, expected)
            self.assertEqual({u["type"] for u in lesson["units"]}, expected)
            unit_by_id = {u["id"]: u for u in lesson["units"]}
            for group in groups:
                self.assertEqual({unit_by_id[uid]["type"] for uid in group["unit_ids"]},
                                 {group["type"]})

    def test_resolve_character_group(self):
        group = resolve_audio_group("45kuaiDu-2-11-ag-c01")
        self.assertEqual(group["type"], "character")
        self.assertEqual(group["lesson_id"], "45kuaiDu-2-11")
        self.assertEqual([u["id"] for u in group["units"]], group["unit_ids"])
        self.assertEqual([u["text"] for u in group["units"]][:3], ["会", "见", "早"])
        self.assertEqual(len(group["units"]), 16)

    def test_resolve_word_group(self):
        group = resolve_audio_group("45kuaiDu-2-11-ag-w01")
        self.assertEqual(group["type"], "word")
        self.assertEqual(len(group["units"]), 19)
        self.assertEqual([u["id"] for u in group["units"]], group["unit_ids"])

    def test_resolve_sentence_group(self):
        group = resolve_audio_group("45kuaiDu-2-11-ag-s01")
        self.assertEqual(group["type"], "sentence")
        self.assertEqual(len(group["units"]), 1)
        self.assertEqual(group["units"][0]["text"], "我学会好多生字")

    def test_unknown_group_returns_none(self):
        self.assertIsNone(resolve_audio_group("45kuaiDu-2-11-ag-unknown"))

    def test_validation_rejects_missing_unit(self):
        unit_by_id = {"45kuaiDu-2-11-c01": {"id": "45kuaiDu-2-11-c01", "type": "character"}}
        bad = {"id": "g1", "type": "character",
               "unit_ids": ["45kuaiDu-2-11-c01", "missing"]}
        with self.assertRaises(ValueError):
            validate_audio_group(bad, unit_by_id)

    def test_validation_rejects_type_mismatch(self):
        unit_by_id = {"45kuaiDu-2-11-c01": {"id": "45kuaiDu-2-11-c01", "type": "character"}}
        bad = {"id": "g1", "type": "word", "unit_ids": ["45kuaiDu-2-11-c01"]}
        with self.assertRaises(ValueError):
            validate_audio_group(bad, unit_by_id)


if __name__ == "__main__":
    unittest.main()
