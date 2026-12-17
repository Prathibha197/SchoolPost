import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildSampleItems,
  calculatePriority,
  itemMatchesGrade,
  senderMatchesConfig,
  toIsoDate,
} from './sample-data.ts'

test('calculatePriority groups dates deterministically', () => {
  const today = '2026-10-12'
  assert.equal(calculatePriority('2026-10-10', today), 'Overdue')
  assert.equal(calculatePriority('2026-10-12', today), 'Due soon')
  assert.equal(calculatePriority('2026-10-15', today), 'Due soon')
  assert.equal(calculatePriority('2026-10-16', today), 'Upcoming')
  assert.equal(calculatePriority(null, today), null)
})

test('itemMatchesGrade keeps All, matching grade, and unclear-grade needs_review items', () => {
  const items = buildSampleItems(new Date(2026, 9, 12, 12))
  const unclear = items.find(i => i.review_reason === 'unclear_grade')
  assert.ok(unclear)
  assert.equal(itemMatchesGrade(unclear, '2'), true)
  assert.equal(itemMatchesGrade(unclear, '5'), true)

  const grade2Only = items.find(i => i.grades.length === 1 && i.grades[0] === '2')
  assert.ok(grade2Only)
  assert.equal(itemMatchesGrade(grade2Only, '2'), true)
  assert.equal(itemMatchesGrade(grade2Only, '4'), false)
})

test('senderMatchesConfig matches domains and exact emails', () => {
  const allowed = ['maplegrove-school.example', 'coach@district.example']
  assert.equal(senderMatchesConfig('office@maplegrove-school.example', allowed), true)
  assert.equal(senderMatchesConfig('coach@district.example', allowed), true)
  assert.equal(senderMatchesConfig('spam@other.example', allowed), false)
  assert.equal(senderMatchesConfig('office@maplegrove-school.example', []), false)
})

test('sample items cover all 3 review reasons and history overrides', () => {
  const base = new Date(2026, 9, 12, 12)
  const items = buildSampleItems(base)
  const reasons = new Set(items.filter(i => i.needs_review).map(i => i.review_reason))
  assert.deepEqual(
    reasons,
    new Set(['missing_date', 'unclear_grade', 'image_or_link_only']),
  )
  const withHistory = items.find(i => i.history && i.history.length > 0)
  assert.ok(withHistory)
  assert.equal(withHistory.due_date, toIsoDate(base, 8))
})
