import { Link } from 'react-router'
import type { Schemas } from '../api/client.ts'
import { Badge, Banner, Button, ErrorMessage, Loading, Panel, type Tone } from '../ui/ui.tsx'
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
    <Panel title="Triage" ai aside={triage && <Link to={`/runs/${triage.run_id}`}>View trace</Link>}>
      <div aria-live="polite">
        {running && (
          <>
            <p className="muted">Classifying. This can take up to 30 seconds.</p>
            <Loading label="" rows={2} />
          </>
        )}
        {!running && !triage && (
          <p className="muted">Not classified yet. Triage finds the topic, urgency and mood.</p>
        )}
        {!running && triage && (
          <>
            {triage.rule_overrides.includes('rules_only') && (
              <Banner tone="warn">The AI model failed. Fixed rules made this result.</Banner>
            )}
            <dl className="traits">
              <div>
                <dt>Category</dt>
                <dd>{words(triage.category)}</dd>
              </div>
              <div>
                <dt>Priority</dt>
                <dd>
                  {PRIORITY[triage.priority] ? (
                    <Badge tone={PRIORITY[triage.priority]}>{words(triage.priority)}</Badge>
                  ) : (
                    words(triage.priority)
                  )}
                </dd>
              </div>
              <div>
                <dt>Mood</dt>
                <dd>{words(triage.sentiment)}</dd>
              </div>
              <div>
                <dt>Handled by</dt>
                <dd>
                  {triage.should_escalate ? <Badge tone="warn">A specialist</Badge> : 'Support agent'}
                </dd>
              </div>
            </dl>
            <p className="text">{triage.reason_summary}</p>
            {triage.rule_overrides.length > 0 && (
              <p className="muted">Changed by rules: {triage.rule_overrides.map(words).join(', ')}</p>
            )}
          </>
        )}
      </div>
      <ErrorMessage error={error} />
      <Button onClick={run} busy={running} disabled={disabled} look={triage ? 'secondary' : 'primary'}>
        {triage ? 'Run triage again' : 'Run triage'}
      </Button>
    </Panel>
  )
}
