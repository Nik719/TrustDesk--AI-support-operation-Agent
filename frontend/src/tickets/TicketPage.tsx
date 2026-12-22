import { BookOpenCheck, ShieldCheck, Sparkles, UserRoundCheck } from 'lucide-react'
import { useParams } from 'react-router'
import { Timeline } from '../ui/ui.tsx'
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
        <NoTicket />
      )}
    </div>
  )
}

function NoTicket() {
  return (
    <section className="empty">
      <div className="stack">
        <h1>Choose a ticket to start</h1>
        <p className="muted">Every ticket goes through the same four steps.</p>
      </div>
      <Timeline
        events={[
          {
            icon: <Sparkles size={15} />,
            tone: 'ai',
            title: 'The AI sorts the ticket',
            body: <p className="muted">Category, priority and whether a specialist is needed.</p>,
          },
          {
            icon: <BookOpenCheck size={15} />,
            tone: 'ai',
            title: 'It drafts a reply from your policy',
            body: <p className="muted">You see the policy it used, right below the draft.</p>,
          },
          {
            icon: <ShieldCheck size={15} />,
            title: 'Fixed rules check the result',
            body: <p className="muted">Unsafe requests and actions outside policy are stopped.</p>,
          },
          {
            icon: <UserRoundCheck size={15} />,
            tone: 'warn',
            title: 'A manager approves the action',
            body: <p className="muted">Only then can a replacement be created, and only once.</p>,
          },
        ]}
      />
    </section>
  )
}
