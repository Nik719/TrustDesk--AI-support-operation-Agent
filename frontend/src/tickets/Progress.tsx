import { Circle, CircleCheck, CircleDot, CircleUser, CircleX } from 'lucide-react'
import type { Schemas } from '../api/client.ts'
import { progressSteps, type State } from './progress-steps.ts'

const ICONS = {
  done: CircleCheck,
  current: CircleDot,
  person: CircleUser,
  stopped: CircleX,
  waiting: Circle,
}
const MEANING: Record<State, string> = {
  done: 'done',
  current: 'next',
  person: 'waiting for a person',
  stopped: 'stopped',
  waiting: 'not started',
}

export function Progress({ ticket }: { ticket: Schemas['TicketDetail'] }) {
  return (
    <ol className="steps" aria-label="Progress">
      {progressSteps(ticket).map(({ name, who, state }) => {
        const Icon = ICONS[state]
        return (
          <li key={name} className={state}>
            <Icon size={17} aria-hidden />
            <strong>
              {name}
              <span className="sr-only">, {MEANING[state]}</span>
            </strong>
            <small>{who}</small>
          </li>
        )
      })}
    </ol>
  )
}
