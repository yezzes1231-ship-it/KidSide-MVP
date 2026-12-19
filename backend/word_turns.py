"""用双人转写核对词语先后顺序，保留逐字提示、纠正和独立尝试。"""
from collections import Counter

from .materials import hanzi
from .decision import CORRECTION, normal


def _child(rows, transcript, words, book):
    speakers = {t.get("speaker_id") for t in transcript}
    if len(speakers) != 2 or None in speakers:
        return None
    # 用不同词语的实听位置定位孩子。不能只统计已经判为独立的首字，
    # 否则首字漏判时，整个说话人核对步骤也会被跳过。
    votes = Counter()
    for row in rows:
        word = row.get("unit")
        if word not in book or not row.get("pinyin"):
            continue
        hits = [(abs(row["start"] - t["start"]), t) for t, w in zip(transcript, words)
                if w == word and abs(row["start"] - t["start"]) <= .4
                and row["position"] == 1]
        if hits:
            votes[min(hits, key=lambda item: item[0])[1]["speaker_id"]] += 1
    if votes:
        speaker, count = votes.most_common(1)[0]
        if count >= 3 and count >= .75 * sum(votes.values()):
            return speaker
    return None


def _mark(rows, sounds, t, unit, pos, decision, reason):
    ch, py, tone = unit["syllables"][pos-1]
    candidates = [r for r in sounds if r["character"] == ch and r["position"] == pos]
    if not candidates:
        # 转写只提供整词区间，不伪造音节时间或盲听拼音。
        row = dict(id=len(rows)+1, start=t["start"], end=t["end"], unit=unit["text"],
                   unit_id=unit["id"], position=pos, character=ch, reference=[py,tone],
                   pinyin=None, tone=None, pronunciation_match=None, review_character=None,
                   review_hint=None, hint=None, feedback=None, next=None)
        rows.append(row)
        candidates = [row]
    for row in candidates:
        row.update(unit_id=unit["id"], unit=unit["text"], reference=[py,tone],
                   decision=decision, reason=reason, evidence_source="word_transcript")


def reconcile_words(rows, transcript, units):
    book = {hanzi(u["text"]): u for u in units}
    words = [hanzi(t["text"]) for t in transcript]
    child = _child(rows, transcript, words, book)
    if child is None:
        return

    # 每个模型音节只归到一个孩子话轮。允许估计时间略早于转写。
    attempts = {i: [] for i,t in enumerate(transcript) if t["speaker_id"] == child}
    for r in rows:
        nearby = [j for j in attempts if transcript[j]["start"]-.45 <= r["start"] < transcript[j]["end"]+.18]
        if nearby:
            j = min(nearby, key=lambda k: abs(r["start"]-transcript[k]["start"]))
            attempts[j].append(r)

    pairs = set()
    for i in attempts:
        if i+1 >= len(words) or words[i] not in book or words[i+1] != words[i]:
            continue
        a,b = transcript[i:i+2]
        if (b["speaker_id"] != child and -.12 <= b["start"]-a["end"] <= 1.5
                and not b["text"].strip().endswith(("？","?"))):
            pairs.add(i)
    repeated = len({words[i] for i in pairs}) >= 3

    for i, sounds in attempts.items():
        word, t = words[i], transcript[i]
        if word not in book or len(word) != 2 or t["end"] - t["start"] > 2:
            continue
        unit = book[word]
        prev = transcript[i-1] if i else None
        parent_before = prev and prev["speaker_id"] != child and -.12 <= t["start"]-prev["end"] <= 2
        if parent_before and words[i-1] == word:
            # 家长刚示范的整词不能因模型漏标提示而变成独立认读。
            if i-2 in pairs:
                continue  # 孩子先读过，家长只是复述
            if not sounds and not repeated:
                continue
            for pos in (1,2):
                _mark(rows, sounds, t, unit, pos, "跟读", "家长先完整示范该词，孩子随后复述。")
            # 前一尝试若只读对首字，不能把错音对齐到家长刚示范的末字。
            if i >= 2 and i-2 in attempts and words[i-2].startswith(word[0]) and word[-1] not in words[i-2]:
                for r in attempts[i-2]:
                    if (r["unit_id"] == unit["id"] and r["position"] == 2
                            and normal(r.get("pinyin")) != unit["syllables"][1][1]):
                        r.update(decision="待确认", reason="示范前的末字与转写和实听音不符。")
            continue

        if repeated and i in pairs:
            # 必须有整词双人转写和本词复听，前一词的复述不算对当前词的提示。
            if not any(r["unit_id"] == unit["id"] and r.get("pinyin")
                       and normal(r["pinyin"]) == unit["syllables"][r["position"]-1][1] for r in sounds):
                continue
            for pos, (ch, py, _) in enumerate(unit["syllables"], 1):
                matches = [r for r in sounds if r["character"] == ch and r["position"] == pos]
                if parent_before and i-2 not in pairs and ch in words[i-1]:
                    continue
                if any(r.get("feedback") in CORRECTION | {"要求重读"} or r.get("next") == "被打断"
                       or any(r.get(k) in ("同步读","部分提示","提前给音","跟读")
                              for k in ("hint","review_hint")) for r in matches):
                    continue
                if matches and not any(normal(r.get("pinyin")) == py for r in matches):
                    continue
                _mark(rows, sounds, t, unit, pos, "独立读出", "孩子先读完整词语，家长随后原词复述。")
            continue

        # 同一孩子接着读了首字相同的另一个词，防止把两次发声拼成一次。
        if (prev and i-1 in attempts and words[i-1] in book and words[i-1] != word
                and words[i-1].startswith(word[0]) and .3 <= t["start"]-prev["end"] <= 3
                and len(sounds) == 1):
            anchor = sounds[0]
            if (anchor["decision"] == "独立读出" and anchor["unit_id"] == unit["id"]
                    and anchor["position"] == 2 and normal(anchor["pinyin"]) == unit["syllables"][1][1]
                    and any(r["character"] == word[0] and normal(r["pinyin"]) == unit["syllables"][0][1]
                            for r in attempts[i-1])):
                _mark(rows, sounds, t, unit, 1, "独立读出", "孩子自行读出另一完整词语，转写和末字复听一致。")
    rows.sort(key=lambda r: (r["start"], r["position"] or 0))
