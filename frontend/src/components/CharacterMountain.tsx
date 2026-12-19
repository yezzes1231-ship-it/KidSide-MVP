import { useEffect, useMemo, useState } from 'react';
import mountain from '../assets/reading-mountain.webp?inline';
import { mountainSlots, mountainProgress } from '../lib/mountainLayout';

// Contour of the painted hill, with the foreground worm left outside the ink.
const hill = 'M81 180 Q103 154 145 148 Q191 139 217 150 Q257 166 282 202 Q304 225 313 264 Q327 309 325 347 Q325 382 309 397 Q307 385 300 380 Q288 375 290 386 Q291 391 298 398 L300 409 Q280 429 246 431 Q171 437 87 432 Q49 431 36 411 Q17 381 20 342 Q19 303 40 255 Q51 211 81 180Z';
const worm = 'M290 384 Q290 377 296 379 Q304 381 309 395 L312 411 Q322 425 330 416 L365 407 V445 H295 L298 400 Q299 398 293 391Z';

// Remember the last visible level when a recording takes the parent away from home.
let lastDisplayed: number | undefined;
function useClimbProgress(target: number) {
  const [progress, setProgress] = useState(() => lastDisplayed ?? target);
  useEffect(() => {
    const from = lastDisplayed ?? target;
    if (from === target || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      lastDisplayed = target;
      setProgress(target);
      return;
    }
    const start = performance.now();
    let frame: number;
    const advance = (now: number) => {
      const t = Math.min(1, (now - start) / 650);
      const value = from + (target - from) * t * t * (3 - 2 * t);
      lastDisplayed = value;
      setProgress(value);
      if (t < 1) frame = requestAnimationFrame(advance);
    };
    frame = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(frame);
  }, [target]);
  return progress;
}

export function CharacterMountain({ characters, read, onOpen }: { characters: string[]; read: Set<string>; onOpen?: () => void }) {
  const known = characters.filter(character => read.has(character));
  const pending = characters.filter(character => !read.has(character));
  const slots = useMemo(() => mountainSlots(characters.length), [characters.length]);
  const progress = useClimbProgress(characters.length ? known.length / characters.length : 0);
  const { fillPath, ant } = mountainProgress(progress);
  return <figure className="mountain-figure" aria-label="识字进度">
    <button className="open-collection" onClick={onOpen} aria-label={`已独立读出 ${read.size} 个字，查看识字档案`}>
    <svg className="mountain-art" viewBox="0 12 375 436" role="img" aria-labelledby="mountain-title mountain-desc">
      <title id="mountain-title">{`已独立读出 ${known.length} 个字`}</title>
      <desc id="mountain-desc">已独立读出：{known.join('、') || '暂无'}。尚未记录：{pending.join('、') || '暂无'}。</desc>
      <defs>
        <image id="mountain-original" href={mountain} width="375" height="500" preserveAspectRatio="none" />
        <clipPath id="mountain-lower"><path fillRule="evenodd" clipRule="evenodd" d={'M0 202 H375 V445 H0Z ' + worm} /></clipPath>
        <clipPath id="mountain-body"><path d={hill} /></clipPath>
        <clipPath id="ant-crop"><rect x="76" y="89" width="75" height="93" /></clipPath>
        <filter id="ant-cutout" colorInterpolationFilters="sRGB" filterUnits="userSpaceOnUse" x="76" y="89" width="75" height="93">
          <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -5 0 0 4.24 0" />
        </filter>
        <g id="mountain-source">
          <use href="#mountain-original" />
          <g clipPath="url(#ant-crop)">
            <rect x="76" y="89" width="75" height="93" fill="white" />
            <g clipPath="url(#mountain-body)">
              <use href="#mountain-original" transform="translate(-57 0)" />
            </g>
          </g>
        </g>
        <clipPath id="mountain-level"><path className="mountain-level" d={fillPath} /></clipPath>
        <filter id="mountain-paper" colorInterpolationFilters="sRGB">
          <feColorMatrix values="0 -.18 1.18 0 0  0 -.18 1.18 0 0  0 -.18 1.18 0 0  0 0 0 1 0" />
        </filter>
        <filter id="mountain-blue" colorInterpolationFilters="sRGB">
          <feColorMatrix values="0 -.40 2.65 0 -2.04  0 -.26 1.73 0 -.92  0 -.10 .68 0 .30  0 0 0 1 0" />
        </filter>
        <g textAnchor="middle" dominantBaseline="central" id="mountain-letters">
          {[...known, ...pending].map((character, i) => {
            const { x, y, size, angle } = slots[i];
            return <text key={character} x={x} y={y} fontSize={size} transform={`rotate(${angle} ${x} ${y})`}
              className={'mountain-glyph ' + (i < known.length ? 'is-read' : 'is-pending')}>{character}</text>;
          })}
        </g>
      </defs>
      <use href="#mountain-source" />
      <g clipPath="url(#mountain-lower)"><use href="#mountain-source" filter="url(#mountain-paper)" /></g>
      <g clipPath="url(#mountain-body)">
        <g clipPath="url(#mountain-level)">
          <use href="#mountain-source" filter="url(#mountain-blue)" />
        </g>
      </g>
      <g className="rain-ripples" aria-hidden="true">
        <ellipse cx="208" cy="54" rx="2" ry="3" /><ellipse cx="277" cy="48" rx="1.7" ry="3" /><ellipse cx="255" cy="140" rx="1.6" ry="3" />
      </g>
      <g className="mountain-ink">
        <use href="#mountain-letters" />
        <use href="#mountain-letters" clipPath="url(#mountain-level)" className="mountain-letters-on-blue" />
      </g>
      <g className="mountain-ant" transform={`translate(${ant.x} ${ant.y})`} aria-hidden="true">
        <g transform="scale(.57) translate(-113 -173)">
          <use href="#mountain-original" filter="url(#ant-cutout)" />
        </g>
      </g>
    </svg>
    </button>
    <figcaption className="atlas-controls mountain-caption">
      <span className="atlas-legend"><span><i />已独立读出</span><span><i />尚未记录</span></span>
    </figcaption>
  </figure>;
}
