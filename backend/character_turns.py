"""单字练习中，按带说话人编号的转写核对先读与复述的顺序。"""
import re
from collections import Counter

from pypinyin import Style, pinyin

from .decision import CORRECTION
from .materials import hanzi


def _child(rows, turns):
    # 说话人编号在不同录音中不固定。用时间接近的话轮给身份投票。
    speakers = {r.get("speaker_id") for r in rows}
    if len(speakers) != 2 or None in speakers:
        return None
    # 交替复述时，半秒偏差就会把两个人颠倒。先找跨多轮且方向一致的教学语句。
    questions, praise, unsure = set(), Counter(), set()
    for r in rows:
        text, speaker = hanzi(r["text"]), r["speaker_id"]
        if re.search("什么字|怎么读|怎么念|读一下|下一个字", text):
            questions.add(speaker)
        if re.match("^(啊|嗯|哦)?(对呀|对啊|对了|没错|真棒|很好|读对了)", text):
            praise[speaker] += 1
        if re.match("^(我)?(不知道|不会读|不认识)", text):
            unsure.add(speaker)
    if len(questions) == 1:
        parent = next(iter(questions))
        other = next(iter(speakers - questions))
        if praise[parent] >= 3 and unsure == {other} and not praise[other]:
            return other
    votes = Counter()
    for t in turns:
        if t.get("speaker") not in ("家长", "孩子") or not isinstance(t.get("start"), (float, int)):
            continue
        nearby = [r for r in rows if abs(r["start"] - t["start"]) <= .8]
        if not nearby:
            continue
        def distance(r):
            return abs(r["start"] - t["start"]) + .4 * (hanzi(t.get("text") or "") != hanzi(r["text"]))
        closest = min(nearby, key=distance)
        role = closest["speaker_id"]
        votes[role if t["speaker"] == "孩子" else next(iter(speakers - {role}))] += 1
    if votes:
        speaker, count = votes.most_common(1)[0]
        if count >= 4 and count >= .7 * sum(votes.values()):
            return speaker
    return None


def reconcile_characters(rows, turns, transcript, units):
    child = _child(transcript, turns)
    if child is None:
        return
    book = {u["text"]: u for u in units}
    texts = [hanzi(r["text"]) for r in transcript]
    # 仅对反复出现的交替认读模式补证。一次偶然的同字对话不构成练习。
    pairs = {}
    for i, (a, b) in enumerate(zip(transcript, transcript[1:])):
        word = texts[i]
        if (a["speaker_id"] != child or b["speaker_id"] == child or len(word) != 1
                or b["start"] - a["start"] < .25 or not -.12 <= b["start"] - a["end"] <= 1.6
                or re.search(r"[?？]", b["text"])):
            continue
        echo = re.fullmatch(r"(?:啊|哦|嗯|对|对了|好)?(.)", texts[i+1])
        if (echo and echo[1] == word) or texts[i+1].startswith(("对了"+word, "对"+word)):
            pairs[i] = word
    if len(set(pairs.values()) & book.keys()) < 3:
        return

    # 家长先示范后孩子复述，或孩子明确求助，都不能因单音相符而确认。
    uncertain = {}
    last_echo = 0
    # 相邻单字很近时，把实听音分配给最近的孩子话轮，避免前一个错音挡住下一字。
    attempts = {}
    starts = [i for i,r in enumerate(transcript) if r["speaker_id"] == child]
    for r in rows:
        pos = min(starts, key=lambda j: (
            not (transcript[j]["start"] <= r["start"] < transcript[j]["end"]),
            abs(transcript[j]["start"] - r["start"])))
        if abs(transcript[pos]["start"] - r["start"]) <= .8:
            attempts.setdefault(pos, []).append(r)
    for i, a in enumerate(transcript):
        if a["speaker_id"] != child:
            continue
        nearby = attempts.get(i, [])
        # 孩子明确表示不会，随后家长给音。不能把紧邻的试探音计为独立。
        if re.search("不知道|不会读|不认识", texts[i]):
            if i >= 2 and transcript[i-2]["speaker_id"] == child and len(texts[i-2]) == 1:
                uncertain[texts[i-2]] = a["end"] + 6
            for r in rows:
                previous_try = i >= 2 and texts[i-2] in uncertain and r in attempts.get(i-2, [])
                if (previous_try or a["start"] <= r["start"] < a["end"]) and r["decision"] == "独立读出":
                    r.update(decision="待确认", reason="孩子在本次尝试中表示不会，需回听确认。")
            continue
        if len(texts[i]) == 1 and i and transcript[i-1]["speaker_id"] != child:
            if (texts[i] == texts[i-1] or (texts[i-1].endswith(texts[i]) and texts[i] in uncertain)) and a["start"] - transcript[i-1]["end"] < 2:
                for r in nearby:
                    if r["decision"] == "独立读出":
                        r.update(decision="跟读", reason="家长已在孩子发声前读出同一字。")
                continue
        if i not in pairs or uncertain.get(pairs[i], -1) >= a["start"]:
            continue
        word = pairs[i]
        # 上一字完成复述之后才开始检查新提示，避免把上一字的提示扩散至整组。
        start = last_echo
        last_echo = i + 1
        # 同音字只在本组教材有唯一目标，且有复听或连续两次相同复述时采用。
        candidate = min(nearby, key=lambda r: abs(r["start"] - a["start"]), default=None)
        ch = word
        if ch not in book:
            readings = pinyin(word, style=Style.NORMAL, heteronym=True)[0]
            options = [c for c, u in book.items() if u["syllables"][0][1] in readings]
            if len(options) != 1:
                continue
            ch = options[0]
            repeated = pairs.get(i+2) == word and transcript[i+2]["start"] - a["start"] < 4
            if not repeated and (not candidate or candidate.get("character") != ch
                                 or candidate.get("pinyin") not in readings):
                continue
        prior = [texts[j] for j in range(start, i) if transcript[j]["speaker_id"] != child
                 and a["start"] - transcript[j]["end"] < 5]
        if any(word in s or ch in s or re.search("跟我|一起读|再读|开头|提示|不对|想想|组词", s)
               for s in prior):
            continue
        # 单字结束边界可能与复述重叠几十毫秒。孩子随后自己用该字说话，
        # 可以佐证已完整读完；没有这层证据时保留打断/同步的判断。
        continued = (i + 2 < len(transcript) and transcript[i+2]["speaker_id"] == child
                     and transcript[i+2]["start"] - transcript[i+1]["end"] <= 1.5
                     and len(texts[i+2]) >= 3 and word in texts[i+2]
                     and not re.search("不知道|不会|不认识|怎么读", texts[i+2]))
        if candidate:
            if candidate.get("feedback") in CORRECTION | {"要求重读"}:
                continue
            if not continued and (candidate.get("next") == "被打断"
                                  or "同步读" in (candidate.get("hint"), candidate.get("review_hint"))):
                continue
        if candidate and candidate.get("character") not in (None, ch):
            continue
        unit = book[ch]
        if not candidate:
            candidate = dict(id=len(rows)+1, pinyin=None, tone=None, pronunciation_match=None,
                             review_character=None, review_hint=None, hint=None, feedback=None, next=None)
            rows.append(candidate)
        candidate.update(start=a["start"], end=a["end"], character=ch, unit=ch,
                         unit_id=unit["id"], position=1, reference=unit["syllables"][0][1:],
                         decision="独立读出", evidence_source="speaker_order",
                         reason=f'孩子先读，家长随后在第 {transcript[i+1]["start"]:.2f} 秒复述或认可。')
    rows.sort(key=lambda r: r["start"])
