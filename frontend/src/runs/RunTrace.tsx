import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api/client.ts'
import { Badge, ErrorMessage, Facts, Panel } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'

const list = (value: unknown) => (Array.isArray(value) ? value.map(String) : [])

function Names({ values, none }: { values: string[]; none: string }): ReactNode {
  if (values.length === 0) return none
  return (
    <span className="badges">
      {values.map((value) => (
        <Badge key={value}>{value}</Badge>
      ))}
    </span>
  )
}

export function RunTrace() {
  const { runId = '' } = useParams()
  const query = useQuery({ queryKey: ['run', runId], queryFn: () => api.run(runId) })
  if (query.isPending) return <p className="muted hint">Loading the trace…</p>
  if (!query.data) return <ErrorMessage error={query.error} />
  const run = query.data
  const checks = run.guardrail_results
  const overrides = 'model_suspicious' in checks && checks.model_suspicious === true

  return (
    <div className="page">
      <p>
        <Link to={`/tickets/${run.ticket_id}`}>Back to {run.ticket_id}</Link>
      </p>
      <h1>{run.run_type === 'triage' ? 'Triage' : 'Draft reply'} trace</h1>
      <p className="muted">
        {run.run_id}, {formatTime(run.created_at)}
      </p>
      <ol className="trace">
        <li>
          <Panel title="Input checks">
            <Names values={list(checks.input_flags)} none="Nothing suspicious found." />
          </Panel>
        </li>
        <li>
          <Panel title="Policies found">
            <Names values={run.retrieved_doc_ids} none="No policy matched." />
          </Panel>
        </li>
        <li>
          <Panel title="Model">
            <Facts
              rows={[
                ['Model', run.model_name ? `${run.model_provider}, ${run.model_name}` : 'Not called'],
                ['Prompt version', run.prompt_version ?? 'none'],
                ['Time', run.latency_ms === null ? 'unknown' : `${run.latency_ms} ms`],
                ['Tokens', `${run.input_tokens ?? 0} in, ${run.output_tokens ?? 0} out`],
              ]}
            />
          </Panel>
        </li>
        {run.run_type === 'draft_reply' && (
          <li>
            <Panel title="Actions">
              {run.tool_calls.length === 0 && 'The AI suggested no action.'}
              {(run.tool_calls as Record<string, string | null>[]).map((call) => (
                <p key={call.tool_name}>
                  <Badge tone={call.decision === 'allowed' ? 'ok' : 'danger'}>
                    {words(call.decision ?? '')}
                  </Badge>{' '}
                  {call.tool_name}
                  {call.code && <span className="muted">, because of {call.code}</span>}
                </p>
              ))}
            </Panel>
          </li>
        )}
        <li>
          <Panel title="Output checks">
            <Names values={list(checks.output_flags)} none="No problem found." />
            {overrides && <p>The model itself marked this ticket as suspicious.</p>}
          </Panel>
        </li>
        <li>
          <Panel title="Result">
            <Badge tone={run.status === 'completed' ? 'ok' : 'warn'}>{words(run.status)}</Badge>
            {run.error_code && <p>Error: {run.error_code}</p>}
          </Panel>
        </li>
      </ol>
    </div>
  )
}
