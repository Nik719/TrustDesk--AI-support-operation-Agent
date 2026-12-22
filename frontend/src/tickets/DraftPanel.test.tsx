import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import type { Schemas } from '../api/client.ts'
import { DraftPanel } from './DraftPanel.tsx'

const draft = {
  draft_id: 'd1',
  run_id: 'r1',
  outcome: 'answered',
  ai_written: true,
  body: 'We can replace it.',
  citations: ['KB-1'],
  warnings: [],
  created_at: '2026-12-22T10:00:00+05:30',
} as unknown as Schemas['DraftOut']

function show(change: Partial<Schemas['DraftOut']> = {}) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <DraftPanel
          draft={{ ...draft, ...change }}
          triaged
          run={vi.fn()}
          running={false}
          disabled={false}
          error={null}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

test('copying says whether it worked', async () => {
  const writeText = vi.fn(async (_text: string) => {})
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  show()
  fireEvent.click(screen.getByRole('button', { name: 'Copy reply' }))
  expect(await screen.findByText('Copied')).toBeTruthy()
  expect(writeText).toHaveBeenCalledWith('We can replace it.')

  writeText.mockRejectedValueOnce(new Error('not allowed'))
  fireEvent.click(screen.getByRole('button', { name: 'Copied' }))
  expect(await screen.findByText("Can't copy, select the text")).toBeTruthy()
})

test('only text from the model gets the AI label', () => {
  // An escalated ticket can have either: a reply from the model, or a fixed holding reply.
  const view = show({ outcome: 'escalated', ai_written: false })
  expect(screen.getByText('Fixed text')).toBeTruthy()
  expect(screen.queryByText('AI')).toBeNull()
  view.unmount()

  show({ outcome: 'escalated', ai_written: true })
  expect(screen.getByText('AI')).toBeTruthy()
  expect(screen.queryByText('Fixed text')).toBeNull()
})

test('a policy shows its headings, and HTML in it stays text', async () => {
  const content = '# Refund Policy\n\nDoc ID: KB-1\n\n## Limits\n\n<b>7 days</b>'
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ content })))
  show()
  const details = screen.getByText('KB-1').closest('details')!
  details.open = true
  fireEvent(details, new Event('toggle'))
  expect(await screen.findByRole('heading', { name: 'Limits' })).toBeTruthy()
  expect(screen.getByText('<b>7 days</b>')).toBeTruthy()
})
