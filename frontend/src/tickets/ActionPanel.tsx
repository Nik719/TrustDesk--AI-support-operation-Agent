import { useMutation } from '@tanstack/react-query'
import { Check, CircleCheck, Send, X } from 'lucide-react'
import { useId, useState } from 'react'
import { api, type Schemas } from '../api/client.ts'
import { useUser } from '../auth/useAuth.ts'
import { Button, ErrorMessage, Facts, Notice, Panel, Timeline, type Event } from '../ui/ui.tsx'
import { formatTime, staffName, words } from '../ui/format.ts'

type Action = Schemas['ActionOut']
type Ticket = Schemas['TicketDetail']
type Refresh = () => Promise<unknown>

/** Requesting, approving and executing are three separate steps, and a person starts each one. */
export function ActionPanel({ ticket, refresh }: { ticket: Ticket; refresh: Refresh }) {
  const recommended = ticket.latest_draft?.recommended_actions ?? []
  const [current, ...older] = ticket.actions
  // The panel stands out while the case waits for a click here.
  const needsSomebody = current
    ? ['approval_required', 'approved', 'requested'].includes(current.status)
    : recommended.some((action) => action.executable)
  return (
    <Panel title="Action" next={needsSomebody}>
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
          <Request ticket={ticket} action={action} />
          <Trail action={action} />
          <Review action={action} refresh={refresh} />
        </>
      )
    case 'requested':
    case 'approved':
      return (
        <>
          <Request ticket={ticket} action={action} />
          <Trail action={action} />
          <Execute action={action} refresh={refresh} />
        </>
      )
    case 'executed':
      return (
        <>
          <Request ticket={ticket} action={action} />
          <Trail action={action} />
        </>
      )
    case 'rejected':
    case 'failed':
    case 'cancelled':
      return (
        <>
          <Notice tone="warn">
            <strong>{words(action.status)}.</strong> Nothing was changed.
          </Notice>
          <Trail action={action} />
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
    <div key={action.tool_name} className="stack">
      <div>
        <p className="muted small">Suggested</p>
        <h3>{words(action.tool_name)}</h3>
        {!action.executable && <p className="text">{action.reason}</p>}
      </div>
      {action.executable ? (
        <RequestForm ticket={props.ticket} suggestion={action} refresh={props.refresh} />
      ) : (
        <p className="muted">
          {action.tool_name === 'escalate_to_human'
            ? 'Pass it to a specialist in your own support system.'
            : "TrustDesk can't run this. Do it in your own support system."}
        </p>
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
      className="stack"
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
      <Button type="submit" busy={request.isPending} disabled={!reason.trim()}>
        <Send size={16} aria-hidden />
        {suggestion.requires_human_approval ? 'Request approval' : 'Request action'}
      </Button>
    </form>
  )
}

/** The request exactly as the server stored it, because that is what gets approved. */
function Request({ ticket, action }: { ticket: Ticket; action: Action }) {
  const sku = String(action.payload.sku)
  const item = ticket.order?.items.find((candidate) => candidate.sku === sku)
  return (
    <div className="stack">
      <h3>{words(action.tool_name)}</h3>
      <Facts
        rows={[
          ['Item', item?.name ?? sku],
          ['Item code', sku],
          ['Order', String(action.payload.order_id)],
          ['Risk', words(action.risk_level)],
        ]}
      />
    </div>
  )
}

/** Who did what, when and why. */
function Trail({ action }: { action: Action }) {
  const { approval, result } = action
  const events: Event[] = [
    {
      icon: <Send size={14} />,
      title: `Requested by ${staffName(action.requested_by)}`,
      body: <Reason time={action.created_at} text={String(action.payload.reason)} />,
    },
  ]
  if (approval) {
    const approved = approval.decision === 'approved'
    events.push({
      icon: approved ? <Check size={15} /> : <X size={15} />,
      tone: approved ? 'ok' : 'danger',
      title: `${words(approval.decision)} by ${staffName(approval.reviewer_id)}`,
      body: <Reason time={approval.created_at} text={approval.reason} />,
    })
  }
  if (action.status === 'executed') {
    events.push({
      icon: <CircleCheck size={15} />,
      tone: 'ok',
      title: 'Replacement created',
      body: (
        <>
          <strong>{String(result?.replacement_id ?? 'unknown')}</strong>
          {action.executed_at && (
            <p className="muted small">{formatTime(action.executed_at)}</p>
          )}
        </>
      ),
    })
  }
  return (
    <div className="divided">
      <Timeline events={events} />
    </div>
  )
}

function Reason({ time, text }: { time: string; text: string }) {
  return (
    <>
      <p className="text">{text}</p>
      <p className="muted small">{formatTime(time)}</p>
    </>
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
  if (user?.role !== 'support_manager') return <Notice tone="warn">Waiting for a manager.</Notice>
  if (user.user_id === action.requested_by) {
    return <Notice tone="warn">You requested this, so another manager must review it.</Notice>
  }
  const tooShort = reason.trim().length < 3
  return (
    <div className="stack">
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
      <p id={hintId} className="muted small">
        Required, whether you approve or reject.
      </p>
      <ErrorMessage error={decide.error} />
      <div className="row">
        <Button busy={decide.isPending} disabled={tooShort} onClick={() => decide.mutate('approve')}>
          <Check size={17} aria-hidden /> Approve
        </Button>
        <Button
          look="secondary"
          busy={decide.isPending}
          disabled={tooShort}
          onClick={() => decide.mutate('reject')}
        >
          <X size={17} aria-hidden /> Reject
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
