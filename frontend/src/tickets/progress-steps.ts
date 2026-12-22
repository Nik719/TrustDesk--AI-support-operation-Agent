import type { Schemas } from '../api/client.ts'

type Ticket = Schemas['TicketDetail']
/** "person" means that the case waits for somebody. "stopped" means that it was turned down. */
export type State = 'done' | 'current' | 'person' | 'stopped' | 'waiting'
export interface Step {
  name: string
  who: string
  state: State
}

/** Works out where the case is, only from what the server stored. */
export function progressSteps({ latest_triage: triage, latest_draft: draft, actions }: Ticket): Step[] {
  const [action] = actions
  const steps: Step[] = [
    { name: 'Triage', who: 'AI and rules', state: triage ? 'done' : 'current' },
    {
      name: 'Draft reply',
      who: 'AI and policy',
      state: draft ? 'done' : triage ? 'current' : 'waiting',
    },
  ]
  const suggested = draft?.recommended_actions ?? []
  if (draft && !action && !suggested.some((item) => item.executable)) {
    const specialist = suggested.some((item) => item.tool_name === 'escalate_to_human')
    if (specialist || draft.outcome !== 'answered') {
      return [...steps, { name: 'Handover', who: 'Specialist', state: 'person' }]
    }
    if (suggested.length > 0) {
      return [...steps, { name: 'Follow-up', who: 'You, outside TrustDesk', state: 'person' }]
    }
    return [...steps, { name: 'No action needed', who: 'Send the reply', state: 'done' }]
  }

  let approval: State = draft ? 'current' : 'waiting'
  let execution: State = 'waiting'
  if (action?.status === 'approval_required') approval = 'person'
  else if (action?.status === 'rejected' || action?.status === 'cancelled') approval = 'stopped'
  else if (action) {
    approval = 'done'
    execution =
      action.status === 'executed' ? 'done' : action.status === 'failed' ? 'stopped' : 'current'
  }
  return [
    ...steps,
    { name: 'Approval', who: 'Manager', state: approval },
    { name: 'Action', who: 'System, once', state: execution },
  ]
}
