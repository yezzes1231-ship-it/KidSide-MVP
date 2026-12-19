import type { Activity, ContentInput, ContentItem, Kind } from '../types.ts';

export const EMPTY_INPUT: ContentInput = { character: '', word: '', sentence: '' };
export const KIND_LABELS: Record<Kind, string> = { character: '汉字', word: '词语', sentence: '句子' };
export const MAX_ITEMS = 100;
export const MAX_TEXT_LENGTH = 500;
const han = /^[\p{Unified_Ideograph}\u3007]$/u;
const variation = /^[\uFE00-\uFE0F\u{E0100}-\u{E01EF}]$/u;
const normalize = (text: string) => text.trim().replace(/\s+/gu, ' ');

/** Split before collapsing whitespace so sentence boundaries survive. */
export function parseContent(input: ContentInput, previous: ContentItem[] = []) {
  const items: ContentItem[] = [];
  const errors: Partial<Record<Kind, string>> = {};
  for (const kind of ['character', 'word', 'sentence'] as Kind[]) {
    const raw = input[kind].replace(/\r\n?/g, '\n').normalize('NFC');
    let parts: string[];
    if (kind === 'character') {
      parts = [];
      let position = 0;
      for (const symbol of raw) {
        position++;
        if (/[\s,，、]/u.test(symbol)) continue;
        if (han.test(symbol)) parts.push(symbol);
        else if (variation.test(symbol) && parts.length > 0 && han.test(parts[parts.length - 1])) parts[parts.length - 1] += symbol;
        else errors.character = `第 ${position} 个字符「${symbol}」不是有效汉字，请修改。`;
      }
    } else parts = raw.split(kind === 'word' ? /[\n,，、]/u : /\n/u);
    const seen = new Set<string>();
    const nextTexts = new Set(parts.map(normalize).filter(Boolean));
    const usedIds = new Set<string>();
    let index = 0;
    for (const part of parts) {
      const text = normalize(part);
      if (!text || seen.has(text)) continue;
      if (!/[^\p{White_Space}\p{Default_Ignorable_Code_Point}]/u.test(text)) {
        errors[kind] = '请填写可见的文字，不能只包含不可见字符。';
        continue;
      }
      if (Array.from(text).length > MAX_TEXT_LENGTH) errors[kind] = `每项最多 ${MAX_TEXT_LENGTH} 个字符，请缩短后再试。`;
      seen.add(text);
      const sameGroup = previous.filter(item => item.kind === kind);
      // Preserve an edited row's identity, while reserving exact matches for reorders.
      const existing = sameGroup.find(item => item.text === text && !usedIds.has(item.id))
        ?? sameGroup.find((item, oldIndex) => oldIndex === index && !usedIds.has(item.id) && !nextTexts.has(item.text));
      if (existing) usedIds.add(existing.id);
      items.push({ id: existing?.id ?? crypto.randomUUID(), kind, text });
      index++;
    }
  }
  if (items.length > MAX_ITEMS) errors.sentence = `本版每次最多填写 ${MAX_ITEMS} 项教学内容，当前有 ${items.length} 项。`;
  return { items, errors, valid: Object.keys(errors).length === 0 };
}

export function toInput(items: ContentItem[]): ContentInput {
  const input = { ...EMPTY_INPUT };
  for (const kind of Object.keys(input) as Kind[]) input[kind] = items.filter(item => item.kind === kind).map(item => item.text).join(kind === 'character' ? ' ' : '\n');
  return input;
}

export function countItems(items: ContentItem[]) {
  return (['character', 'word', 'sentence'] as Kind[]).map(kind => items.filter(item => item.kind === kind).length);
}

export function formatTime(ms: number) {
  const total = Math.floor(Math.max(ms, 0) / 1000);
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
}

export function activityDate(date: string, timezone = 'Asia/Shanghai') {
  return new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', timeZone: timezone }).format(new Date(date));
}

export function reportItems(activity: Activity): ContentItem[] {
  const analysis = activity.analysis;
  return analysis && 'report' in analysis
    ? [...activity.items, ...(analysis.report.detectedItems ?? [])]
    : activity.items;
}
