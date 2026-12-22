import type { ReactNode } from 'react'
import type { Schemas } from '../api/client.ts'
import { Avatar, Badge, Facts, Panel } from '../ui/ui.tsx'
import { formatDay, words } from '../ui/format.ts'
import { Icon } from '../ui/icons.tsx'

export function ContextPanel({ ticket }: { ticket: Schemas['TicketDetail'] }) {
  const { customer, order, policy_facts: facts } = ticket
  return (
    <Panel title="Customer and order">
      <div className="customer">
        <Avatar name={customer.name} />
        <span>
          <strong>{customer.name}</strong>
          <small>{words(customer.tier)} customer</small>
        </span>
        <Badge tone={customer.verified ? 'ok' : 'warn'}>
          {customer.verified ? 'Verified' : 'Not verified'}
        </Badge>
      </div>
      {!order && <p className="muted">This ticket has no order.</p>}
      {order && facts && (
        <ul className="rules">
          <Rule yes={facts.return_window_open}>
            <strong>Return window {facts.return_window_open ? 'open' : 'closed'}</strong>
            <small>Until {formatDay(order.eligible_return_until)}</small>
          </Rule>
          <Rule yes={facts.warranty_active}>
            <strong>Warranty {facts.warranty_active ? 'active' : 'not active'}</strong>
            <small>Until {formatDay(facts.warranty_until)}</small>
          </Rule>
          <Rule yes={!facts.final_sale}>
            <strong>{facts.final_sale ? 'Final sale' : 'Not a final sale'}</strong>
          </Rule>
        </ul>
      )}
      {facts && (
        <p className="muted small">Checked for {formatDay(facts.ticket_date)}, the ticket's date.</p>
      )}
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
    </Panel>
  )
}

function Rule({ yes, children }: { yes: boolean; children: ReactNode }) {
  return (
    <li className={yes ? 'yes' : 'no'}>
      <Icon name={yes ? 'check' : 'cross'} />
      <span>{children}</span>
    </li>
  )
}
