import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client.ts'
import { ErrorMessage, Panel } from '../ui/ui.tsx'

export function PolicyPanel({ citations }: { citations: string[] }) {
  return (
    <Panel title="Policy used">
      {citations.length === 0 && <p className="muted">Shown after a draft cites a policy.</p>}
      {citations.map((docId) => (
        <Policy key={docId} docId={docId} />
      ))}
    </Panel>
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
      <summary>{docId}</summary>
      {policy.isLoading && <p className="muted">Loading…</p>}
      <ErrorMessage error={policy.error} />
      {policy.data && <pre className="text policy">{policy.data.content}</pre>}
    </details>
  )
}
