import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { useState } from 'react'
import { NavLink } from 'react-router'
import { api, type Schemas } from '../api/client.ts'
import { ErrorMessage, Status, type Tone } from '../ui/ui.tsx'
import { formatShort, words } from '../ui/format.ts'

const TONES: Record<Schemas['TicketSummary']['status'], Tone> = {
  open: 'neutral',
  triaged: 'ai',
  drafted: 'ai',
  escalated: 'warn',
  resolved: 'ok',
}

export function TicketQueue() {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const tickets = useQuery({
    queryKey: ['tickets', status],
    queryFn: () => api.tickets(status),
    placeholderData: keepPreviousData,
  })
  // Searches the loaded tickets only. The line under the list says when there are more.
  const wanted = search.trim().toLowerCase()
  const found = tickets.data?.items.filter((ticket) =>
    `${ticket.subject} ${ticket.customer.name} ${ticket.ticket_id}`.toLowerCase().includes(wanted),
  )
  return (
    <nav className="queue" aria-label="Ticket list">
      <header>
        <h2>
          Tickets {tickets.data && <span className="muted">{tickets.data.total}</span>}
        </h2>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
        >
          <option value="">All</option>
          {Object.keys(TONES).map((name) => (
            <option key={name} value={name}>
              {words(name)}
            </option>
          ))}
        </select>
        <label className="search">
          <span className="sr-only">Search tickets</span>
          <Search size={17} aria-hidden />
          <input
            type="search"
            placeholder="Search tickets"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
      </header>
      <ErrorMessage error={tickets.error} />
      {tickets.isPending && <p className="muted">Loading tickets…</p>}
      {found?.length === 0 && (
        <p className="muted">
          {wanted ? 'No ticket matches your search.' : 'No tickets with this status.'}
        </p>
      )}
      <ul>
        {found?.map((ticket) => (
          <li key={ticket.ticket_id}>
            <NavLink to={`/tickets/${ticket.ticket_id}`}>
              <span className="line">
                <span>{ticket.customer.name}</span>
                <span>{formatShort(ticket.created_at)}</span>
              </span>
              <strong>{ticket.subject}</strong>
              <Status tone={TONES[ticket.status]}>{words(ticket.status)}</Status>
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
