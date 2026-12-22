import { useMutation } from '@tanstack/react-query'
import type { FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { Button, ErrorMessage } from '../ui/ui.tsx'
import { useAuth } from './useAuth.ts'

export function LoginPage() {
  const { signedIn, signIn } = useAuth()
  const location = useLocation()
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
      <form className="panel" onSubmit={submit}>
        <h1>TrustDesk</h1>
        <label>
          Username
          <input name="username" autoComplete="username" required autoFocus />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        <ErrorMessage error={login.error} />
        <Button type="submit" busy={login.isPending}>
          Sign in
        </Button>
        <p className="muted">
          Demo users: agent.demo, manager.demo and admin.demo. The password is DEMO_PASSWORD in
          your .env file.
        </p>
      </form>
    </main>
  )
}
