import { useState } from 'react'
import { useParams } from 'react-router'
import { QueueOverview } from './QueueOverview.tsx'
import { TicketQueue } from './TicketQueue.tsx'
import { TicketWorkspace } from './TicketWorkspace.tsx'

export function TicketPage() {
  const { ticketId } = useParams()
  const [status, setStatus] = useState('')
  return (
    <div className={ticketId ? 'workspace has-ticket' : 'workspace'}>
      <TicketQueue status={status} setStatus={setStatus} />
      {ticketId ? (
        // The key gives every ticket its own state, so nothing typed for one appears on another.
        <TicketWorkspace key={ticketId} ticketId={ticketId} />
      ) : (
        <QueueOverview setStatus={setStatus} />
      )}
    </div>
  )
}
