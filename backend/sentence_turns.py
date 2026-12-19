"""用转写顺序复核句子朗读中的提示和反馈。"""
import re

from .decision import UNASSISTED, decide, normal
from .materials import hanzi


def _parent_reread(row, transcript):
    """孩子完整读出句尾后，另一人从头复读同一段。局部改音或插话不适用。"""
    text = hanzi(row.get("unit") or "")
    if (len(text) < 6 or row.get("position") != len(text)
            or row.get("character") != text[-1] or row.get("review_character") != text[-1]
            or not row.get("reference") or normal(row.get("pinyin")) != row["reference"][0]
            or row.get("hint") not in UNASSISTED or row.get("review_hint") not in UNASSISTED
            or row.get("next") not in ("练习结束", "自然继续")):
        return False
    for i, turn in enumerate(transcript[:-1]):
        if not turn["start"] <= row["start"] < turn["end"]:
            continue
        suffix = hanzi(turn["text"])
        following = transcript[i+1]
        parent = following.get("speaker_id")
        if (len(suffix) < 2 or not text.endswith(suffix) or parent is None
                or turn.get("speaker_id") in (None, parent)
                or not 0 <= following["start"] - max(row["end"], turn["end"]) <= 3):
            continue
        # 必须整段逐字一致。家长只重复尾字、先说“不对”等情况不覆盖模型判断。
        spoken = ""
        end = following["start"]
        for part in transcript[i+1:]:
            if part.get("speaker_id") != parent or part["start"] - end > 2:
                break
            spoken += hanzi(part["text"])
            end = part["end"]
            if not text.startswith(spoken):
                break
        return spoken == text
    return False


def reconcile_sentence_hints(rows, transcript):
    for row in rows:
        if (row.get("feedback") == "示范改音" and row["decision"] == "本次未独立读对"
                and _parent_reread(row, transcript)):
            row.update(raw_feedback=row["feedback"], feedback="中性重复", decision="独立读出",
                       reason="孩子先读完句尾，家长随后从头复读整段。", evidence_source="sentence_reread")
            continue
        value = str(row.get("hint"))
        if not re.fullmatch(r"\d+(?:\.\d+)?", value) or row["decision"] != "待确认":
            continue
        ch, ref = row.get("character"), row.get("reference")
        if (not ch or not ref or row.get("review_character") != ch
                or row.get("review_hint") not in UNASSISTED
                or normal(row.get("pinyin")) != ref[0]
                or row.get("next") == "被打断" or row.get("feedback") != "明确认可"):
            continue
        # 时间戳必须指向前一人的纯鼓励，不能把给音、示范或未知内容当作无提示。
        for i in range(1, len(transcript)-1):
            before, turn, after = transcript[i-1:i+2]
            speaker = before.get("speaker_id")
            if (speaker is None or speaker != after.get("speaker_id")
                    or turn.get("speaker_id") in (None, speaker)
                    or abs(before["start"] - float(value)) > .6
                    or not -.15 <= turn["start"] - before["end"] <= 2
                    or not turn["start"] <= row["start"] < turn["end"]
                    or not -.15 <= after["start"] - turn["end"] <= 2
                    or not hanzi(turn["text"]).endswith(ch)):
                continue
            praise = r"(?:嗯|对|好|真棒|好棒|很好|没错|读得好)+"
            if not all(re.fullmatch(praise, hanzi(r["text"])) and not re.search("[?？]", r["text"])
                       for r in (before, after)):
                continue
            if any(r.get("speaker_id") == speaker and ch in hanzi(r["text"])
                   for r in transcript[:i] if turn["start"] - r["end"] < 12):
                continue
            event = dict(pre="无提示", feedback=row["feedback"], next=row.get("next"))
            decision, reason = decide(row, {"hint": row["review_hint"]}, event, ref, None, None, False)
            if decision == "独立读出":
                row.update(raw_hint=row["hint"], hint="无提示", decision=decision, reason=reason,
                           evidence_source="sentence_turns")
            break
