import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, setSignedOutHandler, tokenStore } from '../api/client.ts'
import { AuthContext } from './useAuth.ts'

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [signedIn, setSignedIn] = useState(() => tokenStore.get() !== null)

  const signOut = useCallback(() => {
    tokenStore.clear()
    queryClient.clear() // the next user must not see this user's data
    setSignedIn(false)
  }, [queryClient])

  const signIn = useCallback(
    async (username: string, password: string) => {
      const { access_token } = await api.login(username, password)
      queryClient.clear()
      tokenStore.set(access_token)
      setSignedIn(true)
    },
    [queryClient],
  )

  useEffect(() => setSignedOutHandler(signOut), [signOut])
  const value = useMemo(() => ({ signedIn, signIn, signOut }), [signedIn, signIn, signOut])
  return <AuthContext value={value}>{children}</AuthContext>
}
