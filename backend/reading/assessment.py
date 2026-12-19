"""第二阶段。按字位读取整组对话，保留第一阶段证据和每次尝试。"""
from collections import Counter, defaultdict
import re

from backend.materials import hanzi
from .evidence import readings

KNOWN = '独立读出'
HELP = '待巩固'
CHECK = '待确认'
ROLES = {'孩子', '家长'}
CORRECTION = re.compile('读错|念错|说错|不对|错了|改过来|应该读|应该念|不是.+(?:是|读)')
MODEL = re.compile('跟我读|跟着我|读作|念作|这个读|这个念|应该读|应该念|读的是')
QUESTION = re.compile('什么字|是什么|怎么读|怎么念|再看|再想|哪个字|读一下|看清楚')
SUPPORT = re.compile('^(?:啊|嗯|哦|哎)?(?:对了|对呀|对啊|对|没错|真棒|很好|非常棒)')
UNSURE = re.compile('不知道|不会读|不认识|你说一下|再说一遍')
DIRECT = {'原文','同音','跨行原文','上下文','字序推测','追问上下文'}


def result(status,reason,events,issue=None):
    return dict(status=status,reason=reason,events=events,issue=issue,
                source='本地规则',reviewable=issue in ('发音分歧','时序冲突','疑似纠音'))


def turn_index(group):
    """补充局部给音和此前的同段尝试。每条补充引用均可回查原话及其时间。"""
    turns=group['asr']
    positions=group['positions']
    direct=defaultdict(set)
    extra=defaultdict(dict)
    for p in positions:
        for link in p['links']:
            if link['method'] in DIRECT and link['offset'] is not None:
                direct[link['turn']].add(p['index'])
    for i,t in enumerate(turns):
        if t['role']!='家长':
            continue
        text=hanzi(t['text'])
        if QUESTION.search(text) or SUPPORT.search(text) or not text:
            continue
        cue=re.sub('^(?:不对|读错了|错了|这个字|这个|应该读|应该念|念作|读作|跟我读|读)+','',text)
        if cue.startswith('是') and len(cue)>1 and not direct[i]:
            cue=cue[1:]
        if not cue or (direct[i] and cue==text):
            continue
        # 话轮中只说出目标的一部分。必须在紧邻的实读中唯一定位，且不能跨教材项。
        for j in (i+1,i-1):
            if not 0<=j<len(turns) or turns[j]['role']!='孩子' or not direct[j]:
                continue
            if j<i and not (CORRECTION.search(text) or cue!=text):
                continue
            matches=[k for k in direct[j] if all(k+n in direct[j] and
                     positions[k+n]['unit']==positions[k]['unit'] and positions[k+n]['char']==ch
                     for n,ch in enumerate(cue))]
            if len(matches)!=1:
                continue
            start=matches[0]
            for n in range(len(cue)):
                k=start+n
                if k not in direct[i]:
                    extra[k][i]=len(text)-len(cue)+n
            # 两个教材项可能有相同开头。孩子先读了这个开头，家长照读后孩子换了结尾。
            # 只有原话、字序、上下轮都吻合时才引用前一轮，不把另一项的结尾迁移过来。
            if (j>i>0 and cue==text and turns[i-1]['role']=='孩子'
                    and turns[i-1]['block']==t['block']==turns[j]['block']
                    and positions[start]['position']==1 and start+len(cue) in direct[j]
                    and positions[start+len(cue)]['unit']==positions[start]['unit']):
                prior=hanzi(turns[i-1]['text'])
                if prior.startswith(cue) and len(prior)>len(cue) and direct[i-1]:
                    old=min(direct[i-1])
                    earlier=positions[old:old+len(cue)]
                    if (len(earlier)==len(cue) and earlier[0]['position']==1
                            and all(x['index'] in direct[i-1] and x['unit']==earlier[0]['unit']
                                    and x['char']==cue[n] for n,x in enumerate(earlier))
                            and not any(turns[r]['role']=='家长' and old in direct[r] for r in range(i-1))):
                        for n in range(len(cue)):
                            if start+n not in direct[i-1]:
                                extra[start+n][i-1]=n
            break
    return direct,extra


def supplement(turn,offset):
    words=turn.get('words',[])
    indices=[j for j,w in enumerate(words) for _ in hanzi(w['text'])]
    if ''.join(hanzi(w['text']) for w in words)!=hanzi(turn['text']):
        return dict(offset=offset,word=None,start=turn['start'],end=turn['end'],method='补充原话')
    j=indices[offset]
    return dict(offset=offset,word=j,start=words[j]['start'],end=words[j]['end'],method='补充原话')


def near_reading(observed, target):
    """只比较 ASR 字的候选读音，不声称听出了真实拼音或声调。"""
    def parts(py):
        initial=re.match(r'^[^aeiouü]*',py).group()
        return initial,py[len(initial):]
    start,final=parts(target)
    for py in readings(observed):
        a,b=parts(py)
        if a==start and b.rstrip('ng')==final.rstrip('ng'):
            return True
        if b==final and (a.rstrip('h')==start.rstrip('h') or {a,start}<={'m','n'}):
            return True
    return False


def separate_activity(group, direct, i, k):
    """孤立的同字若和孩子正在读的教材项相隔其他项目，不能直接解释为提示。"""
    if len(direct[i])!=1:
        return False
    positions=group['positions']
    target=positions[k]['unit']
    for j in range(i+1,len(group['asr'])):
        if group['asr'][j]['role']!='孩子' or not direct[j]:
            continue
        if any(positions[x]['unit']==target for x in direct[j]):
            return False
        context=group['asr'][i:j]
        # 还要有转场证据。独立念出的单字不能仅因教材顺序不同就忽略。
        transition=(len(hanzi(context[0]['text']))>1 or any(
            t['role']=='家长' and QUESTION.search(hanzi(t['text'])) for t in context))
        return bool(transition and max(direct[j])<k)
    return False


def affirmed_reply(turns, links, first, reply, p):
    """只有定位明确的无给音追问、孩子应答、家长确认并继续讨论该字，才用回应消解转写分歧。"""
    i=first['turn']
    j=reply['turn']
    if i==0 or j!=i+1 or turns[i-1]['role']!='家长' or len(hanzi(turns[i]['text']))!=1:
        return False
    if not all(any(l['method']=='追问上下文' for l in links[r]) for r in (i-1,i)):
        return False
    if any(l['offset'] is not None for l in links[i-1]):
        return False
    feedback=hanzi(turns[j]['text'])
    if CORRECTION.search(feedback) or MODEL.search(feedback):
        return False
    # 只接受明确肯定，不把随后单独给出的不同读音视为肯定。
    return bool(feedback.startswith(p['char']) and SUPPORT.match(feedback[1:]))


def assess_position(group,p,direct,extra):
    turns=group['asr']
    links=defaultdict(list)
    for link in p['links']:
        links[link['turn']].append(link)
    k=p['index']
    events=[]
    previous=None
    for i in sorted(set(links)|set(extra[k])):
        t=turns[i]
        raw=t['text']
        text=hanzi(raw)
        role=t['role']
        points=[l for l in links[i] if l['offset'] is not None and l['method'] in DIRECT]
        if i in extra[k]:
            points.append(supplement(t,extra[k][i]))
        methods={l['method'] for l in points}
        sounds=''.join(text[l['offset']] for l in points)
        quote=bool(points)
        kind='相关对话'
        if role=='孩子':
            if quote:
                if methods & {'上下文','字序推测','追问上下文'} and p['char'] not in sounds:
                    kind='读音待核'
                elif methods=={'同音'}:
                    kind='同音尝试'
                else:
                    kind='认读'
            elif UNSURE.search(text):
                kind='求助或犹豫'
        elif role=='家长':
            # 看原话中的实际落点。提问与提示可以在同一句中，提问套语本身不算给音。
            question=QUESTION.search(text)
            if question:
                quote=any(l['offset']<question.start() or l['offset']>=question.end() for l in points)
            if p['char'] not in sounds and not methods.intersection({'同音'}):
                quote=False
            if quote and CORRECTION.search(text) and (len(direct[i])<=1 or i in extra[k]):
                kind='明确纠正'
            elif quote and (MODEL.search(text) or (i in extra[k] and text.startswith('是'))):
                kind='示范'
            elif quote and not previous and separate_activity(group,direct,i,k):
                kind='其他项目的对话'
            elif quote:
                kind='复述' if previous else '提前给音'
            elif question or any(l['method']=='追问上下文' and l['offset'] is None for l in links[i]) or re.fullmatch('嗯|啊|再试试|你再想想',text):
                kind='追问' if previous else '提问'
            elif SUPPORT.search(text):
                kind='认可'
        else:
            kind='身份未确认'
        ev=dict(turn=i,role=role,kind=kind,spoken=sounds,
                start=min((l['start'] for l in points),default=t['start']),
                end=max((l['end'] for l in points),default=t['end']))
        if i in extra[k]:
            ev['link']=points[-1]
        events.append(ev)
        if role=='孩子' and quote:
            previous=ev
    if any(e['role'] not in ROLES for e in events):
        return result(CHECK,'先确认本块的孩子和家长身份。',events,'身份未确认')
    attempts=[i for i,e in enumerate(events) if e['kind'] in ('认读','同音尝试','读音待核')]
    if not attempts:
        return result(CHECK,'没有定位到孩子对这个字的认读，不能仅凭教材或对话推断。',events,'缺少尝试')
    first=attempts[0]
    initial=events[first]
    before=events[:first]
    after=events[first+1:]
    # 时间戳边界允许轻微重叠。实质性叠音不按 ASR 数组顺序确定谁先读。
    for e in events:
        if e['kind'] in ('提前给音','复述','示范') and min(initial['end'],e['end'])-max(initial['start'],e['start'])>120:
            return result(CHECK,'双方读音时间重叠，无法仅靠转写区分先后。',events,'时序冲突')
    if any(e['kind'] in ('提前给音','示范','明确纠正') for e in before):
        return result(HELP,'首次可定位的尝试前，家长已经给出该字读音。',events)
    # 确立本次认读的回应范围。先完成的独立认读不能被另一次练习推翻。
    unanswered=initial
    unresolved=initial['kind']=='读音待核'
    for e in after:
        kind=e['kind']
        if kind=='读音待核':
            unanswered=e
        if kind=='明确纠正':
            return result(HELP,'家长明确纠正了本次尝试，之后的重读不替代首次记录。',events)
        if kind=='示范':
            if unresolved:
                return result(HELP,'此前尝试有分歧，家长示范后才出现目标读音。',events)
            if initial['kind']=='认读':
                return result(KNOWN,'孩子已先读出，之后的示范练习不覆盖这次认读。',events)
            return result(CHECK,'家长在孩子之后给音，需要区分示范纠音和复述。',events,'疑似纠音')
        if kind in ('认可','复述'):
            if unresolved and affirmed_reply(turns,links,unanswered,e,p):
                unanswered['kind']='自主作答'
                e['kind']='认可'
                return result(KNOWN,'家长追问前未给出该字读音。孩子自行作答后家长明确肯定。保留原始转写分歧。',events)
            if unresolved:
                return result(CHECK,'首次转写与教材不同，需要核实家长是在复述还是纠音。',events,'疑似纠音')
            break
        if kind in ('认读','同音尝试'):
            if unresolved:
                e['kind']='自主改读'
                unresolved=False
                continue
            break
    if unresolved:
        i=initial['turn']
        if (len(initial['spoken'])==1 and len(direct[i])>=3
                and any(l['method']=='字序推测' for l in links[i])
                and near_reading(initial['spoken'],p['reference'][0])
                and not any(e['role']=='家长' and e['kind']!='认可' for e in after)):
            initial['kind']='近音尝试'
            return result(KNOWN,'连续认读的前后字能确定位置，转写为近音，未见家长提前给音或纠正。',events)
        return result(CHECK,'转写与教材字音不一致，仅能定位字位，无法确认实际尝试。',events,'发音分歧')
    if any(e['kind']=='自主改读' for e in events):
        return result(KNOWN,'孩子自行改读，改读前未发现家长给出这个字的读音。',events)
    if 'link' in initial:
        return result(KNOWN,'孩子已经先读出这部分，家长重复后孩子换了结尾。',events)
    if initial['kind']=='同音尝试':
        # 文字无法证明是否变调。求助、追问及重新示范并存时，保留争议交给声音复核。
        hesitation=any(UNSURE.search(hanzi(turns[e['turn']]['text'])) for e in events if e['role']=='孩子')
        if hesitation and any(e['kind']=='复述' for e in after):
            return result(CHECK,'孩子有犹豫或求助，家长随后重复读音，需听辨是否伴随纠音。',events,'疑似纠音')
        if not any(e['kind'] in ('复述','认可') for e in after) and len(direct[initial['turn']])==1:
            return result(CHECK,'只有同音转写，缺少上下文或家长回应。',events,'发音分歧')
    if any(e['kind']=='复述' for e in after):
        return result(KNOWN,'孩子在前，家长随后复述，没有发现提前给音或明确纠正。',events)
    return result(KNOWN,'已定位孩子的认读，未发现家长提前给音或明确纠正。',events)


def summarize(group):
    counts=Counter(p['assessment']['status'] for p in group['positions'])
    group['counts']={s:counts[s] for s in (KNOWN,HELP,CHECK)}
    group['reviewCount']=sum(p['assessment']['reviewable'] for p in group['positions'])


def judge(data):
    for g in data['segments']:
        direct,extra=turn_index(g)
        for p in g['positions']:
            p['assessment']=assess_position(g,p,direct,extra)
        summarize(g)
    data['assessmentVersion']='interaction-2.0'
    return data
