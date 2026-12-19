"""从连续认读恢复遗漏的原文位置，返回教材下标和原始 ASR 下标。"""
import re
from backend.materials import hanzi


def with_insertion(text, target):
    """在连续教材原文中容许多读一段。两端取原文锚点，歧义不强行分配。"""
    if len(text)<5 or text in target:
        return
    # 从最少的额外音节开始。插读不能吞掉两侧的原文，也不允许跨过没读出的字。
    for size in range(1,min(len(text)//5,len(text)-4)+1):
        found=None
        for left in range(2,len(text)-size-1):
            compact=text[:left]+text[left+size:]
            start=target.find(compact)
            if start<0:
                continue
            if found or target.find(compact,start+1)>=0:
                return
            found=(start,left,size)
        if found:
            return found


def align_run(turn, target, hits, previous):
    text=hanzi(turn['text'])
    if len(text)<3 or not target or len(text)>len(target)*2:
        return
    exact={(k,n) for k,n,m in hits if m=='原文'}
    if len(exact)==len(text):
        return
    insertion=with_insertion(text,target)
    if insertion:
        start,left,size=insertion
        pairs=[(start+n-(size if n>=left else 0),n) for n in range(len(text))
               if n<left or n>=left+size]
        if exact.issubset(pairs):
            turn['insertions']=[dict(offset=left,text=text[left:left+size])]
            return [(k,n,'原文') for k,n in pairs]
    # 连续朗读在 ASR 中换行。上行末字和本行后续原文决定位置，空缺留给教材校对。
    if previous is None:
        return
    start=previous+1
    part=target[start:start+len(text)]
    if len(part)!=len(text):
        return
    pairs=[(start+n,n) for n,(a,b) in enumerate(zip(part,text)) if a==b]
    if len(pairs)>=len(text)-1 and len(pairs)>len(exact) and exact.issubset(pairs):
        return [(k,n,'原文') for k,n in pairs]
    # 行首疑似读错时，连续的后文能锁定它的位置。仅保留实读证据，不改写读音。
    if (not any(n==0 for _,n,_ in hits) and (start+1,1) in exact and (start+2,2) in exact
            and part[0]!=text[0] and text[0] in target):
        return [(start,0,'上下文'),*hits]


def partial_attempts(turns, linked, positions, attach):
    """孩子读出的开头存在多个候选时，用紧接的完整读法确定是哪一个教材项。"""
    for i,t in enumerate(turns[:-1]):
        if linked[i] or not t['candidates'] or t['role']!='孩子':
            continue
        following=turns[i+1]
        if following['start']-t['end']>5000 or following['role'] not in ('孩子','家长'):
            continue
        possible=[]
        for k in set(t['candidates']) & linked[i+1]:
            p=positions[k]
            phrase=hanzi(p['text'])
            if p['position']==1 and len(phrase)>1 and hanzi(following['text'])==phrase:
                possible.append((k,phrase))
        if len(possible)!=1:
            continue
        k,phrase=possible[0]
        # 只收独立说过的片段，避免把聊天中的同字或后续完整答案分配给孩子。
        offset=0
        for part in re.split(r'[，。！？、,!?；：\s]+',t['text']):
            value=hanzi(part)
            if value and len(value)<len(phrase) and phrase.startswith(value):
                for n in range(len(value)):
                    attach(i,k+n,'原文',offset+n)
            offset+=len(value)
        if linked[i]:
            t['candidates']=[]
