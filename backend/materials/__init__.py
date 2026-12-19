"""每课的 units 按书中顺序排列。每个音节保留本次出现的字、拼音和声调。"""
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

_LESSONS_DIR = Path(__file__).resolve().parent / "lessons"


def hanzi(text):
    return "".join(re.findall(r"[\u3400-\u9fff]", text))


def validate_unit(unit):
    """在读取时拒绝缺字、错序和无效音节，避免把教材错误当作孩子未读。"""
    text = hanzi(unit["text"])
    sounds = unit["syllables"]
    if (not text or unit["type"] not in ("character", "word", "sentence")
            or len(sounds) != len(text)):
        raise ValueError(f"{unit['id']} 的类型或音节数与教材不符")
    for pos, (ch, row) in enumerate(zip(text, sounds), 1):
        if (not isinstance(row, list) or len(row) != 3 or row[0] != ch
                or not isinstance(row[1], str) or not re.fullmatch("[a-zü]+", row[1])
                or type(row[2]) is not int or not 0 <= row[2] <= 4):
            raise ValueError(f"{unit['id']} 第 {pos} 字「{ch}」的音节无效")


def validate_audio_group(group, unit_by_id):
    """校验音频分组的结构、unit_ids 引用存在性与类型一致性。"""
    gid = group.get("id") if isinstance(group, dict) else None
    if not isinstance(gid, str) or not gid:
        raise ValueError("audio_group 缺少有效的 id")
    gtype = group.get("type")
    if gtype not in ("character", "word", "sentence"):
        raise ValueError(f"audio_group {gid} 的类型无效：{gtype}")
    unit_ids = group.get("unit_ids")
    if not isinstance(unit_ids, list) or not unit_ids:
        raise ValueError(f"audio_group {gid} 缺少 unit_ids")
    for uid in unit_ids:
        unit = unit_by_id.get(uid)
        if unit is None:
            raise ValueError(f"audio_group {gid} 引用了不存在的单元 {uid}")
        if unit["type"] != gtype:
            raise ValueError(f"audio_group {gid} 的类型 {gtype} 与单元 {uid} 的类型 {unit['type']} 不一致")


def load_lessons():
    lessons = []
    seen_units = set()
    seen_groups = set()
    for file in sorted(_LESSONS_DIR.glob("*.json")):
        lesson = json.loads(file.read_text(encoding="utf-8"))
        unit_by_id = {}
        for unit in lesson["units"]:
            validate_unit(unit)
            if unit["id"] in seen_units:
                raise ValueError(f"教材单元编号重复 {unit['id']}")
            seen_units.add(unit["id"])
            unit_by_id[unit["id"]] = unit
        for group in lesson.get("audio_groups", []):
            validate_audio_group(group, unit_by_id)
            if group["id"] in seen_groups:
                raise ValueError(f"音频分组编号重复 {group['id']}")
            seen_groups.add(group["id"])
        lessons.append(lesson)
    return lessons


def resolve_audio_group(group_id, lessons=None):
    """按分组 ID 返回完整分组及其对应的学习对象；找不到返回 None。"""
    if lessons is None:
        lessons = load_lessons()
    for lesson in lessons:
        for group in lesson.get("audio_groups", []):
            if group["id"] == group_id:
                unit_by_id = {u["id"]: u for u in lesson["units"]}
                units = [unit_by_id[uid] for uid in group["unit_ids"]]
                return {**group, "lesson_id": lesson["id"],
                        "title": lesson["title"], "units": units}
    return None


def _sentence_match(text, unit):
    # 连续短语比整页散字更能区分题目。也接受被错读或插话分开的多段证据。
    target = hanzi(unit["text"])
    matches = SequenceMatcher(None, target, text, autojunk=False).get_matching_blocks()
    longest = max(block.size for block in matches)
    covered = sum(block.size for block in matches if block.size >= 2)
    return longest >= min(4, len(target)) or (covered >= 6 and covered >= len(target) * .5)


def resolve_material(segment, material_report, rows=None):
    """先按转写定位课和题，一段可以包含多道题。核对报告只辅助选课。"""
    start = segment.get("start_ms", 0)
    end = segment.get("end_ms", float("inf"))
    text = hanzi("".join(row["text"] for row in rows or []
                         if start <= row["start_ms"] < end))
    labels = " ".join(item["unit"] for item in material_report.get("checks", [])
                      if item.get("confirmed") and start <= item.get("cut_ms", start) < end)
    best = None
    best_score = 0
    for lesson in load_lessons():
        units = lesson["units"]
        sentences = [u for u in units if u["type"] == "sentence" and _sentence_match(text, u)]
        words = [u for u in units if u["type"] == "word" and u["text"] in text]
        chars = [u for u in units if u["type"] == "character" and u["text"] in text]
        known = any(alias in labels for alias in lesson.get("aliases", []))
        if sentences:
            kind, selected = "sentence", sentences
        elif len(words) >= 2 or (words and segment.get("type") == "word"):
            kind, selected = "word", words
        elif len(chars) >= 3 or (chars and segment.get("type") == "character"):
            kind, selected = "character", chars
        else:
            continue
        score = sum(len(set(hanzi(u["text"])) & set(text)) for u in selected) + int(known)
        if score > best_score:
            # 逐字、逐词练习可能含有 ASR 误写，保留该练习完整顺序。
            if kind != "sentence":
                selected = [u for u in units if u["type"] == kind]
            best_score = score
            best = {"title": lesson["title"], "source": lesson.get("source", ""),
                    "page": selected[0]["page"], "type": kind, "units": selected}
    return best
