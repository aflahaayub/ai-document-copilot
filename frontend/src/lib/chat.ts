import { DefaultChatTransport, type UIMessage } from 'ai'

import type { Message } from '@/lib/api'
import { env } from '@/lib/env'
import { accessToken, fastApiDetail } from '@/lib/http'

/** A saved message (from GET /threads/{id}/messages) in the shape useChat expects. */
export function toUIMessage(message: Message): UIMessage {
  return { id: message.id, role: message.role, parts: [{ type: 'text', text: message.content }] }
}

/** How useChat reaches POST /chat/stream. The only place that knows the stream's URL. */
export function createChatTransport() {
  return new DefaultChatTransport({
    api: `${env.apiBaseUrl}/chat/stream`,
    // A function, not a value: the AI SDK calls it on every send, so the token is always
    // current (accessToken renews it first if it's about to expire).
    headers: async (): Promise<Record<string, string>> => {
      const token = await accessToken()
      return token ? { Authorization: `Bearer ${token}` } : {}
    },
  })
}

/**
 * useChat's error as a readable sentence.
 * When the backend answers with an error, the AI SDK puts the raw response body in
 * error.message, e.g. '{"detail":"Thread not found"}'. Show just the detail.
 */
export function chatErrorMessage(error: Error): string {
  try {
    const detail = fastApiDetail(JSON.parse(error.message))
    if (detail) return detail
  } catch {
    // Not JSON: not a backend error body.
  }
  // fetch() rejects with a TypeError when no response arrives (backend down, CORS, offline).
  if (error instanceof TypeError) return 'Could not reach the server'
  return error.message || 'Something went wrong'
}
