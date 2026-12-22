import { useMutation } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { api, type Schemas } from '../api/client.ts'
import { useUser } from '../auth/useAuth.ts'
import { Badge, Button, ErrorMessage, Facts, Panel } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'

type Action = Schemas['ActionOut']
type Ticket = Schemas['TicketDetail']
type Refresh = () => Promise<unknown>

/** Requesting, approving and executing are three separate steps, and a person starts each one. */
export function ActionPanel({ ticket, refresh }: { ticket: Ticket; refresh: Refresh }) {
  const recommended = ticket.latest_draft?.recommended_actions ?? []
  const [current, ...older] = ticket.actions
  return (
    <Panel title="Action">
      {current ? (
        <CurrentAction ticket={ticket} action={current} refresh={refresh} />
      ) : (
        <Recommendations ticket={ticket} recommended={recommended} refresh={refresh} />
      )}
      {older.length > 0 && (
        <details>
          <summary>Earlier requests ({older.length})</summary>
          <ul>
            {older.map((action) => (
              <li key={action.action_id}>
                {words(action.tool_name)}: {words(action.status)}, {formatTime(action.created_at)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Panel>
  )
}

interface ActionProps {
  ticket: Ticket
  action: Action
  refresh: Refresh
}

function CurrentAction({ ticket, action, refresh }: ActionProps) {
  const again = (
    <Recommendations
      ticket={ticket}
      recommended={ticket.latest_draft?.recommended_actions ?? []}
      refresh={refresh}
    />
  )
  switch (action.status) {
    case 'approval_required':
      return (
        <>
          <Request action={action} />
          <Review action={action} refresh={refresh} />
        </>
      )
    case 'requested':
    case 'approved':
      return (
        <>
          <Request action={action} />
          <Decision action={action} />
          <Execute action={action} refresh={refresh} />
        </>
      )
    case 'executed':
      return (
        <>
          <p>
            <Badge tone="ok">Done</Badge> Replacement{' '}
            <strong>{String(action.result?.replacement_id ?? 'unknown')}</strong>
            {action.executed_at && `, ${formatTime(action.executed_at)}`}
          </p>
          <Request action={action} />
          <Decision action={action} />
        </>
      )
    case 'rejected':
    case 'failed':
    case 'cancelled':
      return (
        <>
          <p>
            <Badge tone="warn">{words(action.status)}</Badge> Nothing was changed.
          </p>
          <Decision action={action} />
          {again}
        </>
      )
    default:
      // If the API gets a new status, TypeScript reports an error on this line.
      return action.status satisfies never
  }
}

function Recommendations(props: {
  ticket: Ticket
  recommended: Schemas['RecommendedAction'][]
  refresh: Refresh
}) {
  if (!props.ticket.latest_draft) {
    return <p className="muted">Generate a draft to see which action the policy supports.</p>
  }
  if (props.recommended.length === 0) return <p className="muted">No action is recommended.</p>
  return props.recommended.map((action) => (
    <div key={action.tool_name} className="recommendation">
      <h3>
        {words(action.tool_name)} <Badge>Suggested</Badge>
      </h3>
      <p className="text">{action.reason}</p>
      {action.executable ? (
        <RequestForm ticket={props.ticket} suggestion={action} refresh={props.refresh} />
      ) : (
        <p className="muted">TrustDesk can't run this. Do it in your own support system.</p>
      )}
    </div>
  ))
}

function RequestForm(props: {
  ticket: Ticket
  suggestion: Schemas['RecommendedAction']
  refresh: Refresh
}) {
  const { ticket, suggestion, refresh } = props
  const items = ticket.order?.items ?? []
  const [sku, setSku] = useState(items[0]?.sku ?? '')
  const [reason, setReason] = useState(suggestion.reason)
  // One key per form. If the answer gets lost and the agent clicks again, the server sees the
  // same key and returns the first request instead of making a second one.
  const [key, setKey] = useState(() => crypto.randomUUID())
  const newKey = () => setKey(crypto.randomUUID()) // other content needs another key
  const request = useMutation({
    mutationFn: () =>
      api.requestAction({
        ticket_id: ticket.ticket_id,
        tool_name: suggestion.tool_name,
        payload: { order_id: ticket.order?.order_id, sku, reason, idempotency_key: key },
        source_run_id: ticket.latest_draft?.run_id,
      }),
    onSettled: refresh,
  })
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        request.mutate()
      }}
    >
      <label>
        Item
        <select
          value={sku}
          onChange={(event) => {
            setSku(event.target.value)
            newKey()
          }}
        >
          {items.map((item) => (
            <option key={item.sku} value={item.sku}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Reason
        <textarea
          value={reason}
          required
          maxLength={500}
          rows={3}
          onChange={(event) => {
            setReason(event.target.value)
            newKey()
          }}
        />
      </label>
      <ErrorMessage error={request.error} />
      <Button type="submit" busy={request.isPending}>
        {suggestion.requires_human_approval ? 'Request approval' : 'Request action'}
      </Button>
    </form>
  )
}

/** The request exactly as the server stored it, because that is what gets approved. */
function Request({ action }: { action: Action }) {
  return (
    <>
      <h3>{words(action.tool_name)}</h3>
      <Facts
        rows={[
          ['Order', String(action.payload.order_id)],
          ['Item', String(action.payload.sku)],
          ['Reason', String(action.payload.reason)],
          ['Risk', words(action.risk_level)],
          ['Requested by', `${action.requested_by}, ${formatTime(action.created_at)}`],
        ]}
      />
    </>
  )
}

function Decision({ action }: { action: Action }) {
  const { approval } = action
  if (!approval) return null
  return (
    <Facts
      rows={[
        [words(approval.decision), `${approval.reviewer_id}, ${formatTime(approval.created_at)}`],
        ['Because', approval.reason],
      ]}
    />
  )
}

function Review({ action, refresh }: { action: Action; refresh: Refresh }) {
  const user = useUser().data
  const [reason, setReason] = useState('')
  const hintId = useId()
  const decide = useMutation({
    mutationFn: (decision: 'approve' | 'reject') => api.decide(action.action_id, decision, reason),
    onSettled: refresh,
  })
  if (user?.role !== 'support_manager') return <p className="muted">Waiting for a manager.</p>
  if (user.user_id === action.requested_by) {
    return <p className="muted">You requested this, so another manager must review it.</p>
  }
  const tooShort = reason.trim().length < 3
  return (
    <div>
      <label>
        Your reason
        <textarea
          value={reason}
          maxLength={500}
          rows={2}
          aria-describedby={hintId}
          onChange={(event) => setReason(event.target.value)}
        />
      </label>
      <p id={hintId} className="muted">
        Required, for both decisions.
      </p>
      <ErrorMessage error={decide.error} />
      <div className="buttons">
        <Button busy={decide.isPending} disabled={tooShort} onClick={() => decide.mutate('approve')}>
          Approve
        </Button>
        <Button
          secondary
          busy={decide.isPending}
          disabled={tooShort}
          onClick={() => decide.mutate('reject')}
        >
          Reject
        </Button>
      </div>
    </div>
  )
}

function Execute({ action, refresh }: { action: Action; refresh: Refresh }) {
  // Safe to click twice: the server runs an action at most once.
  const execute = useMutation({
    mutationFn: () => api.execute(action.action_id),
    onSettled: refresh,
  })
  return (
    <>
      <ErrorMessage error={execute.error} />
      <Button busy={execute.isPending} onClick={() => execute.mutate()}>
        Execute
      </Button>
    </>
  )
}
