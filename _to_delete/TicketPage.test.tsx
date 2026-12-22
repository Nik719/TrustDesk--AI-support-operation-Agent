import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import type { Schemas } from '../api/client.ts'
import { Progress } from './Progress.tsx'
import { TicketQueue } from './TicketQueue.tsx'

type Ticket = Schemas['TicketDetail']

function current(ticket: object) {
  render(<Progress ticket={{ actions: [], ...ticket } as unknown as Ticket} />)
  return document.querySelector('[aria-current="step"]')?.textContent
}
const draft = (outcome: string, executable: boolean) => ({
  latest_triage: {},
  latest_draft: { outcome, recommended_actions: [{ executable }] },
})

test.each([
  ['a new ticket', {}, '1Triage'],
  ['a triaged ticket', { latest_triage: {} }, '2Draft reply'],
  ['an action to request', draft('answered', true), '3Approval'],
  ['an action outside TrustDesk', draft('answered', false), '3Follow up yourself'],
  ['a refused request', draft('refused', false), '3Hand to a specialist'],
  ['a waiting request', { ...draft('answered', true), actions: [{ status: 'approval_required' }] }, '3Approval'],
  ['a rejected request', { ...draft('answered', true), actions: [{ status: 'rejected' }] }, '3Approval'],
  ['an approved request', { ...draft('answered', true), actions: [{ status: 'approved' }] }, '4Execute'],
  ['an executed action', { ...draft('answered', true), actions: [{ status: 'executed' }] }, undefined],
])('progress for %s', (_name, ticket, expected) => {
  expect(current(ticket)).toBe(expected)
})

test('search narrows the list by subject, customer or ticket ID', async () => {
  const item = (ticket_id: string, subject: string, name: string) => ({
    ticket_id,
    subject,
    status: 'open',
    created_at: '2026-06-28T10:15:00+05:30',
    customer: { name },
  })
  const items = [item('tkt_1', 'Broken earbuds', 'Asha'), item('tkt_2', 'Late parcel', 'Ravi')]
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ items, total: 2 })))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <TicketQueue status="" setStatus={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  await screen.findByText('Broken earbuds')
  const search = screen.getByLabelText('Search tickets')
  for (const text of ['parcel', 'ravi', 'TKT_2']) {
    fireEvent.change(search, { target: { value: text } })
    expect(screen.queryByText('Broken earbuds')).toBeNull()
    expect(screen.getByText('Late parcel')).toBeTruthy()
  }
  fireEvent.change(search, { target: { value: 'nothing' } })
  expect(screen.getByText('No ticket matches your search.')).toBeTruthy()
})
