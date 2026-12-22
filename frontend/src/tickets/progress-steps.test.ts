import { expect, test } from 'vitest'
import type { Schemas } from '../api/client.ts'
import { progressSteps } from './progress-steps.ts'

const suggest = (tool_name: string, executable = false) => ({ tool_name, executable })
const states = (ticket: object) =>
  progressSteps({ actions: [], ...ticket } as unknown as Schemas['TicketDetail']).map(
    ({ name, state }) => `${name}: ${state}`,
  )
const triaged = { latest_triage: {} }
const drafted = (outcome: string, ...recommended_actions: object[]) => ({
  ...triaged,
  latest_draft: { outcome, recommended_actions },
})
const replacement = drafted('answered', suggest('create_replacement_order', true))

test('a new ticket starts with triage', () => {
  expect(states({})).toEqual([
    'Triage: current',
    'Draft reply: waiting',
    'Approval: waiting',
    'Action: waiting',
  ])
})

test.each([
  ['refused', drafted('refused', suggest('escalate_to_human')), 'Handover: person'],
  ['no evidence', drafted('escalated'), 'Handover: person'],
  ['outside tool', drafted('answered', suggest('start_refund_review')), 'Follow-up: person'],
  ['only a reply', drafted('answered'), 'No action needed: done'],
])('a draft without a runnable action ends after three steps: %s', (_name, ticket, last) => {
  expect(states(ticket)).toEqual(['Triage: done', 'Draft reply: done', last])
})

test.each([
  [undefined, 'current', 'waiting'],
  ['approval_required', 'person', 'waiting'],
  ['approved', 'done', 'current'],
  ['executed', 'done', 'done'],
  ['rejected', 'stopped', 'waiting'],
  ['failed', 'done', 'stopped'],
])('action status %s', (status, approval, execution) => {
  const actions = status ? [{ status }] : []
  expect(states({ ...replacement, actions }).slice(2)).toEqual([
    `Approval: ${approval}`,
    `Action: ${execution}`,
  ])
})
