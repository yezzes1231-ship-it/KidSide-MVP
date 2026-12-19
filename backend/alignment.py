"""先按实听拼音对齐教材，再独立核对错音所在的位置。"""
import re

from .decision import normal


def _transition(previous, current):
    if previous == 0:
        return 0 if current == 1 else -2
    distance = current - previous
    if distance == 1:
        return 0
    if distance == 0:
        return -1
    if distance > 1:
        return -min(7, distance + 1)
    return -min(7, 3 - distance * .5)


def _evidence(sound, py, tone):
    heard = normal(sound["pinyin"])
    if not heard:
        return None
    if heard == py:
        return 4 + int(sound["tone"] == tone)
    # 平翘舌易混，只作为位置线索。保留原音并要求后续复核。
    if re.sub("^([zcs])h", r"\1", heard) == re.sub("^([zcs])h", r"\1", py):
        return 2 + .5 * (sound["tone"] == tone)
    return -2


def align(sounds, units):
    """动态规划。状态 j 为上次读到的教材位置，0 表示未开始。

    每次只消耗一个实听音节。顺读免费，允许跳过、原地重复、回读。
    多读时停在原处，回溯时该音节没有位置。没听到的字不会产生记录。
    """
    targets = [(u, i, ch, normal(py), tone) for u in units
               for i, (ch, py, tone) in enumerate(u["syllables"], 1)]
    scores = [0] + [float("-inf")] * len(targets)
    history = []
    for sound in sounds:
        best = [value - 2 for value in scores]
        back = [(j, None) for j in range(len(scores))]
        for j, (_, _, ch, py, tone) in enumerate(targets, 1):
            evidence = _evidence(sound, py, tone)
            if sound.get("transcript_character") == ch:
                evidence = max(evidence or 0, 4)
            if evidence is None:
                continue
            for k, score in enumerate(scores):
                value = score + _transition(k, j) + evidence
                if value > best[j]:
                    best[j] = value
                    back[j] = (k, j)
        history.append(back)
        scores = best

    cursor = max(range(len(scores)), key=scores.__getitem__)
    path = []
    for back in reversed(history):
        cursor, match = back[cursor]
        path.append(match)
    path.reverse()

    def adjacent(i, step):
        if not 0 <= i + step < len(path):
            return False
        j = path[i + step]
        if not j or j != path[i] + step:
            return False
        unit, _, _, py, _ = targets[j - 1]
        return unit == targets[path[i] - 1][0] and normal(sounds[i + step]["pinyin"]) == py

    result = []
    for i, j in enumerate(path):
        if not j:
            result.append(None)
            continue
        unit, pos, ch, py, tone = targets[j - 1]
        result.append({"unit_id": unit["id"], "unit": unit["text"], "position": pos,
                       "character": ch, "reference": [py, tone],
                       "phonetic_match": normal(sounds[i]["pinyin"]) == py,
                       "context_match": (sounds[i].get("transcript_character") == ch
                                         or adjacent(i, -1) or adjacent(i, 1))})
    return result


def supported(target, attempt):
    """孤立音节需复核。错音还需相邻读音或同时刻的单字转写支持。"""
    if target is None:
        return False
    reviewed = attempt.get("character") == target["character"]
    if target["phonetic_match"]:
        return reviewed or target["context_match"]
    return reviewed and target["context_match"]
