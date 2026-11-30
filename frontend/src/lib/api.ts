import { http } from '@/lib/http'

/** Matches `CurrentUser` in backend/app/auth/dependencies.py. */
export type Me = {
  id: string
  email: string
}

/** Matches `Thread` in backend/app/api/chat.py. Dates arrive as ISO 8601 strings. */
export type Thread = {
  id: string
  title: string
  createdAt: string
  updatedAt: string
}

/** Matches `Message` in backend/app/api/chat.py. */
export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  createdAt: string
}

/** One function per backend route. Components call these, never fetch() directly. */
export const api = {
  getMe: () => http.get<Me>('/me'),
  listThreads: () => http.get<Thread[]>('/threads'),
  listMessages: (threadId: string) =>
    http.get<Message[]>(`/threads/${encodeURIComponent(threadId)}/messages`),
}
