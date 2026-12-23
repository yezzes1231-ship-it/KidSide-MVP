import {piLabel} from '../lib/analysis';
import {useEffect, useState} from 'react';

type Info = {id:string; model?:string; thinking?:string; filename:string; started:string; status:string; calls:number; turns:number; tokens:number|null; ms?:number};
type Log = {summary:Info; events:{label:string; time:string; ms:number; data:Record<string,unknown>}[]};

function metadata(row:Info) {
  return <p>{row.model && <>{piLabel(row.model,row.thinking)}<br/></>}{new Date(row.started).toLocaleString('zh-CN',{hour12:false})} · {row.status}
    {' · '}{row.turns} 轮回复 · {row.calls} 次工具调用
    {row.ms != null && ' · '+(row.ms/1000).toFixed(1)+' 秒'}
    {row.tokens != null && ' · '+row.tokens.toLocaleString()+' tokens'}</p>;
}

function download(log:Log) {
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(log,null,2)],{type:'application/json'}));
  link.download='Pi-'+log.summary.id+'.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}

export default function Logs({id,navigate}:{id?:string; navigate:(route:string)=>void}) {
  const [rows,setRows]=useState<Info[]>();
  const [log,setLog]=useState<Log>();
  const [error,setError]=useState('');
  const [revision,reload]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    setError('');
    fetch('/api/runs'+(id?'/'+encodeURIComponent(id):''),{method:'POST',headers:{'X-Local-Analysis':'1'},signal:controller.signal})
      .then(async response=>{
        if(!response.ok) throw Error();
        const data=await response.json();
        if(id) setLog(data); else setRows(data);
      }).catch(()=>{if(!controller.signal.aborted)setError('无法读取日志，请检查本机实验服务或日志文件。')});
    return ()=>controller.abort();
  },[id,revision]);
  return <section className="run-logs">
    <div className="run-actions">
      {id && <button onClick={()=>navigate('logs')}>← 全部日志</button>}
      <button onClick={()=>reload(v=>v+1)}>刷新</button>
      {log && <button onClick={()=>download(log)}>导出 JSON</button>}
    </div>
    <h1>{log?.summary.filename || 'Pi 运行日志'}</h1>
    <p>日志含家庭对话、教材和分析结果，保存在本机，清除浏览器数据后仍会保留。分享前请先脱敏。</p>
    {error ? <p role="alert">{error}</p> : !log && !rows && <p>正在读取…</p>}
    {rows?.length===0 && <p>还没有日志。下一次开始分析后，这里会显示运行记录。</p>}
    {rows?.map(row=><button className="run-row" key={row.id} onClick={()=>navigate('logs/'+row.id)}>
      <strong>{row.filename} ↗</strong>{metadata(row)}
    </button>)}
    {log && <>
      {metadata(log.summary)}
      <p>下方展示任务执行时的规则和模型回复。修改 Skill 后，新任务会读取更新后的规则。</p>
      <small>{log.summary.id}</small>
      {log.events.map(({label,ms,data},i)=><details key={i}>
        <summary>+{(ms/1000).toFixed(2)}s　{label} {label==='进度' && String(data.message)}</summary>
        {Object.entries(data).map(([key,value])=><div key={key}><b>{key}</b>
          <pre>{typeof value==='string'?value:JSON.stringify(value,null,2)}</pre></div>)}
      </details>)}
    </>}
  </section>;
}
