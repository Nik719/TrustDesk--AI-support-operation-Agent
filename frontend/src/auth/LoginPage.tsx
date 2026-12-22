import { useMutation } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { AiLabel, Avatar, Badge, Button, ErrorMessage } from '../ui/ui.tsx'
import { Icon, Logo } from '../ui/icons.tsx'
import { useAuth } from './useAuth.ts'

const DEMO_USERS = [
  ['agent.demo', 'Triages, drafts and requests'],
  ['manager.demo', 'Approves or rejects'],
  ['admin.demo', 'Runs evaluations'],
] as const

export function LoginPage() {
  const { signedIn, signIn } = useAuth()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const password = useRef<HTMLInputElement>(null)
  const login = useMutation({
    mutationFn: (form: FormData) =>
      signIn(String(form.get('username')), String(form.get('password'))),
  })
  if (signedIn) return <Navigate to={location.state?.from ?? '/tickets'} replace />

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    login.mutate(new FormData(event.currentTarget))
  }

  return (
    <main className="login">
      <section className="pitch">
        <Logo />
        <div>
          <h1>AI drafts the reply. Your team makes the call.</h1>
          <p>Every answer shows the policy behind it, and nothing sensitive runs without approval.</p>
          <Example />
        </div>
      </section>
      <section className="sign-in">
        <form onSubmit={submit}>
          <h2>Sign in</h2>
          <label>
            Username
            <input
              name="username"
              autoComplete="username"
              required
              autoFocus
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
            Sign in
          </Button>
          <fieldset>
            <legend>Demo accounts</legend>
            {DEMO_USERS.map(([name, role]) => (
              <button
                key={name}
                type="button"
                className="account"
                aria-pressed={username === name}
                onClick={() => {
                  setUsername(name)
                  password.current?.focus()
                }}
              >
                <Avatar name={name} />
                <span>
                  <strong>{name}</strong>
                  <small>{role}</small>
                </span>
              </button>
            ))}
            <p className="muted">The password is DEMO_PASSWORD is GTGCfpOx1Zp_ file.</p>
          </fieldset>
        </form>
      </section>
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
          <Icon name="document" /> Refund policy
        </Badge>
      </div>
      <p className="approves">
        <Icon name="check" /> Approved by a manager
      </p>
    </div>
  )
}
