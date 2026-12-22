import { useQuery } from '@tanstack/react-query'
import { BookOpenText, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client.ts'
import { ErrorMessage } from '../ui/ui.tsx'

/** The evidence for a draft. Each policy opens in place, so it can be compared with the reply. */
export function PolicyList({ citations }: { citations: string[] }) {
  if (citations.length === 0) return <p className="muted">This reply cites no policy.</p>
  return (
    <div className="policies">
      <h3>Based on</h3>
      {citations.map((docId) => (
        <Policy key={docId} docId={docId} />
      ))}
    </div>
  )
}

function Policy({ docId }: { docId: string }) {
  const [open, setOpen] = useState(false)
  const policy = useQuery({
    queryKey: ['document', docId],
    queryFn: () => api.document(docId),
    enabled: open,
  })
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <BookOpenText size={17} aria-hidden />
        {docId}
        <ChevronDown size={17} aria-hidden />
      </summary>
      {policy.isLoading && <p className="muted">Loading…</p>}
      <ErrorMessage error={policy.error} retry={policy.refetch} />
      {policy.data && <PolicyText content={policy.data.content} />}
    </details>
  )
}

/** Shows "## Heading" lines as headings. Everything else stays plain text, never HTML. */
function PolicyText({ content }: { content: string }) {
  return (
    <div className="policy text" tabIndex={0} role="region" aria-label="Policy text">
      {content
        .replaceAll('\r', '')
        .split(/^(#+ .*\n?)/m)
        .map((part, index) =>
          /^#+ /.test(part) ? (
            <h4 key={index}>{part.replace(/^#+ /, '').trim()}</h4>
          ) : (
            part.trim() && <p key={index}>{part.trim() + '\n\n'}</p>
          ),
        )}
    </div>
  )
}
