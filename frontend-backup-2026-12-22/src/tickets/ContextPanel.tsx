import type { Schemas } from '../api/client.ts'
import { Badge, Facts, Panel } from '../ui/ui.tsx'
import { formatDay, words } from '../ui/format.ts'

export function ContextPanel({ ticket }: { ticket: Schemas['TicketDetail'] }) {
  const { customer, order, policy_facts: facts } = ticket
  return (
    <Panel title="Context">
      <p>
        <strong>{customer.name}</strong>, {customer.tier}{' '}
        <Badge tone={customer.verified ? 'ok' : 'warn'}>
          {customer.verified ? 'Verified' : 'Not verified'}
        </Badge>
      </p>
      {!order && <p className="muted">This ticket has no order.</p>}
      {order && (
        <Facts
          rows={[
            ['Order', order.order_id],
            ['Items', order.items.map((item) => item.name).join(', ')],
            ['Status', words(order.status)],
            ['Delivered', formatDay(order.delivered_at)],
            ['Total', `${order.currency} ${order.total}`],
          ]}
        />
      )}
      {order && facts && (
        <Facts
          rows={[
            ['Final sale', facts.final_sale ? 'Yes' : 'No'],
            [
              'Return window',
              `${facts.return_window_open ? 'Open' : 'Closed'}, until ${formatDay(order.eligible_return_until)}`,
            ],
            [
              'Warranty',
              `${facts.warranty_active ? 'Active' : 'Not active'}, until ${formatDay(facts.warranty_until)}`,
            ],
          ]}
        />
      )}
      {facts && <small className="muted">Checked for {formatDay(facts.ticket_date)}, the ticket's date.</small>}
    </Panel>
  )
}
