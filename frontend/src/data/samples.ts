import type { Activity, ContentItem, Report } from '../types';

const items: ContentItem[] = [
  { id: 'sun', kind: 'character', text: '日' },
  { id: 'moon', kind: 'character', text: '月' },
  { id: 'mountain', kind: 'character', text: '山' },
  { id: 'water', kind: 'character', text: '水' },
  { id: 'sun-word', kind: 'word', text: '太阳' },
  { id: 'moon-word', kind: 'word', text: '月亮' },
  { id: 'sentence', kind: 'sentence', text: '月亮出来了。' },
];

export const sampleActivities: Activity[] = [
  {
    id: 'sample-nature', createdAt: '2026-10-29T11:30:00Z', timezone: 'Asia/Shanghai',
    recordingStartedAt: null, source: 'imported', durationMs: 8 * 60000 + 24 * 1000,
    partial: false, items, revision: 1, status: 'published', sample: true,
    title: '从日月山水，认识身边的世界', reportId: 'sample-nature-report', savedLocally: false,
  },
  {
    id: 'sample-autumn', createdAt: '2026-10-27T11:08:00Z', timezone: 'Asia/Shanghai',
    recordingStartedAt: null, source: 'imported', durationMs: 6 * 60000 + 12 * 1000,
    partial: false, items: [
      { id: 'wood', kind: 'character', text: '木' }, { id: 'forest', kind: 'character', text: '林' },
      { id: 'tree', kind: 'word', text: '树木' }, { id: 'leaves', kind: 'word', text: '树叶' },
    ], revision: 1, status: 'published', sample: true, title: '一起找找，藏在树里的汉字',
    reportId: 'sample-autumn-report', savedLocally: false,
  },
  {
    id: 'sample-review', createdAt: '2026-10-25T10:30:00Z', timezone: 'Asia/Shanghai',
    recordingStartedAt: null, source: 'imported', durationMs: 5 * 60000 + 36 * 1000,
    partial: false, items: [{ id: 'person', kind: 'character', text: '人' }, { id: 'big', kind: 'character', text: '大' }],
    revision: 1, status: 'awaiting_review', sample: true, title: '张开双臂，认识“人”和“大”', savedLocally: false,
  },
];

export const sampleReports: Record<string, Report> = {
  'sample-nature-report': {
    id: 'sample-nature-report', activityId: 'sample-nature', sample: true,
    performances: [
      { itemId: 'sun', result: 'independent', note: '出示字卡后，孩子在家长给出读音前读出了“日”。这描述本次回应，不代表已稳定掌握。', observation: { startMs: 42000, endMs: 49000, text: '家长：“这张卡片是什么字呀？”孩子：“日！”' } },
      { itemId: 'moon', result: 'repeated', note: '家长先读“月”，孩子随后跟读；本次还没有独立读出的依据。', observation: { startMs: 96000, endMs: 105000, text: '家长：“这是月，月亮的月。”孩子：“月。”' } },
      { itemId: 'mountain', result: 'independent', note: '家长出示字卡后，孩子先说出了“山”。', observation: { startMs: 173000, endMs: 181000, text: '家长：“这个呢？”孩子：“山，像小山。”' } },
      { itemId: 'water', result: 'prompted', note: '家长用“洗手时会用到什么”引导后，孩子读出了“水”。', observation: { startMs: 235000, endMs: 247000, text: '家长：“洗手的时候会用到什么呀？”孩子：“水！”' } },
      { itemId: 'sun-word', result: 'independent', note: '孩子在家长读词前说出了“太阳”。', observation: { startMs: 294000, endMs: 301000, text: '家长：“你想读哪一个？”孩子：“太阳。”' } },
      { itemId: 'moon-word', result: 'repeated', note: '孩子在家长示范后跟读了“月亮”，还可下次观察独立回应。', observation: { startMs: 335000, endMs: 344000, text: '家长：“月亮。”孩子：“月亮。”' } },
      { itemId: 'sentence', result: 'not_observed', note: '家长读了这句话，但示例情境中没有孩子可判断的作答。不能据此判断孩子是否认识。' },
    ],
    effective: [{ title: '把汉字放进孩子熟悉的生活里', text: '讲到“水”时，你联系了洗手的场景，给孩子一个能理解的线索。下次也可以从眼前的物品和经历出发。', observation: { startMs: 235000, endMs: 247000, text: '家长：“洗手的时候会用到什么呀？”孩子：“水！”' } }],
    adjustments: [{ title: '先等一等，再给出读音', text: '教“月”时，你很快给出了完整读音。下次可以先问“你想试试吗”，留一点等待的时间；需要时再示范，让独立尝试和跟读都有机会。', observation: { startMs: 96000, endMs: 105000, text: '家长：“这是月，月亮的月。”孩子：“月。”' } }],
    followUpItemIds: ['moon', 'water', 'moon-word', 'sentence'],
    summary: '你善于用生活经验让抽象的汉字变得具体，孩子也愿意回应。下一次可以继续这种方式，优先尝试在给读音前多等一会儿。少一点急着教会，多一点观察孩子怎样想。',
  },
  'sample-autumn-report': {
    id: 'sample-autumn-report', activityId: 'sample-autumn', sample: true,
    performances: [
      { itemId: 'wood', result: 'independent', note: '孩子在提示前读出了“木”。', observation: { startMs: 21000, endMs: 29000, text: '家长：“这是什么字？”孩子：“木！”' } },
      { itemId: 'forest', result: 'mixed', note: '孩子先跟读“林”，之后在再次出示时独立读出。本次表现有变化，还可以继续观察。', observation: { startMs: 95000, endMs: 110000, text: '前段先跟读；再次出示时，孩子：“林，两个木。”' } },
      { itemId: 'tree', result: 'prompted', note: '家长指向窗外的树后，孩子读出了“树木”。', observation: { startMs: 205000, endMs: 214000, text: '家长：“窗外有什么？”孩子：“树木。”' } },
      { itemId: 'leaves', result: 'not_observed', note: '本次情境没有可判断的作答，不据此推断是否认识。' },
    ],
    effective: [{ title: '用身边的事物帮助孩子理解', text: '你把字卡和窗外的树联系起来，让孩子有机会把文字与实际经验相连。', observation: { startMs: 205000, endMs: 214000, text: '家长：“窗外有什么？”孩子：“树木。”' } }],
    adjustments: [{ title: '换个顺序，再观察一次', text: '孩子对“林”的回应有变化。下次可以调整字卡顺序，让孩子再试一次，再决定是否需要提示。', observation: { startMs: 95000, endMs: 110000, text: '孩子在稍后一次出示时读出了“林”。' } }],
    followUpItemIds: ['forest', 'tree', 'leaves'],
    summary: '这次你把身边的自然事物带进了识字互动，孩子能积极参与。继续保留这种联系，也给孩子留出不靠顺序和提示尝试的机会。',
  },
};
