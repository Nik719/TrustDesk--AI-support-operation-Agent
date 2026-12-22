import { ChartNoAxesColumn, Inbox, LogOut } from 'lucide-react'
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { Avatar, Brand, Button, ErrorMessage } from '../ui/ui.tsx'
import { words } from '../ui/format.ts'
import { useAuth, useUser } from './useAuth.ts'

export function Layout() {
  const { signedIn } = useAuth()
  const location = useLocation()
  if (!signedIn) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <SignedInLayout />
}

function SignedInLayout() {
  const { signOut } = useAuth()
  const user = useUser()
  return (
    <>
      <a className="button skip" href="#content">
        Skip to content
      </a>
      <header className="topbar">
        <Link className="brand" to="/tickets" aria-label="TrustDesk, all tickets">
          <Brand />
        </Link>
        <nav aria-label="Main">
          <NavLink className="link" to="/tickets">
            <Inbox size={17} aria-hidden /> Tickets
          </NavLink>
          <NavLink className="link" to="/evals">
            <ChartNoAxesColumn size={17} aria-hidden /> Evaluation
          </NavLink>
        </nav>
        <span className="spacer" />
        {user.data && (
          <div className="me">
            <Avatar name={user.data.username} />
            <div>
              {user.data.username}
              <small>{words(user.data.role)}</small>
            </div>
          </div>
        )}
        <Button look="ghost" onClick={signOut}>
          <LogOut size={17} aria-hidden /> Sign out
        </Button>
      </header>
      <main id="content" tabIndex={-1}>
        {user.error && (
          <div className="hint">
            <ErrorMessage error={user.error} retry={user.refetch} />
          </div>
        )}
        {user.isPending && <p className="muted hint">Loading…</p>}
        {user.data && <Outlet />}
      </main>
    </>
  )
}
