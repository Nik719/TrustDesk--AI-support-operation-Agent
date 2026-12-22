import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { useState } from 'react'
import { NavLink } from 'react-router'
import { api, type Schemas } from '../api/client.ts'
import { Badge, ErrorMessage, Status, type Tone } from '../ui/ui.tsx'
import { formatShort, words } from '../ui/format.ts'

const TONES: Record<Schemas['TicketListItem']['status'], Tone> = {
  open: 'neutral',
  triaged: 'ai',
  drafted: 'ai',
  escalated: 'warn',
  resolved: 'ok',
}

// The API knows "resolved" too, but nothing in the app sets it, so filtering by it finds nothing.
const FILTERS = Object.keys(TONES).filter((name) => name !== 'resolved')
const ACTIONS: Partial<Record<Schemas['ActionOut']['status'], [string, Tone]>> = {
  approval_required: ['Needs approval', 'warn'],
  requested: ['Ready to execute', 'warn'],
  approved: ['Approved, not executed', 'warn'],
  rejected: ['Request rejected', 'neutral'],
  executed: ['Replacement created', 'ok'],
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
          {FILTERS.map((name) => (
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
      <ErrorMessage error={tickets.error} retry={tickets.refetch} />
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
              <span className="row">
                <Status tone={TONES[ticket.status]}>{words(ticket.status)}</Status>
                <ActionState status={ticket.action_status} />
              </span>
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

function ActionState({ status }: { status: Schemas['TicketListItem']['action_status'] }) {
  const state = status && ACTIONS[status]
  return state ? <Badge tone={state[1]}>{state[0]}</Badge> : null
}
