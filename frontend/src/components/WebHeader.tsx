import { useState } from 'react';
import { ChevronDown, UserRound } from 'lucide-react';
import { Brand, Dialog } from './ui';

const nicknameKey = 'home.childNickname';
export function savedNickname() {
  try { return localStorage.getItem(nicknameKey) || '缓缓'; }
  catch { return '缓缓'; }
}

type Props = {
  page: string;
  nickname: string;
  onNameChange: (name: string) => void;
  navigate: (route: string) => void;
};

export default function WebHeader({ page, nickname, onNameChange, navigate }: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(nickname);
  const [error, setError] = useState('');
  const active = ['home', 'guide', 'materials', 'logs'].includes(page) ? page : page === 'record' ? '' : 'history';
  const saveName = () => {
    if (!draft.trim()) return;
    try {
      localStorage.setItem(nicknameKey, draft.trim());
      onNameChange(draft.trim());
      setEditing(false);
    } catch { setError('无法保存昵称，请检查浏览器的存储权限。'); }
  };
  return <>
    <header className="web-header">
      <div className="web-bar">
        <button className="web-brand" onClick={() => navigate('home')} aria-label="KidSide 陪你教｜亲子识字吧 首页">
          <Brand />
        </button>
        <nav aria-label="主导航">
          {[['home','首页'],['history','识字档案'],['materials','教学材料录入'],['guide','使用指南'],['logs','运行日志']].map(([route,label]) =>
            <button key={route} aria-current={active === route ? 'page' : undefined}
              onClick={() => navigate(route)}>{label}</button>)}
        </nav>
        <button className="web-profile" aria-label={nickname + '的个人菜单，修改昵称'} title="修改孩子的昵称"
          onClick={() => { setDraft(nickname); setError(''); setEditing(true); }}>
          <span><UserRound size={18} /></span><strong>{nickname}</strong><ChevronDown size={15} />
        </button>
      </div>
    </header>
    {editing && <Dialog title="孩子的昵称" onClose={() => setEditing(false)} icon={<UserRound size={24} />} actions={<>
      <button type="submit" form="nickname-form" className="button primary" disabled={!draft.trim()}>保存昵称</button>
      <button className="button quiet" onClick={() => setEditing(false)}>取消</button>
    </>}>
      <form id="nickname-form" onSubmit={event => { event.preventDefault(); saveName(); }}>
        <label className="search-field"><input aria-label="昵称" value={draft} onChange={event => setDraft(event.target.value)} /></label>
        {error && <p role="alert">{error}</p>}
      </form>
    </Dialog>}
  </>;
}
