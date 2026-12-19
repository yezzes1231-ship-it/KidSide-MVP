import type { Activity } from '../types';
import { reportItems } from './content.ts';

const hanCharacters = (text: string) => text.normalize('NFC').match(/[\p{Unified_Ideograph}〇]/gu) ?? [];

// Keep the curriculum editable in the project's original character-list document.
export function curriculumFromDocument(document: string) {
  return document.split(/\r?\n/).filter(line => /^\s*[\p{Unified_Ideograph}〇](?:，[\p{Unified_Ideograph}〇])+\s*$/u.test(line)).flatMap(hanCharacters);
}

// Performances follow the submitted items, then the items detected in the audio.
export function independentCharacters(activity: Activity) {
  const analysis = activity.analysis;
  if (!analysis) return [];
  // 新管线直接返回独立读出的字
  if ('independentCharacters' in analysis && Array.isArray(analysis.independentCharacters)) {
    return analysis.independentCharacters;
  }
  if (!('report' in analysis)) return [];
  const read = new Set<string>();
  reportItems(activity).forEach((item, index) => {
    const performance = analysis.report.performances[index];
    if (performance?.result !== 'independent' || !performance.observation) return;
    for (const character of hanCharacters(item.text)) read.add(character);
  });
  return [...read];
}

// 只展示有明确非独立证据的字。同次录音中独立读过的字优先归入独立组。
export function nonIndependentCharacters(activity: Activity) {
  const analysis = activity.analysis;
  if (!analysis) return [];
  const independent = new Set(independentCharacters(activity));
  const result = new Set<string>();
  if ('independentCharacters' in analysis) {
    if (Array.isArray(analysis.nonIndependentCharacters)) {
      return [...new Set(analysis.nonIndependentCharacters)].filter(ch => !independent.has(ch));
    }
    for (const detail of analysis.details ?? []) {
      for (const row of detail.rows ?? []) {
        if (row.character && ['跟读', '提示后读出', '本次未独立读对'].includes(row.decision)) {
          result.add(row.character);
        }
      }
    }
  } else if ('report' in analysis) {
    reportItems(activity).forEach((item, i) => {
      const p = analysis.report.performances[i];
      if (p?.observation && item.kind === 'character' && ['prompted', 'repeated', 'incorrect'].includes(p.result)) {
        for (const ch of hanCharacters(item.text)) result.add(ch);
      }
    });
  }
  return [...result].filter(ch => !independent.has(ch));
}

export function characterCollection(curriculum: string[], activities: Activity[]) {
  const read = new Set<string>();
  // Existing Web reports predate confirmation. Keep them, applying the same evidence rule.
  const confirmed = activities.filter(item => !item.sample && !item.awaitingConfirmation)
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  for (const activity of confirmed) {
    for (const character of independentCharacters(activity)) read.add(character);
  }
  return { characters: [...new Set([...read, ...curriculum])], read };
}

export function confirmationGroups(activity: Activity, activities: Activity[]) {
  const { read } = characterCollection([], activities);
  const all = [...new Set(independentCharacters(activity))];
  return {
    all,
    added: all.filter(character => !read.has(character)),
    existing: all.filter(character => read.has(character)),
  };
}

export type ReviewChoice = '独立读出' | '本次未独立读对';
export const reviewKey = (index: number, unit: string, position: number) => JSON.stringify([index, unit, position]);

export function applyReview(activity: Activity, choices: Record<string, ReviewChoice>): Activity {
  const analysis = activity.analysis;
  if (!analysis || !('independentCharacters' in analysis) || !analysis.details || !Object.keys(choices).length) return activity;
  const known = new Set(analysis.independentCharacters);
  const practice = new Set(nonIndependentCharacters(activity));
  const details = analysis.details.map(detail => ({
    ...detail,
    rows: detail.rows?.map(row => {
      if (row.decision !== '待确认' || !row.character || !row.unit_id || !row.position || !detail.segment) return row;
      const decision = choices[reviewKey(detail.segment.index, row.unit_id, row.position)];
      if (!decision) return row;
      const independent = decision === '独立读出';
      (independent ? known : practice).add(row.character);
      return {...row, decision, independence: independent ? '独立认读' : '非独立认读',
        originalDecision: row.decision, userConfirmed: true};
    }),
  }));
  return {...activity, analysis: {...analysis, details, independentCharacters: [...known],
    independentCount: known.size, nonIndependentCharacters: [...practice].filter(ch => !known.has(ch))}};
}
