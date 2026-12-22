import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import type { Schemas } from '../api/client.ts'
import { EvalPage } from './EvalPage.tsx'

const run = (id: string, seconds: string, change: Partial<Schemas['EvalRunOut']> = {}) => ({
  eval_run_id: id,
  status: 'completed',
  model_provider: 'mock',
  model_name: 'mock-1',
  prompt_version: 'v1',
  total_cases: 0,
  metrics: null,
  error: null,
  is_active: false,
  started_at: `2026-12-22T20:18:${seconds}+05:30`,
  completed_at: null,
  case_results: [],
  ...change,
})

function show(runs: ReturnType<typeof run>[]) {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') {
      const problem = { code: 'EVAL_ALREADY_RUNNING', detail: 'Another evaluation is still running.' }
      return Response.json(problem, { status: 409 })
    }
    return Response.json(runs.find((item) => url.endsWith(item.eval_run_id)) ?? runs)
  })
  vi.stubGlobal('fetch', fetch)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  client.setQueryDefaults(['me'], { staleTime: Infinity })
  client.setQueryData(['me'], { user_id: 'usr_admin', username: 'admin.demo', role: 'admin' })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <EvalPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return client
}

const start = () => screen.getByRole('button', { name: 'Run evaluation' })

test('an active run blocks a new one, also while an older run is shown', async () => {
  show([run('new', '40', { status: 'running', is_active: true }), run('old', '05')])
  const select = await screen.findByLabelText('Run')
  const options = screen.getAllByRole('option').map((option) => option.textContent)
  expect(options).toEqual(['22 Dec 2026, 20:18:40, mock-1, running', '22 Dec 2026, 20:18:05, mock-1'])
  fireEvent.change(select, { target: { value: 'old' } })
  expect(await screen.findByText('Finished: 0 cases.')).toBeTruthy()
  expect(start()).toHaveProperty('disabled', true)
})

test('an interrupted run does not block a new one', async () => {
  show([run('dead', '05', { status: 'running', is_active: false })])
  expect(await screen.findByText('This run was interrupted.')).toBeTruthy()
  expect(start()).toHaveProperty('disabled', false)
})

test('"still running" disappears when the other run is finished', async () => {
  const runs = [run('old', '05')]
  const client = show(runs)
  await screen.findByLabelText('Run')
  runs.unshift(run('other', '40', { status: 'running', is_active: true })) // another admin was faster
  fireEvent.click(start())
  expect(await screen.findByText('Another evaluation is still running.')).toBeTruthy()

  runs[0] = run('other', '40')
  await client.invalidateQueries({ queryKey: ['evals'] })
  await waitFor(() => expect(screen.queryByText('Another evaluation is still running.')).toBeNull())
  expect(start()).toHaveProperty('disabled', false)
})
