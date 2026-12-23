import {useState,useEffect} from 'react';
import {piModels, type PiChoice} from '../lib/analysis';
import type {IndependentReading, ReadingDetail, TeachingObject} from '../types';

const names={character:'汉字',word:'词语',sentence:'句子',passage:'短文'};
const instructions={character:'可连续输入多个汉字',word:'每行一个词，或用顿号分隔',sentence:'保留原文标点，一框一个完整条目',passage:'一框一篇，换行保留在同一篇中'};
type Props={
  pi: NonNullable<IndependentReading['pi']>;
  details:ReadingDetail[];
  editing:boolean;
  setEditing:(v:boolean)=>void;
  canPlay:boolean;
  disabled:boolean;
  onSubmit:(targets:TeachingObject[],choice:PiChoice)=>void;
};

function entries(rows:TeachingObject[]) {
  return rows.flatMap(({kind,text})=>{
    const parts=kind==='character'? Array.from(text.replace(/[\s、,，]/gu,'')) :
      kind==='word'?text.split(/[\n、,，]+/u):[text];
    return parts.map(t=>({kind,text:t.trim()})).filter(t=>t.text);
  });
}

export default function ObjectEditor({pi,details,editing,setEditing,canPlay,disabled,onSubmit}:Props) {
  const groups=details.map(d=>d.segment!.audio_group!);
  const initial=groups.map(g=>({kind:g.sourceKind||g.type,text:g.units.map(u=>u.text).join(g.type==='word'?'\n':'')}));
  const [rows,setRows]=useState(initial);
  const [model,setModel]=useState(pi.model||piModels[0].id);
  const [thinking,setThinking]=useState(pi.thinking||'medium');
  const [matched,setMatched]=useState<TeachingObject[]>([]);
  useEffect(()=>{
    if (!editing || !pi.runId || pi.corrected) return;
    const controller=new AbortController();
    fetch('/api/runs/'+encodeURIComponent(pi.runId)+'/materials',{method:'POST',headers:{'X-Local-Analysis':'1'},signal:controller.signal})
      .then(r=>r.ok?r.json():[]).then(data=>{
        if(Array.isArray(data)) setMatched(data.filter(m=>m.kind==='sentence'||m.kind==='passage'));
      }).catch(()=>{});
    return ()=>controller.abort();
  },[editing,pi.runId,pi.corrected]);
  const targets=entries(rows);
  const error=rows.some(r=>!entries([r]).length)||!targets.length?'请填写或移除空白对象。':
    targets.length>100?'一次最多分析 100 个对象。':
    targets.some(t=>!(/[\p{Unified_Ideograph}〇]/u.test(t.text)) || t.text.length>5000)?'每项须包含汉字，长度不超过 5000 个字符。':
    new Set(targets.map(t=>t.text)).size!==targets.length?'请合并重复的教学对象。':'';
  const update=(i:number,patch:Partial<TeachingObject>)=>setRows(rows.map((row,j)=>i===j?{...row,...patch}:row));
  return <section className="object-panel">
    <header><h2>本次教学对象</h2>
      {!editing && canPlay && <button className="text-link" disabled={disabled} onClick={()=>{setRows(initial);setEditing(true)}}>修改教学对象</button>}
    </header>
    {!editing ? <>
      {groups.map(g=><div className="object-line" key={g.id}>
        <b>{names[g.sourceKind||g.type]}</b>
        <span>{g.units.map(u=>u.text).join('、')}</span>
      </div>)}
      {pi.corrected && <small>已按家长修订的原文分析</small>}
      {!canPlay && <small>本机没有原录音，无法重新分析。</small>}
    </> : <fieldset disabled={disabled}>
      <p>填写孩子眼前的原文。即使孩子跳读或读错，也请保留完整句子或短文。</p>
      {matched.length===1 && <details className="pi-info">
        <summary>查看本次匹配的教材原文</summary>
        <p>{matched[0].text}</p>
        <button className="text-link" onClick={()=>setRows(matched)}>用这条原文替换全部对象</button>
      </details>}
      {rows.map(({kind,text},i)=><div className="object-edit" key={i}>
        <div><select aria-label={'第'+(i+1)+'组类型'} value={kind} onChange={e=>update(i,{kind:e.target.value as TeachingObject['kind']})}>
          {Object.entries(names).map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select>
        <button className="text-link" onClick={()=>setRows(rows.filter((_,j)=>j!==i))}>移除</button></div>
        <label>{instructions[kind]}
          <textarea value={text} rows={kind==='passage'?6:kind==='word'?5:3} onChange={e=>update(i,{text:e.target.value})}/>
        </label>
      </div>)}
      <button className="text-link" onClick={()=>setRows([...rows,{kind:'sentence',text:''}])}>＋ 添加一组</button>
      <div className="pi-options">
        <label>分析模型<select value={model} onChange={e=>setModel(e.target.value)}>
          {piModels.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}
        </select></label>
        <label>深度思考<select value={thinking} onChange={e=>setThinking(e.target.value)}>
          <option value="medium">开启（高）</option><option value="off">关闭</option>
        </select></label>
      </div>
      <p>将用原录音重新判断这 {targets.length} 个对象。缺少存档转写时，录音会发送至阿里云百炼生成 ASR 文件。修订内容、转写等会发送给 DeepSeek，可能产生费用。新结果需再次确认。</p>
      {error && <p role="alert" className="inline-error">{error}</p>}
      <div className="object-actions">
        <button className="button primary" disabled={!!error} onClick={()=>onSubmit(targets,{model,thinking})}>重新分析</button>
        <button className="button quiet" onClick={()=>setEditing(false)}>取消修改</button>
      </div>
    </fieldset>}
  </section>;
}
