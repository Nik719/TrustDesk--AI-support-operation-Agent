import { useQuery } from '@tanstack/react-query'
import { createContext, use } from 'react'
import { api } from '../api/client.ts'

interface Auth {
  signedIn: boolean
  /** The server ended the session. The person didn't sign out. */
  expired: boolean
  signIn: (username: string, password: string) => Promise<void>
  signOut: () => void
}

export const AuthContext = createContext<Auth | null>(null)

export function useAuth() {
  const auth = use(AuthContext)
  if (!auth) throw new Error('useAuth needs an AuthProvider')
  return auth
}

/** Only decides what to show. The server checks the role again on every request. */
export function useUser() {
  return useQuery({ queryKey: ['me'], queryFn: api.me, staleTime: Infinity })
}
