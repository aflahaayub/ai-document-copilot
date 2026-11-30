import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { ThreadList } from '@/components/chat/ThreadList'
import { Button } from '@/components/ui/button'
import { api, type Me, type Thread } from '@/lib/api'
import { signOut } from '@/lib/auth'
import { errorMessageOf } from '@/lib/http'

/** The thread list: your chats, newest activity first, and a button to start a new one. */
export function HomePage() {
  const navigate = useNavigate()
  const [me, setMe] = useState<Me | null>(null)
  const [threads, setThreads] = useState<Thread[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // In development, StrictMode runs this effect twice on purpose. `ignore` makes sure only
    // the answer of the latest run is used, so a late first answer can't overwrite it.
    let ignore = false
    Promise.all([api.getMe(), api.listThreads()])
      .then(([meData, threadData]) => {
        if (ignore) return
        setMe(meData)
        setThreads(threadData)
      })
      .catch((err: unknown) => {
        if (!ignore) setError(errorMessageOf(err))
      })
    return () => {
      ignore = true
    }
  }, [])

  function startNewChat() {
    // Nothing is created here: the new chat gets a fresh id made up in the browser, and the
    // backend creates the thread only when its first answer is saved. No empty threads.
    navigate(`/chat/${crypto.randomUUID()}`)
  }

  return (
    <main className="mx-auto flex min-h-svh max-w-3xl flex-col gap-6 p-4">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Document Copilot</h1>
        <div className="flex items-center gap-3">
          {me && <span className="text-sm text-muted-foreground">{me.email}</span>}
          {/* No navigate() needed: signing out changes the session, and RequireAuth redirects to /login. */}
          <Button variant="outline" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </header>

      <div>
        <Button onClick={startNewChat}>New chat</Button>
      </div>

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {threads === null && !error && <p className="text-sm text-muted-foreground">Loading…</p>}
      {threads && <ThreadList threads={threads} />}
    </main>
  )
}
