import type { UIMessage } from 'ai'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { ChatView } from '@/components/chat/ChatView'
import { api } from '@/lib/api'
import { toUIMessage } from '@/lib/chat'
import { ApiError, errorMessageOf } from '@/lib/http'

// Each result remembers which thread it's for, so a result for thread A is never shown
// (or handed to useChat) after the URL has changed to thread B.
type Loaded =
  | { threadId: string; kind: 'ready'; messages: UIMessage[] }
  | { threadId: string; kind: 'not-found' }
  | { threadId: string; kind: 'error'; message: string }

/** Loads the thread's saved messages, then hands them to ChatView. */
export function ChatPage() {
  const { threadId = '' } = useParams()
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  // Nothing loaded yet for *this* thread means "loading".
  const state = loaded?.threadId === threadId ? loaded : { kind: 'loading' as const }

  useEffect(() => {
    // In development, StrictMode runs this effect twice on purpose; `ignore` keeps only the
    // latest run's answer. It also drops a slow answer for a thread we've already left.
    let ignore = false
    api
      .listMessages(threadId)
      .then((messages) => {
        if (!ignore) setLoaded({ threadId, kind: 'ready', messages: messages.map(toUIMessage) })
      })
      .catch((err: unknown) => {
        if (ignore) return
        const status = err instanceof ApiError ? err.status : null
        if (status === 404) {
          // No thread with this id (for you) yet: it's a new chat. The backend creates it
          // when the first answer is saved. (If the id is someone else's thread, sending
          // fails with "Thread not found", so nothing leaks.)
          setLoaded({ threadId, kind: 'ready', messages: [] })
        } else if (status === 422) {
          // The id in the URL isn't a valid id at all.
          setLoaded({ threadId, kind: 'not-found' })
        } else {
          setLoaded({ threadId, kind: 'error', message: errorMessageOf(err) })
        }
      })
    return () => {
      ignore = true
    }
  }, [threadId])

  return (
    <main className="mx-auto flex h-svh max-w-3xl flex-col gap-4 p-4">
      <header>
        <Link to="/" className="text-sm text-muted-foreground hover:underline">
          ← All chats
        </Link>
      </header>

      {state.kind === 'loading' && <p className="text-sm text-muted-foreground">Loading…</p>}
      {state.kind === 'not-found' && (
        <p className="text-sm text-muted-foreground">This isn't a valid chat link.</p>
      )}
      {state.kind === 'error' && (
        <p role="alert" className="text-sm text-destructive">
          {state.message}
        </p>
      )}
      {/* key: a different thread gets a fresh ChatView, so useChat starts from that thread's messages. */}
      {state.kind === 'ready' && (
        <ChatView key={threadId} threadId={threadId} initialMessages={state.messages} />
      )}
    </main>
  )
}
