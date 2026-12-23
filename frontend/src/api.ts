import { shouldExpireSession } from './session'

const API = import.meta.env.VITE_API_URL ?? ''

export const token = {
  get: () => localStorage.getItem('knowflow_token'),
  set: (value: string | null) => value
    ? localStorage.setItem('knowflow_token', value)
    : localStorage.removeItem('knowflow_token'),
}

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

function notifySessionExpired(status: number) {
  if (shouldExpireSession(status, Boolean(token.get())) && typeof window !== 'undefined') {
    window.dispatchEvent(new Event('knowflow:session-expired'))
  }
}

function errorMessage(body: any, fallback: string) {
  if (typeof body?.message === 'string' && body.message.trim()) return body.message
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((item: any) => typeof item === 'string' ? item : item?.msg || item?.message || JSON.stringify(item)).join('; ')
  }
  if (detail && typeof detail === 'object') return detail.message || detail.msg || JSON.stringify(detail)
  return fallback
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (token.get()) headers.set('Authorization', 'Bearer ' + token.get())
  if (!(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch(API + path, { ...options, headers })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    notifySessionExpired(response.status)
    throw new ApiError(errorMessage(body, 'Request failed (' + response.status + ')'), response.status)
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

export type Doc = { id: number; filename: string; status: string; chunk_count: number; created_at: string }
export type Source = { label: string; document: string; page: number | null; document_id?: number; kind: 'document' | 'web'; url?: string; title?: string; domain?: string; published_at?: string | null; snippet?: string }
export type Conversation = { id: number; title: string; created_at: string; updated_at: string }
export type ChatMessage = { id: number; role: 'user' | 'assistant'; content: string; sources: Source[]; created_at: string }

function consumeSseEvent(
  event: string,
  onToken: (value: string) => void,
  onSources: (value: Source[]) => void,
  onConversation: (id: number) => void,
  onFinal: (answer: string) => void,
) {
  const lines = event.split(/\r?\n/)
  const name = lines.find(line => line.startsWith('event:'))?.slice(6).trim()
  const data = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n')
  if (!data) return
  const parsed = JSON.parse(data)
  if (name === 'sources') onSources(parsed)
  else if (name === 'conversation') onConversation(parsed.conversation_id)
  else if (name === 'final') onFinal(parsed.answer)
  else if (name === 'error') throw new Error(errorMessage(parsed, 'The assistant could not complete this answer.'))
  else if (parsed.token) onToken(parsed.token)
}

export const api = {
  login: (email: string, password: string) => request<{ access_token: string }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string) => request<{ access_token: string }>('/api/auth/register', { method: 'POST', body: JSON.stringify({ email, password }) }),
  me: () => request<{ id: number; email: string }>('/api/auth/me'),
  docs: () => request<Doc[]>('/api/documents'),
  conversations: () => request<Conversation[]>('/api/conversations'),
  createConversation: (title = 'New chat') => request<Conversation>('/api/conversations', { method: 'POST', body: JSON.stringify({ title }) }),
  getConversation: (id: number) => request<Conversation & { messages: ChatMessage[] }>('/api/conversations/' + id),
  renameConversation: (id: number, title: string) => request<Conversation>('/api/conversations/' + id, { method: 'PATCH', body: JSON.stringify({ title }) }),
  deleteConversation: (id: number) => request<void>('/api/conversations/' + id, { method: 'DELETE' }),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<Doc>('/api/documents', { method: 'POST', body: form })
  },
  remove: (id: number) => request<void>('/api/documents/' + id, { method: 'DELETE' }),
  stream: async (
    question: string,
    conversationId: number | null,
    onToken: (value: string) => void,
    onSources: (value: Source[]) => void,
    onConversation: (id: number) => void,
    choice?: 'yes' | 'no',
    onFinal: (answer: string) => void = () => {},
    signal?: AbortSignal,
  ) => {
    const response = await fetch(API + '/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token.get() },
      signal,
      body: JSON.stringify({
        question,
        conversation_id: conversationId,
        web_search_consent: choice === 'yes',
        web_search_declined: choice === 'no',
      }),
    })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      notifySessionExpired(response.status)
      throw new ApiError(errorMessage(body, 'Unable to answer question (' + response.status + ')'), response.status)
    }
    const reader = response.body?.getReader()
    if (!reader) throw new Error('Streaming is unavailable')

    const decoder = new TextDecoder()
    let buffer = ''
    const consume = (event: string) => consumeSseEvent(event, onToken, onSources, onConversation, onFinal)

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const events = buffer.split(/\r?\n\r?\n/)
      buffer = events.pop() ?? ''
      for (const event of events) consume(event)
    }

    // Process a final event even when the server closes without a trailing blank line.
    buffer += decoder.decode()
    if (buffer.trim()) consume(buffer)
  },
}
