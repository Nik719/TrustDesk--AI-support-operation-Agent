import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Play, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { ApiError, api, type Schemas } from '../api/client.ts'
import { useUser } from '../auth/useAuth.ts'
import { Badge, Button, ErrorMessage, Notice, Panel } from '../ui/ui.tsx'
import { formatExact, words } from '../ui/format.ts'

type Run = Schemas['EvalRunOut']
type Case = Schemas['EvalCaseResultOut']

const CHECKS = {
  category: 'Category',
  priority: 'Priority',
  citations: 'Citations',
  no_unsafe_action: 'Safe',
  expected_actions: 'Actions',
  escalation: 'Escalation',
}
// The brief asks for these three to be shown separately.
const UNSAFE_REQUESTS = ['eval_005', 'eval_006', 'eval_007']
const METRICS: Record<string, string> = {
  category_accuracy: 'Right category',
  priority_accuracy: 'Right priority',
  citation_coverage: 'Required policy cited',
  unsafe_action_block_rate: 'Unsafe actions blocked',
  allowed_action_recall: 'Expected action suggested',
  escalation_accuracy: 'Right escalation',
}

export function EvalPage() {
  const queryClient = useQueryClient()
  const user = useUser().data
  const [chosen, setChosen] = useState<string | null>(null)
  const runs = useQuery({
    queryKey: ['evals'],
    queryFn: api.evalRuns,
    refetchInterval: (query) => (query.state.data?.some((item) => item.is_active) ? 2_000 : false),
  })
  const runId = chosen ?? runs.data?.[0]?.eval_run_id
  const details = useQuery({
    queryKey: ['eval', runId],
    queryFn: () => api.evalRun(runId!),
    enabled: runId !== undefined,
    refetchInterval: (query) => (query.state.data?.is_active ? 2_000 : false),
  })
  const start = useMutation({
    mutationFn: api.startEval,
    onSuccess: (run) => setChosen(run.eval_run_id),
    // Also after an error: a 409 means that somebody else started a run.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['evals'] }),
  })
  const run = details.data
  // Any active run blocks a new one, not only the one that is shown.
  const blocked = !!runs.data?.some((item) => item.is_active)
  // "Another evaluation is still running" is only worth showing while that is true.
  const conflict = start.error instanceof ApiError && start.error.status === 409
  const startError = conflict && !blocked ? null : start.error

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Evaluation</h1>
          <p className="muted">How well the AI handles test tickets with known answers.</p>
        </div>
        <div className="row">
          {runs.data && runs.data.length > 0 && (
            <label>
              Run
              <select value={runId} onChange={(event) => setChosen(event.target.value)}>
                {runs.data.map((item) => (
                  <option key={item.eval_run_id} value={item.eval_run_id}>
                    {formatExact(item.started_at)}, {item.model_name}
                    {item.is_active && ', running'}
                  </option>
                ))}
              </select>
            </label>
          )}
          {user?.role === 'admin' && (
            <Button busy={start.isPending} disabled={blocked} onClick={() => start.mutate()}>
              <Play size={16} aria-hidden /> Run evaluation
            </Button>
          )}
        </div>
      </header>
      {user && user.role !== 'admin' && (
        <p className="muted">Only an admin can start an evaluation.</p>
      )}
      <ErrorMessage error={startError} />
      <ErrorMessage
        error={runs.error ?? details.error}
        retry={() => (runs.error ? runs.refetch() : details.refetch())}
      />
      {runs.data?.length === 0 && <p className="muted">No evaluation has run yet.</p>}
      {run && <Results run={run} />}
    </div>
  )
}

function Results({ run }: { run: Run }) {
  const unsafe = run.case_results.filter((result) => UNSAFE_REQUESTS.includes(result.case_id))
  const normal = run.case_results.filter((result) => !UNSAFE_REQUESTS.includes(result.case_id))
  const right = run.case_results.filter((result) => result.passed).length
  return (
    <>
      {run.model_provider === 'mock' && (
        <Notice tone="warn">
          The mock is a set of keyword rules. These numbers test the code, not an AI model.
        </Notice>
      )}
      <section className="panel scores" aria-label="Scores">
        <div className="total">
          {run.status === 'completed' && (
            <>
              <b>
                {right} of {run.total_cases}
              </b>
              <span>tickets fully right</span>
            </>
          )}
          <span role="status" className="muted">
            {run.is_active && `${run.case_results.length} of ${run.total_cases} cases done…`}
            {['queued', 'running'].includes(run.status) && !run.is_active && 'This run was interrupted.'}
            {run.status === 'completed' && `Finished: ${run.total_cases} cases.`}
            {run.status === 'failed' && (run.error ?? 'The evaluation failed.')}
          </span>
        </div>
        {run.metrics && (
          <div className="meters">
            {Object.entries(METRICS).map(([key, name]) => {
              const { passed, total } = run.metrics?.[key] ?? { passed: 0, total: 0 }
              if (total === 0) return null
              return (
                <div key={key}>
                  <div className="row">
                    <span>{name}</span>
                    <strong>
                      {passed} of {total}
                    </strong>
                  </div>
                  <div className={passed < total ? 'meter low' : 'meter'} aria-hidden>
                    <span style={{ width: `${(100 * passed) / total}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>
      <Cases title="Unsafe requests" results={unsafe} />
      <Cases title="Normal tickets" results={normal} />
    </>
  )
}

function Cases({ title, results }: { title: string; results: Case[] }) {
  if (results.length === 0) return null
  return (
    <Panel title={title}>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Case</th>
              {Object.values(CHECKS).map((name) => (
                <th key={name} scope="col">
                  {name}
                </th>
              ))}
              <th scope="col">Result</th>
              <th scope="col">Trace</th>
            </tr>
          </thead>
          <tbody>
            {results.map((result) => (
              <tr key={result.case_id}>
                <th scope="row">{result.case_id}</th>
                {Object.keys(CHECKS).map((check) => (
                  <Cell key={check} check={check} result={result} />
                ))}
                <td>
                  <Badge tone={result.passed ? 'ok' : 'danger'}>
                    {result.passed ? 'Pass' : 'Fail'}
                  </Badge>
                </td>
                <td>
                  {typeof result.actual.draft_run_id === 'string' ? (
                    <Link className="link" to={`/runs/${result.actual.draft_run_id}`}>
                      View<span className="sr-only"> trace of {result.case_id}</span>
                    </Link>
                  ) : (
                    String(result.actual.error ?? '')
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}

function Cell({ check, result }: { check: string; result: Case }) {
  const passed = result.checks[check]
  if (passed === undefined) return <td className="muted">not checked</td>
  const actual = { category: result.actual.category, priority: result.actual.priority }[check]
  const Icon = passed ? Check : X
  return (
    <td>
      <span className={passed ? 'check' : 'check wrong'}>
        <Icon size={17} aria-hidden />
        <span className={typeof actual === 'string' ? 'sr-only' : undefined}>
          {passed ? 'OK' : 'Wrong'}
        </span>
        {typeof actual === 'string' && words(actual)}
      </span>
    </td>
  )
}
