import type { Schemas } from '../api/client.ts'
import { Icon } from '../ui/icons.tsx'

type Ticket = Schemas['TicketDetail']

/** The path of this ticket. It only reads what the server stored, and it decides nothing. */
function steps({ latest_triage, latest_draft: draft, actions }: Ticket): [string, boolean][] {
  const action = actions[0]
  const path: [string, boolean][] = [
    ['Triage', !!latest_triage],
    ['Draft reply', !!draft],
  ]
  if (draft && !action && !draft.recommended_actions.some((item) => item.executable)) {
    const next = draft.outcome === 'answered' ? 'Follow up yourself' : 'Hand to a specialist'
    return [...path, [next, false]]
  }
  const approved = ['requested', 'approved', 'executed'].includes(action?.status ?? '')
  return [...path, ['Approval', approved], ['Execute', action?.status === 'executed']]
}

export function Progress({ ticket }: { ticket: Ticket }) {
  const path = steps(ticket)
  const current = path.findIndex(([, done]) => !done)
  return (
    <ol className="steps" aria-label="Progress">
      {path.map(([name, done], index) => (
        <li
          key={name}
          className={done ? 'done' : undefined}
          aria-current={index === current ? 'step' : undefined}
        >
          <span className="dot">{done ? <Icon name="check" /> : index + 1}</span>
          {name}
          {done && <span className="hidden"> (done)</span>}
        </li>
      ))}
    </ol>
  )
}
