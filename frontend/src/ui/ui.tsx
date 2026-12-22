import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { ApiError } from '../api/client.ts'
import { initials } from './format.ts'
import { Icon } from './icons.tsx'

export type Tone = 'neutral' | 'info' | 'ok' | 'warn' | 'danger' | 'ai'

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>
}

/** Marks text that a model wrote. Facts from the database never get it. */
export function AiLabel() {
  return (
    <span className="badge ai">
      <Icon name="spark" /> AI
    </span>
  )
}

export function Avatar({ name }: { name: string }) {
  return (
    <span className="avatar" aria-hidden="true">
      {initials(name)}
    </span>
  )
}

export function Panel(props: {
  title: string
  ai?: boolean
  aside?: ReactNode
  children: ReactNode
}) {
  return (
    <section className={props.ai ? 'panel from-ai' : 'panel'} aria-label={props.title}>
      <header>
        <h2>{props.title}</h2>
        {props.ai && <AiLabel />}
        {props.aside && <span className="aside">{props.aside}</span>}
      </header>
      {props.children}
    </section>
  )
}

export function Button({
  busy = false,
  look = 'primary',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  busy?: boolean
  look?: 'primary' | 'secondary' | 'danger'
}) {
  return (
    <button
      type="button"
      {...props}
      className={look}
      disabled={busy || props.disabled}
      aria-busy={busy}
    />
  )
}

export function Banner({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <div className={`banner ${tone}`}>
      <Icon name="alert" />
      <div>{children}</div>
    </div>
  )
}

export function ErrorMessage({ error }: { error: Error | null }) {
  if (!error) return null
  const requestId = error instanceof ApiError ? error.requestId : null
  return (
    <div className="banner danger" role="alert">
      <Icon name="alert" />
      <div>
        {error.message}
        {requestId && <small> Reference: {requestId}</small>}
      </div>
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

/** Grey bars in the shape of the content, so the page doesn't jump when it arrives. */
export function Loading({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div className="loading" role="status">
      <span className="hidden">{label}</span>
      {Array.from({ length: rows }, (_, row) => (
        <span key={row} className="bar" />
      ))}
    </div>
  )
}
