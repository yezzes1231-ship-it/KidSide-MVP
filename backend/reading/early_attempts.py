"""复核正式切分收短的开头，仅补回能与同一教材开头对齐的连续试读。"""
from backend.materials import hanzi
from backend.split import interaction, stable


def prefix_attempt(text, target):
    """返回可定位的开头。允许重启、短错读，以及错读后重新对齐的连续原文。"""
    for off in range(min(len(text), len(target)+1)):
        if off and (not target.startswith(text[:off]) or not text[off:].startswith(text[:off])):
            continue
        part = text[off:]
        if not part or len(part) > len(target):
            continue
        n = 0
        while n < len(part) and part[n] == target[n]:
            n += 1
        if n == len(part):
            return off, n, n
        if n < 2:
            continue
        end = len(part)
        while end > n and part[end-1] == target[end-1]:
            end -= 1
        if end-n == 1 or (end-n == 2 and len(part)-end >= 2):
            return off, n, end
    return None


def _item_dialogue(seg, rows, first, lower, prior_text):
    """同一教材项在切点两侧分别被读出时，检查两次读音之间的问答。"""
    items = [hanzi(u['text']) for u in seg['audio_group']['units']]
    item = items[0]
    if not item or item in prior_text or not hanzi(rows[first]['text']).startswith(item):
        return []
    other = set(items[1:]) - {item}
    matched = []
    last_reference = first
    for i in range(first-1, -1, -1):
        row = rows[i]
        text = hanzi(row['text'])
        if (row['start_ms'] < lower or rows[i+1]['start_ms']-row['end_ms'] > 5000
                or text in other or interaction._END.search(text) or stable.BREAK.search(text)):
            break
        if item not in text:
            # 没有直接提到目标的回应可以夹在两次提及之间，不能自己决定起点。
            if (interaction._GUIDE.fullmatch(text) or stable._PROMPT.search(text)
                    or stable._HESITATION.fullmatch(text)):
                continue
            if i != last_reference-1 or len(text) > 4:
                break
            continue
        last_reference = i
        # 组词、造句、提问只有关联作用，不把日常说话里出现的字当成单独认读。
        if text == item or (text.endswith(item) and stable._HESITATION.fullmatch(text[:-len(item)])):
            matched.append(dict(source=i, offset=len(text)-len(item), exact=len(item), until=len(item)))
    return matched


def recover(seg, rows, previous):
    window = seg.get('original_window_ms')
    if not seg['start_ms'] or seg.get('shared_audio'):
        return
    # 上一个已分配单元才是硬边界，原始候选时间本身也可能从第二次认读开始。
    available = previous['end_ms'] if previous else 0
    lower = max(window[0], available) if window else seg['start_ms']
    prior_text = hanzi(previous['text']) if previous else ''
    target = ''.join(hanzi(u['text']) for u in seg['audio_group']['units'])
    first = next((i for i,t in enumerate(rows) if t['end_ms'] > seg['start_ms']), len(rows))
    if first == len(rows):
        return
    # 只看原候选范围内未分给别组的话轮，不跨过长停顿、转场或不相干的谈话。
    start = first
    matched = []
    strong = False
    repeated = 0
    for i in range(first-1, -1, -1):
        r = rows[i]
        if r['start_ms'] < lower or rows[i+1]['start_ms']-r['end_ms'] > 5000:
            break
        text = hanzi(r['text'])
        if not text or interaction._END.search(text) or stable.BREAK.search(text):
            break
        anchor = prefix_attempt(text, target)
        if anchor and text not in prior_text:
            offset, exact, until = anchor
            if exact >= 2:
                repeated += 1
                strong |= exact == until or len(text)-offset-until >= 2
            matched.append(dict(source=i, offset=offset, exact=exact, until=until))
        elif not (interaction._GUIDE.fullmatch(text) or stable._PROMPT.search(text)
                  or stable._HESITATION.fullmatch(text)):
            break
        if matched:
            start = i
    # 单个短同字不能证明归属。完整开头或多轮同一开头才可恢复。
    if not strong and repeated < 2:
        matched = []
        start = first
    dialogue = _item_dialogue(seg, rows, first, available, prior_text)
    if dialogue and dialogue[-1]['source'] < start:
        matched.extend(hit for hit in dialogue if hit['source'] < start)
        start = dialogue[-1]['source']
        lower = available
    if not matched:
        return
    begin = max(lower, rows[start]['start_ms']-1000,
                max((r['end_ms'] for r in rows[:start]),default=0))
    if start == 0 and begin < 1000 and not available:
        begin = 0
    if begin >= seg['start_ms'] or begin > rows[start]['start_ms']:
        return
    seg['split_start_ms'] = seg['start_ms']
    seg['start_ms'], seg['start'] = begin, begin/1000
    if 'interaction_rows' in seg:
        seg['split_interaction_rows'] = seg['interaction_rows']
        seg['interaction_rows'] = [start, seg['interaction_rows'][1]]
    seg['early_attempts'] = list(reversed(matched))
