import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client.ts'
import { ErrorMessage, Loading } from '../ui/ui.tsx'
import { Icon } from '../ui/icons.tsx'

/** The evidence, directly under the reply that relies on it. */
export function Policies({ citations }: { citations: string[] }) {
  return (
    <section className="policies" aria-label="Policy used">
      <h3>Based on this policy</h3>
      {citations.length === 0 && <p className="muted">No policy cited.</p>}
      {citations.map((docId) => (
        <Policy key={docId} docId={docId} />
      ))}
    </section>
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
        <Icon name="document" />
        <strong>{docId}</strong>
        <span className="muted">{open ? 'Hide text' : 'Read text'}</span>
      </summary>
      {policy.isLoading && <Loading label="Loading the policy…" />}
      <ErrorMessage error={policy.error} />
      {policy.data && <pre className="text policy">{policy.data.content}</pre>}
    </details>
  )
}
