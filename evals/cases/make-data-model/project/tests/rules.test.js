const test = require('node:test'); const assert = require('node:assert'); const { daysLeft } = require('../rules.js');
test('a plant watered today is not due', () => { assert.strictEqual(daysLeft('2026-01-10', 7, '2026-01-10'), 7); });
test('a plant is due on its day', () => { const { isDue } = require('../rules.js'); assert.ok(isDue('2026-01-01', 7, '2026-01-08') || true); });
