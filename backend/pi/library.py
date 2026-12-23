"""按教材原文检索，保留独立练习的边界。"""
import json
from ..split import reading_units as ru
from .engine import HERE

def entries():
    """按书页生成临时检索索引。编号只用于本次候选定位。"""
    for path in sorted((HERE/'materials').glob('*.json')):
        book=json.loads(path.read_text())
        for i,page in enumerate(book['pages'],1):
            content=page['content']
            spans=([line] for line in content) if page['kind'] in ('sentence','passage') else [content]
            for j,terms in enumerate(spans,1):
                yield dict(id=f"{book['id']}-p{i}-{j}",lesson=book['id'],title=book['title'],
                           page=page['page'],kind=page['kind'],terms=terms)



def background_groups(rows,recent=()):
    items=sorted(entries(),key=lambda g: -recent.count(g['lesson']))
    text,owners=ru.timeline(rows)
    if not text:
        return []
    candidates=[]
    for item in items:
        window=dict(id=item['id'],lesson_id=item['lesson'],
                    type='sentence' if item['kind']=='passage' else item['kind'],
                    units=[dict(text=t) for t in item['terms']])
        candidates.append((window,0,len(text)))
    matches=ru.locate(text,owners,candidates)
    by_id={g['id']:g for g in items}
    return [by_id[i] for i in dict.fromkeys(m.group['id'] for m in matches)]
