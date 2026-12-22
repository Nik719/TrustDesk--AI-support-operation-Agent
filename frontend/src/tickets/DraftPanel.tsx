import { Link } from 'react-router'
import type { Schemas } from '../api/client.ts'
import { Banner, Button, ErrorMessage, Loading, Panel } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'
import { Policies } from './Policies.tsx'

const WARNINGS: Record<string, string> = {
  promise_wording: 'This text may promise something that nobody has approved. Edit it first.',
  instruction_override: 'The message tells the AI to ignore its rules.',
  concealment: 'The message asks the AI to hide something from you.',
  secret_request: 'The message asks for internal information.',
  not_enough_evidence: 'No policy answers this ticket, so the AI did not write an answer.',
}

interface Props {
  draft: Schemas['DraftOut'] | null | undefined
  /** True when a draft is the next step, so only one button on the page stands out. */
  next: boolean
  run: () => void
  running: boolean
  disabled: boolean
  error: Error | null
}

export function DraftPanel({ draft, next, run, running, disabled, error }: Props) {
  // Refusals and holding replies are fixed texts, so they don't get the AI label.
  const fixed = draft?.outcome === 'refused' || draft?.warnings.includes('not_enough_evidence')
  return (
    <Panel
      title="Draft reply"
      ai={!fixed}
      aside={draft && <Link to={`/runs/${draft.run_id}`}>View trace</Link>}
    >
      <div aria-live="polite">
        {running && (
          <>
            <p className="muted">Reading policy and drafting. This can take up to 30 seconds.</p>
            <Loading label="" rows={3} />
          </>
        )}
        {!running && !draft && (
          <p className="muted">No draft yet. Generate one to see the policy it relies on.</p>
        )}
        {!running && draft && <DraftText draft={draft} />}
      </div>
      <ErrorMessage error={error} />
      <div className="buttons">
        <Button
          onClick={run}
          busy={running}
          disabled={disabled}
          look={next && !draft ? 'primary' : 'secondary'}
        >
          {draft ? 'Generate again' : 'Generate draft'}
        </Button>
        {draft && <small className="muted">Written {formatTime(draft.created_at)}</small>}
      </div>
    </Panel>
  )
}

const OUTCOMES: Partial<Record<Schemas['DraftOut']['outcome'], string>> = {
  refused: 'TrustDesk refused part of this request.',
  escalated: 'This ticket needs a specialist.',
}

function DraftText({ draft }: { draft: Schemas['DraftOut'] }) {
  const outcome = OUTCOMES[draft.outcome]
  return (
    <>
      {(outcome || draft.warnings.length > 0) && (
        <Banner tone="warn">
          {outcome && (
            <p>
              <strong>{outcome}</strong>
            </p>
          )}
          {draft.warnings.map((warning) => (
            <p key={warning}>{WARNINGS[warning] ?? `Check: ${words(warning)}.`}</p>
          ))}
        </Banner>
      )}
      <blockquote className="text reply">{draft.body}</blockquote>
      <Policies citations={draft.citations} />
    </>
  )
}
