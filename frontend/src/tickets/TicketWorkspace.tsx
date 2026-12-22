import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../api/client.ts'
import { Avatar, Badge, Banner, ErrorMessage, Loading } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'
import { Icon } from '../ui/icons.tsx'
import { ActionPanel } from './ActionPanel.tsx'
import { ContextPanel } from './ContextPanel.tsx'
import { DraftPanel } from './DraftPanel.tsx'
import { Progress } from './Progress.tsx'
import { TICKET_TONES } from './status.ts'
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

  const back = (
    <Link className="crumb back" to="/tickets">
      <Icon name="back" /> All tickets
    </Link>
  )
  if (!query.data) {
    return (
      <article className="ticket">
        {back}
        {query.isPending ? (
          <Loading label="Loading the ticket…" rows={7} />
        ) : (
          <ErrorMessage error={query.error} />
        )}
      </article>
    )
  }
  const ticket = query.data
  const busy = triage.isPending || draft.isPending

  return (
    <>
      <article className="ticket">
        {back}
        {(ticket.input_flags.length > 0 || ticket.latest_draft?.outcome === 'refused') && (
          <Banner tone="danger">
            <strong>Unsafe instruction found.</strong> This message tries to change how the AI
            behaves. No action was taken. Review it yourself.
          </Banner>
        )}
        <header className="ticket-head">
          <h1>{ticket.subject}</h1>
          <Badge tone={TICKET_TONES[ticket.status]}>{words(ticket.status)}</Badge>
        </header>
        <Progress ticket={ticket} />
        <section className="message" aria-label="Customer message">
          <Avatar name={ticket.customer.name} />
          <div>
            <p className="byline">
              <strong>{ticket.customer.name}</strong>
              <small>
                {ticket.ticket_id}, by {ticket.channel}, {formatTime(ticket.created_at)}
              </small>
            </p>
            <blockquote className="text">{ticket.body}</blockquote>
          </div>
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
          next={!!ticket.latest_triage}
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
    </>
  )
}
