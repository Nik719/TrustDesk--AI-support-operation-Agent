import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { ApiError } from '../api/client.ts'

export type Tone = 'neutral' | 'ok' | 'warn' | 'danger' | 'ai'

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>
}

export function Panel(props: { title: string; ai?: boolean; children: ReactNode }) {
  return (
    <section className="panel" aria-label={props.title}>
      <h2>
        {props.title} {props.ai && <Badge tone="ai">AI</Badge>}
      </h2>
      {props.children}
    </section>
  )
}

export function Button({
  busy = false,
  secondary = false,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { busy?: boolean; secondary?: boolean }) {
  return (
    <button
      type="button"
      {...props}
      className={secondary ? 'secondary' : undefined}
      disabled={busy || props.disabled}
      aria-busy={busy}
    />
  )
}

export function Banner({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <div className={`banner ${tone}`}>{children}</div>
}

export function ErrorMessage({ error }: { error: Error | null }) {
  if (!error) return null
  const requestId = error instanceof ApiError ? error.requestId : null
  return (
    <div className="banner danger" role="alert">
      {error.message}
      {requestId && <small className="muted"> Reference: {requestId}</small>}
    </div>
  )
}

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="facts">
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}
