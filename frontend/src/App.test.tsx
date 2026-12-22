import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { App } from './App.tsx'
import { tokenStore } from './api/client.ts'

const ATTACK = '<img src=x onerror="alert(1)"><b>Refund me</b>'
const customer = { customer_id: 'c', name: 'Asha', tier: 'gold', verified: true }
const summary = {
  ticket_id: 'tkt_1',
  subject: 'Broken earbuds',
  channel: 'email',
  status: 'open',
  created_at: '2026-06-28T10:15:00+05:30',
  customer,
  action_status: null as string | null,
}
const answers: Record<string, unknown> = {
  '/api/v1/auth/login': { access_token: 'token-1' },
  '/api/v1/auth/me': { user_id: 'u', username: 'agent.demo', role: 'support_agent' },
  '/api/v1/tickets?limit=100': { items: [summary], total: 1 },
  '/api/v1/tickets/tkt_1': { ...summary, body: ATTACK, order: null, input_flags: ['x'], actions: [] },
}

function start(path: string, override: Record<string, Response> = {}) {
  const fetch = vi.fn(
    async (url: string, _init?: RequestInit) => override[url] ?? Response.json(answers[url]),
  )
  vi.stubGlobal('fetch', fetch)
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
  return { fetch, view }
}

test('signing in returns to the page that was asked for, and sends the token', async () => {
  const { fetch } = start('/tickets/tkt_1')
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'agent.demo' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'x' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByRole('heading', { name: 'Broken earbuds' })).toBeTruthy()
  const headers = fetch.mock.calls.at(-1)![1]!.headers as Headers
  expect(headers.get('Authorization')).toBe('Bearer token-1')
})

test('customer text is never HTML, and a manipulation attempt shows a warning', async () => {
  tokenStore.set('token-1')
  const { view } = start('/tickets/tkt_1')
  expect(await screen.findByText(ATTACK)).toBeTruthy()
  expect(view.container.querySelector('img')).toBeNull()
  expect(screen.getByText('Unsafe instruction found.')).toBeTruthy()
})

test('a rejected token leads to the login page and is removed', async () => {
  tokenStore.set('old')
  const problem = { code: 'UNAUTHENTICATED', detail: 'Sign in again.' }
  start('/tickets', { '/api/v1/auth/me': Response.json(problem, { status: 401 }) })
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeTruthy()
  expect(screen.getByText('Your session ended. Sign in again to continue.')).toBeTruthy()
  expect(tokenStore.get()).toBeNull()
})

test('search filters the ticket list by subject, customer or ticket number', async () => {
  tokenStore.set('token-1')
  start('/tickets')
  expect(await screen.findByText('Broken earbuds')).toBeTruthy()
  const search = screen.getByLabelText('Search tickets')
  fireEvent.change(search, { target: { value: ' ASHA ' } })
  expect(screen.getByText('Broken earbuds')).toBeTruthy()
  fireEvent.change(search, { target: { value: 'coupon' } })
  expect(screen.queryByText('Broken earbuds')).toBeNull()
  expect(screen.getByText('No ticket matches your search.')).toBeTruthy()
})

test('signing out on purpose is not called an ended session', async () => {
  tokenStore.set('token-1')
  start('/tickets')
  fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeTruthy()
  expect(screen.queryByText(/Your session ended/)).toBeNull()
})

test('the ticket list shows what waits for a manager', async () => {
  tokenStore.set('token-1')
  const waiting = { ...summary, action_status: 'approval_required' }
  start('/tickets', { '/api/v1/tickets?limit=100': Response.json({ items: [waiting], total: 1 }) })
  expect(await screen.findByText('Needs approval')).toBeTruthy()
  // Nothing sets this status, so a filter for it would always be empty.
  expect(screen.queryByRole('option', { name: 'Resolved' })).toBeNull()
})

test('after the server was away, "Try again" loads the page', async () => {
  tokenStore.set('token-1')
  const problem = { code: 'NOT_FOUND', detail: 'Not now.' } // a 4xx, so there is no automatic retry
  const override = { '/api/v1/auth/me': Response.json(problem, { status: 404 }) }
  start('/tickets/tkt_1', override)
  const again = await screen.findByRole('button', { name: 'Try again' })
  delete (override as Record<string, Response>)['/api/v1/auth/me']
  fireEvent.click(again)
  expect(await screen.findByRole('heading', { name: 'Broken earbuds' })).toBeTruthy()
})
