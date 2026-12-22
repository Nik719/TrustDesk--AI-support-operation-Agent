import { Link } from 'react-router'
import type { Schemas } from '../api/client.ts'
import { Badge, Banner, Button, ErrorMessage, Panel } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'

const WARNINGS: Record<string, string> = {
  promise_wording: 'This text may promise something that nobody has approved. Edit it first.',
  instruction_override: 'The message tells the AI to ignore its rules.',
  concealment: 'The message asks the AI to hide something from you.',
  secret_request: 'The message asks for internal information.',
  not_enough_evidence: 'No policy answers this ticket, so the AI did not write an answer.',
}

interface Props {
  draft: Schemas['DraftOut'] | null | undefined
  run: () => void
  running: boolean
  disabled: boolean
  error: Error | null
}

export function DraftPanel({ draft, run, running, disabled, error }: Props) {
  // Refusals and holding replies are fixed texts, so they don't get the AI label.
  const fixed = draft?.outcome === 'refused' || draft?.warnings.includes('not_enough_evidence')
  return (
    <Panel title="Draft reply" ai={!fixed}>
      <div aria-live="polite">
        {running && (
          <p className="muted">Reading policy and drafting. This can take up to 30 seconds.</p>
        )}
        {!running && !draft && (
          <p className="muted">No draft yet. Generate one to see the policy it relies on.</p>
        )}
        {!running && draft && <DraftText draft={draft} />}
      </div>
      <ErrorMessage error={error} />
      <Button onClick={run} busy={running} disabled={disabled} secondary={!!draft}>
        {draft ? 'Generate again' : 'Generate draft'}
      </Button>
    </Panel>
  )
}

function DraftText({ draft }: { draft: Schemas['DraftOut'] }) {
  return (
    <>
      {draft.outcome === 'refused' && (
        <Banner tone="warn">TrustDesk refused part of this request.</Banner>
      )}
      {draft.outcome === 'escalated' && (
        <Banner tone="warn">This ticket needs a specialist.</Banner>
      )}
      {draft.warnings.map((warning) => (
        <Banner key={warning} tone="warn">
          {WARNINGS[warning] ?? `Check: ${words(warning)}.`}
        </Banner>
      ))}
      <blockquote className="text">{draft.body}</blockquote>
      <p className="badges">
        {draft.citations.map((docId) => (
          <Badge key={docId}>{docId}</Badge>
        ))}
        {draft.citations.length === 0 && <span className="muted">No policy cited.</span>}
      </p>
      <p>
        <span className="muted">{formatTime(draft.created_at)}</span>{' '}
        <Link to={`/runs/${draft.run_id}`}>View trace</Link>
      </p>
    </>
  )
}
