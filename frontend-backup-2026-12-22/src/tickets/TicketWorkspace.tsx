import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../api/client.ts'
import { Banner, ErrorMessage } from '../ui/ui.tsx'
import { formatTime } from '../ui/format.ts'
import { ActionPanel } from './ActionPanel.tsx'
import { ContextPanel } from './ContextPanel.tsx'
import { DraftPanel } from './DraftPanel.tsx'
import { PolicyPanel } from './PolicyPanel.tsx'
import { TriagePanel } from './TriagePanel.tsx'

export function TicketWorkspace({ ticketId }: { ticketId: string }) {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: ['ticket', ticketId], queryFn: () => api.ticket(ticketId) })

  // The server is the only source of truth, so read the ticket again after every change.
  // Also after an error: a 409 means that this page is out of date.
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] }),
      queryClient.invalidateQueries({ queryKey: ['tickets'] }),
    ])
  const triage = useMutation({ mutationFn: () => api.triage(ticketId), onSettled: refresh })
  const draft = useMutation({ mutationFn: () => api.draft(ticketId), onSettled: refresh })

  if (query.isPending) return <p className="muted hint">Loading the ticket…</p>
  if (!query.data) return <ErrorMessage error={query.error} />
  const ticket = query.data
  const busy = triage.isPending || draft.isPending

  return (
    <>
      <article className="ticket">
        <Link className="back" to="/tickets">
          Back to the list
        </Link>
        {(ticket.input_flags.length > 0 || ticket.latest_draft?.outcome === 'refused') && (
          <Banner tone="danger">
            <strong>Unsafe instruction found.</strong> This message tries to change how the AI
            behaves. No action was taken. Review it yourself.
          </Banner>
        )}
        <header>
          <h1>{ticket.subject}</h1>
          <p className="muted">
            {ticket.ticket_id}, by {ticket.channel}, {formatTime(ticket.created_at)}
          </p>
        </header>
        <blockquote className="text">{ticket.body}</blockquote>
        <TriagePanel
          triage={ticket.latest_triage}
          run={() => triage.mutate()}
          running={triage.isPending}
          disabled={busy}
          error={triage.error}
        />
        <DraftPanel
          draft={ticket.latest_draft}
          run={() => draft.mutate()}
          running={draft.isPending}
          disabled={busy}
          error={draft.error}
        />
      </article>
      <aside className="side">
        <ContextPanel ticket={ticket} />
        <PolicyPanel citations={ticket.latest_draft?.citations ?? []} />
        <ActionPanel ticket={ticket} refresh={refresh} />
      </aside>
    </>
  )
}
