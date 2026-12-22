import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api/client.ts'
import { Badge, ErrorMessage, Facts, Loading, type Tone } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'
import { Icon, type IconName } from '../ui/icons.tsx'

const list = (value: unknown) => (Array.isArray(value) ? value.map(String) : [])

function Names({ values, none }: { values: string[]; none: string }): ReactNode {
  if (values.length === 0) return <p className="muted">{none}</p>
  return (
    <p className="badges">
      {values.map((value) => (
        <Badge key={value}>{value}</Badge>
      ))}
    </p>
  )
}

function Step(props: { title: string; icon: IconName; tone?: Tone; children: ReactNode }) {
  return (
    <li>
      <span className={`node ${props.tone ?? 'neutral'}`}>
        <Icon name={props.icon} />
      </span>
      <section aria-label={props.title}>
        <h2>{props.title}</h2>
        {props.children}
      </section>
    </li>
  )
}

export function RunTrace() {
  const { runId = '' } = useParams()
  const query = useQuery({ queryKey: ['run', runId], queryFn: () => api.run(runId) })
  if (query.isPending) {
    return (
      <div className="page narrow">
        <Loading label="Loading the trace…" rows={6} />
      </div>
    )
  }
  if (!query.data) {
    return (
      <div className="page narrow">
        <ErrorMessage error={query.error} />
      </div>
    )
  }
  const run = query.data
  const checks = run.guardrail_results
  const overrides = 'model_suspicious' in checks && checks.model_suspicious === true
  const inputFlags = list(checks.input_flags)
  const outputFlags = list(checks.output_flags)
  const calls = run.tool_calls as Record<string, string | null>[]
  const blocked = calls.some((call) => call.decision !== 'allowed')
  const finished = run.status === 'completed'

  return (
    <div className="page narrow">
      <Link className="crumb" to={`/tickets/${run.ticket_id}`}>
        <Icon name="back" /> Back to {run.ticket_id}
      </Link>
      <header className="page-head">
        <div>
          <h1>{run.run_type === 'triage' ? 'Triage' : 'Draft reply'} trace</h1>
          <p className="muted">
            {formatTime(run.created_at)}, run <code>{run.run_id}</code>
          </p>
        </div>
        <Badge tone={finished ? 'ok' : 'warn'}>{words(run.status)}</Badge>
      </header>
      <ol className="trace">
        <Step
          title="Input checks"
          icon={inputFlags.length ? 'alert' : 'check'}
          tone={inputFlags.length ? 'danger' : 'ok'}
        >
          <Names values={inputFlags} none="Nothing suspicious found." />
        </Step>
        <Step title="Policies found" icon="document">
          <Names values={run.retrieved_doc_ids} none="No policy matched." />
        </Step>
        <Step title="Model" icon="spark" tone={run.model_name ? 'ai' : 'neutral'}>
          <Facts
            rows={[
              ['Model', run.model_name ? `${run.model_provider}, ${run.model_name}` : 'Not called'],
              ['Prompt version', run.prompt_version ?? 'none'],
              ['Time', run.latency_ms === null ? 'unknown' : `${run.latency_ms} ms`],
              ['Tokens', `${run.input_tokens ?? 0} in, ${run.output_tokens ?? 0} out`],
            ]}
          />
        </Step>
        {run.run_type === 'draft_reply' && (
          <Step title="Actions" icon={blocked ? 'alert' : 'person'} tone={blocked ? 'warn' : 'neutral'}>
            {calls.length === 0 && <p className="muted">The AI suggested no action.</p>}
            {calls.map((call) => (
              <p key={call.tool_name}>
                <Badge tone={call.decision === 'allowed' ? 'ok' : 'danger'}>
                  {words(call.decision ?? '')}
                </Badge>{' '}
                {words(call.tool_name ?? '')}
                {call.code && <span className="muted">, because of {call.code}</span>}
              </p>
            ))}
          </Step>
        )}
        <Step
          title="Output checks"
          icon={outputFlags.length ? 'alert' : 'check'}
          tone={outputFlags.length ? 'warn' : 'ok'}
        >
          <Names values={outputFlags} none="No problem found." />
          {overrides && <p>The model itself marked this ticket as suspicious.</p>}
        </Step>
        <Step title="Result" icon={finished ? 'check' : 'alert'} tone={finished ? 'ok' : 'warn'}>
          <p>{words(run.status)}</p>
          {run.error_code && <p>Error: {run.error_code}</p>}
        </Step>
      </ol>
    </div>
  )
}
