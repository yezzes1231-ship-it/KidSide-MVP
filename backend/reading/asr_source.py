"""复用原始 ASR，按音频指纹、模型、分块和完整话轮校验缓存。"""
import json
import re
from collections import Counter, defaultdict

from backend.materials import hanzi
from backend.split import qwen_transcribe as asr


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def timestamps(sentence, offset, end):
    words=[]
    for word in sentence.get('words') or []:
        try:
            a,b=offset+round(word['begin_time']),offset+round(word['end_time'])
            if not offset<=a<b<=end+1000 or a>=end:
                continue
            words.append(dict(text=word['text'],start=a,end=min(b,end),
                              speaker_id=word.get('speaker_id',sentence.get('speaker_id'))))
        except (KeyError,TypeError,ValueError):
            continue
    return words


def load_blocks(folder,sha,duration,expected=None):
    # 同一录音多次识别可能不同，绝不混用不同运行的句子和字词。
    blocks=[]
    for path in folder.glob(asr.MODEL+'-*.json'):
        raw=read(path)
        if raw['model']==asr.MODEL and raw['audio_sha256']==sha:
            blocks.append(raw)
    cursor=0
    rows=[]
    for block,d in enumerate(sorted(blocks,key=lambda x:x['start_ms']),1):
        a,b=d['start_ms'],d['end_ms']
        if a!=cursor or not a<b<=duration:
            return None
        cursor=b
        for sentence in d['sentences']:
            for row in asr.normalize([sentence],a,b,block):
                row['words']=timestamps(sentence,a,b)
                rows.append(row)
    if cursor!=duration or not rows:
        return None
    rows.sort(key=lambda r:r['start_ms'])
    if expected is not None and [{k:v for k,v in r.items() if k!='words'} for r in rows]!=expected:
        return None
    return rows


def identify(rows):
    """每个 ASR 分块单独推断。身份与声纹编号分离，证据不足时仍保留编号。"""
    groups=defaultdict(list)
    for r in rows:
        groups[r['block']].append(r)
    mappings=[]
    for block,turns in groups.items():
        ids=list(dict.fromkeys(t['speaker_id'] for t in turns if t['speaker_id'] is not None))
        scores=Counter()
        reasons=defaultdict(set)
        pairs=defaultdict(set)
        for i,t in enumerate(turns):
            who=t['speaker_id']
            if who is None:
                continue
            text=hanzi(t['text'])
            if re.search('这是什么字|这个是什么|怎么读|怎么念|你再看|从头读|你继续|手指着|跟着你念|里面有什么|跟我读',text):
                scores[who]+=3
                reasons[who].add('教学提问或指令')
            if re.match('^(嗯|啊|哦)?(对了|对呀|对啊|真棒|很好|没错|非常棒)',text):
                scores[who]+=2
                reasons[who].add('回应或肯定')
            if re.match('^(我)?(不知道|不会读|不认识)',text):
                scores[who]-=2
                reasons[who].add('表达不确定')
            if i and text and turns[i-1]['speaker_id'] in ids and turns[i-1]['speaker_id']!=who:
                if hanzi(turns[i-1]['text'])==text:
                    pairs[who].add(text)
        # 先后顺序只作辅助，不能单凭谁先读判断身份。
        for who in ids:
            if len(pairs[who])>=3:
                scores[who]+=1
                reasons[who].add('多次接续复述')
        roles={}
        if len(ids)==2:
            parent,child=sorted(ids,key=lambda x:scores[x],reverse=True)
            if scores[parent]-scores[child]>=3 and scores[child]<2:
                roles={parent:'家长',child:'孩子'}
        for j,who in enumerate(ids):
            label='说话人 '+(chr(65+j) if j<26 else str(j+1))
            mappings.append(dict(block=block,id=who,label=label,role=roles.get(who,label),
                                 evidence=sorted(reasons[who]),inferred=who in roles))
        lookup={m['id']:m for m in mappings if m['block']==block}
        for r in turns:
            m=lookup.get(r['speaker_id'])
            r['role']=m['role'] if m else '未分离'
            r['speakerLabel']=m['label'] if m else '未分离'
    return mappings
