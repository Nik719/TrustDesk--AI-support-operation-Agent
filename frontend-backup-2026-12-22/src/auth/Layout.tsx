import { Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { ErrorMessage } from '../ui/ui.tsx'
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
      <header className="topbar">
        <strong>TrustDesk</strong>
        <nav aria-label="Main">
          <NavLink to="/tickets">Tickets</NavLink>
          <NavLink to="/evals">Evaluation</NavLink>
        </nav>
        <span className="spacer" />
        {user.data && (
          <span>
            {user.data.username} <span className="muted">({words(user.data.role)})</span>
          </span>
        )}
        <button type="button" className="secondary" onClick={signOut}>
          Sign out
        </button>
      </header>
      <main>
        <ErrorMessage error={user.error} />
        {user.data && <Outlet />}
      </main>
    </>
  )
}
