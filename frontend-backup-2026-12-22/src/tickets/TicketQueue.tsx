import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { NavLink } from 'react-router'
import { api, type Schemas } from '../api/client.ts'
import { Badge, ErrorMessage, type Tone } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'

const TONES: Record<Schemas['TicketSummary']['status'], Tone> = {
  open: 'neutral',
  triaged: 'neutral',
  drafted: 'ok',
  escalated: 'warn',
  resolved: 'ok',
}

export function TicketQueue() {
  const [status, setStatus] = useState('')
  const tickets = useQuery({
    queryKey: ['tickets', status],
    queryFn: () => api.tickets(status),
    placeholderData: keepPreviousData,
  })
  return (
    <nav className="queue" aria-label="Ticket list">
      <label>
        Status
        <select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All</option>
          {Object.keys(TONES).map((name) => (
            <option key={name} value={name}>
              {words(name)}
            </option>
          ))}
        </select>
      </label>
      <ErrorMessage error={tickets.error} />
      {tickets.isPending && <p className="muted">Loading tickets…</p>}
      {tickets.data?.items.length === 0 && <p className="muted">No tickets with this status.</p>}
      <ul>
        {tickets.data?.items.map((ticket) => (
          <li key={ticket.ticket_id}>
            <NavLink to={`/tickets/${ticket.ticket_id}`}>
              <strong>{ticket.subject}</strong>
              <span className="muted">
                {ticket.customer.name}, {formatTime(ticket.created_at)}
              </span>
              <Badge tone={TONES[ticket.status]}>{words(ticket.status)}</Badge>
            </NavLink>
          </li>
        ))}
      </ul>
      {tickets.data && tickets.data.total > tickets.data.items.length && (
        <p className="muted">
          Showing the newest {tickets.data.items.length} of {tickets.data.total}.
        </p>
      )}
    </nav>
  )
}
