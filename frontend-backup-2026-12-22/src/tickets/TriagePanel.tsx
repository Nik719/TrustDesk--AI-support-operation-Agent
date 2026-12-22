import { Link } from 'react-router'
import type { Schemas } from '../api/client.ts'
import { Badge, Banner, Button, ErrorMessage, Panel, type Tone } from '../ui/ui.tsx'
import { words } from '../ui/format.ts'

const PRIORITY: Record<string, Tone> = { urgent: 'danger', high: 'warn' }

interface Props {
  triage: Schemas['TriageOut'] | null | undefined
  run: () => void
  running: boolean
  disabled: boolean
  error: Error | null
}

export function TriagePanel({ triage, run, running, disabled, error }: Props) {
  return (
    <Panel title="Triage" ai>
      <div aria-live="polite">
        {running && <p className="muted">Classifying. This can take up to 30 seconds.</p>}
        {!running && !triage && <p className="muted">Not classified yet.</p>}
        {!running && triage && (
          <>
            <p className="badges">
              <Badge>{words(triage.category)}</Badge>
              <Badge tone={PRIORITY[triage.priority]}>{words(triage.priority)} priority</Badge>
              <Badge>{words(triage.sentiment)}</Badge>
              {triage.should_escalate && <Badge tone="warn">Needs a specialist</Badge>}
            </p>
            {triage.rule_overrides.includes('rules_only') && (
              <Banner tone="warn">The AI model failed. Fixed rules made this result.</Banner>
            )}
            <p className="text">{triage.reason_summary}</p>
            {triage.rule_overrides.length > 0 && (
              <p className="muted">Changed by rules: {triage.rule_overrides.map(words).join(', ')}</p>
            )}
            <p>
              <Link to={`/runs/${triage.run_id}`}>View trace</Link>
            </p>
          </>
        )}
      </div>
      <ErrorMessage error={error} />
      <Button onClick={run} busy={running} disabled={disabled} secondary={!!triage}>
        {triage ? 'Run triage again' : 'Run triage'}
      </Button>
    </Panel>
  )
}
