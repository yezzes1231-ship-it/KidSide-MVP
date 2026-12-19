"""只定位教材字位和原始证据。时间一律为原录音毫秒，不用教材拼音生成实听音。"""
import re
from collections import defaultdict
from functools import lru_cache
from pypinyin import Style, pinyin
from backend.materials import hanzi
from .sequence_alignment import align_run, partial_attempts


@lru_cache(maxsize=4096)
def readings(ch):
    return set(pinyin(ch, style=Style.NORMAL, heteronym=True)[0])


def locate(text, units):
    """精确原文优先。连续字位允许同音转写；错读须有足够的相邻原文支持。"""
    if not text:
        return [], []
    scored = []
    for unit in units:
        for i in range(len(unit)-len(text)+1):
            part = unit[i:i+len(text)]
            points = [3 if ch==p['char'] else 2 if p['reference'][0] in readings(ch) else 0
                      for ch,p in zip(text,part)]
            if min(points)>0 or (len(text)>=3 and points.count(0)<=len(text)//3):
                scored.append(((sum(points),len(text)==len(unit)),part,points))
    if not scored:
        return [], []
    best = max(s[0] for s in scored)
    top = [(part,points) for score,part,points in scored if score==best]
    if len(top)>1:
        return [], sorted({p['index'] for part,_ in top for p in part})
    part,points=top[0]
    return [(p['index'], i, ('上下文','', '同音','原文')[points[i]]) for i,p in enumerate(part)], []


def anchors(t, units):
    raw = t['text']
    text = hanzi(raw)
    if re.search('这是什么字|这个是什么字',text):
        return [], []
    hits, options = locate(text,units)
    if hits and all(m!='上下文' for _,_,m in hits):
        return hits, []
    # 重启音与完整词同在一句时，优先保留实际读到的后缀，不把重复开头塞进另一个词。
    # 允许多次从开头重新读。先找完整的教材后缀，再验证前面每段确为该后缀的开头。
    longest=max((len(unit) for unit in units),default=0)
    for off in range(max(1,len(text)-longest),len(text)):
        suffix=text[off:]
        if text[0]!=suffix[0] and text[:off]!=suffix[-off:]:
            continue
        exact, _ = locate(suffix,units)
        if not exact or any(m!='原文' for _,_,m in exact):
            continue
        starts={0}
        for j in range(off):
            if j in starts:
                for n in range(min(off-j,len(suffix))):
                    if text[j+n]!=suffix[n]:
                        break
                    starts.add(j+n+1)
        if off in starts or text[:off]==suffix[-off:]:
            return [(k,i+off,m) for k,i,m in exact], []
    # 保留原话；只在定位时按停顿拆开，处理一次读多字、重复尝试及句末自改。
    parts = [hanzi(x) for x in re.split(r'[，。！？、,!?；：\s]+',raw) if hanzi(x)]
    if len(parts)>1:
        found, uncertain, off = [], [], 0
        for part in parts:
            sub, choices = anchors({"text":part},units)
            if len(set(part))==1 and len(part)>1 and len(parts)>1 and len(sub)==1:
                sub=[]
            found.extend((k,i+off,m) for k,i,m in sub)
            uncertain.extend(choices)
            off += len(part)
        if found or uncertain:
            # 跨标点的连续原文可消除局部重复的歧义；保留未能定位的其他候选。
            for unit in units:
                phrase=''.join(p['char'] for p in unit)
                for off in range(len(text)):
                    for size in range(min(len(phrase),len(text)-off),2,-1):
                        piece=text[off:off+size]
                        j=phrase.find(piece)
                        if j<0 or phrase.find(piece,j+1)>=0:
                            continue
                        if sum(piece in ''.join(p['char'] for p in u) for u in units)>1:
                            continue
                        for n in range(size):
                            if not any(x[1]==off+n for x in found):
                                found.append((unit[j+n]['index'],off+n,'原文'))
                        break
            return sorted(found,key=lambda x:x[1]), sorted(set(uncertain)-{x[0] for x in found})
    if hits:
        # 句尾的孤立错音无法仅靠前文唯一定位，保留为候选。
        while hits and hits[-1][2]=='上下文':
            options.append(hits.pop()[0])
        return hits, options
    core = re.sub(r'^(?:对了|对呀|对啊|对|嗯|啊|哦|我不知道|不知道|应该读|跟我读|读作)', '', text)
    if core and core!=text:
        hits, options = locate(core, units)
        return [(k,i+len(text)-len(core),m) for k,i,m in hits], options
    # 同一话轮内连读多个教材项；不能只凭聊天里出现过一个字就认定其归属。
    if len(text)>1:
        paths = {0: []}
        for off in range(len(text)):
            if off not in paths:
                continue
            for unit in units:
                phrase = ''.join(p['char'] for p in unit)
                if phrase and text.startswith(phrase,off):
                    paths[off+len(phrase)] = paths[off]+[(p['index'],off+i,'原文') for i,p in enumerate(unit)]
        if len(text) in paths:
            return paths[len(text)], []
    return [], options


def word_map(t):
    # 整词只返回一个起止区间时，同词的多个字共享该时间，不拆分估算。
    indices=[j for j,w in enumerate(t['words']) for _ in hanzi(w['text'])]
    if ''.join(hanzi(w['text']) for w in t['words'])!=hanzi(t['text']):
        if indices:
            t['warnings'].append('字词内容与整句不同，仅保留原话时间')
        return []
    return indices


def build(segment, rows):
    group = segment.get('audio_group') or {}
    start,end=segment['start_ms'],segment['end_ms']
    asr=[dict(source=i,start=r['start_ms'],end=r['end_ms'],text=r['text'],words=r.get('words',[]),
              speaker_id=r.get('speaker_id'),block=r['block'],role=r['role'],speakerLabel=r['speakerLabel'],
              warnings=[]) for i,r in enumerate(rows) if r['start_ms']<end and r['end_ms']>start]
    maps=[word_map(t) for t in asr]
    warnings=[] if group else ['本地教材未匹配，请查看单元原话。']
    positions,units=[],[]
    for u in group.get('units',[]):
        unit=[]
        for pos,(ch,py,tone) in enumerate(u['syllables'],1):
            p=dict(index=len(positions),unit=u['id'],text=u['text'],position=pos,
                   char=ch,reference=[py,tone],links=[])
            positions.append(p)
            unit.append(p)
        units.append(unit)
    target="".join(p["char"] for p in positions)
    linked=[]
    def attach(i,k,method,offset=None):
        t=asr[i]
        j=maps[i][offset] if offset is not None and maps[i] else None
        if k in linked[i] and j is None and any(l['turn']==i for l in positions[k]['links']):
            return
        source=t['words'][j] if j is not None else t
        if source['end']<=start or source['start']>=end:
            return
        kind='话轮' if j is None else '整词' if len(hanzi(source['text']))>1 else '单字'
        positions[k]['links'].append(dict(turn=i,method=method,word=j,timing=kind,
            start=source['start'],end=source['end'],offset=offset))
        linked[i].add(k)
    last=None
    for i,t in enumerate(asr):
        linked.append(set())
        hits,choices=anchors(t,units)
        chars=hanzi(t['text'])
        prior=asr[i-1] if i else None
        consecutive=(prior and t['block']==prior['block'] and t['speaker_id'] is not None
                     and prior['speaker_id']==t['speaker_id'] and t['start']-prior['end']<=5000)
        if t['role']=='孩子':
            aligned=align_run(t,target,hits,last if consecutive else None)
            if aligned:
                hits,choices=aligned,[]
        last=next((k for k,n,m in hits if m=='原文' and n==len(chars)-1),None)
        t['candidates']=choices
        for k,n,method in hits:
            # 同一条原话转向其他教材项时，仅凭同音不能证明又回到了很早的字。
            # 原话仍完整保留在明确读出的项目下，同音候选交给人核对。
            if (method=='同音' and any(m=='原文' and abs(x-k)>1 and
                    positions[k]['unit']!=positions[x]['unit'] for x,_,m in hits)):
                t['candidates']=sorted(set(t['candidates'])|{k})
                continue
            attach(i,k,method,n)
    # 句子在相邻 ASR 行中被切开时，用跨行的连续文字消除重复字歧义。
    # 两侧都必须有逐字原文锚点，不能跨说话人拼接。
    for i in range(len(asr)-1):
        a,b=asr[i:i+2]
        if (a['speaker_id'] is None or a['speaker_id']!=b['speaker_id']
                or a['block']!=b['block'] or a['role']!=b['role']
                or not (a['candidates'] or b['candidates'])):
            continue
        x,y=hanzi(a['text']),hanzi(b['text'])
        for unit in units:
            phrase=''.join(p['char'] for p in unit)
            for cut in range(1,len(unit)):
                before,after=0,0
                while before<min(cut,len(x)) and x[-1-before]==phrase[cut-1-before]:
                    before+=1
                while after<min(len(unit)-cut,len(y)) and y[after]==phrase[cut+after]:
                    after+=1
                if not before or not after or before+after<3:
                    continue
                hits,_=locate(phrase[cut-before:cut+after],units)
                if not hits or hits[0][0]!=unit[cut-before]['index']:
                    continue
                for diff in range(-before,after):
                    k=unit[cut+diff]['index']
                    j=i if diff<0 else i+1
                    t=asr[j]
                    if k not in t['candidates'] or k in linked[j]:
                        continue
                    offset=len(x)+diff if diff<0 else diff
                    attach(j,k,'跨行原文',offset)
                    t['candidates'].remove(k)
    partial_attempts(asr,linked,positions,attach)
    # 在整个片段查找前后可定位的话轮。追问可指向更早的字，不默认落在句尾。
    direct=[i for i,x in enumerate(linked) if x]
    for i,t in enumerate(asr):
        if linked[i]:
            continue
        prev=next((j for j in reversed(direct) if j<i),None)
        nxt=next((j for j in direct if j>i),None)
        left=linked[prev] if prev is not None else set()
        right=linked[nxt] if nxt is not None else set()
        text=hanzi(t['text'])
        ask=bool(re.search('什么字|是什么|哪个字|这个字|怎么读|再看|怎么念|再读|读一下|第.+个字',text))
        named={p['index'] for p in positions if p['char'] in text}
        candidates=set(t['candidates'])
        chosen=set()
        if candidates:
            near=candidates & (left | right)
            if len(near)==1:
                chosen=near
        elif ask and len(right)==1:
            chosen=right
        elif not ask and left and left==right and (left & named or len(left)==1):
            chosen=left
        elif not ask and len(left & right)==1 and len(left)==1:
            chosen=left & right
        elif not ask and len(left)>1 and len(left & named)>1 and text.startswith(('对了','对呀','嗯')):
            chosen=left & {p['index'] for p in positions if p['char'] in text[2:]}
        elif not ask and left and len(left)>1 and len(named & left)==1:
            chosen=named & left
        elif len(named)==1 and named & (left | right):
            chosen=named
        elif len(left)>1 and re.fullmatch('对|对了|嗯|对呀',text) and prev is not None:
            chosen={max(left)} if len({positions[k]['unit'] for k in left})>1 else set()
        elif len(left)==1 and (left & named or re.fullmatch('嗯|啊|再说一遍|你说一下|不知道|对呀|啊对呀|对了|对|很好|真棒',text)):
            chosen=left
        elif len(left)==1 and prev is not None and i-prev<=3 and not ask and any(
                hanzi(asr[j]['text']) in ('你说一下','再说一遍') for j in range(prev+1,i)):
            chosen=left
        if not chosen and not candidates and not ask and prev is not None and i>prev+1:
            # 后续对话仍在提及同一字，沿用上句的唯一归属。
            if len(linked[i-1])==1 and linked[i-1] & named:
                chosen=linked[i-1]
        if chosen:
            for k in sorted(chosen):
                attach(i,k,'关联原话')
        elif not candidates and ask:
            t['candidates']=sorted(right or left)
    # 家长复读一段唯一的教材前缀后停下提问。只有后续回应也印证下一字时，
    # 才把追问、第一次尝试与重试关联回该位置，不用目标字覆盖原话。
    focus={}
    for i,t in enumerate(asr):
        if not re.search(r'(?:这个是|这个字|这是什么字|下一个字|接下来呢)$',hanzi(t['text'])):
            continue
        seq=sorted(linked[i])
        if len(seq)<2 or seq[-1]-seq[0]+1!=len(seq):
            continue
        k=seq[-1]+1
        if k>=len(positions) or positions[k]['unit']!=positions[k-1]['unit']:
            continue
        prefix=''.join(positions[n]['char'] for n in seq)
        if prefix not in hanzi(t['text']):
            continue
        for j in range(i+1,len(asr)):
            reply=asr[j]
            if reply['block']!=t['block'] or linked[j]-{k}:
                break
            content=hanzi(reply['text'])
            if content.startswith(positions[k]['char']):
                for r in range(i,j+1):
                    if k not in linked[r]:
                        attach(r,k,'追问上下文',0 if r>i else None)
                    if r>i:
                        asr[r]['candidates']=[]
                focus[j]=k
                break
            if len(content)!=1 or reply['speaker_id']==t['speaker_id']:
                break
    # 对话明确点到某个字的构成时，后续应答保留在同一讨论中。
    # 同一字出现多次而不能定位时，整组对话只列为候选，不随意选一个位置。
    discussion=[]
    for i,t in enumerate(asr):
        text=hanzi(t['text'])
        match=re.search(r'(.)[里中]?(?:面)?有(?:什么|哪)|(.)(?:怎么写|是什么偏旁|是什么部首)',text)
        if match and ('？' in t['text'] or '?' in t['text']):
            ch=match[1] or match[2]
            discussion=[p['index'] for p in positions if p['char']==ch]
            if focus.get(i) in discussion:
                discussion=[focus[i]]
        elif linked[i] or t['candidates']:
            discussion=[]
        if discussion and not linked[i]:
            if len(discussion)==1:
                attach(i,discussion[0],'关联原话')
            else:
                t['candidates']=discussion.copy()
    textbook_view(asr,positions,attach)
    for p in positions:
        p['links'].sort(key=lambda l:(l['turn'],l['start']))
    return dict(index=segment['index'],start=start,end=end,title=group.get('title'),kind=group.get('type'),
                positions=positions,asr=asr,warnings=warnings,
                unlinked=[i for i,x in enumerate(linked) if not x])


def textbook_view(asr, positions, attach):
    """从原话派生校对视图。结构定位和实际发音分开，推测不参与后续对话匹配。"""
    offsets = [defaultdict(list) for _ in asr]
    for p in positions:
        for link in p['links']:
            if link['offset'] is not None:
                offsets[link['turn']][link['offset']].append((p,link))
    for i,t in enumerate(asr):
        t['corrections']=[]
        chars=hanzi(t['text'])
        by_offset=offsets[i]
        # 连读中只有一个字未定位。其余原文字位必须严格连续，且前后有原文锚点。
        if (len(chars)>=3 and len(by_offset)==len(chars)-1
                and all(len(v)==1 and v[0][1]['method']=='原文' for v in by_offset.values())):
            bases={v[0][0]['index']-n for n,v in by_offset.items()}
            n=next(j for j in range(len(chars)) if j not in by_offset)
            if len(bases)==1:
                base=next(iter(bases))
                k=base+n
                prior=i>0 and t['block']==asr[i-1]['block'] and t['speaker_id']==asr[i-1]['speaker_id']
                left=n>0 or (prior and any(len(v)==1 and v[0][0]['index']==k-1 and
                        v[0][1]['method']=='原文' for v in offsets[i-1].values()))
                if (0<=base and base+len(chars)<=len(positions) and left and n+1<len(chars)
                        and chars[n] not in {p['char'] for p in positions}
                        and not (set(t['candidates'])-{k})):
                    attach(i,k,'字序推测',n)
                    by_offset[n].append((positions[k],positions[k]['links'][-1]))
                    t['candidates']=[x for x in t['candidates'] if x!=k]
        replacements={}
        for n,options in sorted(by_offset.items()):
            if len(options)!=1:
                continue
            p,link=options[0]
            if chars[n]==p['char'] or link['method'] not in ('同音','字序推测'):
                continue
            if len(by_offset)!=len(chars):
                continue
            label='同音候选' if link['method']=='同音' else '字序推测'
            replacements[n]=p['char']
            t['corrections'].append(dict(offset=n,index=p['index'],original=chars[n],
                                         target=p['char'],method=label,word=link['word']))
            t['warnings'].append(f"第 {p['index']+1} 字为教材推测，保留原始转写")
        counter=iter(range(len(chars)))
        t['textbookText']=''.join(replacements.get(next(counter),c) if hanzi(c) else c for c in t['text'])
