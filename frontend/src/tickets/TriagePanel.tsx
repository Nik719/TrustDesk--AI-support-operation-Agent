import { ListTree, RotateCw } from 'lucide-react'
import { Link } from 'react-router'
import type { Schemas } from '../api/client.ts'
import { AiLabel, Button, ErrorMessage, Notice, Panel, Working } from '../ui/ui.tsx'
import { words } from '../ui/format.ts'

const PRIORITY: Record<string, string> = { urgent: 'danger', high: 'warn' }

interface Props {
  triage: Schemas['TriageOut'] | null | undefined
  run: () => void
  running: boolean
  disabled: boolean
  error: Error | null
}

export function TriagePanel({ triage, run, running, disabled, error }: Props) {
  return (
    <Panel
      title="Triage"
      label={<AiLabel />}
      tools={
        triage && (
          <>
            <Link className="link" to={`/runs/${triage.run_id}`}>
              <ListTree size={16} aria-hidden /> View trace
            </Link>
            <Button look="ghost" onClick={run} busy={running} disabled={disabled}>
              <RotateCw size={16} aria-hidden /> Run triage again
            </Button>
          </>
        )
      }
    >
      <div aria-live="polite">
        {running && <Working>Classifying. This can take up to 30 seconds.</Working>}
        {!running && !triage && (
          <p className="muted">Sort this ticket by category, priority and need for a specialist.</p>
        )}
        {!running && triage && <Result triage={triage} />}
      </div>
      <ErrorMessage error={error} />
      {!triage && !running && (
        <div>
          <Button onClick={run} disabled={disabled}>
            Run triage
          </Button>
        </div>
      )}
    </Panel>
  )
}

function Result({ triage }: { triage: Schemas['TriageOut'] }) {
  return (
    <div className="stack">
      <dl className="result">
        <div>
          <dt>Category</dt>
          <dd>{words(triage.category)}</dd>
        </div>
        <div>
          <dt>Priority</dt>
          <dd className={PRIORITY[triage.priority]}>{words(triage.priority)}</dd>
        </div>
        <div>
          <dt>Customer mood</dt>
          <dd>{words(triage.sentiment)}</dd>
        </div>
        <div>
          <dt>Handled by</dt>
          <dd className={triage.should_escalate ? 'warn' : undefined}>
            {triage.should_escalate ? 'Specialist' : 'Support agent'}
          </dd>
        </div>
      </dl>
      {triage.rule_overrides.includes('rules_only') && (
        <Notice tone="warn">The AI model failed. Fixed rules made this result.</Notice>
      )}
      <p className="text">{triage.reason_summary}</p>
      {triage.rule_overrides.length > 0 && (
        <p className="muted small">
          Changed by fixed rules: {triage.rule_overrides.map(words).join(', ')}
        </p>
      )}
    </div>
  )
}
