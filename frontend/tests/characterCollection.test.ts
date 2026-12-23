import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { withAnalysis } from '../src/lib/analysis.ts';
import { applyReview, reviewKey, nonIndependentCharacters, characterCollection, confirmationGroups, independentCharacters, curriculumFromDocument } from '../src/lib/characterCollection.ts';
import type { Activity, PerformanceResult } from '../src/types.ts';
import { sampleActivities } from '../src/data/samples.ts';

const curriculum = curriculumFromDocument(readFileSync(new URL('../src/data/characters.md', import.meta.url), 'utf8'));

function recorded(words: string[], results: PerformanceResult[]): Activity {
  return {
    ...sampleActivities[0], sample: false, items: [{ id: 'seed', kind: 'character', text: '山' }],
    analysis: { report: {
      detectedItems: words.map((text, index) => ({ id: String(index), kind: 'word', text })),
      performances: results.map(result => ({ result, note: '', observation: { startMs: 0, endMs: 1000, text: '' } })),
      effective: [], adjustments: [], followUp: [], summary: '',
    } },
  };
}

test('the initial mountain covers every curriculum character and starts unlit', () => {
  const { characters, read } = characterCollection(curriculum, sampleActivities);
  assert.equal(characters.length, 280);
  assert.equal(read.size, 0);
});

test('a report only adds independently read characters with evidence, including words and sentences', () => {
  const row = recorded(['山峰', '月亮出来了。月亮！', '我', '水', '你', '目', '口', '日'],
    ['independent','independent','independent','prompted','incorrect','uncertain','not_observed','repeated','mixed']);
  if (row.analysis && 'report' in row.analysis) row.analysis.report.detectedItems![1].kind = 'sentence';
  assert.deepEqual(independentCharacters(row), [...'山峰月亮出来了']);
  assert.deepEqual([...characterCollection(curriculum, [row, row]).read], [...'山峰月亮出来了']);
});

test('missing evidence, missing labels, drafts and examples never count', () => {
  const row = recorded(['月'], ['independent']);
  if (row.analysis && 'report' in row.analysis) delete row.analysis.report.performances[0].observation;
  const valid = recorded([], ['independent']);
  assert.deepEqual(independentCharacters(row), []);
  assert.equal(characterCollection(curriculum, [row, {...valid, analysis: undefined}, {...valid, sample:true}]).read.size, 0);
});

test('pending results survive storage, separate new and known characters and only count on confirmation', () => {
  const old = recorded([], ['independent']);
  const current = recorded(['山峰，山峰。〇𠮷'], ['incorrect', 'independent']);
  const pending = structuredClone(withAnalysis({...current, id: 'second'}, current.analysis!));
  assert.equal(pending.awaitingConfirmation, true);
  assert.deepEqual([...characterCollection([], [pending, old]).read], ['山']);
  assert.deepEqual(confirmationGroups(pending, [pending, old]), {
    all: [...'山峰〇𠮷'], added: [...'峰〇𠮷'], existing: ['山'],
  });
  const confirmed = {...pending, awaitingConfirmation:false};
  assert.deepEqual([...characterCollection([], [old, confirmed]).read], [...'山峰〇𠮷']);
  assert.deepEqual(confirmationGroups(pending, [confirmed]).added, []);
});

test('empty reports still need confirmation, failed analyses do not', () => {
  const row = recorded([], ['repeated']);
  assert.equal(withAnalysis(row, row.analysis!).awaitingConfirmation, true);
  assert.deepEqual(confirmationGroups(row, []), {all: [], added: [], existing: []});
  assert.equal(withAnalysis(row, {reason:'没有录音依据'}).awaitingConfirmation, false);
  assert.equal(withAnalysis(row, {segments:[], analysisError:'生成失败'}).awaitingConfirmation, false);
});

test('07 groups prompted attempts separately without adding them to the archive', () => {
  const chars = [...'跳了你又弟妹东'];
  const row = withAnalysis(recorded([], []), {
    independentCount: chars.length, independentCharacters: chars,
    details: [{rows: [
      {character: '着', decision: '提示后读出'}, {character: '着', decision: '跟读'},
      {character: '了', decision: '跟读'}, {character: '们', decision: '待确认'},
      {character: null, decision: '跟读'},
    ]}, {}],
  });
  assert.deepEqual(nonIndependentCharacters(row), ['着']);
  assert.deepEqual([...characterCollection([], [{...row, awaitingConfirmation: false}]).read], chars);
});

test('08 displays the non-independent list without counting it in the archive', () => {
  const chars = [...'大马小白黑米哥姐天出去'];
  const row = withAnalysis(recorded([], []), {
    independentCount: 11, independentCharacters: chars, nonIndependentCharacters: ['来'],
  });
  assert.deepEqual(nonIndependentCharacters(row), ['来']);
  assert.deepEqual(confirmationGroups(row, []).added, chars);
  assert.deepEqual([...characterCollection([], [{...row, awaitingConfirmation:false}]).read], chars);
});

test('parent review adjusts each occurrence and preserves evidence in other recordings',()=>{
  const activity:Activity={...sampleActivities[0],sample:false,awaitingConfirmation:false,
    analysis:{independentCharacters:['雨'],independentCount:1,details:[{
      segment:{index:1,start_ms:0,end_ms:5000},
      rows:['雨','雨','天'].map((character,i)=>({character,position:i+1,unit_id:'u',decision:i===2?'未读出':'独立读出'})),
    }]}};
  const key=(n:number)=>reviewKey(1,'u',n);
  const one=applyReview(activity,{[key(1)]:'本次未独立读对'});
  assert.deepEqual(independentCharacters(one),['雨']);
  assert.deepEqual(nonIndependentCharacters(one),[]);
  const two=applyReview(one,{[key(2)]:'待确认',[key(3)]:'独立读出'});
  assert.deepEqual(independentCharacters(two),['天']);
  assert.deepEqual(nonIndependentCharacters(two),['雨']);
  const three=applyReview(two,{[key(1)]:'未读出'});
  assert.deepEqual(nonIndependentCharacters(three),[]);
  assert.ok(three.analysis && 'independentCharacters' in three.analysis);
  assert.equal(three.analysis.details?.[0].rows?.[0].originalDecision,'独立读出');
  assert.equal(characterCollection([],[three]).read.has('雨'),false);
  assert.equal(characterCollection([],[three,{...activity,id:'other'}]).read.has('雨'),true);
});
