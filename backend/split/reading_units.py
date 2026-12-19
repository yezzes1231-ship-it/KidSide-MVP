"""按教材分组在全程转写中找证据，所有位置均为去标点后的汉字下标。"""
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field

from backend.materials import hanzi, load_lessons, resolve_audio_group

@dataclass
class Match:
    group: dict
    start: int
    end: int
    score: float
    # 多组连读复习属于上下文，不扩大最后一句的核心命中范围。
    reviews: list = field(default_factory=list)

    @property
    def activity_end(self):
        return self.reviews[-1].end if self.reviews else self.end

    @property
    def target(self):
        return "".join(hanzi(u["text"]) for u in self.group["units"])


def timeline(rows):
    """保留每个字属于哪条 ASR，不把行内均分的时间当成真实发声时间。"""
    text, owners = [], []
    for i, row in enumerate(rows):
        value = hanzi(row["text"])
        text.append(value)
        owners.extend([i] * len(value))
    return "".join(text), owners


def materials():
    lessons = load_lessons()
    for lesson in lessons:
        for group in lesson.get("audio_groups", []):
            yield resolve_audio_group(group["id"], lessons)


def _sentences(group, target, text, offset):
    """局部序列对齐。允许漏字、插话和回读，每个结束位置独立留候选。"""
    # 状态为得分、起点、匹配字数、连续命中数、最长连续命中数。
    empty = (0, 0, 0, 0, 0)
    prev = [empty] * (len(target) + 1)
    for i, ch in enumerate(text):
        curr = [empty]
        for j, expected in enumerate(target, 1):
            score, start, count, run, longest = prev[j-1]
            if ch == expected:
                state = (score + 3, start if score else i, count + 1,
                         run + 1, max(longest, run + 1))
            else:
                state = (score - 2, start, count, 0, longest)
            for gap in (prev[j], curr[-1]):
                if gap[0] - 1 > state[0]:
                    state = (gap[0] - 1, gap[1], gap[2], 0, gap[4])
            curr.append(state if state[0] > 0 else empty)
        prev = curr
        score, start, count, run, longest = max(curr)
        if (run and count >= min(5, len(target)) and score >= count * 1.5
                and (longest >= min(5, len(target)) or
                     (longest >= 3 and count >= len(target) * .6))):
            yield Match(group, offset + start, offset + i + 1, score + count / len(target))


def _lists(group, terms, text, offset):
    """用多个不同单元的有序命中确认一组，单个常见字或词不构成换组。"""
    minimum = min(len(terms), 3 if group["type"] == "character" else 2)
    positions = {term: i for i, term in enumerate(terms)}
    pattern = "|".join(sorted(positions, key=len, reverse=True))
    # 同时保留几个可能的起点，避免一句提示里恰好出现的教材字截断顺读。
    chains = []
    for hit in re.finditer(pattern, text):
        pos = positions[hit[0]]
        chains = [c for c in chains if hit.start() - c[1] <= 12]
        extended = [(hit.start(), hit.end(), pos, pos, 1, len(hit[0]))]
        for start, end, first, prev, count, size in chains:
            if pos < prev:
                continue
            n = count + int(pos != prev)
            total = size + (len(hit[0]) if pos != prev else 0)
            span = hit.end() - start
            if span > total * 4:
                continue
            extended.append((start, hit.end(), first, pos, n, total))
        # 同一起点、终点只保留命中单元最多的路径。
        best = {}
        for chain in extended:
            start, end, first, _, count, size = chain
            if start not in best or count > best[start][4]:
                best[start] = chain
        chains.extend(best.values())
        for start, end, first, _, count, size in best.values():
            if count < minimum or (count == minimum and pos-first > minimum+2):
                continue
            span = end - start
            if span <= size * 3:
                yield Match(group, offset + start, offset + end, size * 3 - (span-size) * .25)


def _available(start, end, selected):
    for hit in selected:
        if hit.start >= end:
            break
        if start < hit.start:
            yield start, hit.start
        start = max(start, hit.end)
    if start < end:
        yield start, end


def _merge_adjacent(hits):
    result = []
    for hit in hits:
        if result and result[-1].group["id"] == hit.group["id"]:
            result[-1].end = hit.end
        else:
            result.append(hit)
    return result


def _resolve_fragments(hits, text):
    """在相邻完整句的上下文中消歧。单独读到的短句仍可独立成立。"""
    hits = _merge_adjacent(hits)
    for i, hit in enumerate(hits):
        before = hits[i-1] if i else None
        after = hits[i+1] if i+1 < len(hits) else None
        for other in (after, before):
            if not other or other.group["type"] != "sentence":
                continue
            if hit.group["type"] == "sentence":
                # 跨课短句恰好是长句的一部分；长句还必须有短句以外的实读证据。
                if len(hit.target) >= len(other.target) or hit.target not in other.target:
                    continue
                rest = other.target.replace(hit.target, "")
                spoken = text[other.start:other.end]
                if not any(rest[j:j+3] in spoken for j in range(len(rest)-2)):
                    continue
                outside = before if other is after else after
                if (outside and outside.group.get("lesson_id") == hit.group.get("lesson_id")
                        and hit.group.get("lesson_id") != other.group.get("lesson_id")):
                    continue
            else:
                # 同一句两次朗读之间，讲解句中几个字词不另立练习。
                if not (before and after and before.group["id"] == after.group["id"]):
                    continue
                spoken = text[hit.start:hit.end]
                terms = [hanzi(u["text"]) for u in hit.group["units"]]
                if any(t in spoken and t not in other.target for t in terms):
                    continue
            hit.group = other.group
            break
    return _merge_adjacent(hits)


def _activities(hits, text):
    """同课相邻几句读完又按原顺序连读，保留复习范围，不创建第二套切点。"""
    result = []
    hits = _resolve_fragments(hits, text)
    i = 0
    while i < len(hits):
        hit = hits[i]
        lesson = hit.group.get("lesson_id")
        repeat = 0
        if lesson and hit.group["type"] == "sentence":
            for j in range(len(result)-1, -1, -1):
                prev = result[j]
                if prev.group.get("lesson_id") != lesson or prev.group["type"] != "sentence":
                    break
                n = len(result) - j
                if n >= 2 and i+n <= len(hits) and all(
                        result[j+k].group["id"] == hits[i+k].group["id"] for k in range(n)):
                    repeat = n
                    break
        if repeat:
            result[-1].reviews.extend(hits[i:i+repeat])
            i += repeat
        else:
            result.append(hit)
            i += 1
    return result


def _include_retries(matches, text, owners):
    """已确认分组两端的零散复读可补回原组，不能独立生成切点或跨过另一组。"""
    for i, hit in enumerate(matches):
        terms = {hanzi(u["text"]) for u in hit.group["units"]}
        lower = matches[i-1].activity_end if i else 0
        upper = matches[i+1].start if i+1 < len(matches) else len(text)
        for step in ((-1,) if hit.reviews else (-1, 1)):
            cursor = hit.start-1 if step < 0 else hit.end
            skipped = 0
            while lower <= cursor < upper and skipped <= 2:
                row = owners[cursor]
                a, b = bisect_left(owners, row), bisect_right(owners, row)
                if a < lower or b > upper:
                    break
                value = text[a:b]
                if hit.group["type"] == "sentence":
                    retry = len(value) >= 3 and any(value in t for t in terms)
                else:
                    retry = value in terms
                if retry:
                    hit.start = min(hit.start, a)
                    hit.end = max(hit.end, b)
                    skipped = 0
                else:
                    skipped += 1
                cursor = a-1 if step < 0 else b


def locate(text, owners, candidates):
    """候选范围仅限制搜索窗口。先锁定句子，再在剩余内容中找词组和字组。"""
    groups = {"sentence": [], "word": [], "character": []}
    for group, start, end in candidates:
        groups[group["type"]].append((group, start, end))

    selected = []
    for kind, entries in groups.items():
        offers = []
        for group, start, end in entries:
            terms = [hanzi(u["text"]) for u in group["units"]]
            for a, b in _available(start, end, selected):
                if kind == "sentence":
                    offers.extend(_sentences(group, "".join(terms), text[a:b], a))
                else:
                    offers.extend(_lists(group, terms, text[a:b], a))
        taken = set()
        for hit in sorted(offers, key=lambda h: -h.score):
            span = range(hit.start, hit.end)
            if taken.isdisjoint(span):
                selected.append(hit)
                taken.update(span)
        selected.sort(key=lambda h: h.start)

    result = _activities(selected, text)
    _include_retries(result, text, owners)
    return result
