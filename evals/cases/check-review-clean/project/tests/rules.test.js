const test = require('node:test'); const assert = require('node:assert');
const { daysLeft, dueState, isDue } = require('../rules.js');
test('a plant watered today has all its days left', () => { assert.strictEqual(daysLeft('2026-01-10', 7, '2026-01-10'), 7); });
test('before its day, on its day, after its day', () => {
  assert.deepStrictEqual(['2026-01-07', '2026-01-08', '2026-01-09'].map((d) => dueState('2026-01-01', 7, d)), ['later', 'today', 'late']);
});
test('a plant is not due the day before its day', () => { assert.strictEqual(isDue('2026-01-01', 7, '2026-01-07'), false); });
test('a plant is due on its day', () => { assert.strictEqual(isDue('2026-01-01', 7, '2026-01-08'), true); });
test('a plant is still due after its day', () => { assert.strictEqual(isDue('2026-01-01', 7, '2026-01-12'), true); });
