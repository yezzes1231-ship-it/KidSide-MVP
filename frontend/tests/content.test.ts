import test from 'node:test';
import assert from 'node:assert/strict';
import { countItems, EMPTY_INPUT, MAX_ITEMS, MAX_TEXT_LENGTH, parseContent, toInput } from '../src/lib/content.ts';
import { sampleActivities, sampleReports } from '../src/data/samples.ts';

test('Test07/08: group delimiters and duplicates preserve first occurrence', () => {
  const result = parseContent({ character: '到东，东\t到、月', word: '春季、秋季，春季', sentence: '' });
  assert.equal(result.valid, true);
  assert.deepEqual(result.items.map(item => [item.kind, item.text]), [['character', '到'], ['character', '东'], ['character', '月'], ['word', '春季'], ['word', '秋季']]);
});

test('Test09/33: preserve sentence punctuation, split before whitespace normalization', () => {
  const result = parseContent({ ...EMPTY_INPUT, sentence: ' 春天到了，天气很好。\r\n我  爱\t 春天。\r最后一句。' });
  assert.deepEqual(result.items.map(item => item.text), ['春天到了，天气很好。', '我 爱 春天。', '最后一句。']);
  assert.deepEqual(countItems(result.items), [0, 0, 3]);
});

test('Test11: invalid characters are reported, never silently accepted', () => {
  const result = parseContent({ ...EMPTY_INPUT, character: '东A🙂' });
  assert.equal(result.valid, false);
  assert.match(result.errors.character!, /不是有效汉字/);
});

test('Han outside the BMP and variation selectors are single characters', () => {
  const result = parseContent({ ...EMPTY_INPUT, character: '𠀀\u{E0100}，東，〇' });
  assert.equal(result.valid, true);
  assert.equal(result.items.length, 3);
  assert.equal(result.items[0].text, '𠀀\u{E0100}');
});

test('Text limits count Unicode scalars instead of UTF-16 units', () => {
  assert.equal(parseContent({ ...EMPTY_INPUT, word: '𠀀'.repeat(MAX_TEXT_LENGTH) }).valid, true);
  assert.equal(parseContent({ ...EMPTY_INPUT, word: '𠀀'.repeat(MAX_TEXT_LENGTH + 1) }).valid, false);
});

test('Test13: empty drafts are valid drafts', () => {
  const result = parseContent(EMPTY_INPUT);
  assert.equal(result.valid, true);
  assert.deepEqual(result.items, []);
});

test('Words retain internal spaces and NFC normalization occurs before deduplication', () => {
  const result = parseContent({ ...EMPTY_INPUT, word: '小  朋友, é, e\u0301' });
  assert.deepEqual(result.items.map(item => item.text), ['小 朋友', 'é']);
});

test('Blank or invisible-only items cannot be submitted as real content', () => {
  assert.equal(parseContent({ ...EMPTY_INPUT, word: '\u200B\uFEFF' }).valid, false);
});

test('No implicit expansion or cross-group deduplication', () => {
  const result = parseContent({ character: '东', word: '东', sentence: '东边的太阳。' });
  assert.deepEqual(countItems(result.items), [1, 1, 1]);
});

test('Stable IDs survive reordering and editing an existing row', () => {
  const first = parseContent({ ...EMPTY_INPUT, word: '太阳，月亮' });
  const reordered = parseContent({ ...EMPTY_INPUT, word: '月亮，太阳' }, first.items);
  assert.equal(reordered.items[0].id, first.items[1].id);
  const edited = parseContent({ ...EMPTY_INPUT, word: '阳光，月亮' }, first.items);
  assert.equal(edited.items[0].id, first.items[0].id);
  assert.equal(edited.items[1].id, first.items[1].id);
});

test('Input round trips preserve groups and item order', () => {
  const first = parseContent({ character: '东到', word: '春季、秋季', sentence: '春天来了，真好。\n秋天到了。' });
  const next = parseContent(toInput(first.items), first.items);
  assert.deepEqual(next.items, first.items);
});

test('Input count cannot exceed the documented local limit', () => {
  assert.equal(parseContent({ ...EMPTY_INPUT, word: Array.from({ length: MAX_ITEMS + 1 }, (_, i) => `词${i}`).join('、') }).valid, false);
});

test('Example reports stay explicitly marked and linked to exactly one activity', () => {
  for (const report of Object.values(sampleReports)) {
    assert.equal(report.sample, true);
    const activity = sampleActivities.find(item => item.id === report.activityId)!;
    assert.equal(activity.reportId, report.id);
    assert.equal(activity.sample, true);
    assert.equal(activity.audio, undefined);
    assert.deepEqual(report.performances.map(item => item.itemId).sort(), activity.items.map(item => item.id).sort());
    const followUp = report.performances.filter(item => item.result !== 'independent').map(item => item.itemId);
    assert.deepEqual(report.followUpItemIds, followUp);
    for (const item of report.performances) if (item.observation) {
      assert.ok(item.observation.startMs >= 0);
      assert.ok(item.observation.startMs < item.observation.endMs);
      assert.ok(item.observation.endMs <= activity.durationMs);
    }
  }
});
