import { useMemo, useState } from 'react';
import { ChevronRight, Mic, Upload } from 'lucide-react';
import type { Activity } from '../types';
import { Dialog } from '../components/ui';
import { CharacterMountain } from '../components/CharacterMountain';
import { characterCollection, curriculumFromDocument } from '../lib/characterCollection';
import targetDocument from '../data/characters.md?raw';
import './Home.css';

const curriculum = curriculumFromDocument(targetDocument);

export default function Home({ nickname, activities, navigate, onRecord, onImport, busy }: { nickname: string; activities: Activity[]; navigate: (route: string) => void; onRecord: () => void; onImport: () => void; busy: boolean }) {
  const { characters, read } = useMemo(() => characterCollection(curriculum, activities), [activities]);
  const [sheet, setSheet] = useState<'criteria' | null>(null);
  const close = () => setSheet(null);
  const openCollection = () => navigate('history');
  return <div className="collection-home mountain-home">
    <div className="collection-layout">
      <section className="collection-intro" aria-labelledby="collection-title">
        <h1 id="collection-title">陪你教</h1>
        <p className="record-hint">{read.size
          ? <>在你的陪伴下，<strong>{nickname}</strong>已经会读 <strong>{read.size}</strong> 个字啦！</>
          : <>今天，陪<strong>{nickname}</strong>一起认字吧！</>}</p>
        <div className="collection-actions">
          <button className="button primary record-action" disabled={busy} onClick={onRecord}
            aria-labelledby="record-label" aria-describedby="record-description">
            <span id="record-label"><Mic size={22} />开始记录亲子识字互动</span>
            <small id="record-description">读绘本、认汉字、玩识字游戏，<span>录下每一次陪伴</span></small>
          </button>
          <div className="collection-summary">
            <button className="import-link" disabled={busy} onClick={onImport}><Upload size={15} />{busy ? '正在导入…' : '导入已有音频'}</button>
            <button className="archive-link" onClick={openCollection}>查看识字档案<ChevronRight size={15} /></button>
            <button className="criteria-link" onClick={() => setSheet('criteria')}>计入标准</button>
          </div>
        </div>
      </section>
      <div className="collection-art">
        <CharacterMountain characters={characters} read={read} onOpen={openCollection} />
      </div>
    </div>
    {sheet === 'criteria' && <Dialog title="计入标准" onClose={close}>
      <p>录音中有依据表明{nickname}在得到提示前自己读出了字、词或句子，确认后就把其中的汉字记入档案。同一个字只记一次。</p>
      <p>跟读、提示后才读出、只听过、读错或无法判断的字不计入。</p>
    </Dialog>}
  </div>;
}
