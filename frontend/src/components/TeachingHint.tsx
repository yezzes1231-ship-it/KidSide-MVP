import { useEffect, useState } from 'react';
import { BookOpen, ChevronDown, MessageCircle, Play, RotateCcw, X } from 'lucide-react';

type Scene = 'search' | 'wait';
const examples = {
  search: [
    { at: 0, speaker: '家长', text: '我们看看这个“文”字。' },
    { at: 1350, speaker: '家长', text: '文……文……文……' },
  ],
  wait: [
    { at: 0, speaker: '家长', text: '你看看，这个字怎么读？' },
    { at: 4100, speaker: '孩子', text: '文。' },
  ],
};

function TeachingCard({ dismiss }: { dismiss: () => void }) {
  return <article className="word-hint" aria-label="文的教学提示">
    <header className="word-hint-head">
      <span className="word-tile" aria-hidden="true">文</span>
      <div><span className="word-hint-label">用词讲字</span><h3>文具 <small>wén jù</small></h3></div>
      <button type="button" className="icon-button" aria-label="收起教学卡" onClick={dismiss}><X size={16} /></button>
    </header>
    <div className="word-question"><h4>可以这样问孩子</h4>
      <p>“苹果、香蕉、橘子都叫水果。那铅笔、橡皮、尺子，放在一起叫什么？”</p>
    </div>
    <details className="word-next"><summary>孩子一时答不上来<ChevronDown size={15} /></summary>
      <p>拿起铅笔和橡皮说：“这些写字、画画用的东西，都叫<strong>文具</strong>。你还能从笔袋里找出一件文具吗？”</p>
    </details>
    <details className="word-next"><summary>再认一认“文”字<ChevronDown size={15} /></summary>
      <p>把“文具”两个字指给孩子看：“刚才说的文具，第一个字就是<strong>文</strong>。你来指一指，再读一遍。”</p>
    </details>
  </article>;
}

function Example({ scene }: { scene: Scene }) {
  const [line, setLine] = useState(0);
  const [suggested, setSuggested] = useState(false);
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    const next = window.setTimeout(() => setLine(1), examples[scene][1].at);
    const hint = scene === 'search' ? window.setTimeout(() => setSuggested(true), 2750) : undefined;
    return () => { window.clearTimeout(next); window.clearTimeout(hint); };
  }, [scene]);
  const phrase = examples[scene][line];
  return <>
    <div className="example-speech" role="status"><MessageCircle size={15} />
      <div><small>示例对话 · {phrase.speaker}</small><p>{phrase.text}</p></div>
    </div>
    {suggested && (hidden
      ? <button className="hint-restore" onClick={() => setHidden(false)}><BookOpen size={15} />再看“文”的讲法</button>
      : <TeachingCard dismiss={() => setHidden(true)} />)}
  </>;
}

export function TeachingHint({ startOpen = false }: { startOpen?: boolean }) {
  const [open, setOpen] = useState(startOpen);
  const [scene, setScene] = useState<Scene>('search');
  const [run, setRun] = useState(0);
  return <section className="teaching-hint" aria-label="教学提示演示">
    <div className="hint-heading"><h2>教学提示</h2>
      <button className="hint-demo-button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? <X size={14} /> : <Play size={14} />}{open ? '结束演示' : '看个例子'}
      </button>
    </div>
    {open ? <>
      <div className="scene-picker" role="group" aria-label="选择演示情境">
        <button aria-pressed={scene === 'search'} onClick={() => setScene('search')}>家长在找讲法</button>
        <button aria-pressed={scene === 'wait'} onClick={() => setScene('wait')}>等孩子回答</button>
        <button className="replay" aria-label="重播示例对话" onClick={() => setRun(run + 1)}><RotateCcw size={15} /></button>
      </div>
      <Example key={scene + run} scene={scene} />
    </> : <p className="hint-intro">试试讲到“文”字时，怎么用孩子熟悉的词来解释。</p>}
  </section>;
}
