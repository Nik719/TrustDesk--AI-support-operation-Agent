import { CircleCheck, CircleMinus } from 'lucide-react'
import type { Schemas } from '../api/client.ts'
import { Badge, Facts, Panel } from '../ui/ui.tsx'
import { formatDay, formatMoney, words } from '../ui/format.ts'

export function ContextPanel({ ticket }: { ticket: Schemas['TicketDetail'] }) {
  const { customer, order, policy_facts: facts } = ticket
  return (
    <Panel title="Customer and order">
      <div>
        <strong>{customer.name}</strong>
        <div className="row">
          <Badge>{words(customer.tier)}</Badge>
          <Badge tone={customer.verified ? 'ok' : 'warn'}>
            {customer.verified ? 'Verified' : 'Not verified'}
          </Badge>
        </div>
      </div>
      {!order && <p className="muted">This ticket has no order.</p>}
      {order && (
        <Facts
          rows={[
            ['Items', order.items.map((item) => item.name).join(', ')],
            ['Total', formatMoney(order.total, order.currency)],
            ['Status', words(order.status)],
            ['Delivered', formatDay(order.delivered_at)],
            ['Order', order.order_id],
          ]}
        />
      )}
      {order && facts && (
        <div className="stack divided">
          {facts.final_sale && <Badge tone="warn">Final sale, no returns</Badge>}
          <Window
            open={facts.return_window_open}
            title={facts.return_window_open ? 'Return window open' : 'Return window closed'}
            until={order.eligible_return_until}
          />
          <Window
            open={facts.warranty_active}
            title={facts.warranty_active ? 'Under warranty' : 'Not under warranty'}
            until={facts.warranty_until}
          />
          <p className="muted small">
            Calculated for {formatDay(facts.ticket_date)}, the day of the ticket. Not by the AI.
          </p>
        </div>
      )}
    </Panel>
  )
}

function Window(props: { open: boolean; title: string; until: string | null }) {
  const Icon = props.open ? CircleCheck : CircleMinus
  return (
    <div className="window">
      <Icon size={18} className={props.open ? 'ok' : undefined} aria-hidden />
      <strong>{props.title}</strong>
      {props.until && <small>until {formatDay(props.until)}</small>}
    </div>
  )
}
