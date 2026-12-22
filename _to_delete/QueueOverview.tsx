import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../api/client.ts'
import { Avatar } from '../ui/ui.tsx'
import { formatShortDay, words } from '../ui/format.ts'
import { Icon } from '../ui/icons.tsx'
import { TICKET_STATUSES } from './status.ts'

/** What the agent sees before choosing a ticket. */
export function QueueOverview({ setStatus }: { setStatus: (status: string) => void }) {
  // The same key as the unfiltered list, so this makes no second request.
  const tickets = useQuery({ queryKey: ['tickets', ''], queryFn: () => api.tickets('') })
  if (!tickets.data || tickets.data.items.length === 0) return <div className="overview" />
  const { items, total } = tickets.data
  const count = (status: string) => items.filter((ticket) => ticket.status === status).length
  const escalated = items.filter((ticket) => ticket.status === 'escalated')
  return (
    <div className="overview">
      <h1>{total === 1 ? '1 ticket' : `${total} tickets`} in the queue</h1>
      {total > items.length && <p className="muted">Counts cover the newest {items.length}.</p>}
      <div className="counts">
        {TICKET_STATUSES.map((status) => (
          <button key={status} type="button" className={status} onClick={() => setStatus(status)}>
            <strong>{count(status)}</strong> {words(status)}
          </button>
        ))}
      </div>
      {escalated.length > 0 && (
        <section aria-label="Needs a specialist">
          <h2>Needs a specialist</h2>
          <ul className="rows">
            {escalated.map((ticket) => (
              <li key={ticket.ticket_id}>
                <Link to={`/tickets/${ticket.ticket_id}`}>
                  <Avatar name={ticket.customer.name} />
                  <span>
                    <strong>{ticket.subject}</strong>
                    <small>{ticket.customer.name}</small>
                  </span>
                  <small>{formatShortDay(ticket.created_at)}</small>
                  <Icon name="chevron" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
