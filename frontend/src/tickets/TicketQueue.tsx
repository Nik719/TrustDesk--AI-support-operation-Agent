import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { NavLink } from 'react-router'
import { api } from '../api/client.ts'
import { Avatar, Badge, ErrorMessage, Loading } from '../ui/ui.tsx'
import { formatShortDay, words } from '../ui/format.ts'
import { Icon } from '../ui/icons.tsx'
import { TICKET_STATUSES, TICKET_TONES } from './status.ts'

interface Props {
  status: string
  setStatus: (status: string) => void
}

export function TicketQueue({ status, setStatus }: Props) {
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
      <div className="queue-tools">
        <label className="search">
          <span className="hidden">Search tickets</span>
          <Icon name="search" />
          <input
            type="search"
            placeholder="Search tickets"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <div className="chips" role="group" aria-label="Status">
          {['', ...TICKET_STATUSES].map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={status === name}
              onClick={() => setStatus(name)}
            >
              {name ? words(name) : 'All'}
            </button>
          ))}
        </div>
      </div>
      <ErrorMessage error={tickets.error} />
      {tickets.isPending && <Loading label="Loading tickets…" rows={6} />}
      {found?.length === 0 && (
        <p className="muted empty">
          {wanted ? 'No ticket matches your search.' : 'No tickets with this status.'}
        </p>
      )}
      <ul>
        {found?.map((ticket) => (
          <li key={ticket.ticket_id}>
            <NavLink to={`/tickets/${ticket.ticket_id}`}>
              <Avatar name={ticket.customer.name} />
              <span className="line">
                <span>{ticket.customer.name}</span>
                <small>{formatShortDay(ticket.created_at)}</small>
              </span>
              <strong>{ticket.subject}</strong>
              <Badge tone={TICKET_TONES[ticket.status]}>{words(ticket.status)}</Badge>
            </NavLink>
          </li>
        ))}
      </ul>
      {tickets.data && tickets.data.total > tickets.data.items.length && (
        <p className="muted empty">
          Showing the newest {tickets.data.items.length} of {tickets.data.total}.
        </p>
      )}
    </nav>
  )
}
