import { useParams } from 'react-router'
import { TicketQueue } from './TicketQueue.tsx'
import { TicketWorkspace } from './TicketWorkspace.tsx'

export function TicketPage() {
  const { ticketId } = useParams()
  return (
    <div className={ticketId ? 'workspace has-ticket' : 'workspace'}>
      <TicketQueue />
      {ticketId ? (
        // The key gives every ticket its own state, so nothing typed for one appears on another.
        <TicketWorkspace key={ticketId} ticketId={ticketId} />
      ) : (
        <p className="muted hint">Choose a ticket from the list.</p>
      )}
    </div>
  )
}
