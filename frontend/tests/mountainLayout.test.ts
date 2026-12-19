import test from 'node:test';
import assert from 'node:assert/strict';
import { mountainProgress, mountainSlots } from '../src/lib/mountainLayout.ts';

test('the full character pile has a stable slot for every entry', () => {
  for (const total of [0, 1, 280, 301]) {
    const slots = mountainSlots(total);
    assert.equal(slots.length, total);
    assert.equal(new Set(slots.map(({ x, y }) => x + ',' + y)).size, total);
    assert.deepEqual(mountainSlots(total), slots);
  }
});

test('progress lifts every point of the painted wave without changing its shape', () => {
  const heights = (read: number) => {
    const curve = mountainProgress(read / 280).fillPath.split(' V')[0];
    return [...curve.matchAll(/\d+ (-?\d+\.\d+)/g)].map(match => Number(match[1]));
  };
  const empty = heights(0);
  assert.ok(Math.max(...empty) - Math.min(...empty) > 50);
  let previous = empty;
  for (let read = 1; read <= 280; read++) {
    const current = heights(read);
    current.forEach((y, i) => {
      assert.ok(y < previous[i]);
      assert.ok(Math.abs((y - current[0]) - (empty[i] - empty[0])) < 0.002);
    });
    previous = current;
  }
});

test('the ant climbs from the base to the summit as unique readings increase', () => {
  const base = mountainProgress(0).ant;
  assert.ok(base.y >= 430);
  let previous = base.y;
  for (let read = 1; read <= 280; read++) {
    const { ant } = mountainProgress(read / 280);
    assert.ok(ant.y <= previous + 0.1);
    previous = ant.y;
  }
  const summit = mountainProgress(1).ant;
  assert.ok(summit.x > 175 && summit.x < 205 && summit.y < 147);
});
