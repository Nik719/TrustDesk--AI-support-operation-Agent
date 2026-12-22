import { CircleAlert, Info, ShieldAlert, Sparkles, TriangleAlert } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { ApiError } from '../api/client.ts'

export type Tone = 'neutral' | 'ok' | 'warn' | 'danger' | 'ai'

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>
}

export function Status({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`dot ${tone}`}>{children}</span>
}

/** Marks everything that a model wrote, so nobody mistakes it for a fact. */
export function AiLabel() {
  return (
    <Badge tone="ai">
      <Sparkles size={13} aria-hidden /> AI
    </Badge>
  )
}

export function Panel(props: {
  title: string
  label?: ReactNode
  tools?: ReactNode
  next?: boolean
  children: ReactNode
}) {
  return (
    <section className={props.next ? 'panel next' : 'panel'} aria-label={props.title}>
      <header>
        <h2>{props.title}</h2>
        {props.label}
        {props.tools && <div className="tools">{props.tools}</div>}
      </header>
      <div className="stack">{props.children}</div>
    </section>
  )
}

export function Button({
  busy = false,
  look,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { busy?: boolean; look?: 'secondary' | 'ghost' }) {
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

const ICONS = { danger: ShieldAlert, warn: TriangleAlert, ok: Info, ai: Info, neutral: Info }

export function Notice({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  const Icon = ICONS[tone]
  return (
    <div className={`notice ${tone}`}>
      <Icon size={18} aria-hidden />
      <div>{children}</div>
    </div>
  )
}

export function ErrorMessage({ error, retry }: { error: Error | null; retry?: () => unknown }) {
  if (!error) return null
  const requestId = error instanceof ApiError ? error.requestId : null
  return (
    <div className="notice danger" role="alert">
      <CircleAlert size={18} aria-hidden />
      <div>
        {error.message}
        {requestId && <small> Reference: {requestId}</small>}
        {retry && (
          <div className="retry">
            <Button look="secondary" onClick={() => void retry()}>
              Try again
            </Button>
          </div>
        )}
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

export function Working({ children }: { children: ReactNode }) {
  return (
    <div className="skeleton">
      <p className="muted">{children}</p>
      <span />
      <span />
      <span />
    </div>
  )
}

export function Avatar({ name }: { name: string }) {
  const initials = name.split(/[\s.]+/).map((part) => part.charAt(0).toUpperCase())
  return (
    <span className="avatar" aria-hidden>
      {initials.slice(0, 2).join('')}
    </span>
  )
}

export function Brand() {
  return (
    <>
      <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden>
        <path
          fill="#ffb838"
          d="M5 2h14a4 4 0 0 1 4 4v8a4 4 0 0 1-4 4h-6l-5 4v-4H5a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4Z"
        />
        <path
          fill="none"
          stroke="#0b2f3a"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
          d="m7.5 10.2 3 3 6-6.2"
        />
      </svg>
      <span>TrustDesk</span>
    </>
  )
}

export interface Event {
  icon: ReactNode
  tone?: Tone
  title: string
  body: ReactNode
}

export function Timeline({ events }: { events: Event[] }) {
  return (
    <ol className="timeline">
      {events.map((event) => (
        <li key={event.title}>
          <span className={`mark ${event.tone ?? ''}`} aria-hidden>
            {event.icon}
          </span>
          <div className="event">
            <h3>{event.title}</h3>
            {event.body}
          </div>
        </li>
      ))}
    </ol>
  )
}
