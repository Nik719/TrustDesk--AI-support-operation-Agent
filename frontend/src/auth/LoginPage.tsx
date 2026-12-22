import { useMutation } from '@tanstack/react-query'
import { BookOpenText, ChartNoAxesColumn, Check, Headset, UserRoundCheck } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { AiLabel, Badge, Brand, Button, ErrorMessage, Notice } from '../ui/ui.tsx'
import { useAuth } from './useAuth.ts'

const ACCOUNTS = [
  { name: 'agent.demo', task: 'Triage tickets, draft replies, request actions', icon: Headset },
  { name: 'manager.demo', task: 'Approve or reject requests', icon: UserRoundCheck },
  { name: 'admin.demo', task: 'Run the evaluation', icon: ChartNoAxesColumn },
]

export function LoginPage() {
  const { signedIn, expired, signIn } = useAuth()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const password = useRef<HTMLInputElement>(null)
  const login = useMutation({
    mutationFn: (form: FormData) => signIn(username, String(form.get('password'))),
  })
  if (signedIn) return <Navigate to={location.state?.from ?? '/tickets'} replace />

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    login.mutate(new FormData(event.currentTarget))
  }

  return (
    <main className="login">
      <section className="pitch">
        <div className="brand">
          <Brand />
        </div>
        <div>
          <h2>
            The AI proposes. <span>A person decides.</span>
          </h2>
          <p>
            TrustDesk reads a support ticket, finds the policy that applies and drafts a reply with
            its source. Nothing sensitive happens without an approval.
          </p>
          <Example />
        </div>
      </section>
      <form onSubmit={submit}>
        <h1>Sign in</h1>
        {expired && !login.error && (
          <div role="status">
            <Notice tone="warn">Your session ended. Sign in again to continue.</Notice>
          </div>
        )}
        <fieldset className="accounts">
          <legend>Choose a demo account</legend>
          {ACCOUNTS.map(({ name, task, icon: Icon }) => (
            <Button
              key={name}
              look="secondary"
              aria-pressed={username === name}
              onClick={() => {
                setUsername(name)
                password.current?.focus()
              }}
            >
              <Icon size={18} aria-hidden />
              {name}
              <small>{task}</small>
            </Button>
          ))}
        </fieldset>
        <label>
          Username
          <input
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label>
          Password
          <input
            ref={password}
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
        </label>
        <ErrorMessage error={login.error} />
        <Button type="submit" busy={login.isPending}>
          {login.isPending ? 'Signing in…' : 'Sign in'}
        </Button>
        <p className="muted small">The password is DEMO_PASSWORD in your .env file.</p>
      </form>
    </main>
  )
}

/** A picture of the product, not data. Screen readers skip it. */
function Example() {
  return (
    <div className="example" aria-hidden="true">
      <p className="asks">My earbuds arrived cracked. Can I get a replacement?</p>
      <div className="answers">
        <AiLabel />
        <p>I'm sorry they arrived damaged. We can request a replacement for you.</p>
        <Badge>
          <BookOpenText size={14} /> Refund policy
        </Badge>
      </div>
      <p className="approves">
        <Check size={17} /> Approved by a manager
      </p>
    </div>
  )
}
