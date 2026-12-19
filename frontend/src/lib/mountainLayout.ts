// Insets follow the painted hill, leaving space for the two insects.
const spans = [
  [151, 141, 206], [172, 128, 244], [186, 88, 262], [212, 64, 281],
  [246, 51, 298], [282, 36, 309], [325, 28, 317], [369, 27, 314],
  [383, 30, 282], [407, 44, 281], [424, 69, 254],
];

function interior(y: number) {
  const i = spans.findIndex(row => row[0] >= y);
  const [y1, l1, r1] = spans[Math.max(0, i - 1)];
  const [y2, l2, r2] = spans[i];
  const t = y2 === y1 ? 0 : (y - y1) / (y2 - y1);
  return [l1 + t * (l2 - l1), r1 + t * (r2 - r1)];
}

const ripple = (x: number) => 2.3 * Math.sin(x / 34) + 1.1 * Math.cos(x / 19);
const top = 154;
const bottom = 424;

type Point = readonly [number, number];
type Cubic = readonly [Point, Point, Point, Point];

// Both the ink edge and the ant use this same traced crest.
const wave: Cubic[] = [
  [[0, 262], [40, 254], [89, 213], [130, 211]],
  [[130, 211], [155, 209], [167, 239], [199, 235]],
  [[199, 235], [231, 231], [234, 240], [250, 248]],
  [[250, 248], [263, 254], [275, 246], [289, 253]],
  [[289, 253], [303, 260], [319, 275], [331, 282]],
  [[331, 282], [343, 289], [357, 295], [376, 296]],
];

function cubicValue(curve: Cubic, axis: 0 | 1, t: number) {
  const u = 1 - t;
  return u ** 3 * curve[0][axis] + 3 * u ** 2 * t * curve[1][axis]
    + 3 * u * t ** 2 * curve[2][axis] + t ** 3 * curve[3][axis];
}

function crestHeight(x: number) {
  const curve = wave.find(segment => segment[3][0] >= x)!;
  let start = 0, end = 1;
  for (let i = 0; i < 18; i++) {
    const middle = (start + end) / 2;
    if (cubicValue(curve, 0, middle) < x) start = middle;
    else end = middle;
  }
  return cubicValue(curve, 1, (start + end) / 2);
}

const slope: Point[] = [
  [130, 434], [87, 432], [58, 427], [41, 416], [30, 401],
  [23, 381], [20, 359], [20, 342], [23, 316], [29, 288],
  [40, 255], [51, 227], [64, 201], [81, 180], [96, 165],
  [118, 154], [145, 148], [164, 145], [181, 145.1], [194, 145],
];
const climb = slope.map(([x, y]) => ({ x, y, offset: y - crestHeight(x) }));
const foot = climb[0];
const summit = climb[climb.length - 1];

export function mountainProgress(progress: number) {
  const offset = foot.offset + (summit.offset - foot.offset) * progress;
  const at = (point: Point) => point[0] + ' ' + (point[1] + offset).toFixed(3);
  const fillPath = 'M' + at(wave[0][0]) + wave.map(curve =>
    ' C' + curve.slice(1).map(at).join(' ')).join('') + ' V550 H0 Z';

  // Locate the crossing on the left slope and plant the feet exactly on the crest.
  const next = climb.findIndex(stop => stop.offset <= offset);
  const index = next < 0 ? climb.length - 1 : next;
  const upper = climb[index];
  const lower = climb[Math.max(0, index - 1)];
  let start = 0, end = 1;
  for (let i = 0; i < 14; i++) {
    const t = (start + end) / 2;
    const x = lower.x + t * (upper.x - lower.x);
    const y = lower.y + t * (upper.y - lower.y);
    if (y - crestHeight(x) > offset) start = t;
    else end = t;
  }
  const x = lower.x + (upper.x - lower.x) * (start + end) / 2;
  return { fillPath, ant: { x, y: crestHeight(x) + offset } };
}

export function mountainSlots(count: number) {
  if (!count) return [];
  const pitch = Math.min(24, Math.sqrt(64500 / count));
  const rows = Math.max(1, Math.min(count, Math.round((bottom - top) / pitch)));
  const height = (bottom - top) / rows;
  const bands = Array.from({ length: rows }, (_, i) => {
    const y = bottom - (i + 0.5) * height;
    const [left, right] = interior(y);
    return { left, width: right - left, y };
  });
  const totalWidth = bands.reduce((sum, band) => sum + band.width, 0);
  let cumulativeWidth = 0;
  const slots: { x: number; y: number; size: number; angle: number }[] = [];
  for (const band of bands) {
    cumulativeWidth += band.width;
    const columns = Math.round(count * cumulativeWidth / totalWidth) - slots.length;
    if (columns === 0) continue;
    const spacing = band.width / columns;
    for (let column = 0; column < columns; column++) {
      const i = slots.length;
      const x = band.left + (column + 0.5 + 0.035 * Math.sin(i * 2.4)) * spacing;
      const y = band.y + ripple(x);
      const size = Math.min(height, spacing, pitch * 1.15) * [0.9, 0.77, 0.94, 0.82, 0.85][i % 5];
      slots.push({ x, y, size, angle: [-4, 1, 3, -2, 0][i % 5] });
    }
  }
  return slots;
}
