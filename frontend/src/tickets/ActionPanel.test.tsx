import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Schemas } from '../api/client.ts'
import { ActionPanel } from './ActionPanel.tsx'

type Action = Schemas['ActionOut']

const agent = { user_id: 'usr_agent', username: 'agent.demo', role: 'support_agent' }
const manager = { user_id: 'usr_manager', username: 'manager.demo', role: 'support_manager' }

const action: Action = {
  action_id: 'a1',
  ticket_id: 'tkt_1',
  tool_name: 'create_replacement_order',
  payload: { order_id: 'ord_1', sku: 'SKU-1', reason: 'Cracked' },
  risk_level: 'medium',
  requires_human_approval: true,
  status: 'approval_required',
  requested_by: 'usr_agent',
  source_run_id: null,
  approval: null,
  result: null,
  created_at: '2026-12-22T10:00:00+05:30',
  executed_at: null,
}

const item = { sku: 'SKU-1', name: 'Earbuds', quantity: 1, category: 'audio', final_sale: false }

function ticket(actions: Action[]) {
  return {
    ticket_id: 'tkt_1',
    order: { order_id: 'ord_1', items: [item] },
    latest_draft: {
      run_id: 'r1',
      recommended_actions: [
        {
          tool_name: 'create_replacement_order',
          requires_human_approval: true,
          executable: true,
          reason: 'Damaged in the window',
        },
      ],
    },
    actions,
  } as unknown as Schemas['TicketDetail']
}

function show(actions: Action[], user = agent, refresh = vi.fn(async () => {})) {
  const client = new QueryClient()
  client.setQueryData(['me'], user)
  render(
    <QueryClientProvider client={client}>
      <ActionPanel ticket={ticket(actions)} refresh={refresh} />
    </QueryClientProvider>,
  )
  return refresh
}

const button = (name: string) => screen.queryByRole('button', { name })

test('an agent waits for a manager', () => {
  show([action])
  expect(screen.getByText('Waiting for a manager.')).toBeTruthy()
  expect(button('Approve')).toBeNull()
  expect(button('Execute')).toBeNull()
})

test('a request needs a reason that is more than spaces', () => {
  show([])
  expect(button('Request approval')).toHaveProperty('disabled', false)
  fireEvent.change(screen.getByLabelText('Reason'), { target: { value: '   ' } })
  expect(button('Request approval')).toHaveProperty('disabled', true)
})

test('a manager needs a reason before deciding', () => {
  show([action], manager)
  expect(button('Approve')).toHaveProperty('disabled', true)
  fireEvent.change(screen.getByLabelText('Your reason'), { target: { value: 'In the window' } })
  expect(button('Approve')).toHaveProperty('disabled', false)
  expect(button('Reject')).toHaveProperty('disabled', false)
})

test('a manager cannot review their own request', () => {
  show([{ ...action, requested_by: manager.user_id }], manager)
  expect(button('Approve')).toBeNull()
})

test.each([
  ['approved', 'Execute'],
  ['rejected', 'Request approval'],
  ['failed', 'Request approval'],
] as const)('%s offers %s', (status, name) => {
  show([{ ...action, status }])
  expect(button(name)).toBeTruthy()
})

test('an executed action has no buttons', () => {
  show([{ ...action, status: 'executed', result: { replacement_id: 'rpl_1' } }])
  expect(screen.getByText('rpl_1')).toBeTruthy()
  expect(screen.queryAllByRole('button')).toEqual([])
})

test('a repeated request keeps its key until the content changes', async () => {
  const sent: { payload: { idempotency_key: string; reason: string } }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_url: string, init: RequestInit) => {
      sent.push(JSON.parse(String(init.body)))
      throw new TypeError('network down')
    }),
  )
  const refresh = show([])
  const send = async (times: number) => {
    fireEvent.click(button('Request approval')!)
    await waitFor(() => expect(sent.length).toBe(times))
    await waitFor(() => expect(button('Request approval')).toHaveProperty('disabled', false))
  }
  await send(1)
  await send(2)
  fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Another reason' } })
  await send(3)
  const keys = sent.map((body) => body.payload.idempotency_key)
  expect(keys[0]).toBe(keys[1])
  expect(keys[2]).not.toBe(keys[1])
  expect(refresh).toHaveBeenCalledTimes(3)
  expect(screen.getByRole('alert').textContent).toContain("can't be reached")
})
