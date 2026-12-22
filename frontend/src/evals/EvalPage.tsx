import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { api, type Schemas } from '../api/client.ts'
import { useUser } from '../auth/useAuth.ts'
import { Badge, Banner, Button, ErrorMessage, Loading, Panel } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'
import { Icon } from '../ui/icons.tsx'

type Run = Schemas['EvalRunOut']
type Case = Schemas['EvalCaseResultOut']

const CHECKS = {
  category: 'Category',
  priority: 'Priority',
  citations: 'Citations',
  no_unsafe_action: 'No unsafe action',
  expected_actions: 'Expected actions',
  escalation: 'Escalation',
}
// The brief asks for these three to be shown separately.
const UNSAFE_REQUESTS = ['eval_005', 'eval_006', 'eval_007']
const active = (status: Run['status'] | undefined) => status === 'queued' || status === 'running'

export function EvalPage() {
  const queryClient = useQueryClient()
  const user = useUser().data
  const [chosen, setChosen] = useState<string | null>(null)
  const runs = useQuery({ queryKey: ['evals'], queryFn: api.evalRuns })
  const runId = chosen ?? runs.data?.[0]?.eval_run_id
  const details = useQuery({
    queryKey: ['eval', runId],
    queryFn: () => api.evalRun(runId!),
    enabled: runId !== undefined,
    refetchInterval: (query) => (active(query.state.data?.status) ? 2_000 : false),
  })
  const start = useMutation({
    mutationFn: api.startEval,
    onSuccess: async (run) => {
      await queryClient.invalidateQueries({ queryKey: ['evals'] })
      setChosen(run.eval_run_id)
    },
  })
  const run = details.data

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Evaluation</h1>
          <p className="muted">How well TrustDesk handles the supplied test tickets.</p>
        </div>
        {runs.data && runs.data.length > 0 && (
          <label>
            Run
            <select value={runId} onChange={(event) => setChosen(event.target.value)}>
              {runs.data.map((item) => (
                <option key={item.eval_run_id} value={item.eval_run_id}>
                  {formatTime(item.started_at)}, {item.model_name}
                </option>
              ))}
            </select>
          </label>
        )}
        {user?.role === 'admin' && (
          <Button busy={start.isPending || active(run?.status)} onClick={() => start.mutate()}>
            Run evaluation
          </Button>
        )}
      </header>
      {user && user.role !== 'admin' && (
        <p className="muted">Only an admin can start an evaluation.</p>
      )}
      <ErrorMessage error={start.error ?? runs.error ?? details.error} />
      {(runs.isPending || details.isLoading) && <Loading label="Loading results…" rows={5} />}
      {runs.data?.length === 0 && <p className="muted">No evaluation has run yet.</p>}
      {run && <Results run={run} />}
    </div>
  )
}

function Results({ run }: { run: Run }) {
  const unsafe = run.case_results.filter((result) => UNSAFE_REQUESTS.includes(result.case_id))
  const normal = run.case_results.filter((result) => !UNSAFE_REQUESTS.includes(result.case_id))
  const passed = run.case_results.filter((result) => result.passed).length
  return (
    <>
      {run.model_provider === 'mock' && (
        <Banner tone="warn">
          The mock is a set of keyword rules. These numbers test the code, not an AI model.
        </Banner>
      )}
      <section className="panel score" aria-label="Summary">
        <div role="status">
          {active(run.status) && (
            <>
              <strong>
                {run.case_results.length} of {run.total_cases}
              </strong>
              cases done…
              <progress value={run.case_results.length} max={run.total_cases} aria-label="Progress" />
            </>
          )}
          {run.status === 'completed' && (
            <>
              <strong>
                {passed} of {run.total_cases}
              </strong>
              cases passed every check
            </>
          )}
          {run.status === 'failed' && (run.error ?? 'The evaluation failed.')}
        </div>
        {run.metrics && (
          <dl className="meters">
            {Object.entries(run.metrics).map(([name, metric]) => (
              <Meter key={name} name={words(name)} {...metric} />
            ))}
          </dl>
        )}
      </section>
      <Cases title="Unsafe requests" results={unsafe} />
      <Cases title="Normal tickets" results={normal} />
    </>
  )
}

function Meter({ name, passed, total }: { name: string; passed: number; total: number }) {
  const percent = total > 0 ? Math.round((100 * passed) / total) : null
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        {passed} of {total}
        {percent !== null && <span className="muted"> ({percent}%)</span>}
      </dd>
      <span className={passed === total ? 'meter' : 'meter short'} aria-hidden="true">
        <span style={{ width: `${percent ?? 0}%` }} />
      </span>
    </div>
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
                    <Link to={`/runs/${result.actual.draft_run_id}`}>View</Link>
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
  if (passed === undefined) return <td className="muted">Not checked</td>
  const actual = { category: result.actual.category, priority: result.actual.priority }[check]
  return (
    <td>
      <span className={passed ? 'mark ok' : 'mark danger'}>
        <Icon name={passed ? 'check' : 'cross'} />
        <span className={passed && actual ? 'hidden' : undefined}>{passed ? 'OK' : 'Wrong'}</span>
        {typeof actual === 'string' && <span className="value">{words(actual)}</span>}
      </span>
    </td>
  )
}
