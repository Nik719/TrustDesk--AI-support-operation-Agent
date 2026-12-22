import { Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { Avatar, ErrorMessage } from '../ui/ui.tsx'
import { words } from '../ui/format.ts'
import { Logo } from '../ui/icons.tsx'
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
        <Logo />
        <nav aria-label="Main">
          <NavLink to="/tickets">Tickets</NavLink>
          <NavLink to="/evals">Evaluation</NavLink>
        </nav>
        {user.data && (
          <span className="who">
            <Avatar name={user.data.username} />
            <span>
              <strong>{user.data.username}</strong>
              <small>{words(user.data.role)}</small>
            </span>
          </span>
        )}
        <button type="button" className="sign-out" onClick={signOut}>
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
