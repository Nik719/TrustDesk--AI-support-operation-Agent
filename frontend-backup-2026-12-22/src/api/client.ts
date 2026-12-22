import type { components } from './schema.d.ts'

export type Schemas = components['schemas']

const TOKEN_KEY = 'trustdesk.token'

// sessionStorage ends with the tab. A script injected into the page could read it, which is
// why nothing in this app is ever rendered as HTML.
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null

  constructor(status: number, code: string, detail: string, requestId: string | null) {
    super(detail)
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

let onSignedOut = () => {}
/** Called when the server no longer accepts the token. */
export function setSignedOutHandler(handler: () => void) {
  onSignedOut = handler
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = tokenStore.get()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'NETWORK', "The server can't be reached. Is the backend running?", null)
  }
  // The proxy answers with plain text when the backend is down, so JSON isn't certain.
  const body = await response.json().catch(() => null)
  if (response.ok && body !== null) return body as T

  if (response.status === 401 && token) onSignedOut()
  throw new ApiError(
    response.status,
    body?.code ?? 'UNKNOWN',
    body?.detail ?? "The server didn't answer as expected. Is the backend running?",
    body?.request_id ?? response.headers.get('X-Request-ID'),
  )
}

const get = <T>(path: string) => request<T>(path)
const post = <T>(path: string, body?: unknown) =>
  request<T>(path, {
    method: 'POST',
    ...(body !== undefined && {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  })
const id = encodeURIComponent

export const api = {
  login: (username: string, password: string) =>
    request<Schemas['Token']>('/auth/login', {
      method: 'POST',
      body: new URLSearchParams({ username, password }),
    }),
  me: () => get<Schemas['UserOut']>('/auth/me'),
  tickets: (status: string) =>
    get<Schemas['TicketList']>(`/tickets?limit=100${status && `&status=${id(status)}`}`),
  ticket: (ticketId: string) => get<Schemas['TicketDetail']>(`/tickets/${id(ticketId)}`),
  triage: (ticketId: string) => post<Schemas['TriageOut']>(`/tickets/${id(ticketId)}/triage`),
  draft: (ticketId: string) => post<Schemas['DraftOut']>(`/tickets/${id(ticketId)}/draft-reply`),
  document: (docId: string) => get<Schemas['DocumentOut']>(`/documents/${id(docId)}`),
  run: (runId: string) => get<Schemas['AgentRunOut']>(`/agent-runs/${id(runId)}`),
  requestAction: (body: Schemas['ActionIn']) => post<Schemas['ActionOut']>('/tool-actions', body),
  decide: (actionId: string, decision: 'approve' | 'reject', reason: string) =>
    post<Schemas['ActionOut']>(`/tool-actions/${id(actionId)}/${decision}`, { reason }),
  execute: (actionId: string) => post<Schemas['ActionOut']>(`/tool-actions/${id(actionId)}/execute`),
  evalRuns: () => get<Schemas['EvalRunSummary'][]>('/eval-runs'),
  evalRun: (runId: string) => get<Schemas['EvalRunOut']>(`/eval-runs/${id(runId)}`),
  startEval: () => post<Schemas['EvalRunSummary']>('/eval-runs', {}),
}
