import {Type} from "typebox";
import {execFileSync} from "node:child_process";
import {readdirSync,readFileSync} from "node:fs";
export default function(pi) {
  pi.registerTool({name:"local",label:"本地调查",description:"ls 列目录，read 读相对路径文本文件，read ASR.json 查看说话人话轮（毫秒）。asr 调用本地 Whisper，不带参数听整段，指定 start,end 秒复听局部，返回起止秒、文字和基频统计。pitch 仅辅助。",
   parameters:Type.Object({action:Type.String(),file:Type.Optional(Type.String()),start:Type.Optional(Type.Number()),end:Type.Optional(Type.Number())}),
   async execute(id,p){
    let text; if (p.end != null && (!(p.end > (p.start ?? 0)) || (p.start ?? 0) < 0)) throw Error('无效时间');
    const files=readdirSync('.',{recursive:true}).map(String);
    if(p.action==='ls') text=files.filter(f=>f!=='whisper.json').join('\n');
    else if(p.action==='read' && files.includes(p.file?.replace(/^\.\//,'')) && !p.file.endsWith('whisper.json') && /\.(md|json|py)$/.test(p.file)) text=readFileSync(p.file,'utf8');
    else if(p.action==='pitch' || p.action==='asr') text=execFileSync(JSON.parse(readFileSync('whisper.json','utf8')).python,['-B','audio.py',p.action,...(p.end!=null?[String(p.start??0),String(p.end)]:[])],{encoding:'utf8',timeout:600000,maxBuffer:4194304,env:{PATH:process.env.PATH,PYTHONDONTWRITEBYTECODE:'1',HF_HUB_OFFLINE:'1'}});
    else throw Error("仅可查询本工作区文本或调用音频工具");
    return {content:[{type:'text',text}],details:{action:p.action}};
   }});
}
