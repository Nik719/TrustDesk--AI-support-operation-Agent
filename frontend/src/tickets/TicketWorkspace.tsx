import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'
import { api } from '../api/client.ts'
import { Avatar, ErrorMessage, Notice } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'
import { ActionPanel } from './ActionPanel.tsx'
import { ContextPanel } from './ContextPanel.tsx'
import { DraftPanel } from './DraftPanel.tsx'
import { Progress } from './Progress.tsx'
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
  if (!query.data) {
    return (
      <div className="hint">
        <ErrorMessage error={query.error} retry={query.refetch} />
      </div>
    )
  }
  const ticket = query.data
  const busy = triage.isPending || draft.isPending

  return (
    <div className="case">
      <div className="top">
        <Link className="link back" to="/tickets">
          <ArrowLeft size={17} aria-hidden /> All tickets
        </Link>
        <header>
          <h1>{ticket.subject}</h1>
          <p className="muted">
            {ticket.ticket_id} · {words(ticket.channel)} · {formatTime(ticket.created_at)}
          </p>
        </header>
        <Progress ticket={ticket} />
        {(ticket.input_flags.length > 0 || ticket.latest_draft?.outcome === 'refused') && (
          <Notice tone="danger">
            <strong>Unsafe instruction found.</strong> This message tries to change how the AI
            behaves. No action was taken. Review it yourself.
          </Notice>
        )}
      </div>
      <article className="main">
        <section className="panel message" aria-label="Customer message">
          <Avatar name={ticket.customer.name} />
          <div>
            <strong>{ticket.customer.name}</strong>
            <div className="muted small">wrote on {formatTime(ticket.created_at)}</div>
          </div>
          <p className="text reading">{ticket.body}</p>
        </section>
        <TriagePanel
          triage={ticket.latest_triage}
          run={() => triage.mutate()}
          running={triage.isPending}
          disabled={busy}
          error={triage.error}
        />
        <DraftPanel
          draft={ticket.latest_draft}
          triaged={!!ticket.latest_triage}
          run={() => draft.mutate()}
          running={draft.isPending}
          disabled={busy}
          error={draft.error}
        />
      </article>
      <aside className="side">
        <ActionPanel ticket={ticket} refresh={refresh} />
        <ContextPanel ticket={ticket} />
      </aside>
    </div>
  )
}
