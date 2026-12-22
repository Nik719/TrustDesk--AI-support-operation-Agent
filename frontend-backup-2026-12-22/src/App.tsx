import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useState } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { ApiError } from './api/client.ts'
import { AuthProvider } from './auth/AuthProvider.tsx'
import { Layout } from './auth/Layout.tsx'
import { LoginPage } from './auth/LoginPage.tsx'
import { EvalPage } from './evals/EvalPage.tsx'
import { RunTrace } from './runs/RunTrace.tsx'
import { TicketPage } from './tickets/TicketPage.tsx'

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Repeating a request that the server refused can't help. Try once more otherwise.
        retry: (count, error) => count < 1 && !(error instanceof ApiError && error.status < 500),
        staleTime: 5_000,
      },
    },
  })
}

export function App() {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<Layout />}>
            <Route path="/tickets" element={<TicketPage />} />
            <Route path="/tickets/:ticketId" element={<TicketPage />} />
            <Route path="/runs/:runId" element={<RunTrace />} />
            <Route path="/evals" element={<EvalPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/tickets" replace />} />
        </Routes>
      </AuthProvider>
    </QueryClientProvider>
  )
}
