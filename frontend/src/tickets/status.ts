import type { Schemas } from '../api/client.ts'
import type { Tone } from '../ui/ui.tsx'

type Status = Schemas['TicketSummary']['status']

export const TICKET_TONES: Record<Status, Tone> = {
  open: 'neutral',
  triaged: 'neutral',
  drafted: 'info',
  escalated: 'warn',
  resolved: 'ok',
}
export const TICKET_STATUSES = Object.keys(TICKET_TONES) as Status[]
