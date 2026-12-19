import { ArrowRight, FileText, Heart, Mic, PencilLine, ShieldCheck, BookOpen, Upload } from 'lucide-react';
import readingMountain from '../assets/reading-mountain.webp?inline';

export default function Guide({ navigate }: { navigate: (route: string) => void }) {
  return <><div className="page-content guide-page"><div className="guide-opening"><div><h1 className="page-title">使用指南</h1><p className="guide-intro">想记下孩子读过的字，可以从书上的一句话开始。</p></div><img src={readingMountain} alt="" width="88" height="104" /></div><section className="guide-steps">{[
    { Icon: Mic, title: '录下你们一起认字的声音', text: '点首页的「开始记录亲子识字互动」，允许使用麦克风后就会开始录音。一起读绘本、玩识字游戏，结束时点「结束并保存」。已有录音也可以直接导入。' },
    { Icon: PencilLine, title: '分析录音，确认识字结果', text: '点「开始分析」，查看将新增的字和档案中已有的字。确认后首页才会更新，也可以从识字档案的识字记录中继续确认。' },
    { Icon: FileText, title: '查看每个字是怎么读的', text: '报告会标出孩子是自己读出、经过提示才读出，还是跟读。点「回听依据」可以听当时的录音。' },
  ].map(({ Icon, title, text }, index) => <article key={title}><span className="guide-step-icon"><Icon size={20} strokeWidth={1.4} /><small>0{index + 1}</small></span><div><h2>{title}</h2><p>{text}</p></div></article>)}</section><div className="guide-principles"><Heart size={21} strokeWidth={1.4} /><h2>哪些字会在首页点亮？</h2><p>只记入有录音依据、孩子在提示前独立读出的汉字。独立读出的词语和句子也按字计入，同一个字只算一次。跟读、读错或无法判断的字不计入。点字山可进入识字档案，查看全部已确认的字，点右上角的个人菜单可修改昵称。</p></div><section className="guide-faq"><h2>开始之前，你可能想知道</h2><details><summary><ShieldCheck size={16} />录音存在哪里？</summary><p>录音与报告保存在当前浏览器。上传分析时，录音会发送至阿里云百炼。配置 DeepSeek 后，系统还可能向其发送转写和教材内容，用于匹配教材和划分教学片段。同一个地址、同一个浏览器再次打开可以继续；清理站点数据或关闭隐私窗口可能清除本地记录。</p></details><details><summary><BookOpen size={16} />现在能生成真实报告吗？</summary><p>配置百炼密钥后，上传录音即可查看识字报告，了解孩子本次回应、家长有效做法和下次建议。试用报告未经人工校对。</p></details><details><summary><Upload size={16} />可以导入什么音频？</summary><p>支持在桌面 Chrome 中导入 WebM、M4A、MP3 和 WAV，单份不超过 128 MB。页面会尝试解码实际文件，不凭扩展名判断是否有效。</p></details></section><button className="button primary" onClick={() => navigate('home')}>回到首页<ArrowRight size={17} /></button></div></>;
}
