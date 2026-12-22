import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft,
  BookOpenText,
  Cpu,
  Flag,
  ScanSearch,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api/client.ts'
import { Badge, ErrorMessage, Facts, Timeline, type Event, type Tone } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'

const list = (value: unknown) => (Array.isArray(value) ? value.map(String) : [])
const RESULTS: Record<string, Tone> = { completed: 'ok', failed: 'danger', running: 'neutral' }

function Names(props: { values: string[]; none: string; tone?: Tone }): ReactNode {
  if (props.values.length === 0) return <p className="muted">{props.none}</p>
  return (
    <div className="row">
      {props.values.map((value) => (
        <Badge key={value} tone={props.tone}>
          {value}
        </Badge>
      ))}
    </div>
  )
}

export function RunTrace() {
  const { runId = '' } = useParams()
  const query = useQuery({ queryKey: ['run', runId], queryFn: () => api.run(runId) })
  if (query.isPending) return <p className="muted hint">Loading the trace…</p>
  if (!query.data) {
    return (
      <div className="page narrow">
        <ErrorMessage error={query.error} retry={query.refetch} />
      </div>
    )
  }
  const run = query.data
  const checks = run.guardrail_results
  const inputFlags = list(checks.input_flags)
  const outputFlags = list(checks.output_flags)
  const suspicious = checks.model_suspicious === true
  const calls = run.tool_calls as Record<string, string | null>[]
  const result = RESULTS[run.status] ?? 'warn'

  const events: Event[] = [
    {
      icon: <ScanSearch size={15} />,
      tone: inputFlags.length ? 'danger' : 'ok',
      title: 'Input checks',
      body: (
        <Names values={inputFlags.map(words)} tone="danger" none="Nothing suspicious found." />
      ),
    },
    {
      icon: <BookOpenText size={15} />,
      title: 'Policies found',
      body: <Names values={run.retrieved_doc_ids} none="No policy matched." />,
    },
    {
      icon: <Cpu size={15} />,
      tone: run.model_name ? 'ai' : 'neutral',
      title: run.model_name ? 'Model' : 'Model not called',
      body: run.model_name ? (
        <Facts
          rows={[
            ['Model', `${run.model_name} (${run.model_provider})`],
            ['Prompt', run.prompt_version ?? 'none'],
            ['Tokens', `${run.input_tokens ?? 0} in, ${run.output_tokens ?? 0} out`],
          ]}
        />
      ) : (
        <p className="muted">A fixed text was used, so there was nothing to manipulate.</p>
      ),
    },
  ]
  if (run.run_type === 'draft_reply') {
    events.push({
      icon: <SlidersHorizontal size={15} />,
      tone: calls.some((call) => call.decision === 'blocked') ? 'warn' : 'neutral',
      title: 'Actions',
      body:
        calls.length === 0 ? (
          <p className="muted">No action was suggested.</p>
        ) : (
          calls.map((call) => (
            <div key={call.tool_name} className="row">
              <Badge tone={call.decision === 'allowed' ? 'ok' : 'danger'}>
                {words(call.decision ?? '')}
              </Badge>
              {words(call.tool_name ?? '')}
              {call.code && <span className="muted">Reason: {words(call.code)}</span>}
            </div>
          ))
        ),
    })
  }
  events.push(
    {
      icon: <ShieldCheck size={15} />,
      tone: outputFlags.length || suspicious ? 'warn' : 'ok',
      title: 'Output checks',
      body: (
        <>
          <Names values={outputFlags.map(words)} tone="warn" none="No problem found." />
          {suspicious && <p>The model itself marked this ticket as suspicious.</p>}
        </>
      ),
    },
    {
      icon: <Flag size={15} />,
      tone: result,
      title: 'Result',
      body: (
        <div className="row">
          <Badge tone={result}>{words(run.status)}</Badge>
          {run.error_code && <span>Error: {run.error_code}</span>}
          {run.latency_ms !== null && (
            <span className="muted">after {(run.latency_ms / 1000).toFixed(2)} s</span>
          )}
        </div>
      ),
    },
  )

  return (
    <div className="page narrow">
      <div>
        <Link className="link" style={{ marginLeft: -10 }} to={`/tickets/${run.ticket_id}`}>
          <ArrowLeft size={17} aria-hidden /> Back to {run.ticket_id}
        </Link>
        <h1>{run.run_type === 'triage' ? 'How the triage was made' : 'How the draft was made'}</h1>
        <p className="muted">{formatTime(run.created_at)}</p>
      </div>
      <section className="panel" aria-label="Trace">
        <Timeline events={events} />
      </section>
      <p className="muted small">Run {run.run_id}</p>
    </div>
  )
}
