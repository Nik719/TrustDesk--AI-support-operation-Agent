import { Check, Copy, ListTree, RotateCw } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { Schemas } from '../api/client.ts'
import { AiLabel, Badge, Button, ErrorMessage, Notice, Panel, Working } from '../ui/ui.tsx'
import { formatTime, words } from '../ui/format.ts'
import { PolicyList } from './PolicyList.tsx'

const WARNINGS: Record<string, string> = {
  promise_wording: 'This text may promise something that nobody has approved. Edit it first.',
  instruction_override: 'The message tells the AI to ignore its rules.',
  concealment: 'The message asks the AI to hide something from you.',
  secret_request: 'The message asks for internal information.',
  not_enough_evidence: 'No policy answers this ticket, so the AI did not write an answer.',
}

interface Props {
  draft: Schemas['DraftOut'] | null | undefined
  triaged: boolean
  run: () => void
  running: boolean
  disabled: boolean
  error: Error | null
}

export function DraftPanel({ draft, triaged, run, running, disabled, error }: Props) {
  // Refusals and holding replies are fixed texts, so they don't get the AI label.
  const fixed = draft?.outcome === 'refused' || !!draft?.warnings.includes('not_enough_evidence')
  return (
    <Panel
      title="Draft reply"
      label={fixed ? <Badge>Fixed text</Badge> : <AiLabel />}
      tools={
        draft && (
          <>
            <Link className="link" to={`/runs/${draft.run_id}`}>
              <ListTree size={16} aria-hidden /> View trace
            </Link>
            <Button look="ghost" onClick={run} busy={running} disabled={disabled}>
              <RotateCw size={16} aria-hidden /> Generate again
            </Button>
          </>
        )
      }
    >
      <div aria-live="polite">
        {running && <Working>Reading policy and drafting. This can take up to 30 seconds.</Working>}
        {!running && !draft && (
          <p className="muted">No draft yet. Generate one to see the policy it relies on.</p>
        )}
        {!running && draft && <DraftText key={draft.draft_id} draft={draft} fixed={fixed} />}
      </div>
      <ErrorMessage error={error} />
      {!draft && !running && (
        <div>
          {/* Only the next step of a case gets the dark button. */}
          <Button look={triaged ? undefined : 'secondary'} onClick={run} disabled={disabled}>
            Generate draft
          </Button>
        </div>
      )}
    </Panel>
  )
}

function DraftText({ draft, fixed }: { draft: Schemas['DraftOut']; fixed: boolean }) {
  const notes = draft.warnings.map((name) => WARNINGS[name] ?? `Check: ${words(name)}.`)
  if (draft.outcome === 'refused') notes.unshift('TrustDesk refused part of this request.')
  if (draft.outcome === 'escalated') notes.unshift('This ticket needs a specialist.')
  return (
    <div className="stack">
      {notes.length > 0 && (
        <Notice tone="warn">
          <ul>
            {notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </Notice>
      )}
      <p className={`reply text reading${fixed ? ' fixed' : ''}`}>{draft.body}</p>
      <div className="row">
        <CopyButton text={draft.body} />
        <span className="muted small">Written {formatTime(draft.created_at)}</span>
      </div>
      <PolicyList citations={draft.citations} />
    </div>
  )
}

function CopyButton({ text }: { text: string }) {
  const [state, setState] = useState<'ready' | 'copied' | 'failed'>('ready')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setState('copied')
    } catch {
      setState('failed') // the browser refused, or the page isn't on localhost or HTTPS
    }
  }
  return (
    <Button look="secondary" onClick={() => void copy()}>
      {state === 'copied' ? <Check size={17} aria-hidden /> : <Copy size={17} aria-hidden />}
      <span aria-live="polite">
        {{ ready: 'Copy reply', copied: 'Copied', failed: "Can't copy, select the text" }[state]}
      </span>
    </Button>
  )
}
